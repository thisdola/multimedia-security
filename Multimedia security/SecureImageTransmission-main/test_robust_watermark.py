import io
import unittest

import numpy as np
from PIL import Image
from skimage import data

from robust_watermark import embed, extract

PAYLOAD = b"SecureImageTransmission"
KEY = b"k" * 32


class RobustWatermarkTest(unittest.TestCase):
    def setUp(self):
        self.original = data.astronaut()
        self.marked = embed(self.original, PAYLOAD, KEY)

    def test_survives_jpeg_70(self):
        buffer = io.BytesIO()
        Image.fromarray(self.marked).save(buffer, "JPEG", quality=70)
        self.assertEqual(extract(np.array(Image.open(buffer)), len(PAYLOAD), KEY), PAYLOAD)

    def test_wrong_key_or_no_mark_reads_noise(self):
        self.assertNotEqual(extract(self.marked, len(PAYLOAD), b"x" * 32), PAYLOAD)
        self.assertNotEqual(extract(self.original, len(PAYLOAD), KEY), PAYLOAD)

    def test_picture_barely_changes(self):
        difference = self.marked.astype(float) - self.original
        self.assertLess(np.mean(difference**2), 2.0)  # above 45 dB PSNR

    def test_too_small_picture_is_refused(self):
        with self.assertRaises(ValueError):
            embed(self.original[:64, :64], PAYLOAD, KEY)


if __name__ == "__main__":
    unittest.main()
