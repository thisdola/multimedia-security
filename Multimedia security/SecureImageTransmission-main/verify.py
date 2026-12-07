"""Check whether a picture carries this system's watermark: python verify.py picture.jpg"""
import argparse

import numpy as np
from PIL import Image

from Watermarking import WATERMARK
from protocol import load_secret
from robust_watermark import MAX_ERROR, error_rate, watermark_key


def check(path, secret):
    """Return (found, share of wrong bits)."""
    with Image.open(path) as picture:
        img = np.array(picture.convert("RGB"))
    wrong = error_rate(img, WATERMARK, watermark_key(secret))
    return wrong <= MAX_ERROR, wrong


def main():
    parser = argparse.ArgumentParser(description="Check a saved picture for the watermark.")
    parser.add_argument("picture")
    parser.add_argument("--secret", default="secret.key")
    args = parser.parse_args()
    found, wrong = check(args.picture, load_secret(args.secret))
    print(f"Watermark {'FOUND' if found else 'NOT found'} ({wrong:.0%} of bits wrong)")
    if found:
        print("This does not show that the picture is unedited.")
    raise SystemExit(0 if found else 1)


if __name__ == "__main__":
    main()
