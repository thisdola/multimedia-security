"""Say what is in a picture: a person, an animal or a car. A hint for the viewer, not proof."""
import io
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

MODEL = Path(__file__).parent / "models" / "yolox_nano.onnx"
SIZE = 416
SURE = 0.4  # lowest score that counts
CLASSES = {"person": 0, "cat": 15, "dog": 16, "car": 2}  # the model's numbers, most important first


class Detector:
    def __init__(self):
        # read the bytes here: OpenCV cannot open paths with non-English letters on Windows
        self.net = cv2.dnn.readNetFromONNX(np.frombuffer(MODEL.read_bytes(), np.uint8))

    def label(self, data):
        """"person", "cat", "dog", "car" or None for the bytes of one picture."""
        with Image.open(io.BytesIO(data)) as picture:
            picture = picture.convert("RGB")
            picture.thumbnail((SIZE, SIZE))
            colours = np.array(picture)[:, :, ::-1]  # the model wants blue, green, red
        square = np.full((SIZE, SIZE, 3), 114, np.float32)
        square[:colours.shape[0], :colours.shape[1]] = colours
        self.net.setInput(cv2.dnn.blobFromImage(square))
        found = self.net.forward()[0]  # one row per place: box, "is a thing", 80 class scores
        scores = (found[:, 4:5] * found[:, 5:]).max(axis=0)
        return next((name for name, number in CLASSES.items() if scores[number] >= SURE), None)
