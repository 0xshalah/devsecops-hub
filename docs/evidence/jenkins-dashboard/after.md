# After State: Full Jenkins Build Experience Inside DevSecOps Hub

## Summary

Every stage of a Jenkins CI build now runs and renders inside the DevSecOps Hub dashboard (`http://localhost:3000`) without opening Jenkins (`localhost:8080`), embedding an iframe, or requiring a separate Jenkins login.

## Architecture Implemented

1. **Tenant-scoped persistence (`migrations/20261209100000_ci-builds.sql`)**:
   - `ci_builds`, `ci_build_log_chunks`, and `ci_build_artifacts` all carry `workspace_id` with row-level security policies and `scan_runs.ci_build_id` linkage.
   - All three tables are registered in [`docs/compliance/data-inventory.md`](../../compliance/data-inventory.md) and covered by `migrations/rollback/20261209100000_ci-builds.down.sql`.
2. **Server-side Jenkins Build Client & DB-Leased Monitor (`backend/app/services/jenkins_builds.py`, `jenkins_monitor.py`)**:
   - Polls queue items, build status, `wfapi/describe` stages, progressive console text (`start=<offset>`), and artifact metadata using only encrypted connector credentials behind the SSRF guard.
   - Rebases Jenkins `executable.url` strictly onto `connector.base_url` after validating the `/job/.../<build_number>/` path, preventing SSRF false positives when Jenkins's public JCasC root URL (`http://localhost:8080/`) differs from its internal Docker hostname (`http://jenkins:8080`) while still blocking non-build paths and traversal.
   - Redacts bearer tokens, basic auth headers, inline secrets, `dsh_mcp_`/`dsh_sa_` tokens, and connector secrets before database persistence and again on read.
   - Uses DB leases (`lease_owner`, `lease_until`) to prevent duplicate polling across workers and resumes active builds cleanly on backend restart.
3. **Authenticated REST + Streaming SSE + Streaming BFF (`backend/app/routes/ci_builds.py`, `frontend/src/app/api/backend/[...path]/route.ts`)**:
   - 7 workspace-scoped routes under `/api/v1/ci/builds` returning `404` on cross-workspace access and never returning `build_url`, `queue_url`, crumbs, or credentials.
   - True non-buffered streaming through the Next.js BFF proxy for both `text/event-stream` (`Last-Event-ID` forwarded) and artifact downloads (with size cap and path-traversal rejection).
   - Human dashboard routes remain unaffected when `MCP_ENABLED=false`, while MCP tokens are rejected with `403`.
4. **Live Triage UI (`frontend/src/app/dashboard/builds/page.tsx`, `builds/[id]/page.tsx`, `src/components/builds/`)**:
   - Paginated `/dashboard/builds` list with service, status, result, branch, date range, and text filters.
   - Live `/dashboard/builds/[id]` view with local-ticking elapsed timer reconciled against server `started_at`, real Jenkins stage timeline (with explicit warning if `wfapi/describe` is unavailable), dark searchable/copyable/downloadable console log with auto-follow, streaming artifact table, linked `ScanRun` cards, Stop confirmation dialog, audit trail, and automatic SSE-to-polling fallback on disconnect.
   - Complete EN and ID translations (`1,907` keys, `0` blocking issues, zero em dashes in Indonesian copy).

## Live Browser-Only Proof Log (`dsh-b6-proof`)

Executed against a clean isolated Docker Compose stack (`COMPOSE_PROJECT_NAME=dsh-b6-proof`, `JENKINS_PORT=8089`, zero InsForge cloud dependency). The headless Chrome browser only ever navigated to `http://127.0.0.1:3000`:

1. Bootstrapped owner account directly through Next.js BFF (`POST /api/backend/api/v1/auth/setup` -> `201`), verified auto-seeded `Local Demo Jenkins` target (`GET /api/backend/api/v1/ci/targets` -> `count=1`), and created service `devsecops-hub`.
2. Triggered Build #1 (`devsecops-hub-verify`) through `POST /api/backend/api/v1/ci/trigger` (`202`), captured live SSE frames (`snapshot`, `stage`, `log`, `status`, `artifact`, `done`) in [`sse-events.txt`](./sse-events.txt), and confirmed terminal `SUCCESS` across 5 real Jenkins stages and 3 archived artifacts.
3. Downloaded the console log (`console-live.txt`) and confirmed live server-side redaction stripped the synthetic bearer token into `Authorization: [REDACTED]`.
4. Downloaded `pytest.xml` (`226` bytes) through `/api/backend/api/v1/ci/builds/{id}/artifacts/{artifact_id}` and verified its SHA-256 (`03c94a89c317b9c098a786888386006a4d55f022ff4719ca4800a62c29598db9`) matched Jenkins byte-for-byte (`artifact-download.sha256`).
5. Ingested Build #1's archived `semgrep.sarif` via `/api/backend/api/v1/ingest/sarif` with `external_run_id="1"` (`HTTP 200`), hard-reloaded `/dashboard/builds/{id}` in Chrome, and verified status, stages, console, and artifacts remained persisted (`build-detail-success.png`).
6. Triggered Build #2 using the pre-seeded real `devsecops-hub-ci` pipeline, captured live `RUNNING` state (`#1`, `Live SSE`, 4 real stages including `Declarative: Checkout SCM`, `Checkout`, `Docker: info`, and active `Backend: install`, plus real console output) in `build-detail-running.png`.
7. Stopped Build #2 via `POST /api/backend/api/v1/ci/builds/{id}/stop` (`HTTP 200`), confirmed Jenkins transitioned it to `ABORTED` and wrote `ci.build_stopped` to audit logs (`stop-build.txt`, `build-detail-aborted.png`).
8. Triggered Build #3 (`devsecops-hub-fail-demo`), confirmed `FAILURE` with red stage failure reason (`script returned exit code 1`) and console tail (`build-detail-failed.png`).
9. Captured `/dashboard/builds` showing all three real builds (`FAILURE`, `ABORTED`, `SUCCESS`) in `build-list.png`, saved sanitized `api-responses.json`, and tore down the stack (`docker compose down -v`).

## Verification Gates

- Backend full suite: `pytest -q` (`329 passed, 0 failed`), including `15 passed` in `test_jenkins_builds.py`, `test_ci_builds_api.py`, and `test_ci_build_sse.py`.
- Frontend: `bunx tsc --noEmit` (`0`), `bun run lint` (`0 errors`), `node scripts/i18n-audit.mjs` (`1,907 keys`, `0 blocking`), `node scripts/docs-audit.mjs` (`28/28`, `0 errors`), `bun run build` (`0`).
- Repository security & docs: `node scripts/readme-audit.mjs` (`0 errors`), `node scripts/secret_scan.mjs` (`secret_scan_ok`), `git diff compose.prod.yml` (empty).
