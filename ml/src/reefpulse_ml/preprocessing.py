"""Image preprocessing shared by training and by the backend worker at inference (FR5.7).

Keeping one implementation guarantees the model sees uploads exactly as it saw training data.
All functions take / return RGB uint8 numpy arrays (H, W, 3) unless stated otherwise.
"""

import cv2
import numpy as np

IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def gray_world_white_balance(img: np.ndarray) -> np.ndarray:
    """Reduce the blue/green cast of underwater images by equalising channel means."""
    f = img.astype(np.float32)
    means = f.reshape(-1, 3).mean(axis=0)
    f *= means.mean() / np.maximum(means, 1e-6)
    return np.clip(f, 0, 255).astype(np.uint8)


def clahe_luminance(img: np.ndarray, clip_limit: float = 2.0, grid: int = 8) -> np.ndarray:
    """Local contrast enhancement on the L channel only, so colours are not distorted."""
    lab = cv2.cvtColor(img, cv2.COLOR_RGB2LAB)
    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(grid, grid))
    lab[..., 0] = clahe.apply(lab[..., 0])
    return cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)


def color_correct(img: np.ndarray) -> np.ndarray:
    return clahe_luminance(gray_world_white_balance(img))


def resize_long_side(img: np.ndarray, long_side: int, is_mask: bool = False) -> np.ndarray:
    """Resize keeping aspect ratio. Masks use nearest-neighbour so class ids stay valid."""
    h, w = img.shape[:2]
    scale = long_side / max(h, w)
    if scale == 1:
        return img
    size = (round(w * scale), round(h * scale))
    if is_mask:
        interp = cv2.INTER_NEAREST
    else:
        interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    return cv2.resize(img, size, interpolation=interp)


def pad_to_multiple(img: np.ndarray, multiple: int = 32, value: int = 0) -> np.ndarray:
    """Pad bottom/right so both sides are divisible by `multiple` (needed by the encoder)."""
    h, w = img.shape[:2]
    ph, pw = (-h) % multiple, (-w) % multiple
    if ph == 0 and pw == 0:
        return img
    return cv2.copyMakeBorder(img, 0, ph, 0, pw, cv2.BORDER_CONSTANT, value=value)


def normalize(img: np.ndarray) -> np.ndarray:
    """uint8 RGB -> float32 (H, W, 3) normalised with ImageNet statistics (encoder pretraining)."""
    return (img.astype(np.float32) / 255.0 - IMAGENET_MEAN) / IMAGENET_STD
