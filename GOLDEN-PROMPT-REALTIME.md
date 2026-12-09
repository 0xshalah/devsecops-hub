# DevSecOps Hub — SELF-HOSTED REAL-TIME 10/10 GOLDEN PROMPT

**Hand this entire file to the implementation agent. Do not paraphrase it.**
**Spec body is English because it is code-facing; final report in Indonesian.**

---

## 0. MISSION

Replace the InsForge-dependent, best-effort realtime layer with a self-hosted event system that
works with no InsForge account, no external websocket service, and no browser refresh.

Current score: **3/10**.
Target: **10/10, binary, no partial credit**.

The target is not “the badge says Live.” The target is:

1. A scan run created by a CI ingest appears in every relevant dashboard page within **1 second**
   p95, in a different browser, without refresh.
2. A finding created or triaged updates the findings list and overview KPI.
3. A notification appears in the bell and as a toast in another browser session.
4. A Jenkins build’s status, stages, console, duration, stop result, and artifacts update in the
   dashboard without opening Jenkins.
5. If SSE fails, the UI falls back to polling and says **Polling**, not “Reconnecting” forever.
6. If the backend restarts, the client reconnects and replays missed events from a durable cursor.
7. No event crosses a workspace boundary.
8. The default local build works with `NEXT_PUBLIC_INSFORGE_*` empty.
9. The system does not depend on an external database trigger or a hosted realtime service.
10. A 50-client, 100-event test shows p95 delivery under 1 second and no leaked connections.

---

## 1. VERIFIED CURRENT STATE (2026-12-09)

| Fact | Reality |
|---|---|
| Repo | `C:\Users\Administrator\Projects\devsecops-hub` |
| HEAD at spec time | `ceca3f8`; re-resolve before starting |
| Backend tests | **305 passed** |
| Docs | **28 EN / 28 ID**, docs-audit 0 |
| i18n | **1809 keys, 0 blocking** |
| Frontend realtime | `use-scan-runs-realtime.ts` uses only `insforge.realtime` |
| Frontend notifications | `use-notifications-realtime.ts` uses only `insforge.realtime` |
| No InsForge | `insforge` is `null`; scan hook returns early; no polling fallback |
| UI status | Can show “Reconnecting” indefinitely when no InsForge exists |
| Backend SSE/WS | **none**; no `StreamingResponse`, no WebSocket route |
| Scan run publisher | **none**; no backend publish of `insert_scan_run` / `update_scan_run` |
| Notification publisher | InsForge REST `POST /api/realtime/publish`, best effort, no-op without service key |
| Cross-tab sync | `BroadcastChannel` in the notification bell, same browser only |
| Jenkins builds | no `ci_builds` table, no build monitor, no stage/log stream |
| Hardcodes | Jenkinsfile has project InsForge URL and Windows path; Dockerfile/compose use placeholder InsForge values |
| `/dashboard/runs` | redirects to `/dashboard/scan-runs` |

Do not assume the current `Live` badge is truthful. It is only truthful when InsForge is configured
and the optional websocket is connected.

---

## 2. 10/10 SCORECARD (ALL TEN MUST PASS)

| # | Dimension | 10/10 condition |
|---|---|---|
| 1 | Self-hosted transport | Backend SSE works with InsForge unset; no external realtime dependency |
| 2 | Coverage | Scan runs, findings, notifications, services, overview, and builds all update live |
| 3 | Latency | 50 clients / 100 events: p95 <= 1s, p99 <= 2s in local run |
| 4 | Durability | Events are in a Postgres outbox; replay after restart with `Last-Event-ID` |
| 5 | Fallback | SSE failure switches to polling automatically; visible `Polling` state |
| 6 | Cross-browser | Two browsers see the same event without refresh; no same-browser-only hack |
| 7 | Honest UI | `Live`, `Polling`, `Offline`, `Reconnecting` reflect actual transport |
| 8 | Tenant safety | Cross-workspace events impossible; 404 for cross-tenant resources |
| 9 | Jenkins build stream | Queue, `#N`, stages, console, duration, stop, artifacts in dashboard |
| 10 | Config hygiene | No project-specific InsForge URL/path in runtime build path; audit script passes |

