"""Ed25519 signature over the pixels and capture time, stored inside the PNG.

The server keeps signing.key. Anyone with signing.pub can check a picture, but cannot sign one.
"""
import base64
import os
import struct

import numpy as np
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from PIL import Image
from PIL.PngImagePlugin import PngInfo


def check_not_viewer_folder(private_path, public_path):
    """A public key without its private key was copied here from the camera: never replace it."""
    if os.path.exists(public_path) and not os.path.exists(private_path):
        raise SystemExit(f"This folder has {public_path} but no {private_path}, so it looks like the viewer's.\n"
                         f"Use viewer.bat here. (To make a new pair on purpose, delete {public_path} first.)")


def create_keys(private_path, public_path):
    check_not_viewer_folder(private_path, public_path)
    private = Ed25519PrivateKey.generate()
    with open(private_path, "xb") as f:
        f.write(private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                      serialization.NoEncryption()))
    with open(public_path, "wb") as f:
        f.write(private.public_key().public_bytes(serialization.Encoding.PEM,
                                                  serialization.PublicFormat.SubjectPublicKeyInfo))


def load_private(path):
    with open(path, "rb") as f:
        return serialization.load_pem_private_key(f.read(), password=None)


def load_public(path):
    with open(path, "rb") as f:
        return serialization.load_pem_public_key(f.read())


def exact_pixels(picture):
    """The pixels of a plain RGB picture, or None. Transparency or extra animation frames
    would change what a viewer shows without changing the RGB values that were checked."""
    if picture.mode != "RGB" or "transparency" in picture.info or getattr(picture, "is_animated", False):
        return None
    return np.array(picture)


def _message(img, taken_ms):
    return b"SecureImageTransmission v1" + struct.pack(">IIQ", *img.shape[:2], taken_ms) + img.tobytes()


def save_signed(img, path, private_key, taken_ms):
    info = PngInfo()
    info.add_text("taken", str(taken_ms))
    info.add_text("signature", base64.b64encode(private_key.sign(_message(img, taken_ms))).decode())
    Image.fromarray(img).save(path, "PNG", pnginfo=info)


def check_signature(path, public_key):
    """Capture time in ms if the signature is valid, otherwise None."""
    with Image.open(path) as picture:
        img = exact_pixels(picture)
        if img is None:
            return None
        try:
            taken_ms = int(picture.info["taken"])
            signature = base64.b64decode(picture.info["signature"])
            public_key.verify(signature, _message(img, taken_ms))
        except (KeyError, ValueError, TypeError, struct.error, InvalidSignature):
            return None
    return taken_ms
