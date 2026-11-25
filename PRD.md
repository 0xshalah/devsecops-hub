# Product Requirements Document (PRD) â€” DevSecOps Hub

- **Project**: `devsecops-hub`
- **Status**: v1.0 Release Ready (2026-11-25)
- **Model**: Personal-First (Self-Hosted via Docker Compose) -> SaaS-Ready (Multi-Tenant Control Plane)
- **Primary Stack**: Next.js 16 (App Router, TypeScript) + Tailwind CSS v4 + shadcn/ui + TanStack (Table/Query/Form), FastAPI (Python), PostgreSQL

## 1. Executive Summary & Positioning

`devsecops-hub` is a **Risk-Based DevSecOps Control Plane, Two-Way CI Orchestrator, and AI-Ready Security Dashboard**. Rather than acting as a noisy scanner dump, it focuses on **exploitability context (RBVM)** and **developer triage velocity**.

### Strategic Boundary (Control Plane, Not a CI Runner)
- **Execution stays in existing CI**: Heavy build and scan workloads (Docker builds, Gitleaks, Semgrep, Bandit, pip-audit, yarn audit, Trivy, Checkov, pytest, Cosign, OWASP ZAP) remain on the user's CI engine (Jenkins, GitHub Actions, GitLab CI, or self-hosted runners).
- **Control Plane lives in `devsecops-hub`**: Triggers pipelines via Two-Way CI Connectors, ingests standardized **SARIF 2.1.0** + **SBOM (CycloneDX/SPDX)** artifacts, enriches CVEs with **FIRST EPSS + CISA KEV + Asset Exposure**, evaluates **Fail-Closed Policy Gates**, and exposes structured security state to both humans (Web UI) and AI coding agents (MCP).

## 2. Three-Pillar Architecture

```text
[Web Console (Next.js 16 + shadcn/ui)]     [AI Agents: Claude Code / Cursor / CLI]
  - Collapsible Sidebar + Power Ctrl+K                |
  - Slide-over Triage Drawer                          | MCP (Streamable HTTP / stdio)
  - MTTR / Gate Pass Rate / Burn-down                 v
                  |                        +---------------------------------------+
                  | HTTPS / SSE            | MCP Thin Wrapper (Scoped + Guarded) |
                  v                        +-------------------+-------------------+
   +-----------------------------------------------------------v-------------------+
   |                     DevSecOps Hub Backend (FastAPI)                           |
   |  Auth & RBAC | SARIF 2.1.0 Ingest | RBVM (EPSS+KEV) | PolicyGate | Audit Log |
   +-------------------------------+-----------------------------------------------+
                                   |
               +-------------------+-------------------+
               |                                       |
               v                                       v
   [PostgreSQL + Artifact Storage]          [Two-Way CI Connectors]
   - Services, ScanRuns, Findings           - JenkinsConnector (MVP)
   - RiskScores, PolicyGates, SBOM          - GitHubActionsConnector
   - Immutable Triage AuditLogs             - GitLabCIConnector
                                                       |
                                                       v
                                         [User CI + Security Scanners]
```

## 3. Canonical Domain Entities

All database tables, API contracts, TypeScript types, and MCP tools use these five canonical entities:

1. **`Service`**: Tracked repository or microservice with `exposure` (`internet_facing_prod`, `internal_prod`, `staging`, `dev`), `default_branch`, `repo_url`, and `ci_connection_id`.
2. **`ScanRun`**: One pipeline execution for a `Service` (`external_run_id`, `git_sha`, `branch`, `trigger_source`, `status`, `gate_decision`, per-stage `stage_results`).
3. **`Finding`**: Deduplicated finding ingested primarily via **SARIF 2.1.0**, keyed by deterministic fingerprint `sha256(rule_id | file_path | start_line | service_id)` with `cwe_id`, `owasp_category`, and triage state (`open`, `in_progress`, `fixed`, `false_positive`, `risk_accepted`).
4. **`RiskScore`**: RBVM priority model combining `cvss_score`, `epss_score` (FIRST EPSS API), `is_kev` (CISA KEV), and `asset_exposure` into `composite_risk_score` (0-100) and `priority_band` (`P0_CRITICAL`, `P1_HIGH`, `P2_MEDIUM`, `P3_LOW`).
5. **`PolicyGate`**: Fail-closed CI/CD gate rules per workspace or `Service` returning `PASS`, `FAIL`, or `WARN`.

