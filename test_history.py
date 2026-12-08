import io
import os
import tempfile
import time
import unittest

import numpy as np
from PIL import Image
from skimage import data

import history
import robust_watermark as rw

ROOM = np.array(Image.fromarray(data.coffee()).resize((640, 480)))


def frame(square_at=None, brighter=0, seed=0):
    """The same room with camera noise and the watermark, as the client receives it."""
    img = ROOM.astype(float) + np.random.default_rng(seed).normal(0, 3, ROOM.shape) + brighter
    if square_at is not None:
        img[200:290, square_at:square_at + 90] = (20, 200, 60)
    img = rw.embed(np.clip(img, 0, 255).astype(np.uint8), rw.WATERMARK, b"k" * 32)
    out = io.BytesIO()
    Image.fromarray(img).save(out, "PNG")
    return out.getvalue()


class HistoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = os.path.join(tmp.name, "history")

    def test_still_room_and_light_change_save_nothing(self):
        recorder = history.Recorder(self.folder)
        for number, picture in enumerate([frame(seed=1), frame(seed=2), frame(seed=3, brighter=30)]):
            self.assertFalse(recorder.add(picture, number * 10_000))
        self.assertEqual(history.times(self.folder), [])

    def test_movement_is_saved_unchanged_but_not_too_often(self):
        recorder = history.Recorder(self.folder)
        recorder.add(frame(seed=1), 0)
        moved = frame(square_at=100, seed=2)
        self.assertTrue(recorder.add(moved, 1000))
        with open(os.path.join(self.folder, "1000.png"), "rb") as f:
            self.assertEqual(f.read(), moved)  # byte for byte, so the signature stays valid
        self.assertFalse(recorder.add(frame(square_at=300, seed=3), 2000))
        self.assertTrue(recorder.add(frame(square_at=100, seed=4), 2000 + history.GAP_MS))

    def test_constant_movement_is_saved_less_and_less_often(self):
        recorder = history.Recorder(self.folder)
        pictures = [frame(square_at=100, seed=1), frame(square_at=300, seed=2)]
        recorder.add(pictures[0], 0)
        saved = [second for second in range(1, 121) if recorder.add(pictures[second % 2], second * 1000)]
        self.assertEqual(saved, [1, 6, 16, 36, 66, 96])
        # after a quiet spell the next movement is kept at once
        recorder.add(pictures[0], 121_000)
        self.assertTrue(recorder.add(pictures[1], 200_000))

    def test_label_is_kept_beside_the_unchanged_picture(self):
        recorder = history.Recorder(self.folder, label=lambda data: "person")
        recorder.add(frame(square_at=100, seed=1), 0)
        data = frame(square_at=300, seed=2)
        self.assertTrue(recorder.add(data, 1000))
        self.assertEqual(history.label(self.folder, 1000), "person")
        with open(os.path.join(self.folder, "1000.png"), "rb") as f:
            self.assertEqual(f.read(), data)
        history.prune(self.folder, max_bytes=0)
        self.assertEqual(os.listdir(self.folder), [])

    def test_old_and_surplus_pictures_are_deleted(self):
        os.makedirs(self.folder)
        for number in (1, 2, 3, 4):
            with open(os.path.join(self.folder, f"{number}.png"), "wb") as f:
                f.write(b"x" * 100)
        long_ago = time.time() - history.MAX_AGE_S - 60
        os.utime(os.path.join(self.folder, "4.png"), (long_ago, long_ago))
        history.prune(self.folder, max_bytes=350)  # room for three, newest first
        self.assertEqual(history.times(self.folder), [3, 2])

    def test_zero_turns_it_off_and_a_bad_folder_is_survived(self):
        off = history.Recorder(self.folder, percent=0)
        off.add(frame(), 0)
        self.assertFalse(off.add(frame(square_at=100), 1000))
        blocked = history.Recorder(__file__)  # a file where the folder should be
        blocked.add(frame(), 0)
        self.assertFalse(blocked.add(frame(square_at=100), 1000))


if __name__ == "__main__":
    unittest.main()
