# Import a native comparison (local only)

Switchyard can review the two independently audited Kin & Timber turn-timing pairs without pretending they are a replay fork. The actors used the same planned prefix and matching state within the native audit's tolerance. Each observation belongs to its own run. Neither pair is a learned-policy result, and no source can be restored from this export.

From a checkout on the machine holding the private captures:

```powershell
New-Item -ItemType Directory -Force out/private | Out-Null
python -m switchyard.native_evidence <native-bank-parent> out/private/turn-timing.json --embed-stills
```

The source parent contains `native-turn-timing-dec24-v1-family-1` and `native-turn-timing-dec24-v1-family-2`, each with its audit, GPU-event receipt, and 82/88-tick captures. Do not put these sources or outputs in a tracked or public folder. The default export omits images; the optional flag includes only hash-verified PNG stills at two shared stages for each arm. The importer uses the existing native audit and checks the raw receipt hashes, tick and contact arithmetic, and matched prefix coordinates. It is not a second engine-side audit, and hashes identify artifacts rather than authenticating a sender.

The export uses `switchyard.native-comparison/v1`, not `switchyard.replay/v1`. Each pair has a shared stage list, relative X/Z positions in metres, input ticks, cumulative post-branch blocked movement ticks, and each arm's goal distance and success. A blocked tick is not a count of distinct collisions. Frames are selected samples, not a video or a time-aligned recording. The native comparison can inform a rerun plan but grants no execution or restoration capability.
