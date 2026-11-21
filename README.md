# AI Based Real Time Object Detection and Tracking System

For a complete copy-paste setup walkthrough, see [`docs/setup.md`](docs/setup.md).
For the Week 6 run procedure and evidence checklist, see
[`docs/week6_mvp_runbook.md`](docs/week6_mvp_runbook.md) and
[`docs/week6_mvp_checklist.md`](docs/week6_mvp_checklist.md).

## Prerequisites

- `Git`, `Python 3.13` (from python.org, with launcher), `Node.js >= 20` (required for Playwright + Vite 8), `Docker Desktop` (DevOps + anyone running the full stack).
- NVIDIA GPU is optional. CPU works for dev; GPU only speeds up the CV worker.
- Windows PowerShell is the primary shell below. macOS/Linux notes are inline.

## Local Development Setup

### 1. Clone the Repository

Run in PowerShell, in the folder where you keep your projects:

```powershell
git clone https://github.com/AdelElzayat/project-d.git
cd project-d
```

### 2. Install Dependencies

You only need the parts for your own track, but installing all of them is fine.

AI (detection and tracking): CV environment + PyTorch step below
Analytics: CV environment
Backend - Database - Security/QA: Backend environment
Frontend: Frontend
DevOps: Everything + Docker Desktop
Security/QA: `tests/` (Playwright, browsers later)

#### CV environment (`cv_worker/`)

```powershell
cd cv_worker
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ..
```

#### Backend environment (`backend/`)

```powershell
cd backend
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ..
```

#### Frontend (`frontend/`)

```powershell
cd frontend
npm install
cd ..
```

#### End-to-end tests (`tests/`)

```powershell
cd tests
npm install
npm run install:browser
cd ..
```

`npm run install:browser` downloads only Chromium, which is the browser used
by the smoke test. See `docs/setup.md` for the full setup sequence.

**Notes about virtual environments**

- Each environment is a hidden folder called `.venv`. It is never committed to Git, so everyone creates their own.
- Make sure `(.venv)` appears at the start of your terminal prompt **before** running `pip install`. This confirms you are installing into this project's isolated environment and not your global Python.
- If PowerShell blocks the activation script, run this once in that window and activate again:
```powershell
  Set-ExecutionPolicy -Scope Process Bypass
```
- On Command Prompt use `.venv\Scripts\activate.bat`. On macOS/Linux use `python3.13 -m venv .venv` and `source .venv/bin/activate`.
- To leave an environment, type `deactivate`.
- In VS Code, select the interpreter with `Ctrl+Shift+P`, then `Python: Select Interpreter`, then pick the `.venv` of the folder you are working in.

#### PyTorch + Ultralytics (AI track and CV worker)

PyTorch and Ultralytics are included in `cv_worker\requirements.txt` (CUDA versions). Activate the CV environment and install:

```powershell
cd cv_worker
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

> **Note:** The first time you run the demo or benchmark, Ultralytics downloads `yolov8n.pt` automatically. The model weights are gitignored (`*.pt`), so they will not be committed.

### 2.1 CV Worker Demo (Running YOLO on a Sample Video)

Run the pretrained YOLO model on a sample video:

```powershell
cd cv_worker
.\.venv\Scripts\Activate.ps1
python week1_demo.py
```

Expected output:
```
Finished processing 647 frames.
```

Output video is saved to: `outputs/week1/demo/sample.avi`

> **Note:** If prompted, provide a sample video at `videos/sample.mp4`. The demo automatically downloads `yolov8n.pt` if missing.

### 2.2 CV Worker Benchmark (Record FPS)

Measure the model FPS and record the results:

```powershell
cd cv_worker
.\.venv\Scripts\Activate.ps1
python week1_benchmark.py
```

Expected output (example):
```json
{
  "model": "yolov8n.pt",
  "gpu": "GPU Model",
  "cuda_build": "12.8",
  "python_version": "3.13.15",
  "model_call_fps": n,
  "read_plus_predict_fps": n,
  "average_model_call_ms": n
}
```

Report is saved to: `docs/week1_benchmark.json`

### 3. Environment Variables (do this before running anything)

Copy the committed example and edit locally:

```powershell
Copy-Item .env.example .env
```

Root `.env.example` provides `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST`, `POSTGRES_PORT`, `REDIS_URL`, `DATABASE_URL`, `CREDENTIAL_KEY`, `SECRET_KEY`, `SEED_ADMIN_PASSWORD`, `WORKER_STATUS_CHANNEL`, `MJPEG_PUBLIC_HOST` and `VITE_API_BASE_URL`. Replace the placeholder keys and password with generated values before staging/production use; the API refuses to start outside development with the default `SECRET_KEY`. The committed values use Docker Compose service names (`postgres`, `redis`). For a native backend, change `POSTGRES_HOST` to `localhost`, `REDIS_URL` to `redis://localhost:6379`, and the database host inside `DATABASE_URL` to `localhost`. Keep the service names when running with Docker Compose.

