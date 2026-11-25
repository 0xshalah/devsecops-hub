---
name: devsecops-domain
description: Domain architecture, canonical data model, RBVM risk scoring, SARIF 2.1.0 ingestion contract, high-velocity triage UI patterns, and mandatory verification rules for devsecops-hub.
---

# devsecops-hub Domain Contract

Apply this skill for every backend, frontend, database, CI connector, and MCP change in `devsecops-hub`.

## 1. Canonical Domain Entities (Do Not Rename or Invent Variants)

Always use these five canonical domain concepts across PostgreSQL tables, Pydantic schemas, TypeScript types, REST endpoints, and MCP tools:

1. **`Service`** (`services` table): A tracked repository or microservice with `exposure` (`internet_facing_prod`, `internal_prod`, `staging`, `dev`), `default_branch`, `repo_url`, and `ci_connection_id`.
2. **`ScanRun`** (`scan_runs` table): One pipeline execution for a `Service`, linked to `external_run_id`, `git_sha`, `branch`, `trigger_source`, `status`, `gate_decision` (`PASS` | `FAIL` | `WARN`), and per-stage telemetry (`stage_results`).
3. **`Finding`** (`findings` table): Deduplicated vulnerability or secret finding ingested primarily via **SARIF 2.1.0** (with thin adapters only for non-SARIF tools like `bandit`, `pip-audit`, `yarn-audit`).
   - Deterministic fingerprint: `sha256(rule_id + "|" + file_path + "|" + start_line + "|" + service_id)`.
   - Always map `cwe_id` and `owasp_category` where available.
   - Triage states: `open`, `in_progress`, `fixed`, `false_positive`, `risk_accepted` (requires `triage_reason` and optional `triage_expires_at`).
4. **`RiskScore`** (`risk_scores` or embedded composite fields on `findings`): Risk-Based Vulnerability Management (RBVM) priority computed from:
   - `cvss_score` (0.0-10.0)
   - `epss_score` (0.0-1.0, enriched via FIRST EPSS API `https://api.first.org/data/v1/epss`)
   - `is_kev` (boolean, enriched via CISA Known Exploited Vulnerabilities catalog)
   - `asset_exposure` (weight from `Service.exposure`)
   - Produces `composite_risk_score` (0-100) and `priority_band` (`P0_CRITICAL`, `P1_HIGH`, `P2_MEDIUM`, `P3_LOW`).
5. **`PolicyGate`** (`policy_gates` table): Fail-closed CI/CD gate rules per workspace or service.
   - Default fail-closed rule: block (`FAIL`) on any un-triaged hardcoded secret, any `is_kev = true` finding, or `epss_score >= 0.7` in `internet_facing_prod`; emit `WARN` / PR comment for Medium/Low.

## 2. Ingestion & Supply Chain Contract

- **SARIF 2.1.0 first**: Treat SARIF 2.1.0 as the primary ingestion contract (Semgrep, Trivy, Gitleaks, Checkov, OWASP ZAP).
- **SBOM (CycloneDX / SPDX)**: Persist parsed components into `sbom_components` per `Service` so new CVEs can be traced across services immediately without waiting for a re-scan.
- **Immutable Supply Chain**: Track image `digest` (`sha256:...`), Cosign signature verification, and SBOM attestation; reject `:latest`.

## 3. UI/UX Triage Contract (`frontend/`)

- **Persistent Shell**: Every dashboard route must use the collapsible sidebar + power **`Ctrl+K` / `Cmd+K` Command Palette** (`kbar`).
- **Power Command Palette**: Must support searching CVE IDs (e.g., `CVE-2026-...`), jumping to a `Service`, applying quick triage filters (`kev:true`, `status:open`, `priority:P0`), and triggering a re-scan.
- **Slide-over Detail Drawer**: Clicking a row in the Findings table opens a right-side slide-over drawer (preserving table scroll/filter context) showing: code snippet/location, CVSS + EPSS + KEV + Composite Risk Score breakdown, OWASP/CWE mapping, remediation guidance, and inline actions (`Mark False Positive`, `Accept Risk`, `Create Issue`).
- **Actionable Overview KPIs**: Prioritize engineering metrics over generic severity pie charts:
  - **MTTR** for Critical/KEV findings (target `< 7 days`)
  - **Security Gate Pass Rate** per PR / per `Service`
  - **Vulnerability Burn-down** (new vs closed per week)
- Use `tabular-nums` for all metrics, durations, scores, and counts.


