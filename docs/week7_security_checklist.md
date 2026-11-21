# Week 7 Security Checklist

Scope: API authentication/authorization, frontend access-control UI, and the
supporting secret/CORS handling for the dashboard. **PASS** means the check was
executed locally or verified directly in the referenced source on this machine.
**GAP** means an open finding was identified and deliberately left unchanged
because it is outside this task. **PENDING** needs a running stack or an owner
decision.

Prerequisite: W7-T4 (admin/viewer role enforcement) is present on `main` as
`7329c27` (`feat(backend): enforce admin/viewer roles and add user, settings,
and event detail APIs`), so this checklist audits delivered behavior rather
than a planned API.

Automated evidence for this pass: Python 3.13 in `backend/.venv`, Node 24.15.0.
`ruff check .` clean; `pytest -q` → 120 passed (`backend/`); `npm run lint`
passed and `npm run test` → 5 passed (`frontend/`).

## 1. Authentication

| Check | Status | Evidence |
|---|---|---|
| Passwords are hashed with Argon2, never stored in plaintext | **PASS** | `PasswordHasher` in `backend/app/api/auth.py`, `backend/app/api/users.py`, and `backend/app/db/seed.py`; hashing verified in `test_auth.py` and `test_credential_security.py` |
| Login is rate limited | **PASS** | `limiter.limit(settings.login_rate_limit)` on `/auth/login` (`backend/app/api/auth.py`); `test_login_is_rate_limited` asserts 401 ×5 then 429 |
| Access and refresh tokens are distinct token types | **PASS** | `_create_token()` sets `type`; `test_refresh_with_access_token`, `test_protected_endpoint_rejects_refresh_token`, and `test_websocket_rejects_refresh_token` |
| Tokens are verified against a user row, not accepted from the claim alone | **PASS** | `get_current_user()` calls `db.get(User, payload["sub"])`; `test_auth_me_user_not_found`; `/ws` uses `_db_user()` in `backend/app/api/websocket.py` |
| Token lifetime is bounded by configuration | **PASS** | `access_token_expire_minutes=30`, `refresh_token_expire_days=7` in `backend/app/config.py`; JWT `exp` set by `_create_token()` |
| Revocation after logout | **GAP** | Open W6-009: `/ws` accepts an access token after logout until expiry. Owner: Adel Elzayat (backend) / Mohammed Samir (security). No code changed here. |
| Signing secret is production-grade | **GAP** | `backend/app/config.py` and `.env.example` ship `SECRET_KEY=dev-insecure-change-me`. Deployment must override it; no code changed here. |

## 2. Authorization and roles

| Check | Status | Evidence |
|---|---|---|
| Resource endpoints reject requests without an access token | **PASS** | `test_protected_endpoint_requires_access_token` covers `/users`, `/retention`, and 13 shared read endpoints → 401 |
| Viewer has read-only access | **PASS** | `test_viewer_can_read_shared_endpoints`: 13 endpoints return 200 for a viewer (`/cameras`, `/zones`, `/lines`, `/settings`, `/events`, `/events/stats`, `/alerts/active`, `/alerts/history`, `/analytics/counts-per-class`, `/analytics/alerts-per-day`, `/aggregates`, `/rules`, `/status`) |
| Viewer is denied admin-only operations | **PASS** | `test_viewer_cannot_use_admin_endpoints`: 12 GET/POST/PUT/DELETE operations → 403 `Insufficient role` (user management, retention, settings writes, camera start/stop, alert acknowledge) |
| Admin can perform admin-only operations | **PASS** | `test_admin_can_use_admin_endpoints`: user list/read/create, retention list, settings upsert/delete all succeed |
| Role is read from the database, not from the token claim | **PASS** | `test_role_is_taken_from_database_not_token_claim`: viewer + admin claim → 403; admin + viewer claim → 200 |
| Role changes apply to already-issued tokens | **PASS** | `test_role_update_changes_permissions_for_existing_token`: promoting/demoting a user flips the same token's access |
| Only `admin` and `viewer` grant access | **PASS** | `test_unrecognized_role_is_denied` (legacy `operator` → 403 on both tiers); `users._validate_role()` rejects other roles on create/update |
| User creation cannot self-assign a role | **PASS** | `POST /users` and `PUT /users/{id}` are `Admin`-only in `backend/app/api/users.py`; covered by the viewer-denial and admin-success tests |
| WebSocket and stream endpoints enforce a valid role | **PASS** | `backend/app/api/websocket.py` and `backend/app/api/stream.py` check `user.role in {"admin", "viewer"}`; `test_websocket_rejects_connection_without_token`, `test_websocket_rejects_invalid_token`, and `test_stream_requires_token` |
| Frontend route guards | **PARTIAL** | `ProtectedRoute` redirect/render behavior is now covered by `frontend/src/components/ProtectedRoute.test.tsx`; `AdminRoute` in `frontend/src/App.tsx` was reviewed but is not directly unit-testable because it is not exported. Recommended: frontend owner exports it or adds an App-level test. |
| CORS allows only the dashboard origins | **PASS (code review)** | `allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"]` in `backend/app/main.py` |