## 4. Core Functional Requirements

### 4.1 SARIF 2.1.0 Primary Ingestion & SBOM Support
- **SARIF 2.1.0 first**: Unified ingestion contract for Semgrep, Trivy (image & IaC), Gitleaks, Checkov, and OWASP ZAP; lightweight adapters only for non-SARIF tools (`bandit.json`, `pip-audit.json`, `yarn-audit.jsonl`, `junit.xml`, `cosign verify` JSON).
- **Fingerprint deduplication**: Identical findings across runs or tools collapse onto one `Finding` record via `sha256(rule_id + file_path + start_line + service_id)` so counts do not explode across builds.
- **SBOM (CycloneDX & SPDX)**: Persist component manifests per `Service` into `sbom_components` so zero-day CVEs can be traced across impacted services immediately without waiting for a re-scan.

### 4.2 Risk-Based Vulnerability Management (RBVM)
- **Auto-enrichment (free, no API key required)**:
  - Query **FIRST EPSS API** (`https://api.first.org/data/v1/epss`) for exploitation probability scores.
  - Sync **CISA KEV** catalog to flag actively exploited CVEs.
- **Composite Risk Score**: Combine `CVSS + EPSS + KEV flag + Service.exposure` (e.g., `internet_facing_prod` weighted higher than `staging`/`dev`) to drive real remediation priority.
- **OWASP Top 10 & CWE mapping**: Tag findings with CWE and OWASP categories for automated compliance summaries and recurring weakness trends per team/`Service`.

### 4.3 High-Velocity Triage UI/UX (`frontend/`)
Built on Next.js 16 + shadcn/ui + TanStack Table/Query/Form + KBar + Recharts (governed by `impeccable` and `devsecops-domain` skills):
- **Persistent Collapsible Sidebar + Power `Ctrl+K` Command Palette**:
  - Search CVEs directly (`CVE-2026-...`), jump to any `Service`, apply instant triage filters (`kev:true`, `status:open`, `priority:P0`), and trigger a re-scan.
- **Slide-over Detail Drawer**:
  - Clicking any row in the Findings table opens a right-side drawer without losing table scroll/filter state.
  - Displays code snippet, file path + line number, CVSS/EPSS/KEV/Composite Risk Score breakdown, OWASP/CWE mapping, remediation guidance, and one-click actions (`Mark False Positive`, `Accept Risk` with expiry, `Create Issue`).
- **Actionable Overview KPIs** (replacing vanity severity pie charts):
  - **MTTR** (Mean Time to Remediate) for Critical/KEV findings (target `< 7 days`).
  - **Security Gate Pass Rate** per PR / per `Service`.
  - **Vulnerability Burn-down** (new vs closed findings per week).

### 4.4 Fail-Closed Policy Gate & Immutable Audit Trail
- **Fail-Closed `PolicyGate`**: CI calls `POST /api/v1/runs/{run_id}/evaluate`. Default policy blocks (`FAIL`) on any un-triaged hardcoded secret, any `is_kev = true` CVE, or high-EPSS CVE on `internet_facing_prod`; emits `WARN` (PR comment) for Medium/Low.
- **Triage Audit Log**: Every status change (`false_positive`, `risk_accepted` with expiry date, `fixed`, `reopened`) writes an immutable entry recording `actor_type` (`human` | `mcp_agent` | `ci`), `actor_id`, justification `reason`, and timestamp.

