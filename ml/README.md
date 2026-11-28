# ReefPulse – ML

Training and evaluation code for the segmentation model (Phase 1a). Training runs on
**Google Colab Pro** (GPU); the trained `best.pt` is later loaded by the backend worker for CPU inference.

| Path | Contents |
|---|---|
| `src/reefpulse_ml/classes.py` | The 6 classes, ids and **fixed colours** (single source of truth, UI-4) |
| `src/reefpulse_ml/mappings/` | CoralscapesV2 (95, **used**) / V1 (39) class → 6-class mapping (generated) |
| `src/reefpulse_ml/preprocessing.py` | Resize, pad, normalise, colour correction – shared with the backend |
| `src/reefpulse_ml/dataset.py` | PyTorch dataset + training augmentations |
| `src/reefpulse_ml/model.py` | MiT-B2 encoder + UNet++-style decoder, plus ablation variants |
| `src/reefpulse_ml/losses.py`, `metrics.py` | Weighted CE + Dice loss; mIoU, Dice, pixel accuracy |
| `scripts/make_mappings.py` | Edit class grouping here, then re-run to regenerate the mapping JSONs |
| `scripts/prepare_coralscapes.py` | Download from Hugging Face → 6-class masks, resized, + `stats.json` |
| `scripts/train.py`, `scripts/evaluate.py` | Config-driven training (auto-resume) and test-split evaluation |
| `configs/*.yaml` | One file per experiment / ablation |
| `notebooks/01_train_baseline.ipynb` | Colab notebook that runs all of the above |
| `data/`, `checkpoints/` | **gitignored** – datasets and weights live on Google Drive |

## Class grouping (6 classes)
| Class | From Coralscapes |
|---|---|
| Live coral | every "… alive" coral, millepora (fire coral), turbinaria |
| Bleached coral | every "… bleached" coral |
| Dead coral | every "… dead" coral (not yet algae-covered) |
| Algae | algae-covered substrate / algae-covered dead coral |
| Substrate | sand, rubble, (unknown) hard substrate |
| Others | fish, other animals, sponge, seagrass, humans, transect gear, trash, background, water, dark |

**Dataset: CoralscapesV2** (`josauder/coralscapesV2`, 2433 images, 95 classes; team decision 2026-11-28).
The original Coralscapes (V1) still works with `--version v1`.

Unlabelled pixels (source id 0) become 255 and are ignored by the loss and the metrics.

## Train on Colab
Open `notebooks/01_train_baseline.ipynb` in Colab (File → Open notebook → GitHub), select a GPU
runtime and run all cells.

## Local setup (CPU – for tests, data checks and debugging)
```bash
py -V:3.12 -m venv ml/venv
ml/venv/Scripts/python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
ml/venv/Scripts/python -m pip install -r ml/requirements.txt pytest ruff
ml/venv/Scripts/python -m pytest ml            # unit tests
ml/venv/Scripts/python ml/scripts/prepare_coralscapes.py --splits train validation --limit 12 --out ml/data/coralscapes_v2_6c_sample
ml/venv/Scripts/python ml/scripts/train.py --config ml/configs/baseline_mitb2_unetpp.yaml --smoke
```
(Add `--data-root ml/data/coralscapes_v2_6c_sample` to the smoke command to use that sample.)
