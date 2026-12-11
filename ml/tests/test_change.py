"""Module 4: alignment, change classification (FR7.9), statistics and synthetic pairs."""

import cv2
import numpy as np
import pytest

from reefpulse_ml.change import (
    DEGRADED,
    NEW_GROWTH,
    NO_DATA,
    RECOVERED,
    STABLE,
    AlignmentError,
    align,
    change_stats,
    classify_change,
    render_heatmap,
)
from reefpulse_ml.classes import KEY_TO_ID
from reefpulse_ml.synthetic import bleach_augment, make_pair

L, B, D, A, S, OT = (KEY_TO_ID[k] for k in (
    "live_coral", "bleached_coral", "dead_coral", "algae", "substrate", "others"))  # fmt: skip


def textured(seed: int, h: int = 480, w: int = 640) -> np.ndarray:
    """Reef-like test image: smoothed noise + random blobs gives plenty of SIFT features."""
    rng = np.random.default_rng(seed)
    img = cv2.GaussianBlur(rng.integers(0, 255, (h, w, 3), dtype=np.uint8), (0, 0), 2)
    for _ in range(120):
        c = tuple(int(v) for v in rng.integers(0, 255, 3))
        cv2.circle(img, (int(rng.integers(0, w)), int(rng.integers(0, h))),
                   int(rng.integers(4, 30)), c, -1)  # fmt: skip
    return img


@pytest.mark.parametrize(
    ("t1", "t2", "expected"),
    [
        (L, L, STABLE), (L, B, DEGRADED), (L, D, DEGRADED), (L, A, DEGRADED), (L, OT, DEGRADED),
        (B, D, DEGRADED), (B, L, RECOVERED), (A, L, NEW_GROWTH), (S, L, NEW_GROWTH),
        (OT, L, NEW_GROWTH), (A, S, STABLE), (S, OT, STABLE), (D, L, STABLE), (B, A, STABLE),
        (D, D, STABLE),
    ],
)  # fmt: skip
def test_change_rules_follow_fr7_9(t1, t2, expected):
    m1, m2 = np.full((2, 2), t1, np.uint8), np.full((2, 2), t2, np.uint8)
    assert (classify_change(m1, m2) == expected).all()


def test_invalid_and_unlabelled_pixels_are_no_data():
    m1 = np.array([[L, 255]], np.uint8)
    m2 = np.array([[B, L]], np.uint8)
    valid = np.array([[False, True]])
    assert classify_change(m1, m2, valid).tolist() == [[NO_DATA, NO_DATA]]


def test_change_stats_percentages_and_rate():
    # 10 pixels: 2 degraded, 1 recovered, 1 new growth, 6 stable
    m1 = np.array([[L, L, B, S, S, S, A, A, L, L]], np.uint8)
    m2 = np.array([[B, D, L, L, S, S, A, S, L, L]], np.uint8)
    st = change_stats(m1, m2, classify_change(m1, m2))
    assert st["area_percent"] == {"stable": 60.0, "degraded": 20.0, "recovered": 10.0,
                                  "new_growth": 10.0}  # fmt: skip
    assert st["change_rate"] == 40.0
    assert st["net_change"] == -10.0 and st["direction"] == "decline"
    assert st["transition_matrix"]["percent"][L][B] == 10.0
    assert {t["from"] for t in st["main_transitions"]} >= {"live_coral", "bleached_coral"}
    # signed ARHS change = (recovered + new - degraded) / (coral T1 + new) = (10+10-20) / 60
    assert st["arhs_change"] == 0.0
    assert st["coral_t1_percent"] == 50.0


def test_alignment_recovers_a_known_shift_and_rotation():
    t1 = textured(1)
    h, w = t1.shape[:2]
    rot = cv2.getRotationMatrix2D((w / 2, h / 2), 4, 1.03)
    rot[:, 2] += (25, -15)
    t2 = cv2.warpAffine(t1, rot, (w, h))  # T2 = T1 seen from a slightly moved camera

    res = align(t1, t2)
    assert res.stats["inliers"] >= 100
    assert res.stats["reprojection_error_px"] < 1.5
    assert 0.8 < res.stats["overlap"] < 1.0 and res.valid.shape == (h, w)
    # pixels of the aligned T2 match T1 inside the overlap
    diff = np.abs(res.warped.astype(int) - t1.astype(int))[res.valid].mean()
    assert diff < 12


def test_alignment_rejects_unrelated_images():
    with pytest.raises(AlignmentError):
        align(textured(1), textured(2))


def test_alignment_rejects_featureless_images():
    with pytest.raises(AlignmentError):
        align(np.full((300, 300, 3), 90, np.uint8), np.full((300, 300, 3), 90, np.uint8))


def test_heatmap_colours_changed_pixels_only():
    t1 = np.full((1, 3, 3), 128, np.uint8)
    change = np.array([[STABLE, DEGRADED, NO_DATA]], np.uint8)
    heat = render_heatmap(t1, change)
    assert heat[0, 0, 0] == heat[0, 0, 1] == heat[0, 0, 2]  # stable stays grey
    assert heat[0, 1, 0] > heat[0, 1, 1]  # degraded is red
    assert heat[0, 2].tolist() == [15, 23, 42]


def test_synthetic_pair_has_exact_ground_truth():
    rgb = textured(3, 200, 300)
    mask = np.full((200, 300), S, np.uint8)
    mask[20:80, 20:120] = L
    mask[120:180, 150:280] = L
    mask[0:10, :] = 255  # unlabelled strip
    for seed in range(6):
        pair = make_pair(rgb, mask, np.random.default_rng(seed), recovery_prob=0.5)
        changed = pair.change != STABLE
        assert (changed == (pair.mask_t1 != pair.mask_t2)).all()  # GT marks exactly what changed
        near = cv2.dilate(changed.astype(np.uint8), np.ones((5, 5))).astype(bool)
        pixels_changed = np.any(pair.t1 != pair.t2, axis=2)
        assert (pixels_changed <= (np.isin(pair.mask_t1, [L, B]) | near)).all()
        expected = DEGRADED if pair.direction == "degradation" else RECOVERED
        assert set(np.unique(pair.change[changed])) <= {expected}
        assert (pair.change[:10] == STABLE).all()


def test_bleach_augment_relabels_only_live_coral():
    rgb = textured(4, 200, 300)
    mask = np.full((200, 300), S, np.uint8)
    mask[20:80, 20:120] = L
    mask[120:180, 150:280] = L
    mask[100:110, :] = B
    hits = 0
    for seed in range(8):
        img, m = bleach_augment(rgb, mask, np.random.default_rng(seed), p=1.0)
        relabelled = m != mask
        assert (mask[relabelled] == L).all() and (m[relabelled] == B).all()
        hits += relabelled.any()
        near = cv2.dilate(relabelled.astype(np.uint8), np.ones((5, 5))).astype(bool)
        assert (np.any(img != rgb, axis=2) <= near).all()  # image changes only at the region
        assert img.shape == rgb.shape and img.dtype == np.uint8
    assert hits == 8
    img, m = bleach_augment(rgb, mask, np.random.default_rng(0), p=0.0)
    assert img is rgb and m is mask
    no_coral = np.full((200, 300), S, np.uint8)
    assert bleach_augment(rgb, no_coral, np.random.default_rng(0), p=1.0)[1] is no_coral
