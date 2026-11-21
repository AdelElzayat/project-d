# Setup Guide

This is the copy-paste setup for `project-d` on Windows PowerShell. It is
derived from `README.md`; keep the README as the source for team workflow and
branch rules. Use `docs/week6_mvp_runbook.md` for the Week 6 MVP run itself.

The Week 8 System Health and Compose integration depends on W8-T4 (the
camera-addressed API contract and database verification delivered as `29ee26e`
and `0a6c11d`). That deliverable must land on `main` by mid-week before this
task integrates; it was present at HEAD `6d0baa8` when this guide was updated.

## Prerequisites

- `Git`, Python 3.13 from python.org (with the launcher), Node.js 24 (Node
  20+ is the minimum for Vite 8 and Playwright), and Docker Desktop if you
  will run the Compose stack.
- An NVIDIA GPU is optional; CPU works for development and only affects CV
  worker speed.
- Commands below use PowerShell. On Command Prompt use
  `.venv\Scripts\activate.bat`; on macOS/Linux use `python3.13 -m venv .venv`
  and `source .venv/bin/activate`.

## 1. Clone the repository

```powershell
git clone https://github.com/AdelElzayat/project-d.git
cd project-d
```

## 2. Install dependencies for your track

Install only the environments you need, or install all of them. Each track
gets its own `.venv`, which is never committed.

### CV environment (`cv_worker/`, also used for `cvcore/` tests)

```powershell
cd cv_worker
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ..
```

PyTorch and Ultralytics are included in `cv_worker/requirements.txt`. The
first worker or benchmark run downloads `yolov8n.pt` automatically; model
weights are gitignored (`*.pt`).

### Backend environment (`backend/`)

```powershell
cd backend
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ..
```

### Frontend (`frontend/`)

```powershell
cd frontend
npm install
cd ..
```

### End-to-end tests (`tests/`)

```powershell
cd tests
npm install
npm run install:browser
cd ..
```

`npm run install:browser` runs `playwright install chromium` and downloads
only Chromium, which is the only browser used by `playwright.config.ts`.
The smoke test needs this once per machine (and again in CI).

### Virtual environment notes

- Confirm `(.venv)` appears in the prompt **before** running `pip install`.
- If PowerShell blocks activation, run this once in that window and activate
  again:

  ```powershell
  Set-ExecutionPolicy -Scope Process Bypass
  ```

- To leave an environment, run `deactivate`.
- In VS Code select the interpreter with `Ctrl+Shift+P`, then
  `Python: Select Interpreter`, then choose that folder's `.venv`.

## 3. Environment variables

From the repository root:

```powershell
Copy-Item .env.example .env
```

The committed `.env.example` contains `POSTGRES_USER`, `POSTGRES_PASSWORD`,
`POSTGRES_DB`, `POSTGRES_HOST`, `POSTGRES_PORT`, `REDIS_URL`, `DATABASE_URL`,
`CREDENTIAL_KEY`, `VITE_API_BASE_URL`, `MJPEG_PUBLIC_HOST`, and
`WORKER_STATUS_CHANNEL`.

- **Compose:** keep the service-name hosts (`POSTGRES_HOST=postgres`,
  `REDIS_URL=redis://redis:6379`, and `postgres` in `DATABASE_URL`).
- **Native backend:** copy the root file to `backend/.env` and change hosts to
  `localhost` (`POSTGRES_HOST=localhost`, `REDIS_URL=redis://localhost:6379`,
  and `localhost` in `DATABASE_URL`). The backend reads `.env` from its own
  working directory.
- **Native worker with a Dockerized backend:** set
  `MJPEG_PUBLIC_HOST=host.docker.internal` so the backend container can reach
  the worker's MJPEG stream through the gateway defined in
  `docker-compose.yml`. Keep `WORKER_STATUS_CHANNEL=worker:status`; the native
  agent publishes start/stop and heartbeat status there. The W6 agent now
  advertises MJPEG_PUBLIC_HOST as the URL, so check `/status` (or
  `redis-cli get worker:running:<camera-id>`) for the actual advertised URL;
  see `docs/week6_bug_log.md` (W6-003).

Never commit `.env`. Run `git status` before committing.

## 4. Run the system

### Native backend and frontend (no Docker)

```powershell
# Backend
cd backend
.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --port 8000

# Frontend (another terminal)
cd frontend
npm run dev
```

The API docs are at `http://localhost:8000/docs`, the health check at
`http://localhost:8000/health`, and the frontend at
`http://localhost:5173`.

### Native CV worker agent

The native CV worker supervisor is **not** a Compose service; the two demo
worker containers are described below. Start the Redis supervisor from the
repository root with the CV environment active. It listens for commands
on `worker:commands`, publishes status on `worker:status`, and starts one
`cv_worker/worker.py` process per camera command.

```powershell
cd cv_worker
.venv\Scripts\Activate.ps1
cd ..
$env:REDIS_URL = "redis://localhost:6379/0"
$env:MJPEG_PUBLIC_HOST = "host.docker.internal"
$env:WORKER_STATUS_CHANNEL = "worker:status"
python -m cv_worker.redis_worker_agent --project-root . --verbose
```

