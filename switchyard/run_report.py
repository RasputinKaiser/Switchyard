"""Generate a readable local training summary without copying raw logs or weights."""
from html import escape
import json
from pathlib import Path
from .replay import need, read_receipt
from .report import WEB

NAMES={"pretrain":"Pretraining","posttrain":"Post-training","rl":"Reinforcement learning"}
STATE={"complete":"Finished","running":"Running","failed":"Stopped by an error","stopped":"Stopped by operator"}

def make_run_report(root,out):
    root=Path(root)
    out=Path(out)
    need(out.suffix.lower()==".html","report filename must end in .html")
    run=read_receipt(root/"run.json")
    need(run.get("schema")=="switchyard.run/v1" and run.get("status") in STATE,"invalid run receipt")
    events=[]
    with (root/"events.jsonl").open("rb") as f:
        buf=f.read(4*1024*1024+1)
        need(len(buf)<=4*1024*1024,"training event log too large")
        for line in buf.splitlines():events.append(json.loads(line))
    def text(x):return escape(str(x),quote=True)
    stages=run["stages"]
    need(isinstance(stages,list) and len(stages)<=3,"invalid stage list")
    rows=[]
    prior=None
    links=0
    for stage in stages:
        key=stage["kind"]
        name=NAMES[key]
        need(stage["status"] in STATE,"invalid stage status")
        init=stage.get("input_checkpoint_sha256")
        if prior and init==prior:links+=1
        prior=stage.get("checkpoint_sha256")
        note=""
        metrics=root/key/"metrics.json"
        if metrics.is_file() and metrics.resolve().is_relative_to(root.resolve()):
            m=read_receipt(metrics)
            if m.get("evidence")=="synthetic_cpu_smoke":
                label={"mean_reward":"Mean training reward","mean_cross_entropy":"Mean training loss"}.get(m.get("metric"),"Training metric")
                note="<p>"+text(label)+": "+text(round(m["first_80"],3))+" → "+text(round(m["last_80"],3))+" (first to last 80 training updates).</p>"
        rows.append(f'<article class="score"><h3>{name}</h3><p>{STATE[stage["status"]]}</p>{note}'
                    f'<details><summary>Checkpoint and logs</summary><p>Input: <code class="fingerprint">{text(init or "None")}</code></p>'
                    f'<p>Output: <code class="fingerprint">{text(prior or "Not recorded")}</code></p><p>Local logs: {key}/stdout.log, {key}/stderr.log</p></details></article>')
    tr=[]
    for e in events:
        kind=e.get("event")
        if kind=="resource_sample":
            snap=e.get("snapshot",{})
            if "free_gib" in snap: desc=f"Free disk {snap['free_gib']:.2f} GiB"
            else:desc="Resource sample"
        else:
            desc={"run_started":"Run started","stage_started":"Stage started","stage_finished":"Stage finished",
                  "run_finished":"Run finished","run_ended":"Run stopped","gpu_preflight":"GPU readiness checked"}.get(kind,"Recorded event")
        tr.append(f'<tr><td>{text(e.get("elapsed_seconds",""))}</td><td>{text(NAMES.get(e.get("stage"),"Whole run"))}</td><td>{text(desc)}</td></tr>')
    css=(WEB/"style.css").read_text()
    duration=events[-1].get("elapsed_seconds",0) if events else 0
    finished=sum(s.get("status")=="complete" for s in stages)
    content=f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>Training run · Switchyard</title><style>{css}</style></head><body>
<a class="skip" href="#main">Skip to run summary</a><header class="mast"><div class="shell mast-inner"><div class="brand">Switchyard</div><nav aria-label="Run sections"><a href="#stages">Stages</a><a href="#timing">Timing</a></nav></div></header>
<main id="main" class="shell"><section class="topline"><div><h1>{text(run["architecture"])}</h1><p>{STATE[run["status"]]}. See which stages ran and where each checkpoint came from.</p></div><span class="tag">{text(run['device']).upper()}</span></section>
<div class="summary"><div class="metric"><span>Stages finished</span><strong>{finished} / 3</strong></div><div class="metric"><span>Recorded checkpoint links</span><strong>{links}</strong></div><div class="metric"><span>Time elapsed</span><strong>{text(duration)} s</strong></div><div class="metric"><span>Held-out score</span><strong>Not linked</strong></div></div>
<section id="stages" class="section"><div class="section-heading"><div><h2>How the run went</h2><p>Training metrics are not held-out evaluation scores.</p></div></div><article class="panel"><div class="panel-head"><h3>Stages</h3></div>{''.join(rows)}{'<p class="notice">'+text(run['error'])+'</p>' if run.get('error') else ''}</article></section>
<section id="timing" class="section"><div class="section-heading"><div><h2>What happened when</h2><p>The clock starts at launch. Exact logs stay in the run directory.</p></div></div><div class="panel table-wrap"><table><thead><tr><th scope="col">Seconds</th><th scope="col">Stage</th><th scope="col">Event</th></tr></thead><tbody>{''.join(tr)}</tbody></table></div></section>
<footer>SWITCHYARD <span>Local training evidence · No network needed</span></footer></main></body></html>"""
    with out.open("x",encoding="utf-8") as f:f.write(content)
    return out
