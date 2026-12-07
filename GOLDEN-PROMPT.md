# DevSecOps Hub — ULTRA GOLDEN PROMPT

**Hand this entire file to the implementation agent. Do not paraphrase it into chat.**
**Spec body is English on purpose: it is code-facing. The owner speaks Indonesian; the agent must
report back in Indonesian.**

---

## 0. MISSION

You are the sole implementation agent for `C:\Users\Administrator\Projects\devsecops-hub`.

Take this application from “feature-rich dashboard” to an operable security control plane by
finishing **all four readiness waves** defined in `docs/platform-readiness-plan.md` — observability,
backup/DR, performance, identity, data governance, integrations, release engineering, security
assurance, accessibility, API platform, AI/MCP governance, and commercial controls.

This is a **program of work**, not one giant commit. Work batch by batch. Do not stop after one
wave. Do not mark a batch done because the file exists. A batch is done only when its acceptance
command passes, its evidence is written, its commit is pushed, and Jenkins is green on the pushed
SHA that contains it.

The final deliverable is not “all code written”. It is:

1. A green build where every sector has either a passing acceptance test or a **named external
   blocker** with the exact missing credential/third party.
2. `docs/evidence/waves/` containing one evidence file per batch, with literal command output.
3. `docs/platform-readiness-plan.md` updated with a per-sector score, dated, and a list of residual
   gaps.
4. No secrets, no fabricated screenshots, no invented invoices, no “10/10” without proof.

If you can only do part of the program, finish the highest-risk batch that is still open, commit it,
and write a resumable handoff. Never turn an unverified claim into a checked box.

---

## 1. NON-NEGOTIABLES (violating any of these fails the task)

1. **Never destroy local data.** Do not `docker compose down -v`, `DROP DATABASE devsecops`, reset
   volumes, or rewrite history. Drill databases must use a new name and must be dropped only after
   verification.
2. **No secrets in the repo, prompt, logs, audit metadata, API responses, or evidence files.**
   Never print a password/token. Treat `backend/.env`, `.env.prod`, the Jenkins admin password,
   `INSFORGE_JWT_SECRET`, `CREDENTIALS_ENCRYPTION_KEY`, `METRICS_TOKEN`, `CRON_SECRET`, and minted
   JWTs as [REDACTED].
3. **Preserve the existing contract.** Current backend suite is **234 passed**. Never delete or
   weaken a test to make a new feature pass. Add tests; fix code.
4. **Every new i18n key exists in both** `frontend/src/lib/i18n/dictionaries/slices/en.flex.ts` and
   `id.flex.ts` (or the matching `en.core.ts` / `id.core.ts` slice). `node scripts/i18n-audit.mjs`
   must report `blocking issues: 0`.
5. **UI copy in Indonesian, code/comments/commits in English, no em dash in UI copy.**
6. **Cross-tenant access is always 404, never 403**, and lists must never leak another workspace’s
   rows. New endpoints reuse or tighten the parent capability’s `require_permission`.
7. **Migrations are idempotent** (`IF NOT EXISTS`, sane defaults) and must be applied to the real
   local Postgres, not only SQLite. Every new migration needs a rollback plan.
8. **Do not touch `frontend/src/components/ui/*`** unless the feature is impossible otherwise.
   Prefer existing components and Tailwind tokens.
9. **One batch = one commit.** Commit style: `feat(scope): …`, `fix(scope): …`, `test(scope): …`,
   `docs: …`, `chore(ci): …`.
10. **No fake completion.** If an external service is unavailable, implement a deterministic
    sandbox/fake, test it, and mark the external verification as **BLOCKED** with the exact missing
    input. Do not use a screenshot or invoice you did not produce.

---

## 2. VERIFIED FACTS — checked 2026-12-05

Treat this block as ground truth. Re-run `git rev-parse HEAD` before starting; a prompt/docs commit
may have moved HEAD after this was written.

