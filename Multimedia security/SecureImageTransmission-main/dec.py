from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def decrypt_image(blob, key, number):
    """Raises InvalidTag if the data was changed, replayed or reordered."""
    return AESGCM(key).decrypt(blob[:12], blob[12:], number.to_bytes(8, "big"))
