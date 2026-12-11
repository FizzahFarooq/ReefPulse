"""Train a segmentation model from a YAML config.

    python ml/scripts/train.py --config ml/configs/baseline_mitb2_unetpp.yaml
    python ml/scripts/train.py --config ... --smoke      # 2 tiny epochs on CPU, checks the pipeline
    python ml/scripts/train.py --config ml/configs/finetune_bleachaug.yaml --init-from <best.pt>
        # fine-tune: start from another run's weights (fresh optimizer/schedule, epoch 0)

Each epoch writes <out>/<name>/last.pt; the best validation Mean IoU is kept as best.pt.
Re-running the same command resumes from last.pt (Colab sessions get disconnected - CON-10).
"""

import argparse
import json
import netrc
import os
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
import yaml
from torch.utils.data import DataLoader, Subset

ML_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_DIR / "src"))

from reefpulse_ml.classes import CLASS_KEYS  # noqa: E402
from reefpulse_ml.dataset import SegmentationFolder, train_transforms  # noqa: E402
from reefpulse_ml.losses import CEDiceLoss  # noqa: E402
from reefpulse_ml.metrics import SegMetrics  # noqa: E402
from reefpulse_ml.model import build_model  # noqa: E402


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True, type=Path)
    p.add_argument("--data-root", type=Path, help="override data.root")
    p.add_argument("--out-dir", type=Path, help="override output.dir")
    p.add_argument("--epochs", type=int, help="override train.epochs")
    p.add_argument("--init-from", type=Path, help="override train.init_from (fine-tuning)")
    p.add_argument("--smoke", action="store_true", help="tiny CPU run to test the pipeline")
    return p.parse_args()


def wandb_available() -> bool:
    """True only if W&B can log in without asking a question.

    The script runs as a subprocess (`!python ...` in Colab) where nobody can answer W&B's
    interactive login prompt, so it would hang forever. Without a key we skip W&B instead.
    """
    if os.environ.get("WANDB_MODE") == "disabled":
        return False
    if os.environ.get("WANDB_API_KEY"):
        return True
    try:
        return netrc.netrc().authenticators("api.wandb.ai") is not None  # set by `wandb login`
    except (FileNotFoundError, netrc.NetrcParseError):
        return False