### 4.5 Two-Way CI Connectors & Automated Evidence Reports
- **Two-Way `CIConnector`**: Trigger runs from the UI (`Scan Only` or `Scan + Deploy`), stream live stage progress/logs, and ingest artifacts (`JenkinsConnector` in Phase 1; `GitHubActionsConnector` and `GitLabCIConnector` in Phase 3).
- **Supply Chain Integrity**: Track immutable image digests (`sha256:...`), Cosign signatures, SBOM attestations, and reject `:latest`.
- **One-Click Evidence Report**: Export Markdown/PDF audit reports summarizing stage results, RBVM posture, OWASP mapping, triage audit trail, and Cosign digests.

### 4.6 Thin-Wrapper MCP Server (AI Coding Agents)
- Exposed via **Streamable HTTP** (`/mcp`, SaaS-ready) plus optional local **stdio** wrapper.
- Scoped API tokens (`mcp:read`, `mcp:trigger`, `mcp:triage_propose`) with strict guardrails: AI agents can inspect runs/findings/logs/SBOMs and trigger scan-only runs (`DEPLOY=false`), but **cannot** autonomously deploy to production or approve false positives without human sign-off.


### 4.7 Workspace Settings & Connector Health/Sync Contract
- **Settings Route (`/dashboard/settings`, shortcut `s t`)**: Vertical tabs layout (`General & Workspace`, `RBVM & SLA Policy`, `Threat Intel Feeds`, `Security & Guardrails`, `Notifications`, `Members & RBAC`) backed by `GET/PATCH /api/v1/settings` (audit-logged, masked secrets, `v1` AES-256-GCM key status, `threat_intel_cache` metrics).
- **Connector Health & Read-Only Sync (`/dashboard/connectors`)**: Never use generic refresh icons. Expose explicit **`Test Connection`** (`POST /api/v1/connectors/{id}/test`, strict 5s timeout, updates `health_status` + `last_error_sanitized`) and **`Sync Now`** (`POST /api/v1/connectors/{id}/sync`, async read-only metadata backfill with 60s cooldown, strictly never triggers CI builds/scans; `Run Scan` lives only on Services / Scan Runs). Display 3 health signals per card: Status Badge (`healthy|degraded|auth_error|unreachable`), separate `Last Synced` & `Last Webhook` timestamps, and sanitized error banner.
- **Connector Security & Idempotency**: AES-256-GCM (`v1:`, 12-byte nonce, AAD `workspace_id:connector_id`), DNS-pinned SSRF guard (`follow_redirects=False`, permanent block on `169.254.0.0/16` & `fe80::/10`), HMAC + 5-min anti-replay + `X-GitHub-Delivery` dedup, and 4-tuple idempotency `(ci_connection_id, external_run_id, git_sha, scanner_name)` on `scan_runs`.


### 4.8 Findings Triage Lifecycle & API Contract
- **Lifecycle Fields**: `status` (`open|in_progress|resolved|false_positive|risk_accepted`), immutable **`first_seen_at`** (NEVER reset when the same fingerprint re-appears on SARIF re-ingest), `last_seen_at`, `sla_due_at` (`first_seen_at + WorkspaceSettings.sla_targets_days`), auto-managed `resolved_at` (set on `resolved`, cleared on reopen), `triage_reason` (mandatory for `false_positive`/`risk_accepted`), and `risk_accepted_until` (bounded by `WorkspaceSettings.max_risk_acceptance_days`).
- **REST Endpoints**: `GET /api/v1/findings` (query params `q`, `status`, `severity`, `kev_only`, `sla_overdue`, `service_id`, `scanner_name`, `min_epss`, pagination, default sort `composite_risk_score DESC`), `GET /api/v1/findings/{id}` (evidence snippet, RBVM breakdown, OWASP/CWE, scan run refs, finding-specific `audit_trail`), `PATCH /api/v1/findings/{id}/triage` (validates policy limits and appends immutable `AuditLog`).
- **UI Drill-Down (`/dashboard/findings`)**: Supports URL query params (`?kev=true&status=open`, `?sla_overdue=true&status=open`, `?min_epss=0.5`) linked directly from `Ctrl+K` Command Palette (`Open KEV Findings`, `SLA Overdue Findings`) and Overview KPIs, with a right-side **Slide-over Detail Drawer** preserving table scroll and filter state.


