# Run a trusted local training recipe

Use a local file you own and review before running it. `train` previews by default. `--execute` runs the listed Python arguments using the current interpreter and no shell. This is **not a sandbox**. Do not execute downloaded recipes or pass credentials as command arguments. Switchyard makes no cloud requests and does not provision GPUs.

## Training contract

A `switchyard.pipeline/v1` recipe names an architecture, a seed, a dataset SHA-256 supplied by the trainer, a device, and the ordered stages `pretrain`, `posttrain`, and `rl`. Each stage declares Python arguments and its own time limit. The local runner passes:

- `SWITCHYARD_STAGE`, `SWITCHYARD_SEED`, `SWITCHYARD_DEVICE`, and `SWITCHYARD_DATASET_SHA256`
- `SWITCHYARD_OUTPUT` for a fresh stage directory
- `SWITCHYARD_INPUT_CHECKPOINT` for the preceding checkpoint, or empty on the first stage

Every finished stage writes a single `checkpoint.safetensors` inside its own stage directory. A digest links each stage to the previous output. A changed parent file, malformed or missing checkpoint, failed process, timeout, stop request, or guard failure blocks later stages. A matching input digest supplies lineage, not proof that the trainer used its contents as intended. Dataset digests are declarations; independently pin the real dataset in the trainer.

The runner keeps state in `run.json`, monotonic and UTC event times in `events.jsonl`, and captured stage output in `stdout.log` and `stderr.log`. Consider those logs private. `stop RUN_DIRECTORY` requests a cooperative stop through a local marker and does not claim completion until the status changes. The runner stops its own launched process tree on an observed stop or deadline. Trainers should not detach workers. A killed runner may leave the record marked running.

## Local CUDA

The Windows CUDA bridge runs an explicit, trusted workstation PowerShell guard and acquires the same local Cedar GPU mutex. It requires working NVIDIA telemetry, at least 25.6 GiB free, and guards against overlapping protected jobs, pauses and driver holds. It samples before and while the child runs. Passing the guard does not prove a trainer used CUDA: set the recipe device to `cuda` and have your trainer check its actual device and report it. Use `--windows-guard PATH` on the execute command. No fallback to another device is made by the runner. The bundled synthetic exercise is CPU-only. The CUDA bridge must be smoke-tested on each target workstation before production use.

## Video evidence

Under **Review video evidence**, open a local MP4 or WebM and a `switchyard.video/v1` JSON map. The map contains `source` and `initial_state` hashes matching the report, plus `points`: ordered objects with `tick` and `seconds`. Derive those times from actual recording markers. Unknown ticks and out-of-range times are not inferred or linked. The operator supplies the clip; the UI does not verify that you selected the intended video file. The original renderer, clip and timing data stay local.

## Evidence roadmap

Activation Atlas is planned as a separate evidence layer. Start with held-out stall and detour readouts, then test an intervention with controls on the exact same cases. Distinguish detectable, replicated, and behavior-changing signals. Do not treat a probe as a readout of a model's private reasoning. A Cedar-native training recipe and an OpenEval score bridge are not bundled in this release.
