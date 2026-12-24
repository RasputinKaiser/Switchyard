"""Command-line entry point: verify, compare, and render without a server."""
import argparse
import json
import tempfile
from pathlib import Path
from .atlas import compare
from .replay import audit, read_receipt
from .report import bundle, render
from .pipeline import doctor, pipeline, preflight, read_plan, recipe_fingerprint
from .replay import need, sha
from .review import review
from .run_report import make_run_report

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
    s.add_argument("--top",type=int,help="return only the top N relative tensor changes")
    q = sub.add_parser("doctor",help="inspect local runtime, disk and NVIDIA telemetry without launching training")
    q.add_argument("--path",type=Path,default=Path("."))
    q = sub.add_parser("preflight",help="check a recipe without launching processes or writing output")
    q.add_argument("plan",type=Path)
    q.add_argument("--out",type=Path,required=True)
    q.add_argument("--windows-guard",type=Path)
    q = sub.add_parser("review",help="view a read-only checkpoint review decision")
    q.add_argument("receipt",type=Path)
    q.add_argument("--baseline",type=Path)
    q.add_argument("--candidate",type=Path)
    q.add_argument("--policy",type=Path)
    q = sub.add_parser("train",help="preview or execute a trusted local pipeline recipe")
    q.add_argument("plan",type=Path)
    q.add_argument("--out",type=Path,default=Path("out/run"))
    q.add_argument("--execute",action="store_true",help="actually run trusted local Python stages")
    q.add_argument("--windows-guard",type=Path)
    q.add_argument("--expect-recipe-sha256",help="require the reviewed recipe fingerprint before execution")
    for name in ("diagnose","stop"):
        q=sub.add_parser(name)
        q.add_argument("directory",type=Path)
    q = sub.add_parser("run-report",help="render local training evidence as accessible HTML")
    q.add_argument("directory",type=Path)
    q.add_argument("--out",type=Path,required=True)
    args = p.parse_args(argv)
    try:
        if args.op == "doctor":
            print(json.dumps(doctor(args.path),indent=2))
        elif args.op == "preflight":
            print(json.dumps(preflight(read_plan(args.plan),args.out,args.windows_guard),indent=2,allow_nan=False))
        elif args.op == "review":
            print(json.dumps(review(args.receipt,args.baseline,args.candidate,args.policy),indent=2,allow_nan=False))
        elif args.op == "train":
            plan = read_plan(args.plan)
            if args.expect_recipe_sha256:
                expected = sha(args.expect_recipe_sha256,"expected recipe")
                need(recipe_fingerprint(plan)==expected,"recipe changed after preflight; review it again")
            result=pipeline(plan,args.out,args.execute,args.windows_guard)
            print(json.dumps(result,indent=2,allow_nan=False))
            if result["status"] in ("failed","stopped"):return 1
        elif args.op == "run-report":
            print(make_run_report(args.directory,args.out))
        elif args.op in ("diagnose","stop"):
            record=read_receipt(args.directory/"run.json")
            if record.get("schema")!="switchyard.run/v1":raise ValueError("not a Switchyard run directory")
            if args.op=="stop":
                if record["status"]!="running":raise ValueError("run is not active")
                (args.directory/"STOP").touch(exist_ok=True)
                record={"status":"stop_requested","note":"wait for the runner to confirm"}
            else:
                record["local_evidence"]={"timeline":"events.jsonl","stage_logs":"stdout.log / stderr.log",
                                          "stop_requested":(args.directory/"STOP").exists()}
            print(json.dumps(record,indent=2))
        elif args.op == "demo":
            from .demo import make
            with tempfile.TemporaryDirectory(prefix="switchyard-") as t:
                d = Path(t)
                make(d)
                data = bundle(audit(read_receipt(d/"yard.json")), compare(d/"baseline.safetensors",d/"candidate.safetensors"))
                render(data,args.out,args.json)
        elif args.op == "verify":
            print(json.dumps(audit(read_receipt(args.receipt)),indent=2,allow_nan=False))
        elif args.op == "atlas":
            result=compare(args.baseline,args.candidate)
            if args.top is not None:
                if not 1<=args.top<=1000:raise ValueError("--top must be between 1 and 1000")
                rows=result["tensors"]
                result["total_tensors"]=len(rows)
                result["tensors"]=sorted(rows,key=lambda r: (r.get("relative_l2") is None,
                    -(r.get("relative_l2") or 0),r["name"]))[:args.top]
            print(json.dumps(result,indent=2,allow_nan=False))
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
