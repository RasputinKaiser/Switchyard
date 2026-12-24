import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from switchyard.local_desk import Desk, server_for
from switchyard.pipeline import write_json

class DeskTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.out=Path(self.tmp.name).resolve()/"run"
        self.desk=Desk(Path("examples/training.json"),self.out,armed=True)
        self.srv=server_for(self.desk)
        self.thread=threading.Thread(target=self.srv.serve_forever,daemon=True);self.thread.start()
    def tearDown(self):
        self.srv.shutdown();self.srv.server_close();self.thread.join();self.tmp.cleanup()
    def send(self,method,path,body=None,changes=None):
        headers={"Host":self.srv.host,"X-Switchyard-Session":self.desk.token}
        if method=="POST":headers.update({"Origin":"http://"+self.srv.host,"Content-Type":"application/json"})
        headers.update(changes or {})
        c=http.client.HTTPConnection("127.0.0.1",self.srv.server_port,timeout=6)
        try:
            c.request(method,path,body=None if body is None else json.dumps(body),headers=headers)
            r=c.getresponse();return r.status,r.read()
        finally:c.close()
    def test_preview_is_read_only(self):
        code,page=self.send("GET","/")
        self.assertEqual(code,200)
        self.assertIn(self.desk.token.encode(),page)
        self.assertIn(b"connect-src 'self'",page)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.send("GET","/api/state")[0],200)
        self.assertEqual(self.send("GET","/api/state",changes={"X-Switchyard-Session":"bad"})[0],404)
    def test_denies_cross_origin_and_arbitrary_recipe(self):
        request={"recipe_sha256":self.desk.pin}
        self.assertEqual(self.send("POST","/api/launch",request,{"Origin":"https://elsewhere.invalid"})[0],403)
        self.assertEqual(self.send("POST","/api/launch",request,{"Host":"elsewhere.invalid"})[0],403)
        self.assertEqual(self.send("POST","/api/launch",request,{"X-Switchyard-Session":"bad"})[0],403)
        self.assertEqual(self.send("POST","/api/launch",{"recipe_sha256":"0"*64})[0],409)
        self.assertEqual(self.send("POST","/api/launch",{"path":"other.json"})[0],400)
        self.assertFalse(self.out.exists())
    def test_arming_is_required_and_launch_is_one_use(self):
        request={"recipe_sha256":self.desk.pin}
        self.desk.armed=False
        self.assertEqual(self.send("POST","/api/launch",request)[0],409)
        self.desk.armed=True
        with patch("switchyard.local_desk.pipeline") as run:
            self.assertEqual(self.send("POST","/api/launch",request)[0],202)
            self.desk.thread.join()
            run.assert_called_once_with(self.desk.plan,self.out,True,None)
            self.assertEqual(self.send("POST","/api/launch",request)[0],409)
            self.assertEqual(self.send("POST","/api/stop",{})[0],409)
    def test_atomic_receipt_retries_only_windows_sharing_errors(self):
        original=Path.replace
        n=0
        def sometimes(tmp,new):
            nonlocal n
            n+=1
            if n==1:
                e=PermissionError("temporarily busy")
                e.winerror=32
                raise e
            return original(tmp,new)
        path=self.out.parent/"latest.json"
        with patch.object(Path,"replace",sometimes):
            write_json(path,{"status":"complete"})
        self.assertEqual(n,2)
        self.assertEqual(json.loads(path.read_text()),{"status":"complete"})
