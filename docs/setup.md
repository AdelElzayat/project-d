# Setup Guide

This is the copy-paste setup for `project-d` on Windows PowerShell. It is
derived from `README.md`; keep the README as the source for team workflow and
branch rules. Use `docs/week6_mvp_runbook.md` for the Week 6 MVP run itself.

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

The CV worker is **not** a Compose service. Start the Redis supervisor from
the repository root with the CV environment active. It listens for commands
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
backend, the frontend (Vite on port 5173), and an idle `cvcore` placeholder
container. The `production` profile starts the nginx proxy, production frontend
image, backend, Postgres, and Redis; development-only services are excluded.
Neither profile runs the CV worker agent or worker processes: run the native
agent in a separate terminal as shown above. The backend container has
`extra_hosts: ["host.docker.internal:host-gateway"]` for the worker's MJPEG
stream and mounts `./cv_worker/outputs/snapshots` read-only so event snapshots
can be served through `GET /events/{event_id}/snapshot`. Production requires
non-default `SECRET_KEY` and `SEED_ADMIN_PASSWORD` values.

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
Invoke-RestMethod -Uri http://localhost:8000/auth/login -Method Post -ContentType application/json -Body '{"username":"admin","password":"admin1234"}'
Invoke-WebRequest http://localhost:5173 | Select-Object -ExpandProperty StatusCode
```

The seeded account is `admin` / `admin1234`. The seeded `Entrance` camera has
a placeholder `rtsp://example.local/entrance` URL; replace it with a real
reachable source before expecting frames from a worker.

`npm run lint` (not `npx tsc --noEmit`) is the frontend type check: the root
`tsconfig.json` is a solution file and checks no source files.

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
