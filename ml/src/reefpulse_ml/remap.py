"""Convert source-dataset label masks (39 or 95 Coralscapes classes) to the 6 ReefPulse classes."""

import json
from pathlib import Path

import numpy as np

from .classes import IGNORE_INDEX, KEY_TO_ID

MAPPINGS_DIR = Path(__file__).resolve().parent / "mappings"


def load_mapping(name_or_path: str) -> dict:
    path = Path(name_or_path)
    if not path.suffix:
        path = MAPPINGS_DIR / f"{name_or_path}.json"
    return json.loads(path.read_text())


def build_lut(mapping: dict) -> np.ndarray:
    """256-entry lookup table: source id -> ReefPulse id. Unknown / unlabelled -> IGNORE_INDEX."""
    lut = np.full(256, IGNORE_INDEX, dtype=np.uint8)
    for src, key in mapping["mapping"].items():
        lut[int(src)] = KEY_TO_ID[key]
    return lut


def remap_mask(mask: np.ndarray, lut: np.ndarray) -> np.ndarray:
    if mask.ndim != 2:
        raise ValueError(f"expected a single-channel label mask, got shape {mask.shape}")
    return lut[mask]
