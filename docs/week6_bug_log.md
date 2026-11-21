# Week 6 Bug Log

Triaged findings from the Week 6 MVP/audit. Severity follows
`docs/first_integration_demo_runbook.md`: Critical blocks the demo or exposes
data, Major breaks a core feature, Minor is bounded, Info is follow-up work.
"Fixed in W6 remediation" means the change is in this wave; external items
remain **Open** with an owner even where configuration was staged.

| ID | Severity | Status | Component | Description | Reproduction | Root cause | Owner | Related task |
|---|---|---|---|---|---|---|---|---|
| W6-001 | Major | Fixed in W6 remediation | Backend / Redis | Worker status channel is unconsumed: the agent publishes start/stop/heartbeat status to `worker:status`, but nothing in the backend subscribes to it. | Subscribe with `redis-cli subscribe worker:status`, then start/stop a camera from Live Monitor; before the fix, messages appeared on the channel but `GET /status` only changed via heartbeat/registry keys. | Backend lifespan only started the event/alert Redis subscriber; no consumer was wired for the status channel. | Adel Elzayat (backend), Azzam (DevOps) | Task 4 / W6 audit |
| W6-002 | Major | Fixed in W6 remediation | Backend API | Aggregate ingest endpoint was unauthenticated: `POST /aggregates` accepted writes with no JWT. | Before the fix, `curl -X POST http://localhost:8000/aggregates -H 'Content-Type: application/json' -d '{"camera_id":"cam-01","metric_name":"events","bucket_start":"2026-11-20T00:00:00Z","value":1}'` succeeded without a token. | Route declared only `SessionDep`, unlike the authenticated camera/event routes. | Adel Elzayat (backend) | Task 4 / W6 audit |
| W6-003 | Critical | Fixed in W6 remediation | Worker / Compose / Backend proxy | Loopback MJPEG URL: the native agent advertised `http://127.0.0.1:<port>/stream.mjpg` (from its bind host); the backend container proxied that URL to itself and returned 502. | Start a camera with the backend in Compose, then `GET /status` and `GET /stream/<camera-id>?token=...`; the advertised URL was loopback inside the backend container. | `_mjpeg_url()` used `mjpeg_host` for both binding and the advertised URL. The W6 wave added `MJPEG_PUBLIC_HOST` support in the worker/agent plus `extra_hosts: host.docker.internal:host-gateway` on the backend. | Abdelrahman / Baraa (CV), Azzam (DevOps) | Task 1 / Task 7 / W6 audit |
| W6-004 | Major | Fixed in W6 remediation | CV worker agent | Snapshot configuration was not forwarded: `options.snapshots` / `options.snapshot_dir` from a start command never reached `worker.py`, so event snapshots were never produced in the MVP path. | Before the fix, a start command with `options: {"snapshots": true}` spawned `worker.py` without `--snapshots` / `--snapshot-dir` flags. | `RedisWorkerAgent._build_command()` forwarded only quality, queue, class, and tracker options. | Abdelrahman / Baraa (CV) | Task 1 / Task 5 / W6 audit |
| W6-005 | Major | Fixed in W6 remediation | Backend persistence | `snapshot_path` is not persisted: the worker puts it in event metadata, but `persist_message()` calls `persist_event()` without a `snapshot_path`, so `snapshot_paths` rows are not created. | Publish an event whose metadata contains `snapshot_path`, then `GET /events`; the event has metadata but `/snapshot_paths` data is absent. | `persist_event()` only creates `SnapshotPath` when its separate `snapshot_path` argument is passed; the Redis ingestion path never supplies it. Fixed by extracting `metadata.snapshot_path` in `persist_message()`; covered by `backend/tests/test_snapshot_persistence.py`. | Omar Attaa (database), Adel Elzayat (backend) | Task 5 / W6 audit |
| W6-006 | Major | Fixed in W6 remediation | Backend retention | Retention had no API trigger: cleanup was exposed only as a CLI/service call, so expired events and files could not be purged from the running app. | Before the fix, no HTTP route invoked cleanup; only `python -m app.services.retention ...` worked. | No endpoint exposed the retention service. Fixed with authenticated `POST /retention/cleanup` (uses `settings.snapshot_root`; 400 when unset) and a required `--snapshot-root` CLI flag; `_delete_files()` now rejects a `None` root. A periodic scheduler is still a future enhancement. | Omar Attaa (database), Azzam (DevOps) | Task 5 / W6 audit |
| W6-007 | Major | Fixed in W6 remediation | Backend / QA | No realistic-volume index test: retention and snapshot/event indexes were added, but tests use small fixtures only, so query plans at production-like volume were unproven. | Inspect `backend/tests/test_analytics_queries_and_retention.py`; row counts are tiny and no EXPLAIN/large dataset check exists. | Index work was validated structurally, not under load. Fixed by `scripts/benchmark_db_queries.py` (50k events / 5k alerts in an isolated temp SQLite DB); `docs/week6_db_index_benchmark.json` records query plans showing all four analytics query shapes use indexes. PostgreSQL timing under the real migration remains a runtime-check item. | Mohammed Samir (QA), Omar Attaa (database) | Task 5 / W6 audit |
| W6-008 | Major | Fixed in W6 remediation | Frontend live view | Start button omitted `source`: `startCamera()` posted `{}`, so cameras whose source is stored only on the camera record failed with `source is required to start a camera`. | Select a camera with a `stream_url` but no client-side source and click Start before this fix; backend returned 400. | `startCamera(cameraId)` never sent the selected camera's `stream_url`. | Adel Hagag (frontend) | Task 6 / W6 audit |
| W6-009 | Major | Open (partial fix in W6 remediation) | Backend WebSocket | WS JWT is not fully DB-bound: `/ws` now verifies the JWT `sub` resolves to a user row, but it still does not check session revocation, so a token remains usable after logout until expiry. | Log out (or delete the session row), then connect to `ws://localhost:8000/ws?token=<old-token>`; the connection is still accepted while the user exists. | `websocket_gateway()` uses `_decode_token()` plus a user-existence lookup, not a session lookup. | Adel Elzayat (backend), Mohammed Samir (security) | Task 4 / W6 audit |
| W6-010 | Major | Open (partial fix in W6 remediation) | API / Frontend security | `stream_url` credential leak: camera records returned the full stream URL (which can embed credentials); the Live viewer also places the access JWT in the query string (`/stream/<id>?token=...`) where proxies/logs can capture it. | Before the fix, `GET /cameras` showed full URLs with userinfo; open DevTools Network on Live Monitor and inspect the MJPEG request URL to see the token query parameter. | Userinfo in camera serialization was masked in this wave; the token query parameter is still the only stream auth transport. | Mohammed Samir (security), Adel Elzayat (backend), Adel Hagag (frontend) | Task 4 / Task 6 / W6 audit |
| W6-011 | Info | Fixed in W6 remediation | Docs / QA | No Week 6 MVP checklist existed, so runtime acceptance had no explicit PASS/PENDING evidence trail. | No `docs/week6_mvp_checklist.md` was present before this wave. | Checklist was never created for Week 6. | Adel Hagag (frontend/docs) | W6 audit |
| W6-012 | Major | Open | Annotation / Analytics | Annotation still blocked: evaluation clips and CVAT credentials/instance details are missing, so ground-truth counts cannot be completed or validated. | Follow `docs/week5_evaluation_annotation.md`; the referenced clips and CVAT project are not present/accessible. | External assets and CVAT access were never provisioned. | Mohammed Shataa (analytics), Mohammed Samir (QA) | Task 2 / Task 5 / W6 audit |

