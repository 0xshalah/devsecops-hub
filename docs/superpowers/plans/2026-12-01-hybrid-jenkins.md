# Hybrid Jenkins Routing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Make the hub drive any Jenkins it can reach, local, VPS, or cloud, with one target registry, automatic selection, failover, and per-service binding.

**Architecture:** `ci_connections` becomes a registry of Jenkins targets tagged `local|vps|cloud` with priority and one default per workspace. A new `jenkins_router` service resolves an ordered candidate list (explicit connector, then service binding, then default, then priority), attempts each target with the existing SSRF and crumb logic, records every attempt in `ci_build_triggers`, and only fails over on definite failures. A stale-aware health probe feeds a circuit breaker so a dead laptop Jenkins stops costing 10 seconds per click.

**Tech Stack:** FastAPI, SQLAlchemy async, Postgres, Next.js 16 App Router, TypeScript, pytest.

**Spec:** `docs/plan-trigger-build.md` (existing trigger contract) and this document.

## Status (2026-12-02)

Implemented on `main` through `447dbd4`, `d3d9598`, `01a92f1`. Evidence lives in
`docs/evidence/hybrid-jenkins/`; the operator runbook is `docs/hybrid-jenkins.md`.

- Backend: 204 passed.
- Frontend: `tsc` 0, lint 0 errors (pre-existing warnings only), i18n 1490 keys / 0 blocking, build success.
- Jenkins build #62 SUCCESS on `01a92f1`.
- Real trigger queued on the laptop controller; failover proof records a failed default followed by a queued backup.
- Migration `20261201090000_hybrid-jenkins-targets.sql` applied to the local `devsecops` database.

## Global Constraints

- Code and comments in English; UI strings Indonesian without em dash.
- Every new i18n key must exist in both `en.flex.ts` and `id.flex.ts` (or `en.pagesD.ts`/`id.pagesD.ts` for connector copy). A missing key fails compile.
- Do not modify `frontend/src/components/ui/*` unless a task explicitly names it.
- Every batch: `bunx tsc --noEmit`, `bun run lint`, `pytest -q`, `node scripts/i18n-audit.mjs`, `bun run build`, then commit and push.
- Commit style: `feat(scope): ...`, `fix(scope): ...`, `docs: ...`; author `0xshalah`.
- No credential, Basic header, or decrypted token may appear in an API response, audit metadata, or log line.
- All queries scoped by `workspace_id`; a target from another workspace is a 404, never a 403.

## Current state (verified)

- Multiple Jenkins connectors already coexist: `ci_connections` has no unique provider constraint, and the local database currently holds `Jenkins Laptop` (`http://127.0.0.1:8080`) and `Jenkins Simular Box` (public tunnel URL).
- `POST /connectors/{id}/trigger` already does Basic auth, job path validation, CSRF crumb retry, SSRF allowlist, audit, and health update (`connectors_service.trigger_connector_build`).
- There is no automatic selection, no failover, no per-service binding, no trigger history, and no periodic health probe.
- `POST /scan-runs/trigger` only creates a queued `ScanRun` row; it does not contact Jenkins. "Run scan" is therefore not a CI trigger today.
- `safe_request` blocks redirects, validates DNS, and allows plain HTTP only for hosts in the workspace allowlist.
- Deployment already anticipates this: `DEPLOYMENT.md` recommends moving backend to a VPS for private LAN/VPN reachability to self-hosted Jenkins.

## Reachability matrix (what the plan must support)

| Hub runs | Jenkins runs | Path | Phase |
|---|---|---|---|
| Local laptop | Localhost | `http://127.0.0.1:8080` + allowlist `127.0.0.1` | 1 |
| Local laptop | VPS | `https://jenkins.example.com` + token | 1 |
| VPS/cloud | VPS | `https://jenkins.example.com` + token | 1 |
| VPS/cloud | Laptop behind NAT | Public HTTPS tunnel (Cloudflare Tunnel/ngrok) or WireGuard/Tailscale | 1 (tunnel) |
| VPS/cloud | Laptop with no inbound | Pull agent polls hub and triggers locally | 2 (out of scope here) |

## Approaches considered

