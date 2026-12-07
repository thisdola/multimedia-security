"""Check a saved picture: python verify.py picture.png

With signing.pub it checks the signature. With secret.key it also locates edits.
"""
import argparse
import io
import os
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image

import tamper_watermark
from protocol import load_secret
from robust_watermark import MAX_ERROR, WATERMARK, error_rate, watermark_key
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


def examine(data, public, secret):
    """The verdict on a picture file, used by this command and by the dashboard.

    verdict: signed, unsigned (no secret.key to look further), stripped, unchanged,
    edited, unproven or unknown.
    """
    result = {"verdict": "unsigned", "taken_ms": None, "changed": 0, "total": 0, "map": None}
    if public:
        result["taken_ms"] = check_signature(io.BytesIO(data), public)
        if result["taken_ms"] is not None:
            result["verdict"] = "signed"
            return result
    if not secret:
        return result
    try:
        found, intact, result["taken_ms"] = check(io.BytesIO(data), secret)
    except ValueError:  # too small to carry a watermark
        result["verdict"] = "unknown"
        return result
    result["total"], result["changed"] = int(intact.size), int((~intact).sum())
    if intact.all():
        result["verdict"] = "stripped" if public else "unchanged"
    elif intact.any():
        result["verdict"] = "edited"
        with Image.open(io.BytesIO(data)) as picture:
            result["map"] = tamper_watermark.highlight(np.array(picture.convert("RGB")), intact)
    else:
        result["verdict"] = "unproven" if found else "unknown"
    return result


def when(taken_ms):
    return f"taken {datetime.fromtimestamp(taken_ms / 1000):%Y-%m-%d %H:%M:%S}"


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

    try:
        result = examine(Path(args.picture).read_bytes(), public, secret)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise SystemExit(f"Not a readable picture: {args.picture}")
    verdict = result["verdict"]
    if verdict == "signed":
        print(f"SIGNED: genuine and unchanged, {when(result['taken_ms'])}")
        raise SystemExit(0)
    if public:
        print("NOT SIGNED: changed or re-saved after capture, or not from this camera.")
    if verdict == "unchanged":
        print(f"UNCHANGED according to secret.key, {when(result['taken_ms'])}")
        raise SystemExit(0)
    if verdict == "stripped":
        print("The pixels look untouched but the signature is gone. Re-saving in another")
        print("program usually does this. Someone who has secret.key could also have made it")
        print(f"({when(result['taken_ms'])}).")
    elif verdict == "edited":
        map_path = f"{args.picture}.tamper.png"
        Image.fromarray(result["map"]).save(map_path)
        print(f"EDITED: {result['changed']} of {result['total']} blocks changed, picture {when(result['taken_ms'])}")
        print(f"Changed areas are marked red in {map_path}")
    elif verdict == "unproven":
        print("UNPROVEN: it has your camera's watermark, perhaps after re-saving or resizing.")
        print("That mark can be copied onto any picture, so it proves nothing.")
    elif verdict == "unknown":
        print("UNKNOWN: no watermark of yours found.")
    raise SystemExit(1)


if __name__ == "__main__":
    main()