> Do not commit these files. Run `git status` before every commit and make sure no `.env` shows up.

### 4. Start the Development Servers

- **Frontend:** `cd frontend`, then `npm run dev`. Open `http://localhost:5173`.
- **Backend:** `cd backend`, activate `.venv`, then `uvicorn app.main:app --reload --port 8000`. API docs are at `http://localhost:8000/docs` and the health check is at `http://localhost:8000/health`. The backend reads `.env` from the `backend/` folder, so copy the root `.env.example` to `backend/.env` (using the `localhost` hosts above) or export the same variables in your shell.
- **Development stack with Docker Compose:** from the repo root, run `docker compose --profile dev up --build`. Compose reads the root `.env` and starts Postgres, Redis, the backend, the frontend, the CV core, and two demo CV worker containers (`cv-worker-1` and `cv-worker-2`) that loop `cv_worker/videos/sample.mp4` and `sample2.mp4` (both gitignored, so supply them locally); the video folder is mounted read-only into both workers. The production stack (`docker compose --profile production up --build`) starts only the proxy, production frontend/backend, Postgres, and Redis. If the GPU check fails, stop the worker containers and run two native workers instead (`python -m cv_worker.worker ...` with `--device cpu`); the native Redis supervisor remains available with `python -m cv_worker.redis_worker_agent --project-root . --verbose` (set `MJPEG_PUBLIC_HOST=host.docker.internal` when the backend is in Docker). Snapshot images written by the workers are mounted read-only into the backend at `/app/cv_worker/outputs/snapshots` and served through authenticated `GET /events/{event_id}/snapshot`. See `docs/setup.md` and `docs/week6_mvp_runbook.md`.

### 5. Verify Your Setup (what you can check today)

You can confirm your tools work (all verified installed):

```powershell
py --version        # expect Python 3.13.x
node --version      # expect >= 20
# backend (from backend/ with .venv active):
ruff check .; pytest -q
# (pytest-asyncio + pytest-cov are installed, so async tests and coverage work too)
# frontend (from frontend/):
npm run lint
npm run build
npx vitest run
# (zod + socket.io-client are installed for validation + live events)
# e2e (from tests/, after npm run install:browser):
npx playwright test
```

Use `npm run lint` for the frontend check: it type-checks `src/`. Running `npx tsc --noEmit` from `frontend/` uses the solution `tsconfig.json`, which checks no source files.

`npx playwright test` runs the `tests/login-live.smoke.spec.ts` login → live → overview smoke test (1 test). See `docs/setup.md` for the verified results and `docs/week6_mvp_checklist.md` for the items still requiring a live Compose run.

If any of these say `not recognized` or `no such file`, see Troubleshooting below.

### 6. Team README Checkpoint (all tracks)

Every member must follow this README on their own Windows/PowerShell PC and confirm that
setup works before they start their next task.

```powershell
# From the repo root:
py --version        # expect Python 3.13.x
node --version      # expect >= 20

# From backend/ (with .venv active):
ruff check .; pytest -q

# From frontend/:
npm run lint
```

**Confirmation checklist:**
- [ ] I followed the README's PowerShell setup steps for my track.
- [ ] `(.venv)` appears at the start of my prompt before `pip install`.
- [ ] All `Verify Your Setup` commands passed above.
- [ ] I am on a feature branch, not `main`.
- [ ] `git status` shows no `.env`, `.venv/`, `node_modules/`, videos, or `*.pt`.


---

## Project Structure and Owners

| Folder | What it contains | Owner |
|---|---|---|
| `contracts/` | Shared data formats used by everyone | Everyone (changes need approval, see below) |
| `cvcore/detection`, `cvcore/tracking`, `cv_worker/` | YOLO detector, tracker, worker process | Abdelrahman, Baraa |
| `cvcore/analytics`, `cvcore/rules` | Counting, lines, zones, rule engine | Mohammed Shataa |
| `backend/app/api`, `backend/app/services` | REST and WebSocket API | Adel Elzayat |
| `backend/app/db`, `backend/migrations` | Database models and migrations | Omar Attaa |
| `frontend/` | React dashboard | Adel Hagag for all pages **except** `frontend/src/Pages/SystemHealth.tsx`, which is owned by the DevOps track |
| `deploy/`, CI workflows | Docker, Compose, CI | Azzam |
| `tests/` | End-to-end tests, security checks | Mohammed Samir |


> Adel Hagag owns every frontend page except System Health. The DevOps track
> owns `frontend/src/Pages/SystemHealth.tsx` and its CI/Compose integration.

> `contracts/` is empty today (only a `.gitkeep`). The first contract to add is the CV event schema (what `cv_worker` publishes to Redis) plus the backend OpenAPI. Until then, no track should invent field names — propose them in a PR and get producer + consumer approval.

> Every other empty folder only contains a `.gitkeep` placeholder. That file just keeps the empty folder in Git. Delete it when you add real files.

---

## Pre-Task Checklist

