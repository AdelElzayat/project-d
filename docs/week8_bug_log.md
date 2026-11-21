# Week 8 Bug Log

Findings from the Week 8 feature-freeze QA pass. Severity follows
`docs/first_integration_demo_runbook.md`: Critical blocks the demo or exposes
data, Major breaks a core feature, Minor is bounded, Info is follow-up work.

All seven original findings were subsequently fixed in the same week after the
user authorised implementation. Two additional defects were found while running
the live Compose stack and were fixed as well. Status values:

- **Fixed** — code/config change made and verified with the evidence in the
  "Fix evidence" section below.
- **Open** — deliberately left unchanged.

| ID | Severity | Status | Component | Description | Reproduction | Root cause | Owner | Related task |
|---|---|---|---|---|---|---|---|---|
| W8-001 | Major | Fixed | Frontend dependencies | `npm audit` reported high-severity advisories for `vite` 8.3.0–8.3.2 (launch-editor command execution on Windows, cross-origin script execution, and `server.fs.allow` bypass). | `npm audit --audit-level=high` in `frontend/`. | `frontend/package.json` declared `vite: ^8.3.2`, inside the affected range. | Azzam (DevOps), Adel Hagag (frontend) | W8 QA |
| W8-002 | Major | Fixed | Frontend dependencies | `npm audit` reported a high-severity `zod` advisory: memory exhaustion while validating oversized constrained collections. | `npm audit --audit-level=high` in `frontend/`; GHSA-mrhx-c7xc-m3w5, affected range `<4.6.6`. | `frontend/package.json` declared `zod: ^4.6.5`. | Adel Hagag (frontend) | W8 QA |
| W8-003 | Major | Fixed | Frontend dependencies | `npm audit` reported high-severity transitive `undici` advisories (TLS validation bypass, cache poisoning/cross-user disclosure, and denial of service). | `npm audit --audit-level=high` in `frontend/`; `undici@8.11.2` via `jsdom@30.1.2`. | `jsdom` pulled an affected `undici` version. | Azzam (DevOps), Adel Hagag (frontend) | W8 QA |
| W8-004 | Major | Fixed | Backend WebSocket / API auth | `/ws` accepted an access token after logout until expiry because it checked user existence but not session revocation. | Log out, then connect to `ws://localhost:8000/ws?token=<old-token>`. | `websocket_gateway()` decoded the JWT and looked up the user, but did not check revocation. | Adel Elzayat (backend), Mohammed Samir (security) | W6 audit / W8 QA |
| W8-005 | Major | Fixed | API / Frontend security | The access JWT was placed in the MJPEG URL query string where proxies and logs can capture it. | Open Live Monitor and inspect `<img>` request built by `buildMjpegUrl()` in `frontend/src/Pages/Live.tsx`: `/stream/<id>?token=<jwt>`. | The stream endpoint accepted the full-privilege JWT as a query parameter. | Mohammed Samir (security), Adel Elzayat (backend), Adel Hagag (frontend) | W6 audit / W8 QA |
| W8-006 | Major | Fixed | Deployment configuration | Placeholder `SECRET_KEY` and `SEED_ADMIN_PASSWORD` values shipped in `.env.example`, and the seeded `admin` / `admin1234` account was documented for local use. | Inspect `.env.example` and `docs/setup.md`. | No staging secret validation; fixed development admin password. | Azzam (DevOps) | W7 checklist / W8 QA |
| W8-007 | Info | Fixed | CI | No scheduled dependency vulnerability scanning existed in `.github/`. | Inspect `.github/workflows/`. | No `pip-audit`, `npm audit`, or Dependabot job was configured. | Azzam (DevOps) | W7 checklist / W8 QA |
| W8-008 | Critical | Fixed | Backend migration | `b1c9d4e7f3a2` created `ix_alerts_day` on `date(triggered_at)`; PostgreSQL rejects this because `date(timestamptz)` is not IMMUTABLE, so a fresh stack could not start. | Start a clean Compose stack: Alembic failed with `functions in index expression must be marked IMMUTABLE`. | Expression index used a non-immutable function on a `timestamptz` column. | Adel Elzayat (backend) | W8 live verification |
| W8-009 | Critical | Fixed | CV worker image | `cv_worker/Dockerfile` installed requirements from `/app`, so the editable paths `../contracts` / `../cvcore` resolved to `/contracts` and the image build failed. | `docker compose --profile dev build cv-worker-1`. | pip ran from the wrong working directory; the backend image already uses `cd /app/backend`. | Azzam (DevOps) | W8 live verification |

