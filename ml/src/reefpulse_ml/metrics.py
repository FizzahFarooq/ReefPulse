"""Segmentation metrics from an accumulated confusion matrix (FR8.3, PER-10).

PER-10 targets on the Coralscapes test split: Mean IoU >= 0.60, Dice >= 0.70, Pixel Acc >= 85%.
"""

import torch

from .classes import CLASS_KEYS, IGNORE_INDEX, NUM_CLASSES


class SegMetrics:
    def __init__(self, num_classes: int = NUM_CLASSES, ignore_index: int = IGNORE_INDEX):
        self.n = num_classes
        self.ignore_index = ignore_index
        self.cm = torch.zeros(num_classes, num_classes, dtype=torch.int64)  # rows = truth

    @torch.no_grad()
    def update(self, preds: torch.Tensor, target: torch.Tensor):
        """preds: [B,H,W] class ids (or [B,C,H,W] logits); target: [B,H,W]."""
        if preds.ndim == 4:
            preds = preds.argmax(1)
        valid = target != self.ignore_index
        idx = target[valid].cpu() * self.n + preds[valid].cpu()
        self.cm += torch.bincount(idx, minlength=self.n**2).reshape(self.n, self.n)

    def compute(self) -> dict:
        cm = self.cm.double()
        tp = cm.diag()
        fp = cm.sum(0) - tp
        fn = cm.sum(1) - tp
        present = cm.sum(1) > 0  # classes that occur in the ground truth
        iou = tp / (tp + fp + fn).clamp(min=1)
        dice = 2 * tp / (2 * tp + fp + fn).clamp(min=1)
        return {
            "mean_iou": float(iou[present].mean()) if present.any() else 0.0,
            "mean_dice": float(dice[present].mean()) if present.any() else 0.0,
            "pixel_accuracy": float(tp.sum() / cm.sum().clamp(min=1)),
            "per_class_iou": {k: round(float(v), 4) for k, v in zip(CLASS_KEYS, iou, strict=True)},
            "per_class_dice": {
                k: round(float(v), 4) for k, v in zip(CLASS_KEYS, dice, strict=True)
            },
            "confusion_matrix": self.cm.tolist(),
        }