1. **Target registry + ordered router (chosen).** Add metadata and a resolver; keep one trigger code path. Supports local, VPS, cloud, many controllers, per-service jobs, failover. Cost: one migration and a new service module.
2. **Single active connector switch.** Operator flips which connector is active. Cheapest, but no failover, no per-service routing, and a manual step every time the laptop sleeps. Rejected.
3. **Pull agent only.** Local agent executes triggers, hub never dials Jenkins. Best for NAT, but a new protocol, deployment, and auth surface. Deferred to Phase 2; the registry design leaves room for it.

## Data model

### `ci_connections` additions

```sql
ALTER TABLE public.ci_connections
  ADD COLUMN IF NOT EXISTS environment TEXT NOT NULL DEFAULT 'cloud',
  ADD COLUMN IF NOT EXISTS priority INTEGER NOT NULL DEFAULT 100,
  ADD COLUMN IF NOT EXISTS is_default BOOLEAN NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS timeout_seconds INTEGER NOT NULL DEFAULT 10;
```

- `environment` is one of `local`, `vps`, `cloud` (no DB enum, validated by Pydantic).
- `priority` lower wins; 1..1000.
- One default per workspace: partial unique index `uq_ci_default_per_workspace ON ci_connections(workspace_id) WHERE is_default`.
- Backfill: `UPDATE ci_connections SET environment='local' WHERE base_url ~ '^https?://(127\.0\.0\.1|localhost)([:/]|$)'`.

### `service_ci_targets` (new)

| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| workspace_id | UUID FK workspaces | cascade |
| service_id | UUID FK services | cascade |
| connector_id | UUID FK ci_connections | cascade |
| job_name | TEXT | validated by `jenkins_job_path` |
| priority | INTEGER default 100 | lower first |
| created_at, updated_at | timestamptz | |

Unique `(workspace_id, service_id, connector_id)`; index `(workspace_id, service_id, priority)`.

### `ci_build_triggers` (new)

| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| workspace_id | UUID | |
| service_id | UUID nullable | |
| connector_id | UUID nullable | the target that accepted, null if all failed |
| job_name | TEXT | |
| status | TEXT | `queued`, `failed`, `unknown` |
| queue_url | TEXT nullable | Jenkins Location header |
| attempts_json | JSONB | ordered attempt records, sanitized |
| error_sanitized | TEXT nullable | final error, no secrets |
| actor_id, actor_email | | |
| created_at | timestamptz | |

## Routing algorithm

`resolve_jenkins_targets()` returns ordered candidates for one trigger.

1. If `connector_id` is given: return that connector only (explicit mode never fails over).
2. If `service_id` has rows in `service_ci_targets`: return those connectors ordered by binding priority, filtered to active Jenkins connectors.
3. Otherwise: default connector first, then every active Jenkins connector ordered by `priority ASC`, then health rank (`healthy` < `unknown` < `degraded` < `unreachable`/`auth_error`), then `last_health_checked_at DESC`.
4. Drop candidates whose stored health is `unreachable`/`auth_error` and checked within `JENKINS_HEALTH_STALE_SECONDS` (default 300), unless `force=true` or no candidates remain.
5. Job name resolution: request `job_name` > binding `job_name` > `config_json.job_name` > connector display name. All validated by `jenkins_job_path`.

Failover policy in `trigger_jenkins()`:

| Outcome | Retry next target? |
|---|---|
| Connection refused / DNS failure / SSRF blocked | yes |
| 401/403 (credentials) | yes, next target has different credentials |
| 404 (job missing on this controller) | yes |
| 5xx | yes |
| 2xx queued | stop, success |
| Timeout or reset after request was sent | **no**, record `unknown`, return 502 with `status: "unknown"` |

The timeout rule prevents duplicate builds: Jenkins may have queued the job even though the hub did not read the response. The UI tells the operator to check Jenkins; `force=true` allows an explicit retry.

## API contracts

### `GET /api/v1/ci/targets`

Query: `service_id?`, `job_name?`. Permission `connectors:read`.

