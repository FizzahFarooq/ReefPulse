"""Module 4: T2 -> T1 alignment and change detection (FR5.13, FR7.2-FR7.5, FR7.9).

    aligned = align(t1_rgb, t2_rgb)               # raises AlignmentError if unreliable (FR5.13)
    change = classify_change(mask_t1, mask_t2, aligned.valid)
    stats = change_stats(mask_t1, mask_t2, change, aligned.valid)
    heat = render_heatmap(t1_rgb, change)

Change classes (FR7.9, exactly as the SRS business rule):
    degraded    live coral -> any other class, bleached coral -> dead coral
    recovered   bleached coral -> live coral
    new growth  algae / substrate / others -> live coral
    stable      no change, and every other transition
Pixels outside the overlap of the two images (after warping T2) are NO_DATA and not counted.
"""

from dataclasses import dataclass, field

import cv2
import numpy as np

from .classes import CLASS_KEYS, CLASS_NAMES, KEY_TO_ID, NUM_CLASSES

STABLE, DEGRADED, RECOVERED, NEW_GROWTH = 0, 1, 2, 3
NO_DATA = 255
CHANGE_CLASSES = [
    # id, key, display name, RGB colour (red = degradation, green = recovery, neutral = stable)
    (STABLE, "stable", "Stable", (100, 116, 139)),
    (DEGRADED, "degraded", "Degraded", (231, 76, 60)),
    (RECOVERED, "recovered", "Recovered", (46, 204, 113)),
    (NEW_GROWTH, "new_growth", "New growth", (52, 152, 219)),
]
CHANGE_KEYS = [c[1] for c in CHANGE_CLASSES]

LIVE, BLEACHED, DEAD = KEY_TO_ID["live_coral"], KEY_TO_ID["bleached_coral"], KEY_TO_ID["dead_coral"]
NON_CORAL = [KEY_TO_ID[k] for k in ("algae", "substrate", "others")]
CORAL = [LIVE, BLEACHED, DEAD]


# --- alignment (FR5.13, SI-5.3) ----------------------------------------------------------------


class AlignmentError(ValueError):
    """No reliable T2 -> T1 alignment (too few matching features or an implausible warp)."""


@dataclass
class AlignResult:
    warped: np.ndarray  # T2 in T1's frame, same size as T1
    valid: np.ndarray  # bool, True where warped T2 has image content
    homography: np.ndarray  # 3x3, maps T2 pixel coordinates to T1
    stats: dict = field(default_factory=dict)


# thresholds for a "reliable" alignment
MIN_INLIERS = 25
MIN_INLIER_RATIO = 0.20
MIN_OVERLAP = 0.50  # share of T1 still covered by T2 after warping
MAX_SCALE_CHANGE = 2.0  # area scale between the views (det of the affine part)
MAX_PERSPECTIVE = 0.002


def _features_gray(rgb: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    return cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)  # murky water