Use `--redis-url redis://localhost:6379/0` instead of the env var if you
prefer CLI flags; Redis ports are published on `127.0.0.1:6379` by Compose.
For a native-only stack (Redis running directly on the host) the same value
applies. Stop the agent with `Ctrl+C`.

### Whole stack with Docker Compose

```powershell
# From the repository root — development services (frontend on :5173)
docker compose --profile dev up --build
# Production services (nginx on :80, frontend/backend on internal ports)
docker compose --profile production up --build -d
docker compose --profile dev ps
docker compose --profile dev logs -f backend
docker compose --profile dev down
```

Compose reads the root `.env`. The `dev` profile starts Postgres, Redis, the
backend, the frontend (Vite on port 5173), the idle `cvcore` placeholder, and
two CV worker containers (`cv-worker-1` and `cv-worker-2`). The `production`
profile starts the nginx proxy, production frontend image, backend, Postgres,
and Redis; development-only services are excluded.

Both demo workers mount `./cv_worker/videos` read-only at
`/app/cv_worker/videos` and loop `sample.mp4` and `sample2.mp4` as `camera_1`
and `camera_2`. Their MJPEG ports (8765 and 8766) are advertised over the
Compose network, so `/status` and System Health show them online. Snapshots go
to `./cv_worker/outputs/snapshots`, which the backend mounts read-only for
`GET /events/{event_id}/snapshot`. The backend keeps
`extra_hosts: ["host.docker.internal:host-gateway"]` for native workers.
Production requires non-default `SECRET_KEY` and `SEED_ADMIN_PASSWORD` values.

#### Demo videos and GPU check

`cv_worker/videos/` is gitignored. On a clean clone, create it and place
`sample.mp4` and `sample2.mp4` there before starting the workers; the Compose
mount is read-only and an empty folder leaves both workers without a source.

Check the GPU path before starting the `dev` profile:

```powershell
nvidia-smi
docker run --rm --gpus all nvidia/cuda:13.0.0-base-noble nvidia-smi
```

When both commands succeed, both workers run in containers with GPU access
(each container reserves one GPU on a multi-GPU host). If either command
fails, leave the two worker containers stopped and run two native workers
instead. Native workers need `yolov8n.pt` at the repository root; the demo
downloads it into `cv_worker/`, so copy it up once if the root copy is missing.

In one terminal run the first native worker:

```powershell
cd cv_worker
.\.venv\Scripts\Activate.ps1
cd ..
$env:REDIS_URL = "redis://localhost:6379/0"
python -m cv_worker.worker --source cv_worker/videos/sample.mp4 --camera-id camera_1 --device cpu --host 0.0.0.0 --port 8765 --mjpeg-public-host host.docker.internal --max-frames 0 --loop
```

In a second terminal set the same environment variables and run the second
native worker:

```powershell
cd cv_worker
.\.venv\Scripts\Activate.ps1
cd ..
$env:REDIS_URL = "redis://localhost:6379/0"
python -m cv_worker.worker --source cv_worker/videos/sample2.mp4 --camera-id camera_2 --device cpu --host 0.0.0.0 --port 8766 --mjpeg-public-host host.docker.internal --max-frames 0 --loop
```

Keep Postgres, Redis, the backend, and the frontend running for the native
fallback:

```powershell
docker compose --profile dev up --build -d postgres redis backend frontend cvcore
```

## 5. Verify your setup

Run these from the repository root unless noted:

```powershell
py --version
node --version

# Backend, from backend/ with .venv active
ruff check .
pytest -q

# CV, from the repository root with the cv_worker .venv active
pytest cv_worker -q
pytest cvcore -q

# Frontend, from frontend/
npm run lint
npm run build
npx vitest run

# Playwright smoke test, from tests/ (after npm run install:browser)
npx playwright test

# Compose file syntax only (Docker daemon not required)
docker compose --profile dev config --quiet
docker compose --profile production config --quiet
```

Live smoke checks once the stack is up:

```powershell
Invoke-RestMethod http://localhost:8000/health
$password = 'YOUR_LOCAL_ADMIN_PASSWORD'
Invoke-RestMethod -Uri http://localhost:8000/auth/login -Method Post -ContentType application/json -Body ("{`"username`":`"admin`",`"password`":`"$password`"}")
Invoke-WebRequest http://localhost:5173 | Select-Object -ExpandProperty StatusCode
```

Development no longer ships a fixed admin password. Set `SEED_ADMIN_PASSWORD`
to a strong value in `.env` before the first seed, or leave it unset and read
the randomly generated password printed once by `app.db.seed` in the backend
logs. If the database already exists and the password was lost or rotated,
reset it inside the backend container and use the same value for `$password`
above:

```powershell
docker compose --profile dev exec -T backend python -c "from argon2 import PasswordHasher; from sqlalchemy import select; from sqlalchemy.orm import Session; from app.db.session import get_engine; from app.db.models.user import User; db=Session(get_engine()); u=db.scalar(select(User).where(User.username=='admin')); u.password_hash=PasswordHasher().hash('YOUR_NEW_PASSWORD'); db.commit(); db.close(); print('PASSWORD_RESET')"
```

The seeded `Entrance` camera has a placeholder
`rtsp://example.local/entrance` URL; replace it with a real reachable source
before expecting frames from a worker.

