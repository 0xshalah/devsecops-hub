# DevSecOps Hub — FULL JENKINS BUILD EXPERIENCE IN DASHBOARD

**GOLDEN PROMPT — implement all of it in one program.**
**Hand this entire file to the implementation agent. Do not paraphrase it.**
**Spec body is English because it is code-facing; final report in Indonesian.**

---

## 0. MISSION

Remove the need to open Jenkins at all.

Today the dashboard can show a **queued trigger** and, only after a SARIF ingest, a **scan run**.
It cannot show the build itself. The operator still has to open `http://localhost:8080` for the
stage view, console, duration, build number, result, stop button, and artifacts.

Make the dashboard the complete Jenkins build experience:

```text
Dashboard
  → Trigger build
  → See queue reason
  → See Jenkins build number (#N)
  → See live status: QUEUED / RUNNING / SUCCESS / FAILURE / ABORTED
  → See current stage and every stage's status + duration
  → See live console output (streaming, searchable, downloadable)
  → See live elapsed duration
  → Stop a queued or running build
  → See and download every archived artifact
  → See final result and gate outcome
```

No Jenkins tab. No Jenkins login. No manual refresh. No “open Jenkins to see what happened”.

Target: **10/10**, with a browser-only proof and a real Jenkins build.

---

## 1. VERIFIED CURRENT STATE (2026-12-09)

| Fact | Reality |
|---|---|
| Repo | `C:\Users\Administrator\Projects\devsecops-hub` |
| HEAD at spec time | resolve `git rev-parse HEAD`; README vendor prompt is at `3436315` |
| Tests | **305 passed** |
| Jenkins job | `devsecops-hub-ci`, pre-seeded, 18 stages |
| Jenkins plugin | `pipeline-stage-view` is installed (`ops/jenkins/plugins.txt`) |
| Jenkins build proof | containerized build **#1 SUCCESS**, 698,839 ms, 13 artifacts |
| Current trigger table | `CIBuildTrigger` stores only trigger attempts, queue URL, status |
| Current build data | **no `ci_builds` table**, no build number, no stage JSON, no console log |
| Current routes | `POST /api/v1/ci/trigger`, `GET /api/v1/ci/triggers`, `/api/v1/ci/targets` |
| Current dashboard | `/dashboard/connectors` shows recent triggers; `/dashboard/scan-runs` shows ingest results |
| Current `/dashboard/runs` | redirects to `/dashboard/scan-runs` |
| Current ScanRun | `external_run_id` exists; `ci_build_id` does **not** |
| Current Jenkinsfile | SARIF gate push is optional; it does not send `BUILD_NUMBER` as `external_run_id` |
| Current logs/artifacts | only Jenkins UI and archived Jenkins artifacts; no dashboard API |
| Current realtime | InsForge-based with polling fallback; not a Jenkins build stream |

The new feature must not break local auth, workspace isolation, the 305 tests, the bilingual docs,
the README audit, the clean-room deployment, or the capstone evidence.

---

## 2. DEFINITION OF DONE — ALL ITEMS ARE MANDATORY

### A. Build identity and queue tracking

- A dashboard trigger creates a local `ci_builds` row with `status=queued`, `queue_url`, and
  `queue_id`.
- The backend polls the Jenkins queue item and captures:
  - queue status / why blocked
  - `executable.number` → **build number** (`#N`)
  - `executable.url` → build URL (server-side only)
  - cancellation state
- The dashboard displays `#N` as soon as Jenkins assigns it.
- The dashboard no longer requires a Jenkins link to know which build is running.

### B. Live status

- Status values shown consistently: `queued`, `running`, `success`, `failure`, `aborted`,
  `unstable`, `unknown`.
- The UI updates without a page refresh.
- The final status matches Jenkins `result` and is stored in Postgres.
- A build that disappears from Jenkins becomes `unknown` with a sanitized reason, not “running
  forever”.