```json
{"items":[{"connector_id":"...","name":"Jenkins Laptop","environment":"local","base_url":"http://127.0.0.1:8080","job_name":"devsecops-hub-ci","priority":10,"health_status":"healthy","is_default":true,"eligible":true,"reason":null}]}
```

### `POST /api/v1/ci/trigger` (202)

Permission `require_any_permission(SCANS_TRIGGER, CONNECTORS_OPERATE)`: a developer may trigger a scan for a service, while only an operator may trigger an arbitrary job or connector. Body:

```json
{"service_id":"...","connector_id":null,"job_name":null,"strategy":"auto","force":false,"parameters":{"SERVICE_NAME":"payments-api"}}
```

`parameters` is an optional map, max 8 entries, key `^[A-Za-z_][A-Za-z0-9_]{0,63}$`, value max 200 chars. They are URL-encoded and sent to `/buildWithParameters`; the existing Jenkinsfile consumes `SERVICE_NAME`. Unknown parameters are ignored by Jenkins.

Response:

```json
{"status":"queued","trigger_id":"...","connector_id":"...","connector_name":"Jenkins Laptop","environment":"local","job_name":"devsecops-hub-ci","queue_url":"http://127.0.0.1:8080/queue/item/42/","attempts":[{"connector_id":"...","name":"Jenkins Cloud","status":"failed","http_status":502,"error":"Jenkins returned HTTP 502"}]}
```

All candidates fail → 502 with the same `attempts` array and `status: "failed"` or `"unknown"`.

### `GET /api/v1/ci/triggers?service_id=&limit=50`

Permission `connectors:read`. Returns newest first.

### `PUT /api/v1/services/{service_id}/ci-target` and `DELETE`

Permission `connectors:write`. Body `{"connector_id":"...","job_name":"devsecops-hub-ci","priority":100}`. Both service and connector must belong to the caller's workspace; otherwise 404.

### Connector create/patch additions

`environment: "local"|"vps"|"cloud"`, `priority: 1..1000`, `is_default: bool`, `timeout_seconds: 3..60`. Setting `is_default=true` clears the previous default in the same transaction.

## File structure

**Backend**
- Create: `backend/app/services/jenkins_router.py` — resolver, failover, trigger records.
- Create: `backend/app/services/jenkins_health.py` — probe and circuit-breaker helpers.
- Modify: `backend/app/models/domain.py` — columns and two models.
- Create: `migrations/20261201090000_hybrid-jenkins-targets.sql`.
- Modify: `backend/app/routes/settings_connectors.py` — connector fields, `/ci/*`, service binding.
- Modify: `backend/app/services/connectors_service.py` — extract `attempt_jenkins_trigger`, serialize new fields.
- Modify: `backend/app/core/config.py` — probe interval, stale window, trigger timeout.
- Modify: `backend/app/main.py` — optional probe loop in lifespan.
- Test: `backend/tests/test_jenkins_hybrid.py`.
- Modify: `backend/tests/db_seed.py` — seed target metadata.

**Frontend**
- Modify: `frontend/src/app/dashboard/connectors/page.tsx` — environment/priority/default/timeout fields, badges, set-default action.
- Modify: `frontend/src/app/dashboard/services/page.tsx` — CI target dialog and badge.
- Modify: `frontend/src/app/dashboard/connectors/page.tsx` — trigger dialog gains auto/explicit choice and attempt list.
- Modify: `frontend/src/lib/i18n/dictionaries/slices/en.flex.ts`, `id.flex.ts`, `en.pagesD.ts`, `id.pagesD.ts`.

**Docs**
- Modify: `DEPLOYMENT.md` — three reachability recipes.
- Modify: `docs/plan-trigger-build.md` — point to the router; keep the old endpoint documented as explicit mode.

---

### Task 1: Schema, models, and seeds

**Files:**
- Modify: `backend/app/models/domain.py` (`CIConnection`, add `ServiceCITarget`, `CIBuildTrigger`)
- Create: `migrations/20261201090000_hybrid-jenkins-targets.sql`
- Modify: `backend/tests/db_seed.py` (`seed_connector` accepts `environment`, `priority`, `is_default`, `timeout_seconds`; add `seed_service`)
- Test: `backend/tests/test_jenkins_hybrid.py`

