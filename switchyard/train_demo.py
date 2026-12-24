"""Real gradient updates in a tiny synthetic training circuit, not Cedar training."""
import math
import os
import random
import struct
import json
from pathlib import Path
from .atlas import header
from .demo import tensorfile

def main():
    stage=os.environ["SWITCHYARD_STAGE"]
    if os.environ["SWITCHYARD_DEVICE"]!="cpu":
        raise ValueError("the miniature demo is CPU-only")
    out=Path(os.environ["SWITCHYARD_OUTPUT"])
    prev=os.environ["SWITCHYARD_INPUT_CHECKPOINT"]
    n=4
    w=[0.0]*(n*n)
    if prev:
        with Path(prev).open("rb") as h:
            offset,seen=header(h)
            if seen["model.transition"]!=("F32",(n*n,),0,4*n*n):
                raise ValueError("unexpected parent tensor")
            h.seek(offset)
            w=list(struct.unpack("<16f",h.read(4*n*n)))
    rng=random.Random(int(os.environ["SWITCHYARD_SEED"])+["pretrain","posttrain","rl"].index(stage))
    steps=320
    results=[]
    for i in range(steps):
        x=rng.randrange(n)
        row=w[x*n:(x+1)*n]
        exp=[math.exp(k-max(row)) for k in row]
        p=[z/sum(exp) for z in exp]
        target=(x+(2 if stage=="posttrain" else 1))%n
        if stage=="rl":
            # Contextual bandit, with sampled actions and a fixed local reward.
            action=rng.choices(range(n),weights=p)[0]
            reward=1.0 if action==(x+2)%n else -.2
            y,scale=action,.1*reward
            results.append(reward)
        else:
            y,scale=target,.12
            results.append(-math.log(p[y]))
        for j in range(n):w[x*n+j]+=scale*((j==y)-p[j])
    digest=tensorfile(out/"checkpoint.safetensors",{"model.transition":w})
    key="mean_reward" if stage=="rl" else "mean_cross_entropy"
    metrics=dict(evidence="synthetic_cpu_smoke",steps=steps,
                 metric=key,first_80=sum(results[:80])/80,last_80=sum(results[-80:])/80)
    (out/"metrics.json").write_text(json.dumps(metrics,indent=2)+"\n")
    print(json.dumps({"metrics":metrics,"checkpoint_sha256":digest}))

if __name__=="__main__":
    main()
