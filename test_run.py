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


if __name__ == "__main__":
    unittest.main()
