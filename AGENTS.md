# Agent Instructions â€” devsecops-hub

Read [`PRD.md`](./PRD.md) and [`.agents/skills/devsecops-domain/SKILL.md`](./.agents/skills/devsecops-domain/SKILL.md) before making any architectural, schema, API, or UI change.

## Installed Skills (`.agents/skills/` â€” 26 total)

1. **Domain Contract (`devsecops-domain`) â€” ALWAYS ON**:
   - Use only the five canonical domain entities across DB, API, TypeScript, and MCP: `Service`, `ScanRun`, `Finding`, `RiskScore`, and `PolicyGate`.
   - Treat **SARIF 2.1.0** as the primary ingestion contract with fingerprint deduplication `sha256(rule_id | file_path | start_line | service_id)` and SBOM (CycloneDX/SPDX) persistence.
   - Prioritize findings via **RBVM** (`CVSS + FIRST EPSS + CISA KEV + Service.exposure`) + OWASP/CWE mapping.
   - Enforce the triage UI shell across all dashboard pages: **collapsible sidebar + power `Ctrl+K` command palette** (CVE search, service jump, `kev:true`/`status:open` filters, trigger re-scan) + **Slide-over Detail Drawer** on findings tables + actionable KPIs (**MTTR**, **Security Gate Pass Rate**, **Vulnerability Burn-down**).
2. **Engineering Workflow (`superpowers`)**:
   - Use `brainstorming` and `writing-plans` before non-trivial features.
   - Follow `test-driven-development` for backend routes, parsers, RBVM scoring, connectors, policy gates, and MCP tools.
   - Use `systematic-debugging` on failures (root cause first, no blind patches).
   - Follow `verification-before-completion`: never claim a feature is done without running tests and `aislop`/lint/typecheck.
3. **Frontend Architecture & Design (`impeccable` + Next.js/shadcn/TanStack skills)**:
   - Apply `impeccable` for visual craft, typography, contrast, and layout polish.
   - Apply `kiranism-shadcn-dashboard`, `next-best-practices`, `shadcn`, `tanstack-query`, `tanstack-form`, `vercel-react-best-practices`, `vercel-composition-patterns`, and `web-design-guidelines` for all code inside `frontend/`.
4. **Copy & Documentation (`humanizer`)**:
   - Apply `humanizer` to all user-facing UI microcopy, READMEs, docs, and generated evidence reports.
5. **Code Quality & Anti-Slop (`aislop`)**:
   - Enforce `.aislop/config.yml` (`maxFunctionLoc: 80`, `maxFileLoc: 400`, `maxNesting: 5`, `maxParams: 6`, `failBelow: 75`).
   - Zero dead code, swallowed exceptions, hallucinated imports, or trivial meta-comments.

## Security Non-Negotiables
- Scope every PostgreSQL query by `workspace_id` (anti-BOLA).
- Encrypt all CI credentials at rest; never log or echo secrets.
- Write an immutable `audit_logs` record on every triage change (`actor_type`, `actor_id`, `reason`, `expires_at`).
- Keep the MCP Server as a thin wrapper over the REST API: allow read + scan-only triggers (`DEPLOY=false`), never autonomous production deploys or unapproved false-positive overrides.

## Mandatory Verification Gate Before Completion
Before declaring any feature or task complete:
1. Run `aislop` (or `oxlint` + `tsc --noEmit` for `frontend/`) and confirm zero blocking issues.
2. Run backend `pytest` / frontend build checks and verify passing output.

<!-- INSFORGE:START -->
## InsForge backend

This project uses [InsForge](https://insforge.dev): an all-in-one, open-source Postgres-based backend (BaaS) that gives this app a database, authentication, file storage, edge functions, realtime, an AI model gateway, and payments through one platform.

- **Project:** **devsecops-hub** (API base `https://u5svqww4.ap-southeast.insforge.app`)
- **Skills:** these InsForge skills are installed for supported coding agents. Reach for them before implementing any InsForge feature instead of guessing the API:
  - `insforge`: app code with the `@insforge/sdk` client (database CRUD, auth, storage, edge functions, realtime, AI, email, and Stripe payments).
  - `insforge-cli`: backend and infrastructure via the `insforge` CLI (projects, SQL, migrations, RLS policies, storage buckets, functions, secrets, payment setup, schedules, deploys).
  - `insforge-debug`: diagnosing failures (SDK/HTTP errors, RLS denials, auth and OAuth issues) and running security or performance audits.
  - `insforge-integrations`: wiring external auth providers (Clerk, Auth0, WorkOS, Better Auth, etc.) for JWT-based RLS, or the OKX x402 payment facilitator.
  - `find-skills`: discovering additional skills on demand.
- **Credentials:** app code reads keys from `.env.local`; the CLI reads `.insforge/project.json`. Never hardcode or commit keys.

Key patterns:

- Database inserts take an array: `insert([{ ... }])`.
- Reference users with `auth.users(id)`; use `auth.uid()` in RLS policies.
- For storage uploads, persist both the returned `url` and `key`.
<!-- INSFORGE:END -->