- **Workspace Settings (`/dashboard/settings`, shortcut `s t`)**: Use vertical shadcn/ui `Tabs` (6 tabs: General & Workspace, RBVM & SLA Policy, Threat Intel Feeds, Security & Guardrails, Notifications, Members & RBAC). Always mask secrets, log every `PATCH /api/v1/settings` to `audit_logs`, and reject link-local/metadata CIDRs permanently.
- **Connector Cards (`/dashboard/connectors`)**: Never use generic Refresh icons. Always use explicit **`Test Connection`** (5s sync timeout) and **`Sync Now`** (async read-only backfill, 60s cooldown, never triggers CI builds/scans; `Run Scan` belongs strictly to Services/Scan Runs). Always display 3 signals: Status Badge, separate `Last Synced` & `Last Webhook` timestamps, and sanitized error message.


- **Findings Lifecycle Non-Reset Rule**: `first_seen_at` MUST NEVER be reset when an existing fingerprint re-appears on SARIF re-import (update only `last_seen_at` and `last_run_id`). Auto-populate `resolved_at` on `resolved` and clear it when reopened. Require `triage_reason` for `false_positive`/`risk_accepted`, bound `risk_accepted_until <= WorkspaceSettings.max_risk_acceptance_days`, and record every transition in `audit_logs`.
- **Findings Endpoints & URL Drill-Down**: `GET /api/v1/findings` (default sort `composite_risk_score DESC`), `GET /api/v1/findings/{id}`, `PATCH /api/v1/findings/{id}/triage`; `/dashboard/findings` must honor URL query params (`?kev=true&status=open`, `?sla_overdue=true&status=open`) wired into `Ctrl+K`.


- **Overview KPI & Honest MTTR (`GET /api/v1/metrics/overview`)**: Compute MTTR (`mean`, `median/P50`, `p90`) strictly from `status == "resolved"` (`resolved_at - first_seen_at`), excluding `false_positive` and `risk_accepted`; empty tiers MUST return `null` (UI renders `â€”`). Age buckets (`0_7d`, `8_30d`, `31_90d`, `90_plus_d`) must keep `risk_accepted` separate and drill down to `/dashboard/findings?age_bucket=...` backed by `GET /api/v1/findings?age_bucket=...`.


- **Hybrid InsForge + FastAPI Control Plane Contract**: InsForge Auth (`auth.users`) is the single identity provider (no dual auth). Next.js uses `@insforge/sdk/ssr` (`createServerClient`, `createAuthActions`, `createRefreshAuthRouter`, `src/proxy.ts` `updateSession`) with server-owned `HttpOnly` cookies (NEVER `localStorage` or raw tokens in Client Components) and forwards the InsForge JWT via `/api/backend/[...path]` (`Authorization: Bearer`) to FastAPI. PostgREST client roles (`anon`, `authenticated`) have zero access to `ci_connections` and zero write access to domain/governance/audit tables (`migrations/20261124003104_harden-rls-control-plane.sql`). FastAPI (`app/core/database.py` + `app/core/auth.py`) verifies InsForge JWTs (signature, `exp`, `sub`) and resolves `workspace_memberships` from InsForge Direct Postgres (`asyncpg` + SSL `require`, `pool_recycle=1800`, PgBouncer `DB_POOLER_MODE`, `/api/v1/health/ready` `SELECT 1`, with async SQLite test fallback for `pytest`). All 6 production domain services (`settings_service`, `connectors_service`, `threat_intel_service`, `ingest_service`, `findings_service`, `metrics_service`, plus `audit_service`) persist directly to PostgreSQL with zero in-memory stores, single-transaction `audit_logs`, 4-tuple `scan_runs` idempotency, non-reset `first_seen_at`, and SQL-native `metrics/overview` aggregations (`migrations/20261124120500_batch2-schema-parity-and-indexes.sql`). Live `scan_runs` updates use read-only InsForge Realtime (`scan_runs:%` with `realtime.channels` member RLS, default-deny RLS on `realtime.messages` with zero client `INSERT` policies, and `notify_scan_run_change()` trigger). Raw SARIF archives are stored gzip-compressed in private bucket `sarif-archives` strictly behind FastAPI (`storage_service.py`, `retention_service.py`, `GET /api/v1/scan-runs/{id}/sarif`, `POST /api/v1/settings/retention/run`, `migrations/20261124122500_batch3-realtime-and-sarif-storage.sql`). Roles: `owner`, `appsec`, `developer`, `auditor` (`auditor` is strictly read-only). Keep personal account/sessions at `/dashboard/profile` separate from workspace config at `/dashboard/settings`.


