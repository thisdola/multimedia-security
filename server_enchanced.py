import argparse
import itertools
import os
import socket
import threading
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

import tamper_watermark

from enc import encrypt_image
from protocol import handshake, load_secret, send_msg
from robust_watermark import WATERMARK, embed, watermark_key
from signature import create_keys, load_private, save_signed


def open_webcam():
    # on Windows ask for DirectShow: it held where pygame's camera kept losing the webcam
    capture = cv2.VideoCapture(0, cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY)
    capture.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    if not capture.isOpened():
        capture.release()
        raise OSError("camera not found, or another program is using it")
    return capture


class PiCapture:
    """A Raspberry Pi camera that reads like an OpenCV capture."""

    def __init__(self, camera):
        self.camera = camera

    def read(self):
        try:
            return True, self.camera.capture_array()
        except (OSError, RuntimeError):
            return False, None

    def release(self):
        self.camera.stop()
        self.camera.close()


def open_picamera():
    """The Raspberry Pi camera on the ribbon cable (needs picamera2, which apt installs)."""
    try:
        from picamera2 import Picamera2
    except ImportError:
        raise OSError("picamera2 is missing: sudo apt install python3-picamera2, "
                      "and make the .venv with --system-site-packages") from None
    if not Picamera2.global_camera_info():
        raise OSError("no Raspberry Pi camera found")
    camera = Picamera2()
    # picamera2's "RGB888" is blue, green, red in memory, the order OpenCV and prepare() expect
    camera.configure(camera.create_video_configuration(main={"size": (640, 480), "format": "RGB888"}))
    camera.start()
    return PiCapture(camera)


def pick_opener(choice):
    """"webcam", "pi", or "auto": a Raspberry Pi camera if there is one, otherwise the webcam."""
    if choice == "webcam":
        return open_webcam
    if choice == "pi":
        return open_picamera

    def auto():
        try:
            return open_picamera()
        except OSError:
            return open_webcam()
    return auto


class Camera:
    """Reads the webcam all the time in the background, so an old picture is never sent."""

    def __init__(self, opener=open_webcam):
        self.new = threading.Condition()
        self.frame, self.count, self.error = None, 0, None
        self.closing = threading.Event()
        # opened, read and closed by one thread, and a stuck read cannot hang the server
        self.thread = threading.Thread(target=self._read, args=(opener,), daemon=True)
        self.thread.start()

    def _read(self, opener):
        capture, misses = None, 0
        try:
            capture = opener()
            while not self.closing.is_set():
                ok, frame = capture.read()
                if ok:
                    misses = 0
                    with self.new:
                        self.frame, self.count = frame, self.count + 1
                        self.new.notify_all()
                    continue
                misses += 1
                if misses > 20:  # two seconds without one: the camera is gone
                    raise OSError("the camera stopped sending pictures")
                time.sleep(0.1)
        except (OSError, cv2.error) as err:
            with self.new:
                self.error = err
                self.new.notify_all()
        finally:
            if capture is not None:
                capture.release()

    def next_frame(self, timeout=10):
        """The next picture read from now on."""
        with self.new:
            seen = self.count
            if not self.new.wait_for(lambda: self.count > seen or self.error, timeout):
                raise OSError("the camera sends no pictures")
            if self.error:
                raise OSError(f"camera failed: {self.error}")
            return self.frame

    def stop(self):
        self.closing.set()
        self.thread.join(5)


def start_camera(warm_up=2, opener=open_webcam):
    cam = Camera(opener)
    try:
        cam.next_frame()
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


def serve_client(conn, secret, next_image, handshake_limit=10, interval=0):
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
        started = time.monotonic()
        send_msg(conn, encrypt_image(next_image(), key, number))
        time.sleep(max(0, interval - (time.monotonic() - started)))


def handle_client(conn, secret, open_camera, prepare, interval=0):
    """Serve one connection. Whatever goes wrong, return so the next client can connect."""
    cam = None

    def next_image():
        nonlocal cam
        # started here so that only an authenticated client turns the camera on
        if cam is None:
            cam = open_camera()
        return prepare(cam.next_frame())

    with conn:
        try:
            serve_client(conn, secret, next_image, interval=interval)
        except (OSError, ValueError) as err:
            print(f"[SERVER] Client dropped: {err!r}")
        finally:
            if cam:
                cam.stop()


def main():
    parser = argparse.ArgumentParser(description="Send webcam pictures securely.")
    parser.add_argument("host", nargs="?", default="127.0.0.1", help="address to listen on")
    parser.add_argument("--port", type=int, default=5555)
    parser.add_argument("--secret", default="secret.key")
    parser.add_argument("--signing-key", default="signing.key")
    parser.add_argument("--interval", type=float, default=1.0, help="seconds between pictures")
    parser.add_argument("--camera", choices=["auto", "webcam", "pi"], default="auto",
                        help="pi = Raspberry Pi ribbon camera, webcam = USB or built-in, auto = pi if found")
    args = parser.parse_args()
    if not 0 <= args.interval <= 30:  # the client gives up after 60 s without a picture
        parser.error("--interval must be between 0 and 30 seconds")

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

    def prepare(frame):
        Image.fromarray(frame[:, :, ::-1]).save("filename.png")  # OpenCV gives blue, green, red
        return prepare_image("filename.png", secret, signing_key)

    opener = pick_opener(args.camera)

    # shortcut: one client at a time, add a thread per client if several must watch at once
    with socket.create_server((args.host, args.port)) as server:
        print(f"[SERVER] Listening on {args.host}:{args.port}")
        while True:
            conn, address = server.accept()
            print(f"[SERVER] Client connected: {address[0]}")
            handle_client(conn, secret, lambda: start_camera(opener=opener), prepare, args.interval)


if __name__ == "__main__":
    main()
