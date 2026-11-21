# Week 6 MVP Runbook

Use this runbook to run the MVP locally: Postgres, Redis, backend, and
frontend in Compose, with the CV worker agent running natively on the host.
Compose also starts an idle `cvcore` placeholder container; it does **not**
run `cv_worker/redis_worker_agent.py` or any worker process.

Record the outcome in `docs/week6_mvp_checklist.md` and file any defect in
`docs/week6_bug_log.md`.

## 1. Prerequisites

```powershell
py --version        # 3.13.15 verified here
node --version      # v24.15.0 verified here
docker compose version
```

Install the backend and CV environments and the frontend/test dependencies
as described in `docs/setup.md`. Install the Chromium browser for Playwright
once with `npm run install:browser` from `tests/`.

## 2. Environment

From the repository root:

```powershell
Copy-Item .env.example .env   # skip if .env already exists
```

For Compose keep the service-name hosts from `.env.example`:

```text
POSTGRES_HOST=postgres
REDIS_URL=redis://redis:6379
DATABASE_URL=postgresql+psycopg://admin:admin@postgres:5432/ai
MJPEG_PUBLIC_HOST=host.docker.internal
WORKER_STATUS_CHANNEL=worker:status
```

`MJPEG_PUBLIC_HOST=host.docker.internal` is the address the backend container
uses to reach the natively running worker; `docker-compose.yml` maps
`host.docker.internal` to `host-gateway` for the backend service. The native
agent uses the host-published Redis port instead of the Compose service name.

## 3. Start the Compose services

```powershell
# From the repository root
docker compose up --build -d postgres redis backend frontend
docker compose ps
docker compose logs -f backend
```

The backend command applies migrations with `alembic upgrade head` before
starting uvicorn. Seed the demo data once if the database is fresh:

```powershell
docker compose exec backend python -m app.db.seed
```

Seeded login: username `admin`, with the password set by `SEED_ADMIN_PASSWORD`
or the random value printed by `app.db.seed` (see `docs/setup.md` to reset it
if lost). The seeded `Entrance` camera uses a placeholder
`rtsp://example.local/entrance`; replace it with a reachable source (a local
clip path or RTSP URL) through the Cameras page or API before expecting frames.

## 4. Start the native CV worker agent

In a separate terminal, activate the `cv_worker` environment and run the
agent from the repository root:

```powershell
cd cv_worker
.venv\Scripts\Activate.ps1
cd ..
$env:REDIS_URL = "redis://localhost:6379/0"
$env:MJPEG_PUBLIC_HOST = "host.docker.internal"
$env:WORKER_STATUS_CHANNEL = "worker:status"
python -m cv_worker.redis_worker_agent --project-root . --verbose
```

Leave this terminal open. It consumes `worker:commands`, publishes status to
`worker:status`, and starts one worker process per camera start command.
Use `Ctrl+C` to stop it cleanly.

## 5. Start and check a camera stream

1. Sign in at `http://localhost:5173` with `admin` and the current seeded or
   reset password (see `docs/setup.md`).
2. Open **Live Monitor**, select the camera, and click **Start** (the admin
   role is required). The start request now includes the camera's stored
   `stream_url`.
3. Watch the agent log for the spawned `cv_worker/worker.py` process and the
   MJPEG port it binds.
4. Check worker status from the host:

   ```powershell
   Invoke-RestMethod -Headers @{ Authorization = "Bearer <access-token>" } http://localhost:8000/status
   redis-cli -h 127.0.0.1 -p 6379 get worker:running:<camera-id>
   ```

   Confirm the advertised `mjpeg_url`. With the W6 fix it should use
   `host.docker.internal:<port>`; if it still points at `127.0.0.1:<port>`,
   the backend container cannot consume it directly. Record this against
   W6-003 in the bug log rather than claiming a PASS.

5. Check the proxied MJPEG endpoint through the backend (using the token from
   the login response):

   ```powershell
   Invoke-WebRequest "http://localhost:8000/stream/<camera-id>?token=<access-token>"
   ```

   A working stream returns `200` with
   `Content-Type: multipart/x-mixed-replace; boundary=frame`. In the browser,
   the Live Monitor viewer should show moving frames.

## 6. Dashboard checks

With the worker publishing frames, confirm:

- **Overview:** online worker count, FPS, and last-frame time update; events
  by camera and active alerts render.
- **Live Monitor:** class counts, active tracks, and live events update over
  WebSocket; alerts for the selected camera appear.
- **Events / Alerts:** new detections and alerts are persisted and listed;
  at least one filter works.
- **System Health:** worker cards report online status (owned by the DevOps
  track).
- **Stop:** click **Stop** in Live Monitor; the worker process exits, `/status`
  shows it offline, and the dashboard stays responsive.

## 7. Stop the MVP

```powershell
# Stop the native agent first with Ctrl+C in its terminal
docker compose stop frontend backend
docker compose down          # add -v only if you intentionally want to wipe the database
```

## 8. Automated checks (do not replace the runtime checks)

```powershell
# Backend (backend/ venv active): ruff check .; pytest -q
# CV (cv_worker venv active, repo root): pytest cv_worker -q; pytest cvcore -q
# Frontend (frontend/): npm run lint; npm run build; npx vitest run
# E2E (tests/, after npm run install:browser): npx playwright test
# Compose syntax (repo root): docker compose config --quiet
```

These checks passed during the Week 6 audit; the Compose runtime and stream
checks above were not executed there because the Docker daemon was
unavailable. Docker Desktop was started for the Week 8 final verification:
services, migrations, both workers, MJPEG frames, auth revocation and
backup/restore were exercised live (evidence in `docs/week8_bug_log.md`). UI-
driven checks and clean shutdown still require a browser/owner session.