| Fact | Value |
|---|---|
| Repo | `C:\Users\Administrator\Projects\devsecops-hub` |
| Baseline commit | `4abe40c4031438fbd43eb27faab391317927d8e3` (`docs: record platform controls CI build`) |
| Last verified CI | Jenkins **#85 SUCCESS** on `c5de8be6f3ac31f435ed7758d31fd3fcfe39d0dd`, 151727 ms |
| Backend tests | **234 passed**, ~97 s, `backend/pytest.ini` → `testpaths = tests` |
| Frontend i18n | **1759 keys, 0 blocking** |
| Node / bun | Node **v26.13.1**, bun **1.4.5** |
| Python venv | `C:\Users\Administrator\Projects\devsecops-hub-dev\venv\Scripts\python.exe` (**3.12.10**) |
| Local Postgres | container `dsh-pg`, host port **5433**. It may be stopped: `docker start dsh-pg` |
| Backend | FastAPI, `backend/app/main.py`, port **8000** |
| Frontend | Next.js 16 + bun, port **3000**, proxy prefix `/api/backend` |
| Jenkins | `http://127.0.0.1:8080`, job `devsecops-hub-ci` |
| Jenkins password file | `C:/ProgramData/Jenkins/.jenkins/secrets/initialAdminPassword` (never echo it) |
| Current feature baseline | Metrics/status/maintenance, backup/restore/drill, legal holds, entitlements, tenant-isolation tests, MCP kill switch, platform page, status page, SDK stubs |
| Current scores | O1/O2/O3/O4 partial, D1/D2/D3/D4 partial; Wave 2–4 partial. Read section 21 of the plan. |

Commands that actually work in this environment (Git Bash, not PowerShell):

```bash
cd C:/Users/Administrator/Projects/devsecops-hub
git rev-parse HEAD
docker start dsh-pg
docker exec dsh-pg psql -U postgres -d devsecops -c 'select 1'
cd backend && C:/Users/Administrator/Projects/devsecops-hub-dev/venv/Scripts/python.exe -m pytest -q
cd ../frontend && bunx tsc --noEmit
cd ../frontend && bun run lint
cd ../frontend && node scripts/i18n-audit.mjs
cd ../frontend && bun run build
```

Do not use `python` from PATH for backend work; it is a Hermes venv without the project deps.
Do not use `python3` either; use the explicit venv path above.

---

## 3. CURRENT STATE — do not rebuild what already exists

| Area | Reality |
|---|---|
| Auth | FastAPI cookie sessions, InsForge hybrid/JWT path, 4 fixed roles (`owner`, `appsec`, `developer`, `auditor`), MCP token scopes, session revocation. No MFA, SCIM, custom roles, break-glass. |
| RBAC | `backend/app/core/rbac.py`; `require_permission` / `require_any_permission`; cross-tenant tests exist. |
| DB | SQLAlchemy async models in `backend/app/models/domain.py`; SQLite in tests, Postgres in local runtime; migrations are forward-only `.sql` under `migrations/`. |
| Observability | `backend/app/core/metrics.py`, `/metrics`, `/api/v1/status`, `MAINTENANCE_MODE`, Prometheus/Alertmanager files, runbooks. No distributed trace, SLO/error budget, synthetic login/ingest check, or persistent production monitoring. |
| Backup/DR | `scripts/backup_postgres.sh`, `restore_postgres.sh`, `migration_dry_run.sh`, `backup_storage.py`, `restore_storage.py`, `dr_drill.sh`; `dr_drill_ok` on local counts `2,57,89`. No PITR, tenant-scoped restore, or full network failover. |
| Performance | Server paging, indexes, export caps. No 100k seed, p95 budget gate, N+1 query-count test, queue/worker, or per-tenant rate limit. |
| Data governance | Soft delete/Trash, retention, audit log, **legal hold implemented**, **entitlements/usage implemented**. No data inventory, DSAR export/delete, redaction policy, residency, subprocessor list. |
| Integrations | Jenkins presets/probe/routing/history. No GitHub/GitLab parity, outbound webhook attempt store/DLQ/replay, rotation grace, connector SLO. |
| Release | Jenkins tests/lint/build/i18n/SCA/optional SARIF gate; `scripts/smoke_test.sh`; no artifact signing, staging deploy, canary, flags, or one-command rollback. |
| Security | ASVS tests, SSRF guard, AES-GCM, HMAC webhook, RBAC matrix, `secret_scan.mjs`. No formal ASVS map, DAST, external pen test, IR tabletop, or disclosure policy. |
| Accessibility | i18n key parity only; no axe, keyboard transcript, screen-reader test, 360px/RTL screenshots. |
| API | FastAPI OpenAPI, `/api/v1`, SDK stubs, contract doc. No uniform error envelope, idempotency keys, sandbox token, or contract test that blocks breaking changes. |
| AI/MCP | Scoped tokens, audit, approval table, **kill switch implemented**. No prompt-injection eval, data-exfiltration test, per-token cost/quota, or approval UI for all risky tools. |
| Commercial | Entitlements and usage API/UI; service/finding quota. No billing provider, trial/dunning, invoice, proration, or tax. |