### 4.9 Overview KPI Metrics & Drill-Down Contract
- **Endpoint**: `GET /api/v1/metrics/overview?window=30d|90d|180d&service_id=...` returning Executive Summary counts (`open_total`, `open_kev_count`, `sla_overdue_count`, `risk_accepted_active_count`, `risk_accepted_expiring_soon_count`), Honest MTTR, Policy Gate Pass Rate + period-over-period delta + `top_block_reasons`, weekly Vulnerability Burn-down (`new_findings`, `resolved_findings`, `net_open_backlog`), 4 Open Age Buckets, Top 5 At-Risk Services, and 5 Recent Policy Gate Verdicts.
- **Honest MTTR Rule**: Compute `resolved_at - first_seen_at` strictly for `status == "resolved"` within the selected window, **excluding** `false_positive` and `risk_accepted`. Empty tiers MUST return `null` (rendered as `â€”` in UI, never `0`).
- **Age Bucket Drill-Down**: Group active findings (`open`, `in_progress`) by `first_seen_at` into `0_7d`, `8_30d`, `31_90d`, `90_plus_d` stacked by severity (`critical|high|medium|low`) with a separate `risk_accepted` series. Clicking any bucket/segment drills directly into `/dashboard/findings?status=open&age_bucket=...&severity=...` backed by `GET /api/v1/findings?age_bucket=...`.


### 4.10 Hybrid InsForge Auth, HttpOnly Cookie Sessions & FastAPI Security Control Plane
- **Single Identity Provider (InsForge Auth)**: `auth.users` in InsForge is the sole identity provider (no dual auth or separate password storage in FastAPI). Next.js uses `@insforge/sdk/ssr` (`createServerClient`, `createAuthActions`, `createRefreshAuthRouter`, and `src/proxy.ts` `updateSession`) so `insforge_refresh_token` and access cookies stay server-owned `HttpOnly` cookies â€” zero raw tokens in `localStorage` or Client Components.
- **Strict Trust Boundary (BFF Proxy -> FastAPI -> InsForge Postgres)**: Frontend routes all mutations and sensitive reads (`ci_connections`, `findings` triage, `workspace_settings`, `scan_runs`, `metrics`, `audit_logs`) through the Next.js BFF proxy (`/api/backend/[...path]`), which forwards the verified InsForge access JWT as `Authorization: Bearer <jwt>` to FastAPI. PostgREST client roles (`anon`, `authenticated`) have `ci_connections` fully revoked and all domain/audit/membership writes revoked via RLS hardening (`migrations/20261124003104_harden-rls-control-plane.sql`), leaving client PostgREST strictly read-only (for future Realtime).
- **FastAPI JWT & Postgres Bridge**: FastAPI (`app/core/database.py` + `app/core/auth.py`) connects to InsForge Direct Postgres via SQLAlchemy 2.0/`asyncpg` (`ssl=require`, `pool_pre_ping=True`, `pool_recycle=1800`, PgBouncer `DB_POOLER_MODE` support, `lifespan` engine disposal, and `/api/v1/health/ready` `SELECT 1` probe; with async SQLite fallback for local `pytest`), verifies InsForge Auth JWTs (signature via JWKS/`INSFORGE_JWT_SECRET`, `exp`, `sub`), auto-bootstraps a personal workspace on first sign-up (`bootstrap_personal_workspace`), and resolves `active_workspace`, `workspaces`, `role`, and `permissions[]` (`GET /api/v1/auth/me`, `POST /api/v1/auth/switch-workspace`).
- **Full PostgreSQL Domain Persistence (Zero In-Memory Leak)**: All 6 domain services (`workspace_settings`, encrypted `ci_connections` with atomic 60s SQL cooldown, `threat_intel_cache` bulk upsert + batch enrichment, atomic SARIF ingestion with 4-tuple `scan_runs` idempotency and non-reset `first_seen_at`, indexed `findings` CRUD/triage + append-only `audit_logs` in single DB transactions, and SQL-native `metrics/overview` aggregations) run directly against InsForge PostgreSQL (`migrations/20261124120500_batch2-schema-parity-and-indexes.sql` + idempotent `backend/scripts/seed_dev.py`).
- **Read-Only InsForge Realtime (`scan_runs:%`) & Private SARIF Storage (`sarif-archives`)**: `migrations/20261124122500_batch3-realtime-and-sarif-storage.sql` registers channel pattern `scan_runs:%` with workspace-member `SELECT` RLS on `realtime.channels`, enforces default-deny RLS (zero client `INSERT` policies) on `realtime.messages` to prevent forged events, and publishes sanitized payloads via `public.notify_scan_run_change()`. Raw SARIF payloads are gzip-compressed (`sha256`, 25 MB limit) and archived behind FastAPI into private bucket `sarif-archives` at `{workspace_id}/{service_id}/{scan_run_id}/{scanner_name}.sarif.gz` with resilient fallback (`sarif_archive_status='failed'` never breaks Policy Gate verdicts), RBAC/anti-IDOR download (`GET /api/v1/scan-runs/{id}/sarif` + `sarif_downloaded` audit log), and automated retention pruning (`POST /api/v1/settings/retention/run` respecting `raw_sarif_retention_days`).
- **RBAC Role Matrix**: `owner` (full workspace + RBAC), `appsec` (settings, connectors, policy gates, triage), `developer` (read + triage + scan-only triggers), `auditor` (read-only findings/metrics/audit logs; `403` on triage or settings mutations).
- **Profile vs Settings Separation**: Personal identity, password, active device sessions, and personal CLI tokens live at `/dashboard/profile` (4 vertical tabs, accessed via `SidebarFooter` Profile Dropdown & `Ctrl+K`), strictly separate from workspace governance at `/dashboard/settings`.


