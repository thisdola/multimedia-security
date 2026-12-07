import unittest

import numpy as np
from skimage import data

from robust_watermark import embed as robust_embed
from tamper_watermark import check, embed, highlight

KEY = b"t" * 32
TAKEN = 1_800_000_000_000


class TamperWatermarkTest(unittest.TestCase):
    def setUp(self):
        self.marked = embed(data.chelsea(), KEY, TAKEN)  # 300x451: leftover pixels on both edges

    def test_untouched_picture(self):
        intact, taken = check(self.marked, KEY)
        self.assertTrue(intact.all())
        self.assertEqual(taken, TAKEN)

    def test_one_changed_pixel_marks_only_its_block(self):
        for y, x, channel in [(40, 70, 0), (299, 450, 2), (0, 0, 2), (15, 15, 2)]:
            edited = self.marked.copy()
            edited[y, x, channel] ^= 1
            intact, _ = check(edited, KEY)
            self.assertEqual(
                np.argwhere(~intact).tolist(),
                [[min(y // 16, intact.shape[0] - 1), min(x // 16, intact.shape[1] - 1)]])

    def test_block_from_another_genuine_picture_is_found(self):
        older = embed(data.chelsea(), KEY, TAKEN - 5000)
        mixed = self.marked.copy()
        mixed[32:48, 64:80] = older[32:48, 64:80]
        self.assertEqual(np.argwhere(~check(mixed, KEY)[0]).tolist(), [[2, 4]])

    def test_moved_block_cropped_picture_and_wrong_key(self):
        moved = self.marked.copy()
        moved[0:16, 0:16] = self.marked[16:32, 16:32]
        self.assertFalse(check(moved, KEY)[0][0, 0])
        self.assertFalse(check(self.marked[:-16], KEY)[0].any())
        self.assertFalse(check(self.marked, b"x" * 32)[0].any())

    def test_robust_mark_survives_the_fragile_one(self):
        from robust_watermark import error_rate
        both = embed(robust_embed(data.astronaut(), b"payload", KEY), KEY, TAKEN)
        self.assertEqual(error_rate(both, b"payload", KEY), 0)

    def test_highlight_reddens_only_changed_blocks(self):
        intact = check(self.marked, KEY)[0]
        intact[1, 1] = False
        shown = highlight(self.marked, intact)
        changed = np.any(shown != self.marked, axis=2)
        self.assertTrue(changed[16:32, 16:32].any())
        changed[16:32, 16:32] = False
        self.assertFalse(changed.any())


if __name__ == "__main__":
    unittest.main()
