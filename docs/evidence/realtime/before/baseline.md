# Phase R0 Baseline Audit (Self-Hosted Realtime)

- **Audit date**: 2026-12-09
- **Baseline commit**: `3c4717c46fbc9d41139c826bc0d9e29b659a0ad8` (Host Jenkins `#147 SUCCESS`)
- **Existing tests & audits at baseline**:
  - Backend `pytest -q`: `329 passed, 0 failed`
  - Frontend `tsc --noEmit`: `0` errors
  - Frontend `oxlint`: `0` errors
  - Frontend `i18n-audit.mjs`: `1,907` keys, `0` blocking
  - Frontend `docs-audit.mjs`: `28/28`, `0` errors
  - Root `readme-audit.mjs`: `134` links, `0` broken, `0` errors
  - Root `secret_scan.mjs`: `secret_scan_ok`

## Verified Realtime Gaps at R0

| Area | Baseline State (Before R1) |
|---|---|
| General SSE endpoint (`/api/v1/events/stream`) | Missing (HTTP `404`) |
| Polling fallback endpoint (`/api/v1/events/poll`) | Missing (HTTP `404`) |
| Durable outbox (`realtime_events`, `realtime_event_cursors`) | Missing (no migration or SQLAlchemy models) |
| `use-scan-runs-realtime.ts` | Depends strictly on `insforge.realtime`; early return when `insforge === null`, no polling fallback |
| `use-notifications-realtime.ts` | Depends strictly on `insforge.realtime`; no self-hosted SSE or polling fallback |
| `in_app_notification_service.py` | Only attempts optional InsForge REST `POST /api/realtime/publish`; no local outbox emission |
| Domain mutations (ingest, triage, services, builds) | Do not emit workspace-scoped realtime outbox events |
| Next.js streaming proxy verification | Confirmed viable via existing streaming `ReadableStream` proxy in `frontend/src/app/api/backend/[...path]/route.ts` (proven in `docs/evidence/jenkins-dashboard/sse-events.txt`) |
| Jenkins build monitor (`ci_builds`) | Already implemented (Phases B0-B6) and ready to bridge `build.*` events into `realtime_events` in R4 |

## Hardcodes Found in Runtime / Build Files (Target for R6)

- `Jenkinsfile`: `NEXT_PUBLIC_INSFORGE_URL = 'https://u5svqww4.ap-southeast.insforge.app'` and Windows `C:/Users/Administrator/...` `PATH_EXTRA` / `env.PATH` defaults.
- `frontend/Dockerfile`: `ARG NEXT_PUBLIC_INSFORGE_URL="https://placeholder.insforge.invalid"` and placeholder anon key.
- `docker-compose.yml`: `NEXT_PUBLIC_INSFORGE_URL` and `NEXT_PUBLIC_INSFORGE_ANON_KEY` placeholder defaults.
- `scripts/perf_100k_bench.sh`: Windows `C:/Users/Administrator/Projects/devsecops-hub-dev/venv/Scripts/python.exe` fallback.
- `backend/app/services/notifiers/providers.py`: localhost findings URL default check.
