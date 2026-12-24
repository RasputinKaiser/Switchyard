# Switchyard Dispatch Desk

Start with an offline report:

```powershell
python -m switchyard demo --out out/dispatch.html
```

The sample is synthetic. Use **Import bundle** for a real native comparison, a CLI checkpoint review, or a CLI training preflight. These are distinct records. A native comparison puts separately captured routes side by side by action stage; the horizontal axis is not elapsed time. The contact chart counts blocked movement ticks, not unique collisions. Recorded stills are not video. The original matched replay also accepts an exact local video timing map.

**Replay:** Choose a layout, jump to the first blocked-tick difference, and step through measured paths and actual camera stills. **Save comparison plan** records the audited comparison and the timing change to rerun. It does not invent a restore point or run commands. A native save and a trusted game adapter are still required to execute that game rerun.

**Checkpoint:** Import the CLI review to inspect the matched evaluation, guardrails and provenance. Save a hold/request/review decision without changing any files. Synthetic and scripted outcomes cannot promote a checkpoint. Weight Atlas links behavior to exact checkpoint fingerprints, shows how many tensors fall into each relative-change band, and does not infer causation. Its sample weights are hidden in a native view that has no checkpoint.

**Training:** Download the CPU example and use the same recipe from either interface. For a read-only offline preview:

```powershell
python -m switchyard preflight examples/training.json --out out/example-run | Set-Content -Encoding utf8 out/preflight.json
```

For the local GUI:

```powershell
python -m switchyard.local_desk examples/training.json --out out/example-run --arm
```

Open the printed loopback URL. The recipe and fresh output path are fixed at startup. The page offers an explicit confirmation, then **Start pinned run**. It displays stage receipt status and has a **Stop run** control. Omit `--arm` for a preview that cannot launch. The same `pipeline` runner services the CLI and GUI; CUDA additionally requires the trusted Windows guard, which runs under the GPU lease. The browser cannot supply commands, paths, GPU override flags or a replacement recipe. The server accepts requests only on its exact loopback origin and uses a per-session token. Do not expose or forward the local port.

```powershell
python -m switchyard diagnose out/example-run
python -m switchyard run-report out/example-run --out out/example-run.html
```

The run folder holds separate stage logs, checkpoints and a timestamped event journal. Closing the browser does not cancel an active run; use **Stop run** or stop the local desk from its terminal. This version does not restore optimizer state or resume an interrupted stage. Choose a fresh output directory for a new run. Private captures, logs and weights stay out of the public repository.