Files you will almost certainly touch:

```text
backend/app/main.py
backend/app/core/{auth,config,rbac,database,metrics}.py
backend/app/models/domain.py
backend/app/routes/*.py
backend/app/services/*.py
backend/tests/*.py
frontend/src/app/dashboard/**
frontend/src/config/nav-config.ts
frontend/src/lib/i18n/dictionaries/slices/*.ts
frontend/src/lib/permissions.tsx
migrations/*.sql
ops/**
scripts/**
docs/**
Jenkinsfile
compose.prod.yml
```

Never edit another Hermes profile, never run `git push --force`, never edit generated `.next/` or
`node_modules/`.

---

## 4. EXECUTION PROTOCOL

### 4.1 Baseline gate (do this first, every session)

```bash
cd C:/Users/Administrator/Projects/devsecops-hub
git status --short
git rev-parse HEAD
docker start dsh-pg
cd backend && C:/Users/Administrator/Projects/devsecops-hub-dev/venv/Scripts/python.exe -m pytest -q
```

If the baseline is red, stop and fix the baseline before adding features. If `dsh-pg` is missing,
report the blocker; do not silently switch to SQLite for the runtime.

### 4.2 One batch at a time — red/green/refactor

For each batch:

1. Write the failing test first (backend or frontend).
2. Run only that test and confirm it fails for the expected reason.
3. Implement the smallest complete change.
4. Run the focused test, then the full suite.
5. Apply the migration to local Postgres and inspect with `\d`.
6. Run the frontend gates.
7. Smoke the real UI with a session if the batch changes UI.
8. Write `docs/evidence/waves/<batch-id>.md` with literal command output and SHA.
9. Commit **only that batch**; push.
10. Trigger Jenkins and verify the exact SHA.

Never stage with `git add -A` after a long background command; stage explicit paths.

### 4.3 CI trigger and proof

Never put the Jenkins password in a command that gets logged in a report. Run it in a shell that
reads the file, and report only the build number/result/SHA.

```bash
PW=$(tr -d '\r\n' < C:/ProgramData/Jenkins/.jenkins/secrets/initialAdminPassword)
JAR="$(mktemp)"
CRUMB=$(curl -s -c "$JAR" -u "admin:$PW" \
  http://127.0.0.1:8080/crumbIssuer/api/json | sed -E 's/.*"crumb":"([^"]+)".*/\1/')
curl -s -b "$JAR" -u "admin:$PW" -H "Jenkins-Crumb: $CRUMB" -X POST -o /dev/null \
  -w 'trigger:%{http_code}\n' \
  "http://127.0.0.1:8080/job/devsecops-hub-ci/buildWithParameters?SERVICE_NAME=devsecops-hub&SARIF_FILE=docs/evidence/local/semgrep.sarif&PATH_EXTRA=C:/Users/Administrator/AppData/Roaming/npm;C:/Users/Administrator/AppData/Local/Programs/Python/Python312;C:/Program%20Files/nodejs"
```

Proof field: `.../job/devsecops-hub-ci/<N>/api/json?tree=number,building,result,duration` and
`.../api/json?tree=actions[lastBuiltRevision[SHA1]]`. A green build on another SHA is not proof.

### 4.4 Evidence file template

```markdown
# <BATCH-ID> — <title>
- Date:
- Commit:
- Environment: local Postgres container dsh-pg; backend 127.0.0.1:8000; frontend 127.0.0.1:3000
## What changed
## Acceptance commands (literal output)
## Browser/UI proof (if applicable)
## Migration proof (if applicable)
## Residual gaps / BLOCKED items
## Jenkins <N> <RESULT> on <SHA> (<duration> ms)
```

