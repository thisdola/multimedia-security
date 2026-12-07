"""Keep the signed picture when something moves. The files are stored byte for byte."""
import io
import os
import re

import numpy as np
from PIL import Image

KEEP = 500  # newest pictures kept, about 150 MB at 640x480
GAP_MS = 5000  # at most one saved picture in this time while movement goes on
NAME = re.compile(r"[0-9]{1,20}[.]png")


def small(data):
    """A tiny grey version: averaging hides camera noise and the watermarks."""
    with Image.open(io.BytesIO(data)) as picture:
        return np.asarray(picture.convert("L").resize((64, 48), Image.BOX), dtype=np.int16)


def moved(before, now, percent):
    """True if more than `percent` of the picture changed."""
    difference = now - before
    difference = difference - np.median(difference)  # ignore the whole picture getting lighter or darker
    return 100 * np.mean(np.abs(difference) > 15) > percent


def times(folder):
    """Capture times (ms) of the saved pictures, newest first."""
    try:
        names = os.listdir(folder)
    except FileNotFoundError:
        return []
    return sorted((int(name[:-4]) for name in names if NAME.fullmatch(name)), reverse=True)


class Recorder:
    def __init__(self, folder, percent=1.0, keep=KEEP):
        self.folder, self.percent, self.keep = folder, percent, keep
        self.before = self.saved_ms = None

    def add(self, data, taken_ms):
        """Look at one received picture. True if it was saved."""
        if not self.percent:
            return False
        now = small(data)
        before, self.before = self.before, now
        if before is None or not moved(before, now, self.percent):
            return False
        if self.saved_ms is not None and abs(taken_ms - self.saved_ms) < GAP_MS:
            return False
        try:
            os.makedirs(self.folder, exist_ok=True)
            part = os.path.join(self.folder, "saving")
            with open(part, "wb") as f:
                f.write(data)
            os.replace(part, os.path.join(self.folder, f"{taken_ms}.png"))
            for old in times(self.folder)[self.keep:]:
                os.remove(os.path.join(self.folder, f"{old}.png"))
        except OSError as err:  # a full or locked disk must not stop the live view
            print(f"[CLIENT] Could not keep the picture: {err}")
            return False
        self.saved_ms = taken_ms
        return True
