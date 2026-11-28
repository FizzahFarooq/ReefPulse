"""Weighted cross-entropy + Dice: CE learns per-pixel classes, the class weights and the Dice term
counter class imbalance (bleached/dead coral are much rarer than substrate and others)."""

import torch
import torch.nn as nn
import torch.nn.functional as F

from .classes import IGNORE_INDEX


class DiceLoss(nn.Module):
    def __init__(self, ignore_index: int = IGNORE_INDEX, smooth: float = 1.0):
        super().__init__()
        self.ignore_index = ignore_index
        self.smooth = smooth

    def forward(self, logits, target):
        n = logits.shape[1]
        valid = (target != self.ignore_index).unsqueeze(1)
        probs = logits.softmax(1) * valid
        onehot = F.one_hot(target.clamp(0, n - 1), n).permute(0, 3, 1, 2) * valid
        dims = (0, 2, 3)
        inter = (probs * onehot).sum(dims)
        denom = probs.sum(dims) + onehot.sum(dims)
        dice = (2 * inter + self.smooth) / (denom + self.smooth)
        present = onehot.sum(dims) > 0
        return 1 - dice[present].mean() if present.any() else logits.sum() * 0


class CEDiceLoss(nn.Module):
    def __init__(self, class_weights=None, dice_weight: float = 0.5):
        super().__init__()
        w = torch.tensor(class_weights, dtype=torch.float32) if class_weights else None
        self.ce = nn.CrossEntropyLoss(weight=w, ignore_index=IGNORE_INDEX)
        self.dice = DiceLoss()
        self.dice_weight = dice_weight

    def forward(self, logits, target):
        return self.ce(logits, target) + self.dice_weight * self.dice(logits, target)
