# Week 4 Bug Log

| ID | Date | Found By | Severity | Description | Status | Related Task |
|----|------|----------|----------|-------------|--------|--------------|
| W4-001 | Audit | Auditor | Critical | Worker does not pass zones or timestamps to analytics engine; line crossing/zone/dwell events never computed from video | Open | Task 1 |
| W4-002 | Audit | Auditor | Critical | Worker RedisPublisher only sends `tracks` messages, not `event` messages; no event transport to backend | Open | Task 1 |
| W4-003 | Audit | Auditor | Critical | Backend `/events` routes not registered in `main.py`; no event ingestion or list API available | Fixed | Task 4 |
| W4-004 | Audit | Auditor | Critical | Events page is static mock with hardcoded rows; no API integration, no filters, no live counters | Fixed | Task 6 |
| W4-005 | Audit | Auditor | Major | Retention model table name (`retention_config`) does not match migration table (`retention_contig`) | Fixed | Task 5 |
| W4-006 | Audit | Auditor | Major | No migration exists for `retention_config` table | Fixed | Task 5 |
| W4-007 | Audit | Auditor | Minor | CVAT instance URL and account not recorded in clip manifest | Fixed | Task 2 |
| W4-008 | Audit | Auditor | Minor | No `fetchEvents` function in frontend API service | Fixed | Task 6 |
| W4-009 | Audit | Auditor | Minor | No light/dark mode support in frontend | Fixed | Task 6 |
| W4-010 | Audit | Auditor | Information | Video does not loop in worker; no retry on unavailable source; no FPS logging | Open | Task 1 |