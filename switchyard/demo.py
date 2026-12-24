"""Create a deterministic synthetic replay and two tiny real SafeTensors files."""
import argparse
import hashlib
import json
import struct
from pathlib import Path


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def tensorfile(path, weights):
    h, data = {}, bytearray()
    for name, values in weights.items():
        off = len(data)
        data.extend(struct.pack("<" + "f" * len(values), *values))
        h[name] = dict(dtype="F32", shape=[len(values)], data_offsets=[off, len(data)])
    raw = json.dumps(h, separators=(",", ":")).encode()
    raw += b" " * (-len(raw) % 8)
    path.write_bytes(struct.pack("<Q", len(raw)) + raw + data)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make(out, write_weights=True):
    out.mkdir(parents=True,exist_ok=True)
    a = {"encoder.weight":[.1,.1,.1,.1], "recovery.weight":[.1,.2,.3,.4],
         "return.weight":[.1,-.1,.1,-.1]}
    b = {"encoder.weight":a["encoder.weight"], "recovery.weight":[.8,-.2,.4,.1],
         "return.weight":[.09,-.12,.11,-.1]}
    if write_weights:
        a_id = tensorfile(out/"baseline.safetensors", a)
        b_id = tensorfile(out/"candidate.safetensors", b)
    else:
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            a_id, b_id = tensorfile(Path(t)/"a", a), tensorfile(Path(t)/"b", b)
    def f(t,x,z,action,c=0):
        return dict(tick=t,x=x,z=z,action=action,contacts=c,view=digest(f"{t},{x},{z},{action}"))
    p = [f(0,0,0,"observe"), f(10,0,-1,"advance"), f(20,0,-1,"probe",1)]
    paths = [("left",True,[f(30,-1,-1,"left",1),f(40,-1,-2.8,"advance",1),f(50,0,-2.8,"recenter",1)]),
             ("right",False,[f(30,1,-1,"right",1),f(40,1,-1.4,"advance",4),f(50,1,-1.4,"stop",4)]),
             ("hold",False,[f(30,0,-1,"hold",1),f(50,0,-1,"hold",1)])]
    def score(name,before,after,n):
        return dict(name=name, baseline=dict(passed=before,total=n,split=digest(name),checkpoint=a_id),
                    candidate=dict(passed=after,total=n,split=digest(name),checkpoint=b_id))
    result = dict(schema="switchyard.replay/v1", scenario="Loading yard / left bypass", evidence="synthetic",
                  initial_state=digest("demo start"),source=digest("synthetic yard v1"),branch_tick=20,
                  branches=[dict(arm=name,completed=success,status="complete",frames=p+frames)
                            for name,success,frames in paths],
                  scores=[score("New recovery skill",9,15,24),score("Earlier return skill",22,21,24)])
    (out/"yard.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("directory",type=Path)
    p.add_argument("--receipt-only",action="store_true")
    args=p.parse_args()
    make(args.directory,not args.receipt_only)