If any row fails, the score is not 10/10. Do not average.

---

## 3. NON-NEGOTIABLES

1. Do not keep InsForge as a required realtime dependency. It may remain an optional adapter.
2. Do not use a browser-only `BroadcastChannel` as the primary realtime mechanism.
3. Do not label a page `Live` unless an SSE connection is open and acknowledged.
4. Do not poll every 500ms as the primary transport; polling is fallback only.
5. Do not emit events before the database transaction commits.
6. Do not lose events on process restart or browser reconnect.
7. Do not leak events across workspaces.
8. Do not put JWTs or access tokens in SSE query strings.
9. Do not break the existing 305 tests, docs 28/28, i18n 1809/0, README audit, or clean-room deploy.
10. One phase = one commit; push; run the Jenkins build on the exact SHA.

---

## 4. ARCHITECTURE

```text
Domain mutation (ingest, triage, notification, service, build)
        │  same DB transaction
        ▼
realtime_events outbox
        │  AFTER COMMIT
        ▼
RealtimeHub (in-process) ──► Postgres LISTEN/NOTIFY wake
        │                           │
        │                           └─ fallback: DB poll every 1s
        ▼
SSE /api/v1/events/stream ──► Next.js /api/realtime/stream proxy ──► EventSource
        │
        └─ polling fallback /api/v1/events/poll

Build-specific:
JenkinsBuildMonitor ──► ci_builds / ci_build_log_chunks
        │
        └─ SSE /api/v1/ci/builds/{id}/events
```

### Why SSE, not WebSocket

SSE is the primary transport because it works through the existing Next.js proxy, uses HttpOnly
cookies, auto-reconnects, and only needs server-to-client events. Browser actions (stop build,
trigger, triage) continue over normal authenticated REST. Do not add a WebSocket server unless a
specific test cannot be met with SSE.

### Event table

Add an idempotent migration:

```sql
CREATE TABLE IF NOT EXISTS realtime_events (
  id UUID PRIMARY KEY,
  sequence BIGSERIAL NOT NULL UNIQUE,
  workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  event_type TEXT NOT NULL,
  resource_type TEXT NOT NULL,
  resource_id TEXT NULL,
  payload JSONB NOT NULL DEFAULT '{}',
  created_at TIMESTAMPTZ NOT NULL,
  expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_realtime_events_ws_seq
  ON realtime_events(workspace_id, sequence);
CREATE INDEX IF NOT EXISTS idx_realtime_events_expiry
  ON realtime_events(expires_at);

CREATE TABLE IF NOT EXISTS realtime_event_cursors (
  id UUID PRIMARY KEY,
  workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  user_id UUID NULL,
  last_sequence BIGINT NOT NULL DEFAULT 0,
  updated_at TIMESTAMPTZ NOT NULL,
  UNIQUE (workspace_id, user_id)
);
```

Retention: 7 days, configurable with `REALTIME_EVENT_RETENTION_HOURS`. A cleanup job removes
expired rows. Retention is long enough to survive a browser sleep and a backend restart.

### Event envelope

Every SSE `data:` uses this shape:

```json
{
  "id": "uuid",
  "sequence": 12345,
  "workspace_id": "uuid",
  "event_type": "scan_run.created",
  "resource_type": "scan_run",
  "resource_id": "uuid",
  "payload": {},
  "created_at": "2026-12-09T09:00:00Z"
}
```

The sequence is the replay cursor. `Last-Event-ID` or `?after_sequence=` resumes after it.

### Domain event types

At minimum:

```text
scan_run.created
scan_run.updated
scan_run.completed
finding.created
finding.updated
finding.triaged
notification.created
service.created
service.updated
overview.changed
build.queued
build.started
build.stage
build.log
build.completed
build.stopped
build.artifact
```

