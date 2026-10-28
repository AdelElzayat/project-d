# Line Crossing, Zone Transitions, and Dwell-Time Task

## Task from the image

The Analytics task is to implement:

1. Line-crossing detection, deduplicated per track ID with a grace window.
2. Zone entry and exit transitions.
3. Dwell-time measurement.
4. Emission of shared `Event` objects through the existing analytics engine
   function.
5. A working implementation in time for worker integration by mid-week.

## Ownership and scope

The core implementation belongs in `cvcore/analytics/`, which is the Analytics
area identified by the repository README and Week 4 task plan. The worker that
will consume the implementation is `cv_worker/worker.py`. Shared input and
output models belong in `contracts/`; backend zone storage and event message
validation are in `backend/`.

This is primarily a CV-core analytics task, not a frontend task. It should not
require new dependencies: the CV environment already installs Shapely, the
shared contracts, and `cvcore` from `cv_worker/requirements.txt`.

## Prerequisites and current status

| Prerequisite | Current status | What remains |
|---|---|---|
| Python/CV development environment | The README specifies Python 3.13 and the Analytics track uses the `cv_worker/` environment. Dependencies are listed in `cv_worker/requirements.txt`. | Create/activate that environment and install its requirements on the developer machine. |
| Tracked observations with stable IDs | `AnalyticsEngine.process()` receives `Track` objects with `track_id`, `camera_id`, `class_id`, confidence, and bbox. The worker already passes each frame's tracks to this function. | Preserve identity isolation by using `(camera_id, track_id)` in all rule state. |
| Point on a track for geometry calculations | `cvcore/tracking/trajectory.py` provides `bbox_reference_point()`, defaulting to the bottom-center of a bounding box. Existing analytics uses that point for movement. | Use the same reference point consistently for both line and polygon tests. |
| Shared line, zone, and event data models | `contracts/zone_events.py` defines `LineGeometry`, `PolygonGeometry`, `ZoneConfig`, `Event`, and event/rule enums, including `LINE_CROSSED`, `ENTERED_ZONE`, `EXITED_ZONE`, `DWELL_STARTED`, and `DWELL_ENDED`. | Validate that only supported rule types/geometries are enabled by the analytics engine. |
| Per-frame analytics entry point | `AnalyticsEngine.process()` is called in the worker; it now accepts optional zone configs and a frame timestamp and returns events alongside existing counts and movement. | Worker zone loading and event transport are intentionally outside this core-only deliverable. |
| Zone definitions | The backend has zone storage and GET endpoints; `ZoneConfig` describes the shared shape. | The worker currently does not load or receive backend zone configurations. Decide how the first integration supplies them (for example, explicit configuration or a backend fetch). |
| Event consumer contract | Backend `ServerMessage` validates `event` messages against the shared `Event` contract; an event database model also exists. | Confirm the worker-to-backend event transport and ingestion path. The current worker publisher sends `tracks` messages, not analytics events. |
| Analytics tests | `cvcore/analytics/test_engine.py` covers counts, movement, line crossings, zone transitions, dwell timing, reset, and isolation. | Worker/video integration remains a follow-up because this deliverable is core-only. |

## Existing behavior and gaps

### Already in place

- `cvcore/analytics/engine.py` is a stateful per-session engine, uses the
  bottom-center bbox reference point, and already separates identical track
  IDs from different cameras.
- `contracts/zone_events.py` has typed line/polygon geometry, zone
  configuration, the generic `Event` envelope, and event types for the
  requested behavior.
- Backend zone endpoints and storage exist, and backend WebSocket message
  validation recognizes event messages.
- `cv_worker/worker.py` creates one analytics engine and invokes it once per
  frame.
- Shapely is already a dependency of the CV core and worker environment.

### Missing or incomplete for this task

- The worker does not fetch or otherwise pass zones to the engine.
- The worker publishes tracking messages before analytics runs. Its
  `RedisPublisher` builds only `type: "tracks"` messages; no worker event
  publishing path is wired.
- The worker does not yet pass `FrameResult.timestamp` to analytics.
- Tracks absent from a frame are not accompanied by an explicit lost-track
  event in the current worker flow. Analytics retains rule state during
  absences, counts elapsed frame time between observations, and emits exits
  only after an outside observation.

## Agreed semantics

The following choices were confirmed before implementation:

- **Line direction:** `in` is negative-to-positive signed side and `out` is
  positive-to-negative, measured against the ordered line endpoints; `both`
  emits either transition. A crossing must intersect the finite line segment.
- **Grace window:** `ZoneConfig.cooldown_ms` overrides the default of 5000 ms.
  A repeat for the same camera/zone/track is suppressed until the grace period
  since the last emitted crossing has elapsed. Separate cameras, zones, and
  tracks have independent windows.
- **Polygon boundary:** Boundary points count as inside.
- **Dwell:** `DWELL_STARTED` is emitted on the first observed inside frame at or
  after the configured `DWELL_TIME` threshold. `DWELL_ENDED` is emitted on a
  later observed exit only if that threshold event was emitted. Both events
  report observed elapsed seconds in metadata.
- **Missing tracks:** State is retained; absence alone does not create an exit.
  Dwell duration includes elapsed frame time between observations with the same
  track identity. A confirmed track-loss policy is not part of this core API.
- **Time:** Pass the frame/video timestamp in seconds for repeatable grace and
  dwell calculations. If omitted, the engine uses monotonic time; do not switch
  clock source during a session. Event envelope timestamps remain UTC emission
  times because frame timestamps are video-relative.
- **Initial scope:** Implement and validate the analytics core only. Worker
  zone loading, timestamp forwarding, Redis event publishing, and backend
  persistence integration remain follow-up work.

## Implementation and validation steps

1. Extend `AnalyticsResult` with a backwards-compatible typed `Event` list.
2. Add per-camera/zone/track state for line side, crossing cooldown, polygon
   membership, dwell start, and threshold reached.
3. Extend the existing `AnalyticsEngine.process()` API with optional zones and
   frame timestamp while preserving calls that pass only tracks.
4. Validate configured rule support explicitly; disabled zones are ignored and
   unsupported enabled rule types raise an error rather than silently doing
   nothing.
5. Add deterministic unit tests for directions, finite-segment crossing,
   cooldown, zone transitions, boundary inclusion, dwell threshold and exit,
   reset, timestamp order, and camera isolation.
6. Run analytics and contract tests plus lint/type checks. Worker/backend event
   delivery is not claimed by this core-only milestone.

## Suggested deliverable checklist

- [x] Rule semantics and grace-window behavior agreed and documented.
- [x] `AnalyticsResult` can return contract-validated `Event` objects.
- [x] Line crossing, polygon transitions, and dwell state are implemented in
  `AnalyticsEngine`.
- [x] Rule state is isolated by camera/zone/track and cleared on reset.
- [x] Deterministic analytics and existing contract tests pass (35 tests).
- [ ] Worker receives zones and frame time through a defined interface.
- [x] Worker/backend event delivery is explicitly scoped out of this core-only
  milestone.
- [x] Focused tests and Ruff checks pass.
- [ ] Worker integration and short-video verification remain for the follow-up
  integration milestone.
