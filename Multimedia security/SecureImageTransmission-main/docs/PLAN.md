# Plan: tamper-evident security camera

**Goal:** send camera pictures securely, and let anyone check later whether a saved
picture is genuine and which parts were edited.

A personal project with no deadline. Do the milestones in order.

| # | Work | Done when | State |
|---|---|---|---|
| 1 | Measure the current watermark under attacks | `evaluate.py` gives a baseline table | done, see `watermarks.md` |
| 2 | Compare the 40-colour step with JPEG and WebP, time each stage | Compression kept or replaced, based on numbers | done: 40-colour step removed, see `compression.md` |
| 3 | Threat model: who attacks, what they can do, what is not protected | Written down in `docs/` | done, see `THREAT_MODEL.md` |
| 4 | Robust watermark (DWT-DCT), positions chosen by a secret key | Mark readable after JPEG 70 | done: `robust_watermark.py` |
| 5 | Tune strength: picture quality against survival | Results compared with LSB | done: strength 64, used by the app, see `tuning.md` |
| 6 | Fragile block watermark (keyed) and tamper map | Edited area is highlighted; detection and false-alarm rates measured | done: `tamper_watermark.py`, see `tamper.md` |
| 7 | Ed25519 signature over picture and capture time, key exchange moved to X25519 | A saved picture can be verified on another computer | done: `signature.py`, X25519 |
| 8 | Web dashboard: live view, upload and verify, event log | Full demo works in a browser | done: `dashboard.py` |
