import argparse
import itertools
import os
import socket
import time

import numpy as np
from cryptography.exceptions import InvalidTag, UnsupportedAlgorithm
from PIL import Image

from Watermarking import WATERMARK
from dec import decrypt_image
from protocol import handshake, load_secret, recv_msg
from robust_watermark import MAX_ERROR, error_rate, watermark_key


def save_checked(data, folder, key):
    """Keep the picture only if its watermark is right."""
    os.makedirs(folder, exist_ok=True)
    incoming = os.path.join(folder, "incoming.png")
    with open(incoming, "wb") as f:
        f.write(data)
    with Image.open(incoming) as picture:
        img = np.array(picture.convert("RGB"))
    if error_rate(img, WATERMARK, key) > MAX_ERROR:
        os.remove(incoming)
        raise ValueError("watermark check failed")
    os.replace(incoming, os.path.join(folder, "filenameDec.png"))


def receive_images(sock, secret, folder="Downloads"):
    with sock.makefile("rb") as reader:
        key = handshake(sock, reader, secret, is_server=False)
        mark_key = watermark_key(secret)
        for number in itertools.count():
            save_checked(decrypt_image(recv_msg(reader), key, number), folder, mark_key)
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
