"""Review a candidate using replay evidence and independently read checkpoint files.

A result is a recommendation to a person, not a state transition. This module
checks structure and byte bindings. The caller remains responsible for trusting
the evaluator, held-out split, and declared evidence class.
"""
import hashlib
import json
from pathlib import Path

from .pipeline import digest_checkpoint
from .replay import audit, need, read_receipt, sha, string

SCHEMA = "switchyard.review/v1"
POLICY = "switchyard.review-policy/v1"

def check(i, label, status, detail):
    return dict(id=i, label=label, status=status, detail=detail)


def read_policy(path):
    if path is None:
        return None
    raw = read_receipt(path)
    need(isinstance(raw, dict) and set(raw)=={"schema", "gain", "retain"} and raw["schema"]==POLICY,
         "invalid review policy schema")
    names = set()
    required = []
    for role, limit in (("gain","min_gain_pp"),("retain","max_loss_pp")):
        rows = raw[role]
        need(isinstance(rows,list) and 1 <= len(rows) <= 25, f"need review policy {role} rows")
        for row in rows:
            need(isinstance(row,dict) and set(row)=={"name","split",limit}, "invalid review policy row")
            name = string(row["name"], "metric name")
            need(name not in names, f"duplicate metric: {name}")
            names.add(name)
            value = row[limit]
            need(type(value) is int and (1 if role=="gain" else 0) <= value <= 100,
                 f"{limit} must be a whole percentage-point threshold")
            required.append(dict(name=name, role=role, split=sha(row["split"],"frozen split"), threshold_pp=value))
    return required


def review(receipt_path, baseline=None, candidate=None, policy=None):
    replay = audit(read_receipt(receipt_path))
    config = read_policy(policy)
    need(bool(baseline)==bool(candidate), "pass both --baseline and --candidate")
    checks = [check("aligned_replay","Aligned replay","pass","The inputs and state match through the replay fork.")]
    evidence_ok = replay["evidence"] == "simulator-policy"
    checks.append(check("evidence_class","Policy evidence","pass" if evidence_ok else "fail",
                        "Declared simulator policy evidence." if evidence_ok else
                        "Synthetic and scripted replays are useful diagnostics, not promotion evidence."))
    checks.append(check("policy","Review policy","pass" if config else "missing",
                        "Both gain and retention metrics declare frozen split fingerprints." if config else
                        "Supply a review policy with gain and retention thresholds."))
    checkpoint = None
    if baseline:
        b = digest_checkpoint(Path(baseline).resolve())
        c = digest_checkpoint(Path(candidate).resolve())
        checkpoint = dict(baseline=b, candidate=c)
        checks.append(check("checkpoint","Checkpoint bytes","pass" if b != c else "fail",
                            "Baseline and candidate are distinct checkpoint files." if b != c else
                            "Baseline and candidate have identical bytes."))
    else:
        checks.append(check("checkpoint","Checkpoint bytes","missing","Supply both local checkpoint files."))
    by_name = {}
    for row in replay["scores"]:
        name = row["name"]
        need(name not in by_name,f"duplicate score: {name}")
        by_name[name] = row
    results = []
    for r in config or []:
        name, role, threshold = r["name"], r["role"], r["threshold_pp"]
        row = by_name.get(name)
        if row is None:
            results.append(dict(**r,status="missing",detail="No matched evaluation for this metric."))
            continue
        num = 100 * (row["candidate"]-row["baseline"])
        acceptable = num >= (threshold if role=="gain" else -threshold)*row["total"]
        checkpoint_match = checkpoint and (row["baseline_checkpoint"],row["candidate_checkpoint"]) == (
            checkpoint["baseline"],checkpoint["candidate"])
        if row["split"] != r["split"]:
            status, detail = "fail", "Held-out split does not match the frozen policy."
        elif not checkpoint:
            status, detail = "missing", "Checkpoint bytes have not been supplied."
        elif not checkpoint_match:
            status, detail = "fail", "Evaluation does not bind to these exact checkpoint bytes."
        elif not acceptable:
            status, detail = "fail", "The candidate missed the declared threshold."
        else:
            status, detail = "pass", "Matched evaluation meets the declared threshold."
        results.append(dict(**r, total=row["total"], baseline=row["baseline"], candidate=row["candidate"],
                            delta_pp=row["delta_pp"],status=status,detail=detail))
    s = {r["status"] for r in checks+results}
    decision = "hold" if "fail" in s else "needs_evidence" if "missing" in s else "ready_for_review"
    canonical = json.dumps(config, allow_nan=False, separators=(",",":"), sort_keys=True).encode()
    return dict(schema=SCHEMA, decision=decision, can_promote=False, evidence_class=replay["evidence"],
                source=replay["source"], policy_sha256=hashlib.sha256(canonical).hexdigest() if config else None,
                checks=checks,results=results,checkpoint=checkpoint,
                note="Read-only decision aid. This checks structure and byte bindings, not independent evaluator authenticity.")
