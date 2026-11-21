# Week 6 MVP Checklist

Fill this in alongside `docs/week6_mvp_runbook.md`. **PASS** means the check
was actually run on this machine and succeeded. **PENDING** means the check
requires a running Docker daemon, a reachable camera source, or a live
browser session. No runtime item is marked PASS without evidence.

Audit context: automated checks were executed on Python 3.13.15 / Node
24.15.0. The Docker daemon was unavailable in the audit environment, so
`docker compose config --quiet` (syntax) passed but no container was started.

Week 8 update (2026-11-21): Docker Desktop was started and the live dev stack
was exercised. Compose services started, migrations reached
`d3a4b7e9c2f5`, both CV workers connected and streamed ~12 FPS, and
stream-token-authenticated MJPEG returned valid multipart JPEG frames through
the backend for both cameras. `GET /status` showed both workers online with
non-empty FPS/latency metrics, token revocation was enforced on REST, refresh
and WebSocket auth, and a `pg_dump` / destructive restore round trip succeeded
with row counts preserved. Evidence: `docs/week8_bug_log.md` and
`docs/week8_feature_freeze_checklist.md`. The remaining unchecked items below
(UI-rendered frames, UI event/alert filtering, per-camera WebSocket isolation
in the browser, System Health page, clean shutdown, realistic-volume retention)
were not part of that verification and stay PENDING.

## Automated checks — PASS

| Item | Status | Evidence |
|---|---|---|
| Python and Node versions | **PASS** | `py --version` → 3.13.15; `node --version` → v24.15.0 |
| Backend lint + tests | **PASS** | `ruff check .` clean; `pytest -q` → 73 passed (`backend/`) |
| CV worker tests | **PASS** | `pytest -q .` → 62 passed (`cv_worker/`) |
| CV core tests | **PASS** | `pytest -q ..\cvcore` → 102 passed (`cv_worker/.venv`) |
| Worker/Core combined lint + tests | **PASS** | `ruff check ..\contracts . ..\cv_worker` clean; combined `pytest` → 164 passed |
| Database index benchmark | **PASS** | `py scripts/benchmark_db_queries.py --events 50000 --alerts 5000 --output docs/week6_db_index_benchmark.json` → all four query shapes use indexes (see `docs/week6_db_index_benchmark.json`) |
| Tracker-stability evidence | **RECORDED** | `docs/week6_tracker_stability_summary.csv` (annotated tuning clip: 0 switches / 0 fragmentations at `yolov8n.pt`, but recall 1.2% — not sufficient alone; see `docs/week4_tracker_stability.md`) |
| Frontend type check | **PASS** | `npm run lint` (`frontend/`) |
| Frontend production build | **PASS** | `npm run build` (`frontend/`) |
| Frontend unit tests | **PASS** | `npx vitest run` → 3 passed (`frontend/`) |
| Playwright smoke test | **PASS** | `npx playwright test` → 1 passed (`tests/`): login → live → overview, mock API responses |
| Compose configuration syntax | **PASS** | `docker compose config --quiet` → exit code 0 (no daemon needed) |
| Root redirect and login redirect target `/overview` | **PASS** | `frontend/src/App.tsx`, `frontend/src/Pages/Login.tsx`; covered by the passing smoke test |
| Start button forwards the camera's stored `stream_url` | **PASS** | `frontend/src/Services/api.ts`, `frontend/src/Pages/Live.tsx`; type-checked and built |
| Neutral product labels replace task markers | **PASS** | `frontend/src/Layouts/Layout.tsx` contains no task labels |
| Setup guide and Week 6 documents created | **PASS** | `docs/setup.md`, `docs/week6_mvp_runbook.md`, `docs/week6_mvp_checklist.md`, `docs/week6_bug_log.md` |
| README reflects setup doc, Playwright command, native worker, and ownership | **PASS** | `README.md` |
| System Health ownership comment added without inventing a handle | **PASS** | `CODEOWNERS` |
| Backend container can resolve the host worker | **PASS** | `docker-compose.yml` has `extra_hosts: ["host.docker.internal:host-gateway"]` on `backend` |
| Worker env defaults documented | **PASS** | `.env.example` has `MJPEG_PUBLIC_HOST=host.docker.internal` and `WORKER_STATUS_CHANNEL=worker:status` |
| CI runs Playwright with Chromium only | **PASS** | `.github/workflows/ci.yml` `playwright` job; `tests/package.json` `install:browser` |

## Runtime checks — PENDING

Complete each item below on a machine with Docker Desktop running and a
reachable video source. Record command output or a screenshot beside the
item before changing its status.

- [ ] **PENDING — Compose services start:** run
      `docker compose up --build -d postgres redis backend frontend` and
      `docker compose ps`; all four services should be running/healthy.
      See runbook section 3.
- [ ] **PENDING — Database migrations and seed:** backend log shows
      `alembic upgrade head` succeeded; `docker compose exec backend python -m app.db.seed`
      completes; `admin` can sign in with the configured or generated password
      documented in `docs/setup.md`. See runbook section 3.
- [ ] **PENDING — Native worker agent connects:** the agent logs
      `worker:commands` / `worker:status` activity and Redis ping succeeds
      against `redis://localhost:6379/0`. See runbook section 4.
- [ ] **PENDING — Camera start command reaches the worker:** clicking
      **Start** in Live Monitor spawns `cv_worker/worker.py` with a real
      source; the worker does not fail on a placeholder RTSP URL. See
      runbook section 5 and W6-007 in the bug log.
- [ ] **PENDING — MJPEG stream is host-reachable:** `GET /status` shows a
      `mjpeg_url` the backend container can resolve (not a loopback address
      inside the container), and `GET /stream/<camera-id>?token=...` returns
      200 with `multipart/x-mixed-replace`. Expected host after the W6-003 fix is
      `host.docker.internal:<port>`. See runbook section 5.
- [ ] **PENDING — Live viewer shows frames:** the Live Monitor image renders
      moving frames and the viewer does not fall back to the retry prompt.
- [ ] **PENDING — Overview metrics update:** online worker count, FPS, last
      frame, events, and alerts are non-empty after frames are processed.
- [ ] **PENDING — Events and alerts persist:** detections appear in Events
      and Alerts, survive a page reload, and a filter narrows the list.
- [ ] **PENDING — WebSocket updates:** live tracks/counts arrive without a
      refresh and are isolated per camera.
- [ ] **PENDING — System Health reflects the worker:** the DevOps-owned page
      reports the native worker as online.
- [ ] **PENDING — Clean shutdown:** **Stop** ends the worker process, `/status`
      reports offline, and backend/frontend remain responsive; then
      `docker compose down` completes without errors.
- [ ] **PENDING — Volume/index behavior:** verify event indexes and retention
      with a realistic-volume dataset; see W6-009 in the bug log.

## Result

- Audit date: Week 6; live-stack addendum: Week 8 (2026-11-21)
- Automated evidence: as listed above (all PASS)
- Compose runtime: **PARTIALLY VERIFIED** — original Week 6 audit had no
  daemon; Week 8 later ran the live stack and verified services, migrations,
  both workers, MJPEG frames, status metrics, security revocation and backup/
  restore (see the Week 8 update above).
- Overall MVP verdict: **PENDING** only for the remaining UI/runtime items
  explicitly listed above; those require a browser session and owner sign-off.
- Owners for remaining work: see `docs/week6_bug_log.md` and
  `docs/week8_feature_freeze_checklist.md`.
