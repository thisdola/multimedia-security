from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes


class DH():
    """Diffie-Hellman on the X25519 elliptic curve."""

    def generate_dh_key_pair(self):
        self.private_key = X25519PrivateKey.generate()
        return self.private_key.public_key().public_bytes_raw()

    def compute_shared_secret(self, peer_public_key:bytes, secret:bytes, transcript:bytes):
        # raises ValueError for a key of the wrong length or one that gives an all-zero secret
        shared = self.private_key.exchange(X25519PublicKey.from_public_bytes(peer_public_key))
        return HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=secret,
            info=b'handshake data' + transcript
        ).derive(shared)
