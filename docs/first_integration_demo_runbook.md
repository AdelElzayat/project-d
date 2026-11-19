# First Integration Demo Runbook

This runbook leads a short video-based walkthrough across the CV worker,
analytics engine, Redis, backend storage/API/WebSocket, and React Events page.
Use it with `docs/first_integration_demo_checklist.md` and the shared
`docs/report_notes_template.md`.

## Before the session

1. Pick a short clip with known objects and a visible line/zone transition.
   Record the clip, expected event(s), camera ID, and demo commit.
2. Confirm Docker Compose services are healthy, or start equivalent local
   services. Check `/health`, Redis, and PostgreSQL.
3. Sign into the dashboard and select the demo camera. Open the Events page
   with the intended filters cleared. Keep backend and worker logs visible.
4. Verify the zone definitions and the worker's zone/timestamp/event wiring.
   If those W4-T1 interfaces are absent, label the session a component
   walkthrough or dry run; do not describe it as a successful end-to-end demo.
5. Open the bug log and assign one person to capture findings while another
   leads the demo. Use the checklist to record configuration and outcome.

## Demo sequence

1. **Show readiness:** identify the commit, clip, camera, zones, and expected
   events. Confirm backend and frontend are reachable.
2. **Start the worker:** run the documented worker command or start command
   through the Redis worker agent. Confirm the camera worker reports started
   and the selected source is open.
3. **Show tracking:** point out the track messages and stable camera/track IDs
   in worker/Redis logs or the live view.
4. **Show analytics:** when the object crosses the line or enters/exits a zone,
   confirm the expected typed event is emitted. State the expected direction,
   cooldown, or dwell threshold before interpreting the result.
5. **Show transport and persistence:** confirm Redis carries the event, backend
   validates it, and the database stores it. Query `GET /events` (or the
   matching event detail) to confirm fields and timestamp.
6. **Show live UI:** confirm the event arrives over WebSocket and appears in the
   Events page; exercise one relevant filter and the live counter.
7. **Show isolation and deduplication:** if time allows, check a repeated event
   ID and another camera's subscription/filter behavior.
8. **Stop cleanly:** stop the worker, confirm its stopped status, and make sure
   the dashboard and backend remain responsive.

## Bug capture during the run

For each issue, record a unique ID, date/time, reporter, severity, component,
commit, camera/zone/track IDs, exact reproduction steps, expected result,
actual result, logs or screenshot path, owner, and status. Put the entry in
`docs/week4_bug_log.md` while that remains the active log. Use severity:

- **Critical:** demo path blocked, data corruption/loss, or unsafe cross-camera
  exposure.
- **Major:** core feature incorrect or unreliable, with a workaround only if
  one is demonstrated and documented.
- **Minor:** limited defect with no material effect on the demo outcome.
- **Info:** improvement or follow-up that does not block the demonstrated path.

Do not silently patch during the run. Preserve the failing input and logs,
assign an owner, and continue only if the remaining flow can be evaluated
without masking the defect.

## Checkpoint decision

Record a **PASS** only when the agreed demo path completes from video through
analytics, Redis transport, backend persistence, and live dashboard; required
contract/health checks succeed; results match expectations; and no open
critical/major defect blocks the agreed scope.

Record **CONDITIONAL PASS** when the core path is demonstrated with a bounded,
documented limitation or workaround, every open critical/major issue has an
owner and due checkpoint, and stakeholders accept that limitation. A missing
worker zone/timestamp/event path is not a full end-to-end pass.

Record **FAIL** when the core flow cannot be completed or verified, events are
lost/invalid/duplicated in a way that invalidates results, camera data is
misrouted, or an unresolved critical issue blocks safe continuation.

For any decision, capture the evidence, open bugs, accepted limitations, owner
and due date for each action, and the person making the decision in the shared
weekly report notes. A conditional pass expires at the next agreed checkpoint
unless its follow-up is reviewed.