**Interfaces:**
- Produces: `CIConnection.environment: str`, `.priority: int`, `.is_default: bool`, `.timeout_seconds: int`
- Produces: `ServiceCITarget(workspace_id, service_id, connector_id, job_name, priority)`
- Produces: `CIBuildTrigger(workspace_id, service_id, connector_id, job_name, status, queue_url, attempts_json, error_sanitized, actor_id, actor_email)`
- Produces: `async def seed_service(session, workspace_id, *, service_id, name) -> Service`

- [x] **Step 1: Write the failing test**

```python
@pytest.mark.asyncio
async def test_hybrid_schema_round_trip():
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        service_id = make_id("svc-ci")
        await seed_service(session, DEFAULT_TEST_WS_ID, service_id=service_id, name="payments-api")
        row = await seed_connector(
            session, DEFAULT_TEST_WS_ID, connector_id=make_id("jk-hybrid-schema"),
            provider="jenkins", name="Local", base_url="http://127.0.0.1:8080",
            environment="local", priority=5, is_default=True, timeout_seconds=7,
        )
        session.add(ServiceCITarget(
            id=make_id("svc-ci-target"), workspace_id=DEFAULT_TEST_WS_ID,
            service_id=service_id, connector_id=row.id,
            job_name="devsecops-hub-ci", priority=1,
        ))
        await session.commit()
        loaded = (await session.get(CIConnection, row.id))
        assert loaded.environment == "local"
        assert loaded.priority == 5
        assert loaded.is_default is True
        assert loaded.timeout_seconds == 7
```

- [x] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_jenkins_hybrid.py::test_hybrid_schema_round_trip -v`
Expected: FAIL with `TypeError: seed_connector() got an unexpected keyword argument 'environment'`.

- [x] **Step 3: Implement the models, migration, and seed parameters**

Add the columns and two models to `domain.py`; write the migration with `IF NOT EXISTS`, the partial unique default index, both tables, and the local-host backfill. Extend `seed_connector` with the four keyword arguments and defaults.

- [x] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_jenkins_hybrid.py::test_hybrid_schema_round_trip -v`
Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add backend/app/models/domain.py backend/tests/db_seed.py backend/tests/test_jenkins_hybrid.py migrations/20261201090000_hybrid-jenkins-targets.sql
git commit -m "feat(ci): add hybrid jenkins target schema"
```

### Task 2: Target resolver

**Files:**
- Create: `backend/app/services/jenkins_router.py`
- Test: `backend/tests/test_jenkins_hybrid.py`

**Interfaces:**
- Produces: `JenkinsTarget(connector_id, name, base_url, environment, job_name, priority, health_status, is_default)`
- Produces: `async def resolve_jenkins_targets(db, *, workspace_id, service_id=None, connector_id=None, job_name=None, force=False, now=None) -> list[JenkinsTarget]`

- [x] **Step 1: Write the failing tests**

```python
@pytest.mark.asyncio
async def test_resolver_prefers_default_then_priority():
    # seed connectors: default priority 50, cloud priority 10, local priority 1
    targets = await resolve_jenkins_targets(db_session, workspace_id=DEFAULT_TEST_WS_ID)
    assert [t.name for t in targets] == ["Default", "Cloud", "Local"]

@pytest.mark.asyncio
async def test_resolver_uses_service_binding_first():
    # bind service SVC to "Cloud"; resolve with service_id=SVC
    assert [t.name for t in targets][0] == "Cloud"

@pytest.mark.asyncio
async def test_resolver_skips_recent_auth_error_unless_forced():
    # mark cloud auth_error checked now
    assert "Cloud" not in [t.name for t in await resolve_jenkins_targets(...)]
    assert "Cloud" in [t.name for t in await resolve_jenkins_targets(..., force=True)]
