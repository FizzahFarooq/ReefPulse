"""Segmentation models used by the analysis job.

Every segmenter takes an RGB uint8 image (H, W, 3) and returns
    mask        uint8 (H, W) with class ids 0..5 (see reefpulse_ml.classes)
    confidence  float32 (H, W) in [0, 1] - the model's probability for the chosen class

StubSegmenter is a PLACEHOLDER: simple colour rules, no learning. It lets the whole pipeline
(upload -> queue -> results) be built and tested before the trained model exists. Phase 3 adds
the real model behind the same interface; nothing else in the pipeline has to change.
"""

from functools import cache

import cv2
import numpy as np
from flask import current_app
from reefpulse_ml.classes import KEY_TO_ID


class StubSegmenter:
    name = "stub-colour-rules"
    color_correction = True  # FR5.7; the trained model will declare its own preprocessing

    def predict(self, rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        hsv = cv2.cvtColor(cv2.GaussianBlur(rgb, (7, 7), 0), cv2.COLOR_RGB2HSV)
        h, s, v = (hsv[..., i].astype(np.int16) for i in range(3))  # OpenCV hue is 0..179

        mask = np.full(rgb.shape[:2], KEY_TO_ID["live_coral"], dtype=np.uint8)
        rules = [  # later rules win
            ((h >= 10) & (h <= 30) & (s < 110) & (v > 110), "substrate"),  # pale sand
            ((h >= 5) & (h <= 25) & (s >= 90) & (v < 140), "dead_coral"),  # dull brown
            ((h >= 30) & (h <= 85) & (s >= 60), "algae"),  # green / yellow-green
            ((h >= 86) & (h <= 130) & (s >= 50), "others"),  # blue water
            ((s < 35) & (v > 200), "bleached_coral"),  # bright white
            (v < 35, "others"),  # too dark to tell
        ]
        for cond, key in rules:
            mask[cond] = KEY_TO_ID[key]
        mask = cv2.medianBlur(mask, 9)  # remove speckle so regions look like regions
        confidence = np.full(mask.shape, 0.5, dtype=np.float32)  # no real confidence
        return mask, confidence


@cache
def _build(kind: str):
    if kind == "stub":
        return StubSegmenter()
    raise ValueError(f"unknown SEGMENTER '{kind}' (the trained model is added in Phase 3)")


def get_segmenter():
    return _build(current_app.config["SEGMENTER"])
