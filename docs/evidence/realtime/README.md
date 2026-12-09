# Self-Hosted Real-Time Evidence Pack (10/10)

This folder documents the end-to-end migration of DevSecOps Hub from an InsForge-dependent realtime layer (`3/10`) to a self-hosted PostgreSQL transactional outbox + SSE + polling fallback system (`10/10`) verified with `NEXT_PUBLIC_INSFORGE_URL` and `NEXT_PUBLIC_INSFORGE_ANON_KEY` completely empty.

## Binary Gate Matrix

| Gate | Before | After | Proof |
|---|---:|---:|---|
| Self-hosted SSE, no InsForge | fail | pass | [`sse-ready.txt`](./sse-ready.txt) |
| Scan run cross-browser <=1s | fail | pass | [`cross-browser-a.png`](./cross-browser-a.png), [`cross-browser-b.png`](./cross-browser-b.png), [`metrics.json`](./metrics.json) (`420.3 ms`) |
| Finding triage live | fail | pass | [`metrics.json`](./metrics.json) (`388.2 ms`), `backend/tests/test_realtime_triage_events.py` |
| Notification cross-browser | fail | pass | [`notification-cross-browser.png`](./notification-cross-browser.png), `backend/tests/test_realtime_notifications.py` |
| Replay after restart | fail | pass | [`sse-replay.txt`](./sse-replay.txt), `backend/tests/test_realtime_replay.py` |
| Polling fallback | fail | pass | [`polling-fallback.txt`](./polling-fallback.txt), `backend/tests/test_realtime_polling.py` |
| Offline state truthful | fail | pass | [`offline-recovery.txt`](./offline-recovery.txt) (`Offline · retry 1s`) |
| 50-client p95 <=1s | fail | pass | [`load-test.json`](./load-test.json) (`p95=15.78 ms`, `p99=76.78 ms`, `0` dropped, `0` leaked) |
| Jenkins build live | fail | pass | [`build-live.png`](./build-live.png), [`build-console.txt`](./build-console.txt) |
| No cross-tenant event | fail | pass | `backend/tests/test_realtime_tenant_isolation.py` |
| Hardcode audit | fail | pass | [`hardcode-audit.txt`](./hardcode-audit.txt) (`scanned=838 violations=0`) |
| Existing gates | pass | pass | [`after/summary.md`](./after/summary.md) (`pytest 342 passed`, `tsc 0`, `lint 0`, `i18n 0`, `docs 28/28`) |

## 10/10 Scorecard Proof Index

| # | Dimension | Status | Proof |
|---|---|---|---|
| 1 | Self-hosted transport | pass | [`sse-ready.txt`](./sse-ready.txt), [`after/summary.md`](./after/summary.md) |
| 2 | Coverage (scan runs, findings, notifications, services, overview, builds) | pass | `test_realtime_ingest_events.py`, `test_realtime_triage_events.py`, `test_realtime_notifications.py`, `test_realtime_build_events.py` |
| 3 | Latency (50 clients / 100 events) | pass | [`load-test.json`](./load-test.json) (`p95=15.78 ms <= 1000 ms`, `p99=76.78 ms <= 2000 ms`) |
| 4 | Durability (Postgres outbox + `Last-Event-ID` replay) | pass | [`sse-replay.txt`](./sse-replay.txt), `test_realtime_outbox.py`, `test_realtime_replay.py` |
| 5 | Fallback (automatic SSE-to-Polling switch with visible `Polling`) | pass | [`polling-fallback.txt`](./polling-fallback.txt) (`Polling · 3s`) |
| 6 | Cross-browser (two isolated browsers, no refresh) | pass | [`cross-browser-a.png`](./cross-browser-a.png), [`cross-browser-b.png`](./cross-browser-b.png) |
| 7 | Honest UI (`Live`, `Polling`, `Offline`, `Paused`, `Connecting`) | pass | [`offline-recovery.txt`](./offline-recovery.txt), [`polling-fallback.txt`](./polling-fallback.txt), [`build-live.png`](./build-live.png) |
| 8 | Tenant safety (workspace isolation + 404 cross-tenant) | pass | `test_realtime_tenant_isolation.py` |
| 9 | Jenkins build stream (queue, `#N`, stages, console, stop, artifacts) | pass | [`build-live.png`](./build-live.png), [`build-console.txt`](./build-console.txt), [`../jenkins-dashboard/README.md`](../jenkins-dashboard/README.md) |
| 10 | Config hygiene (zero InsForge/host hardcodes + audit script) | pass | [`hardcode-audit.txt`](./hardcode-audit.txt), `scripts/audit-hardcodes.mjs` |

## Phase Delivery Ledger (R0-R7)

| Phase | Scope | Commit | Host Jenkins CI |
|---|---|---|---|
| R0 | Baseline audit and xfail contract test | `2dc33e00` | `#148 SUCCESS` (`503,076 ms`) |
| R1 | `realtime_events` outbox migration, `RealtimeHub`, SSE stream, polling API | `a891174a` / `dedcd3e1` | `#150 SUCCESS` (`577,207 ms`) |
| R2 | Transactional emissions for ingest, triage, notifications, and services | `c8b896b6` / `dedcd3e1` | `#150 SUCCESS` (`577,207 ms`) |
| R3 | `RealtimeProvider`, Next.js SSE/poll proxies, `ConnectionStatusChip`, self-hosted hooks | `053dcea6` | `#151 SUCCESS` (`565,972 ms`) |
| R4 | Bridge Jenkins monitor and stop actions into `build.*` outbox events | `8478d15d` | `#151 SUCCESS` (`565,972 ms`) |
| R5 | 50-client x 100-event SSE load benchmark and latency test | `30b0c08a` | `#151 SUCCESS` (`565,972 ms`) |
| R6 | Hardcode cleanup (`Jenkinsfile`, `Dockerfile`, `docker-compose.yml`, `DEPLOYMENT.md`, `providers.py`) + `audit-hardcodes.mjs` | `d92e3996` | `#151 SUCCESS` (`565,972 ms`) |
| R7 | Cache-busting realtime refetches, live two-browser/restart/polling/build proof, complete evidence pack | Current commit | Final green CI run on exact SHA |