### 4.11 Central Permission-Based RBAC & Anti-IDOR Contract
- **Single Source of Truth (`backend/app/core/rbac.py`)**: 20 flat `resource:action` permissions (`metrics:read`, `findings:read`, `findings:triage_fix`, `findings:triage_risk`, `scans:read`, `scans:trigger`, `policies:read`, `policies:write`, `connectors:read`, `connectors:write`, `connectors:operate`, `intel:sync`, `settings:read`, `settings:write_policy`, `settings:write_security`, `members:read`, `members:write`, `audit:read`, `profile:self`, `auth:session`) exposed as sorted `permissions[]` in `GET /api/v1/auth/me`.
- **4-Role Deny-by-Default Matrix**: `owner` (all 20); `appsec` (all except `settings:write_security` & `members:write`); `developer` (`metrics:read`, `findings:read`, `findings:triage_fix`, `scans:read`, `scans:trigger`, `policies:read`, `profile:self`, `auth:session`); `auditor` (all read-only permissions + `profile:self` + `auth:session`).
- **Enforcement**: Segregation of Duties on triage, Settings Split Guard, Last-Owner Guard (`409`), cross-tenant `404` anti-IDOR, and frontend `can()`/`canAny()`/`RequirePermission` without hardcoded role checks.

## 5. PostgreSQL Data Model (Core Tables)

All domain tables include `workspace_id` for strict multi-tenant isolation (ready for PostgreSQL Row-Level Security).