- A backend restart resumes tracking active builds instead of losing them.
- Multiple backend workers do not double-poll or duplicate log chunks.

### C. Live stages

- Fetch Jenkins Pipeline Stage View from `wfapi/describe` for the build:
  - stage name
  - status (`pending`, `running`, `success`, `failure`, `aborted`, `unstable`, `skipped`)
  - start time
  - duration
  - error / pause / restart information when present
- Flatten nested parallel stages but preserve parent/child names and ordering.
- Show a vertical/horizontal stage timeline with:
  - current stage highlighted
  - completed stages with duration
  - failed stage with error text
  - skipped stages visually distinct
- Stage updates stream live and survive reload.
- If `wfapi` is unavailable, show an explicit “stage view unavailable” warning; do not silently
  display fake stages.

### D. Live console log

- Stream the Jenkins console progressively, not by fetching the full log on every tick.
- Use Jenkins progressive text API or a bounded equivalent:
  - cursor/offset is stored per build
  - new text only is appended
  - `X-Text-Size` is respected
  - duplicate chunks are rejected
- The log viewer supports:
  - auto-follow tail (on by default while running)
  - pause follow and scroll back
  - search/filter
  - jump to bottom
  - download full console as `.txt`
  - copy visible text
- Log output is redacted before storage and before streaming:
  - `Authorization:` headers
  - `Bearer ...`
  - `password=`, `token=`, `secret=`, `api_key=`
  - known connector/Jenkins credentials
  - workspace ingest keys if they ever appear
- A maximum log size per build is enforced with a visible truncation marker; do not OOM the
  backend or browser.
- Logs are persisted enough to reopen a completed build after a restart.

### E. Live duration and progress

- Show elapsed duration updating every second while running.
- Show Jenkins `estimatedDuration` and a progress percentage when available.
- On completion, show final duration from Jenkins, not a client-side guess.
- Show start time, queue wait, and total wall-clock duration separately.
- A stale build (no Jenkins update for a threshold) shows a warning, not an infinite spinner.

### F. Stop build

- A Stop button is available for `queued` and `running` builds to a permitted user.
- Queued build: cancel the Jenkins queue item.
- Running build: call the Jenkins stop endpoint with a valid CSRF crumb.
- The action requires a confirmation dialog explaining the effect.
- Result:
  - status `aborted`
  - actor and reason are recorded in `audit_logs`
  - the stage/log streams close cleanly
  - the button is disabled for terminal builds
- A failed stop is surfaced with a sanitized error, not a silent no-op.
- Permission: `scans:trigger` for a service-scoped operator, or `connectors:operate` for a workspace
  operator; never cross-workspace.

### G. Artifacts

- List every Jenkins archived artifact for the build:
  - file name
  - relative path
  - size when available
  - content type where known
- Download through the backend, authenticated, not via a raw Jenkins URL.
- Downloads:
  - stream, do not buffer unbounded files
  - sanitize `Content-Disposition`
  - reject traversal and absolute paths
  - cap maximum artifact size
  - return 404 for another workspace
- Support the 13 current artifacts, including `pytest.xml`, `semgrep.sarif`, `trivy.sarif`,
  `trivy-sbom.json`, `sca-python.sarif`, `sca-node.sarif`, `app-sbom.cdx.json`,
  `release-manifest.json`, `provenance.json`, `provenance.sig`, `signing-public.pem`.
- The dashboard artifact table has download buttons and a “download all” option only if it can be
  implemented safely; otherwise omit the bulk action.

### H. Build list and history

- New page `/dashboard/builds` (label “CI Builds”) with:
  - build number, service, job, branch, commit, status/result, duration, started at, triggered by
  - filters: service, status, result, branch, date range, text search
  - sorting: newest, oldest, longest
  - pagination
  - row link to build detail
  - empty state with a trigger action
- New page `/dashboard/builds/[id]` with the full build detail.
- Existing `/dashboard/runs` redirects to `/dashboard/builds`, not scan-runs, unless a test proves
  a better navigation contract.
