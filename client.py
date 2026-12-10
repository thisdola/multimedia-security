import argparse
import itertools
import os
import socket
import threading
import time

import numpy as np
from cryptography.exceptions import InvalidTag
from PIL import Image

import events
import history
from dec import decrypt_image
from detector import Detector
from protocol import handshake, load_secret, recv_msg
from robust_watermark import MAX_ERROR, WATERMARK, error_rate, watermark_key
from signature import check_signature, load_public


def replace_when_free(source, target, tries=40):
    """Windows refuses to replace a file while the dashboard is reading it, so try again."""
    for _ in range(tries - 1):
        try:
            return os.replace(source, target)
        except PermissionError:
            time.sleep(0.05)
    os.replace(source, target)


def save_checked(data, folder, key, public_key):
    """Keep the picture only if its watermark and signature are right. Returns the capture time."""
    os.makedirs(folder, exist_ok=True)
    incoming = os.path.join(folder, "incoming.png")
    with open(incoming, "wb") as f:
        f.write(data)
    with Image.open(incoming) as picture:
        img = np.array(picture.convert("RGB"))
    if error_rate(img, WATERMARK, key) > MAX_ERROR:
        os.remove(incoming)
        raise ValueError("watermark check failed")
    taken_ms = check_signature(incoming, public_key)
    if taken_ms is None:
        os.remove(incoming)
        raise ValueError("signature check failed")
    replace_when_free(incoming, os.path.join(folder, "filenameDec.png"))
    return taken_ms


def receive_images(sock, secret, public_key, folder="Downloads", report=lambda kind, message: None,
                   keep=lambda data, taken_ms: None):
    with sock.makefile("rb") as reader:
        key = handshake(sock, reader, secret, is_server=False)
        mark_key = watermark_key(secret)
        report("connected", "Connected to the camera")
        was_late = False
        for number in itertools.count():
            data = decrypt_image(recv_msg(reader), key, number)
            taken_ms = save_checked(data, folder, mark_key, public_key)
            age = time.time() - taken_ms / 1000
            keep(data, taken_ms)
            # only a warning: the two computers' clocks may differ
            late = f" WARNING: taken {age:.0f} s ago" if age > 30 else ""
            print(f"[CLIENT] Image {number + 1} saved{late}")
            if late and not was_late:
                report("late", "Pictures are arriving more than 30 s after they were taken")
            was_late = bool(late)


def connect_once(address, secret, public_key, report, folder="Downloads", keep=lambda data, taken_ms: None):
    """One connection from start to end. Returns when it fails, so the caller can retry."""
    try:
        with socket.create_connection(address, timeout=60) as sock:
            receive_images(sock, secret, public_key, folder, report, keep)
    except (OSError, ValueError, InvalidTag) as err:
        print(f"[CLIENT] Disconnected: {err!r}. Retrying in 5s")
        report("disconnected", f"Not connected: {str(err) or type(err).__name__}")


def parse_address(text, default_port):
    """"host" or "host:port" as (host, port)."""
    host, _, port = text.partition(":")
    return host, int(port) if port else default_port


def watch(address, secret, public_key, folder, report, recorder):
    """Stay connected to one camera, forever."""
    while True:
        connect_once(address, secret, public_key, report, folder, recorder.add)
        time.sleep(5)


def main():
    parser = argparse.ArgumentParser(description="Receive webcam pictures securely from one or more cameras.")
    parser.add_argument("hosts", nargs="*", default=["127.0.0.1"],
                        help="camera addresses, each as HOST or HOST:PORT")
    parser.add_argument("--port", type=int, default=5555, help="port for addresses without one")
    parser.add_argument("--secret", default="secret.key")
    parser.add_argument("--public", default="signing.pub")
    parser.add_argument("--motion", type=float, default=1.0,
                        help="percent of the picture that must change to keep it, 0 keeps nothing")
    args = parser.parse_args()
    secret = load_secret(args.secret)
    public_key = load_public(args.public)
    addresses = [parse_address(text, args.port) for text in args.hosts]
    if len(set(addresses)) != len(addresses):
        parser.error("the same camera is listed twice")
    many = len(addresses) > 1

    detector, in_use = Detector(), threading.Lock()  # the model is not safe to share between threads

    def label(data):
        with in_use:
            return detector.label(data)

    for host, port in addresses:
        # one camera keeps the old place, so the dashboard finds it; several get a folder each
        name = f"{host}_{port}"
        folder = os.path.join("Downloads", name) if many else "Downloads"

        def report(kind, message, name=name):
            events.record(os.path.join("Downloads", "events.db"), kind, f"{name}: {message}" if many else message)

        recorder = history.Recorder(os.path.join(folder, "history"), args.motion, label)
        threading.Thread(target=watch, args=((host, port), secret, public_key, folder, report, recorder),
                         daemon=True).start()
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
