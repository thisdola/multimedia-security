import argparse
import itertools
import os
import socket
from pathlib import Path

from cryptography.exceptions import UnsupportedAlgorithm

from Compress import compress
from Watermarking import Watermarking, WATERMARK
from enc import encrypt_image
from protocol import handshake, load_secret, send_msg


def find_camera():
    import pygame.camera
    pygame.camera.init()
    cameras = pygame.camera.list_cameras()
    if not cameras:
        raise SystemExit("Error: camera not found")
    return cameras[0]


def capture(camera, path):
    import pygame.camera
    import pygame.image
    cam = pygame.camera.Camera(camera, (640, 480))
    cam.start()
    try:
        pygame.image.save(cam.get_image(), path)
    finally:
        cam.stop()


def prepare_image(path):
    """Compress and watermark the picture in place, return its bytes."""
    compress(path, path)
    Watermarking(path, path, WATERMARK).embed_watermark()
    return Path(path).read_bytes()


def serve_client(conn, secret, next_image):
    conn.settimeout(30)
    with conn.makefile("rb") as reader:
        key = handshake(conn, reader, secret, is_server=True)
    for number in itertools.count():
        send_msg(conn, encrypt_image(next_image(), key, number))


def main():
    parser = argparse.ArgumentParser(description="Send webcam pictures securely.")
    parser.add_argument("host", nargs="?", default="127.0.0.1", help="address to listen on")
    parser.add_argument("--port", type=int, default=5555)
    parser.add_argument("--secret", default="secret.key")
    args = parser.parse_args()

    if not os.path.exists(args.secret):
        with open(args.secret, "xb") as f:
            f.write(os.urandom(32))
        print(f"Created {args.secret}. Copy it to the client by a safe route (USB stick, scp).")
    secret = load_secret(args.secret)
    camera = find_camera()

    def next_image():
        capture(camera, "filename.png")
        return prepare_image("filename.png")

    # shortcut: one client at a time, add a thread per client if several must watch at once
    with socket.create_server((args.host, args.port)) as server:
        print(f"[SERVER] Listening on {args.host}:{args.port}")
        while True:
            conn, address = server.accept()
            print(f"[SERVER] Client connected: {address[0]}")
            with conn:
                try:
                    serve_client(conn, secret, next_image)
                except (OSError, ValueError, UnsupportedAlgorithm) as err:
                    print(f"[SERVER] Client dropped: {err!r}")


if __name__ == "__main__":
    main()