- Builds remain visible after the Jenkins job is deleted; historical data is not dependent on
  Jenkins being reachable.

### I. Trigger from dashboard

- The existing Services “Quick Run Scan” and Connectors trigger flow returns a local `build_id` and
  navigates to `/dashboard/builds/[id]` or opens the build drawer.
- The UI shows queue position/reason while waiting.
- The user can leave the page and come back; tracking continues server-side.
- Triggering must still record the existing `CIBuildTrigger` audit trail.
- No Jenkins login prompt appears in the dashboard flow.

### J. ScanRun linkage

- Add nullable `ci_build_id` to `scan_runs` (or an explicit join table).
- When a SARIF ingest includes a Jenkins build number/external run id, link the ScanRun to the
  matching build for the same workspace/service/connector.
- The ScanRun detail shows a link to the build detail and vice versa.
- If no match exists, show “unlinked” rather than inventing a build.
- Update `scripts/ci/push-sca.mjs` to send `external_run_id=$BUILD_NUMBER` (or the Jenkins build
  number) so the linkage is real.
- Update Jenkinsfile to export/pass the build number when the optional gate push runs.

### K. No-Jenkins-UI proof

- A reviewer can complete the entire flow in the browser on `localhost:3000`:
  1. Trigger a build.
  2. See queue.
  3. See build number.
  4. See stages update.
  5. See console update.
  6. See duration update.
  7. See final result.
  8. Download an artifact.
  9. Stop a second long-running build.
- The proof must not open or require `localhost:8080`.
- An optional “Open in Jenkins” link may exist for operators, but the flow must work without it.

---

## 3. NON-NEGOTIABLES

1. Do not expose Jenkins credentials, crumb, cookies, or raw connector URLs to the browser.
2. Do not let the browser call Jenkins directly.
3. Do not accept an arbitrary Jenkins URL from a request; only the configured connector base URL and
   same-origin build/queue URLs.
4. Do not weaken `workspace_id` isolation. Cross-workspace build/artifact/log access is **404**.
5. Do not log or store secrets; redact before persist and stream.
6. Do not store unbounded console logs; enforce a cap and truncation marker.
7. Do not fake stage data. If Jenkins does not provide `wfapi`, show unavailable.
8. Do not break the existing 305 tests, docs-audit 28/28, i18n 1809/0, README audit, or clean-room
   deployment.
9. Do not add a mandatory Jenkins UI dependency to the README or demo.
10. One phase = one commit; push; run Jenkins on the exact SHA.

---

## 4. ARCHITECTURE

```text
Browser (Next.js dashboard)
   │  cookie auth, same-origin
   ▼
Next.js /api/builds proxy  ──► FastAPI /api/v1/ci/builds
                                  │
                                  ├─ Postgres: ci_builds, ci_build_log_chunks, artifacts
                                  ├─ JenkinsBuildMonitor (server-side poller)
                                  │     ├─ queue item API
                                  │     ├─ build api/json
                                  │     ├─ wfapi/describe
                                  │     └─ progressiveText
                                  └─ SSE / polling event feed
                                        ▲
                                        │
                                  Jenkins (configured connector)
```

The browser never receives the Jenkins base URL or credential. All Jenkins calls happen in the
backend with the encrypted connector credential.

### Data model

Add an idempotent migration:

