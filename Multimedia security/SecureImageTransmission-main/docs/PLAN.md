# Graduation project plan: tamper-evident security camera

**Goal:** send camera pictures securely, and let anyone check later whether a saved
picture is genuine and which parts were edited.

Assumes 12 weeks and one person. Adjust when the real deadline and team size are known.

| Week | Work | Done when |
|---|---|---|
| 1 | Measure the current watermark under attacks | `evaluate.py` gives a baseline table |
| 2 | Compare 40-colour compression with JPEG and WebP, time each stage, use a larger image set (for example Kodak) | Compression kept or replaced, based on numbers |
| 3 | Problem statement, related work (8-10 papers), threat model | Draft of chapters 1 and 2 |
| 4-5 | Robust watermark (DWT-DCT) | Mark readable after JPEG 70 |
| 6 | Tune strength: picture quality against survival | Results table and chart, robust against LSB |
| 7-8 | Fragile block watermark and tamper map | Edited area is highlighted; detection and false-alarm rates measured |
| 9 | Ed25519 signature per picture, key exchange moved to X25519 | A saved picture can be verified on another computer |
| 10 | Web dashboard: live view, upload and verify, event log | Full demo works in a browser |
| 11 | Final tests on two computers, full evaluation | All result tables are final |
| 12 | Report, slides, demo rehearsal | Ready to defend |

Write the report chapter for each week's work in that same week.

## Open questions for the supervisor

- Deadline and team size?
- Is research or AI work expected (for example, a model that detects forged images)?
- If the starting code came from another repository, how should it be credited?