```

- [x] **Step 2: Run tests to verify they fail**

Run: `pytest backend/tests/test_jenkins_hybrid.py -k resolver -v`
Expected: FAIL with `ImportError: cannot import name 'resolve_jenkins_targets'`.

- [x] **Step 3: Implement the resolver**

Query active Jenkins connectors in the workspace, apply the ordering and circuit-breaker rules from "Routing algorithm", resolve the job name with the documented precedence, and validate it with `jenkins_job_path`. Explicit `connector_id` returns one candidate and ignores health.

- [x] **Step 4: Run tests to verify they pass**

Run: `pytest backend/tests/test_jenkins_hybrid.py -k resolver -v`
Expected: PASS (3 tests).

- [x] **Step 5: Commit**

```bash
git add backend/app/services/jenkins_router.py backend/tests/test_jenkins_hybrid.py
git commit -m "feat(ci): resolve jenkins targets by binding, default, and health"
```

### Task 3: Failover trigger and API

**Files:**
- Modify: `backend/app/services/connectors_service.py` (extract `attempt_jenkins_trigger`)
- Modify: `backend/app/services/jenkins_router.py` (`trigger_jenkins`)
- Modify: `backend/app/routes/settings_connectors.py` (`POST /ci/trigger`, `GET /ci/targets`, `GET /ci/triggers`, service binding routes)
- Test: `backend/tests/test_jenkins_hybrid.py`

**Interfaces:**
- Produces: `AttemptResult(status: str, http_status: int | None, queue_url: str | None, error: str | None)`
- Produces: `async def attempt_jenkins_trigger(row, job_name, *, timeout_seconds, allowlist, parameters=None) -> AttemptResult`
- Produces: `async def trigger_jenkins(db, *, workspace_id, service_id, connector_id, job_name, strategy, force, parameters, actor_id, actor_email) -> dict`
- Consumes: `resolve_jenkins_targets()` from Task 2.

- [x] **Step 1: Write the failing tests**

```python
@pytest.mark.asyncio
async def test_trigger_fails_over_to_second_target(owner_cookies, monkeypatch):
    # first target returns 502, second returns 201 with Location
    res = await client.post("/api/v1/ci/trigger", json={"service_id": SVC, "strategy": "auto"})
    assert res.status_code == 202
    body = res.json()
    assert body["connector_name"] == "Cloud"
    assert body["attempts"][0]["http_status"] == 502

@pytest.mark.asyncio
async def test_trigger_all_targets_fail_returns_attempts(owner_cookies, monkeypatch):
    res = await client.post("/api/v1/ci/trigger", json={"job_name": "devsecops-hub-ci"})
    assert res.status_code == 502
    assert len(res.json()["attempts"]) == 2
    assert "s3cret" not in res.text

@pytest.mark.asyncio
async def test_explicit_connector_never_falls_back(owner_cookies, monkeypatch):
    res = await client.post("/api/v1/ci/trigger", json={"connector_id": LOCAL_ID, "strategy": "explicit"})
    assert res.status_code == 502
    assert len(res.json()["attempts"]) == 1

@pytest.mark.asyncio
async def test_timeout_is_unknown_and_not_retried(owner_cookies, monkeypatch):
    # first target raises httpx.ReadTimeout after the POST was sent
    res = await client.post("/api/v1/ci/trigger", json={"job_name": "devsecops-hub-ci"})
    assert res.status_code == 502
    assert res.json()["status"] == "unknown"
    assert len(res.json()["attempts"]) == 1

@pytest.mark.asyncio
async def test_ssrf_blocked_target_is_skipped_and_reported(owner_cookies):
    # connector host not in allowlist; auto trigger must still try the next target
    res = await client.post("/api/v1/ci/trigger", json={"job_name": "devsecops-hub-ci"})
    assert res.status_code in {202, 502}
    assert any(a["error"].startswith("SSRF") for a in res.json()["attempts"])

@pytest.mark.asyncio
async def test_binding_to_deleted_connector_falls_back(owner_cookies):
    # delete the bound connector, then trigger: resolver skips the stale binding
    res = await client.post("/api/v1/ci/trigger", json={"service_id": SVC})
    assert res.status_code == 202
    assert res.json()["connector_id"] != DELETED_ID

