"""Validate declared replay evidence, with no renderer or scorer dependency."""
import json
import math
import re
from pathlib import Path

ARMS = ("left", "right", "hold")
SHA = re.compile(r"[0-9a-f]{64}")
MAX_RECEIPT = 4 * 1024 * 1024


def need(condition, message):
    if not condition:
        raise ValueError(message)


def object_keys(pairs):
    out = {}
    for name, value in pairs:
        need(name not in out, f"duplicate key: {name}")
        out[name] = value
    return out


def read_receipt(path):
    with Path(path).open("rb") as f:
        raw = f.read(MAX_RECEIPT + 1)
    need(len(raw) <= MAX_RECEIPT, "receipt exceeds 4 MiB")
    return json.loads(raw, object_pairs_hook=object_keys)


def sha(val, field):
    need(isinstance(val, str) and SHA.fullmatch(val) is not None,
         f"{field} must be a lowercase SHA-256")
    return val


def string(val, field):
    need(isinstance(val, str) and 0 < len(val) <= 100, f"invalid {field}")
    return val


def num(n):
    return type(n) in (int, float) and -1e6 <= n <= 1e6


def audit(data):
    need(isinstance(data, dict) and data.get("schema") == "switchyard.replay/v1",
         "unsupported replay schema")
    scenario = string(data.get("scenario"), "scenario")
    evidence = data.get("evidence")
    need(evidence in ("synthetic", "simulator-scripted", "simulator-policy"),
         "evidence class must be explicit")
    source = sha(data.get("source"), "source")
    start = sha(data.get("initial_state"), "initial state")
    branch_tick = data.get("branch_tick")
    need(type(branch_tick) is int and branch_tick > 0, "invalid branch tick")
    branches = data.get("branches")
    need(isinstance(branches, list) and len(branches) == 3, "require exactly three arms")
    traces, reference, successful = {}, None, []
    for b in branches:
        need(isinstance(b, dict), "invalid branch record")
        name = b.get("arm")
        need(name in ARMS and name not in traces, "duplicate or unknown arm")
        need(b.get("status") == "complete" and type(b.get("completed")) is bool,
             f"{name}: incomplete or missing outcome")
        fs = b.get("frames")
        need(isinstance(fs, list) and 3 <= len(fs) <= 10000, f"{name}: invalid trace length")
        tick, contacts, prefix, normalized = -1, 0, [], []
        for f in fs:
            need(isinstance(f, dict), "invalid frame")
            next_tick, next_contacts = f.get("tick"), f.get("contacts")
            need(type(next_tick) is int and tick < next_tick <= 1_000_000_000, "ticks must increase")
            need(type(next_contacts) is int and contacts <= next_contacts <= 1_000_000_000,
                 "contact count must not go backwards")
            need(num(f.get("x")) and num(f.get("z")), "invalid position")
            view = sha(f.get("view"), "view")
            action = string(f.get("action"), "action")
            tick, contacts = next_tick, next_contacts
            if tick <= branch_tick:
                prefix.append((tick, f["x"], f["z"], contacts, view, action))
            normalized.append({k: f[k] for k in ("tick", "x", "z", "view", "action", "contacts")})
        need(fs[0]["tick"] == 0 and len(prefix) >= 2 and prefix[-1][0] == branch_tick
             and tick > branch_tick, "missing baseline, fork, or post-fork evidence")
        if reference is None:
            reference = prefix
        need(prefix == reference, f"{name}: pre-fork observation, action, or state mismatch")
        post_contacts = contacts - prefix[-1][3]
        if name == "hold":
            need(not b["completed"] and post_contacts == 0
                 and all(math.hypot(f["x"] - prefix[-1][1], f["z"] - prefix[-1][2]) <= .005
                         for f in normalized if f["tick"] > branch_tick),
                 "hold control moved, made contact, or claims completion")
        if name != "hold" and b["completed"] and not post_contacts:
            successful.append(name)
        traces[name] = dict(frames=normalized, completed=b["completed"], post_contacts=post_contacts)
    scores = []
    entries = data.get("scores", [])
    need(isinstance(entries, list) and len(entries) <= 50, "invalid score list")
    for row in entries:
        need(isinstance(row, dict), "invalid score row")
        name = string(row.get("name"), "score name")
        base, cand = row.get("baseline"), row.get("candidate")
        for obs in (base, cand):
            need(isinstance(obs, dict), "invalid score observation")
            sha(obs.get("split"), "held-out set")
            sha(obs.get("checkpoint"), "checkpoint")
            total, passed = obs.get("total"), obs.get("passed")
            need(type(total) is int and type(passed) is int and 0 <= passed <= total <= 10**9
                 and total > 0, "invalid score counts")
        need(base["total"] == cand["total"] and base["split"] == cand["split"],
             "eval sets and denominators must match")
        scores.append(dict(name=name, total=base["total"], baseline=base["passed"], candidate=cand["passed"],
                           split=base["split"], baseline_checkpoint=base["checkpoint"],
                           candidate_checkpoint=cand["checkpoint"],
                           delta_pp=100 * (cand["passed"] - base["passed"]) / base["total"]))
    return dict(schema="switchyard.audit/v1", scenario=scenario, evidence=evidence, source=source,
                initial_state=start, qualified=True, branch_tick=branch_tick,
                prefix_frames=len(reference), successful_branches=sorted(successful),
                traces=traces, scores=scores)