Payloads must be small. Never put a full console log, SARIF, SBOM, secret, token, or PII in the
general event table. Build log chunks are stored in `ci_build_log_chunks` and streamed separately.

---

## 5. BACKEND REQUIREMENTS

### 5.1 Outbox emitter

Create `backend/app/services/realtime_service.py`:

```python
async def emit_realtime_event(
    db: AsyncSession,
    *,
    workspace_id: str,
    event_type: str,
    resource_type: str,
    resource_id: str | None,
    payload: dict[str, Any],
) -> RealtimeEvent:
    """Insert into realtime_events in the caller's transaction. Do not commit here."""
```

- Called **before** `db.commit()` in the same transaction as the mutation.
- If the caller rolls back, the event disappears with the mutation.
- After commit, call `notify_realtime(sequence)` or schedule it; never publish before commit.
- `payload` must be JSON-serializable and sanitized.
- Add `emit_many` for batch ingest.

### 5.2 RealtimeHub

`backend/app/services/realtime_hub.py`:

- Per-workspace `asyncio.Queue` subscribers.
- `subscribe(workspace_id) -> AsyncIterator[Event]`.
- `publish(event)` fans out; slow subscriber is closed, not allowed to block others.
- Bounded queue per subscriber (for example 100 events); overflow closes the stream and the client
  reconnects with `Last-Event-ID`.
- One Postgres `LISTEN` connection for `realtime_events` wakeups, started in the FastAPI lifespan.
- If `LISTEN` is unavailable, a 1s DB poll fallback still delivers events.
- On startup, do not replay old events to new clients; clients start at “now” unless they provide a
  cursor.
- On reconnect, query the outbox after the cursor before attaching the live queue, so no gap.

### 5.3 SSE route

`GET /api/v1/events/stream`

- Auth: existing `AuthContext` from cookies. No token in URL.
- Workspace: from active workspace context; optional `workspace_id` query only if the user is a
  member and it matches the active selection. Never trust a client-supplied workspace alone.
- Headers:

```text
Content-Type: text/event-stream
Cache-Control: no-cache, no-transform
Connection: keep-alive
X-Accel-Buffering: no
```

- Immediately send:

```text
retry: 3000
id: <sequence>
event: ready
data: {"status":"live","workspace_id":"...","last_sequence":...}
```

- Heartbeat every 15s:

```text
event: heartbeat
data: {"ts":"..."}
```

- On event:

```text
id: <sequence>
event: scan_run.created
data: {...}
```

- Support `Last-Event-ID` and `?after_sequence=`.
- Close cleanly on client disconnect or auth expiry.
- Limit connections per user/workspace; return 429 when exceeded.
- Do not hold a DB transaction open for the life of the stream.

### 5.4 Polling route

`GET /api/v1/events/poll?after_sequence=<n>&limit=100`

- Same auth and workspace rules.
- Returns `{items, next_sequence, has_more}`.
- Ordered by `sequence`.
- Used only when SSE is unavailable or after repeated failures.
- `Cache-Control: no-store`.

### 5.5 Emission points

Add emissions in the same transaction as:

| Mutation | Event |
|---|---|
| `ingest_sarif_run` creates/updates ScanRun | `scan_run.created`, `scan_run.updated`, `scan_run.completed` |
| Findings are inserted/updated | `finding.created`, `finding.updated` |
| Triage PATCH | `finding.triaged` + `finding.updated` |
| Notification insert | `notification.created` |
| Service create/update/archive | `service.created`, `service.updated` |
| Overview-affecting changes | `overview.changed` |
| Build monitor state changes | `build.queued`, `build.started`, `build.stage`, `build.completed`, `build.stopped` |
| Build artifact sync | `build.artifact` |

Do not emit on a read-only request. Do not emit duplicate events for an idempotent SARIF replay.

### 5.6 Notification bridge

Refactor `in_app_notification_service.py`:

- Keep InsForge publish only as an optional outbound mirror when configured.
- Always emit `notification.created` to the local outbox.
- Remove the assumption that `INSFORGE_URL` is present.
- Do not commit the notification transaction twice.
- A notification must reach another browser with no InsForge service key.