## 3. Secrets and data handling

| Check | Status | Evidence |
|---|---|---|
| Camera credentials are encrypted at rest | **PASS** | `test_camera_credentials_are_encrypted_at_rest`; `backend/app/db/security.py` |
| Credentials are absent from API responses and logs | **PASS** | `test_camera_credentials_are_not_returned_or_logged` |
| Stream URLs mask embedded userinfo | **PASS** | `test_stream_url_credentials_are_masked_without_mutating_storage` |
| Token is not placed in the MJPEG URL | **GAP** | Open W6-010: `frontend/src/Pages/Live.tsx` still uses `/stream/<id>?token=...`; `/stream` accepts that query parameter. Userinfo masking is already fixed. Owners: Mohammed Samir (security), Adel Elzayat (backend), Adel Hagag (frontend). No code changed here. |
| Local secrets stay out of Git | **PASS** | `.gitignore` ignores `.env` and `.env.*` (except `.env.example`); `git ls-files` lists only `.env.example` |
| Seeded credentials are not production credentials | **Fixed in W8** | The fixed `admin1234` seed was replaced with a generated random password; placeholder values are rejected outside development. See the Week 8 resolution section below and `docs/setup.md`. |

## 4. Automated coverage and CI

| Check | Status | Evidence |
|---|---|---|
| API role/permission suite runs locally | **PASS** | `backend/tests/test_role_permissions.py` → 45 passed; full backend suite → 120 passed |
| API role/permission suite runs in CI | **PASS** | `.github/workflows/ci.yml` backend job runs `python -B -m pytest backend -q`; `.github/workflows/backend.yml` runs `pytest` |
| Frontend component testing is configured and runs | **PASS** | `frontend/vitest.config.ts` uses jsdom + `./src/test/setup.ts` (jest-dom matchers + cleanup); `frontend/src/components/ProtectedRoute.test.tsx`; `npm run test` → 5 passed; `.github/workflows/frontend.yml` runs `npm run test` |
| Dependency vulnerability scanning | **GAP** | No `pip-audit`, `npm audit`, or Dependabot configuration in `.github/workflows/` or `.github/`. Recommended: DevOps adds a scheduled scan. No pipeline changed here. |
| Live-stack security checks (TLS, proxy headers, real Postgres/Redis) | **PENDING** | Requires Docker Desktop and deployed configuration; no runtime item is marked PASS without evidence |

## Week 8 resolution (2026-11-21)

The findings listed above were implemented and verified in Week 8:

- Server-side JTI revocation on logout, enforced by REST, refresh and WebSocket
  auth (`backend/app/services/token_revocation.py`).
- MJPEG access uses short-lived camera-scoped stream tokens instead of an
  access JWT in the query string (`backend/app/services/stream_tokens.py`).
- The fixed `admin1234` development seed was replaced with a generated random
  password; placeholder secrets are rejected outside development.
- Scheduled `npm audit` / `pip-audit` workflow and Dependabot were added;
  frontend and E2E npm audits report 0 advisories.
- Live Postgres-backed stack checks for login, stream-token issue, JWT-in-query
  rejection, logout, REST/refresh/WebSocket revocation, two-worker MJPEG frames
  and backup/restore are recorded in `docs/week8_bug_log.md`.

TLS and reverse-proxy header hardening remain deployment-owner items.

## Result

- Automated checks: all PASS as listed above (Week 7 baseline: 120 backend,
  5 frontend tests). Final post-fix counts are in
  `docs/week8_feature_freeze_checklist.md`.
- The findings that required owner action were implemented in Week 8: session
  revocation, stream-token scoping, secret validation, random dev admin seed,
  and scheduled dependency scanning.
- Overall: role/permission enforcement, frontend component testing and the
  Week 8 live-stack security checks are verified. TLS and reverse-proxy header
  hardening remain deployment-owner items.
