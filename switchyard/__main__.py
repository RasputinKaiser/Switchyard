"""Command-line entry point: verify, compare, and render without a server."""
import argparse
import json
import tempfile
from pathlib import Path
from .atlas import compare
from .replay import audit, read_receipt
from .report import bundle, render

def main(argv=None):
    p = argparse.ArgumentParser(prog="switchyard")
    sub = p.add_subparsers(dest="op",required=True)
    for name in ("verify","report","demo"):
        s = sub.add_parser(name)
        if name != "demo": s.add_argument("receipt",type=Path)
        if name == "report":
            s.add_argument("--baseline",type=Path)
            s.add_argument("--candidate",type=Path)
        if name != "verify":
            s.add_argument("--out",type=Path,default=Path("report.html"))
            s.add_argument("--json",type=Path,help="export a matching GUI import bundle")
    s = sub.add_parser("atlas")
    s.add_argument("baseline",type=Path)
    s.add_argument("candidate",type=Path)
    args = p.parse_args(argv)
    try:
        if args.op == "demo":
            from .demo import make
            with tempfile.TemporaryDirectory(prefix="switchyard-") as t:
                d = Path(t)
                make(d)
                data = bundle(audit(read_receipt(d/"yard.json")), compare(d/"baseline.safetensors",d/"candidate.safetensors"))
                render(data,args.out,args.json)
        elif args.op == "verify":
            print(json.dumps(audit(read_receipt(args.receipt)),indent=2,allow_nan=False))
        elif args.op == "atlas":
            print(json.dumps(compare(args.baseline,args.candidate),indent=2,allow_nan=False))
        else:
            if bool(args.baseline) != bool(args.candidate):
                raise ValueError("pass both --baseline and --candidate")
            d = audit(read_receipt(args.receipt))
            a = compare(args.baseline,args.candidate) if args.baseline else None
            render(bundle(d,a),args.out,args.json)
    except (ValueError,OSError,TypeError,KeyError,OverflowError,RecursionError) as e:
        p.exit(2,f"switchyard: {e}\n")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