### 5.7 ScanRun / Finding payloads

Keep payloads small:

```json
{
  "id": "...",
  "service_id": "...",
  "service_name": "...",
  "scanner_name": "semgrep",
  "external_run_id": "121",
  "git_sha": "2eea23f5cd8f",
  "status": "completed",
  "gate_decision": "FAIL",
  "findings_count": 12,
  "sarif_archive_status": "archived"
}
```

Findings:

```json
{
  "id": "...",
  "service_id": "...",
  "severity": "high",
  "status": "open",
  "risk_score": 91.2,
  "is_kev": true,
  "sla_overdue": false
}
```

No file contents, no raw evidence, no PII.

### 5.8 Multi-worker behavior

- Each backend worker runs its own RealtimeHub and LISTEN connection.
- SSE clients are local to one worker.
- LISTEN wakes every worker, so every worker can serve its own clients.
- If a worker misses a wakeup, the 1s poll catches up.
- No duplicate delivery: deduplicate on event `id`/`sequence` in the client.
- Do not use a process-local queue as the only store.

---

## 6. FRONTEND REQUIREMENTS

### 6.1 RealTimeProvider

Create `frontend/src/components/realtime/realtime-provider.tsx`:

- One EventSource per browser tab, not one per hook.
- Lives in the authenticated dashboard layout.
- Reads `/api/realtime/stream` same-origin.
- Tracks:
  - `transport: 'connecting' | 'live' | 'polling' | 'offline'`
  - `lastEventAt`
  - `lastSequence`
  - `reconnectAttempts`
- Reconnect with exponential backoff: 1s, 2s, 4s, 8s, 15s max; reset on success.
- On repeated failure (3 attempts), start polling `/api/realtime/poll` every 3s with backoff.
- When `document.visibilityState === 'hidden'`, close EventSource or stop polling; on visible,
  reconnect with `Last-Event-ID` and catch up.
- Deduplicate by event id/sequence.
- Dispatch to subscribers by `event_type`.
- Keep last 100 events in memory for late subscribers.

### 6.2 Next.js SSE proxy

Add `frontend/src/app/api/realtime/stream/route.ts`:

- `GET` only.
- Read `dsh_access`/InsForge cookies and forward `Authorization`/cookie to backend.
- Forward `Last-Event-ID`.
- Return a streaming `ReadableStream`; do not `await response.text()`.
- No compression, no cache, no buffering.
- `X-Accel-Buffering: no`.
- Abort upstream when the client disconnects.
- Do not expose the backend URL to the browser.

If Next.js runtime cannot stream reliably, the fallback is polling only; but 10/10 requires SSE
proven through the actual Next proxy.

### 6.3 Hooks

Replace InsForge-only hooks:

- `useScanRunsRealtime` consumes `scan_run.*` events from `RealtimeProvider`.
- `useNotificationsRealtime` consumes `notification.created`.
- `useFindingsRealtime` consumes `finding.*`.
- `useOverviewRealtime` consumes `overview.changed` or refreshes on scan/finding events.
- `useBuildRealtime` consumes `build.*` (or the build-specific SSE stream).

No hook may import `insforge` for realtime. InsForge remains optional for auth only.

### 6.4 UI truthfulness

Add a small connection chip in the header or page:

```text
● Live · updated 2s ago
◐ Polling · 3s
○ Offline · retry in 5s
```

Rules:

- `Live` only after `ready` event + open connection.
- `Polling` when SSE failed and polling succeeded.
- `Offline` when neither works; do not keep saying “Reconnecting”.
- On hidden tab, show `Paused` or leave last known state with a timestamp; do not fake live.
- Toast only for `notification.created` with critical/high, honoring mute preferences.
- Announce status changes with `aria-live="polite"`.

### 6.5 Page behavior