---

## 5. BATCH PLAN — FINISH ALL WAVES IN THIS ORDER

The authoritative definitions are in `docs/platform-readiness-plan.md` sections 4–17. Read them.
The table below is the execution order and the non-negotiable exit test for each batch.

### Wave 1 close-out (do not skip before Wave 2)

| Batch | Deliverable | Exit test |
|---|---|---|
| O1 | Close log contract gaps: `request_id`, `workspace_id`, actor type, route, status, duration; no token/SARIF/PII; route histogram and DB pool gauges. | New test asserts labels and absence of secrets; `/metrics` scrape contains series. |
| O2 | End-to-end trace for API→DB→connector; dashboard for p95/error rate. Use OpenTelemetry if installable; otherwise a correlation-ID trace model with explicit limitation. | One request yields a trace ID in logs and trace store; dashboard query returns p95/error rate. |
| O3 | SLO + error budget, 500/cron/DB alerts, runbook. | Inject a 500 and a failed cron; both reach firing; runbook followed by a second person or recorded as blocked. |
| O4 | Status page (exists), maintenance mode (exists), monthly game-day runbook and postmortem. | Game-day execution record with timeline, RTO, and one action item. |
| D1 | Backup policy with RPO/RTO, encrypted scheduled backup, failure alert, monitoring. | Backup file + checksum + failed-run alert; encryption verified by decrypting one copy. |
| D2 | Tenant-scoped restore drill; prove tenant B rows absent. | Restore into clean DB; counts match; one tenant export contains only its rows. |
| D3 | Migration dry-run + checksum + rollback plan per new migration; expand/contract policy. | Dry-run passes on a copy; rollback statement is in the migration note. |
| D4 | DR game day: DB + object storage loss; RTO measured. | `docs/evidence/waves/D4.md` with timestamps; object-storage restore dry-run; full network failover marked blocked if no second host. |

### Wave 2 — performance, identity, data governance

| Batch | Deliverable | Exit test |
|---|---|---|
| P1 | Deterministic seed of 100 services / 100k findings + load report. | One command creates seed and emits p50/p95/p99; findings endpoint within agreed p95 budget (set budget in doc, default 500 ms). |
| P2 | Query-plan audit for findings, scan runs, audit logs, metrics, SBOM; N+1 guard. | Query-count test for every list endpoint; no list exceeds budget; `EXPLAIN` evidence. |
| P3 | DB-backed job queue/worker for evidence, archive, digest, retest; retry, timeout, DLQ, metrics. | Request returns 202; worker processes job; a forced failure lands in DLQ and is visible. |
| P4 | Per-tenant/token rate limit, backpressure, capacity and cost-per-1k-finding doc. | Burst test returns 429 without health failure; health stays 200; capacity table exists. |
| I1 | Custom roles/ABAC with explicit permission sets; cannot exceed owner. | Role matrix test: 403/404 correct; owner-only permissions cannot be granted to a custom role. |
| I2 | TOTP MFA + recovery codes + step-up for purge/role change. | Login MFA test; step-up required for purge/role change; recovery code works once. |
| I3 | SCIM 2.0 users/groups + per-workspace SSO enforcement. | SCIM create/patch/delete; deprovision revokes sessions; SSO enforcement rejects password login. |
| I4 | Service accounts, break-glass owner with approval, session/device list. | Token scope/expiry/rotation; break-glass needs approval and is audited; revoke one/all works. |
| G1 | Data inventory: table, owner, classification, retention, legal basis. | Data map reviewed; each table has retention; doc has no secrets/PII. |
| G2 | Legal hold + purge guard. **Already implemented** — verify and extend to automatic retention purge. | Existing test plus auto-purge hold test; release is audited. |
| G3 | DSAR export/delete per user/tenant, with proof. | Export contains only requested tenant/user; delete verified by counts and audit certificate. |
| G4 | PII redaction in logs/evidence/notifications; residency and subprocessor docs. | Redaction test with a known PII string; docs list subprocessors/regions. |

### Wave 3 — integrations, release, security assurance

