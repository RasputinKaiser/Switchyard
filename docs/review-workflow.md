# Review and preflight

Switchyard never changes a production checkpoint from a review. It reports one of:

| Decision | Meaning |
| --- | --- |
| `hold` | A requirement failed. The existing checkpoint stays in place. |
| `needs_evidence` | One or more required artifacts or scores are missing. |
| `ready_for_review` | The supplied policy's checks passed. A person still needs to decide. |

`switchyard.review/v1` always sets `can_promote` to false. This first review
schema applies to exact-prefix replay receipts. Separately captured live runs
are not quietly upgraded to exact-prefix receipts.

## Compare local evidence

```text
python -m switchyard.demo out/review-demo
python -m switchyard review out/review-demo/yard.json --baseline out/review-demo/baseline.safetensors --candidate out/review-demo/candidate.safetensors --policy examples/review-policy.json
```

The sample returns **hold**, even with a matching improvement and retention
metric. Its evidence is synthetic. A real comparison needs policy evidence,
an independently frozen split and trusted evaluator receipts. Switchyard
validates structure and matches the actual checkpoint bytes and exact split
hashes; it cannot authenticate the evaluator or tell if the author declared the
evidence class correctly.

Before collecting evidence, write a `switchyard.review-policy/v1` JSON file with
one or more `gain` rows and one or more `retain` rows. Each row names an exact
metric and the expected SHA-256 of its held-out split; `min_gain_pp` or
`max_loss_pp` is an integer percentage-point threshold. Missing scores block
ready status. Denominators and the held-out split must match in the receipt.
For safety-critical tests, inspect the disaggregated cases, not only pooled
score changes. Export the CLI JSON for an offline client; a review JSON is a
report, not a launch capability or approval token.

## Preview a recipe

```text
python -m switchyard preflight examples/training.json --out review-run
python -m switchyard train examples/training.json --out review-run --expect-recipe-sha256 <copy from preflight> --execute
python -m switchyard diagnose review-run
python -m switchyard stop review-run
```

The preflight starts no subprocesses and writes nothing. It inspects the local
runtime, fresh output path, disk space, stage timeouts and guard availability.
The same `switchyard.pipeline/v1` recipe drives execution. Use the recipe
fingerprint to stop a changed recipe from running after review. Executed runs
record that fingerprint in `run.json`. A fingerprint does not authenticate the
files or Python modules named in a recipe. Run **only trusted local recipes**.

CUDA readiness still requires the trusted local Windows GPU guard under the
shared GPU lease. CPU preview is not a resource reservation: execution checks
disk space again. Existing output folders are not overwritten. `stop` asks a
live runner to stop; a stop request is not a confirmed stop. Partial logs and
checkpoints are retained. Exact resume requires model plus optimizer and
trainer state; this pipeline does not pretend that weights alone are enough.