- Scan Runs: insert/update the row, update gate and counts; no full reload.
- Findings: insert/update, preserve filters, update KEV/SLA badges.
- Overview: update recent runs and KPIs; refresh metrics on `overview.changed`.
- Services: update open finding/KEV counts and last scan verdict.
- Notifications: prepend, update unread count, cross-browser.
- Build detail: stage/log/duration/stop/artifacts in real time.
- On event for a page not open, update provider state; no unnecessary fetch storm.

### 6.6 Tests and accessibility

- Add i18n keys in `en.flex.ts` and `id.flex.ts` for all states.
- Indonesian copy uses no em dash.
- Keyboard/focus states, aria-live, and color contrast.
- No layout shift when status changes.

---

## 7. JENKINS BUILD STREAM

The build visibility data model is defined in `GOLDEN-PROMPT-JENKINS-DASHBOARD.md`:
`ci_builds`, `ci_build_log_chunks`, `ci_build_artifacts`, and the Jenkins monitor.

If that prompt has not been implemented, this prompt must add the minimum version needed for the
realtime score. Do not fake stages or logs.

Required build events:

```text
build.queued
build.started
build.stage
build.log
build.completed
build.stopped
build.artifact
```

Requirements:

- Queue item resolves to `#N`; emit `build.queued` then `build.started`.
- Stage updates emit `build.stage` with normalized stages.
- Console text is streamed separately via `/api/v1/ci/builds/{id}/events`; do not put log text in
  `realtime_events`.
- `build.completed` carries final status, result, duration, and gate decision if known.
- Stop emits `build.stopped` and final status `aborted`.
- Build detail page displays stage timeline, console, duration, stop, and artifacts without Jenkins.
- If the build monitor is absent, this score cannot be 10/10; report it explicitly.

---

## 8. CONFIG AND HARDCODE CLEANUP

The realtime layer must not inherit the project’s current hardcoded BaaS assumptions.

Remove or parameterize in the runtime/build path:

- `Jenkinsfile`:
  - `NEXT_PUBLIC_INSFORGE_URL = 'https://u5svqww4.ap-southeast.insforge.app'`
  - `PATH_EXTRA` Windows-specific default
  - hardcoded app/backend URLs where they should be parameters
- `frontend/Dockerfile`: `placeholder.insforge.invalid`, `placeholder-anon-key`
- `docker-compose.yml`: placeholder InsForge URL/key
- `frontend/.env.local`: ensure ignored, never a committed runtime dependency
- `notifiers/providers.py`: localhost findings URL as a config default, not a silent production value
- `scripts/perf_100k_bench.sh`: Windows-only Python path default
- Docs that present a specific InsForge project URL as canonical

Add `scripts/audit-hardcodes.mjs`:

- Fails on `u5svqww4.ap-southeast.insforge.app` in runtime/build files.
- Fails on `C:/Users/Administrator` in runtime/build files.
- Fails on `placeholder.insforge.invalid` in Dockerfile/compose.
- Allows those strings only in `docs/evidence/` or historical evidence.
- Runs in Jenkins after docs-audit.

`NEXT_PUBLIC_INSFORGE_*` empty must still build and run the local app.

---

## 9. WORK PLAN (TIME-BOXED, NO CUTS)

### R0 — Baseline and transport proof (30–45 min)

- Run all current gates and save `docs/evidence/realtime/before/`.
- Demonstrate the current failure: no InsForge, scan hook stays disconnected; no SSE route.
- Verify Next.js streaming through a small probe.
- Capture one real Jenkins API fixture if build stream is in scope.
- **Exit:** baseline evidence + failing test that proves current realtime is absent.

### R1 — Outbox, hub, SSE, polling (2–3 h)

- Migration and models.
- `emit_realtime_event`, RealtimeHub, LISTEN/NOTIFY, poll fallback.
- SSE and polling routes with auth, replay, heartbeat, limits.
- Tests for cursor, replay, auth, tenant isolation, slow client.
- **Exit:** `curl -N` receives a synthetic event and replays after reconnect.

### R2 — Domain emissions (2–3 h)

- Ingest scan run events.
- Finding create/update/triage events.
- Service events.
- Notification events, with InsForge optional mirror.
- Overview invalidation.
- **Exit:** real ingest and triage produce events in another browser.

