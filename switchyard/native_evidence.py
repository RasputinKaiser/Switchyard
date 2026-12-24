"""Import the native timing witness locally; this is not a replay/v1 adapter."""
import argparse
import base64
import hashlib
import json
import math
from pathlib import Path
import re

SCHEMA = "switchyard.native-comparison/v1"
FAMILIES = (("island-wing", "Island and wing"), ("offset-side-cap", "Offset barrier"))
STAGES = ("start", "approach", "probe", "retreat", "branch-start", "outward", "advance1", "advance2", "recenter", "settle-goal")
COUNTS = (0, 58, 18, 20, 0, 50, 41, None, 50, None)
SCOPE = ("Scripted Kin & Timber movement witnesses. These captures started independently and match within "
         "the native audit's tolerance, not byte identity. A contact tick is an engine tick where attempted "
         "movement was blocked; it is not a count of distinct collisions or wall-clock time. "
         "Frames are sampled camera stills, not video. You can draft a rerun plan, but cannot restore or fork these captures. "
         "This does not measure what Cedar learned.")
IMAGE_STAGES = (6, 8)
HEX = re.compile(r"[a-f\d]{64}", re.ASCII)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def safe(path):
    # Reject links, junctions, and other reparse points on the inspected path.
    for p in (path, *path.parents):
        st = p.lstat()
        require(not p.is_symlink() and not getattr(st, "st_file_attributes", 0) & 0x400,
                "native source or destination contains a link or reparse point")
    return path


def read(path, limit):
    safe(path)
    require(path.is_file(), "native input is not a regular file")
    with path.open("rb") as file:
        b = file.read(limit + 1)
    require(len(b) <= limit, "native receipt exceeds the import bound")
    return b


def sha(b):
    return hashlib.sha256(b).hexdigest()


def jd(b):
    return json.loads(b.decode("utf-8-sig"))


def integer(v):
    return type(v) is int and 0 <= v <= 100000


def finite(v):
    return type(v) in (int, float) and math.isfinite(v)


def digest(v):
    return type(v) is str and HEX.fullmatch(v) is not None


def row_state(row):
    s = row["state"]
    require(isinstance(s, list) and len(s) == 6 and all(map(finite, s)), "invalid native state")
    require(integer(s[3]) and integer(s[4]) and s[4] <= s[3], "invalid native ticks")
    return s


def arm(root, lane, grade, include_images):
    path = root / str(lane)
    b = read(path / "result.json", 100000)
    require(grade["evidence_sha256"] == sha(b), "native result does not match audit digest")
    require(grade["lane_ticks"] == lane and type(grade["goal_pass"]) is bool, "run does not match grade")
    rows = jd(b)
    require(type(rows) is list and len(rows) == len(STAGES), "incomplete native phases")
    states = [row_state(r) for r in rows]
    anchor, fork = states[0], states[4]
    require(anchor[3:5] == [0, 0], "invalid tick origin")
    require(0 < states[2][4] - states[1][4] <= 18, "missing scripted stall")
    out = []
    contacts = []
    last_frame = -1
    for i, (row, state) in enumerate(zip(rows, states)):
        count = COUNTS[i]
        if i == 7:
            count = lane - 41
        if i == 9:
            count = 88 - lane
        prev = states[i - 1] if i else anchor
        require(row["stage"] == STAGES[i] and state[3] - prev[3] == count, "native stages or logical ticks disagree")
        delta = state[4] - prev[4]
        require(0 <= delta <= count, "native contact count exceeds attempted movement")
        if i > 4:
            contacts.append(delta)
        f = row["frame"]
        require(integer(f["pass_frame"]) and f["pass_frame"] > last_frame, "unordered camera receipts")
        last_frame = f["pass_frame"]
        hashes = f["hashes"]
        require(set(hashes) == {"colour.png", "z.f32.zlib", "sensor.json"} and all(map(digest, hashes.values())),
                "invalid native packet digests")
        rec = dict(x=round(state[0]-anchor[0], 7), z=round(state[1]-anchor[1], 7),
                   contacts=max(0, state[4]-fork[4]), logical_ticks=state[3],
                   blocked_ticks=state[4], image_sha256=hashes["colour.png"], depth_sha256=hashes["z.f32.zlib"])
        if include_images and i in IMAGE_STAGES:
            payload = read(path / f"actor-frame{i}" / "colour.png", 2_500_000)
            hdr = payload[:24]
            require(hdr[:8] == bytes.fromhex("89504e470d0a1a0a") and hdr[12:16] == b"IHDR" and
                    int.from_bytes(hdr[16:20], "big") == 1280 and int.from_bytes(hdr[20:24], "big") == 720,
                    "unexpected camera PNG")
            require(sha(payload) == hashes["colour.png"], "native PNG does not match camera receipt")
            rec["image"] = "data:image/png;base64," + base64.b64encode(payload).decode("ascii")
        out.append(rec)
    error = math.hypot(out[-1]["x"], out[-1]["z"] + 2.973)
    require(contacts == grade["contacts"] and finite(grade["endpoint_error_m"]) and
            abs(error-grade["endpoint_error_m"]) <= 1e-6 and (sum(contacts) == 0 and error <= .045) == grade["goal_pass"],
            "endpoint or movement accounting does not match audit")
    result = dict(lane_ticks=lane, passed=grade["goal_pass"], contact_ticks=sum(contacts),
                  goal_error_m=round(grade["endpoint_error_m"], 7), result_sha256=sha(b))
    return result, out, states