```sql
CREATE TABLE IF NOT EXISTS ci_builds (
  id UUID PRIMARY KEY,
  workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  service_id UUID NULL REFERENCES services(id) ON DELETE SET NULL,
  connector_id UUID NULL REFERENCES ci_connections(id) ON DELETE SET NULL,
  trigger_id UUID NULL REFERENCES ci_build_triggers(id) ON DELETE SET NULL,
  job_name TEXT NOT NULL,
  queue_id TEXT NULL,
  queue_url TEXT NULL,
  build_number INTEGER NULL,
  build_url TEXT NULL,
  status TEXT NOT NULL DEFAULT 'queued',
  result TEXT NULL,
  duration_ms BIGINT NULL,
  estimated_duration_ms BIGINT NULL,
  queue_duration_ms BIGINT NULL,
  started_at TIMESTAMPTZ NULL,
  completed_at TIMESTAMPTZ NULL,
  stage_json JSONB NOT NULL DEFAULT '[]',
  stage_updated_at TIMESTAMPTZ NULL,
  log_bytes BIGINT NOT NULL DEFAULT 0,
  log_truncated BOOLEAN NOT NULL DEFAULT FALSE,
  last_polled_at TIMESTAMPTZ NULL,
  last_error_sanitized TEXT NULL,
  created_by UUID NULL,
  created_at TIMESTAMPTZ NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ci_builds_ws_created ON ci_builds(workspace_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_ci_builds_active ON ci_builds(status) WHERE status IN ('queued','running');

CREATE TABLE IF NOT EXISTS ci_build_log_chunks (
  id UUID PRIMARY KEY,
  build_id UUID NOT NULL REFERENCES ci_builds(id) ON DELETE CASCADE,
  seq INTEGER NOT NULL,
  start_offset BIGINT NOT NULL,
  content TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL,
  UNIQUE (build_id, seq)
);

CREATE TABLE IF NOT EXISTS ci_build_artifacts (
  id UUID PRIMARY KEY,
  build_id UUID NOT NULL REFERENCES ci_builds(id) ON DELETE CASCADE,
  file_name TEXT NOT NULL,
  relative_path TEXT NOT NULL,
  size_bytes BIGINT NULL,
  content_type TEXT NULL,
  created_at TIMESTAMPTZ NOT NULL,
  UNIQUE (build_id, relative_path)
);
```

Use UUID strings consistent with the repository. Keep `CIBuildTrigger` for trigger audit. Add
`ci_builds.trigger_id` if a trigger exists. Add `scan_runs.ci_build_id` nullable.

### Jenkins client

Create `backend/app/services/jenkins_builds.py` (or extend `connectors_service.py` only if it stays
cohesive):

- `resolve_queue_item(connector, queue_url)`: queue status, executable number/url, cancellation.
- `fetch_build(connector, build_url)`: number, result, building, duration, estimatedDuration,
  timestamp, artifacts.
- `fetch_stages(connector, build_url)`: `wfapi/describe`; normalize stages.
- `fetch_console(connector, build_url, start)`: progressive text; return text and next offset.
- `fetch_artifact(connector, build_url, relative_path)`: stream bytes; size limit.
- `stop_build(connector, build_url)`: crumb + POST stop.
- `cancel_queue_item(connector, queue_url)`: queue cancel.
- All use `safe_request`/the existing SSRF guard and the encrypted connector credential.
- Never accept a URL from the browser.
- Validate `executable.url` starts with the connector base URL origin.

### Monitor

- `JenkinsBuildMonitor` runs in the FastAPI lifespan as a bounded async task.
- Poll interval: 2s while active, exponential backoff to 15s on errors, no busy loop.
- Use a DB lease (`lease_until`, `lease_owner`) or `FOR UPDATE SKIP LOCKED` so only one worker
  processes a build.
- On terminal status: final fetch, stage finalization, artifact sync, close SSE after a short grace.
- On backend restart: query active builds and resume.
- Never crash the app on a Jenkins error; persist a sanitized error and continue.

### API

Add to `/api/v1`:

| Method | Path | Permission | Purpose |
|---|---|---|---|
| `GET` | `/ci/builds` | `scans:read` or `connectors:read` | Paginated build list |
| `GET` | `/ci/builds/{build_id}` | same | Full snapshot |
| `GET` | `/ci/builds/{build_id}/events` | same | SSE snapshots, stages, logs, status |
| `GET` | `/ci/builds/{build_id}/log` | same | Paged console fallback |
| `POST` | `/ci/builds/{build_id}/stop` | `scans:trigger` or `connectors:operate` | Stop/cancel |
| `GET` | `/ci/builds/{build_id}/artifacts` | same | Artifact metadata |
| `GET` | `/ci/builds/{build_id}/artifacts/{artifact_id}` | same | Authenticated download |

