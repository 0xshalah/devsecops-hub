# After State: Self-Hosted Real-Time Event Platform

## Architecture Summary

DevSecOps Hub now runs a fully self-hosted real-time event backbone backed by PostgreSQL with zero dependency on InsForge Realtime or browser-only `BroadcastChannel`:

1. **Transactional Outbox (`migrations/20261209110000_realtime-events.sql`)**:
   - `realtime_events` (workspace-scoped, monotonic `BIGSERIAL` sequence, configurable `REALTIME_EVENT_RETENTION_HOURS` default 7 days, RLS enabled) and `realtime_event_cursors`.
   - `emit_realtime_event` / `emit_many` (`backend/app/services/realtime_service.py`) insert inside the caller's active database transaction, strip secrets/PII/blobs, serialize event envelopes before commit, and publish to `RealtimeHub` + PostgreSQL `NOTIFY realtime_events` strictly inside `after_commit` (discarding on rollback).
2. **Multi-Worker Hub & Transport (`backend/app/services/realtime_hub.py`, `backend/app/routes/realtime.py`)**:
   - Bounded per-subscriber queues with automatic slow-consumer disconnect so stalled clients never block healthy subscribers.
   - Dedicated PostgreSQL `LISTEN realtime_events` connection in the FastAPI lifespan with a 1-second outbox catch-up fallback and hourly retention cleanup.
   - `GET /api/v1/events/stream` (SSE with `retry: 3000`, immediate `ready` event, 15s `heartbeat`, `Last-Event-ID` & `?after_sequence=` durable replay, per-workspace/user 429 limits, query-token 400 rejection, MCP-token 403 rejection, foreign-workspace 404).
   - `GET /api/v1/events/poll` (`Cache-Control: no-store`, ordered pagination with `next_sequence` and `has_more`).
3. **Frontend Provider, Streaming Proxy, & Truthful UI**:
   - Dedicated non-buffered Next.js proxies `/api/realtime/stream` and `/api/realtime/poll` forwarding HttpOnly cookies and `Last-Event-ID`, aborting upstream on disconnect, and supporting `REALTIME_SSE_DISABLED=1` proxy fallback verification.
   - Single `RealtimeProvider` per authenticated dashboard tab managing reconnect backoff (`1s, 2s, 4s, 8s, 15s`), automatic switch to 3s polling after 3 SSE failures, visibility-change pause/resume with cursor catch-up, event deduplication, and 100-event replay buffer.
   - `ConnectionStatusChip` in the global header and `RealtimePageBadge` on Scan Runs, Findings, Overview, and Services render truthful `Live`, `Polling`, `Offline`, `Paused`, and `Connecting` states with `aria-live="polite"`.
   - Zero `insforge.realtime` imports remain in `frontend/src/`.

## Live Verification Results (Empty `NEXT_PUBLIC_INSFORGE_*`)

Executed on a clean Docker Compose stack built and started with `NEXT_PUBLIC_INSFORGE_URL=""` and `NEXT_PUBLIC_INSFORGE_ANON_KEY=""`:

- **Two isolated Chrome browsers** (separate `--user-data-dir` processes): CLI SARIF ingest (`payments-api`, `semgrep`, `aa11901`) appeared in both Browser A (`420.3 ms`) and Browser B (`420.3 ms`) without page refresh, along with the live `Policy Gate Blocked: payments-api` notification toast and unread bell count in Browser B.
- **Cross-browser triage**: Triage PATCH on `CVE-2026-0101` updated Browser B's Findings table to `in_progress` in `388.2 ms` without refresh.
- **Offline & restart replay**: Stopping `backend` transitioned Browser A's status chip to `Offline · retry 1s`; restarting `backend` and replaying via `Last-Event-ID` delivered missed post-restart event `rt-after-restart-902` (`sse-replay.txt`, `offline-recovery.txt`).
- **Polling fallback**: Disabling SSE at the Next.js proxy (`REALTIME_SSE_DISABLED=1`) switched Browser A to `Polling · 3s` and rendered newly ingested scan `rt-polling-903` (`cc33903`) via `/api/realtime/poll` without refresh (`polling-fallback.txt`).
- **Live Jenkins build**: Triggering `devsecops-hub-ci` from the dashboard streamed `#1`, 4 live `wfapi` stages, elapsed timer, and console log in `build-live.png` and `build-console.txt` with zero Jenkins tab open.
- **50-client / 100-event load test**: `5,000/5,000` deliveries, `p50=11.64 ms`, `p95=15.78 ms`, `p99=76.78 ms`, `0` dropped connections, `0` leaked connections (`load-test.json`).
- **Config & hardcode hygiene**: `node scripts/audit-hardcodes.mjs` passed (`scanned=838 violations=0`, `hardcode-audit.txt`).