def align(t1: np.ndarray, t2: np.ndarray, max_features: int = 5000) -> AlignResult:
    """Warp T2 onto T1 (SIFT features + RANSAC homography); AlignmentError if unreliable."""
    sift = cv2.SIFT_create(nfeatures=max_features)
    k1, d1 = sift.detectAndCompute(_features_gray(t1), None)
    k2, d2 = sift.detectAndCompute(_features_gray(t2), None)
    stats = {"method": "sift-ransac-homography", "keypoints_t1": len(k1), "keypoints_t2": len(k2)}
    if d1 is None or d2 is None or len(k1) < MIN_INLIERS or len(k2) < MIN_INLIERS:
        raise AlignmentError("too few features to align the images")

    pairs = cv2.BFMatcher(cv2.NORM_L2).knnMatch(d2, d1, k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
    stats["matches"] = len(good)
    if len(good) < MIN_INLIERS:
        raise AlignmentError(f"only {len(good)} feature matches")

    src = np.float32([k2[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([k1[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    hom, inl = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
    if hom is None:
        raise AlignmentError("no homography found")
    inliers = int(inl.sum())
    stats.update(inliers=inliers, inlier_ratio=round(inliers / len(good), 4))
    if inliers < MIN_INLIERS or inliers / len(good) < MIN_INLIER_RATIO:
        raise AlignmentError(f"only {inliers} consistent matches ({inliers / len(good):.0%})")

    det = float(np.linalg.det(hom[:2, :2]))
    plausible = 1 / MAX_SCALE_CHANGE <= det <= MAX_SCALE_CHANGE
    if not plausible or max(abs(hom[2, :2])) > MAX_PERSPECTIVE:
        raise AlignmentError(f"implausible warp (scale {det:.2f})")

    h, w = t1.shape[:2]
    warped = cv2.warpPerspective(t2, hom, (w, h), flags=cv2.INTER_LINEAR, borderValue=0)
    content = np.full(t2.shape[:2], 255, np.uint8)
    valid = cv2.warpPerspective(content, hom, (w, h), flags=cv2.INTER_NEAREST, borderValue=0)
    valid = cv2.erode(valid, np.ones((5, 5), np.uint8)) > 0  # drop interpolated border pixels
    overlap = float(valid.mean())
    stats["overlap"] = round(overlap, 4)
    if overlap < MIN_OVERLAP:
        raise AlignmentError(f"the images overlap only {overlap:.0%}")

    proj = cv2.perspectiveTransform(src[inl.ravel() == 1], hom)
    stats["reprojection_error_px"] = round(
        float(np.linalg.norm(proj - dst[inl.ravel() == 1], axis=2).mean()), 3
    )
    stats["homography"] = [[round(float(v), 6) for v in row] for row in hom]
    return AlignResult(warped=warped, valid=valid, homography=hom, stats=stats)


# --- change detection (FR7.9) ------------------------------------------------------------------


def classify_change(m1: np.ndarray, m2: np.ndarray, valid: np.ndarray | None = None) -> np.ndarray:
    """Per-pixel change class from two aligned class-id masks (uint8, values 0..5)."""
    change = np.full(m1.shape, STABLE, np.uint8)
    change[(m1 == LIVE) & (m2 != LIVE)] = DEGRADED
    change[(m1 == BLEACHED) & (m2 == DEAD)] = DEGRADED
    change[(m1 == BLEACHED) & (m2 == LIVE)] = RECOVERED
    change[np.isin(m1, NON_CORAL) & (m2 == LIVE)] = NEW_GROWTH
    bad = (m1 >= NUM_CLASSES) | (m2 >= NUM_CLASSES)  # ignore / unlabelled ids
    if valid is not None:
        bad |= ~valid
    change[bad] = NO_DATA
    return change


def change_stats(m1: np.ndarray, m2: np.ndarray, change: np.ndarray, top: int = 5) -> dict:
    """Area %, Change Rate, net change and transition matrix (FR7.3-FR7.5) over compared pixels."""
    sel = change != NO_DATA
    n = int(sel.sum())
    if n == 0:
        raise AlignmentError("no overlapping pixels to compare")
    pct = lambda count: 100.0 * float(count) / n  # noqa: E731

    area = {k: pct((change[sel] == i).sum()) for i, k, *_ in CHANGE_CLASSES}
    change_rate = area["degraded"] + area["recovered"] + area["new_growth"]  # FR7.5 rule
    net = area["recovered"] - area["degraded"]  # FR7.4 arrow: down if negative

    flat = m1[sel].astype(np.int64) * NUM_CLASSES + m2[sel]
    counts = np.bincount(flat, minlength=NUM_CLASSES**2).reshape(NUM_CLASSES, NUM_CLASSES)
    matrix = 100.0 * counts / n
    main = sorted(
        (
            {"from": CLASS_KEYS[a], "to": CLASS_KEYS[b], "from_name": CLASS_NAMES[a],
             "to_name": CLASS_NAMES[b], "percent": round(float(matrix[a, b]), 2)}
            for a in range(NUM_CLASSES) for b in range(NUM_CLASSES)
            if a != b and matrix[a, b] >= 0.05
        ),
        key=lambda t: -t["percent"],
    )[:top]  # fmt: skip

    # Signed change for the ARHS R component, relative to the coral that could change:
    # +1 = all coral recovered / grew, -1 = all coral at T1 degraded (in [-1, 1]).
    coral_t1 = pct(np.isin(m1[sel], CORAL).sum())
    base = coral_t1 + area["new_growth"]
    gain = area["recovered"] + area["new_growth"] - area["degraded"]
    arhs_change = gain / base if base else 0.0

    r2 = lambda v: round(float(v), 2)  # noqa: E731
    return {
        "area_percent": {k: r2(v) for k, v in area.items()},
        "change_rate": r2(change_rate),
        "net_change": r2(net),
        "direction": "decline" if net < 0 else "improvement" if net > 0 else "none",
        "main_transitions": main,
        "transition_matrix": {
            "classes": CLASS_KEYS,
            "percent": [[round(float(v), 3) for v in row] for row in matrix],
        },
        "coral_t1_percent": r2(coral_t1),
        "arhs_change": round(float(max(-1.0, min(1.0, arhs_change))), 4),
        "compared_pixels": n,
        "compared_area_percent": r2(100.0 * n / change.size),
    }


CHANGE_LUT = np.zeros((256, 3), np.uint8)
for _i, _k, _n, _c in CHANGE_CLASSES:
    CHANGE_LUT[_i] = _c
CHANGE_LUT[NO_DATA] = (15, 23, 42)  # outside the overlap: page background (slate-950)


def render_heatmap(t1_rgb: np.ndarray, change: np.ndarray, alpha: float = 0.7) -> np.ndarray:
    """T1 in dimmed grey (stable = neutral) with degraded/recovered/new-growth pixels coloured."""
    gray = cv2.cvtColor(t1_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) * 0.6 + 30
    out = np.repeat(gray[..., None], 3, axis=2)
    changed = (change != STABLE) & (change != NO_DATA)
    out[changed] = out[changed] * (1 - alpha) + CHANGE_LUT[change[changed]] * alpha
    out[change == NO_DATA] = CHANGE_LUT[NO_DATA]
    return np.clip(out, 0, 255).astype(np.uint8)
