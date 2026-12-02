"""Inference with a trained checkpoint (used by the backend worker, FR8.5).

    p = Predictor("best.pt")
    mask, confidence = p.predict(rgb)   # rgb: uint8 (H, W, 3), already resized + colour-corrected
                                        # if p.color_correction is True (as in training)

Runs on CPU by default (the deployment machine has no GPU).
"""

import json
from pathlib import Path

import numpy as np
import torch

from .model import build_model
from .preprocessing import normalize, pad_to_multiple


class Predictor:
    def __init__(self, checkpoint: str | Path, device: str = "cpu"):
        checkpoint = Path(checkpoint)
        ck = torch.load(checkpoint, map_location=device, weights_only=False)
        cfg = ck["config"]
        # pretrained encoder weights are already inside the checkpoint - never download them
        self.model = build_model({**cfg["model"], "encoder_weights": None})
        self.model.load_state_dict(ck["model"])
        self.model.to(device).eval()
        self.device = torch.device(device)
        self.color_correction = bool(cfg["data"].get("color_correction", False))
        self.name = f"{cfg['name']} (epoch {ck.get('epoch', '?')})"
        self.val_metrics = ck.get("val_metrics")
        test_file = checkpoint.parent / "metrics_test.json"  # written by scripts/evaluate.py
        self.test_metrics = json.loads(test_file.read_text()) if test_file.exists() else None

    @torch.inference_mode()
    def predict(self, rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Returns (mask uint8 HxW with class ids, confidence float32 HxW in [0, 1])."""
        h, w = rgb.shape[:2]
        x = normalize(pad_to_multiple(rgb, 32))  # encoder needs sides divisible by 32
        x = torch.from_numpy(x).permute(2, 0, 1)[None].to(self.device)
        probs = torch.softmax(self.model(x)[0, :, :h, :w].float(), dim=0)
        confidence, mask = probs.max(dim=0)
        return mask.to(torch.uint8).cpu().numpy(), confidence.cpu().numpy()