@pytest.mark.asyncio
async def test_parameters_reach_build_with_parameters(owner_cookies, monkeypatch):
    calls: list[dict] = []

    async def fake_safe_request(method, url, **kwargs):
        calls.append({"method": method, "url": url})
        return _fake_response(201, location="http://127.0.0.1:8080/queue/item/7/")

    monkeypatch.setattr(connectors_service, "safe_request", fake_safe_request)
    res = await client.post(
        "/api/v1/ci/trigger",
        json={"service_id": SVC, "parameters": {"SERVICE_NAME": "payments-api"}},
    )
    assert res.status_code == 202
    assert any("buildWithParameters?SERVICE_NAME=payments-api" in c["url"] for c in calls)

@pytest.mark.asyncio
async def test_developer_can_trigger_a_service_scan_but_not_an_arbitrary_job():
    from app.core.auth import auth_store

    developer = seed_owner_session(auth_store, email="hybrid-dev@a.local", role="developer")
    async with _client(developer) as client:
        allowed = await client.post("/api/v1/ci/trigger", json={"service_id": SVC})
        assert allowed.status_code == 202
        denied = await client.post("/api/v1/ci/trigger", json={"job_name": "devsecops-hub-ci"})
        assert denied.status_code == 403
```

- [x] **Step 2: Run tests to verify they fail**

Run: `pytest backend/tests/test_jenkins_hybrid.py -k trigger -v`
Expected: FAIL with 404 for `/api/v1/ci/trigger`.

- [x] **Step 3: Implement the failover path and routes**

Extract the HTTP attempt from `trigger_connector_build` without changing its behavior. When `parameters` is non-empty, POST to `buildWithParameters` with URL-encoded values; otherwise keep `/build`. Implement the timeout-as-unknown rule, write one `CIBuildTrigger` row per request, and audit `ci.build_triggered` with `{connector_id, job_name, attempts, status}`. Add the four routes and RBAC from the contracts. Enforce service and connector workspace membership on binding. A request with both `service_id` and `job_name` is allowed for operators; a developer request must carry `service_id` and is rejected with 403 without it.

- [x] **Step 4: Run tests to verify they pass**

Run: `pytest backend/tests/test_jenkins_hybrid.py -v`
Expected: PASS (schema, resolver, trigger, binding, tenant isolation).

- [x] **Step 5: Commit**

```bash
git add backend/app/services/connectors_service.py backend/app/services/jenkins_router.py backend/app/routes/settings_connectors.py backend/tests/test_jenkins_hybrid.py
git commit -m "feat(ci): trigger jenkins with ordered failover and history"
```

### Task 4: Connector metadata CRUD

**Files:**
- Modify: `backend/app/services/connectors_service.py` (`serialize_connector`, create/update)
- Modify: `backend/app/routes/settings_connectors.py` (request models)
- Test: `backend/tests/test_jenkins_hybrid.py`

**Interfaces:**
- Produces: `serialize_connector()` includes `environment`, `priority`, `is_default`, `timeout_seconds`.
- Produces: `_clear_other_defaults(db, workspace_id, connector_id)`.

- [x] **Step 1: Write the failing test**

```python
@pytest.mark.asyncio
async def test_setting_default_clears_the_previous_one(owner_cookies):
    # create two jenkins connectors, PATCH both is_default=true in sequence
    assert first["is_default"] is False after second patch
    assert second["is_default"] is True
```

- [x] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_jenkins_hybrid.py::test_setting_default_clears_the_previous_one -v`
Expected: FAIL because both rows stay default or the field is rejected.

- [x] **Step 3: Implement validation and single-default behavior**

Extend create/patch models, validate ranges, clear the previous default in the same transaction, and serialize the new fields.

- [x] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_jenkins_hybrid.py -k default -v`
Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add backend/app/services/connectors_service.py backend/app/routes/settings_connectors.py backend/tests/test_jenkins_hybrid.py
git commit -m "feat(ci): tag jenkins connectors with environment and priority"
```

### Task 5: Connector UI

**Files:**
- Modify: `frontend/src/app/dashboard/connectors/page.tsx`
- Modify: `frontend/src/lib/i18n/dictionaries/slices/en.pagesD.ts`, `id.pagesD.ts`

**Interfaces:**
- Consumes: serialized fields from Task 4; PATCH `/connectors/{id}` with `is_default` and metadata.