Every route resolves `workspace_id` from `AuthContext`; cross-tenant returns **404**, never 403.
Never expose `build_url`, `queue_url`, connector credentials, or raw Jenkins responses.

### SSE contract

Use `text/event-stream` with:

```text
event: snapshot   data: {build, stages, artifacts, log_bytes}
event: status     data: {status, result, duration_ms, ...}
event: stage      data: {stages: [...]}
event: log        data: {start, text, next_start}
event: artifact   data: {artifacts: [...]}
event: heartbeat  data: {"ts": ...}
event: done       data: {"status": ...}
```

- Send an initial snapshot immediately.
- Heartbeat every 15s.
- Support `Last-Event-ID` and `?after_seq=`.
- Set `Cache-Control: no-store`, `X-Accel-Buffering: no`.
- Close on terminal status after the final event.
- Limit concurrent SSE connections per user/workspace.
- The Next.js proxy must stream, not buffer.

### Polling fallback

If SSE fails, the UI polls the build snapshot every 2s (backoff on errors), and log chunks from the
last `next_start`. This is required for restrictive proxies. Do not leave a dead “live” badge.

---

## 5. UI SPEC

### Build list `/dashboard/builds`

Header:

```text
CI Builds
Live and historical Jenkins builds, without opening Jenkins.
[ Trigger build ]
```

Columns:

`#`, Service, Job, Branch/Commit, Status, Result, Duration, Started, Triggered by.

Status badges:

- QUEUED: amber
- RUNNING: blue, pulsing dot
- SUCCESS: green
- FAILURE: red
- ABORTED: gray
- UNSTABLE: amber
- UNKNOWN: outline

Filters: service, status, result, branch, date range, text. Saved views are optional; follow the
existing patterns if cheap.

### Build detail `/dashboard/builds/[id]`

Top header:

```text
#121  devsecops-hub-ci
payments-api · main · 2eea23f
RUNNING · 04:32 elapsed · 38%
[ Stop build ]
```

Sections:

1. **Summary**: service, job, branch, commit, trigger source, queue time, start, duration,
   estimated duration, final result.
2. **Stages**: timeline with current stage, completed stages, durations, failure error. Use the
   actual stage names from Jenkins.
3. **Console**: dark log panel, auto-follow toggle, search, copy, download, truncation marker.
4. **Artifacts**: table with name, size, download. No raw Jenkins URL.
5. **Linked Scan Run**: link if `ci_build_id` matched; otherwise “not linked”.
6. **Audit**: who triggered/stopped, when.

No Jenkins iframe. Do not require Jenkins login.

### Live behavior

- Elapsed timer ticks locally from server `started_at`; reconcile on every snapshot.
- Stage progress uses Jenkins status, not a guessed index.
- Log follows tail only when the user is at the bottom.
- On terminal event, stop timers, disable Stop, show result.
- On SSE disconnect, show “reconnecting”, fall back to polling, recover automatically.
- On page visibility hidden, reduce polling/SSE work; resume on visible.

### i18n and accessibility

- Add every key to both `en.flex.ts` and `id.flex.ts`.
- Indonesian copy uses no em dash.
- Status uses `aria-live="polite"`, buttons have labels, focus is visible, log panel is keyboard
  scrollable.
- Empty/loading/error states are explicit.

---

## 6. SECURITY AND RBAC

| Action | Permission | Notes |
|---|---|---|
| View build list/detail/log/artifacts | `scans:read` or `connectors:read` | Workspace-scoped |
| Trigger build | `scans:trigger` or `connectors:operate` | Existing rules |
| Stop queued/running build | `scans:trigger` for service; `connectors:operate` for any | Audit |
| Download artifact | same as view | No path traversal |
| Open SSE | same as view | Connection limit |

