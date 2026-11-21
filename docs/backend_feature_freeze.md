# Backend Multi-Worker Support and Feature Freeze

## Scope and prerequisite

- Date: 2026-11-21
- Owner: Adel Elzayat (backend)
- Prerequisite: W8-T1 was delivered on `main` as `105e3de`
  (`feat(cv-worker): add detection evaluation and second-worker regression
  coverage`) before this integration. It confirms that the Redis supervisor
  runs one worker process per camera with separate registry entries, status
  messages, and MJPEG ports. No CV worker change was required here.
- Freeze applies to the backend API feature set in `backend/app/api/`, its
  request/response contracts, and the camera-scoped repository filters in
  `backend/app/repositories/`.

## Multi-worker control

| Endpoint | Behavior |
|---|---|
| `POST /cameras/{camera_id}/start` | Starts one camera worker; persists camera settings are the option baseline. |
| `POST /cameras/{camera_id}/stop` | Stops one camera worker. |
| `POST /workers/start` | Accepts `cameras` (1-100 items), each with `camera_id`, optional `source`, `options`, and `restart`; publishes one start command per camera and returns `results`. |
| `POST /workers/stop` | Accepts `camera_ids` (1-100 items); publishes one stop command per camera and returns `results`. |

All four endpoints are admin-only. The batch endpoints reuse the single-camera
command builder, so stream URL resolution, persisted worker options, and
validation behave identically. The Redis agent remains the single owner of
process lifecycle; the backend only publishes commands.

## Per-camera status and filters

- `GET /status` accepts an optional `camera_id` and returns worker telemetry,
  counts, aggregate FPS, and last-frame time for that camera only. Without the
  filter the existing all-camera response is unchanged.
- Every camera-scoped collection endpoint accepts `camera_id`:
  `/cameras`, `/zones`, `/lines`, `/events`, `/events/stats`,
  `/events/trajectories/history`, `/analytics/*`, `/alerts/active`,
  `/alerts/history`, `/aggregates`, `/rules`, and `/status`.
- `/stream/{camera_id}` and the WebSocket camera subscription remain
  camera-addressed by path or message. User, settings, retention, health, and
  auth endpoints have no camera dimension and were left unchanged.

## Freeze

- Backend API features are frozen at this integration.
- Verification gate: from `backend/` with the backend environment active,
  `python -m ruff check .` reported clean and `python -m pytest -q` reported
  `137 passed`. The new coverage is in
  `backend/tests/test_multi_worker_api.py`.
- Change control: behavior or contract changes require review by the backend
  owner and QA as defined in `README.md`. Security fixes, bug fixes, and
  deployment configuration remain permitted under that review.
