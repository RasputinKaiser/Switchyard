"""Local Switchyard control desk. The browser can only launch the recipe pinned at startup."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import hmac
import json
import os
from pathlib import Path
import secrets
import tempfile
import threading

from .atlas import compare
from .demo import make
from .pipeline import STAGES, pipeline, preflight, read_plan, recipe_fingerprint
from .replay import audit, read_receipt
from .report import bundle, render


def local_directory(path):
    return path.is_dir() and path.resolve()==path and not path.is_symlink()


class Desk:
    def __init__(self, recipe, output, guard=None, armed=False):
        self.plan=read_plan(recipe)
        original=Path(output).absolute()
        if not local_directory(original.parent) or os.path.lexists(original):
            raise ValueError("use a fresh output name in an existing local folder")
        self.output=original
        self.guard=Path(guard).resolve() if guard else None
        self.armed=armed
        self.preview=preflight(self.plan,self.output,self.guard)
        self.pin=recipe_fingerprint(self.plan)
        self.token=secrets.token_urlsafe(32)
        self.lock=threading.Lock()
        self.thread=None
        self.error=False

    def _run(self):
        try:
            pipeline(self.plan,self.output,True,self.guard)
        except (ValueError,OSError,TypeError,KeyError):
            self.error=True

    def launch(self,pin):
        with self.lock:
            if not self.armed or pin != self.pin or self.thread is not None:
                return False
            cfg=preflight(self.plan,self.output,self.guard)
            ready=(cfg["ready"] or (cfg["requires_live_guard"] and
                all(c["status"]=="pass" or (c["id"]=="workload_guard" and c["status"]=="missing") for c in cfg["checks"])))
            if not ready or os.path.lexists(self.output):
                return False
            self.thread=threading.Thread(target=self._run,name="switchyard-pinned-run")
            self.thread.start()
            return True

    def status(self):
        if self.thread is None:
            return dict(status="not_started",stages=[],stop_pending=False)
        f=self.output/"run.json"
        if not local_directory(self.output) or not f.is_file() or f.resolve()!=f:
            return dict(status="starting" if self.thread.is_alive() else "failed",stages=[],stop_pending=False)
        try:
            r=read_receipt(f)
            if r.get("schema")!="switchyard.run/v1" or r.get("recipe_sha256")!=self.pin:
                return dict(status="unverified",stages=[],stop_pending=False)
            stages=[dict(kind=s["kind"], status=s["status"]) for s in r.get("stages",[]) if s.get("kind") in STAGES]
            return dict(status=r["status"] if not self.error else "failed",stages=stages,stop_pending=(self.output/"STOP").is_file())
        except (ValueError,TypeError,KeyError,OSError):
            return dict(status="pending_read",stages=[],stop_pending=False)

    def stop(self):
        f=self.output/"STOP"
        with self.lock:
            if self.thread is None or not self.thread.is_alive() or self.status()["status"]!="running" or not local_directory(self.output):
                return False
            try:
                with f.open("xb"):
                    pass
            except FileExistsError:
                return f.is_file() and f.resolve()==f
            return True

    def page(self):
        with tempfile.TemporaryDirectory(prefix="switchyard-desk-") as t:
            p=Path(t);make(p)
            data=bundle(audit(read_receipt(p/"yard.json")),compare(p/"baseline.safetensors",p/"candidate.safetensors"))
            path=p/"desk.html";render(data,path)
            raw=json.dumps(dict(token=self.token,armed=self.armed,preflight=self.preview),allow_nan=False).replace("<","\\u003c")
            return path.read_text(encoding="utf-8").replace(
                'id="desk-session" type="application/json">null<',
                'id="desk-session" type="application/json">'+raw+"<",1
            ).replace("connect-src 'none';","connect-src 'self';",1).encode("utf-8")


def server_for(desk, port=0):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup(); self.connection.settimeout(5)

        def log_message(self, *_):
            pass

        def respond(self, code, payload, kind="application/json"):
            raw=payload if isinstance(payload,bytes) else json.dumps(payload,allow_nan=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type",kind)
            self.send_header("Content-Length",str(len(raw)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("X-Frame-Options","DENY")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Cross-Origin-Resource-Policy","same-origin")
            self.end_headers()
            self.wfile.write(raw)

        def verify_peer(self):
            return self.client_address[0]=="127.0.0.1" and self.headers.get_all("Host")==[self.server.host]

        def has_token(self):
            vals=self.headers.get_all("X-Switchyard-Session") or []
            return len(vals)==1 and vals[0].isascii() and hmac.compare_digest(vals[0],desk.token)

        def do_GET(self):
            if not self.verify_peer(): self.respond(403,{"error":"Invalid local host"});return
            if self.path=="/":self.respond(200,self.server.page,"text/html; charset=utf-8")
            elif self.path=="/api/state" and self.has_token(): self.respond(200,desk.status())
            else:self.respond(404,{"error":"Unknown local endpoint"})

        def do_POST(self):
            if (not self.verify_peer() or self.headers.get_all("Origin")!=["http://"+self.server.host] or
                not self.has_token() or self.headers.get_all("Content-Type")!=["application/json"]):
                self.respond(403,{"error":"Invalid local request"});return
            lengths=self.headers.get_all("Content-Length") or []
            if len(lengths)!=1 or not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0])>3 or not 0<int(lengths[0])<=128:
                self.respond(400,{"error":"Invalid request size"});return
            try:data=json.loads(self.rfile.read(int(lengths[0])))
            except (ValueError,TypeError,RecursionError):
                self.respond(400,{"error":"Invalid JSON"});return
            if self.path=="/api/launch" and isinstance(data,dict) and set(data)=={"recipe_sha256"} and isinstance(data["recipe_sha256"],str):
                result=desk.launch(data["recipe_sha256"])
            elif self.path=="/api/stop" and data=={}:
                result=desk.stop()
            else:self.respond(400,{"error":"Unknown request"});return
            self.respond(202 if result else 409,{"accepted":result})

    srv=HTTPServer(("127.0.0.1",port),Handler)
    srv.host=f"127.0.0.1:{srv.server_port}"
    srv.page=desk.page()
    return srv


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("recipe",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--windows-guard",type=Path)
    p.add_argument("--arm",action="store_true",help="allow the GUI to run this exact trusted recipe")
    a=p.parse_args(argv)
    try:desk=Desk(a.recipe,a.out,a.windows_guard,a.arm)
    except (ValueError,OSError) as exc:p.exit(2,str(exc)+"\n")
    with server_for(desk) as srv:
        print(f"http://{srv.host}/#train",flush=True)
        try:srv.serve_forever()
        except KeyboardInterrupt:
            if desk.thread is not None and desk.thread.is_alive():
                desk.thread.join(.4)
                desk.stop()
                desk.thread.join()

if __name__=="__main__":
    main()