- **Central Permission-Based RBAC (`backend/app/core/rbac.py` & `frontend/src/lib/permissions.tsx`)**: Enforce 23 flat `resource:action` permissions (including `sbom:read`, `sbom:write`, `evidence:export`) across `owner`, `appsec`, `developer`, `auditor` (deny-by-default). Frontend MUST gate nav, `Ctrl+K`, and actions via `can()`/`canAny()`/`RequirePermission` from `/api/v1/auth/me` `permissions[]` â€” NEVER hardcode `user.role === "owner"`. Enforce Segregation of Duties (`findings:triage_fix` vs `findings:triage_risk`), Settings Split Guard (`settings:write_policy` vs `settings:write_security`), Last-Owner Guard (`409`), and cross-tenant `404` anti-IDOR.
- **Phase 2 Supply Chain & Evidence Export Contract**: Persist CycloneDX (1.4â€“1.7) & SPDX (2.3) SBOMs in `sbom_documents`/`sbom_components` (`POST /api/v1/ingest/sbom`, `GET /api/v1/sbom/documents`, `GET /api/v1/sbom/search`), Cosign/Sigstore metadata in `artifact_attestations` (`POST /api/v1/ingest/attestation`, `GET /api/v1/attestations`, strictly validating `^sha256:[a-f0-9]{64}$`), all with hardened read-only RLS (`migrations/20261124140000_phase2-sbom-cosign-supply-chain.sql`). Export audit-ready Markdown and portable pure-Python PDF (`fpdf2`) reports via `GET`/`POST /api/v1/evidence/export` (`evidence:export` required; `developer` gets `403`) with `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`, `X-Evidence-SHA256`, and `evidence_exported` audit logging.

## 4. Security & Audit Non-Negotiables

- Every database query must filter by `workspace_id` (anti-BOLA).
- Every triage state change (`false_positive`, `risk_accepted`, `mitigated`, `reopened`) must write an immutable record to `audit_logs` with `actor_type` (`human` | `mcp_agent` | `ci`), `actor_id`, `reason`, and `expires_at`.
- **Phase 3 Thin-Wrapper MCP Server, GitHub Actions & Outbound Notifiers Contract**: `mcp/server.py` (official `mcp` `FastMCP`, `--transport streamable-http` port `8001` & `--transport stdio`) MUST call FastAPI REST API via `httpx.AsyncClient` using SHA-256 hashed scoped `dsh_mcp_...` tokens (`mcp_tokens`, `/api/v1/mcp-tokens`, scopes `mcp:read`, `mcp:trigger`, `mcp:triage_propose` â€” NEVER direct DB queries, NEVER `risk_accepted`/`false_positive`, audit actor `mcp_token:<name>`). `GitHubActionsConnector` (`backend/app/connectors/github_actions.py`, GitHub App RS256 JWT + PAT fallback, `POST /api/v1/webhooks/github` with `X-Hub-Signature-256` & `X-GitHub-Delivery` anti-replay) and `OutboundNotifier` (`backend/app/notifiers/providers.py`, Slack Block Kit / Discord Embed / WhatsApp Meta Cloud & Fonnte, `/api/v1/notifiers`, best-effort cooldown dispatcher) MUST pass all outbound URLs through `core/ssrf.py` and encrypt all secrets with `core/crypto.py` (`migrations/20261124150000_phase3-mcp-tokens-and-notifiers.sql` with RLS + `REVOKE ALL` from `anon, authenticated`).

- **v1.0 Release Ready (SSO & Hardened Production Packaging)**: GitHub & Enterprise OIDC SSO flow uses PKCE + anti-CSRF `state` cookies (`/api/auth/oauth` -> `/auth/callback`) exchanging codes server-side via `@insforge/sdk/ssr` into `HttpOnly` cookies, followed by `POST /api/v1/auth/ensure-workspace` which enforces `ALLOW_SELF_SIGNUP` (returning `403 Invite required for this workspace` + `oauth_login_denied` audit log when invite-only). Production containers (`frontend/Dockerfile` Next.js 16 standalone on `node:24-alpine`, `backend/Dockerfile` & `mcp/Dockerfile` on `python:3.12-slim`) run strictly as non-root users behind `compose.prod.yml` + Caddy auto-HTTPS (`Caddyfile.example`, `.env.prod.example`, `DEPLOYMENT.md`).

## 5. Mandatory Verification Before Completion

Before marking any task or feature complete, run and verify:
1. Relevant unit/integration tests (`pytest` for backend, typecheck/build for `frontend/`).
2. Code quality & anti-slop check (`aislop` / `oxlint` + `tsc --noEmit`).
3. Confirm zero secrets or unencrypted credentials were introduced.