`npm run lint` (not `npx tsc --noEmit`) is the frontend type check: the root
`tsconfig.json` is a solution file and checks no source files.

## Week 8 clean-machine verification

On a clean clone, install each track's dependencies from sections 2 and 3,
create `cv_worker/videos/` with `sample.mp4` and `sample2.mp4` as described in
section 4, then run the checks below from the repository root:

```powershell
py --version
node --version
docker --version
docker compose version
nvidia-smi
docker compose --profile dev config --quiet
```

Start the dev profile, wait for the Postgres, Redis, and backend health checks
to pass, and confirm both demo workers are online:

```powershell
docker compose --profile dev up --build -d
docker compose --profile dev ps
Invoke-RestMethod http://localhost:8000/health
$password = $env:SEED_ADMIN_PASSWORD
$token = (Invoke-RestMethod -Uri http://localhost:8000/auth/login -Method Post -ContentType application/json -Body ("{`"username`":`"admin`",`"password`":`"$password`"}")).access_token
Invoke-RestMethod -Uri http://localhost:8000/status -Headers @{ Authorization = "Bearer $token" }
```

Open `http://localhost:5173/system-health` and confirm the API service is
Online, the worker supervisor reports two registered workers, the Event stream
shows the two cameras live, and both `camera_1` and `camera_2` appear in the
Workers table. If the GPU check failed and native workers are used instead,
the same two cameras must appear after the fallback commands in section 4.

## Verified on

These commands were run on this project during the Week 6 audit and the
remediation that followed it:

| Environment | Command | Result |
|---|---|---|
| Python 3.13.15 | `py --version` | 3.13.15 |
| Node 24.15.0 | `node --version` | v24.15.0 |
| Backend (`backend/`, venv active) | `ruff check .; pytest -q` | clean; **73 passed** |
| CV worker (venv active) | `pytest -q .` | **62 passed** |
| CV core (same venv) | `pytest -q ..\cvcore` | **102 passed** |
| Worker + core combined | `ruff check ..\contracts . ..\cv_worker; pytest -q ..\cvcore ..\cv_worker` | clean; **164 passed** |
| Frontend (`frontend/`) | `npm run lint`, `npm run build`, `npx vitest run` | clean; build succeeded; **3 passed** |
| E2E (`tests/`) | `npx playwright test` | **1 passed** (login → live → overview smoke test) |
| Compose syntax (repo root) | `docker compose config --quiet` | exit code 0 |
| DB indexes (repo root) | `py scripts/benchmark_db_queries.py ...` | all four query shapes use indexes (see `docs/week6_db_index_benchmark.json`) |

The Compose daemon was not available in the audit environment, so no
container was started and no live stream was verified there. Those runtime
checks are explicitly PENDING in `docs/week6_mvp_checklist.md`.

The Week 8 System Health and Compose integration added these checks:

| Environment | Command | Result |
|---|---|---|
| GPU check (repo root) | `nvidia-smi` | passed (NVIDIA GeForce RTX 4060 Laptop GPU) |
| Compose syntax (repo root) | `docker compose --profile dev config --quiet`; `docker compose --profile production config --quiet` | exit code 0 for both profiles |
| Frontend (`frontend/`) | `npm run lint`; `npm run build`; `npx vitest run` | clean; build succeeded with the pre-existing chunk-size warning; **7 passed** files, **23 passed** tests |

Docker Desktop was started for the final verification. The full dev stack ran
against PostgreSQL at Alembic head `d3a4b7e9c2f5`; both CV workers came online
at ~12 FPS for `camera_1` and `camera_2`, and token-authenticated MJPEG streams
were relayed through the backend with valid JPEG frames. Server-side token
revocation was confirmed for REST, refresh, and WebSocket auth. A logical
`pg_dump` / destructive restore round trip also succeeded. See
`docs/week8_bug_log.md` and `docs/week8_feature_freeze_checklist.md` for the
exact evidence.

## Troubleshooting

- **`py -3.13` is not recognized:** install Python 3.13 from python.org and
  enable the launcher or add Python to `PATH`.
- **Wrong version in `.venv`:** delete `.venv` and recreate it with
  `py -3.13 -m venv .venv`.
- **`pip install` complains about Python 3.14:** use Python 3.13.
- **Packages installed globally:** check `(.venv)` in the prompt and reinstall.
- **`npm run dev` cannot find `index.html`:** run it from `frontend/` after
  `npm install`.
- **Playwright cannot find Chromium:** run `npm run install:browser` in
  `tests/`.
- **Anything else:** ask in the group chat with the full error message.
