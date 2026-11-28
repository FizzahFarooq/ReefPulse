# ReefPulse – Progress Tracker

_Last updated: 2026-11-28_

## Current status
- **Phase:** 1a – Dataset + baseline model → **code done & tested locally; first real Colab training run pending**
- **Next:** Eman runs `ml/notebooks/01_train_baseline.ipynb` on Colab (CoralscapesV2) and reports test metrics.
  Phase 1b (DB schema + auth) not started.

## Phase plan
| # | Phase | Modules (SRS numbering) | Owner | Status |
|---|---|---|---|---|
| 0 | Environment setup | – | both | ✅ done |
| 1a | Dataset + baseline model (Coralscapes → 6 classes, preprocessing, splits, Colab training) | M2 (dataset part), M3 | Eman | 🟡 code ready, Colab training pending |
| 1b | DB schema + migrations, full auth (register/login/logout/reset/profile/delete), screens M1–M4 | M8 FE-1, M1 | Fizzah | ⏳ not started |
| 2 | Upload → validate → MinIO → RQ job → status, with a **stub model**; dashboard M5 + recent uploads | M2, M8 | both | ⏳ |
| 3 | Real model in worker, overlays + coverage, ARHS 3-weight, screens M6/M8 | M3, M5 | both | ⏳ |
| 4 | Synthetic pairs, T2→T1 alignment, change detection, ARHS 4-weight, screen M7, real-pair test set | M4, M2 FE-7 | Eman (+Fizzah ARHS) | ⏳ |
| 5 | Suggestion engine (YAML rules), trends M9, PDF reports + share links M10 | M9, M7 | both | ⏳ |
| 6 | Evaluation: ablations, metrics, ARHS expert validation, sensitivity, suggestion rating | M6, M5 FE-5/6 | Fizzah | ⏳ (runs alongside 3–5) |
| 7 | Hardening: timeouts/recovery (REL-7/9), backups, security tests, nginx HTTPS, perf checks, final docs | – | both | ⏳ |

## Decisions made
- Python **3.12** everywhere (matches Colab). Backend venv at `backend/venv`.
- Job queue: **Redis + RQ** (queue name `analysis`); worker runs in Docker.
- **React 19** kept (docs say 18 – update the doc).
- Sessions: server-side in Redis (Flask-Session) – needed for 30-min idle timeout + instant logout (SEC-5).
- Passwords: argon2. Rate limiting: Flask-Limiter (SEC-6). Email in dev: Mailpit.
- MinIO image: `pgsty/minio` (official images discontinued) – approved by team, running. Bucket: `reefpulse`.
- WeasyPrint only runs in Docker (needs GTK on Windows).
- PyTorch in worker image is CPU-only.
- **6-class mapping** (in `ml/scripts/make_mappings.py`): all "alive" corals + millepora + turbinaria → live;
  all "bleached" → bleached; all "dead" → dead; algae-covered substrate/coral → algae; sand, rubble,
  hard substrate → substrate; everything else (fish, animals, sponge, seagrass, gear, trash, water,
  background, dark) → others. Unlabelled (id 0) → 255 = ignored.
- Class colours fixed in `ml/src/reefpulse_ml/classes.py` (UI-4) – frontend/reports must reuse them.
- Official Coralscapes splits kept (split by dive site → no leakage). Images stored at 512×1024.
- **smp `UnetPlusPlus` rejects `mit_b2` (verified, smp 0.6.0)** → custom 4-level UNet++ decoder in
  `ml/src/reefpulse_ml/model.py` (28.1M params total). Ablation variants: `unet`, `segformer`, `unetplusplus`.
- Loss: weighted CE (median-frequency class weights from `stats.json`) + 0.5 × Dice.
- Training: AdamW (encoder lr 6e-5, decoder 3e-4), poly schedule, AMP, 512 crops, 60 epochs;
  checkpoints every epoch to Google Drive, auto-resume.
- ML package `reefpulse_ml` is pip-installable (`pip install -e ml`) so the backend worker can reuse
  preprocessing + model code.

