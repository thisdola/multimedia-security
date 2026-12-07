import cv2
import numpy as np
from sklearn.cluster import MiniBatchKMeans


def compress(image_path, output_path):
    """Reduce the image to 40 colours."""
    img = cv2.imread(image_path)
    if img is None:
        raise ValueError(f"cannot read image {image_path}")
    model = MiniBatchKMeans(40, n_init=3).fit(img.reshape(-1, 3))
    centers = model.cluster_centers_.astype(np.uint8)
    cv2.imwrite(output_path, centers[model.labels_].reshape(img.shape))
