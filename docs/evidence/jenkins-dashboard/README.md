# Jenkins Dashboard Build Experience Evidence Pack

This folder documents the end-to-end implementation and live browser-only verification of the in-dashboard Jenkins CI build experience (`http://localhost:3000/dashboard/builds` and `/dashboard/builds/[id]`), eliminating the need to open or log in to Jenkins (`localhost:8080`).

## Binary Gate Matrix

| Gate | Before | After | Proof |
|---|---:|---:|---|
| Build number visible in dashboard | fail | pass | [`build-list.png`](./build-list.png), [`build-detail-running.png`](./build-detail-running.png), [`api-responses.json`](./api-responses.json) |
| Queue status visible | fail | pass | [`sse-events.txt`](./sse-events.txt) (`status: "queued"`, `queue_id: "1"`), `test_jenkins_builds.py` |
| Live stages | fail | pass | [`build-detail-running.png`](./build-detail-running.png), [`build-detail-success.png`](./build-detail-success.png), [`sse-events.txt`](./sse-events.txt) |
| Live console | fail | pass | [`console-live.txt`](./console-live.txt), [`sse-events.txt`](./sse-events.txt) |
| Live duration | fail | pass | [`build-detail-running.png`](./build-detail-running.png), [`build-detail-success.png`](./build-detail-success.png) |
| Stop build | fail | pass | [`stop-build.txt`](./stop-build.txt), [`build-detail-aborted.png`](./build-detail-aborted.png) |
| Artifacts download | fail | pass | [`artifact-download.sha256`](./artifact-download.sha256) (`match=true`) |
| Final SUCCESS/FAILURE | fail | pass | [`build-detail-success.png`](./build-detail-success.png), [`build-detail-failed.png`](./build-detail-failed.png), [`build-list.png`](./build-list.png) |
| No Jenkins UI required | fail | pass | [`after.md`](./after.md) (all 5 screenshots captured strictly on `127.0.0.1:3000`) |
| Workspace isolation | fail | pass | `backend/tests/test_ci_builds_api.py` (cross-workspace `404` across all routes) |
| No secret in logs | fail | pass | [`console-live.txt`](./console-live.txt) (`Authorization: [REDACTED]`), `test_jenkins_builds.py` |

## Phase Delivery Ledger

| Phase | Scope | Commit | Host Jenkins CI |
|---|---|---|---|
| B0 | Baseline audit and sanitized real Jenkins API fixtures | `0bf33097` | `#141 SUCCESS` (`494,086 ms`) |
| B1 | `ci_builds` migration, SQLAlchemy models, Jenkins build client, DB-leased monitor | `18120558` | Fixed in B2 (`#143`) |
| B2 | CI builds REST API, SSE stream bus, tenant-scoped logs/artifacts, streaming BFF proxy | `e9faec01` | `#143 SUCCESS` (`567,166 ms`) |
| B3 | `/dashboard/builds` list, `/dashboard/builds/[id]` live detail, timeline, console, i18n | `414c6973` | `#144 SUCCESS` (`506,191 ms`) |
| B4 | Trigger navigation to build detail, `ScanRun.ci_build_id` linkage, `BUILD_NUMBER` ingest | `7c52ec8f` | `#145 SUCCESS` (`547,945 ms`) |
| B5 | Stop crumb/404-unknown, artifact size cap, failed stop audit, MCP token rejection tests | `315952b7` | `#146 SUCCESS` (`498,506 ms`) |
| B6 | Docker/JCasC `executable.url` origin rebasing, live browser-only proof, full evidence pack | Current commit | Final green CI run on exact SHA |

## Evidence Index

- [`before.md`](./before.md): Baseline capability audit prior to Phase B1.
- [`after.md`](./after.md): Final architecture, live browser-only execution log, security controls, and gate results.
- [`screenshots.md`](./screenshots.md): Visual verification record for all 5 dashboard screenshots.
- [`build-list.png`](./build-list.png): `/dashboard/builds` displaying real `SUCCESS`, `ABORTED`, and `FAILURE` builds.
- [`build-detail-running.png`](./build-detail-running.png): Live `devsecops-hub-ci` build `#1` in `RUNNING` state with `Live SSE`, active stages, elapsed timer, and live console.
- [`build-detail-success.png`](./build-detail-success.png): Completed `SUCCESS` build verified after hard browser reload.
- [`build-detail-failed.png`](./build-detail-failed.png): Real `FAILURE` build showing red stage failure banner (`script returned exit code 1`) and failure console tail.
- [`build-detail-aborted.png`](./build-detail-aborted.png): Real `devsecops-hub-ci` build stopped from the dashboard (`ABORTED`).
- [`console-live.txt`](./console-live.txt): Downloaded progressive console log proving server-side credential redaction (`Authorization: [REDACTED]`).
- [`sse-events.txt`](./sse-events.txt): Captured `text/event-stream` frames (`snapshot`, `stage`, `log`, `status`, `artifact`, `done`).
- [`artifact-download.sha256`](./artifact-download.sha256): Byte-for-byte SHA-256 parity check between dashboard artifact download and Jenkins.
- [`stop-build.txt`](./stop-build.txt): Live stop transcript showing HTTP `200`, final `aborted` status, and `ci.build_stopped` audit record.
- [`api-responses.json`](./api-responses.json): Sanitized API snapshots confirming zero `build_url`, `queue_url`, or credential exposure.
