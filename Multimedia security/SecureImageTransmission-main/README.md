# SecureImageTransmission

The server takes a webcam picture, hides a watermark in it,
encrypts it and sends it to the client. The client decrypts it, checks the watermark
and saves it to `Downloads/filenameDec.png`.

## Run

Install on both computers:

    pip install -r requirements.txt

1. On the server (needs a camera), use its own network address:

       python server_enchanced.py 192.168.1.103

   The first run creates `secret.key`.
2. Copy `secret.key` to this folder on the client by a safe route (USB stick, `scp`).
   Anyone who has this file can receive the pictures. Never commit it.
3. On the client:

       python client.py 192.168.1.103

Without an address, both use `127.0.0.1` (same computer). Port: `--port`, default 5555.

## Security

- Key: Diffie-Hellman (2048-bit), mixed with `secret.key`, so both sides prove who they are.
- Encryption: AES-256-GCM, which rejects changed or replayed pictures.
- Watermark: a fixed public label in the lowest bit of the red channel.

The server serves one client at a time.

## Test and evaluate

    pip install -r requirements-eval.txt
    python -m unittest
    python evaluate.py datasets/kodak
    python compare_compression.py datasets/kodak

The project plan is in `docs/PLAN.md`, the results in `docs/`.
Both commands use the 24 Kodak photos (https://r0k.us/graphics/kodak/) in `datasets/kodak`.
