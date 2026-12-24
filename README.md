# Switchyard

**Replay the branch. Trace the change.** Switchyard pairs matched-start replays with Weight Atlas, a read-only view of what changed between two model checkpoints. It is for experiments where a successful retry is not enough: the older skill has to survive, the new skill must transfer, and the evidence has to tie back to the exact run.

## Try it

Open [the self-contained demo](examples/Switchyard.html) after downloading the file, or run with Python 3.10+ from a checkout:

```sh
python -m switchyard demo --out report.html --json bundle.json
```

Open **report.html** in a browser. No server, account, network connection, or Python packages needed. Start with the **Routing Desk**, where three synchronized strips line up the same move across left, right and hold. Jump to the decision point or play the three branches together. Open the map overlay for a top-down view, or check **The run at a glance** for held-out gains and regressions. In Weight Atlas, sort or filter tensors, select one for details, and compare the linked scores. **Import bundle** reads an exported JSON locally, without sending it anywhere. The demo is synthetic and ships no real checkpoints or private captures.

## Bring a run

```sh
python -m switchyard verify my-yard.json
python -m switchyard atlas baseline.safetensors candidate.safetensors
python -m switchyard report my-yard.json \
  --baseline baseline.safetensors --candidate candidate.safetensors \
  --out experiment.html --json experiment-bundle.json
```

Pass both checkpoints or neither. Output paths must be new. The report only marks a score as linked to the Atlas if its declared checkpoint digests both equal the actual file digests. Read [the receipt contract](docs/receipts.md) before writing an adapter.

### Boundaries

- The validator requires the same pre-branch ticks, positions, actions, contact counts and declared view fingerprints for left, right and hold. It rejects missing frames around the fork, mismatches, or a moving hold control. It does not authenticate an engine or infer unseen branches.
- Weight Atlas supports single-file dense F16, BF16, F32 and F64 tensors. It reports additions, removals, mismatched shapes, unsupported comparisons and non-finite data. No pickled checkpoints are loaded. This standard-library implementation prioritizes clarity and bounded memory; multi-billion parameter comparisons can take time.
- A matching held-out split hash and denominator mean the counts can be compared as provided, not that the scores are independently authenticated. A tensor delta accompanying a score gain does not show which edit caused the gain.
- The current integration is file-based. Switchyard is not a Kin & Timber capture plugin, a trainer, an OpenEval runner, or a weight editor. Use open-loop or matched scripted receipts first. An external collector and scorer can supply versioned inputs.
- Locally generated HTML and JSON can contain your scenario name, traces, score names and checkpoint hashes. Review them before sharing.

## Development

```sh
python -m unittest discover -s tests -v
node --check switchyard/web/app.js
```

The checked-in demo can be regenerated with `python -m switchyard demo --out /tmp/Switchyard.html` and compared byte-for-byte. Contributions should use synthetic fixtures and preserve the scoring and replay trust boundaries.

MIT licensed.

## Run a training recipe

Switchyard can preview and execute a trusted local Python recipe across pretraining, post-training, and reinforcement learning. The first example runs an actual small CPU gradient and contextual-bandit exercise. It is not Cedar, a production trainer, or evidence of practical continual learning.

```sh
python -m switchyard doctor
python -m switchyard train examples/training.json --out out/first
python -m switchyard train examples/training.json --out out/first --execute
python -m switchyard diagnose out/first
python -m switchyard run-report out/first --out out/training.html
python -m switchyard atlas out/first/pretrain/checkpoint.safetensors out/first/rl/checkpoint.safetensors --top 20
```

See the [training and monitoring contract](docs/training.md), including the Windows CUDA guard and how to map local video timestamps. Agent-facing commands produce JSON; run reports work with a keyboard and screen reader, without a server.

[Dispatch Desk workflow](docs/dispatch-desk.md) · [Private native comparisons](docs/native-evidence.md) · [Review and preflight](docs/review-workflow.md)
