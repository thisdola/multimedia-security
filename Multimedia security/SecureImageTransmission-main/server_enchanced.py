import argparse
import itertools
import os
import socket
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image

import tamper_watermark

from Watermarking import WATERMARK
from enc import encrypt_image
from protocol import handshake, load_secret, send_msg
from robust_watermark import embed, watermark_key
from signature import create_keys, load_private, save_signed


def find_camera():
    import pygame.camera
    pygame.camera.init()
    cameras = pygame.camera.list_cameras()
    if not cameras:
        raise SystemExit("Error: camera not found")
    return cameras[0]


def next_frame(cam, timeout=10):
    """Wait for a new frame, so a black or old picture is never sent."""
    deadline = time.monotonic() + timeout
    try:
        while not cam.query_image():
            if time.monotonic() > deadline:
                raise SystemExit("Error: the camera sends no pictures")
            time.sleep(0.05)
        return cam.get_image()
    except SystemError as err:  # pygame raises this when the camera drops out
        raise OSError(f"camera failed: {err}") from err


def start_camera(name, warm_up=2):
    import pygame.camera
    cam = pygame.camera.Camera(name, (640, 480))
    cam.start()
    try:
        next_frame(cam)
    except OSError:
        cam.stop()
        raise
    time.sleep(warm_up)  # the first frames are dark while the exposure adjusts
    return cam


def prepare_image(path, secret, signing_key):
    """Watermark and sign the picture in place, return its bytes."""
    with Image.open(path) as picture:
        img = np.array(picture.convert("RGB"))
    img = embed(img, WATERMARK, watermark_key(secret))
    # the fragile mark goes last: any change made after it counts as tampering
    taken_ms = time.time_ns() // 1_000_000
    img = tamper_watermark.embed(img, tamper_watermark.tamper_key(secret), taken_ms)
    save_signed(img, path, signing_key, taken_ms)
    return Path(path).read_bytes()


def serve_client(conn, secret, next_image, handshake_limit=10):
    conn.settimeout(30)
    # the socket timeout restarts with every byte, so the whole handshake needs its own limit
    limit = threading.Timer(handshake_limit, conn.shutdown, [socket.SHUT_RDWR])
    limit.start()
    try:
        with conn.makefile("rb") as reader:
            key = handshake(conn, reader, secret, is_server=True)
    finally:
        limit.cancel()
    for number in itertools.count():
        send_msg(conn, encrypt_image(next_image(), key, number))


def main():
    parser = argparse.ArgumentParser(description="Send webcam pictures securely.")
    parser.add_argument("host", nargs="?", default="127.0.0.1", help="address to listen on")
    parser.add_argument("--port", type=int, default=5555)
    parser.add_argument("--secret", default="secret.key")
    parser.add_argument("--signing-key", default="signing.key")
    args = parser.parse_args()

    if not os.path.exists(args.secret):
        with open(args.secret, "xb") as f:
            f.write(os.urandom(32))
        print(f"Created {args.secret}. Copy it to the client by a safe route (USB stick, scp).")
    secret = load_secret(args.secret)
    if not os.path.exists(args.signing_key):
        public_path = os.path.splitext(args.signing_key)[0] + ".pub"
        create_keys(args.signing_key, public_path)
        print(f"Created {args.signing_key} (stays here) and {public_path} (copy it to the client).")
    signing_key = load_private(args.signing_key)
    camera = find_camera()
    import pygame.image

    # shortcut: one client at a time, add a thread per client if several must watch at once
    with socket.create_server((args.host, args.port)) as server:
        print(f"[SERVER] Listening on {args.host}:{args.port}")
        while True:
            conn, address = server.accept()
            print(f"[SERVER] Client connected: {address[0]}")
            cam = None

            def next_image():
                nonlocal cam
                # started here so that only an authenticated client turns the camera on
                if cam is None:
                    cam = start_camera(camera)
                pygame.image.save(next_frame(cam), "filename.png")
                return prepare_image("filename.png", secret, signing_key)

            with conn:
                try:
                    serve_client(conn, secret, next_image)
                except (OSError, ValueError) as err:
                    print(f"[SERVER] Client dropped: {err!r}")
                finally:
                    if cam:
                        cam.stop()


if __name__ == "__main__":
    main()
