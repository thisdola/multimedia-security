# Compression comparison and stage times

A record of the measurement on 24 images that led to removing the 40-colour step.
The script that made it was removed afterwards and is in the git history.

## Compression (means)

| Method | Size (KB) | PSNR (dB) | SSIM | Encode time (ms) |
|---|---|---|---|---|
| 40 colours + PNG (removed step) | 463 | 33.9 | 0.933 | 3247 |
| PNG, no colour step | 646 | lossless | 1.000 | 59 |
| WebP lossless | 461 | lossless | 1.000 | 514 |
| JPEG, same SSIM as 40 colours | 76 | 35.0 | 0.934 | 3 |
| WebP lossy, same SSIM as 40 colours | 52 | 35.3 | 0.934 | 120 |

## Time per stage, one 640x480 picture (median of 5)

| Stage | ms |
|---|---|
| key exchange (once per connection) | 1.6 |
| 40-colour step (removed) | 1184.1 |
| embed watermark | 29.9 |
| embed tamper mark | 39.7 |
| encrypt | 0.3 |
| decrypt | 0.2 |
| check watermark | 5.0 |
