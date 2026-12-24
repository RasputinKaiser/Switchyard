"""Render the offline GUI and join scores to identical checkpoint bytes."""
import json
from pathlib import Path
from .replay import need

WEB = Path(__file__).with_name("web")

def bundle(replay, atlas):
    matches = [(r["baseline_checkpoint"], r["candidate_checkpoint"]) ==
               (atlas["baseline_checkpoint"], atlas["candidate_checkpoint"])
               for r in replay["scores"]] if atlas else []
    return dict(schema="switchyard.bundle/v1", replay=replay, atlas=atlas, score_matches=matches)

def render(data, output, json_output=None):
    output = Path(output)
    need(output.suffix.lower() == ".html", "output must be an .html path")
    if json_output is not None:
        json_output = Path(json_output)
        need(json_output.suffix.lower() == ".json", "bundle output must end in .json")
        need(not json_output.exists(), "bundle output already exists")
    raw = json.dumps(data, allow_nan=False, separators=(",", ":"))
    need(len(raw.encode()) <= 16*1024*1024, "bundle exceeds 16 MiB")
    html = (WEB/"layout.html").read_text(encoding="utf-8")
    for name, marker in [("style.css", "STYLES"), ("app.js","SCRIPT")]:
        html = html.replace("/* SWITCHYARD_"+marker+" */", (WEB/name).read_text(encoding="utf-8"),1)
    html = html.replace("/* SWITCHYARD_DATA */",raw.replace("<","\\u003c"),1)
    with output.open("x", encoding="utf-8") as f:
        f.write(html)
    if json_output is not None:
        with json_output.open("x",encoding="utf-8") as f:
            f.write(raw+"\n")
    print(f"Wrote {output}")
