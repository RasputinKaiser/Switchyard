"""Read-only, bounded dense SafeTensors comparison. No pickle or model loader."""
import hashlib
import json
import math
import struct
from pathlib import Path
from .replay import need, object_keys

# SafeTensors offset validation also covers known dense formats we do not compare.
WIDTH = {"BOOL":1,"U8":1,"I8":1,"F8_E4M3":1,"F8_E5M2":1,"I16":2,"U16":2,
         "BF16":2,"F16":2,"I32":4,"U32":4,"F32":4,"F64":8,"I64":8,"U64":8}
FLOAT = {"F16":"e","BF16":"H","F32":"f","F64":"d"}
CHUNK = 65536


def header(f):
    size = f.seek(0,2)
    f.seek(0)
    raw = f.read(8)
    need(len(raw) == 8, "short SafeTensors file")
    n, = struct.unpack("<Q",raw)
    need(2 <= n <= min(size-8, 16*1024*1024), "invalid SafeTensors header length")
    buf = f.read(n)
    need(buf.startswith(b"{"), "invalid SafeTensors JSON prefix")
    h = json.loads(buf,object_pairs_hook=object_keys)
    need(isinstance(h,dict) and len(h) <= 100000, "invalid tensor table")
    meta = h.pop("__metadata__", {})
    need(isinstance(meta,dict) and all(isinstance(v,str) for v in meta.values()), "invalid metadata")
    tensors = {}
    for key, spec in h.items():
        need(len(key) <= 1024 and isinstance(spec,dict), "invalid tensor entry")
        typ, dims, off = spec.get("dtype"), spec.get("shape"), spec.get("data_offsets")
        need(isinstance(typ,str) and typ in WIDTH, "unsupported file dtype: "+str(typ))
        need(isinstance(dims,list) and len(dims)<=32 and all(type(d) is int and 0<=d<=size for d in dims),
             "invalid tensor dimensions")
        need(isinstance(off,list) and len(off)==2 and all(type(i) is int for i in off),
             "invalid offsets")
        a,b=off
        need(0<=a<=b<=size-8-n and b-a==math.prod(dims)*WIDTH[typ], "bad tensor span")
        tensors[key]=(typ,tuple(dims),a,b)
    prev=0
    for a,b in sorted((a,b) for _,_,a,b in tensors.values()):
        need(a==prev,"overlap or gap between tensor spans")
        prev=b
    need(prev==size-8-n,"unreferenced file payload")
    return 8+n,tensors


def fingerprint(f):
    h=hashlib.sha256()
    f.seek(0)
    for block in iter(lambda:f.read(1024*1024),b""):
        h.update(block)
    return h.hexdigest()


def values(f,typ,n):
    buf=f.read(n*WIDTH[typ])
    need(len(buf)==n*WIDTH[typ],"tensor changed or truncated during read")
    for v, in struct.iter_unpack("<"+FLOAT[typ],buf):
        yield struct.unpack("<f",struct.pack("<I",v<<16))[0] if typ=="BF16" else v


def stats(f,g,ta,tb,count):
    da,aa,bb,ab,changed,peak=0.,0.,0.,0.,0,0.
    if ta not in FLOAT or tb not in FLOAT:
        return {"status":"unsupported comparison dtype"}
    for i in range(0,count,CHUNK):
        n=min(CHUNK,count-i)
        for a,b in zip(values(f,ta,n),values(g,tb,n)):
            if not (math.isfinite(a) and math.isfinite(b)) or max(abs(a),abs(b))>1e140:
                return {"status":"non-finite or out-of-range values"}
            d=b-a
            da+=d*d
            aa+=a*a
            bb+=b*b
            ab+=a*b
            changed+=a!=b
            peak=max(peak,abs(d))
    return {"status":"changed" if changed else "unchanged", "parameters":count, "changed":changed,
            "l2":math.sqrt(da), "relative_l2":math.sqrt(da)/math.sqrt(aa) if aa else None,
            "cosine":max(-1.,min(1.,ab/(math.sqrt(aa)*math.sqrt(bb)))) if aa and bb else None,
            "max_abs_delta":peak}


def compare(baseline,candidate):
    paths=list(map(Path,(baseline,candidate)))
    need(all(p.suffix.lower()==".safetensors" for p in paths),"only .safetensors is supported")
    with paths[0].open("rb") as f,paths[1].open("rb") as g:
        af,a=header(f)
        bf,b=header(g)
        hashes=[fingerprint(x) for x in (f,g)]
        rows=[]
        for k in sorted(a.keys()|b.keys()):
            row={"name":k}
            if k not in a: row["status"]="added"
            elif k not in b: row["status"]="removed"
            else:
                at,ad,ai,_=a[k]
                bt,bd,bi,_=b[k]
                row.update(shape=list(ad),baseline_dtype=at,candidate_dtype=bt)
                if ad!=bd: row.update(status="shape mismatch",candidate_shape=list(bd))
                else:
                    f.seek(af+ai)
                    g.seek(bf+bi)
                    row.update(stats(f,g,at,bt,math.prod(ad)))
            rows.append(row)
        need(hashes==[fingerprint(x) for x in (f,g)],"checkpoint changed during comparison")
    return dict(schema="switchyard.atlas/v1",baseline_checkpoint=hashes[0],
                candidate_checkpoint=hashes[1],tensors=rows)
