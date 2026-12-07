"""Fragile watermark that shows which parts of a picture were changed.

Every 16x16 block carries, in the lowest bits of its blue channel, the capture time and a
keyed checksum (HMAC) of that block, its position and the picture size. Any change to a
block breaks its checksum. So does re-saving as JPEG, resizing or cropping.
"""
import hashlib
import hmac
import struct
from collections import Counter

import numpy as np

BLOCK = 16
BITS = 64 + 128  # capture time + checksum


def tamper_key(secret):
    return hmac.digest(secret, b"tamper", "sha256")


def _spans(size):
    """Block boundaries. The last block takes the leftover pixels, so none is unprotected."""
    if size < BLOCK:
        raise ValueError("Image is too small to hold the watermark")
    starts = [i * BLOCK for i in range(size // BLOCK)]
    return [slice(a, b) for a, b in zip(starts, starts[1:] + [size])]


def _checksum(key, shape, row, column, block, taken):
    header = struct.pack(">4I", *shape, row, column) + taken
    return hmac.digest(key, header + block.tobytes(), hashlib.sha256)[:16]


def embed(img, key, taken_ms):
    """Return a marked copy of an RGB array."""
    out = img[..., :3].copy()
    shape = out.shape[:2]
    taken = taken_ms.to_bytes(8, "big")
    for row, ys in enumerate(_spans(shape[0])):
        for column, xs in enumerate(_spans(shape[1])):
            block = out[ys, xs].copy()
            pixels = block.reshape(-1, 3)
            pixels[:BITS, 2] &= 0xFE
            payload = taken + _checksum(key, shape, row, column, block, taken)
            pixels[:BITS, 2] |= np.unpackbits(np.frombuffer(payload, dtype=np.uint8))
            out[ys, xs] = block
    return out


def check(img, key):
    """Return (grid with True for untouched blocks, capture time in ms or None)."""
    shape = img.shape[:2]
    rows, columns = _spans(shape[0]), _spans(shape[1])
    times = {}
    for row, ys in enumerate(rows):
        for column, xs in enumerate(columns):
            block = img[ys, xs, :3].copy()
            pixels = block.reshape(-1, 3)
            payload = np.packbits(pixels[:BITS, 2] & 1).tobytes()
            pixels[:BITS, 2] &= 0xFE
            expected = _checksum(key, shape, row, column, block, payload[:8])
            if hmac.compare_digest(payload[8:], expected):
                times[row, column] = int.from_bytes(payload[:8], "big")

    # a genuine block pasted in from another picture has a different time
    taken = Counter(times.values()).most_common(1)[0][0] if times else None
    intact = np.zeros((len(rows), len(columns)), dtype=bool)
    for position, value in times.items():
        intact[position] = value == taken
    return intact, taken


def highlight(img, intact):
    """Copy of the picture with changed blocks tinted red."""
    out = img[..., :3].copy()
    for row, ys in enumerate(_spans(out.shape[0])):
        for column, xs in enumerate(_spans(out.shape[1])):
            if not intact[row, column]:
                out[ys, xs] = out[ys, xs] // 2 + np.array([127, 0, 0], dtype=np.uint8)
    return out
