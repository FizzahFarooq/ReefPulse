"""Evaluate change detection on synthetic pairs (Module 4 FE-8, PER-11a: Change Accuracy >= 0.80,
Kappa >= 0.65). Results are labelled "Synthetic" (CON-17) and shown on M7 (FR7.7).

For every labelled image of the split with live coral: build a synthetic pair (simulated bleaching
of random live-coral regions, sometimes reversed = recovery), segment T1 and T2 with the model,
classify change with the FR7.9 rules and compare with the exact ground-truth change map.

    python ml/scripts/evaluate_change.py --checkpoint ml/checkpoints/baseline_mitb2_unetpp/best.pt \
        --data-root ml/data/coralscapes_v2_6c --split test
    # --camera-motion also moves the T2 camera a little and runs the alignment step (FR5.13)

Writes change_metrics_synthetic.json next to the checkpoint (read by GET /api/model).
"""

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image

ML_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_DIR / "src"))

from reefpulse_ml.change import (  # noqa: E402
    CHANGE_KEYS,
    NO_DATA,
    AlignmentError,
    align,
    classify_change,
)
from reefpulse_ml.classes import KEY_TO_ID  # noqa: E402
from reefpulse_ml.inference import Predictor  # noqa: E402
from reefpulse_ml.preprocessing import color_correct  # noqa: E402
from reefpulse_ml.synthetic import make_pair  # noqa: E402

TARGETS = {"change_accuracy": 0.80, "kappa": 0.65}
K = len(CHANGE_KEYS)


def kappa(cm: np.ndarray) -> float:
    n = cm.sum()
    po = np.trace(cm) / n
    pe = float((cm.sum(0) * cm.sum(1)).sum()) / n**2
    return float((po - pe) / (1 - pe)) if pe < 1 else 1.0


def move_camera(rgb: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Small random rotation / zoom / shift, as when a diver re-photographs the same spot."""
    h, w = rgb.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), rng.uniform(-5, 5), rng.uniform(0.95, 1.05))
    m[:, 2] += rng.uniform(-0.04, 0.04, 2) * (w, h)
    return cv2.warpAffine(rgb, m, (w, h), flags=cv2.INTER_LINEAR, borderValue=0)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--checkpoint", required=True, type=Path)
    p.add_argument("--data-root", required=True, type=Path)
    p.add_argument("--split", default="test", choices=["train", "validation", "test"])
    p.add_argument("--limit", type=int, help="evaluate only the first N usable images")
    p.add_argument("--min-live", type=float, default=0.01, help="min live-coral share of an image")
    p.add_argument("--camera-motion", action="store_true", help="also test the alignment step")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    p.add_argument("--out", type=Path, help="default: change_metrics_synthetic[_motion].json")
    args = p.parse_args()

    pred = Predictor(args.checkpoint, device=args.device)
    rng = np.random.default_rng(args.seed)
    split_dir = args.data_root / args.split
    img_dir, mask_dir = split_dir / "images", split_dir / "masks"
    stems = sorted(f.stem for f in img_dir.glob("*.jpg"))
    if not stems:
        raise SystemExit(f"no images in {img_dir}")

    cm = np.zeros((K, K), np.int64)
    pairs = {"degradation": 0, "recovery": 0}
    align_failed, t0 = 0, time.time()

    def segment(rgb):
        return pred.predict(color_correct(rgb) if pred.color_correction else rgb)[0]

    for stem in stems:
        if args.limit and sum(pairs.values()) >= args.limit:
            break
        rgb = np.asarray(Image.open(img_dir / f"{stem}.jpg").convert("RGB"))
        mask = np.asarray(Image.open(mask_dir / f"{stem}.png"))
        if (mask == KEY_TO_ID["live_coral"]).mean() < args.min_live:
            continue
        pair = make_pair(rgb, mask, rng)
        if pair.direction == "none":
            continue

        t2, valid = pair.t2, None
        if args.camera_motion:
            try:
                aligned = align(pair.t1, move_camera(pair.t2, rng))
            except AlignmentError:
                align_failed += 1
                continue
            t2, valid = aligned.warped, aligned.valid

        change = classify_change(segment(pair.t1), segment(t2), valid)
        sel = change != NO_DATA
        cm += np.bincount(pair.change[sel] * K + change[sel], minlength=K * K).reshape(K, K)
        pairs[pair.direction] += 1
        n = sum(pairs.values())
        if n % 25 == 0:
            print(f"{n} pairs, {time.time() - t0:.0f}s, acc so far {np.trace(cm) / cm.sum():.4f}")

    if not cm.sum():
        raise SystemExit("no usable pairs (images need live coral)")
    recall = cm.diagonal() / np.maximum(cm.sum(1), 1)
    precision = cm.diagonal() / np.maximum(cm.sum(0), 1)
    res = {
        "pair_type": "synthetic" + (" + camera motion" if args.camera_motion else ""),
        "label": "Synthetic",
        "split": args.split,
        "pairs": sum(pairs.values()),
        "pairs_by_direction": pairs,
        "alignment_failures": align_failed if args.camera_motion else None,
        "change_accuracy": float(np.trace(cm) / cm.sum()),
        "kappa": kappa(cm),
        "recall": {k: round(float(v), 4) for k, v in zip(CHANGE_KEYS, recall, strict=True)},
        "precision": {k: round(float(v), 4) for k, v in zip(CHANGE_KEYS, precision, strict=True)},
        "confusion_matrix": {"rows_true_cols_pred": CHANGE_KEYS, "pixels": cm.tolist()},
        "checkpoint": str(args.checkpoint),
        "seed": args.seed,
    }
    res["meets_per11a"] = {k: res[k] >= v for k, v in TARGETS.items()}

    name = "change_metrics_synthetic" + ("_motion" if args.camera_motion else "") + ".json"
    out = args.out or args.checkpoint.parent / name
    out.write_text(json.dumps(res, indent=2) + "\n")
    print(f"{res['pairs']} synthetic pairs {pairs}")
    for k, v in TARGETS.items():
        print(f"{k:16s} {res[k]:.4f}  (target {v})  {'OK' if res[k] >= v else 'BELOW TARGET'}")
    print("recall", res["recall"])
    print(f"saved {out}")


if __name__ == "__main__":
    main()
