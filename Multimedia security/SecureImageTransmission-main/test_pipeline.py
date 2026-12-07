import io
import os
import socket
import struct
import tempfile
import threading
import time
import unittest

import numpy as np
from cryptography.exceptions import InvalidTag
from PIL import Image

from client import receive_images, save_checked
from dec import decrypt_image
from enc import encrypt_image
from protocol import recv_msg
from robust_watermark import watermark_key
from signature import check_signature, create_keys, load_private, load_public
from server_enchanced import next_frame, prepare_image, serve_client
from verify import check

SECRET = os.urandom(32)
MARK_KEY = watermark_key(SECRET)


class PipelineTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        create_keys(os.path.join(self.dir, "signing.key"), os.path.join(self.dir, "signing.pub"))
        self.signing = load_private(os.path.join(self.dir, "signing.key"))
        self.public = load_public(os.path.join(self.dir, "signing.pub"))
        self.picture = os.path.join(self.dir, "picture.png")
        pixels = np.random.default_rng(1).integers(0, 256, (256, 320, 3), dtype=np.uint8)
        Image.fromarray(pixels).save(self.picture)

    def run_session(self, client_secret, images):
        server_sock, client_sock = socket.socketpair()
        client_sock.settimeout(10)
        queue = iter(images)
        server_errors = []

        def next_image():
            try:
                return next(queue)
            except StopIteration:
                raise ConnectionError("no more images")

        def server():
            with server_sock:
                try:
                    serve_client(server_sock, SECRET, next_image)
                except (OSError, ValueError) as err:
                    server_errors.append(err)

        thread = threading.Thread(target=server)
        thread.start()
        with client_sock:
            try:
                receive_images(client_sock, client_secret, self.public, os.path.join(self.dir, "out"))
            except (OSError, ValueError) as err:
                client_error = err
        thread.join()
        return client_error, server_errors[0]

    def test_two_images_arrive_unchanged(self):
        first = prepare_image(self.picture, SECRET, self.signing)
        second = prepare_image(self.picture, SECRET, self.signing)
        error, _ = self.run_session(SECRET, [first, second])
        self.assertIsInstance(error, ConnectionError)
        saved = os.path.join(self.dir, "out", "filenameDec.png")
        with open(saved, "rb") as f:
            self.assertEqual(f.read(), second)

        self.assertIsNotNone(check_signature(saved, self.public))
        found, intact, _ = check(saved, SECRET)
        self.assertTrue(found and intact.all())

        jpeg = os.path.join(self.dir, "resaved.jpg")
        with Image.open(saved) as picture:
            picture.save(jpeg, quality=90)
        found, intact, _ = check(jpeg, SECRET)
        self.assertTrue(found)
        self.assertFalse(intact.any())
        self.assertFalse(check(jpeg, os.urandom(32))[0])
        self.assertIsNone(check_signature(jpeg, self.public))

    def test_fake_server_with_the_secret_but_no_signing_key_is_refused(self):
        create_keys(os.path.join(self.dir, "fake.key"), os.path.join(self.dir, "fake.pub"))
        fake = load_private(os.path.join(self.dir, "fake.key"))
        error, _ = self.run_session(SECRET, [prepare_image(self.picture, SECRET, fake)])
        self.assertIn("signature", str(error))
        self.assertEqual(os.listdir(os.path.join(self.dir, "out")), [])

    def test_wrong_secret_gets_nothing(self):
        client_error, server_error = self.run_session(os.urandom(32), [b"private"])
        self.assertIsInstance(client_error, (ValueError, ConnectionError))
        self.assertIsInstance(server_error, (ValueError, ConnectionError))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "out")))

    def test_slow_stranger_is_cut_off(self):
        with socket.create_server(("127.0.0.1", 0)) as listener:
            stranger = socket.create_connection(listener.getsockname())
            conn, _ = listener.accept()
        stop = threading.Event()

        def drip():
            try:
                stranger.sendall(struct.pack(">I", 1000))
                while not stop.wait(0.2):
                    stranger.sendall(b"x")
            except OSError:
                pass

        thread = threading.Thread(target=drip)
        thread.start()
        start = time.monotonic()
        with conn, stranger:
            with self.assertRaises(OSError):
                serve_client(conn, SECRET, lambda: b"private", handshake_limit=2)
            stop.set()
            thread.join()
        self.assertLess(time.monotonic() - start, 6)

    def test_changed_or_replayed_data_is_rejected(self):
        key = os.urandom(32)
        blob = encrypt_image(b"picture", key, 0)
        with self.assertRaises(InvalidTag):
            decrypt_image(blob[:-1] + bytes([blob[-1] ^ 1]), key, 0)
        with self.assertRaises(InvalidTag):
            decrypt_image(blob, key, 1)

    def test_picture_without_watermark_is_not_kept(self):
        data = io.BytesIO()
        Image.new("RGB", (320, 256)).save(data, "PNG")
        folder = os.path.join(self.dir, "out")
        with self.assertRaises(ValueError):
            save_checked(data.getvalue(), folder, MARK_KEY, self.public)
        self.assertEqual(os.listdir(folder), [])

    def test_camera_is_waited_for(self):
        class Camera:
            def __init__(self, answers):
                self.answers = iter(answers)

            def query_image(self):
                return next(self.answers, False)

            def get_image(self):
                return "frame"

        self.assertEqual(next_frame(Camera([False, False, True])), "frame")
        with self.assertRaises(SystemExit):
            next_frame(Camera([]), timeout=0.2)

        class DroppedCamera:
            def query_image(self):
                raise SystemError("Camera disconnected")

        with self.assertRaises(OSError):
            next_frame(DroppedCamera())

    def test_huge_length_is_refused(self):
        with self.assertRaises(ValueError):
            recv_msg(io.BytesIO(struct.pack(">I", 2**31)))


if __name__ == "__main__":
    unittest.main()
