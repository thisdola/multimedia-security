"""Keyed watermark that survives JPEG, noise and blur (Haar DWT + 8x8 DCT + quantisation).

The mark lives in the brightness of the picture. Each 8x8 block of the low-frequency
wavelet band carries one bit, and every bit is repeated in many blocks. The key decides
which block carries which bit and how each block is quantised.

It is NOT proof of origin: the mark is the same in every picture, so it can be copied from one
marked picture onto any other without the key. Only the signature proves origin.
"""
import hashlib
import hmac

import numpy as np

WATERMARK = b"SecureImageTransmission"  # public label, never anything private
STEP = 64.0  # higher survives more but changes the picture more
MAX_ERROR = 0.2  # a wrong key or no mark gives about 0.5 wrong bits
COEFFICIENT = (1, 2)  # a low-to-middle frequency inside each block

_n = np.arange(8)
DCT = np.cos((2 * _n[None, :] + 1) * _n[:, None] * np.pi / 16) / 2
DCT[0] /= np.sqrt(2)
# what adding 1 to the chosen coefficient does to the pixels: DCT pattern, then inverse Haar
PATTERN = np.kron(np.outer(DCT[COEFFICIENT[0]], DCT[COEFFICIENT[1]]), np.ones((2, 2))) / 2


def _blocks(img):
    """Brightness cut into 16x16 pixel blocks, and the chosen coefficient of each."""
    brightness = img[..., :3] @ np.array([0.299, 0.587, 0.114])
    rows, columns = brightness.shape[0] // 16, brightness.shape[1] // 16
    blocks = brightness[: rows * 16, : columns * 16].reshape(rows, 16, columns, 16).swapaxes(1, 2)
    return (blocks * PATTERN).sum(axis=(2, 3)).ravel(), rows, columns


def _key_plan(key, blocks, bits):
    """Which bit each block carries, and a secret offset for each block."""
    if blocks < bits:
        raise ValueError("Image is too small to hold the watermark")
    stream = np.frombuffer(hashlib.shake_256(key).digest(blocks * 16), dtype=">u8").reshape(2, blocks)
    owner = np.empty(blocks, dtype=int)
    owner[np.argsort(stream[0])] = np.arange(blocks) % bits
    return owner, (stream[1] / 2.0**64) * STEP


def embed(img, payload, key):
    """Return a copy of an RGB array carrying the payload bytes."""
    bits = np.unpackbits(np.frombuffer(payload, dtype=np.uint8))
    values, rows, columns = _blocks(img)
    owner, offset = _key_plan(key, values.size, bits.size)
    shift = offset + bits[owner] * STEP / 2
    change = np.round((values - shift) / STEP) * STEP + shift - values

    delta = change.reshape(rows, columns)[:, :, None, None] * PATTERN
    delta = delta.swapaxes(1, 2).reshape(rows * 16, columns * 16)
    out = img.astype(float)
    out[: rows * 16, : columns * 16, :3] += delta[..., None]
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def extract(img, length, key):
    """Read `length` bytes back. Without a mark or with the wrong key this is noise."""
    values, _, _ = _blocks(img)
    owner, offset = _key_plan(key, values.size, length * 8)
    # +1 means the block sits on the "0" grid, -1 on the "1" grid
    vote = np.cos(2 * np.pi * (values - offset) / STEP)
    total = np.bincount(owner, weights=vote, minlength=length * 8)
    return np.packbits(total < 0).tobytes()


def watermark_key(secret):
    """A separate key for the watermark, derived from secret.key."""
    return hmac.digest(secret, b"watermark", "sha256")


def error_rate(img, payload, key):
    """Share of the payload bits that read back wrong."""
    found = np.frombuffer(extract(img, len(payload), key), dtype=np.uint8)
    return float(np.unpackbits(found ^ np.frombuffer(payload, dtype=np.uint8)).mean())