| Table | Key Columns | Purpose |
| :--- | :--- | :--- |
| `workspaces` | `id`, `name`, `slug`, `plan`, `created_at` | Tenant boundary |
| `users` | `id`, `email`, `password_hash`, `name`, `created_at` | Accounts |
| `workspace_members` | `workspace_id`, `user_id`, `role` (`owner`/`admin`/`member`/`viewer`) | RBAC |
| `ci_connections` | `id`, `workspace_id`, `provider`, `base_url`, `encrypted_credentials`, `config_json` | Encrypted CI credentials |
| `services` | `id`, `workspace_id`, `name`, `repo_url`, `default_branch`, `exposure`, `ci_connection_id` | Tracked services & asset exposure |
| `scan_runs` | `id`, `workspace_id`, `service_id`, `external_run_id`, `trigger_source`, `git_sha`, `branch`, `status`, `gate_decision`, `started_at`, `finished_at` | Pipeline execution history |
| `stage_results` | `id`, `scan_run_id`, `stage_name`, `tool`, `status`, `duration_ms`, `summary_json`, `log_ref` | Per-stage telemetry |
| `findings` | `id`, `workspace_id`, `service_id`, `first_run_id`, `last_run_id`, `fingerprint`, `tool`, `rule_id`, `file_path`, `start_line`, `snippet`, `cve_id`, `cwe_id`, `owasp_category`, `cvss_score`, `epss_score`, `is_kev`, `composite_risk_score`, `priority_band`, `status`, `triage_reason`, `triage_expires_at`, `resolved_at` | Deduplicated RBVM findings |
| `supply_chain_artifacts` | `id`, `scan_run_id`, `service_id`, `image_name`, `digest`, `cosign_verified`, `attestation_verified`, `sbom_format`, `sbom_ref` | Image digest & signing records |
| `sbom_components` | `id`, `workspace_id`, `service_id`, `artifact_id`, `name`, `version`, `purl`, `license` | Cross-service SBOM index |
| `policy_gates` | `id`, `workspace_id`, `service_id`, `fail_closed`, `rules_json`, `enabled` | Quality gate definitions |
| `api_tokens` | `id`, `workspace_id`, `name`, `token_hash`, `prefix`, `scopes`, `last_used_at`, `revoked_at` | CI ingest & MCP tokens |
| `audit_logs` | `id`, `workspace_id`, `actor_type`, `actor_id`, `action`, `target_type`, `target_id`, `reason`, `metadata_json`, `created_at` | Immutable triage & action audit trail |

## 6. Phased Implementation Roadmap

### Phase 1 -- Personal MVP, SARIF 2.1.0 & Jenkins Connector (Weeks 1-2) -- **Completed (100%)**
- [x] Scaffold hardened Docker packaging (`compose.prod.yml`, non-root Dockerfiles for `frontend`, `backend`, `mcp`, Caddy auto-HTTPS, and `DEPLOYMENT.md`) plus SQL migrations for `Service`, `ScanRun`, `Finding`, `PolicyGate`, `AuditLog`.
- [x] Clean up `frontend/` starter, wire `@insforge/sdk/ssr` `HttpOnly` cookie sessions + GitHub/OIDC SSO (`/api/auth/oauth`, `/auth/callback`, `/api/v1/auth/ensure-workspace`), 10/10 public craft overhaul, collapsible sidebar + power `Ctrl+K` shell.
- [x] Implement `JenkinsConnector` (`test_connection`, `trigger_run`, `get_run_status`, `get_stage_logs`).
- [x] Implement **SARIF 2.1.0** primary parser + fingerprint deduplication + thin adapters (`bandit`, `pip-audit`, `yarn-audit`, `junit`).
- [x] Build Overview (MTTR, Gate Pass Rate, Burn-down), Scan Runs timeline, and Findings table with **Slide-over Detail Drawer**.

### Phase 2 â€” RBVM Enrichment, Fail-Closed Policy Gate & Supply Chain (Weeks 3â€“4) â€” **Completed (~100%)**
- [x] Integrate **FIRST EPSS API** + **CISA KEV** sync job + `CompositeRiskScore` calculator (`CVSS + EPSS + KEV + Service.exposure`) + OWASP/CWE mapper.
- [x] Build Fail-Closed `PolicyGate` evaluation + immutable triage workflow (`False Positive`, `Risk Accepted` with expiry & SoD RBAC).
- [x] Add CycloneDX (1.4â€“1.7) & SPDX (2.3) SBOM ingestion (`POST /api/v1/ingest/sbom`), cross-service CVE & package search (`GET /api/v1/sbom/search`), Cosign/Sigstore digest & attestation viewer (`POST /api/v1/ingest/attestation`, `GET /api/v1/attestations`), hardened RLS (`migrations/20261124140000_phase2-sbom-cosign-supply-chain.sql`), and one-click Markdown/PDF (`fpdf2`) Evidence Report export (`GET`/`POST /api/v1/evidence/export`).

