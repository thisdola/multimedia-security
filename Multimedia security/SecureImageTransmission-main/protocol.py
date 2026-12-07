"""Message framing and the authenticated key exchange used by both sides."""
import hmac
import struct

from DH import DH

MAX_MESSAGE = 10_000_000


def send_msg(sock, data):
    sock.sendall(struct.pack(">I", len(data)) + data)


def _read_exact(reader, size):
    data = reader.read(size)
    if len(data) != size:
        raise ConnectionError("connection closed")
    return data


def recv_msg(reader):
    size = struct.unpack(">I", _read_exact(reader, 4))[0]
    if size > MAX_MESSAGE:
        raise ValueError("message too large")
    return _read_exact(reader, size)


def handshake(sock, reader, secret, is_server):
    """Diffie-Hellman that only succeeds if both sides hold the same secret file."""
    dh = DH()
    mine = dh.generate_dh_key_pair()
    send_msg(sock, mine)
    theirs = recv_msg(reader)
    server_public, client_public = (mine, theirs) if is_server else (theirs, mine)
    key = dh.compute_shared_secret(theirs, secret, server_public + client_public)

    me, peer = (b"server", b"client") if is_server else (b"client", b"server")
    send_msg(sock, hmac.digest(key, me, "sha256"))
    if not hmac.compare_digest(recv_msg(reader), hmac.digest(key, peer, "sha256")):
        raise ValueError("the other side does not have the same secret")
    return key


def load_secret(path):
    with open(path, "rb") as f:
        secret = f.read()
    if len(secret) < 32:
        raise SystemExit(f"{path} must hold at least 32 random bytes")
    return secret
