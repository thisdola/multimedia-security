import argparse
import itertools
import os
import socket
import time

from cryptography.exceptions import InvalidTag, UnsupportedAlgorithm

from Watermarking import WATERMARK
from dec import decrypt_image
from detect_and_remove import DetectAndRemove
from protocol import handshake, load_secret, recv_msg


def save_checked(data, folder):
    """Keep the picture only if its watermark is right."""
    os.makedirs(folder, exist_ok=True)
    incoming = os.path.join(folder, "incoming.png")
    with open(incoming, "wb") as f:
        f.write(data)
    if not DetectAndRemove(incoming, WATERMARK).check_watermark():
        os.remove(incoming)
        raise ValueError("watermark check failed")
    os.replace(incoming, os.path.join(folder, "filenameDec.png"))


def receive_images(sock, secret, folder="Downloads"):
    with sock.makefile("rb") as reader:
        key = handshake(sock, reader, secret, is_server=False)
        for number in itertools.count():
            save_checked(decrypt_image(recv_msg(reader), key, number), folder)
            print(f"[CLIENT] Image {number + 1} saved")


def main():
    parser = argparse.ArgumentParser(description="Receive webcam pictures securely.")
    parser.add_argument("host", nargs="?", default="127.0.0.1", help="server address")
    parser.add_argument("--port", type=int, default=5555)
    parser.add_argument("--secret", default="secret.key")
    args = parser.parse_args()
    secret = load_secret(args.secret)

    while True:
        try:
            with socket.create_connection((args.host, args.port), timeout=60) as sock:
                receive_images(sock, secret)
        except (OSError, ValueError, InvalidTag, UnsupportedAlgorithm) as err:
            print(f"[CLIENT] Disconnected: {err!r}. Retrying in 5s")
        time.sleep(5)


if __name__ == "__main__":
    main()
