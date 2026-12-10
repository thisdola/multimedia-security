import contextlib
import io
import os
import tempfile
import time
import unittest
from unittest import mock

from run import ADDRESS_FILE, KEYS, plan, run


class RunTest(unittest.TestCase):
    def test_when_one_part_ends_the_others_are_stopped(self):
        with tempfile.TemporaryDirectory() as folder:
            ready, alive = os.path.join(folder, "ready"), os.path.join(folder, "alive")
            first = ["-c", f"import time; open({ready!r}, 'w').close()\nwhile True:\n"
                           f" open({alive!r}, 'a').write('.'); time.sleep(0.1)"]
            started = []
            with contextlib.redirect_stdout(io.StringIO()):
                code = run(first, [["-c", "import time; time.sleep(1)"]], ready,
                           lambda: started.append(True), delay=0.2)
            self.assertEqual((code, started), (1, [True]))
            size = os.path.getsize(alive)
            time.sleep(0.5)
            self.assertEqual(os.path.getsize(alive), size)  # the first program is gone

    def test_a_crashed_camera_program_is_started_again(self):
        with tempfile.TemporaryDirectory() as folder:
            ready, starts = os.path.join(folder, "ready"), os.path.join(folder, "starts")
            camera = ["-c", f"""
import os, time
open({ready!r}, 'w').close()
open({starts!r}, 'a').write('.')
if os.path.getsize({starts!r}) == 1:
    time.sleep(1)
    os._exit(3)
time.sleep(60)
"""]
            until_restarted = ["-c", f"""
import os, time
while os.path.getsize({starts!r}) < 2:
    time.sleep(0.1)
"""]
            with contextlib.redirect_stdout(io.StringIO()):
                run(camera, [until_restarted], ready, lambda: None, delay=0.2, restart_first=True, pause=0.1)
            self.assertEqual(os.path.getsize(starts), 2)

    def test_a_camera_program_that_cannot_start_is_not_retried(self):
        with contextlib.redirect_stdout(io.StringIO()):
            code = run(["-c", "raise SystemExit(1)"], [], __file__, self.fail, delay=0.5, restart_first=True)
        self.assertEqual(code, 1)


class RoleTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)

    def test_camera_listens_on_the_given_address(self):
        first, others, _, message = plan("camera", "192.168.1.20")
        self.assertEqual((first, others), (["server_enchanced.py", "192.168.1.20"], []))
        self.assertIn("192.168.1.20", message)

    def test_start_is_refused_in_a_viewer_folder(self):
        open("signing.pub", "w").close()
        for role in ("both", "camera"):
            with self.assertRaises(SystemExit):
                plan(role, "192.168.1.20")

    def test_viewer_needs_the_keys_and_remembers_the_address(self):
        with self.assertRaises(SystemExit):
            plan("viewer", "192.168.1.20")
        for name in KEYS:
            open(name, "w").close()
        self.assertEqual(plan("viewer", "192.168.1.20")[0], ["client.py", "192.168.1.20"])
        with mock.patch("builtins.input", return_value=""):  # Enter keeps the saved one
            self.assertEqual(plan("viewer", None)[0], ["client.py", "192.168.1.20"])
        with mock.patch("builtins.input", return_value="192.168.1.25"):
            self.assertEqual(plan("viewer", None)[0], ["client.py", "192.168.1.25"])
        self.assertEqual(plan("viewer", "192.168.1.30")[0], ["client.py", "192.168.1.30"])
        with open(ADDRESS_FILE) as f:
            self.assertEqual(f.read(), "192.168.1.30")

    def test_viewer_watches_several_cameras(self):
        for name in KEYS:
            open(name, "w").close()
        expected = ["client.py", "192.168.1.20", "192.168.1.21:6000"]
        self.assertEqual(plan("viewer", ["192.168.1.20", "192.168.1.21:6000"])[0], expected)
        with open(ADDRESS_FILE) as f:
            self.assertEqual(f.read(), "192.168.1.20 192.168.1.21:6000")
        with mock.patch("builtins.input", return_value=""):  # Enter keeps both
            self.assertEqual(plan("viewer", [])[0], expected)
        with mock.patch("builtins.input", return_value="10.0.0.1, 10.0.0.2"):
            self.assertEqual(plan("viewer", None)[0], ["client.py", "10.0.0.1", "10.0.0.2"])

    def test_a_camera_computer_has_one_address(self):
        with self.assertRaises(SystemExit):
            plan("camera", ["192.168.1.20", "192.168.1.21"])


if __name__ == "__main__":
    unittest.main()
