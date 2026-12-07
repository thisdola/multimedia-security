"""Check a saved picture: python verify.py picture.png"""
import argparse
from datetime import datetime

import numpy as np
from PIL import Image

import tamper_watermark
from Watermarking import WATERMARK
from protocol import load_secret
from robust_watermark import MAX_ERROR, error_rate, watermark_key


def load(path):
    with Image.open(path) as picture:
        return np.array(picture.convert("RGB"))


def check(img, secret):
    """Return (robust mark found, grid of untouched blocks, capture time in ms or None)."""
    found = error_rate(img, WATERMARK, watermark_key(secret)) <= MAX_ERROR
    intact, taken = tamper_watermark.check(img, tamper_watermark.tamper_key(secret))
    return found, intact, taken


def main():
    parser = argparse.ArgumentParser(description="Check whether a saved picture is genuine.")
    parser.add_argument("picture")
    parser.add_argument("--secret", default="secret.key")
    args = parser.parse_args()
    img = load(args.picture)
    found, intact, taken = check(img, load_secret(args.secret))

    when = f"taken {datetime.fromtimestamp(taken / 1000):%Y-%m-%d %H:%M:%S}" if taken else ""
    if intact.all():
        print(f"UNCHANGED: genuine picture, {when}")
        raise SystemExit(0)
    if intact.any():
        map_path = f"{args.picture}.tamper.png"
        Image.fromarray(tamper_watermark.highlight(img, intact)).save(map_path)
        print(f"EDITED: {(~intact).sum()} of {intact.size} blocks changed, picture {when}")
        print(f"Changed areas are marked red in {map_path}")
    elif found:
        print("ALTERED: it carries your watermark, but was re-saved, resized or cropped,")
        print("so the changed areas cannot be located.")
    else:
        print("UNKNOWN: no watermark of yours found.")
    raise SystemExit(1)


if __name__ == "__main__":
    main()
