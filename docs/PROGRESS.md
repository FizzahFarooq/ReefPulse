# ReefPulse – Progress Tracker

_Last updated: 2026-12-04_

## Current status
- **Phase 1b** done, committed + pushed (`b7c5a71`).
- **Phase 2** (upload → MinIO → RQ → stub segmentation → status/results) → done, committed `658bd53` (not pushed).
- **Phase 1a** code done; **training ON HOLD** – team uses *free* Colab, which rarely gives a GPU
  (SRS CON-10 assumes Colab Pro). **Now trying Kaggle** with `ml/notebooks/02_train_kaggle.ipynb` (free 30 GPU h/week).
- **Phase 1b** verified by the team in the browser.
- **Phase 3** (ARHS 3-weight + M6 results + M8 viewer + real-model loader) → done, committed + pushed (`6463067`).
- **Phase 1a** → **trained on Kaggle (test mIoU 0.634, Dice 0.761, PixAcc 0.828)**; real model now runs in the app.
- **Phase 4** (change detection) → **in progress**: alignment + change detection + 4-weight ARHS in the
  worker, M7 screen, synthetic pairs + evaluation script done, tested, pushed (`f7b5118`).
  Synthetic eval (Kaggle, 360 test pairs): Change Acc 0.90 ✓ but **Kappa 0.14 ✗** (motion: 0.89 / 0.12).
  Cause: model still labels ~79% of simulated-bleached coral as live coral. Still open: fix that,
  real NEOM/Thuwal pairs (FE-7, PER-11b), PDF/suggestions (Phase 5).
- **Next:** team chose option (a): fine-tune with bleaching augmentation – code + notebook step 9 ready
  (not pushed yet). Run step 9 on Kaggle → compare baseline vs fine-tuned; source the real pairs.

## Phase plan
| # | Phase | Modules (SRS numbering) | Owner | Status |
|---|---|---|---|---|
| 0 | Environment setup | – | both | ✅ done |
| 1a | Dataset + baseline model (Coralscapes → 6 classes, preprocessing, splits, Colab training) | M2 (dataset part), M3 | Eman | ✅ trained (pixel acc 0.83 < 0.85 target → Phase 6) |
| 1b | DB schema + migrations, full auth (register/login/logout/reset/profile/delete), screens M1–M4 | M8 FE-1, M1 | Fizzah | ✅ done |
| 2 | Upload → validate → MinIO → RQ job → status, with a **stub model**; dashboard M5 + recent uploads | M2, M8 | both | ✅ done |
| 3 | Real model in worker, overlays + coverage, ARHS 3-weight, screens M6/M8 | M3, M5 | both | ✅ done, real model running |
| 4 | Synthetic pairs, T2→T1 alignment, change detection, ARHS 4-weight, screen M7, real-pair test set | M4, M2 FE-7 | Eman (+Fizzah ARHS) | 🔄 core + M7 done; evaluation + real pairs open |
| 5 | Suggestion engine (YAML rules), trends M9, PDF reports + share links M10 | M9, M7 | both | ⏳ |
| 6 | Evaluation: ablations, metrics, ARHS expert validation, sensitivity, suggestion rating | M6, M5 FE-5/6 | Fizzah | ⏳ (runs alongside 3–5) |
| 7 | Hardening: timeouts/recovery (REL-7/9), backups, security tests, nginx HTTPS, perf checks, final docs | – | both | ⏳ |

## Decisions made
- **Bleaching-augmentation fine-tune (2026-12-11, PER-11a fix):** train crops get, with p=0.5, random whole
  live-coral components whitened (HSV: saturation ×0–0.35, V lifted 35–95 % towards white, water tint 50 %)
  and relabelled bleached coral; applied after the crop. Evaluation keeps its own narrower settings
  (sat ×0–0.1, lift 65–90 %, always tinted, unchanged RNG order → old numbers stay comparable). Separate run
  folder; the app switches models only via `MODEL_PATH`. best.pt is still chosen by val mIoU.
