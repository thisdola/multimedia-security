import io
import unittest

from PIL import Image
from skimage import data

from detector import Detector


def png(img):
    buffer = io.BytesIO()
    Image.fromarray(img).save(buffer, "PNG")
    return buffer.getvalue()


class DetectorTest(unittest.TestCase):
    def test_real_photos(self):
        detector = Detector()
        self.assertEqual(detector.label(png(data.astronaut())), "person")
        self.assertEqual(detector.label(png(data.camera())), "person")  # a grey picture, as at night
        self.assertEqual(detector.label(png(data.chelsea())), "cat")
        for empty in (data.coffee(), data.brick(), data.rocket()):
            self.assertIsNone(detector.label(png(empty)))


if __name__ == "__main__":
    unittest.main()