- [x] **Step 1: Add the fields and badge copy**

Add environment select (`local`, `vps`, `cloud`), priority and timeout inputs, default checkbox. Show badges `LOCAL/VPS/CLOUD`, `Default`, and `priority N` on each card. Add a "Jadikan default" action. Add keys `flex.connectors.environment`, `flex.connectors.environment.local|vps|cloud`, `flex.connectors.priority`, `flex.connectors.timeout`, `flex.connectors.default`, `flex.connectors.makeDefault`.

- [x] **Step 2: Run checks**

Run: `bunx tsc --noEmit && bun run lint && node scripts/i18n-audit.mjs && bun run build`
Expected: 0 errors, 0 blocking issues, build success.

- [x] **Step 3: Commit**

```bash
git add frontend/src/app/dashboard/connectors/page.tsx frontend/src/lib/i18n/dictionaries/slices/en.pagesD.ts frontend/src/lib/i18n/dictionaries/slices/id.pagesD.ts
git commit -m "feat(ui): tag jenkins connectors with environment and priority"
```

### Task 6: Service binding and trigger dialog

**Files:**
- Modify: `frontend/src/app/dashboard/services/page.tsx`
- Modify: `frontend/src/app/dashboard/connectors/page.tsx` (trigger dialog)
- Modify: `frontend/src/lib/i18n/dictionaries/slices/en.flex.ts`, `id.flex.ts`

**Interfaces:**
- Consumes: `GET /ci/targets`, `POST /ci/trigger`, `PUT/DELETE /services/{id}/ci-target`.

- [x] **Step 1: Add the service CI target dialog**

In each service card, add "CI target" showing the bound connector and job, opening a dialog with connector select, job name input, priority, Save, and Clear. Save calls PUT; Clear calls DELETE; both refresh the card.

- [x] **Step 1b: Rewire "Run scan" to the router**

Replace the `POST /scan-runs/trigger` call behind the service card's "Run scan" button with `POST /ci/trigger` body `{service_id, parameters: {SERVICE_NAME: svc.name}}`. Show the winning connector, environment, and queue URL in the toast; on failure, render the attempt list instead of a generic error. Do not create the placeholder `ScanRun` row anymore; the real run arrives through SARIF ingest. Keep `POST /scan-runs/trigger` documented as the manual/API queue for clients without Jenkins.

- [x] **Step 2: Upgrade the trigger dialog**

Replace the single job-name field with: a strategy toggle `Auto (failover)` vs `Connector ini`, optional job override, and a result panel listing each attempt (`name`, `status`, `http_status`). Both strategies call `/ci/trigger`; explicit sends `connector_id`. Show the last five rows from `/ci/triggers` under the dialog so an operator can see whether an earlier "unknown" actually queued.

- [x] **Step 3: Run checks**

Run: `bunx tsc --noEmit && bun run lint && node scripts/i18n-audit.mjs && bun run build`
Expected: 0 errors, 0 blocking issues, build success.

- [x] **Step 4: Commit**

```bash
git add frontend/src/app/dashboard/services/page.tsx frontend/src/app/dashboard/connectors/page.tsx frontend/src/lib/i18n/dictionaries/slices/en.flex.ts frontend/src/lib/i18n/dictionaries/slices/id.flex.ts
git commit -m "feat(ui): bind services to jenkins targets and show failover attempts"
```

### Task 7: Health probe, circuit breaker, and runbook

**Files:**
- Create: `backend/app/services/jenkins_health.py`
- Modify: `backend/app/core/config.py`, `backend/app/main.py`, `compose.prod.yml`
- Test: `backend/tests/test_jenkins_hybrid.py`
- Modify: `DEPLOYMENT.md`, `docs/plan-trigger-build.md`

**Interfaces:**
- Produces: `async def probe_jenkins_connector(db, row, *, timeout_seconds=3.0) -> tuple[str, int | None, str | None]`
- Produces: `async def probe_workspace_jenkins(db, workspace_id) -> int`
- Config: `jenkins_health_probe_seconds: int = 0` (disabled), `jenkins_health_stale_seconds: int = 300`.

- [x] **Step 1: Write the failing test**

