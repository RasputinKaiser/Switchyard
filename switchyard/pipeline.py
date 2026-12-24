"""Run trusted, opt-in Python recipes with local checkpoints and machine-readable evidence."""
import contextlib
import datetime as dt
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
from .atlas import fingerprint, header
from .replay import need, read_receipt, sha, string

STAGES=("pretrain","posttrain","rl")
RESERVE=25.6

def read_plan(path):
    d=read_receipt(path)
    need(isinstance(d,dict) and d.get("schema")=="switchyard.pipeline/v1","invalid pipeline schema")
    string(d.get("architecture"),"architecture")
    sha(d.get("dataset_sha256"),"dataset")
    need(type(d.get("seed")) is int and 0<=d["seed"]<2**31,"invalid seed")
    need(d.get("device") in ("cpu","cuda"),"choose cpu or cuda")
    stages=d.get("stages")
    need(isinstance(stages,list) and len(stages)==3,"need pretrain, posttrain, and rl")
    for key,s in zip(STAGES,stages):
        need(isinstance(s,dict) and s.get("kind")==key,"incorrect stage order")
        argv=s.get("args")
        need(isinstance(argv,list) and 1<=len(argv)<=64 and
             all(isinstance(a,str) and 0<len(a)<=2048 and chr(0) not in a for a in argv),"invalid argv")
        need(type(s.get("seconds")) is int and 1<=s["seconds"]<=3600,"invalid stage timeout")
    return d

def doctor(path):
    row=dict(platform=sys.platform,python=sys.version.split()[0],free_gib=shutil.disk_usage(path).free/2**30,
             gpu=[],gpu_reason="nvidia-smi not available")
    tool=shutil.which("nvidia-smi")
    if tool:
        try:
            r=subprocess.run([tool,"--query-gpu=name,memory.total,memory.used,utilization.gpu","--format=csv,noheader,nounits"],
                             capture_output=True,text=True,timeout=4,check=True)
            for line in r.stdout.splitlines():
                n,total,used,util=(x.strip() for x in line.split(","))
                row["gpu"].append(dict(name=n,total_mib=int(total),used_mib=int(used),utilization_pct=int(util)))
            row["gpu_reason"]=None if row["gpu"] else "no devices reported"
        except (OSError,ValueError,subprocess.SubprocessError):
            row.update(gpu=[],gpu_reason="NVIDIA telemetry failed")
    return row

def check_cuda(guard,root,budget):
    need(sys.platform=="win32" and guard and Path(guard).is_file() and Path(guard).suffix.lower()==".ps1",
         "CUDA requires the explicit local Windows workload guard")
    host=doctor(root)
    need(host["free_gib"]>=RESERVE,"below 25.6 GiB CUDA free-space reserve")
    need(bool(host["gpu"]),"no working NVIDIA device")
    r=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-File",str(Path(guard).resolve()),
                      "-WindowSeconds",str(budget),"-Json"],capture_output=True,text=True,timeout=10,check=True)
    v=json.loads(r.stdout)
    delay=v.get("secondsUntilQwen")
    need(v.get("gpuWindow",{}).get("status")=="clear at check" and v.get("qwenState")=="Ready" and
         type(delay) in (int,float) and delay>=budget+45 and
         all(v.get(k) is False for k in ("pause","gpuHealthHold","godotRunning")),"Windows workload guard denied CUDA")
    return host

@contextlib.contextmanager
def lease(device):
    if device=="cpu":
        yield
        return
    need(sys.platform=="win32","this CUDA bridge runs on Windows")
    import ctypes as c
    from ctypes import wintypes as w
    k=c.WinDLL("kernel32",use_last_error=True)
    k.CreateMutexW.argtypes=[w.LPVOID,w.BOOL,w.LPCWSTR]
    k.CreateMutexW.restype=w.HANDLE
    for name,args in (("WaitForSingleObject",[w.HANDLE,w.DWORD]),("ReleaseMutex",[w.HANDLE]),("CloseHandle",[w.HANDLE])):
        fn=getattr(k,name);fn.argtypes=args;fn.restype=w.DWORD
    m=k.CreateMutexW(None,False,"Local\\CedarNativeE2E")
    need(m,"could not create GPU lease")
    status=k.WaitForSingleObject(m,0)
    try:
        need(status==0,"GPU lease occupied or abandoned; check the workstation")
        yield
    finally:
        if status in (0,128): k.ReleaseMutex(m)
        k.CloseHandle(m)

def digest_checkpoint(path):
    need(path.resolve()==path and path.is_file(),"stage did not write a local checkpoint.safetensors")
    with path.open("rb") as f:
        header(f)
        return fingerprint(f)

def write_json(path,d):
    t=path.with_suffix(".new")
    t.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    t.replace(path)

