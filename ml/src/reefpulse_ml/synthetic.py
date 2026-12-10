"""Synthetic T1/T2 pairs with exact change ground truth (Module 4 FE-1/FE-2, CON-17, LI-3).

    pair = make_pair(rgb, mask, rng)
    pair.t1, pair.t2           RGB images (pixel-aligned)
    pair.mask_t1, pair.mask_t2 ground-truth class masks
    pair.change                ground-truth change map (change.classify_change rules)

Segmentation-guided degradation: random live-coral regions (connected components of the
ground-truth mask) are "bleached" in HSV space - saturation removed, brightness raised, tinted
with the water's colour cast - so their label becomes bleached coral. With probability
`recovery_prob` the order is swapped (bleached image = T1, original = T2), which gives recovery
examples. Because only labelled
live-coral pixels are changed, the ground truth is exact by construction.

Pairs are perfectly aligned and contain only simulated bleaching, so change metrics on them are
expected to be higher than on real pairs (CON-17): always label them "Synthetic".
"""

from dataclasses import dataclass

import cv2
import numpy as np

from .change import STABLE, classify_change
from .classes import IGNORE_INDEX, KEY_TO_ID

LIVE, BLEACHED = KEY_TO_ID["live_coral"], KEY_TO_ID["bleached_coral"]


@dataclass
class SyntheticPair:
    t1: np.ndarray
    t2: np.ndarray
    mask_t1: np.ndarray
    mask_t2: np.ndarray
    change: np.ndarray  # exact ground-truth change map for every pixel
    direction: str  # "degradation" | "recovery" | "none"
    changed_fraction: float  # share of live coral that was bleached


def bleach(rgb: np.ndarray, region: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """HSV transform of `region` (bool mask) towards pale, bleached coral.

    In HSV space saturation is cut to 0-10 % and brightness (V) is lifted towards white
    (V + (255 - V) * t), which keeps the coral's texture and does not clip bright corals to flat
    white. The resulting near-grey is then tinted with the scene's own "white" (its brightest
    pixels), because a white skeleton under water takes the colour cast of the water - like the
    naturally bleached corals in the same photo.
    """
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV).astype(np.float32)
    s, v = hsv[..., 1], hsv[..., 2]
    s[region] *= rng.uniform(0.0, 0.1)
    v[region] += (255 - v[region]) * rng.uniform(0.65, 0.9)
    out = cv2.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2RGB).astype(np.float32)
    white = np.percentile(rgb.reshape(-1, 3), 99.5, axis=0)
    white = white / max(float(white.max()), 1.0)  # brightest channel = 1
    out = out * white
    # soften the boundary a little in the image only (labels stay exact)
    soft = cv2.GaussianBlur(region.astype(np.float32), (5, 5), 0)[..., None]
    soft = np.where(region[..., None], 1.0, soft * 0.5)
    return (rgb * (1 - soft) + out * soft).astype(np.uint8)


def make_pair(
    rgb: np.ndarray,
    mask: np.ndarray,
    rng: np.random.Generator,
    fraction: tuple[float, float] = (0.2, 0.7),
    recovery_prob: float = 0.3,
    min_component_px: int = 200,
) -> SyntheticPair:
    """Build one synthetic pair from a labelled image (mask uses 0..5, 255 = unknown)."""
    live = (mask == LIVE).astype(np.uint8)
    n, comp, stats, _ = cv2.connectedComponentsWithStats(live, connectivity=8)
    ids = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] >= min_component_px]
    rng.shuffle(ids)

    target = rng.uniform(*fraction) * live.sum()
    region = np.zeros(mask.shape, bool)
    for i in ids:  # whole components until the target share of live coral is bleached
        if region.sum() >= target:
            break
        region |= comp == i

    degraded_rgb = bleach(rgb, region, rng) if region.any() else rgb.copy()
    degraded_mask = mask.copy()
    degraded_mask[region] = BLEACHED

    if region.any() and rng.random() < recovery_prob:
        t1, m1, t2, m2, direction = degraded_rgb, degraded_mask, rgb.copy(), mask.copy(), "recovery"
    else:
        t1, m1, t2, m2 = rgb.copy(), mask.copy(), degraded_rgb, degraded_mask
        direction = "degradation" if region.any() else "none"

    change = classify_change(m1, m2)
    change[mask == IGNORE_INDEX] = STABLE  # unlabelled pixels were not modified -> truly stable
    frac = float(region.sum() / live.sum()) if live.any() else 0.0
    return SyntheticPair(t1, t2, m1, m2, change, direction, frac)