## Fixes applied

- **W8-001/002/003** — `frontend/package.json` and `frontend/package-lock.json`:
  `vite` ^8.3.2 → ^8.3.8, `zod` ^4.6.5 → ^4.6.7,
  `jsdom` ^30.1.2 → ^30.1.3 (resolves `undici` to 8.13.1).
- **W8-004** — added `backend/app/services/token_revocation.py` (per-JTI and
  per-user cutoff state), `jti` on access tokens, `POST /auth/logout`, and
  revocation checks in `get_current_user`, the refresh path, and
  `app/api/websocket.py`. The frontend calls logout before clearing local tokens.
- **W8-005** — added `backend/app/services/stream_tokens.py` and
  `GET /stream/{camera_id}/token`. Query-string `token` now accepts only the
  short-lived camera-scoped stream token; the full access JWT is accepted only
  through the `Authorization` header. `Live.tsx` fetches and refreshes stream
  tokens; `logout()` clears the stream-token cache.
- **W8-006** — `backend/app/config.py` and `backend/app/db/seed.py` reject
  placeholder secrets in staging as well as production; development seeds a
  random admin password printed once instead of `admin1234`. `.env.example`
  and `docker-compose.yml` no longer hardcode the default admin password.
- **W8-007** — added `.github/workflows/dependency-scan.yml` (daily npm audit
  for frontend/tests and pip-audit for backend/cv_worker, plus manual dispatch)
  and `.github/dependabot.yml` (weekly updates for npm, pip, and GitHub Actions).
- **W8-008** — `b1c9d4e7f3a2` now creates a plain btree index on `triggered_at`;
  the `alerts_per_day` repository comment was corrected.
- **W8-009** — `cv_worker/Dockerfile` now runs
  `cd /app/cv_worker && pip install -r requirements.txt`, matching the backend
  image.

## Fix evidence

- `npm audit --audit-level=high --json` in `frontend/` → `"vulnerabilities": {}`,
  totals 0 across all severities.
- Backend regression tests: `pytest -q tests/test_security_fixes.py
  tests/test_week6_api.py` → 21 passed; full backend `pytest -q` → 147 passed.
- Live Compose stack (PostgreSQL 18, `alembic current` = `d3a4b7e9c2f5` head):
  - `GET /health` → 200
  - login with rotated admin password → 200
  - `GET /stream/camera_1/token` → 200 (`token_type=stream`, `expires_in=300`)
  - access JWT in `?token=` → 401 with the stream-token guidance message
  - access JWT in `Authorization` → 404 (auth passed, no stream registered)
  - `POST /auth/logout` → 204
  - `GET /auth/me` with the revoked token → 401 `Token has been revoked`
  - `POST /auth/refresh` with the sibling refresh token → 401 `Token has been revoked`
  - WebSocket `/ws?token=<jwt>` connected before logout; after logout the same
    token was rejected with HTTP 403 during the upgrade handshake
  - Two CV workers (`camera_1`, `camera_2`) built, started, and reported online
    in `GET /status` at ~12 FPS each
  - `GET /stream/<camera>?token=<stream-token>` → 200 with
    `multipart/x-mixed-replace; boundary=frame`, `--frame` boundaries and JPEG
    frame magic confirmed in the payload for both cameras
  - A `camera_1` stream token used against `camera_2` → 403 `Stream token is
    scoped to another camera`
  - Logical backup (`pg_dump -Fc`), dump listing (`pg_restore -l`, 83 TOC
    entries), destructive restore, `alembic current` = head, and post-restore
    row counts (42 events, 1 camera, 1 zone) all succeeded; API health stayed OK
- `npm run lint`, `npm run test` (23 passed), `npx vite build`, and
  `npx playwright test` (5 passed) all pass after the frontend changes.
- `docker compose --profile dev build cv-worker-1` completes after W8-009.

## Notes

- The dependency upgrades refresh transitive build tooling in the lockfile
  (rolldown, oxc, jsdom's `dom-selector`); lint, tests, and build were re-run
  with no compatibility failure.
- Token revocation is process-local. A multi-replica backend would need a shared
  store (Redis is already in the stack) for logout to be global across replicas.
  The shipped deployment runs a single backend replica.
- The Playwright suite uses mocked API responses, so it verifies UI wiring and
  navigation only; live API, WebSocket, and MJPEG checks are recorded above.
- MOTA remains uncomputed (TrackEval unavailable) and the held-out clips
  `video 2.mp4` / `video 3.mp4` remain `planned_not_annotated`; these are data
  gaps, not application defects.
