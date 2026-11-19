# First Integration Demo Checklist

Use this checklist for the first end-to-end demonstration of video tracking,
analytics events, backend persistence, and dashboard updates. Record the build
commit, operators, test clip, camera ID, and outcome in the demo notes before
starting.

## Scope and readiness

- [ ] Confirm the demo commit is shared by the CV, backend, and frontend owners.
- [ ] Confirm Python 3.13, Node.js 20+, Docker Compose, and required packages are
  available as described in `README.md`.
- [ ] Copy `.env.example` to `.env`; use local hostnames for native processes or
  Compose service hostnames inside containers. Do not commit `.env`.
- [ ] Confirm the demo clip is present and approved, and record its path,
  duration, expected objects, and expected line/zone events.
- [ ] Choose a camera ID and ensure a matching camera exists in the backend.
- [ ] Create or select a line-crossing zone and polygon zones; record the IDs,
  geometry, rule type, direction, dwell threshold, and cooldown.
- [ ] Confirm who supplies zone configuration to the worker. The current
  backend zone API and CV `ZoneConfig` exist, but the worker zone-loading
  interface is an explicit integration prerequisite.
- [ ] Confirm the worker passes each frame timestamp and configured zones to
  `AnalyticsEngine.process()` and forwards resulting events to Redis using the
  backend subscriber's `camera:stream` channel and the shared Event envelope.
- [ ] Confirm the backend Redis subscriber persists valid event messages and
  broadcasts them; `/events` POST remains available for direct API checks.
- [ ] Confirm frontend API base URL, login credentials, camera selection, and
  WebSocket connection are ready.
- [ ] Check backend health (`/health`), Redis, PostgreSQL, and frontend health.
- [ ] Review `docs/week4_bug_log.md`; assign owners to all open critical/major
  bugs and decide which are blockers for this demo.

## Component and contract checks

- [ ] Worker opens the selected clip and emits tracking messages for the
  expected camera ID.
- [ ] Analytics receives stable track IDs, zone configuration, and monotonic
  frame timestamps; line direction, polygon boundary, cooldown, and dwell
  semantics match `docs/week4_line_zone_dwell_task.md`.
- [ ] At least one representative line crossing and one zone/dwell transition
  produce a valid `Event` contract message with unique event ID, camera ID,
  timestamp, event type, zone/rule IDs, and track data where available.
- [ ] Redis subscriber accepts the event, rejects malformed messages without
  taking down the stream, persists a valid event once, and broadcasts it.
- [ ] Verify the persisted record through `GET /events` and `GET /events/{id}`;
  verify event type, camera, zone, track, timestamp, and metadata.
- [ ] Verify the dashboard receives the live event and shows it in the event
  list; verify camera/type/time filters and live counters.
- [ ] Confirm a repeated event ID does not create a duplicate database row.
- [ ] Confirm a second camera's messages do not leak into a camera-filtered
  WebSocket subscription or dashboard view.

## Operational checks

- [ ] Observe worker, backend, Redis, and browser logs throughout the run.
- [ ] Record worker FPS/latency if available; note clip looping, source retry,
  and shutdown behavior separately if not implemented.
- [ ] Stop the worker cleanly and confirm the backend/frontend remain usable.
- [ ] Re-run the same clip or a short segment if needed to reproduce a finding;
  record whether IDs/timestamps make comparisons deterministic.
- [ ] Add every defect to `docs/week4_bug_log.md` (or the active demo bug log)
  with a unique ID, severity, reproduction steps, expected/actual behavior,
  evidence, owner, status, and related task.
- [ ] Capture the final outcome, evidence links/paths, unresolved risks, and
  checkpoint decision in the weekly report notes.

## Result

- Demo date/time:
- Commit:
- Operators:
- Clip and camera ID:
- Zones and expected events:
- Events persisted / shown live:
- Bugs filed:
- Decision: PASS / CONDITIONAL PASS / FAIL
- Rationale and follow-up owners:
