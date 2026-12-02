# Reef Pulse
Coral Reef Health Monitoring and Change Detection System

| Folder | What it is |
|---|---|
| `frontend/` | React 19 + Vite + Tailwind dashboard |
| `backend/` | Flask REST API + RQ worker code (Python 3.12) |
| `ml/` | Model training / evaluation (Google Colab) |
| `docs/` | Scope and SRS documents |

## Prerequisites
- Python 3.12 (`py install 3.12`), Node 24, Docker Desktop (running), Git

## First-time setup

```bash
# 1. Config files (then edit the passwords; backend/.env must match .env)
cp .env.example .env
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env

# 2. Infrastructure: Postgres, Redis, MinIO, Mailpit
docker compose up -d

# 3. Backend
cd backend
py -V:3.12 -m venv venv
venv/Scripts/python -m pip install -r requirements-dev.txt
venv/Scripts/python -m pip install --no-deps -e ../ml   # shared class colours + preprocessing
venv/Scripts/flask --app wsgi db upgrade              # creates the database tables
venv/Scripts/python scripts/init_storage.py     # creates the MinIO bucket

# 4. Frontend
cd ../frontend
npm install
```

## Daily development

| Terminal | Command | URL |
|---|---|---|
| 1 | `docker compose up -d` | — |
| (once, and after pulling new migrations) | `cd backend && venv/Scripts/flask --app wsgi db upgrade` | — |
| 2 | `cd backend && venv/Scripts/flask --app wsgi run --debug` | http://localhost:5000/api/health |
| 3 | `cd frontend && npm run dev` | http://localhost:5173 |
| 4 | `cd backend && venv/Scripts/python scripts/dev_worker.py` | runs the analysis jobs |

Terminal 4 is a Windows-friendly worker for development. In Docker/production the worker is
`docker compose --profile app up -d --build worker` (large image: it includes PyTorch).
Without a running worker, uploads stay "Queued".

| Service | URL |
|---|---|
| MinIO console | http://localhost:9001 (login = `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD`) |
| Mailpit inbox (reset emails) | http://localhost:8025 |
| PostgreSQL | `localhost:5432` |

## Checks (also run by GitHub Actions)

```bash
cd backend  && venv/Scripts/ruff check . && venv/Scripts/ruff format --check . && venv/Scripts/pytest
cd frontend && npm run lint && npm test && npm run build
```

## Using the trained segmentation model
Until a model is trained, the worker uses a placeholder (`SEGMENTER=stub`, simple colour rules).
When `best.pt` exists (from `ml/notebooks/01_train_baseline.ipynb`):
1. Put `best.pt` and `metrics_test.json` (from `ml/scripts/evaluate.py`) in
   `ml/checkpoints/baseline_mitb2_unetpp/`.
2. In `backend/.env` set `SEGMENTER=model` and
   `MODEL_PATH=../ml/checkpoints/baseline_mitb2_unetpp/best.pt` (Docker uses `/models/...` automatically).
3. Local worker only: install the inference stack into the backend venv:
   `venv/Scripts/pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu`
   then `venv/Scripts/pip install segmentation-models-pytorch timm`.
4. Restart the worker (and Flask, so the segmentation viewer shows the test metrics).
