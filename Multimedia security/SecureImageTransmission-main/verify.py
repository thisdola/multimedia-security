"""Check a saved picture: python verify.py picture.png

With signing.pub it checks the signature. With secret.key it also locates edits.
"""
import argparse
import os
from datetime import datetime

import numpy as np
from PIL import Image

import tamper_watermark
from Watermarking import WATERMARK
from protocol import load_secret
from robust_watermark import MAX_ERROR, error_rate, watermark_key
from signature import check_signature, exact_pixels, load_public


def check(path, secret):
    """Return (robust mark found, grid of untouched blocks, capture time in ms or None)."""
    with Image.open(path) as picture:
        exact = exact_pixels(picture)
        img = np.array(picture.convert("RGB"))
    found = error_rate(img, WATERMARK, watermark_key(secret)) <= MAX_ERROR
    intact, taken = tamper_watermark.check(img, tamper_watermark.tamper_key(secret))
    if exact is None:  # transparency or animation: what is shown differs from what was marked
        intact[:] = False
        taken = None
    return found, intact, taken


def when(taken_ms):
    return f"taken {datetime.fromtimestamp(taken_ms / 1000):%Y-%m-%d %H:%M:%S}"


def explain_with_secret(path, secret, has_public_key):
    """Print what the watermarks show. True if every block is untouched."""
    found, intact, taken = check(path, secret)
    if intact.all():
        if has_public_key:
            print("All block checksums are intact, so the signature was removed, or the picture")
            print(f"was made by someone who has secret.key ({when(taken)}).")
        else:
            print(f"UNCHANGED according to secret.key, {when(taken)}")
        return True
    if intact.any():
        map_path = f"{path}.tamper.png"
        with Image.open(path) as picture:
            img = np.array(picture.convert("RGB"))
        Image.fromarray(tamper_watermark.highlight(img, intact)).save(map_path)
        print(f"EDITED: {(~intact).sum()} of {intact.size} blocks changed, picture {when(taken)}")
        print(f"Changed areas are marked red in {map_path}")
    elif found:
        print("ALTERED: it carries your watermark, but was re-saved, resized or cropped,")
        print("so the changed areas cannot be located.")
    else:
        print("UNKNOWN: no watermark of yours found.")
    return False


def main():
    parser = argparse.ArgumentParser(description="Check whether a saved picture is genuine.")
    parser.add_argument("picture")
    parser.add_argument("--public", default="signing.pub")
    parser.add_argument("--secret", default="secret.key")
    args = parser.parse_args()
    public = load_public(args.public) if os.path.exists(args.public) else None
    secret = load_secret(args.secret) if os.path.exists(args.secret) else None
    if public is None and secret is None:
        raise SystemExit(f"Need {args.public} or {args.secret} to check a picture")

    if public:
        taken = check_signature(args.picture, public)
        if taken is not None:
            print(f"SIGNED: genuine and unchanged, {when(taken)}")
            raise SystemExit(0)
        print("NOT SIGNED: changed or re-saved after capture, or not from this camera.")
    unchanged = secret is not None and explain_with_secret(args.picture, secret, public is not None)
    # with a public key, only a valid signature counts as success
    raise SystemExit(0 if unchanged and public is None else 1)


if __name__ == "__main__":
    main()