### Phase 3 -- Thin-Wrapper MCP Server, Multi-CI, SSO & Production Packaging (Weeks 5-6) -- **Completed (100% v1.0 Release Ready)**
- [x] Build Thin-Wrapper MCP Server (`mcp/server.py`, Streamable HTTP port `8001` + `stdio`) backed by SHA-256 scoped `dsh_mcp_...` tokens (`mcp_tokens`, `/api/v1/mcp-tokens`, `mcp:read`, `mcp:trigger`, `mcp:triage_propose`), 7 curated tools calling FastAPI REST API only (zero DB bypass), and `mcp_token:<name>` audit logging.
- [x] Add `GitHubActionsConnector` (`backend/app/connectors/github_actions.py`: GitHub App RS256 JWT + Fine-Grained PAT fallback, SSRF-guarded, `workflow_dispatch`, `sync_runs`) + signed webhook handler (`POST /api/v1/webhooks/github` with `X-Hub-Signature-256` & `X-GitHub-Delivery` anti-replay). (`GitLabCIConnector` live adapter remains optional.)
- [x] Add `OutboundNotifier` for Slack (Block Kit), Discord (dynamic Embeds), and WhatsApp (Meta Cloud API + Generic/Fonnte Webhook) with AES-256-GCM encrypted configs, SSRF guard, routing/cooldown dispatcher, `/api/v1/notifiers`, and UI management (`migrations/20261124150000_phase3-mcp-tokens-and-notifiers.sql`).

### Phase 4 â€” SaaS Hardening (Weeks 7â€“10)
- [ ] Async worker queue (Redis + ARQ/Celery) for large SARIF/SBOM ingestion and EPSS/KEV enrichment.
- [ ] S3 / Cloudflare R2 / MinIO object storage for raw artifacts with retention policies.
- [ ] PostgreSQL Row-Level Security (RLS), GitHub/Google OAuth, plan quotas, billing, and optional outbound relay agent for private Jenkins.

## 7. Proposed Repository Structure

```text
devsecops-hub/
â”œâ”€â”€ PRD.md
â”œâ”€â”€ README.md
â”œâ”€â”€ AGENTS.md / CLAUDE.md / GEMINI.md
â”œâ”€â”€ .agents/skills/        # 26 skills (superpowers, impeccable, humanizer, frontend, devsecops-domain)
â”œâ”€â”€ .aislop/config.yml     # Anti-slop & code quality gate
â”œâ”€â”€ docker-compose.yml
â”œâ”€â”€ backend/
â”‚   â”œâ”€â”€ app/
â”‚   â”‚   â”œâ”€â”€ main.py
â”‚   â”‚   â”œâ”€â”€ core/          # config, security, encryption, database
â”‚   â”‚   â”œâ”€â”€ models/        # SQLAlchemy + Alembic migrations
â”‚   â”‚   â”œâ”€â”€ schemas/       # strict Pydantic schemas
â”‚   â”‚   â”œâ”€â”€ routes/        # auth, services, runs, findings, sbom, gates, evidence
â”‚   â”‚   â”œâ”€â”€ connectors/    # base.py, jenkins.py, github_actions.py, gitlab.py
â”‚   â”‚   â”œâ”€â”€ parsers/       # sarif.py (primary), sbom.py, bandit.py, pip_audit.py, yarn_audit.py, junit.py, cosign.py
â”‚   â”‚   â””â”€â”€ services/      # rbvm.py (EPSS + CISA KEV), policy_gate.py, evidence_export.py, audit.py
â”‚   â””â”€â”€ tests/
â”œâ”€â”€ mcp/
â”‚   â””â”€â”€ server.py          # Thin-wrapper MCP server (Streamable HTTP + stdio)
â”œâ”€â”€ frontend/
â”‚   â””â”€â”€ src/               # Next.js 16 + shadcn/ui + TanStack dashboard
â””â”€â”€ docs/
```
