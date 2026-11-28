"""Evaluate a checkpoint on a split and save the metrics (FR8.3: these are the numbers the
dashboard shows; PER-10 targets: mIoU >= 0.60, Dice >= 0.70, Pixel Acc >= 0.85).

    python ml/scripts/evaluate.py --checkpoint ml/checkpoints/baseline_mitb2_unetpp/best.pt
"""

import argparse
import json
import sys
from pathlib import Path

import torch
from torch.utils.data import DataLoader

ML_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_DIR / "src"))

from reefpulse_ml.dataset import SegmentationFolder  # noqa: E402
from reefpulse_ml.metrics import SegMetrics  # noqa: E402
from reefpulse_ml.model import build_model  # noqa: E402

TARGETS = {"mean_iou": 0.60, "mean_dice": 0.70, "pixel_accuracy": 0.85}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--checkpoint", required=True, type=Path)
    p.add_argument("--split", default="test", choices=["train", "validation", "test"])
    p.add_argument("--data-root", type=Path, help="default: data.root from the checkpoint config")
    args = p.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    ck = torch.load(args.checkpoint, map_location=device, weights_only=False)
    cfg = ck["config"]
    cfg["model"]["encoder_weights"] = None  # weights come from the checkpoint
    model = build_model(cfg["model"]).to(device).eval()
    model.load_state_dict(ck["model"])

    root = args.data_root or ML_DIR.parent / cfg["data"]["root"]
    ds = SegmentationFolder(root, args.split, color_correction=cfg["data"]["color_correction"])
    metrics = SegMetrics()
    with torch.no_grad():
        for img, mask in DataLoader(ds, 1, num_workers=2):
            metrics.update(model(img.to(device)), mask.to(device))
    res = metrics.compute()
    res.update(split=args.split, checkpoint=str(args.checkpoint), images=len(ds),
               meets_per10={k: res[k] >= v for k, v in TARGETS.items()})  # fmt: skip

    out = args.checkpoint.parent / f"metrics_{args.split}.json"
    out.write_text(json.dumps(res, indent=2) + "\n")
    for k, v in TARGETS.items():
        print(f"{k:15s} {res[k]:.4f}  (target {v})  {'OK' if res[k] >= v else 'BELOW TARGET'}")
    print(f"saved {out}")


if __name__ == "__main__":
    main()
