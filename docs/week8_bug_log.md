# Week 8 Bug Log

Findings from the Week 8 feature-freeze QA pass. Severity follows
`docs/first_integration_demo_runbook.md`: Critical blocks the demo or exposes
data, Major breaks a core feature, Minor is bounded, Info is follow-up work.
"Open" means the item was recorded with an owner and deliberately left unchanged
because fixing it is outside this task.

| ID | Severity | Status | Component | Description | Reproduction | Root cause | Owner | Related task |
|---|---|---|---|---|---|---|---|---|
| W8-001 | Major | Open | Frontend dependencies | `npm audit` reports high-severity advisories for `vite` 8.3.0–8.3.2 (launch-editor command execution on Windows, cross-origin script execution, and `server.fs.allow` bypass). | `npm audit --audit-level=high` in `frontend/`; three `vite` advisories are listed with `fixAvailable: true`. | `frontend/package.json` declares `vite: ^8.3.2`, inside the affected range. | Azzam (DevOps), Adel Hagag (frontend) | W8 QA |
| W8-002 | Major | Open | Frontend dependencies | `npm audit` reports a high-severity `zod` advisory: memory exhaustion while validating oversized constrained collections. | `npm audit --audit-level=high` in `frontend/`; GHSA-mrhx-c7xc-m3w5, affected range `<4.6.6`. | `frontend/package.json` declares `zod: ^4.6.5`; the installed version is below the patched release. | Adel Hagag (frontend) | W8 QA |
| W8-003 | Major | Open | Frontend dependencies | `npm audit` reports high-severity transitive `undici` advisories (TLS validation bypass, cache poisoning/cross-user disclosure, and denial of service). | `npm audit --audit-level=high` in `frontend/`; `npm ls undici` shows `undici@8.11.2` via `jsdom@30.1.2`, inside the affected range `8.0.0–8.12.1`. | `jsdom` pulls an affected `undici` version; no patched range is currently resolved by the lockfile. | Azzam (DevOps), Adel Hagag (frontend) | W8 QA |
| W8-004 | Major | Open | Backend WebSocket | Carried forward from W6-009: `/ws` accepts an access token after logout until expiry because it checks user existence but not session revocation. | Log out, then connect to `ws://localhost:8000/ws?token=<old-token>` while the user row still exists. | `websocket_gateway()` decodes the JWT and looks up the user, but does not check a session row. | Adel Elzayat (backend), Mohammed Samir (security) | W6 audit / W8 QA |
| W8-005 | Major | Open | API / Frontend security | Carried forward from W6-010: the access JWT is still placed in the MJPEG URL query string where proxies and logs can capture it. | Open Live Monitor and inspect the `<img>` request built by `buildMjpegUrl()` in `frontend/src/Pages/Live.tsx`: `/stream/<id>?token=<jwt>`. | The stream endpoint only accepts the JWT as a query parameter, so the viewer cannot send an `Authorization` header on an image request. | Mohammed Samir (security), Adel Elzayat (backend), Adel Hagag (frontend) | W6 audit / W8 QA |
| W8-006 | Major | Open | Deployment configuration | Placeholder `SECRET_KEY` and `SEED_ADMIN_PASSWORD` values ship in `.env.example`; the seeded `admin` / `admin1234` account is documented for local use. | Inspect `.env.example` and `docs/setup.md`; the API refuses to start outside development with the default `SECRET_KEY`, but staging/production must still override both values. | Deployment must supply generated secrets and rotate the seeded password; no runtime override is present in the repository. | Azzam (DevOps) | W7 checklist / W8 QA |
| W8-007 | Info | Open | CI | No scheduled dependency vulnerability scanning exists in `.github/workflows/` or `.github/`; the `npm audit` checks in this pass had to be run manually. | Inspect `.github/workflows/`: backend, cv, frontend, playwright, and compose jobs only run lint/test/build/config checks. | No `pip-audit`, `npm audit`, or Dependabot job was configured. | Azzam (DevOps) | W7 checklist / W8 QA |

## Notes

- W8-001 to W8-003 are new findings from this feature-freeze pass. Fixing them
  requires dependency upgrades, which are outside the requested task.
- W8-004 to W8-007 are carried forward from `docs/week6_bug_log.md` and
  `docs/week7_security_checklist.md`. They were re-confirmed by source/config
  review; no live-stack reproduction was attempted because no Compose stack was
  running.
- The Playwright suite in `tests/` uses mocked API responses, so it verifies
  UI wiring and navigation only. It does not exercise a real backend, worker,
  or MJPEG stream; those runtime checks remain PENDING.
- Do not change an Open item to Fixed without reproduction evidence and owner
  sign-off.