## Open issues / to verify
- [x] Start MinIO and create bucket – `/api/health` reports database, redis, storage all ok.
- [ ] Build worker image once (`docker compose --profile app up -d --build worker`) – not yet built (large torch download).
- [x] smp `UnetPlusPlus` + `mit_b2` → not supported; custom decoder written and tested.
- [x] Dataset decided: **CoralscapesV2** (`josauder/coralscapesV2`, 2433 imgs, 95 cls). Verified V2
      masks are single-channel ids, all mapped. V1 still available via `--version v1`.
- [ ] **Update SRS/Scope wording**: "Coralscapes" → "CoralscapesV2" (CON-9, PER-10, Module 2/3), cite V2.
- [ ] First full Colab run of `01_train_baseline.ipynb`; record test mIoU/Dice/PixelAcc here (PER-10 targets 0.60/0.70/0.85).
- [ ] Bleached coral is rare (~1% of pixels in sample → class weight ≈16). Watch its IoU; options if
      low: focal loss, oversampling images containing bleaching, higher-res crops.
- [ ] ~25–30% of Coralscapes pixels are unlabelled (ignored in training) – expected, mention in report.
- [ ] Decide whether ARHS coverage % should exclude "others" (water/fish/background) from the denominator (Phase 3, Fizzah).
- [ ] Docs inconsistencies: Scope work-division module numbers ≠ module list; React 18 vs 19; CON-18 says ≥12 expert raters vs PER-13 says ≥2.
- [x] Pushed to GitHub. Check the first CI run on the repo's Actions tab.

## Local services (dev)
| Service | Where | Login |
|---|---|---|
| Flask API | http://localhost:5000/api/health | – |
| Frontend | http://localhost:5173 | – |
| MinIO console | http://localhost:9001 | values in root `.env` (`MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD`) |
| Mailpit inbox | http://localhost:8025 | – |
| PostgreSQL | localhost:5432, db `reefpulse` | values in root `.env` |

Passwords live only in the gitignored `.env` files – never copy them here.

## Work log
### 2026-11-28
- Read Scope + SRS; wrote overview and phase plan.
- Phase 0: installed Python 3.12, rebuilt backend venv; pinned backend/dev/worker requirements;
  `docker-compose.yml` (postgres, redis, minio, mailpit + app profile); Flask app factory with
  `/api/health`; Dockerfiles; frontend libs + Vite proxy + vitest/prettier; ML folder layout;
  `.env.example` files + generated real `.env` files; `.gitignore`, `.gitattributes`, CI workflow.
- Verified: pytest + ruff pass; health shows DB + Redis ok; frontend lint/build ok; WeasyPrint works in backend image.
- Commit `51d3f7e Phase 0: environment setup` (not pushed).
- Added `CLAUDE.md` + this tracker.
- MinIO (`pgsty/minio`) started, bucket `reefpulse` created; health check fully green. **Phase 0 complete.**
- Tip: in the `!` prompt use forward slashes (`backend/venv/Scripts/python`) – it runs bash, which eats backslashes.
- Commit `06d2aa5` (CLAUDE.md + tracker). Deleted an accidentally published claude.ai copy of this file.
- **Phase 1a code:** ML venv (`ml/venv`, CPU torch 2.15, smp 0.6.0, timm 1.0.31, albumentations 2.0.8);
  `reefpulse_ml` package (classes, mappings V1/V2, preprocessing, dataset, model, losses, metrics);
  scripts `make_mappings.py`, `prepare_coralscapes.py`, `train.py`, `evaluate.py`; config
  `configs/baseline_mitb2_unetpp.yaml`; Colab notebook `notebooks/01_train_baseline.ipynb`; 9 unit tests; ML CI job.
- Verified: tests + ruff pass; prepared a 12-image real sample (`ml/data/coralscapes_v1_6c_sample`,
  gitignored) and visually checked mask mapping; CPU smoke training, resume and evaluation work.
- Team chose **CoralscapesV2**: defaults switched (prepare script, config, notebook); V2 sample verified.
- Committed Phase 1a and pushed to GitHub (origin `FizzahFarooq/ReefPulse`).