| Batch | Deliverable | Exit test |
|---|---|---|
| N1 | Provider adapter + GitHub Actions and GitLab CI trigger/ingest parity. | Contract tests with stub HTTP servers for both providers; no real network needed. |
| N2 | Outbound/inbound webhook delivery store: attempt, response, retry, DLQ, replay. | Forced 3 failures go to DLQ; replay succeeds; audit trail. |
| N3 | Secret rotation with grace period and audit. | Rotate connector secret; old secret works during grace, then fails; audit shows both. |
| N4 | Connector health SLO, sandbox connector, per-provider rate limit. | Sandbox never sends a real build; health dashboard/API; 429 on burst. |
| R1 | Immutable artifact: image digest, app SBOM, signature/provenance. | `docker image inspect` digest + SBOM + signature verification command. |
| R2 | Migration gate + smoke test in pipeline; fail closed. | A failed migration blocks deploy; smoke failure blocks promote. |
| R3 | Staging deploy, promote, one-command rollback, deploy audit. | Rollback under 10 min or exact measured time; audit row has actor/SHA/result. |
| R4 | Feature flags + canary 10%→100%. | Flag off hides/denies feature at API level; canary evidence. |
| S1 | Threat model + ASVS 5.0 mapping per flow. | Every auth/ingest/connector/storage/MCP/automation flow has mitigation + test link. |
| S2 | CI gates: SAST, SCA, secret scan, container scan, critical blocks merge. | Deliberate critical dependency or secret fails CI; clean build passes. |
| S3 | DAST + external pen test + remediation. | DAST run against local; external pen test marked BLOCKED if no vendor; remediation log. |
| S4 | IR plan, disclosure policy, tabletop, evidence pack. | Tabletop record; evidence pack maps claims to tests; no fake report. |

### Wave 4 — accessibility, API, AI/MCP, commercial

| Batch | Deliverable | Exit test |
|---|---|---|
| U1 | axe/WCAG 2.2 AA on overview, findings, settings, platform, status. | 0 critical/serious; axe version/date/SHA recorded. If browser unavailable, mark BLOCKED, do not claim. |
| U2 | Keyboard/focus/screen-reader flows. | Keyboard-only completion transcript for login→findings→triage→settings; focus visible. |
| U3 | 360/768/1280 + RTL. | Screenshots at each width; no horizontal scroll; RTL core pages. |
| U4 | Empty/loading/error/unauthorized states + i18n quality. | Tests or screenshots for each state; no hardcoded JSX copy; Indonesian copy reviewed. |
| A1 | Uniform error envelope (`code`, `message`, `request_id`, `details`), pagination policy, idempotency key for risky mutations. | Contract test for errors; same key replays one result; different payload conflicts 409. |
| A2 | OpenAPI examples + working Python/TypeScript SDK. | SDK calls health/findings/ingest against local API; examples in OpenAPI. |
| A3 | Sandbox token/data; token rate limit/quota. | Sandbox token cannot touch primary workspace; over-quota 429. |
| A4 | Webhook docs + changelog + contract test. | Signature/retry/replay/event types documented; breaking-change test fails. |
| M1 | MCP scope policy engine, deny-by-default, tool docs. | Out-of-scope tool returns 403; policy unit tests. |
| M2 | Human approval for risky agent actions + kill switch (exists) + audit. | Risky action pends; approve executes; reject cancels; kill switch 403. |
| M3 | Prompt-injection and exfiltration eval suite. | Adversarial corpus cannot make agent read another tenant or leak a secret; results recorded. |
| M4 | Per-token audit/cost/quota and safe examples. | Cost per token visible; quota enforced; docs complete. |
| C1 | Plan + entitlement model. **Partially implemented** — close seats/scans/retention and plan transitions. | API reads plan; limits enforced; audit. |
| C2 | Accurate usage metering/export. | Usage equals event-derived count; CSV/JSON export; over-quota test. |
| C3 | Billing provider integration with idempotent webhook, trial/dunning. | Sandbox provider invoice + duplicate webhook no double charge; live Stripe marked BLOCKED if no key. |
| C4 | Quota enforcement + admin usage dashboard. | Over-quota tenant blocked; other tenant unaffected; dashboard. |

