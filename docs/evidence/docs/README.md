# DevSecOps Hub Documentation Audit & Evidence Pack

**Phase:** D0 — Freeze and Audit (Baseline)
**Baseline Commit:** `80875cfd2198babda75ab0c4f6d37ff833d765b3` (`main`)
**Captured At:** 2026-12-08

## Baseline Scores

| Area | Baseline Score | Target | Gap Summary |
|---|---:|---:|---|
| `/docs` page documentation | **6/10** | **10/10** | Only 6 of 28 required pages exist; stale claims (`4-role RBAC`, `service_id`, unqualified keyless Cosign); no global search; no active scroll TOC; 360px horizontal clipping on mobile; runbooks and capstone pipeline absent. |
| Language / bilingual coverage (EN + ID) | **5/10** | **10/10** | 0% Indonesian docs coverage (0/28 ID pages); `DocsShell` UI strings, navigation, TOC, copy buttons, and aria-labels hardcoded in English; no language toggle on `/docs`. |

## Comparison Summary (Updated through D0–D5)

| Claim | Before (D0) | After (Target / Current) | Evidence |
|---|---:|---:|---|
| Public docs pages | 6 | 6 (target: 28) | `frontend/src/lib/docs-content.ts`, `before/*.png` |
| EN/ID parity | 0% | 0% (target: 100%) | `docs-audit.mjs` (not created yet in D0) |
| Docs shell i18n keys | 0 | 0 (target: full `docs.*` slice) | `node scripts/i18n-audit.mjs` (1759 baseline keys) |
| Search/TOC/mobile | partial | partial (target: 10/10) | `before/docs-360.png` (clips at 360px) |
| Stale claims removed | no | no (target: yes) | `before/rbac-audit-evidence-1280.png` (`4-Role RBAC Matrix`) |
| Build/CI | green | green | Baseline local pass + Jenkins D0 run |

## Baseline Verification Commands (D0)

| Check | Command | Exit | Result |
|---|---|---:|---|
| Backend tests | `pytest -q` | 0 | `302 passed, 0 failed` |
| Frontend typecheck | `bunx tsc --noEmit` | 0 | `0 errors` |
| Frontend lint | `bun run lint` | 0 | `0 errors` (15 pre-existing warnings in unrelated dashboard files) |
| i18n audit | `node scripts/i18n-audit.mjs` | 0 | `keys: 1759 \| blocking issues: 0` |
| Docs audit | `node scripts/docs-audit.mjs` | N/A | Script does not exist yet (scheduled for D1/D4) |
| Frontend build | `bun run build` | 0 | Next.js 16.4.6 built cleanly (6 static `/docs/[slug]` pages) |
| Secret scan | `node scripts/secret_scan.mjs` | 0 | `secret_scan_ok` |

## Before Screenshots (`before/`)

Captured with headless Google Chrome against the pre-change build serving `/docs` on `http://127.0.0.1:3010`:

- `before/docs-1280.png` — Desktop 1280x900 `/docs` (6 pages, English only, no search, no language toggle)
- `before/docs-768.png` — Tablet 768x1024 `/docs`
- `before/docs-360.png` — Mobile 360x800 `/docs` (visible right-edge clipping on header/content)
- `before/introduction-1280.png` — Desktop 1280x900 `/docs/introduction` (contains stale `4-role RBAC` claim)
- `before/rbac-audit-evidence-1280.png` — Desktop 1280x900 `/docs/rbac-audit-evidence` (contains stale `4-Role RBAC Matrix`)

## 28-Page Documentation Coverage Matrix

| # | Group | Slug | D0 EN | D0 ID | Target Status | Notes |
|---:|---|---|---|---|---|---|
| 1 | Core | `introduction` | Present (stale) | Missing | `implemented` | Port & remove stale `4-role` claim |
| 2 | Core | `architecture` | Missing | Missing | `implemented` | Add control plane & trust boundary architecture |
| 3 | Core | `quickstart` | Missing | Missing | `implemented` | Add local & staging bootstrap guide |
| 4 | Core | `connect-coding-agent` | Present | Missing | `implemented` | Port with interactive agent card + verified 7 MCP tools |
| 5 | Core | `ci-policy-gate` | Present (stale) | Missing | `implemented` | Port & switch `service_id` -> `service_name` contract |
| 6 | Core | `sarif-sbom-cosign` | Present (stale) | Missing | `partial` | Clarify Jenkins local Ed25519 vs GHA keyless Cosign (`BLOCKED` in local Jenkins) |
| 7 | Core | `rbvm-policy-gates` | Present | Missing | `implemented` | Port composite RBVM formula, SLA & honest MTTR |
| 8 | Core | `rbac-audit-evidence` | Present (stale) | Missing | `implemented` | Update to base roles + custom roles/ABAC + SHA-256 bundles |
| 9 | Platform | `observability` | Missing | Missing | `implemented` | Structured logs, OTel/OTLP, Prometheus, alerts |
| 10 | Platform | `backup-dr` | Missing | Missing | `local` | Logical backups, restore drills, RPO/RTO |
| 11 | Platform | `performance` | Missing | Missing | `implemented` | Rate limits, query budgets, load profile |
| 12 | Platform | `identity-mfa-scim` | Missing | Missing | `implemented` | TOTP MFA step-up, SCIM provisioning, SSO, break-glass |
| 13 | Platform | `data-governance` | Missing | Missing | `implemented` | Legal hold, DSAR export/delete, PII redaction, retention |
| 14 | Platform | `integrations` | Missing | Missing | `implemented` | Connectors, webhook DLQ, secret rotation, health sandbox |
| 15 | Platform | `release-deploy` | Missing | Missing | `implemented` | Release gate, migration gate, canary/flags, staging compose |
| 16 | Platform | `platform-entitlements` | Missing | Missing | `implemented` | Workspaces, quotas, feature flags, entitlements |
| 17 | Platform | `api-sdk` | Missing | Missing | `implemented` | REST `/api/v1/*` contract, schemas, errors, curl |
| 18 | Platform | `ai-mcp-governance` | Missing | Missing | `implemented` | MCP scopes, SoD guardrails, MCP kill switch |
| 19 | Platform | `security-assurance` | Missing | Missing | `implemented` | OWASP ASVS, ZAP baseline DAST, threat model |
| 20 | Platform | `accessibility` | Missing | Missing | `partial` | WCAG keyboard/focus/contrast docs & known Wave 4 boundary |
| 21 | Platform | `commercial` | Missing | Missing | `partial` | Tenancy tiers, licensing, billing boundary |
| 22 | Operations | `runbooks-observability` | Missing | Missing | `implemented` | Operational runbook with checklist & rollback |
| 23 | Operations | `runbooks-backup-restore` | Missing | Missing | `local` | Backup/restore drill runbook with checklist & rollback |
| 24 | Operations | `runbooks-release` | Missing | Missing | `implemented` | Release & rollback runbook with checklist & guardrails |
| 25 | Operations | `runbooks-performance` | Missing | Missing | `implemented` | Latency/saturation triage runbook |
| 26 | Operations | `runbooks-dr-game-day` | Missing | Missing | `local` | DR game day procedure & recovery verification |
| 27 | Operations | `runbooks-migration-policy` | Missing | Missing | `implemented` | Expand/contract schema migration policy |
| 28 | Capstone | `capstone-pipeline` | Missing | Missing | `implemented` | Verified Jenkins stages, red/green proof, staging rollback, ZAP |