def seed_everything(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def resolve(path):
    path = Path(path)
    return path if path.is_absolute() else ML_DIR.parent / path


@torch.no_grad()
def evaluate(model, loader, device, amp):
    model.eval()
    metrics = SegMetrics()
    for img, mask in loader:
        img, mask = img.to(device), mask.to(device)
        with torch.autocast(device.type, enabled=amp):
            logits = model(img)
        metrics.update(logits, mask)
    return metrics.compute()


def main():
    args = parse_args()
    cfg = yaml.safe_load(args.config.read_text())
    d, m, t, o = cfg["data"], cfg["model"], cfg["train"], cfg["output"]
    if args.data_root:
        d["root"] = str(args.data_root)
    if args.out_dir:
        o["dir"] = str(args.out_dir)
    if args.smoke:
        t.update(epochs=2, batch_size=2, num_workers=0, eval_every=1, amp=False)
        d["crop"] = 256
        o["wandb_project"] = None
        cfg["name"] += "_smoke"
    if args.init_from:
        t["init_from"] = str(args.init_from)
    if args.epochs:  # after --smoke so an explicit --epochs always wins
        t["epochs"] = args.epochs

    seed_everything(cfg["seed"])
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    amp = bool(t["amp"]) and device.type == "cuda"
    root = resolve(d["root"])
    run_dir = resolve(o["dir"]) / cfg["name"]
    run_dir.mkdir(parents=True, exist_ok=True)
    print(f"device={device} amp={amp} data={root} run_dir={run_dir}")

    train_ds = SegmentationFolder(
        root, "train", train_transforms(d["crop"]), color_correction=d["color_correction"],
        bleach_aug=d.get("bleach_aug"),
    )  # fmt: skip
    if d.get("bleach_aug") is not None:
        print("bleaching augmentation:", d["bleach_aug"] or "defaults")
    val_ds = SegmentationFolder(root, "validation", color_correction=d["color_correction"])
    if args.smoke:
        train_ds, val_ds = Subset(train_ds, range(4)), Subset(val_ds, range(2))
    train_dl = DataLoader(
        train_ds, t["batch_size"], shuffle=True, num_workers=t["num_workers"],
        pin_memory=device.type == "cuda", drop_last=not args.smoke,
    )  # fmt: skip
    val_dl = DataLoader(val_ds, 1, num_workers=t["num_workers"])

    weights = None
    if d.get("use_class_weights"):
        stats = json.loads((root / "stats.json").read_text())
        if "class_weights" in stats:
            weights = [stats["class_weights"][k] for k in CLASS_KEYS]
            print("class weights:", dict(zip(CLASS_KEYS, weights, strict=True)))

    model = build_model(m).to(device)
    criterion = CEDiceLoss(weights, t["dice_weight"]).to(device)
    enc_params = list(model.encoder.parameters()) if hasattr(model, "encoder") else []
    enc_ids = {id(p) for p in enc_params}
    other = [p for p in model.parameters() if id(p) not in enc_ids]
    optimizer = torch.optim.AdamW(
        [{"params": enc_params, "lr": t["encoder_lr"]}, {"params": other, "lr": t["lr"]}],
        weight_decay=t["weight_decay"],
    )
    total_steps = t["epochs"] * max(len(train_dl), 1)
    scheduler = torch.optim.lr_scheduler.LambdaLR(
        optimizer, lambda s: (1 - min(s, total_steps - 1) / total_steps) ** 0.9
    )
    scaler = torch.amp.GradScaler(enabled=amp)

    start_epoch, best_miou = 0, -1.0
    last = run_dir / "last.pt"
    if last.exists():
        ck = torch.load(last, map_location=device, weights_only=False)
        model.load_state_dict(ck["model"])
        optimizer.load_state_dict(ck["optimizer"])
        scheduler.load_state_dict(ck["scheduler"])
        scaler.load_state_dict(ck["scaler"])
        start_epoch, best_miou = ck["epoch"] + 1, ck["best_miou"]
        print(f"resumed from epoch {ck['epoch']} (best mIoU {best_miou:.4f})")
    elif t.get("init_from"):
        src = resolve(t["init_from"])
        if not src.exists():
            raise SystemExit(f"init_from checkpoint not found: {src}")
        ck = torch.load(src, map_location=device, weights_only=False)
        model.load_state_dict(ck["model"])
        print(f"fine-tuning from {src} (epoch {ck.get('epoch', '?')})")

    wandb = None
    if o.get("wandb_project") and wandb_available():
        import wandb  # noqa: PLC0415 - optional dependency

        wandb.init(project=o["wandb_project"], name=cfg["name"], config=cfg, resume="allow",
                   id=cfg["name"])  # fmt: skip
    elif o.get("wandb_project"):
        print("W&B disabled: no API key found (set WANDB_API_KEY to enable). Logging to console.")

    for epoch in range(start_epoch, t["epochs"]):
        model.train()
        t0, running = time.time(), 0.0
        for img, mask in train_dl:
            img, mask = img.to(device, non_blocking=True), mask.to(device, non_blocking=True)
            optimizer.zero_grad(set_to_none=True)
            with torch.autocast(device.type, enabled=amp):
                loss = criterion(model(img), mask)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            scheduler.step()
            running += loss.item()
        log = {
            "epoch": epoch,
            "train_loss": running / max(len(train_dl), 1),
            "lr": scheduler.get_last_lr()[-1],
            "epoch_time_s": round(time.time() - t0, 1),
        }

        if (epoch + 1) % t["eval_every"] == 0 or epoch + 1 == t["epochs"]:
            res = evaluate(model, val_dl, device, amp)
            log.update(val_miou=res["mean_iou"], val_dice=res["mean_dice"],
                       val_pixel_acc=res["pixel_accuracy"])  # fmt: skip
            log.update({f"val_iou/{k}": v for k, v in res["per_class_iou"].items()})
            if res["mean_iou"] > best_miou:
                best_miou = res["mean_iou"]
                torch.save({"model": model.state_dict(), "config": cfg, "epoch": epoch,
                            "val_metrics": res}, run_dir / "best.pt")  # fmt: skip
                print(f"  new best mIoU {best_miou:.4f} -> best.pt")

        torch.save({"model": model.state_dict(), "optimizer": optimizer.state_dict(),
                    "scheduler": scheduler.state_dict(), "scaler": scaler.state_dict(),
                    "epoch": epoch, "best_miou": best_miou, "config": cfg}, last)  # fmt: skip
        print(json.dumps({k: round(v, 4) if isinstance(v, float) else v for k, v in log.items()}))
        if wandb:
            wandb.log(log, step=epoch)

    print(f"done. best val mIoU = {best_miou:.4f}")
    if wandb:
        wandb.finish()


if __name__ == "__main__":
    main()
