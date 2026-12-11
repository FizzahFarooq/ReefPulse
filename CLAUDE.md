# ReefPulse – notes for Claude

**Start of every session: read `docs/PROGRESS.md`** – it holds the current phase, decisions,
open issues and the work log. Do not re-read the Scope/SRS .docx files unless a detail is
missing there.

## Working rules (from the team)
- Work **module by module, phase by phase**, following the plan in `docs/PROGRESS.md`.
- **After every task, update `docs/PROGRESS.md`** (status, decisions, log entry).
- **End every reply with a short "What I did" and "What's next" section.**
- Commit only when asked. Never commit `.env` files (only `.env.example`).
- Source of truth for requirements: `docs/ReefPulse_SRS_updated.docx` (9 modules). The Scope
  doc is older (8 modules, inconsistent numbering in its work-division table).

## Project in one paragraph
Web app that assesses coral reef health from underwater images. Single image → semantic
segmentation (6 classes: live coral, bleached coral, dead coral, algae, substrate, others) →
ARHS score 0–100 (3-weight formula; Healthy ≥70 / Moderate / Critical). Image pair T1/T2 →
align T2 to T1 → segment both → change map + change rate → ARHS (4-weight formula). Plus
rule-based suggestions (Module 9), trends per location, PDF reports with share links.
Model: SegFormer MiT-B2 encoder + UNet++-style decoder, trained on **CoralscapesV2** (Colab; team decision, SRS still says Coralscapes - update it).

## Team
- Eman: dataset, segmentation, change detection, frontend dashboard.
- Fizzah: auth, backend APIs + DB, ARHS, evaluation/benchmarking.

## Stack & layout
- `frontend/` React 19 + Vite 8 + Tailwind 4 (react-router, TanStack Query, axios,
  react-hook-form, react-dropzone, Plotly, react-leaflet; vitest, prettier). Vite proxies `/api` → :5000.
- `backend/` Flask (Python 3.12 venv in `backend/venv`), app factory in `app/`, entry `wsgi.py`.
  SQLAlchemy + Flask-Migrate, Flask-Login + Flask-Session (Redis), argon2, Flask-Limiter,
  Flask-Mail, RQ (queue `analysis`), MinIO SDK, WeasyPrint (works only in Docker).
- `ml/` training code + notebooks for Colab; data/checkpoints gitignored.
- `docker-compose.yml`: postgres, redis, minio, mailpit; `--profile app` adds backend + worker.

## Commands
- Infra: `docker compose up -d`
- Backend: `cd backend && venv/Scripts/flask --app wsgi run --debug` → http://localhost:5000/api/health
- DB migrations (Flask-Migrate/Alembic, `backend/migrations/`): after changing `app/models.py` run
  `venv/Scripts/flask --app wsgi db migrate -m "..."`, review the file, then `... db upgrade`.
- Backend checks: `venv/Scripts/ruff check . && venv/Scripts/ruff format --check . && venv/Scripts/pytest`
- Worker (Windows dev): `cd backend && venv/Scripts/python scripts/dev_worker.py` (SimpleWorker +
  timer timeout; uploads stay Queued without it). Backend venv needs `pip install --no-deps -e ../ml`.
- Frontend: `cd frontend && npm run dev | npm run lint | npm test | npm run build`
- ML (from repo root, venv `ml/venv`, CPU): `ml/venv/Scripts/python -m pytest ml`;
  `cd ml && venv/Scripts/ruff check .`; data sample: `ml/venv/Scripts/python ml/scripts/prepare_coralscapes.py --splits train validation --limit 12 --out ml/data/coralscapes_v2_6c_sample`;
  smoke train: `ml/venv/Scripts/python ml/scripts/train.py --config ml/configs/baseline_mitb2_unetpp.yaml --data-root ml/data/coralscapes_v2_6c_sample --smoke`
- Real training happens on Kaggle (free GPU) via `ml/notebooks/02_train_kaggle.ipynb` (Colab version: 01).

## Backend layout
- `app/models.py` – whole schema; `app/auth/` – Module 1 (routes, schemas, security); `app/storage.py` – MinIO.
- `app/analyses/` – uploads + validation + job/image endpoints; `app/jobs.py` – RQ queue + stale-job
  expiry; `app/pipeline/` – worker job (`run.py`) and segmenters (`segmenter.py`: `stub` | `model`
  via `MODEL_PATH`, wraps `reefpulse_ml.inference.Predictor`; tests always use `stub`). Pairs: `process_pair`
  uses `reefpulse_ml.change` (align T2→T1, change map/stats, heatmap). `app/arhs.py` – ARHS formulas
  (PROVISIONAL weights, version stored with every record).
- MinIO keys: `users/<uid>/analyses/<analysis id>/<single|t1|t2>/{original.*,thumbnail.jpg,preprocessed.jpg,mask.png,overlay.jpg}`;
  pairs also `t2/aligned.jpg` and `change/{heatmap.png,change.png}` (T2 mask/overlay are in T1's frame).
- ML Module 4: `ml/src/reefpulse_ml/{change.py,synthetic.py}`, `ml/scripts/evaluate_change.py` (synthetic
  Change Accuracy/Kappa → `change_metrics_synthetic*.json` next to best.pt, shown via `/api/model`).
- Fine-tune with bleaching augmentation (PER-11a fix): `ml/configs/finetune_bleachaug.yaml` →
  `ml/checkpoints/mitb2_unetpp_bleachaug/` (Kaggle step 9); switch the app via `MODEL_PATH`.
- Trained model lives in `ml/checkpoints/baseline_mitb2_unetpp/` (gitignored); Kaggle notebook
  `ml/notebooks/02_train_kaggle.ipynb` (Colab one = 01). Backend venv has CPU torch for `SEGMENTER=model`.
- Docker build context is the repo root (images also copy `ml/`); see root `.dockerignore`.
- Frontend: dark theme (slate-950 + teal accent, UI-1); class colours always come from the API (`/api/classes`, coverage).
- API errors: `{message, errors: {field: [msg]}}` (400) – frontend `applyFieldErrors` shows them beside fields.
- Tests: sqlite in-memory + cachelib sessions + memory rate limits; `tests/conftest.py` has `register`/`login` helpers.

## Environment gotchas
- Windows machine, no NVIDIA GPU → local inference is CPU; training on Colab.
- RQ workers don't run natively on Windows → worker runs in Docker.
- Official `minio/minio` images are gone; `.env` uses `MINIO_IMAGE=pgsty/minio:latest`.
- Don't run broad process kills (e.g. all python.exe); stop processes by PID/port.
