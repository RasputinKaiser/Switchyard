# Replay receipt v1

A receipt is UTF-8 JSON, at most 4 MiB. See [yard.json](../examples/yard.json) for a runnable example. Units: X and Z in meters, tick is an integer sample time, contacts is a cumulative count of contact ticks. Playback is by sample order, not wall-clock time. The map is a schematic and draws no unrecorded collision geometry.

| Field | Meaning |
| --- | --- |
| schema | switchyard.replay/v1 |
| scenario | Display name, up to 100 characters |
| evidence | synthetic, simulator-scripted, or simulator-policy |
| source | SHA-256 of the original replay source or reproducible generator |
| initial_state | SHA-256 of the shared initial state |
| branch_tick | Last common observed tick, which must be present in all arms |
| branches | Exactly one left, right and hold, each with complete status, Boolean completed, and ordered frames |
| scores | Optional matched held-out rows, each with separate baseline and candidate observations |

A frame contains tick, x, z, contacts, view (lowercase SHA-256), and action. The first tick must be zero. Each arm also needs an observation after the fork. A hold cannot report completion, progress beyond 5 mm at any post-fork sample, or new contacts. A successful left or right is a declared complete route with no post-fork contact ticks.

Scores include name, baseline and candidate. Each observation has passed, total, split (the hash of a canonical held-out manifest), and checkpoint (the file SHA-256). Both split hashes and totals must agree. Percentage-point change is computed directly from exact counts.

If your sensor outputs are not byte-identical across otherwise matched trials, v1 will not qualify them by itself. Do not substitute a shared hash to force a pass. Preserve the raw observations and design a versioned extension for an independently verified tolerance. Missing, interrupted or unexecuted branches are not negatives.

## Integration boundaries

- The simulator supplies measurements and completion labels; the report never drives a game.
- HemlockOS or another trainer supplies checkpoint files; Switchyard reads but never edits them.
- OpenEval or another scorer supplies held-out counts and manifest hashes. The contract does not assume a particular vendor export format.
- No checkpoint tensors, filenames, paths, image pixels, or external requests are embedded in the report. Frame fingerprints and model digests are included because they are evidence identifiers.
