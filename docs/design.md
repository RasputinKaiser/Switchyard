# Switchyard v0.1

Switchyard joins three artifacts in a local report: matched branch replays, held-out eval counts, and the checkpoint delta. It does not replace the simulator, OpenEval scorer, or HemlockOS trainer. The public demo is synthetic. Never ship real captures, checkpoints, personal paths, or credentials.

The first slice accepts a versioned replay receipt, checks a shared scenario and observation prefix, and refuses missing or incomplete arms. It compares paired eval counts only after verifying the same held-out set and denominator. Weight Atlas reports tensor-level changes from local SafeTensors, never writes model weights, and does not infer causality from correlations. A portable HTML report contains no runtime network calls.
