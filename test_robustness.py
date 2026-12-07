"""Failures that must not stop the system, and a limit that must stay visible."""
import contextlib
import io
import os
import socket
import tempfile
import threading
import time
import unittest

import numpy as np
from PIL import Image
from skimage import data

import robust_watermark as rw
from client import connect_once
from dashboard import make_server
from protocol import handshake
from server_enchanced import handle_client, serve_client
from verify import examine

SECRET = os.urandom(32)


class ServerLoopTest(unittest.TestCase):
    def connect(self, open_camera):
        server, client = socket.socketpair()
        client.settimeout(10)
        thread = threading.Thread(target=handle_client, args=(server, SECRET, open_camera, bytes))
        thread.start()
        with client, client.makefile("rb") as reader:
            handshake(client, reader, SECRET, is_server=False)
            self.assertEqual(reader.read(1), b"")  # the server hangs up
        thread.join(10)
        self.assertFalse(thread.is_alive())

    def test_broken_cameras_end_the_connection_only(self):
        class Camera:
            stopped = False

            def __init__(self, error):
                self.error = error

            def query_image(self):
                raise self.error("gone")

            def stop(self):
                Camera.stopped = True
                raise RuntimeError("cannot stop either")

        def cannot_open():
            raise OSError("camera in use")

        with contextlib.redirect_stdout(io.StringIO()):
            self.connect(cannot_open)
            for error in (SystemError, RuntimeError):
                self.connect(lambda: Camera(error))  # raises in this thread if anything escapes
        self.assertTrue(Camera.stopped)

    def test_pictures_are_spaced_out(self):
        server, client = socket.socketpair()
        client.settimeout(10)

        def serve():
            with server, contextlib.suppress(OSError):
                serve_client(server, SECRET, lambda: b"picture", interval=0.3)

        thread = threading.Thread(target=serve)
        thread.start()
        with client, client.makefile("rb") as reader:
            handshake(client, reader, SECRET, is_server=False)
            from protocol import recv_msg
            recv_msg(reader)
            started = time.monotonic()
            recv_msg(reader)
            recv_msg(reader)
            self.assertGreater(time.monotonic() - started, 0.5)
        thread.join(10)


class ClientLoopTest(unittest.TestCase):
    def test_no_server_is_reported_not_raised(self):
        with socket.create_server(("127.0.0.1", 0)) as listener:
            address = listener.getsockname()
        reports = []
        with contextlib.redirect_stdout(io.StringIO()):
            connect_once(address, SECRET, None, lambda kind, message: reports.append(kind))
        self.assertEqual(reports, ["disconnected"])


class DashboardPortTest(unittest.TestCase):
    def test_second_dashboard_is_refused(self):
        with tempfile.TemporaryDirectory() as folder, make_server(0, folder, None, None) as first:
            with self.assertRaises(OSError):
                make_server(first.server_port, folder, None, None).server_close()


class CopiedWatermarkTest(unittest.TestCase):
    def test_copied_mark_is_never_reported_as_proof(self):
        key = rw.watermark_key(SECRET)
        genuine = rw.embed(data.astronaut(), rw.WATERMARK, key)
        fake = np.array(Image.fromarray(data.coffee()).resize((512, 512)))
        stolen, rows, columns = rw._blocks(genuine)  # needs no key
        values = rw._blocks(fake)[0]
        change = np.round((values - stolen) / rw.STEP) * rw.STEP + stolen - values
        delta = change.reshape(rows, columns)[:, :, None, None] * rw.PATTERN
        forged = np.clip(np.round(fake + delta.swapaxes(1, 2).reshape(512, 512)[..., None]), 0, 255)
        buffer = io.BytesIO()
        Image.fromarray(forged.astype(np.uint8)).save(buffer, "PNG")
        self.assertEqual(examine(buffer.getvalue(), None, SECRET)["verdict"], "unproven")


if __name__ == "__main__":
    unittest.main()
