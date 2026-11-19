# Week 4 Shared Report Notes

Every team member should record short notes here for their report chapter each week.

## AI / CV Worker Track
- Analytics engine implemented in `cvcore/analytics/engine.py` with line crossing, zone entry/exit, dwell time
- 35 deterministic tests in `cvcore/analytics/test_engine.py` all pass
- ByteTrack tracker fixes applied (match_thresh regression)
- Redis worker agent implements start/stop/restart/status commands
- Worker currently does not pass zones/timestamps to analytics (Task 1 pending)
- Worker does not publish event messages to Redis (Task 1 pending)

## Backend / Database Track
- Event SQLAlchemy model, repositories, and migrations exist
- `/events` POST ingestion and GET list routes registered in `main.py`
- WebSocket validates EVENT-type ServerMessage
- Retention config table migration added (`e7f8a9b0c1d2`)
- Fixed retention model/table naming mismatch
- 20 backend tests pass

## Frontend Track
- Events page rewritten with real API fetching, filters, live counters, WebSocket
- `fetchEvents` added to `api.ts` with filter support
- Light/dark mode toggle added to Layout
- Zone editor already saves zones and lines through API
- Light/dark mode CSS added to `index.css`

## DevOps / QA Track
- Benchmark script logs FPS, latency, CPU, GPU, memory to CSV
- CI pipeline runs cvcore + cv_worker tests
- Integration checklist created
- Bug log maintained
- Checkpoint decision: CONDITIONAL PASS