```python
@pytest.mark.asyncio
async def test_probe_marks_auth_error_and_latency(monkeypatch):
    # fake safe_request returns 403
    status, latency, err = await probe_jenkins_connector(db_session, row)
    assert status == "auth_error"
    assert latency is not None
    assert "403" in err
```

- [x] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_jenkins_hybrid.py::test_probe_marks_auth_error_and_latency -v`
Expected: FAIL with `ImportError`.

- [x] **Step 3: Implement probe, loop, and config**

Probe with Basic auth, 3-second timeout, `safe_request` allowlist, and latency measurement. Start the loop in `lifespan` only when the interval is greater than 0; `compose.prod.yml` sets `JENKINS_HEALTH_PROBE_SECONDS=120`. Document the three reachability recipes and the timeout/no-retry rule.

- [x] **Step 4: Run the full verification**

Run: `pytest -q && bunx tsc --noEmit && bun run lint && node scripts/i18n-audit.mjs && bun run build`
Expected: all green.

- [x] **Step 5: Commit**

```bash
git add backend/app/services/jenkins_health.py backend/app/core/config.py backend/app/main.py compose.prod.yml backend/tests/test_jenkins_hybrid.py DEPLOYMENT.md docs/plan-trigger-build.md
git commit -m "feat(ci): probe jenkins health and document hybrid deployment"
```

## Acceptance criteria

1. Two connectors, one local `http` allowlisted and one cloud `https`, both listed by `/ci/targets`; default wins, then priority.
2. With the first target returning 502, auto trigger queues on the second and the response lists the failed attempt.
3. Explicit connector trigger never touches another target.
4. Service binding routes that service to its chosen connector and job.
5. All targets failing returns 502 with attempts, no secrets, and a `ci_build_triggers` row.
6. Timeout returns `status: "unknown"` and does not retry automatically.
7. `GET /ci/triggers` returns the newest trigger rows and the UI shows the last five.
8. A developer can press "Run scan" for a service, but a request without `service_id` is 403 for that role.
9. `SERVICE_NAME` reaches Jenkins as a `buildWithParameters` query value.
10. Health probe marks `auth_error`, `degraded`, `healthy`; a fresh `auth_error` is skipped unless forced.
11. Existing `POST /connectors/{id}/trigger`, `test_connector_trigger.py`, and the rest of the suite still pass.
12. tsc 0, lint 0, build success, i18n 0 blocking, Jenkins green at the final commit.

## Review focus

- **Every Jenkins unreachable:** the API must return 502 with attempts, not 500, and must not leak Basic headers or tokens.
- **Ambiguous timeout:** a request that may have queued must not be retried automatically; `status: "unknown"` and `force` are the escape hatch.
- **Local host without allowlist:** SSRF must return an actionable 400 naming the allowlist, not retry every target.
- **Deleted connector still bound:** resolver skips missing rows and falls back; binding APIs return 404.
- **Two defaults race:** the partial unique index and the clearing transaction must leave exactly one default.
- **Parameter injection into the Jenkins query string:** keys and values must be validated and URL-encoded; a value like `&BUILD=1` must not add a second parameter.
- **Developer permission boundary:** `scans:trigger` allows a service scan, never an arbitrary `job_name`; a request without `service_id` is 403 for that role.

## Rollout

1. Apply migration `20261201090000_hybrid-jenkins-targets.sql` before deploying the API.
2. Deploy backend and UI together; old `/connectors/{id}/trigger` remains compatible.
3. Set `environment` and `priority` on existing connectors; mark one default per workspace.
4. Bind services that need a specific controller.
5. Enable the health probe on the VPS (`JENKINS_HEALTH_PROBE_SECONDS=120`).
6. For a cloud hub reaching a laptop Jenkins, prefer Cloudflare Tunnel with access control; the Phase 2 pull agent is a separate plan.

## Out of scope

- Running or provisioning Jenkins.
- Jenkins shared-library changes.
- A pull agent for NAT-only Jenkins (Phase 2).
- Multi-workspace shared credentials.
- Self-signed TLS bypass; add `tls_verify` only if a real deployment needs it, with an allowlisted-host guard.