def pair(root, family, title, images):
    raw = read(root / "audit.json", 25000)
    grade = jd(raw)
    require(grade["schema"] == "cedar.turn-timing-witness/v1" and grade["fixture"] == family and
            grade["matched_prefix"] is True and grade["timing_reversal_witnessed"] is True,
            "missing matching independent native timing audit")
    require(jd(read(root / "gpu-events.json", 25000)) == [], "native GPU event review required")
    e, er, es = arm(root, 82, grade["early"], images)
    l, lr, ls = arm(root, 88, grade["late"], images)
    require(all(math.dist(a[:2], b[:2]) < .005 and abs(a[2]-b[2]) < .1 and a[3:5] == b[3:5] and
                abs(a[5]-b[5]) < .01 for a, b in zip(es[:5], ls[:5])), "native prefix exceeds audit tolerance")
    require((e["passed"], l["passed"]) == ((False, True) if family == "island-wing" else (True, False)),
            "native result lacks expected reversal")
    return dict(id=family, title=title, audit_sha256=sha(raw), early=e, late=l,
                frames=[dict(stage=s, phase="prefix" if i <= 4 else "branch", early=a, late=b)
                        for i, (s, a, b) in enumerate(zip(STAGES, er, lr))])


def bundle(root, images=False):
    return dict(schema=SCHEMA, visibility="private-local", title="Kin & Timber turn timing",
                scope=SCOPE, labels={"early": "Turn earlier", "late": "Turn later"},
                comparison={"kind": "independent-matched-captures", "prefix_match": "within-tolerance",
                            "forkable": False, "plan_only": True, "learned": False,
                            "axis": "x lateral; negative z forward; metres relative to the first pose"},
                pairs=[pair(root / f"native-turn-timing-dec24-v1-family-{i}", f, t, images)
                       for i, (f, t) in enumerate(FAMILIES, 1)])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path, help="parent of the two independently audited native family folders")
    p.add_argument("output", type=Path, help="fresh JSON file in an ignored out directory")
    p.add_argument("--embed-stills", action="store_true", help="embed eight selected, hash-verified camera stills")
    args = p.parse_args()
    output = args.output.absolute()
    safe(output.parent)
    output = output.parent.resolve(strict=True) / output.name
    require("out" in output.parent.parts and output.suffix.lower() == ".json",
            "write native comparisons only into a local out directory")
    value = bundle(args.source.absolute(), args.embed_stills)
    data = json.dumps(value, indent=2, ensure_ascii=True, allow_nan=False).encode("ascii") + b"\n"
    require(len(data) <= 22_000_000, "bundle exceeds browser import limit")
    with output.open("xb") as f:
        f.write(data)
    print(f"{len(value['pairs'])} native comparisons; {len(data)} bytes; SHA-256 {sha(data)}")


if __name__ == "__main__":
    main()