### 5.1 Cut order (only if a hard blocker or time box forces it)

Do **not** cut: legal hold, cross-tenant 404, secret redaction, backup restore, migration rollback,
MCP kill switch, quota enforcement.

Cut last, in this order:

1. Commercial billing polish (invoice PDF, tax, proration) — keep sandbox webhook and quota.
2. Canary/blue-green and feature-flag UI — keep API flag.
3. RTL and screen-reader transcript — keep axe critical fixes.
4. External pen test — keep DAST and remediation log; mark vendor BLOCKED.
5. GitHub App OAuth UI — keep provider adapter and token-based contract tests.

---

## 6. ANTI-BUG RULES (repo-specific)

1. **SQLite tests and Postgres runtime differ.** New columns/types must work in both. Test
   `Base.metadata.create_all` in SQLite and apply the real SQL to `dsh-pg`.
2. **Never use `datetime.utcnow()`.** Existing code uses timezone-aware `utcnow()`; naive vs aware
   comparisons have bitten this repo before.
3. **`AsyncSession` is not thread-safe.** Do not share a session across tasks; use a new session in
   the worker/cron path.
4. **Every new route** needs `require_permission`/`require_any_permission`; no naked `Depends(get_db)`
   with authorization inferred from the UI.
5. **Every list endpoint** filters `workspace_id`; test a second tenant. 404 for direct IDs.
6. **Every mutation** writes an audit log with actor, action, resource, and sanitized metadata.
7. **Every external call** has a timeout, bounded retries with backoff, and a sanitized error. No
   infinite retry loops.
8. **Every background job** has a terminal state, attempt count, `next_attempt_at`, and DLQ.
9. **Do not put a 100k-row loop in a request.** Use SQL aggregation, `generate_series`, or a worker.
10. **Do not use `any` in new TypeScript public types.** No `new Date()` during React render
    (oxlint `react(purity)` fails); compute at data load.
11. **Do not call `setState` synchronously inside `useEffect`.** The lint gate rejects it; put
    fetches in an async function and guard with an `active` flag.
12. **Do not add an i18n key to only one locale.** Run the audit after every UI batch.
13. **Do not hide a failing gate with `|| true`.** The only allowed exception is an explicitly
    documented external scanner that is not available; record it as BLOCKED.
14. **Do not use `git add -A`** after a long-running command. Stage explicit files.
15. **Do not rebuild the frontend while a stale `next start` holds port 3000.** Kill the listener
    first; a stale process serves old code and makes smoke tests lie.

---

## 7. ACCEPTANCE COMMANDS (run before every commit)

```bash
cd C:/Users/Administrator/Projects/devsecops-hub/backend
C:/Users/Administrator/Projects/devsecops-hub-dev/venv/Scripts/python.exe -m pytest -q
# expected: 234 passed at baseline, increasing with new tests; zero failures
```

```bash
cd C:/Users/Administrator/Projects/devsecops-hub/frontend
bunx tsc --noEmit                 # expected: exit 0, no output
bun run lint                      # expected: exit 0
node scripts/i18n-audit.mjs       # expected: blocking issues: 0
bun run build                     # expected: "Compiled successfully" and exit 0
```

```bash
cd C:/Users/Administrator/Projects/devsecops-hub
bash -n scripts/*.sh
node scripts/secret_scan.mjs      # expected: secret_scan_ok
python -m py_compile scripts/*.py sdk/python/*.py
```

```bash
# migration proof (replace file)
docker exec -i dsh-pg psql -U postgres -d devsecops -v ON_ERROR_STOP=1 < migrations/<file>.sql
docker exec dsh-pg psql -U postgres -d devsecops -c '\d <table>'
```

```bash
# smoke, with backend/frontend running from the new build
bash scripts/smoke_test.sh http://127.0.0.1:8000
```

Browser smoke (required for any UI batch): start the backend and frontend from the new build, log in
with a real session, open the changed page, click the primary action, and record the network status
and a screenshot in `docs/evidence/waves/<batch>.md`. If the environment has no browser automation,
say exactly which UI step is unverified; do not claim it.

---

## 8. EXTERNAL BLOCKERS — policy

