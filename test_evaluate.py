import unittest

from skimage import data

from evaluate import bit_error_rate, bits, lsb_embed, lsb_extract
from robust_watermark import WATERMARK


class EvaluateTest(unittest.TestCase):
    def test_bit_error_rate(self):
        self.assertEqual(bit_error_rate(bits(WATERMARK)), 0)
        self.assertEqual(bit_error_rate(1 - bits(WATERMARK)), 1)

    def test_untouched_mark_is_read_back(self):
        self.assertEqual(bit_error_rate(lsb_extract(lsb_embed(data.chelsea()))), 0)


if __name__ == "__main__":
    unittest.main()
