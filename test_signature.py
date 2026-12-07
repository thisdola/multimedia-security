import os
import tempfile
import unittest

import numpy as np
from PIL import Image
from PIL.PngImagePlugin import PngInfo
from skimage import data

from signature import check_signature, create_keys, load_private, load_public, save_signed

TAKEN = 1_800_000_000_000


class SignatureTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        create_keys(self.path("signing.key"), self.path("signing.pub"))
        self.public = load_public(self.path("signing.pub"))
        self.img = data.chelsea()
        save_signed(self.img, self.path("p.png"), load_private(self.path("signing.key")), TAKEN)
        with Image.open(self.path("p.png")) as picture:
            self.fields = dict(picture.text)

    def path(self, name):
        return os.path.join(self.dir, name)

    def resave(self, img, **changed):
        info = PngInfo()
        for name, value in {**self.fields, **changed}.items():
            info.add_text(name, value)
        Image.fromarray(img).save(self.path("copy.png"), pnginfo=info)
        return check_signature(self.path("copy.png"), self.public)

    def test_genuine_picture_and_lossless_copy(self):
        self.assertEqual(check_signature(self.path("p.png"), self.public), TAKEN)
        self.assertEqual(self.resave(self.img), TAKEN)

    def test_changed_pixel_time_or_signature_is_refused(self):
        edited = self.img.copy()
        edited[10, 10, 0] ^= 1
        self.assertIsNone(self.resave(edited))
        self.assertIsNone(self.resave(self.img, taken=str(TAKEN + 1)))
        self.assertIsNone(self.resave(self.img, taken="-5"))
        self.assertIsNone(self.resave(self.img, taken="soon"))
        self.assertIsNone(self.resave(self.img, signature="abc"))

    def test_a_copied_public_key_is_never_replaced(self):
        with open(self.path("signing.pub"), "rb") as f:
            copied = f.read()
        os.remove(self.path("signing.key"))
        with self.assertRaises(SystemExit):
            create_keys(self.path("signing.key"), self.path("signing.pub"))
        with open(self.path("signing.pub"), "rb") as f:
            self.assertEqual(f.read(), copied)
        self.assertFalse(os.path.exists(self.path("signing.key")))

    def test_hidden_area_is_refused(self):
        alpha = np.full(self.img.shape[:2], 255, np.uint8)
        alpha[:50, :50] = 0
        self.assertIsNone(self.resave(np.dstack([self.img, alpha])))

    def test_another_cameras_key_is_refused(self):
        create_keys(self.path("other.key"), self.path("other.pub"))
        self.assertIsNone(check_signature(self.path("p.png"), load_public(self.path("other.pub"))))


if __name__ == "__main__":
    unittest.main()
