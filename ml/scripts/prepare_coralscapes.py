"""Download Coralscapes from Hugging Face and convert it to the 6 ReefPulse classes.

Output layout (default --out ml/data/coralscapes_v2_6c):
    <out>/<split>/images/<stem>.jpg     RGB image, resized so the long side = --long-side
    <out>/<split>/masks/<stem>.png      uint8 mask: 0..5 = ReefPulse class, 255 = unlabelled
    <out>/stats.json                    per-split class pixel counts + training class weights

The official splits are kept as-is: they are split by dive site, which prevents near-duplicate
images of the same reef leaking from train into test.

Examples:
    python ml/scripts/prepare_coralscapes.py                       # V2 (default), all splits
    python ml/scripts/prepare_coralscapes.py --splits validation   # quick local check
    python ml/scripts/prepare_coralscapes.py --version v1          # original Coralscapes
"""

import argparse
import io
import json
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from huggingface_hub import snapshot_download
from PIL import Image
from tqdm import tqdm

ML_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_DIR / "src"))

from reefpulse_ml.classes import CLASS_KEYS, IGNORE_INDEX, NUM_CLASSES  # noqa: E402
from reefpulse_ml.preprocessing import resize_long_side  # noqa: E402
from reefpulse_ml.remap import build_lut, load_mapping, remap_mask  # noqa: E402

REPOS = {"v1": "EPFL-ECEO/coralscapes", "v2": "josauder/coralscapesV2"}
SPLITS = ["train", "validation", "test"]


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--version", choices=REPOS, default="v2")
    p.add_argument("--splits", nargs="+", choices=SPLITS, default=SPLITS)
    p.add_argument("--long-side", type=int, default=1024, help="0 = keep original 2048")
    p.add_argument("--raw", type=Path, help="download folder (default ml/data/raw/<repo>)")
    p.add_argument("--out", type=Path, help="output folder (default ml/data/coralscapes_<v>_6c)")
    p.add_argument("--limit", type=int, default=0, help="max images per split (0 = all)")
    return p.parse_args()


def decode(cell) -> Image.Image:
    return Image.open(io.BytesIO(cell["bytes"]))


def process_split(parquet_files, split, out, lut, long_side, limit):
    img_dir, mask_dir = out / split / "images", out / split / "masks"
    img_dir.mkdir(parents=True, exist_ok=True)
    mask_dir.mkdir(parents=True, exist_ok=True)
    counts = np.zeros(NUM_CLASSES + 1, dtype=np.int64)  # last slot = ignored pixels
    n = 0
    bar = tqdm(desc=split, unit="img")
    for f in parquet_files:
        for batch in pq.ParquetFile(f).iter_batches(batch_size=4, columns=["image", "label"]):
            for img_cell, lbl_cell in zip(
                batch.column("image").to_pylist(), batch.column("label").to_pylist(), strict=True
            ):
                stem = Path(img_cell.get("path") or f"{split}_{n:05d}").stem
                img = np.asarray(decode(img_cell).convert("RGB"))
                raw_mask = np.asarray(decode(lbl_cell))
                if raw_mask.ndim == 3:  # some exports store ids in an RGB/LA image
                    raw_mask = raw_mask[..., 0]
                mask = remap_mask(raw_mask, lut)
                if mask.shape != img.shape[:2]:
                    raise ValueError(f"{stem}: image {img.shape} and mask {mask.shape} differ")
                if long_side:
                    img = resize_long_side(img, long_side)
                    mask = resize_long_side(mask, long_side, is_mask=True)
                Image.fromarray(img).save(img_dir / f"{stem}.jpg", quality=95)
                Image.fromarray(mask).save(mask_dir / f"{stem}.png")
                vals, c = np.unique(mask, return_counts=True)
                for v, k in zip(vals, c, strict=True):
                    counts[NUM_CLASSES if v == IGNORE_INDEX else v] += k
                n += 1
                bar.update()
                if limit and n >= limit:
                    bar.close()
                    return n, counts
    bar.close()
    return n, counts


def class_weights(counts: np.ndarray) -> list[float]:
    """Median-frequency balancing: weight_c = median(freq) / freq_c (handles class imbalance)."""
    freq = counts[:NUM_CLASSES] / max(counts[:NUM_CLASSES].sum(), 1)
    med = np.median(freq[freq > 0])
    return [round(float(med / f), 4) if f > 0 else 0.0 for f in freq]


def main():
    args = parse_args()
    repo = REPOS[args.version]
    raw = args.raw or ML_DIR / "data" / "raw" / repo.replace("/", "__")
    out = args.out or ML_DIR / "data" / f"coralscapes_{args.version}_6c"

    # with --limit only the first shard of each split is downloaded (quick checks)
    shard = "-00000-*" if args.limit else "-*"
    patterns = [f"data/{s}{shard}.parquet" for s in args.splits] + ["id2label.json"]
    print(f"Downloading {repo} ({', '.join(args.splits)}) -> {raw}")
    snapshot_download(repo, repo_type="dataset", local_dir=raw, allow_patterns=patterns)

    lut = build_lut(load_mapping(f"coralscapes_{args.version}"))
    stats_path = out / "stats.json"
    stats = json.loads(stats_path.read_text()) if stats_path.exists() else {"splits": {}}
    stats.update(
        source=repo, long_side=args.long_side or "original", classes=CLASS_KEYS, ignore_index=255
    )

    for split in args.splits:
        files = sorted((raw / "data").glob(f"{split}-*.parquet"))
        if not files:
            raise FileNotFoundError(f"no parquet files for split '{split}' in {raw / 'data'}")
        n, counts = process_split(files, split, out, lut, args.long_side, args.limit)
        total = counts[:NUM_CLASSES].sum()
        stats["splits"][split] = {
            "images": n,
            "pixels": {k: int(c) for k, c in zip(CLASS_KEYS, counts, strict=False)},
            "ignored_pixels": int(counts[NUM_CLASSES]),
            "coverage_pct": {
                k: round(100 * float(c) / total, 2) if total else 0.0
                for k, c in zip(CLASS_KEYS, counts, strict=False)
            },
        }
        if split == "train":
            stats["class_weights"] = dict(zip(CLASS_KEYS, class_weights(counts), strict=True))

    out.mkdir(parents=True, exist_ok=True)
    stats_path.write_text(json.dumps(stats, indent=2) + "\n")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