### R3 — Frontend provider and hooks (2–3 h)

- Provider, SSE proxy, polling fallback, status chip.
- Replace InsForge-only hooks.
- Update scan runs, findings, overview, services, notifications.
- i18n and accessibility.
- **Exit:** two browsers update without refresh; kill backend and see `Offline`, restart and replay.

### R4 — Jenkins build stream (2–3 h, or integrate companion prompt)

- Build events from monitor to provider/build SSE.
- Build detail stage/log/duration/stop/artifact updates.
- **Exit:** dashboard-only build proof; no Jenkins tab.

### R5 — Hardening (1–2 h)

- 50-client load test, p95/p99.
- Retention cleanup.
- Connection limits.
- Cross-tenant tests.
- No secret in event payload/log.
- **Exit:** latency evidence + no leaks.

### R6 — Config hygiene (1 h)

- Remove hardcodes listed above.
- Add audit script.
- Build with empty InsForge env.
- **Exit:** audit passes; local app works with no InsForge.

### R7 — Evidence and report (1 h)

- Evidence pack, screenshots, metrics JSON.
- Full gates.
- Final scorecard.
- **Exit:** every row in section 2 has a proof link.

---

## 10. ACCEPTANCE TESTS

### Backend

```bash
cd C:/Users/Administrator/Projects/devsecops-hub/backend
C:/Users/Administrator/Projects/devsecops-hub-dev/venv/Scripts/python.exe -m pytest -q
# existing >=305 passed, 0 failed; new realtime tests included
```

New test files:

```text
tests/test_realtime_outbox.py
tests/test_realtime_sse.py
tests/test_realtime_polling.py
tests/test_realtime_tenant_isolation.py
tests/test_realtime_replay.py
tests/test_realtime_slow_consumer.py
tests/test_realtime_notifications.py
tests/test_realtime_ingest_events.py
tests/test_realtime_triage_events.py
```

Required cases:

1. event inserted in the same transaction; rollback removes it.
2. commit makes it visible to SSE.
3. `Last-Event-ID` replays only events after the cursor.
4. heartbeat is present and no duplicate event id.
5. polling returns ordered events and `has_more`.
6. workspace B cannot see workspace A events.
7. expired event cleanup removes only expired rows.
8. slow consumer is disconnected, not blocking publisher.
9. notification insert emits exactly one local event with no InsForge key.
10. scan ingest emits created/updated/completed once, not on idempotent replay.
11. triage emits `finding.triaged` and updated snapshot.
12. SSE connection limit returns 429.
13. backend restart resumes from DB and catches up.
14. no token/secret in payload.
15. 50 subscribers receive 100 events with p95 <= 1s in the test harness.

### Frontend

```bash
cd C:/Users/Administrator/Projects/devsecops-hub/frontend
bunx tsc --noEmit
bun run lint
node scripts/i18n-audit.mjs
node scripts/docs-audit.mjs
bun run build
# all 0; i18n 0 blocking; docs 28/28
```

### Browser proof

1. Open two different browsers, both logged in to the same workspace.
2. Trigger a SARIF ingest from CLI or CI.
3. Browser A and B both show the new Scan Run within 1 second, no refresh.
4. Triage a finding in A; B updates the row.
5. Emit a critical notification; B shows the bell and toast.
6. Stop the backend; both show `Offline`, not `Live`.
7. Restart backend; both reconnect and receive missed events.
8. Disable SSE at the proxy; both switch to `Polling` and still update.
9. Open a Jenkins build from dashboard; see stage/log/duration update; no Jenkins tab.
10. Build/run with `NEXT_PUBLIC_INSFORGE_URL` and `NEXT_PUBLIC_INSFORGE_ANON_KEY` empty.

### Transport proof

```bash
curl -N -b cookies.txt \
  http://127.0.0.1:8000/api/v1/events/stream
# ready, heartbeat, data events, id: sequences

curl -b cookies.txt \
  "http://127.0.0.1:8000/api/v1/events/poll?after_sequence=0"
# ordered items
```

