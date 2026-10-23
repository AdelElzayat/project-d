# Applying the Week 4 tracker-stability patch

This is an additive overlay for the repository root. It creates new files only; it does not replace `worker.py`, `bytetrack.py`, existing tests, or any other tracked project file.

1. Extract this archive directly into the root of `E:\Team Projects\project-d`.
2. Run the two new test files:

   ```powershell
   .\cv_worker\.venv\Scripts\python.exe -m pytest .\cv_worker\test_tracking_metrics.py .\cv_worker\test_redis_worker_agent.py -v
   ```

3. Follow `docs/week4_tracker_stability.md` to install/configure CVAT, export MOT annotations, run the baseline and tuning sweep, then start the Redis agent.

Before committing, run `git status --short`, review all copied files, then commit them on `feature/baraa-w4-tracker-stability`. This workspace cannot access the local project repository or the shared-drive sample videos, so the integration with the existing `worker.py` CLI and the real video evaluation must be confirmed on that machine.