- **Phase 4 change detection (Module 4):** code in `reefpulse_ml/change.py` (shared by worker + evaluation).
  - Alignment (FR5.13, SI-5.3): SIFT on CLAHE grey + ratio test 0.75 + RANSAC homography (5 px). Reliable
    only if ≥25 inliers, inlier ratio ≥20%, area scale 0.5–2×, small perspective terms, overlap ≥50%;
    otherwise the job fails with "…taken from a similar viewpoint". T2 is warped into T1's frame and
    **segmented after warping**; pixels outside the overlap = no data (255), not counted anywhere.
  - Change classes exactly as FR7.9. Transitions the SRS does not list (dead→live, bleached→algae/
    substrate/others, anything→dead from non-coral …) are **stable** per the rule's last sentence – team to confirm.
  - Change Rate = degraded + recovered + new growth (FR7.5 business rule; FR7.4's "pixels whose class
    changed" contradicts it – SRS wording to fix). Net change = recovered − degraded. Percentages are of the
    **compared area** (= whole image unless the camera moved; the UI says so when <99.5%).
  - ARHS paired R component uses a **signed** change (Change Rate has no direction):
    (recovered + new growth − degraded) ÷ (coral at T1 + new growth) ∈ [−1, 1]; R = (1+x)/2. Score is
    computed on aligned T2 coverage, dated T2 (trends). For Fizzah to review with the weights.
  - Heatmap: T1 in dimmed grey (stable = neutral), red degraded, green recovered, blue new growth.
  - Synthetic pairs (FE-1/2, `reefpulse_ml/synthetic.py`): whole live-coral components (20–70% of live coral)
    bleached in HSV (S → 0–10%, V lifted 65–90% towards white, tinted with the scene's 99.5th-percentile
    "white" = water cast); 30% reversed = recovery pairs. GT exact; unlabelled pixels = stable.
    Colour checked against real bleached coral in the same photos.
  - Evaluation (FE-8): `ml/scripts/evaluate_change.py` → Change Accuracy (4-class pixel acc) + Cohen's Kappa,
    `change_metrics_synthetic[_motion].json` next to best.pt; `/api/model` shows them labelled "Synthetic"
    / "Real (Red Sea)" (FR7.7). `--camera-motion` adds a random small camera move + the alignment step.
- **ARHS v0.1 (provisional, Phase 3):** benthos-only (excludes "others"). C = min(live/benthos ÷ 0.5, 1),
  H = live/(live+bleached+dead) (bleached AND dead lower it – first version used only bleaching and a
  test showed dead-coral reefs scored too high), A = 1 − algae/benthos. Single = 0.5C+0.3H+0.2A;
  paired = 0.4C+0.25H+0.15A+0.2R with R=(1+change_rate)/2 (Phase 4). Category from the rounded score.
  <5% reef floor → job Failed with a plain message (no ARHS, REL-3). Pairs get ARHS only in Phase 4.
- **Phase 2 design:** uploads validated by content with Pillow (JPEG/PNG, ≤20 MB, ≥512×512, date not in
  future, depth ≥0, T1 < T2); originals + thumbnail stored in MinIO before queueing; job =
  `app.pipeline.run.run_analysis` (timeout 300 s). Results saved in ONE commit at the end (REL-4).
  Stuck jobs (processing >5 min, queued >30 min) set to Failed whenever status is read (REL-7/9);
  retry endpoint (REL-10). Images processed at long side 1024 (training size). **Stub segmenter =
  HSV colour rules** (labelled "placeholder" in UI) until the trained model exists. Other users'
  analyses answer 404. Paired mode segments T1 + T2 only; alignment/change detection = Phase 4.
- **UI theme:** switched all screens to dark (UI-1) + copyright footer (UI-10).
- **Auth design (1b):** server-side Redis sessions (30-min sliding idle, cookie `reefpulse_session`,
  HttpOnly, SameSite=Lax); session id = `<user id>.<session_version>` – bumping the version (password
  reset) ends all sessions. argon2id hashes. Login lockout: 5 *failed* attempts / account / 15 min
  (Flask-Limiter, Redis). Reset tokens: random, only SHA-256 stored, single use, 60 min, newer request
  invalidates older links. `audit_events` has no FK so it outlives deleted accounts.
- **Schema (1b):** users, password_reset_tokens, locations (case-insensitive `name_key`), analyses
  (UUID, status queued/processing/completed/failed), images (single/t1/t2, MinIO keys, coverage JSON),
  arhs_records (one per completed analysis), suggestions, reports (UUID, random `share_token`),
  audit_events. All user data `ON DELETE CASCADE`. Enums stored as strings. Migration `dc76c6489296`.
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
- [ ] Colab: "no backend with GPU available" → team moved to Kaggle. `02_train_kaggle.ipynb` written
      (not yet run on Kaggle; not committed). Use GPU T4 x2 (P100 likely unsupported by current torch).
- [ ] SEC-8: if MinIO is down during account deletion, files are only logged as failed → add a
      retry/cleanup job (Phase 7). SEC-10: add a purge job for audit_events older than 90 days (Phase 7).
- [ ] Behind nginx (Phase 7): add ProxyFix so audit IPs / rate limits use the real client IP;
      set `SESSION_COOKIE_SECURE=true` with HTTPS.
- [x] Start MinIO and create bucket – `/api/health` reports database, redis, storage all ok.
- [ ] Build worker image once (`docker compose --profile app up -d --build worker`) – not yet built (large torch download).
- [x] smp `UnetPlusPlus` + `mit_b2` → not supported; custom decoder written and tested.
- [x] Dataset decided: **CoralscapesV2** (`josauder/coralscapesV2`, 2433 imgs, 95 cls). Verified V2
      masks are single-channel ids, all mapped. V1 still available via `--version v1`.
- [ ] **Update SRS/Scope wording**: "Coralscapes" → "CoralscapesV2" (CON-9, PER-10, Module 2/3), cite V2.
- [x] First full training run (Kaggle, T4, 60 epochs, ~95 s/epoch, ~1.8 h total). **Test: mIoU 0.634 ✓, Dice 0.761 ✓,
      Pixel Acc 0.828 ✗ (target 0.85).** Best val mIoU 0.578 (epoch 59, still rising at the end).
- [ ] Pixel accuracy below PER-10 target; weakest classes dead coral (val IoU 0.34) + algae (0.36).
      Ideas for Phase 6: more epochs (val still improving), larger crops, test-time augmentation, focal loss.
- [x] Installed `best.pt` + `metrics_test.json` in `ml/checkpoints/baseline_mitb2_unetpp/` (gitignored), `SEGMENTER=model` – app tested end-to-end.
- [ ] Bleached coral is rare (~1% of pixels in sample → class weight ≈16). Watch its IoU; options if
      low: focal loss, oversampling images containing bleaching, higher-res crops.
- [ ] ~25–30% of Coralscapes pixels are unlabelled (ignored in training) – expected, mention in report.
- [x] ARHS uses the reef floor only (excludes "others") – implemented; coverage shown to users still sums to 100% of the image (FR6.4).
- [ ] **Fizzah: confirm/adjust ARHS v0.1 weights** in `backend/app/arhs.py` (single 0.5/0.3/0.2, paired
      0.4/0.25/0.15/0.2, CORAL_REFERENCE 0.5, MIN_BENTHIC 5%) → calibrate vs experts (PER-13), ±10% sensitivity (PER-14).
- [x] Kaggle step 8 run; `change_metrics_synthetic*.json` copied to `ml/checkpoints/baseline_mitb2_unetpp/`.
- [ ] **PER-11a Kappa 0.14 < 0.65.** The model under-uses colour: synthetic-bleached coral keeps
      its live-coral shape/texture and is still predicted live coral (local check: 79% live, 11% bleached at T2).
      Confidence filtering / speck removal will not fix a confident wrong class. Options: (a) fine-tune from
      best.pt with random bleaching augmentation (train split only, randomised params ≠ eval params; recheck
      PER-10 + real bleached IoU), (b) make the simulation more realistic, (c) rely on real pairs. Note: the
      Change Accuracy target is weak here – predicting "stable" everywhere already gives ~0.92.
      → **Chosen: (a).** `synthetic.bleach_augment` + `configs/finetune_bleachaug.yaml` (run
      `mitb2_unetpp_bleachaug`, 15 ep from baseline best.pt, lr 1e-4 / enc 2e-5). Accept only if PER-10 still
      holds and real bleached-coral IoU does not drop; report that the synthetic test is partly circular.
- [ ] FE-7 / PER-11b: source NEOM_bleaching + Thuwal_Bleaching, select ≥30 + ≥20 verified aligned pairs,
      write a real-pair evaluation (needs a GT definition for real pairs – manual labels?).
- [ ] SRS: FR7.4 vs FR7.5 Change Rate definitions conflict; unlisted coral transitions → stable (confirm).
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

### 2026-12-01
- Colab issue 1: clone failed (private repo, `GH_TOKEN` secret not readable; cell silently fell back to
  no token). Fixed the notebook clone cell: clear errors for missing secret / no notebook access /
  bad token; token masked in output.
- Colab issue 2: training hung at W&B's interactive login prompt (`!python` subprocess has no stdin).
  `train.py` now only uses W&B if `WANDB_API_KEY` (or a `wandb login` netrc entry) exists, otherwise
  logs to console; notebook W&B cell reads the optional `WANDB_API_KEY` Colab secret and never prompts.
  Workaround without pulling: `os.environ['WANDB_MODE'] = 'disabled'` before the training cell.
- Colab run confirmed: GPU (cuda + AMP), CoralscapesV2 prepared, V2 train class weights:
  live 0.64, bleached 17.25, dead 3.50, algae 2.33, substrate 0.58, others 0.39.
- Colab issue 3: clone cell had a broken string (`"\n"` saved as real line breaks -> SyntaxError).
  Fixed; all notebook code cells syntax-checked. Still uncommitted (awaiting OK to commit + push).
- Colab: session had no GPU (`nvidia-smi` not found) – needs a GPU runtime. Paused; Phase 1b first.
- **Phase 1b backend:** `app/models.py` (full schema), `app/auth/` (register, login, logout, me,
  forgot/check/reset password, profile get/update/delete), `app/storage.py`, JSON error handlers,
  `Cache-Control: no-store` on /api. Migration created + applied to Postgres (downgrade/upgrade tested).
  34 pytest tests (FR1–FR4, SEC-1/3/5/6/8/10). Live-checked with real Redis sessions (TTL 1800 s),
  Mailpit reset e-mail, lockout at the 6th wrong guess, cascade delete.
- **Phase 1b frontend:** axios client (+ 401 → logged-out handling), `useMe/useLogin/useLogout`,
  route guards, AuthLayout + AppLayout (nav: Dashboard / Analysis / profile menu), pages Login (M2),
  Register (M1), Forgot + Reset password (M3), Profile with delete dialog (M4); Dashboard/Analysis
  placeholders. 7 vitest tests; lint + build ok. Verified register→login→me→delete through the Vite proxy.
- Team confirmed Phase 1b works in the browser. Phase 1a training put on hold: free Colab gives
  "No backend with GPU available". CON-10 in SRS says Colab Pro – revisit GPU source later.
- Committed Phase 1b (`b7c5a71`); push was not requested.
- **Phase 2 backend:** `app/analyses/` (validation + endpoints: create, list, detail, retry, images,
  locations, classes), `app/jobs.py`, `app/pipeline/` (stub segmenter + job), migration `6afc03afac8f`
  (analyses.model_name, images.thumbnail_key), `scripts/dev_worker.py` (Windows). Docker build context
  → repo root (images include `ml/`); backend image rebuilt + import-checked. CI installs `ml` for backend.
  61 pytest tests (incl. fixed test-client login leakage). Live: real upload → MinIO → Redis → worker →
  completed in ~1 s on a Coralscapes image; overlay checked visually.
- **Phase 2 frontend:** dark theme + footer; Dashboard M5 (single/pair tabs, drag-and-drop with client
  checks, location picker with previous locations, date/depth, upload progress, recent uploads cards);
  `/analyses/:id` status page (Queued→Processing→Completed stepper, polling 2 s, Failed + "Try again",
  first results view: overlay toggle + coverage bars). 15 vitest tests; lint + build ok.
- Pushed 1b. Committed Phase 2 (`658bd53`) and the Colab notebook fixes (`f69e7d1`) – both local only.
- Pushed Phase 2 + notebook fixes (`d9f2cee`).
- **Phase 3 backend:** `app/arhs.py` (3/4-weight formulas, indicators for Module 9), ARHS record saved in
  the same commit as results; `previous` score at same location (FR6.6); `/api/model` (test metrics
  from `metrics_test.json`, FR8.3); `mask_color` image view; `ModelSegmenter` (SEGMENTER=model,
  MODEL_PATH) + `reefpulse_ml/inference.py` `Predictor` (loads best.pt, pads to /32, softmax
  confidence) with an ML test. Compose mounts `ml/checkpoints` → `/models`. 86 backend + 10 ML tests.
- **Phase 3 frontend:** M6 (overlay toggle, ARHS half-circle gauge with Healthy/Moderate/Critical text,
  comparison with previous score, "How is this score calculated?", coverage, metadata tiles, viewer
  link); M8 viewer `/analyses/:id/segmentation` (Overlay / Mask Only / Original, T1/T2 selector,
  legend, model metrics cards). 19 vitest tests; lint + build ok.
- Live: two real Coralscapes images at one location → completed, ARHS 97 then 98 ("up 1 point").

### 2026-12-02
- Re-ran all checks: backend ruff + 86 pytest, frontend lint + 19 vitest, 10 ML tests – all pass.
- Committed + pushed Phase 3 (`6463067`).

### 2026-12-03
- Explained how to run the app locally to view Phases 1b–3 (Docker → backend + `db upgrade` → dev worker → frontend).
- Kaggle: Colab notebook failed there (`drive.mount` → NotImplementedError: no Google Drive / Colab
  secrets on Kaggle). Wrote **`ml/notebooks/02_train_kaggle.ipynb`**: Kaggle secrets (`GH_TOKEN`,
  optional `WANDB_API_KEY`), repo + data in `/kaggle/temp`, checkpoints in `/kaggle/working` (kept as
  Output on "Save & Run All"), GPU arch check, resume by attaching a previous version's output as input.
  Code cells syntax-checked locally; not run on Kaggle yet.
- Kaggle run 1: `get_secret` failed with "Temporary failure in name resolution" = notebook Internet was
  Off (the cell misreported it as a missing secret). Notebook now checks internet in cell 1 and tells
  apart "no internet" vs "secret missing"; short tracebacks (`from None`).
- Kaggle run 2 (interactive session): trained to **epoch 38/60**, then stopped (internet disconnect).
  Resume = re-run all cells (data prep skipped, `train.py` resumes from `last.pt`) if the session is
  still alive; otherwise upload saved `last.pt` + `best.pt` as a Kaggle Dataset and attach it. Resume
  cell now finds `last.pt` anywhere under `/kaggle/input` (works for uploaded datasets too).

### 2026-12-04
- **Kaggle commit run finished** (60 epochs, ~1.8 h on T4). Val (epoch 59): mIoU 0.578, Dice 0.716, PixAcc 0.820;
  per-class val IoU live 0.68, bleached 0.56, dead 0.34, algae 0.36, substrate 0.72, others 0.81.
  **Test: mIoU 0.6344, Dice 0.7608, Pixel Acc 0.8279** (2 of 3 PER-10 targets met). Output: best.pt 108 MB,
  last.pt 322 MB, metrics_test.json. Kaggle UI showed an odd "running 404470s" after the log ended (display glitch).
- Browser saved the Kaggle outputs as `best.zip`/`last.zip`/`metrics_test.txt` (a .pt *is* a zip archive);
  verified they were the raw checkpoints and moved/renamed them to `ml/checkpoints/baseline_mitb2_unetpp/`.
- Local check on 8 sample val images: pixel acc 0.927, model loads in ~2 s, ~4 s per 512×1024 image on CPU.
- **Switched the app to the real model:** `backend/.env` → `SEGMENTER=model`, `MODEL_PATH=../ml/checkpoints/...`;
  installed CPU torch 2.15.0 + smp 0.6.0 + timm 1.0.31 into `backend/venv` (same versions as `ml/venv`);
  restarted backend + dev worker. E2E (temp account, deleted after): `/api/model` → placeholder false + test
  metrics; 2 uploads completed (22 s first incl. model load, 6 s second), ARHS moderate/critical, overlays
  look correct (bleached/live/dead outlined well).
- Committed + pushed Kaggle notebook + tracker (`a83b37a`). Background backend/worker were stopped by
  Claude Code (low system memory) – start them in your own terminals; torch worker needs more RAM than the stub.
- **Phase 4 started.** ML: `change.py` (align, classify_change, change_stats, render_heatmap),
  `synthetic.py` (pairs with exact GT), `scripts/evaluate_change.py`; 22 new ML tests (rules table,
  stats, alignment recovers a known rotation/shift, rejects unrelated/featureless images, synthetic GT).
  Backend: worker routes pairs through align → segment → change → 4-weight ARHS (one commit, REL-4);
  alignment failure = clear Failed message; `change` block in analysis JSON; `GET /api/analyses/<id>/change-map`;
  `aligned` image kind; `/api/model` → `change_metrics`. TestConfig forces the stub segmenter (tests were
  picking up SEGMENTER=model from `.env`). 89 backend tests. Frontend: **M7** (T1 | aligned T2 side by side
  with dates + segmentation toggle, heatmap + legend, area cards, change rate + arrow, ARHS gauge,
  main transitions + full matrix, model change metrics with pair-type labels, link to M8); 21 vitest tests.
- Real-model check on a real photo + simulated bleaching + moved camera: 3268 inliers, 0.13 px error, 96% overlap.
- Mini synthetic evaluation on the 5 usable local sample images (not meaningful, too few): change acc 0.95,
  kappa 0.29, degraded recall 0.59 (was 0.26 before improving the bleaching colour). Main error source =
  segmentation noise between T1 and T2 (false changes in stable areas) and missed coral at T1.
  Kaggle notebook step 8 runs the full test-split evaluation (static + camera motion).
- Note: full ML pytest took 85 min while RAM was short (the 22 new tests take 1.5 s).

### 2026-12-10
- Committed + pushed Phase 4 core (change detection, 4-weight ARHS, M7 screen, Kaggle step 8). Lint clean.
  Next: run Kaggle notebook step 8 (attach previous output, Save & Run All) → copy
  `change_metrics_synthetic*.json` into `ml/checkpoints/baseline_mitb2_unetpp/`.

### 2026-12-11
- Kaggle step 8 done (commit run, attached previous output, repo at `f7b5118`). Synthetic, 360 test pairs
  (247 degradation / 113 recovery): Change Acc **0.901**, Kappa **0.142**; recall stable 0.98, degraded 0.08,
  recovered 0.07. With camera motion: 0.894 / 0.117, 0 alignment failures. Files moved into the checkpoint
  folder (shown on M7 via `/api/model`).
- Diagnosis (local, 5 sample images): on the simulated-bleached region the model predicts live coral 87% at T1
  and still 79% at T2 (bleached only 11%) → missed degradation. Real bleached coral IoU is 0.70, so the model
  relies on coral shape more than colour; the simulated bleaching alone does not flip its decision.
- Option 1 implemented: `bleach_augment` (+ test), dataset `bleach_aug`, `train.py --init-from` (weights only,
  fresh optimizer; resume from last.pt still wins), `configs/finetune_bleachaug.yaml`. Notebook: step 3 now
  restores every run folder from the attached input, steps 7–8 skip when the baseline results exist
  (`RERUN_BASELINE_EVAL`), new step 9 = fine-tune + test eval + both change evals + comparison table.
  Checks: ruff clean, 23 change tests pass, CPU smoke fine-tune from the real best.pt OK, notebook syntax OK.