Before starting any new task (feature, bug fix, or spike), every member must
check off the items below. Nothing is "done" until these are complete.

### Before You Start

- [ ] **Cut a new branch from the latest `main`.** Never branch off an old
      commit or another teammate's branch.
  ```powershell
  git checkout main
  git pull origin main
  git checkout -b feature/<track>-<short-task-name>
  ```

- [ ] **Confirm your local environment is green.** `.venv` is active, VS Code
      interpreter points at the project `.venv`, and all tools from
      Prerequisites are installed.

- [ ] **Check for new dependencies, packages, or updates.** If
      `requirements.txt` / `package.json` changed since you last ran install,
      re-run the install command (`pip install -r requirements.txt` or
      `npm install`) before starting. New libraries may have breaking changes
      or require new config/environment variables.

- [ ] **Know what you're touching.** Read the ticket/issue, skim the code path
      you'll change, and note which track owns it (see Project Structure).

- [ ] **Check for open PRs or announcements.** Signal in the team chat if
      someone is already working on a related piece.

### Before Your First Commit

- [ ] **Run the relevant tests.** Backend: `ruff check .; pytest -q`.
      Frontend: `npm run lint` and `npx vitest run`. E2E: `npx playwright test`.

- [ ] **No secrets or large files.** `git status` shows only intended source
      files. `.env`, `.venv/`, `node_modules/`, `*.pt`, and videos are gitignored.

- [ ] **Commit message follows the convention.** `feat:`, `fix:`, `test:`, or
      `chore:` with a clear description.

### Before You Push / Merge

- [ ] **PR description is complete.** What you did, how to test it, screenshot or
      video if the UI changed.

- [ ] **Automated checks are green.** CI / GitHub Actions must pass.

- [ ] **Reviewer is assigned and approved.** Review pairs: AI with AI,
      Backend with Database, Frontend with DevOps, Analytics with Security/QA.

---

## Git Workflow

### Rules

- **Never work directly on `main`.** Always use a feature branch.
- **Never commit** `.env` files, `.venv/`, `node_modules/`, videos, or model weight files (`*.pt`). They are listed in `.gitignore`, but check `git status` before you commit.
- Keep branches and pull requests small, and pull from `main` often.
- Changes to `contracts/` need approval from both the person who produces that data and the person who uses it.

### 1. Update `main` and Create a Feature Branch

```powershell
git checkout main
git pull origin main
git checkout -b feature/<track>-<short-task-name>
```

Example: `git checkout -b feature/backend-health-endpoint`

### 2. Make Your Changes

Complete your assigned task and test it locally.

### 3. Commit Your Changes

```powershell
git status
git add .
git commit -m "feat: explain what you completed"
```

Commit message prefixes: `feat:` new feature, `fix:` bug fix, `test:` tests, `chore:` setup or maintenance.
Example: `git commit -m "feat: add health endpoint"`

### 4. Push Your Branch

```powershell
git push -u origin feature/<track>-<short-task-name>
```

### 5. Create a Pull Request

Go to the repo on GitHub, click **Compare & pull request** (or Pull Requests, then New Pull Request).
Base: `main`. Compare: your feature branch.
Add a clear description of what you did and how to test it, then create the PR.
One teammate reviews it, and it is merged once approved and the automatic checks pass.

Review pairs: AI with AI, Backend with Database, Frontend with DevOps, Analytics with Security/QA.

### 6. After Your PR Is Merged

```powershell
git checkout main
git pull origin main
git branch -d feature/<track>-<short-task-name>
```

### If You Get a Merge Conflict

This happens when someone changed the same lines as you. To fix it:

```powershell
git fetch origin
git merge origin/main
```

1. Git lists the conflicted files. Open them in VS Code. The conflict is marked with `<<<<<<<`, `=======` and `>>>>>>>`.
2. Choose which version to keep (VS Code offers buttons: Accept Current, Accept Incoming, Accept Both), or edit the text by hand. Remove all the marker lines.
3. Save, then:
```powershell
   git add <the-fixed-files>
   git commit
   git push
```

If you are not sure which version is right, ask the person who changed the other side. Do not use force push (`git push --force`) on a shared branch.

---

## Troubleshooting

- **`py -3.13` is not recognized:** Python 3.13 is not installed. Install it from python.org and tick "Install launcher for all users" or "Add to PATH".
- **Wrong Python version in the `.venv`:** delete the `.venv` folder and recreate it with `py -3.13 -m venv .venv`.
- **`pip install` fails with a version error:** you are probably on Python 3.14. Use 3.13.
- **Packages installed globally by mistake:** you forgot to activate the environment. Check that `(.venv)` is in your prompt.
- **`npm run dev` cannot find `index.html`:** make sure you are in `frontend/` and that `npm install` completed. The app entry is `frontend/index.html`; do not edit `package.json` by hand.
- **Anything else:** ask in the group chat and include the full error message.

---

## License

No `LICENSE` file yet. Until one is added, all rights are reserved to the repo owner — do not reuse code outside this project.
