"""Keep the signed picture when something moves. The files are stored byte for byte."""
import io
import os
import re
import time

import numpy as np
from PIL import Image

MAX_AGE_S = 7 * 24 * 3600
MAX_BYTES = 2_000_000_000
GAP_MS = 5000  # first wait between two saved pictures
LONGEST_GAP_MS = 30_000  # the wait doubles up to this while movement goes on
QUIET_MS = 30_000  # this long without movement starts afresh
NAME = re.compile(r"[0-9]{1,20}[.]png")
SHOWN_LABELS = ("person", "cat", "dog", "car")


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


def label(folder, taken):
    """What was seen in a saved picture, kept beside it so the signed file stays untouched."""
    try:
        with open(os.path.join(folder, f"{taken}.txt"), encoding="ascii") as f:
            text = f.read(16)
    except (OSError, ValueError):
        return None
    return text if text in SHOWN_LABELS else None


def prune(folder, max_age=MAX_AGE_S, max_bytes=MAX_BYTES):
    """Delete pictures older than max_age, and the oldest ones beyond max_bytes."""
    total, oldest_allowed = 0, time.time() - max_age
    for taken in times(folder):  # newest first
        path = os.path.join(folder, f"{taken}.png")
        try:
            info = os.stat(path)
            total += info.st_size
            # age from this computer's clock: a wrong camera clock must not wipe the history
            if total > max_bytes or info.st_mtime < oldest_allowed:
                os.remove(path)
                os.remove(path[:-4] + ".txt")
        except OSError:  # being read right now: the next save tries again
            pass


class Recorder:
    def __init__(self, folder, percent=1.0, label=lambda data: None):
        self.folder, self.percent, self.label = folder, percent, label
        self.before = self.saved_ms = self.moved_ms = None
        self.gap = GAP_MS

    def add(self, data, taken_ms):
        """Look at one received picture. True if it was saved."""
        if not self.percent:
            return False
        now = small(data)
        before, self.before = self.before, now
        if before is None or not moved(before, now, self.percent):
            return False
        if self.moved_ms is None or abs(taken_ms - self.moved_ms) > QUIET_MS:
            self.gap, self.saved_ms = GAP_MS, None
        self.moved_ms = taken_ms
        if self.saved_ms is not None:
            if abs(taken_ms - self.saved_ms) < self.gap:
                return False
            self.gap = min(self.gap * 2, LONGEST_GAP_MS)
        try:
            os.makedirs(self.folder, exist_ok=True)
            part = os.path.join(self.folder, "saving")
            with open(part, "wb") as f:
                f.write(data)
            # shortcut: only saved pictures are looked at, so someone who appears during the wait
            # is not labelled; run on every moving picture if that matters
            seen = self.label(data)
            if seen:  # written first, so the dashboard never lists the picture without it
                with open(os.path.join(self.folder, f"{taken_ms}.txt"), "w", encoding="ascii") as f:
                    f.write(seen)
            os.replace(part, os.path.join(self.folder, f"{taken_ms}.png"))
        except OSError as err:  # a full or locked disk must not stop the live view
            print(f"[CLIENT] Could not keep the picture: {err}")
            return False
        self.saved_ms = taken_ms
        prune(self.folder)
        return True