- Cross-workspace access returns 404.
- Never return Jenkins `build_url` or `queue_url` to the browser.
- Never store the Jenkins crumb or credential in the build row.
- Redact logs server-side before storage; also redact on read.
- Artifact names: reject `..`, `/`, `\`, absolute paths, control characters; use the Jenkins
  relative path to fetch, not the client path.
- Limit log chunk size and build log total; truncate with `log_truncated=true`.
- Rate-limit stop and trigger; record failures in audit without secrets.
- `MCP_ENABLED=false` kill switch does not affect human dashboard builds, but MCP tokens cannot call
  dashboard endpoints.

---

## 7. WORK PLAN

### B0 — Baseline and contract

- Run all current gates; save baseline.
- Capture current trigger response and `CIBuildTrigger` rows.
- Verify `pipeline-stage-view` and `wfapi/describe` against the pre-seeded job.
- Write a fixture of real Jenkins API JSON (queue, build, stages, progressive text) under
  `backend/tests/fixtures/jenkins/`.
- **Exit:** fixture-backed tests can parse real Jenkins shapes; no UI change.

### B1 — Schema and monitor

- Add migration `migrations/<timestamp>_ci-builds.sql` with idempotent DDL.
- Add `CIBuild`, `CIBuildLogChunk`, `CIBuildArtifact` models.
- Implement the Jenkins client and monitor.
- On trigger, create a build row and return `build_id`.
- **Exit:** trigger → queue → build number appears in DB; no dashboard UI yet.

### B2 — APIs and SSE

- Add list/detail/events/log/artifacts/stop routes.
- Implement SSE bus, heartbeat, `Last-Event-ID`, and polling fallback.
- Add redaction and limits.
- **Exit:** `curl -N` shows queue, stages, logs, and final status for a real build.

### B3 — Builds UI

- Add nav item, list page, detail page.
- Add stage timeline, log viewer, artifacts, stop dialog, live timer.
- Add all i18n keys, loading/error/empty states.
- **Exit:** browser-only build flow works against the local Jenkins.

### B4 — Trigger integration and ScanRun link

- Update Services/Connectors trigger to navigate to the build detail.
- Add `ci_build_id` to ScanRun and link on ingest.
- Update `push-sca.mjs` and Jenkinsfile to send `BUILD_NUMBER`/`external_run_id`.
- **Exit:** a Jenkins-triggered scan appears as a linked ScanRun.

### B5 — Stop and artifacts proof

- Implement/cancel stop with crumb.
- Implement artifact listing/download with traversal and size guards.
- Test against a long build.
- **Exit:** stop produces `aborted`; artifact bytes match Jenkins.

### B6 — Hardening and evidence

- Add permission, cross-workspace, redaction, log cap, restart, duplicate-poller tests.
- Browser proof with no Jenkins tab.
- Update README/docs/evidence.
- **Exit:** all gates pass; no secret in logs.

---

## 8. ACCEPTANCE TESTS

### Backend

```bash
cd C:/Users/Administrator/Projects/devsecops-hub/backend
C:/Users/Administrator/Projects/devsecops-hub-dev/venv/Scripts/python.exe -m pytest -q
# >=305 passed, 0 failed
```

Add and run:

```bash
pytest -q tests/test_jenkins_builds.py tests/test_ci_builds_api.py tests/test_ci_build_sse.py
```

Required cases:

1. queue item with `executable` → build number and URL captured.
2. queue item still blocked → `queued` with sanitized reason.
3. build running → status/duration updated.
4. build success/failure/aborted → terminal result.
5. stage parser normalizes nested stages and durations.
6. progressive log appends only new text; duplicate tick does not duplicate chunks.
7. log redaction removes bearer/password/token patterns.
8. log cap sets truncation.
9. stop queued cancels queue item.
10. stop running posts crumb + stop.
11. artifact download rejects traversal and other workspace.
12. build from workspace B is 404 for workspace A.
13. monitor restart resumes active build.
14. two workers do not duplicate poll/log chunks.
15. SSE sends snapshot, stage, log, done; heartbeat present.
16. no credential/build URL in API response.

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

### Live browser proof

1. Start the stack.
2. Create the owner and service.
3. Open `/dashboard/builds`.
4. Trigger a build from the dashboard.
5. Observe queue, `#N`, stages, log, elapsed time.
6. Download `pytest.xml` or another artifact.
7. Trigger a second long build; stop it; observe `ABORTED`.
8. Reload the page; status/log/artifacts still there.
9. Do this with **no Jenkins tab open**.

