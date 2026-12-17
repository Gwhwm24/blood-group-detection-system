from __future__ import annotations

import cv2
import numpy as np

from src.config import Settings


def synthetic_card(settings: Settings) -> np.ndarray:
    """A repeatable, textured prepared-card stand-in for non-clinical testing."""
    rng = np.random.default_rng(42)
    image = rng.normal(165, 16, size=(720, 1200, 3)).clip(0, 255).astype(np.uint8)
    height, width = image.shape[:2]
    for index, (reagent, (x, y, w, h)) in enumerate(settings.roi_template.items()):
        left, top = round(x * width), round(y * height)
        right, bottom = round((x + w) * width), round((y + h) * height)
        cv2.rectangle(image, (left, top), (right, bottom), (230, 230, 230), -1)
        if index in (0, 2):
            for _ in range(45):
                px = int(rng.integers(left + 8, right - 8))
                py = int(rng.integers(top + 8, bottom - 8))
                radius = int(rng.integers(2, 8))
                shade = int(rng.integers(35, 95))
                cv2.circle(image, (px, py), radius, (shade, shade, shade), -1)
        else:
            for line in range(top + 8, bottom, 22):
                cv2.line(image, (left + 8, line), (right - 8, line), (175, 175, 175), 1)
    return image

