# Phase B6 Dashboard Screenshots Verification

All 5 PNG screenshots were captured via headless Chrome DevTools Protocol against `http://127.0.0.1:3000` (authenticated via native zero-InsForge `dsh_access` / `dsh_refresh` cookies). Zero requests or tabs were opened against Jenkins (`localhost:8080` or `localhost:8089`) from the browser.

| File | Route | Size | Visual Verification Summary |
|---|---|---:|---|
| [`build-list.png`](./build-list.png) | `/dashboard/builds` | 86,590 B | Displays `CI Builds` header, `Trigger build` button, search/service/status/result/branch/date filters, and all 3 real builds (`FAILURE`, `ABORTED`, `SUCCESS`) with build numbers, jobs, branch/SHA (`main · 315952b`), durations, and trigger actor. |
| [`build-detail-running.png`](./build-detail-running.png) | `/dashboard/builds/<id>` | 110,761 B | Displays `#1 devsecops-hub-ci`, pulsing blue `RUNNING` badge, `Live SSE` badge, active `Stop build` button, `33s elapsed`, 4 real Jenkins `wfapi` stages (`Declarative: Checkout SCM`, `Checkout`, `Docker: info`, active `Backend: install`), and live streaming console output. |
| [`build-detail-success.png`](./build-detail-success.png) | `/dashboard/builds/<id>` | 112,301 B | Captured after a hard browser reload. Displays `#1 devsecops-hub-verify`, green `SUCCESS` and `Completed` badges, disabled `Stop build`, `28s elapsed · 100%`, all 5 green stages with durations, and persisted console log. |
| [`build-detail-failed.png`](./build-detail-failed.png) | `/dashboard/builds/<id>` | 106,606 B | Displays `#1 devsecops-hub-fail-demo`, red `FAILURE` badge, green `Checkout` stage, red `Secret scan` stage with inline error `script returned exit code 1`, and console tail showing `secret_scan_failed: policy gate blocked leaked key`. |
| [`build-detail-aborted.png`](./build-detail-aborted.png) | `/dashboard/builds/<id>` | 110,757 B | Displays `#1 devsecops-hub-ci` after live stop from the dashboard, gray `ABORTED` and `Completed` badges, disabled `Stop build` button, preserved stage history, and console log. |
