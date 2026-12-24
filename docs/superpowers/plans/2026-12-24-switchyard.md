# Switchyard implementation plan

**Goal:** ship an auditable, local-first replay lab and checkpoint comparison together.
**Architecture:** Python CLI validates branch receipts, compares local weights, and builds a standalone report. Synthetic fixtures exercise the same interface.
**Spec:** docs/design.md

- [x] Define receipt invariants and rejected cases in tests.
- [x] Implement the matched-prefix validator and eval join.
- [x] Implement read-only SafeTensors comparison and tests.
- [x] Generate the local demo and offline report; verify a clean checkout.
- [x] Check the public file manifest and publish source.