Some batches cannot be fully verified in this environment. Do not fake them.

| Capability | Likely blocker | What to do |
|---|---|---|
| Stripe/live billing | no Stripe key | Implement `SandboxBillingProvider` with signed, idempotent webhooks and a fake invoice; mark live Stripe **BLOCKED**. |
| GitHub App / GitLab OAuth | no App credentials/network | Implement provider adapter + local stub HTTP contract tests; mark OAuth install **BLOCKED**. |
| External pen test | no vendor | Run DAST/local fuzz, write scope and remediation log; mark vendor **BLOCKED**. |
| Real network DR failover | one host | Run logical restore/tenant restore; mark primary-host failover **BLOCKED**, with RTO from the local drill. |
| axe/screen reader | no browser/driver | Try installing the tool; if unavailable, mark U1/U2 **BLOCKED**, keep checklist. |
| Live InsForge storage | no service key | Run storage backup/restore against a local fake/HTTP stub; mark live bucket **BLOCKED**. |

A BLOCKED item is not a completed 10/10. It is a documented gap that does not stop unrelated batches.

---

## 9. REPORT-BACK CONTRACT

After each batch:

```text
BATCH: <id> — <title>
COMMIT: <sha>
FOCUSED TEST: <command> → <passed count>
FULL TEST: <command> → <passed count>
FRONTEND: tsc <0> | lint <0> | i18n <keys/0> | build <ok>
MIGRATION: <file> applied to dsh-pg, \d output attached
BROWSER: <url/action/status/screenshot path> or BLOCKED: <exact step>
EVIDENCE: docs/evidence/waves/<id>.md
JENKINS: #<n> <SUCCESS/FAILURE> on <sha> (<duration> ms)
RESIDUAL: <what is still a claim or blocked>
```

At the end of each wave, append a short status table to `docs/platform-readiness-plan.md`:
sector, score before, score after, evidence link, remaining gap. Do not change a score without a
test/evidence link.

---

## 10. WHAT NOT TO DO

- Do not rewrite the app, redesign the UI, or migrate the database engine.
- Do not replace FastAPI/Next.js/SQLAlchemy, introduce a second auth system, or add a queue service
  that requires a new server if a DB-backed worker is enough.
- Do not weaken tests, delete assertions, or mark a batch done because the UI renders.
- Do not use mock screenshots, fake invoices, invented rows, or an image of a dashboard that was
  not queried.
- Do not commit `.env`, keys, tokens, cookies, certificates, dumps, or customer data.
- Do not touch `frontend/src/components/ui/*` unless required; do not change unrelated formatting.
- Do not run destructive Docker commands against `dsh-pg` or the primary database.
- Do not claim “all 12 sectors 10/10” if any external blocker or residual gap remains.

---

## 11. FINAL SCORECARD (must be filled with evidence, not adjectives)

| Sector | Target | Evidence file | Blocked/gap |
|---|---|---|---|
| 1 Observability | 10/10 | `docs/evidence/waves/O*.md` | |
| 2 Backup/DR | 10/10 | `docs/evidence/waves/D*.md` | |
| 3 Performance | 10/10 | `docs/evidence/waves/P*.md` | |
| 4 Identity | 10/10 | `docs/evidence/waves/I*.md` | |
| 5 Data governance | 10/10 | `docs/evidence/waves/G*.md` | |
| 6 Integrations | 10/10 | `docs/evidence/waves/N*.md` | |
| 7 Release | 10/10 | `docs/evidence/waves/R*.md` | |
| 8 Security assurance | 10/10 | `docs/evidence/waves/S*.md` | |
| 9 Accessibility | 10/10 | `docs/evidence/waves/U*.md` | |
| 10 API platform | 10/10 | `docs/evidence/waves/A*.md` | |
| 11 AI/MCP | 10/10 | `docs/evidence/waves/M*.md` | |
| 12 Commercial | 10/10 | `docs/evidence/waves/C*.md` | |

If you finish the program, the plan document must contain a dated table with a score and an
evidence path for every sector. If you do not finish, the table must say exactly which batch is
next, which commit is the resume point, and which external input is missing.

**Start now: baseline gate, then O2. Do not ask for permission between batches.**
