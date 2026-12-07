import contextlib
import io
import os
import tempfile
import time
import unittest

from run import run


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


if __name__ == "__main__":
    unittest.main()
