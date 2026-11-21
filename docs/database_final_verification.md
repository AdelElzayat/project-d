# Database Final Verification, Backup/Restore, and Report Exports

## Scope and evidence

- Date: 2026-11-21
- Code state: commit `29ee26e` (`feat(backend): add multi-worker controls, camera filters, and freeze record`)
- Owner: Omar Attaa (database track, per `README.md`); report chapter Backend/Database in `docs/report_notes_template.md`.
- Method: a deterministic two-camera dataset is created in an isolated in-memory SQLite database through the committed SQLAlchemy models, then exercised with the real backend repository functions and retention service in `scripts/verify_database_report.py`. No application code, migration, or API contract was changed.
- Environment at the time of this record: the Docker daemon was unavailable. `docker compose config --quiet` returned exit code 0 (syntax only), but no container was started. Backup and restore commands below were therefore documented, not executed.
- Later update (2026-11-21, Week 8): Docker Desktop was started and the documented backup/restore procedure was executed successfully against the running dev database. `pg_dump -Fc` produced a readable archive (83 TOC entries); a destructive drop/recreate/`pg_restore` succeeded; Alembic reported `d3a4b7e9c2f5 (head)`; post-restore counts were 42 events, 1 camera, 1 zone; and `GET /health` returned `ok`. See `docs/week8_bug_log.md`.

## Multi-camera data verification

The schema carries `camera_id` on `cameras`, `zones`, `lines`, `events`, `alerts`, `snapshot_paths`, and `minute_aggregates`. The frozen API contract and worker commands are camera-addressed (`docs/backend_feature_freeze.md`).

Verification dataset: `cam-entrance` and `cam-yard`, one zone, one line and one alert per camera, nine events in total (five on `cam-entrance`, four on `cam-yard`), with timestamps on 2026-10-01, 2026-11-20 and 2026-11-21.

Checks executed against the real backend query functions:

- `event_stats()` returns 9 events overall and `by_camera = {"cam-entrance": 5, "cam-yard": 4}`; per-camera totals and `by_type` match the seeded rows and sum to the overall result.
- `list_events_filtered(camera_id=...)` returns exactly the events of the requested camera.
- `counts_per_class()` and `counts_per_zone()` results equal the aggregate of their per-camera results.
- `counts_over_time(bucket="hour")` totals partition across the two cameras.
- `zone_entry_exit_analytics()`, `dwell_time_analytics()` and `alerts_per_day()` return only the requested camera's zone or day; neither camera's result contains the other camera's zone.

| camera_id | events | alerts | zones | lines | Isolation check |
|---|---:|---:|---:|---:|---|
| cam-entrance | 5 | 1 | 1 | 1 | PASS |
| cam-yard | 4 | 1 | 1 | 1 | PASS |

Verdict: **PASS** for stored-data isolation and camera-scoped aggregation. The API-level filters and batch worker controls are covered separately by `backend/tests/test_multi_worker_api.py` (`test_camera_filters_apply_to_camera_scoped_lists`, batch start/stop and status filtering), which was re-run here. Live worker, MJPEG and WebSocket checks were added later in Week 8; see `docs/week8_bug_log.md`. UI checks remain PENDING in `docs/week6_mvp_checklist.md`.

## Backup and restore

### What is persisted

- PostgreSQL uses the named volume `postgres_data` mounted at `/var/lib/postgresql` (`docker-compose.yml`). `docker compose down -v` deletes that volume: see the warning in `docs/week6_mvp_runbook.md`.
- The backend applies `alembic upgrade head` on every container start (dev and production commands in `docker-compose.yml`), so a restored database does not need manual DDL.
- Snapshot JPEGs live on the host under `cv_worker/outputs/snapshots` and are mounted read-only into the backend. They are **not** part of a `pg_dump`; back that directory up separately with the CV/DevOps owner.

### Logical backup (safe while the app is running)

Run from the repository root in PowerShell:

```powershell
New-Item -ItemType Directory -Force backups
docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f /tmp/project-d.dump'
docker compose cp postgres:/tmp/project-d.dump backups/project-d-2026-11-21.dump
docker compose exec postgres rm /tmp/project-d.dump
```

Verify the dump is readable:

```powershell
docker compose cp backups/project-d-2026-11-21.dump postgres:/tmp/project-d.dump
docker compose exec postgres pg_restore -l /tmp/project-d.dump | Select-Object -First 20
docker compose exec postgres rm /tmp/project-d.dump
```

The container already has `POSTGRES_USER` and `POSTGRES_DB` from the root `.env`; no host-side secret values are needed in the command.

### Restore (destructive)

Stop writers first, then replace the database from the dump:

