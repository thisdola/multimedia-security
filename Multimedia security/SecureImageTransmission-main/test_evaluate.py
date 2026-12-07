import unittest

from skimage import data

from Watermarking import Watermarking, WATERMARK
from evaluate import bit_error_rate, lsb_embed, lsb_extract


class EvaluateTest(unittest.TestCase):
    def test_bit_error_rate(self):
        bits = Watermarking.str_to_bin(WATERMARK)
        self.assertEqual(bit_error_rate(bits), 0)
        self.assertEqual(bit_error_rate(bits.translate(str.maketrans("01", "10"))), 1)

    def test_untouched_mark_is_read_back(self):
        self.assertEqual(bit_error_rate(lsb_extract(lsb_embed(data.chelsea()))), 0)


if __name__ == "__main__":
    unittest.main()
