import sys
import types
import unittest
from unittest import mock

import server_enchanced as server


def fake_picamera2(cameras=("imx708",)):
    """A stand-in for the picamera2 module, which exists only on a Raspberry Pi."""
    made = []

    class Picamera2:
        def __init__(self):
            self.log = []
            made.append(self)

        @staticmethod
        def global_camera_info():
            return list(cameras)

        def create_video_configuration(self, main):
            return main

        def configure(self, config):
            self.log.append(("configure", config))

        def start(self):
            self.log.append("start")

        def capture_array(self):
            return "frame"

        def stop(self):
            self.log.append("stop")

        def close(self):
            self.log.append("close")

    return types.SimpleNamespace(Picamera2=Picamera2), made


class PiCameraTest(unittest.TestCase):
    def test_pi_camera_reads_like_a_capture_and_is_released(self):
        module, made = fake_picamera2()
        with mock.patch.dict(sys.modules, {"picamera2": module}):
            capture = server.open_picamera()
        self.assertEqual(capture.read(), (True, "frame"))
        self.assertEqual(made[0].log[0], ("configure", {"size": (640, 480), "format": "RGB888"}))
        capture.release()
        self.assertEqual(made[0].log[-2:], ["stop", "close"])

    def test_a_failed_read_is_a_miss_not_a_crash(self):
        module, made = fake_picamera2()
        with mock.patch.dict(sys.modules, {"picamera2": module}):
            capture = server.open_picamera()
        made[0].capture_array = mock.Mock(side_effect=RuntimeError("camera lost"))
        self.assertEqual(capture.read(), (False, None))

    def test_missing_library_or_camera_says_what_to_do(self):
        with mock.patch.dict(sys.modules, {"picamera2": None}):
            with self.assertRaisesRegex(OSError, "apt install python3-picamera2"):
                server.open_picamera()
        module, _ = fake_picamera2(cameras=())
        with mock.patch.dict(sys.modules, {"picamera2": module}):
            with self.assertRaisesRegex(OSError, "no Raspberry Pi camera"):
                server.open_picamera()

    def test_auto_uses_the_pi_camera_else_the_webcam(self):
        module, _ = fake_picamera2()
        with mock.patch.dict(sys.modules, {"picamera2": module}):
            self.assertIsInstance(server.pick_opener("auto")(), server.PiCapture)
        with mock.patch.dict(sys.modules, {"picamera2": None}), \
                mock.patch.object(server, "open_webcam", return_value="webcam"):
            self.assertEqual(server.pick_opener("auto")(), "webcam")
            with self.assertRaises(OSError):
                server.pick_opener("pi")()


if __name__ == "__main__":
    unittest.main()
