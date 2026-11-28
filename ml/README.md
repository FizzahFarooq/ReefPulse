# ReefPulse – ML

Research code for training and evaluating the models. Training runs on **Google Colab Pro** (GPU).
The trained weights are then loaded by the RQ worker (`backend/`) for CPU inference.

| Folder | Contents |
|---|---|
| `notebooks/` | Colab notebooks (data exploration, training, evaluation) |
| `src/reefpulse_ml/` | Reusable Python code: datasets, model, losses, metrics, synthetic pairs |
| `configs/` | YAML experiment configs (one per run / ablation variant) |
| `data/` | Datasets — **gitignored** (Coralscapes, NEOM_bleaching, Thuwal_Bleaching) |
| `checkpoints/` | Model weights — **gitignored**; share via Google Drive |

## Setup on Colab

```python
!git clone <repo-url> && cd ReefPulse && pip install -r ml/requirements.txt
```

## Optional local setup (CPU, for data prep / debugging)

```bash
py -V:3.12 -m venv ml/venv
ml/venv/Scripts/python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
ml/venv/Scripts/python -m pip install -r ml/requirements.txt
```

> Check early: `segmentation_models_pytorch`'s built-in `UnetPlusPlus` may reject `mit_b*`
> encoders. If so, the UNet++-style decoder is implemented in `src/reefpulse_ml/` on top of the
> smp/timm MiT-B2 encoder.