## Notes

- W6-001 through W6-008 and W6-011 were fixed in this W6 wave (status
  subscriber, auth on aggregates, public MJPEG host, snapshot option
  forwarding, snapshot-path persistence, retention cleanup endpoint, index
  benchmark, start-button source, and MVP checklist). Their runtime
  verification is still recorded as PENDING in `docs/week6_mvp_checklist.md`
  where a live worker/Docker daemon is required.
- W6-009 and W6-010 have partial fixes in the same parallel track (DB user
  check and stream URL userinfo masking). They stay Open until session
  revocation is enforced on `/ws` and the JWT query parameter is removed from
  the MJPEG URL.
- W6-008 and W6-011 were verified by the frontend lint/build/unit tests and
  the passing Playwright smoke test; neither covers a live worker.
- Keep this log updated with reproduction evidence and owner sign-off before
  changing any Open item to Fixed.

## Week 8 update (2026-11-21)

- W6-009 and W6-010 are now resolved: logout revokes access tokens for REST,
  refresh and `/ws`, and MJPEG uses short-lived camera-scoped stream tokens.
  Evidence: `docs/week8_bug_log.md`.
- The live worker/Docker runtime evidence missing in Week 6 was collected in
  Week 8 for services, migrations, both workers, MJPEG frames, status metrics
  and backup/restore. UI-driven checks and clean shutdown remain open in
  `docs/week6_mvp_checklist.md`.