### SSE proof

```bash
curl -N -b "dsh_access=<valid>" \
  http://127.0.0.1:8000/api/v1/ci/builds/<id>/events
# must show snapshot, stage, log, heartbeat, done
```

### Existing gates

```bash
node scripts/readme-audit.mjs
node scripts/secret_scan.mjs
docker compose -f compose.prod.yml config
```

---

## 9. EVIDENCE PACK

```text
docs/evidence/jenkins-dashboard/
  README.md
  before.md
  after.md
  build-list.png
  build-detail-running.png
  build-detail-success.png
  build-detail-failed.png
  build-detail-aborted.png
  console-live.txt
  sse-events.txt
  artifact-download.sha256
  stop-build.txt
  api-responses.json
  screenshots.md
```

`README.md` binary table:

| Gate | Before | After | Proof |
|---|---:|---:|---|
| Build number visible in dashboard | fail | pass | screenshot/API |
| Queue status visible | fail | pass | screenshot |
| Live stages | fail | pass | screenshot/SSE |
| Live console | fail | pass | `console-live.txt` |
| Live duration | fail | pass | screenshot |
| Stop build | fail | pass | `stop-build.txt` |
| Artifacts download | fail | pass | checksum |
| Final SUCCESS/FAILURE | fail | pass | screenshots |
| No Jenkins UI required | fail | pass | browser flow log |
| Workspace isolation | fail | pass | test |
| No secret in logs | fail | pass | redaction test |

No credentials, tokens, cookies, or full private URLs in evidence.

---

## 10. REPORT-BACK CONTRACT

After each phase:

```text
PHASE: B<0-6> — <title>
COMMIT: <sha>
SCHEMA: migration <name> applied
BUILD: queue=<pass> build_number=<pass> stages=<pass> console=<pass> stop=<pass> artifacts=<pass>
UI: list=<pass> detail=<pass> live=<pass> empty=<pass> a11y=<pass>
LINK: scan_run=<pass> no-jenkins-tab=<pass>
SECURITY: workspace404=<pass> redaction=<pass> traversal=<pass>
TESTS: pytest <passed>; tsc <0>; lint <0>; i18n <blocking>; docs <errors>
JENKINS: #<n> <SUCCESS/FAILURE> on <sha> (<duration> ms)
EVIDENCE: docs/evidence/jenkins-dashboard/
BLOCKED: <none or exact reason>
```

Final answer must state whether every mandatory item is actually visible in the dashboard. If any
item is not visible, say which one and why. Do not call it 10/10 otherwise.

---

## 11. WHAT NOT TO DO

- Do not iframe Jenkins.
- Do not proxy arbitrary Jenkins URLs from the browser.
- Do not return the Jenkins base URL, build URL, queue URL, credential, or crumb to the client.
- Do not fake stage progress from a timer.
- Do not show “running” when Jenkins is unreachable; show `unknown` with a reason.
- Do not fetch the full console on every tick.
- Do not store unlimited logs.
- Do not allow cross-workspace build IDs.
- Do not break the current scan-run ingest or capstone pipeline.
- Do not require opening `localhost:8080` for the demo.
- Do not claim stop works unless a real build becomes `ABORTED`.
- Do not claim artifacts work unless the downloaded bytes match Jenkins.

**Start with B0. The deliverable is a browser-only build experience, not a link to Jenkins.**
