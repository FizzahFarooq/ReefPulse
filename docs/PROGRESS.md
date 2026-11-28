# ReefPulse – Progress Tracker

_Last updated: 2026-11-28_

## Current status
- **Phase:** 0 – Environment setup → **✅ complete** (all services healthy)
- **Next:** Phase 1 (two parallel tracks: 1a dataset/model, 1b DB schema + auth)

## Phase plan
| # | Phase | Modules (SRS numbering) | Owner | Status |
|---|---|---|---|---|
| 0 | Environment setup | – | both | ✅ done |
| 1a | Dataset + baseline model (Coralscapes → 6 classes, preprocessing, splits, Colab training) | M2 (dataset part), M3 | Eman | ⏳ not started |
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

## Open issues / to verify
- [x] Start MinIO and create bucket – `/api/health` reports database, redis, storage all ok.
- [ ] Build worker image once (`docker compose --profile app up -d --build worker`) – not yet built (large torch download).
- [ ] Verify in Colab whether smp `UnetPlusPlus` accepts `mit_b2`; if not, write a custom UNet++-style decoder.
- [ ] Docs inconsistencies: Scope work-division module numbers ≠ module list; React 18 vs 19; CON-18 says ≥12 expert raters vs PER-13 says ≥2.
- [ ] `git push` of Phase 0 commit (CI will run for the first time).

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