```powershell
docker compose --profile dev stop backend cvcore
docker compose cp backups/project-d-2026-11-21.dump postgres:/tmp/project-d.dump
docker compose exec postgres sh -c 'dropdb -U "$POSTGRES_USER" --if-exists "$POSTGRES_DB"'
docker compose exec postgres sh -c 'createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
docker compose exec postgres sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner /tmp/project-d.dump'
docker compose exec backend alembic current
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.db.seed
docker compose exec postgres rm /tmp/project-d.dump
docker compose --profile dev up -d backend cvcore
```

For the production profile, stop and restart `backend-prod` and `proxy` instead of `backend` and `cvcore`; run the Alembic and seed commands against `backend-prod`.

Confirm restored rows:

```powershell
docker compose exec postgres psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select 'cameras' as entity, count(*) from cameras union all select 'zones', count(*) from zones union all select 'events', count(*) from events union all select 'alerts', count(*) from alerts union all select 'snapshot_paths', count(*) from snapshot_paths order by entity"
```

Safety rules: confirm the target environment before `dropdb`; keep dumps outside the repository (they contain password hashes and encrypted camera credentials); do not commit a dump or a `backups/` directory. Reconcile the restored schema with `alembic current` before reopening writers.

## Retention verification

Policy in force: `retention_default_max_days = 30` (`backend/app/config.py`), plus enabled per-type rows in `retention_config`; here `dwell_ended` is set to 1 day. Cleanup is exposed to admins through `POST /retention/cleanup` and to operators through `python -m app.services.retention --snapshot-root <path> [--now <iso>]`; both require a snapshot root because event metadata may reference snapshot files. There is no periodic scheduler (W6-006 in `docs/week6_bug_log.md`), and retention has no camera dimension by design (`docs/backend_feature_freeze.md`).

With reference time 2026-11-21T12:00Z, the dataset had nine events, two `snapshot_paths` rows and six snapshot files. `ev-entrance-expired` (2026-10-01) exceeds the 30-day default; `ev-yard-expired` (2026-11-20T08:00Z) is kept by the default rule but exceeds the one-day `dwell_ended` override. Cleanup also removes snapshot files only when they resolve under the configured snapshot root.

| check | before | after | expected after | result |
|---|---:|---:|---:|---|
| events_cam-entrance | 5 | 4 | 4 | PASS |
| events_cam-yard | 4 | 3 | 3 | PASS |
| events_total | 9 | 7 | 7 | PASS |
| snapshot_paths | 2 | 1 | 1 | PASS |
| snapshot_files | 6 | 3 | 3 | PASS |
| events_deleted | 0 | 2 | 2 | PASS |
| snapshots_deleted | 0 | 1 | 1 | PASS |
| files_deleted | 0 | 3 | 3 | PASS |

Verdict: **PASS** for the default cutoff, the per-type override, cross-camera deletion and snapshot-root containment. This is service-level verification on SQLite; the live Postgres API call remains a runtime item.

## Report result tables

| File | Rows | Contents |
|---|---:|---|
| `docs/database_result_cameras.csv` | 2 | Per-camera event, alert, zone and line counts. |
| `docs/database_result_events.csv` | 9 | Exported event rows used by the verification. |
| `docs/database_result_analytics.csv` | 65 | `events_total`, `events_by_type`, `counts_per_class`, `counts_per_zone`, `counts_per_hour`, zone entry/exit, dwell and `alerts_per_day`, for `all` and each camera. |
| `docs/database_result_retention.csv` | 8 | Retention before/after counts, expected values and status. |

Regenerate all four files from the repository root with:

```powershell
backend\.venv\Scripts\python.exe scripts\verify_database_report.py
```

The script exits non-zero if any check fails, so the exported tables are the verified result set. The rows come from the deterministic synthetic dataset above, not from a production database; label them as verification fixtures in the report and do not present them as operational or held-out results.

## Verification performed

- `py scripts/verify_database_report.py` → `multi-camera verification: PASS (9 events, 2 cameras)`, `retention verification: PASS ({'events_deleted': 2, 'snapshots_deleted': 1, 'files_deleted': 3})`.
- `backend\.venv\Scripts\python.exe scripts\verify_database_report.py --output-dir <temp directory>` → same PASS results with the backend environment.
- `backend\.venv\Scripts\ruff.exe check scripts\verify_database_report.py` → all checks passed.
- From `backend/`, `.venv\Scripts\python.exe -m pytest -q` → `137 passed`; targeted `test_multi_worker_api.py`, `test_retention_cleanup_api.py` and `test_analytics_queries_and_retention.py` → `13 passed`.
- `docker compose config --quiet` → exit code 0; no container was started.

## Limitations

- At the original verification time the Docker daemon was unavailable: backup/restore commands and live Postgres retention execution were not run. The backup/restore commands were executed successfully in the later Week 8 live-stack pass.
- Week 8 verified live worker startup, MJPEG frames status metrics and auth revocation; UI-driven frames, per-camera WebSocket isolation in the browser, clean stop and realistic-volume retention remain PENDING in `docs/week6_mvp_checklist.md`.
- Snapshot-file backup is out of scope for a database dump and remains with the CV/DevOps owners.
