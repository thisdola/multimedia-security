import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def encrypt_image(data, key, number):
    """AES-GCM. The image number is authenticated, so old images cannot be replayed."""
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, data, number.to_bytes(8, "big"))
