import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from client import parse_address
from server_enchanced import prepare_image, serve_client
from signature import create_keys, load_private

HERE = Path(__file__).parent


class ClientTest(unittest.TestCase):
    def test_addresses(self):
        self.assertEqual(parse_address("10.0.0.5", 5555), ("10.0.0.5", 5555))
        self.assertEqual(parse_address("10.0.0.5:6000", 5555), ("10.0.0.5", 6000))

    def test_two_cameras_get_a_folder_each(self):
        secret = os.urandom(32)
        with tempfile.TemporaryDirectory() as work:
            os.chdir(work)
            Path("secret.key").write_bytes(secret)
            create_keys("signing.key", "signing.pub")
            signing = load_private("signing.key")
            ports = []

            def camera(seed):
                path = os.path.join(work, f"cam{seed}.png")
                pixels = np.random.default_rng(seed).integers(0, 256, (240, 320, 3), dtype=np.uint8)
                Image.fromarray(pixels).save(path)
                server = socket.create_server(("127.0.0.1", 0))
                self.addCleanup(server.close)
                ports.append(server.getsockname()[1])

                def serve():
                    conn, _ = server.accept()
                    with conn:
                        try:
                            serve_client(conn, secret, lambda: prepare_image(path, secret, signing), interval=0.2)
                        except (OSError, ValueError):
                            pass
                threading.Thread(target=serve, daemon=True).start()

            camera(1)
            camera(2)
            client = subprocess.Popen([sys.executable, str(HERE / "client.py"),
                                       *[f"127.0.0.1:{p}" for p in ports]],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            wanted = [Path("Downloads") / f"127.0.0.1_{p}" / "filenameDec.png" for p in ports]
            deadline = time.time() + 30
            try:
                while time.time() < deadline and not all(w.exists() for w in wanted):
                    time.sleep(0.2)
                found = all(w.exists() for w in wanted)
            finally:
                client.kill()  # it holds the folder, which Windows will not delete
                client.wait()
                os.chdir(HERE)
            self.assertTrue(found)


if __name__ == "__main__":
    unittest.main()