def pipeline(d,root,execute=False,guard=None):
    if not execute:
        return dict(status="preview",device=d["device"],architecture=d["architecture"],
                    stages=list(STAGES),processes_started=0)
    root=Path(root).resolve()
    root.mkdir(exist_ok=False)
    start=time.monotonic()
    run=dict(schema="switchyard.run/v1",status="running",architecture=d["architecture"],seed=d["seed"],
             device=d["device"],dataset_sha256=d["dataset_sha256"],stages=[])
    def event(kind,**fields):
        e=dict(event=kind,utc=dt.datetime.now(dt.timezone.utc).isoformat(),elapsed_seconds=round(time.monotonic()-start,6),**fields)
        with (root/"events.jsonl").open("a",encoding="utf-8") as f:f.write(json.dumps(e,allow_nan=False)+"\n")
        write_json(root/"run.json",run)
    event("run_started")
    previous=None
    input_sha=None
    try:
        with lease(d["device"]):
            if d["device"]=="cuda":
                event("gpu_preflight",snapshot=check_cuda(guard,root,sum(x["seconds"] for x in d["stages"])+20))
            for i,s in enumerate(d["stages"]):
                k=s["kind"]
                left=sum(x["seconds"] for x in d["stages"][i:])+15
                need(not (root/"STOP").exists(),"operator requested stop")
                if d["device"]=="cuda": check_cuda(guard,root,left)
                step=root/k;step.mkdir()
                r=dict(kind=k,status="running",input_checkpoint_sha256=input_sha)
                run["stages"].append(r);event("stage_started",stage=k)
                allowed={"PATH","SYSTEMROOT","WINDIR","TEMP","TMP","TMPDIR","LOCALAPPDATA","APPDATA","HOME","USERPROFILE","LANG","VIRTUAL_ENV","PYTHONPATH"}
                env={x:y for x,y in os.environ.items() if x.upper() in allowed}
                env.update(SWITCHYARD_STAGE=k,SWITCHYARD_OUTPUT=str(step),SWITCHYARD_DEVICE=d["device"],
                   SWITCHYARD_SEED=str(d["seed"]),SWITCHYARD_INPUT_CHECKPOINT=str(previous) if previous else "",
                   SWITCHYARD_DATASET_SHA256=d["dataset_sha256"],PYTHONUNBUFFERED="1")
                if d["device"]=="cpu":env["CUDA_VISIBLE_DEVICES"]="-1"
                deadline=time.monotonic()+s["seconds"]
                with (step/"stdout.log").open("xb") as a,(step/"stderr.log").open("xb") as b:
                    with subprocess.Popen([sys.executable,*s["args"]],stdin=subprocess.DEVNULL,stdout=a,stderr=b,
                                          env=env,shell=False,start_new_session=os.name!="nt",
                                          creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as proc:
                        sample=time.monotonic()
                        try:
                            while proc.poll() is None:
                                now=time.monotonic()
                                need(not (root/"STOP").exists(),"operator requested stop")
                                need(now<deadline,"stage time limit reached")
                                need(max(os.fstat(a.fileno()).st_size,os.fstat(b.fileno()).st_size)<=64*1024**2,
                                     "a stage log exceeds the 64 MiB limit")
                                if now>=sample:
                                    snap=check_cuda(guard,root,max(1,int(deadline-now))) if d["device"]=="cuda" else {
                                           "free_gib":shutil.disk_usage(root).free/2**30}
                                    event("resource_sample",stage=k,snapshot=snap)
                                    sample=now+15
                                try:proc.wait(timeout=.15)
                                except subprocess.TimeoutExpired:pass
                            r["exit_code"]=proc.returncode
                            need(proc.returncode==0,f"{k} exited with code {proc.returncode}; see stage logs")
                        finally:
                            if proc.poll() is None:
                                if os.name=="nt":
                                    # PID belongs to the live subprocess launched above, not a user-supplied PID.
                                    try:
                                        subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],
                                                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=4)
                                    except (OSError,subprocess.TimeoutExpired):pass
                                    if proc.poll() is None:proc.kill()
                                else:
                                    try:os.killpg(proc.pid,signal.SIGKILL)
                                    except ProcessLookupError:pass
                                proc.wait()
                checkpoint=step/"checkpoint.safetensors"
                result=digest_checkpoint(checkpoint)
                if previous:need(digest_checkpoint(previous)==input_sha,"stage modified its input checkpoint")
                r.update(status="complete",checkpoint_sha256=result)
                previous,input_sha=checkpoint,result
                event("stage_finished",stage=k,checkpoint_sha256=result)
        run["status"]="complete"
        event("run_finished")
    except (Exception,KeyboardInterrupt) as e:
        run["status"]="stopped" if isinstance(e,KeyboardInterrupt) or (root/"STOP").exists() else "failed"
        run["error"]=str(e) or "interrupted"
        if run["stages"] and run["stages"][-1]["status"]=="running":
            run["stages"][-1]["status"]=run["status"]
        event("run_ended",status=run["status"],reason=run["error"])
    return run
