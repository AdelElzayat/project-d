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
- No application code was changed here. Only the end-to-end test and the QA
  evidence/bug records under `docs/` were added.
- Freeze scope: verification only. Behavior or contract changes still require
  the owning track's review plus QA as defined in `README.md`.

## Checklist

| Check | Status | Evidence |
|---|---|---|
| Playwright browser installation | **PASS** | `npm run install:browser` in `tests/` completed; Chromium was already present locally and is the only browser in `tests/playwright.config.ts`. |
| E2E login flow | **PASS** | `tests/feature-freeze.e2e.spec.ts` fills the seeded admin credentials and asserts the redirect to `/overview`. |
| E2E live view flow | **PASS** | Same spec opens Live Monitor, asserts the heading and camera selector, selects a second camera, and asserts both feed cards (Entrance, Loading Dock) render in `.live-feed-grid`. |
| E2E alert flow | **PASS** | Same spec opens Alerts, asserts the active alert title and the Acknowledge action are rendered from the mocked `/alerts/active` response. |
| E2E events flow | **PASS** | Same spec opens Events and asserts the mocked event ID and type appear in the event log table. |
| Full Playwright suite | **PASS** | `npx playwright test` in `tests/` → 5 passed (4 new feature-freeze tests plus the existing smoke test). |
| Backend feature-freeze gate | **PASS** | `python -m ruff check .` clean; `python -m pytest -q` → 137 passed (`backend/`). |
| Frontend feature-freeze gate | **PASS** | `npm run lint` clean; `npm run test` → 7 test files / 23 tests passed (`frontend/`). |
| API auth/role and credential security suites | **PASS** | Included in the 137 backend tests: role enforcement, token handling, rate limiting, and credential-at-rest checks. |
| E2E dependency audit | **PASS** | `npm audit --audit-level=high --json` in `tests/` → 0 advisories. |
| Frontend dependency audit | **GAP** | `npm audit --audit-level=high --json` in `frontend/` → 3 high advisories (`vite`, `zod`, transitive `undici`). Recorded as W8-001 to W8-003; no dependency was upgraded here. |
| Local secrets stay out of Git | **PASS** | `git status --short` showed only the intended test/doc files; no `.env`, `.venv/`, `node_modules/`, videos, or `*.pt` were added or modified. |
| Live-stack security checks (TLS, proxy headers, real Postgres/Redis, real two-worker MJPEG) | **PENDING** | Requires a running Docker Compose stack; no container was started in this environment, so no runtime item is marked PASS without evidence. |
| Previously reported open security findings | **GAP** | W6-009 (token revocation on `/ws`), W6-010 (JWT in the MJPEG query string), placeholder `SECRET_KEY`, seeded admin password, and missing scheduled dependency scanning remain open in `docs/week8_bug_log.md`. |

## Result

- All four requested end-to-end flows pass locally against the frozen UI with
  mocked API responses; no live worker or backend was required.
- The backend and frontend feature-freeze verification gates remain green.
- Three new high-severity dependency advisories and the carried-forward
  findings are recorded in `docs/week8_bug_log.md` with owners. None were
  modified in this task.
- Runtime/deployment security hardening stays PENDING until a live stack is
  available.