### Latency proof

```bash
# 50 subscribers, 100 events
python scripts/realtime_load_test.py --clients 50 --events 100
# p95 <= 1s, p99 <= 2s, no dropped connections
```

### Hardcode proof

```bash
node scripts/audit-hardcodes.mjs
# pass; no project-specific InsForge URL or host path in runtime/build files
```

---

## 11. EVIDENCE PACK

```text
docs/evidence/realtime/
  README.md
  before/
  after/
  metrics.json
  sse-ready.txt
  sse-replay.txt
  polling-fallback.txt
  cross-browser-a.png
  cross-browser-b.png
  offline-recovery.txt
  notification-cross-browser.png
  load-test.json
  build-live.png
  build-console.txt
  hardcode-audit.txt
  screenshots.md
```

`README.md` binary table:

| Gate | Before | After | Proof |
|---|---:|---:|---|
| Self-hosted SSE, no InsForge | fail | pass | `sse-ready.txt` |
| Scan run cross-browser <=1s | fail | pass | two screenshots |
| Finding triage live | fail | pass | screenshot/log |
| Notification cross-browser | fail | pass | screenshot |
| Replay after restart | fail | pass | `sse-replay.txt` |
| Polling fallback | fail | pass | `polling-fallback.txt` |
| Offline state truthful | fail | pass | `offline-recovery.txt` |
| 50-client p95 <=1s | fail | pass | `load-test.json` |
| Jenkins build live | fail | pass | `build-live.png` |
| No cross-tenant event | fail | pass | test log |
| Hardcode audit | fail | pass | `hardcode-audit.txt` |
| Existing gates | pass | pass | command output |

No tokens, cookies, private URLs, or PII in evidence.

---

## 12. REPORT-BACK CONTRACT

```text
PHASE: R<0-7> — <title>
COMMIT: <sha>
TRANSPORT: sse=<pass> polling=<pass> insforge-free=<pass>
EVENTS: scan=<pass> finding=<pass> notification=<pass> service=<pass> build=<pass>
LATENCY: p95=<ms> p99=<ms> clients=<n> events=<n>
DURABILITY: replay=<pass> restart=<pass> retention=<pass>
TENANT: cross-workspace=<pass/fail>
UI: live=<pass> polling=<pass> offline=<pass> a11y=<pass>
BUILD: dashboard-only=<pass/fail> stop=<pass/fail> artifacts=<pass/fail>
AUDITS: pytest=<passed>; docs=<errors>; i18n=<blocking>; hardcodes=<pass/fail>
JENKINS: #<n> <SUCCESS/FAILURE> on <sha> (<duration> ms)
EVIDENCE: docs/evidence/realtime/
BLOCKED: <none or exact reason>
```

Final answer must state the score as **10/10 only** if every section 2 row has a proof link. Otherwise
state the exact failing row. No “mostly 10/10”.

---

## 13. WHAT NOT TO DO

- Do not keep `use-scan-runs-realtime.ts` as an InsForge-only hook.
- Do not add a polling interval that runs forever when SSE is healthy.
- Do not call a page `Live` before the SSE `ready` event.
- Do not emit events after commit without an outbox; a crash must not lose them.
- Do not use `BroadcastChannel` as the only cross-browser mechanism.
- Do not put raw logs, SARIF, SBOM, tokens, or emails in the general event payload.
- Do not open a DB transaction per SSE connection.
- Do not use a client-provided `workspace_id` without membership validation.
- Do not add a WebSocket server just to say “real-time”; SSE + polling is sufficient and testable.
- Do not leave `u5svqww4.ap-southeast.insforge.app`, `placeholder.insforge.invalid`, or
  `C:/Users/Administrator` in the runtime/build path.
- Do not claim Jenkins build real-time if `ci_builds` and the monitor are absent.
- Do not claim 10/10 without the 50-client latency proof and the cross-browser proof.

**Start with R0. The score is binary: all ten rows or it is not 10/10.**
