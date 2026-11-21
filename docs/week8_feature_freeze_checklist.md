# Week 8 Feature-Freeze QA Checklist

## Scope and prerequisite timing

- Date: 2026-11-21
- Owner: Mohammed Samir (Security/QA, per `README.md`).
- Same-week prerequisite: W8-T6 was required on `main` by mid-week before this
  task could integrate or start. At integration time `main` carried the
  dual-feed live-view UI freeze (`6d0baa8`) and its exact Camera locator fix
  (`de95278`), on top of the camera-addressed backend/API contract (`29ee26e`)
  and its database verification (`0a6c11d`). The prerequisite was satisfied, so
  the end-to-end flows below exercise the frozen UI against the frozen contract.
- The audit phase changed only the end-to-end test and QA evidence/docs. The
  subsequent implementation phase (explicitly authorised by the user) applied
  the fixes listed in `docs/week8_bug_log.md`. Verification results below were
  re-run after those fixes.
- Freeze scope: verification only. Behavior or contract changes still require
  the owning track's review plus QA as defined in `README.md`.

## Checklist

| Check | Status | Evidence |
|---|---|---|
| Playwright browser installation | **PASS** | `npm run install:browser` in `tests/` completed; Chromium was already present locally and is the only browser in `tests/playwright.config.ts`. |
| E2E login flow | **PASS** | `tests/feature-freeze.e2e.spec.ts` submits the admin login against the mocked `/auth/login` response and asserts the redirect to `/overview`; no real seeded password is assumed. |
| E2E live view flow | **PASS** | Same spec opens Live Monitor, asserts the heading and camera selector, selects a second camera, and asserts both feed cards (Entrance, Loading Dock) render in `.live-feed-grid`. |
| E2E alert flow | **PASS** | Same spec opens Alerts, asserts the active alert title and the Acknowledge action are rendered from the mocked `/alerts/active` response. |
| E2E events flow | **PASS** | Same spec opens Events and asserts the mocked event ID and type appear in the event log table. |
| Full Playwright suite | **PASS** | `npx playwright test` in `tests/` → 5 passed (4 new feature-freeze tests plus the existing smoke test), re-run after the stream-token and logout changes. |
| Backend feature-freeze gate | **PASS** | `python -m ruff check .` clean; `python -m pytest -q` → 147 passed (`backend/`), including 10 new security regression tests. |
| Frontend feature-freeze gate | **PASS** | `npm run lint` clean; `npm run test` → 7 test files / 23 tests passed (`frontend/`); `npx vite build` succeeds. |
| API auth/role and credential security suites | **PASS** | Included in the backend suite: role enforcement, token handling, rate limiting, credential-at-rest checks, plus logout revocation for REST/WS/refresh and stream-token scoping. |
| E2E dependency audit | **PASS** | `npm audit --audit-level=high --json` in `tests/` → 0 advisories. |
| Frontend dependency audit | **PASS** | `npm audit --audit-level=high --json` in `frontend/` → 0 advisories after upgrading `vite`, `zod`, and `jsdom`/`undici` (W8-001 to W8-003). |
| Scheduled dependency scanning | **PASS** | `.github/workflows/dependency-scan.yml` (daily npm/pip audits) and `.github/dependabot.yml` (weekly updates) added for W8-007. |
| Local secrets stay out of Git | **PASS** | No `.env`, `.venv/`, `node_modules/`, videos, or `*.pt` were added or modified. |
| Live-stack security checks (real Postgres/Redis, auth revocation) | **PASS** | Docker Desktop was started; `docker compose --profile dev` stack ran with PostgreSQL at Alembic head. Login, stream-token issue, JWT-in-query rejection, logout, REST/refresh revocation, and WebSocket handshake rejection after logout were all verified live. CV worker image build fixed (W8-009). |
| Real two-worker MJPEG frame delivery | **PASS** | Both CV worker images built and started; `GET /status` reported `camera_1` and `camera_2` online at ~12 FPS. Stream-token-authenticated `/stream/<camera>` returned 200 with valid multipart JPEG frames for both cameras; a camera-1 token was rejected (403) on camera 2. |
| Database backup and restore | **PASS** | `pg_dump -Fc` produced a readable dump (83 TOC entries); destructive restore into the dev database succeeded, Alembic reported head, row counts matched, and API health remained OK. |
| Previously reported open security findings | **FIXED** | W6-009 (token revocation on `/ws`), W6-010 (JWT in the MJPEG query string), placeholder `SECRET_KEY`, seeded admin password, and missing scheduled dependency scanning are all fixed with evidence in `docs/week8_bug_log.md`. |

## Result

- All four requested end-to-end flows pass locally against the frozen UI with
  mocked API responses, and still pass after the authentication/stream changes.
- Backend (147 tests), frontend (23 tests), analytics freeze gate (65 tests),
  CV core suites, dependency audits, and the Playwright suite are green.
- All seven original Week 8 findings and two live-verification defects are
  fixed; see `docs/week8_bug_log.md` for the changes and evidence.
- Remaining data gaps are outside application scope: held-out clips are not
  annotated and MOTA is uncomputed because TrackEval is unavailable.
