"""PyTorch dataset over the folders written by scripts/prepare_coralscapes.py."""

from pathlib import Path

import albumentations as A
import numpy as np
import torch
from PIL import Image
from torch.utils.data import Dataset

from .classes import IGNORE_INDEX
from .preprocessing import IMAGENET_MEAN, IMAGENET_STD, color_correct
from .synthetic import bleach_augment


def train_transforms(crop: int) -> A.Compose:
    return A.Compose(
        [
            A.RandomResizedCrop(size=(crop, crop), scale=(0.25, 1.0), ratio=(0.75, 1.33)),
            A.HorizontalFlip(p=0.5),
            A.Affine(rotate=(-15, 15), p=0.3, fill_mask=IGNORE_INDEX),
            # underwater conditions vary a lot in colour and turbidity
            A.ColorJitter(brightness=0.3, contrast=0.3, saturation=0.3, hue=0.05, p=0.7),
            A.OneOf([A.GaussianBlur(blur_limit=(3, 5)), A.GaussNoise()], p=0.2),
        ]
    )


class SegmentationFolder(Dataset):
    """Returns (image [3,H,W] float32 normalised, mask [H,W] int64 with 255 = ignore)."""

    def __init__(
        self, root, split, transforms=None, color_correction=False, pad_multiple=32, bleach_aug=None
    ):
        self.img_dir = Path(root) / split / "images"
        self.mask_dir = Path(root) / split / "masks"
        self.stems = sorted(p.stem for p in self.img_dir.glob("*.jpg"))
        if not self.stems:
            raise FileNotFoundError(f"no images in {self.img_dir} - run prepare_coralscapes.py")
        self.transforms = transforms
        self.color_correction = color_correction
        self.pad_multiple = pad_multiple
        # dict of synthetic.bleach_augment params (training only), applied after the crop
        self.bleach_aug = bleach_aug

    def __len__(self):
        return len(self.stems)

    def __getitem__(self, i):
        stem = self.stems[i]
        img = np.asarray(Image.open(self.img_dir / f"{stem}.jpg").convert("RGB"))
        mask = np.asarray(Image.open(self.mask_dir / f"{stem}.png"))
        if self.color_correction:
            img = color_correct(img)
        if self.transforms:
            out = self.transforms(image=img, mask=mask)
            img, mask = out["image"], out["mask"]
        if self.bleach_aug is not None:
            # torch's RNG is seeded per DataLoader worker, numpy's global one may not be
            rng = np.random.default_rng(int(torch.randint(2**31, (1,))))
            img, mask = bleach_augment(img, mask, rng, **self.bleach_aug)
        img, mask = _pad(img, mask, self.pad_multiple)
        img = (img.astype(np.float32) / 255.0 - IMAGENET_MEAN) / IMAGENET_STD
        return torch.from_numpy(img.transpose(2, 0, 1).copy()), torch.from_numpy(
            mask.astype(np.int64)
        )


def _pad(img, mask, m):
    h, w = mask.shape
    ph, pw = (-h) % m, (-w) % m
    if ph or pw:
        img = np.pad(img, ((0, ph), (0, pw), (0, 0)))
        mask = np.pad(mask, ((0, ph), (0, pw)), constant_values=IGNORE_INDEX)
    return img, mask
