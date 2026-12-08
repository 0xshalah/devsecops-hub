# DevSecOps Hub — DOCUMENTATION 10/10 GOLDEN PROMPT

**Hand this entire file to the implementation agent. Do not paraphrase it.**
**Spec body is English because it is code-facing; the final report is in Indonesian.**

---

## 0. MISSION

Bring two things to a defensible, evidence-backed **10/10**, with no “close enough”:

1. **Page documentation**: the `/docs` experience must be complete for the platform that exists
   today, not just the original six pages.
2. **Language coverage**: every public documentation page must exist in **English and Indonesian**,
   with complete UI chrome, parity, and checked translation quality.

Current honest scores:

| Area | Current | Target |
|---|---:|---:|
| `/docs` page documentation | **6/10** | **10/10** |
| Language / English comprehensiveness | **5/10** | **10/10** |

A 10/10 is not “more words”. It means **coverage, accuracy, UX, bilingual parity, automated audit,
and browser evidence** all pass. If any one is missing, the score is not 10/10.

---

## 1. VERIFIED CURRENT STATE (2026-12-08)

| Fact | Reality |
|---|---|
| Repo | `C:\Users\Administrator\Projects\devsecops-hub` |
| Branch | `main`, clean, `5703873` (resolve HEAD before starting) |
| Backend tests | **302 passed** |
| Frontend | Next.js 16, bun 1.4.5, Node 26.13.1 |
| Docs routes | `/docs`, `/docs/[slug]` only |
| Docs source | `frontend/src/lib/docs-content.ts`, **583 lines**, **6 sections** |
| Docs renderer | `frontend/src/components/docs/docs-shell.tsx`, **414 lines** |
| Docs pages | `introduction`, `connect-coding-agent`, `ci-policy-gate`, `sarif-sbom-cosign`, `rbvm-policy-gates`, `rbac-audit-evidence` |
| Docs language | **hardcoded English**; no `docs.id.ts`, no `useI18n`, no language toggle |
| i18n baseline | **1759 keys, 0 blocking** in `frontend/src/lib/i18n/dictionaries/slices/*.ts` |
| Public `/docs` auth | none; static `force-static` pages |
| Repository docs | **77 files** in `docs/`, including runbooks, security, compliance, capstone, evidence |
| Docs UI gap | runbooks are not rendered in `/docs` |
| Stale claims | “4-role RBAC” ignores custom roles/ABAC; keyless Cosign/GitHub Actions is presented as current while Jenkins uses Semgrep + Trivy + Docker + local Ed25519; new MFA/SCIM/legal hold/DSAR/feature flags/staging/ZAP are absent |
| Existing strengths | sidebar, mobile drawer, code copy, copy-page Markdown, prev/next, TOC, agent card |

Do not rebuild from scratch. Preserve the visual language of the existing docs shell.

---

## 2. DEFINITION OF 10/10 (objective, no adjectives)

### 2.1 Coverage — 10/10

Every implemented capability that an operator, auditor, or coding agent needs has a public docs page.
At minimum these 28 slugs must exist and be reachable from `/docs`:

**Core**
`introduction`, `architecture`, `quickstart`, `connect-coding-agent`, `ci-policy-gate`,
`sarif-sbom-cosign`, `rbvm-policy-gates`, `rbac-audit-evidence`

**Platform**
`observability`, `backup-dr`, `performance`, `identity-mfa-scim`, `data-governance`,
`integrations`, `release-deploy`, `platform-entitlements`, `api-sdk`, `ai-mcp-governance`,
`security-assurance`, `accessibility`, `commercial`

**Operations**
`runbooks-observability`, `runbooks-backup-restore`, `runbooks-release`,
`runbooks-performance`, `runbooks-dr-game-day`, `runbooks-migration-policy`

**Capstone**
`capstone-pipeline`

Each page must include: purpose, who uses it, prerequisites, exact commands/endpoints, expected
result, failure modes, security notes, and links to the relevant runbook/evidence. A page that only
says “configure X” fails.

### 2.2 Language — 10/10

- Every one of the 28 pages has **English and Indonesian** versions.
- Indonesian is natural technical Indonesian, not word-for-word machine translation. Keep industry
  terms (SARIF, SBOM, MCP, DAST, WAF, RBAC, SLA) in English when that is how operators say them.
- Code blocks and command output stay in English; comments may be English.
- Every DocsShell label, aria-label, empty state, search placeholder, button, status badge, and
  navigation group is translated through the dictionary, not hardcoded.
- The language toggle changes `dsh_locale` and keeps the current slug.
- `<html lang>` and `hreflang` are correct; metadata title/description exist in both languages.
- No mixed-language paragraph unless it is a quoted command or a product name.

### 2.3 Accuracy — 10/10

- Every claim matches the current code and evidence.
- Remove or rewrite stale claims:
  - “4-role RBAC” becomes the base roles plus custom roles/ABAC.
  - GitHub Actions keyless Cosign is labeled as a workflow path, not the current Jenkins path.
  - Jenkins reality: Semgrep, Docker build, Trivy SARIF/SBOM, staging compose, ZAP baseline, and
    local Ed25519 provenance. External OCI/Cosign OIDC is explicitly BLOCKED.
  - New features are documented with their current status: MFA, SCIM, legal hold, DSAR, webhook
    DLQ, secret rotation, feature flags, entitlements, MCP kill switch.
- Every page has `Status:` (`implemented`, `local`, `partial`, `blocked`) and a source/evidence link.
- Every command is copy-paste valid in this repo. No dead endpoint, no removed field, no old
  `service_id` where `service_name` is the current contract.
- No secret, token, cookie, internal password, or private hostname appears in public docs.

### 2.4 UX — 10/10

The existing docs shell already has a good base. Add and verify:

- Sidebar with grouped navigation for Core, Platform, Operations, Capstone.
- Client-side search across title, summary, headings, and code labels; keyboard shortcut; empty
  state; result count; escape closes.
- “On this page” TOC with active-section tracking on scroll.
- Stable anchor links for every subsection; `scroll-mt` offset works with the sticky header.
- Copy page Markdown and copy code retain their feedback; copy page must copy the active locale.
- Prev/next respects the locale and the manifest order.
- Mobile drawer: focus trap, Escape, backdrop click, body scroll lock, focus returns to trigger.
- Skip-to-content link; visible focus rings; `aria-current` on the active nav item; `aria-expanded`
  on the menu; headings in correct order.
- No horizontal page scroll at 360px; tables scroll inside their own container.
- 404 for an unknown docs slug, with a link back to `/docs`.
- Language toggle visible on desktop and mobile, with `aria-label` and current-language state.
- Last-updated/verified commit badge on each page.
- No layout shift when switching language.

### 2.5 Architecture — single source of truth

Do not keep two prose copies that drift. Use one of these, and document the choice:

**Preferred**
- `docs/public/en/<slug>.md` and `docs/public/id/<slug>.md` are canonical.
- `frontend/src/lib/docs/manifest.ts` lists slug, group, order, source files, status, and evidence.
- A build-time parser turns the allowlisted Markdown into typed docs data. It supports headings,
  paragraphs, lists, tables, fenced code, inline code, links, and callouts.
- `docs-content.ts` becomes the manifest/loader, not 583 lines of duplicate prose.
- Only allowlisted public docs are rendered; `docs/evidence/**`, plans, and internal runbooks are
  not exposed accidentally.

**Acceptable**
- Extend the typed `DocSection` model with `en` and `id` variants, but only if a test proves every
  page has identical structure in both locales. This is second choice because it duplicates prose.

If adding a Markdown renderer (`react-markdown`/`remark-gfm` or a small parser), add it to
`frontend/package.json` and `bun.lock`, and prove `bun run build` from a clean install.

### 2.6 Automated audit — 10/10

Add `frontend/scripts/docs-audit.mjs` and make it fail the build. It must check:

- Every manifest slug is unique and its English + Indonesian source files exist.
- Every page has a non-empty title, summary, and at least 3 subsections.
- Both locales have the same number of sections, headings, tables, and code blocks.
- No empty paragraphs/bullets/tables; no unresolved `TODO`, `TBD`, `lorem`, or `coming soon`.
- No hardcoded docs UI strings outside the i18n dictionaries (allow a documented allowlist for
  product names/code).
- All internal links resolve to a manifest slug, an existing docs file, or a known app route.
- Every page has `status` and `evidence` metadata.
- No stale-claim patterns: `4-role`, `keyless Cosign` without a `BLOCKED` qualifier, `7 MCP tools`
  unless the count is still true, `service_id` as the preferred ingest field.
- No secret-like strings in public docs.

Add `node scripts/docs-audit.mjs` to the frontend scripts and Jenkins, after `i18n-audit`.

---

## 3. NON-NEGOTIABLES

1. Do not break the **302 passing backend tests** or the 1759-key i18n baseline.
2. Do not turn docs into marketing copy. Every page must be operational.
3. Do not expose `docs/evidence/**`, internal plans, customer data, `.env` content, tokens, or
   private hostnames.
4. Do not use a machine-translation dump and call it Indonesian. Read and rewrite the page.
5. Do not claim 10/10 if any page, locale, search behavior, screenshot, or audit is missing.
6. One phase = one commit. Push; run Jenkins on the exact pushed SHA.
7. Do not touch Wave 4 billing/accessibility implementation; this task is documentation and docs UX.
8. Do not redesign the whole app. Keep the existing docs visual language and Tailwind tokens.
9. Use explicit `git add` paths; never `git add -A` after a long command.
10. Preserve `/docs` and `/docs/<slug>` URLs. If adding `/docs/id/...`, redirects and hreflang must
    keep the old links working.

---

## 4. WORK PLAN (in order)

### Phase D0 — Freeze and audit

- Run baseline: backend pytest, tsc, lint, i18n, build, docs audit (will fail initially).
- Snapshot current docs routes/screenshots in `docs/evidence/docs/before/`.
- Write `docs/evidence/docs/README.md` with the two scores and a page matrix.
- **Exit:** baseline commands recorded, no code change except the evidence skeleton.

### Phase D1 — Manifest and source of truth

- Add the 28-page manifest and public docs sources.
- Port the existing six pages into English source files without losing content or code examples.
- Add the loader/renderer and keep `/docs` working.
- **Exit:** all 28 English pages render; docs-audit finds 0 missing English files.

### Phase D2 — Indonesian parity

- Translate all 28 pages into natural Indonesian; keep code and product names.
- Add `docs.*` keys for shell/nav/search/TOC/status/language toggle in `en.core.ts` and
  `id.core.ts` (or the docs slice), both locales.
- Add the language toggle and `dsh_locale` behavior.
- **Exit:** 28 × 2 source files, docs-audit 0 parity errors, i18n audit 0 blocking.

### Phase D3 — Shell UX 10/10

- Search, active TOC, anchors, mobile focus trap, skip link, language toggle, 404, last-updated,
  copy page/code in the active locale, prev/next.
- **Exit:** keyboard and mobile checks pass, no horizontal scroll at 360px.

### Phase D4 — Content accuracy

- Update stale claims and add status/evidence badges for every page.
- Add the capstone pipeline page with exact Jenkins stages and links to evidence.
- Add runbook pages from the allowlist, not all 77 files.
- **Exit:** docs-audit history/stale-claim checks pass.

### Phase D5 — Automated and browser proof

- Run `docs-audit`, `tsc`, `lint`, `i18n`, `build`, `pytest`.
- Screenshot at 360/768/1280 for `/docs/introduction`, `/docs/observability`,
  `/docs/identity-mfa-scim`, `/docs/capstone-pipeline`, in EN and ID.
- Keyboard transcript: search, open result, toggle language, copy page, mobile menu.
- Save under `docs/evidence/docs/after/` and `docs/evidence/docs/keyboard.md`.
- **Exit:** all evidence files non-empty; Jenkins green on exact SHA.

---

## 5. PAGE CONTENT CONTRACT

Every public page must contain:

```text
Title
Status: implemented | local | partial | blocked
Owner / audience
Purpose
Prerequisites
Step-by-step commands or API calls
Expected output
Failure modes and recovery
Security and tenant notes
Related runbook / evidence links
Last verified commit
```

For API pages, include method, path, permission, request schema, response schema, error codes, and
one curl example. For runbook pages, include a checklist, rollback, and “do not do this” block.

Do not include a page for a feature that does not exist. If a sector is partial, say partial and
link the evidence; that is what makes the docs trustworthy.

---

## 6. BILINGUAL CONTENT RULES

- Indonesian headings should be natural, not literal: “Pemantauan dan Peringatan”, not
  “Observabilitas dan Alerting” unless that is the team’s term.
- Keep these in English inside Indonesian prose: SARIF, SBOM, CycloneDX, SPDX, MCP, DAST, SAST,
  SCA, RBAC, ABAC, SCIM, TOTP, JWT, OTLP, Prometheus, Jenkins, Docker, Trivy, Semgrep, ZAP.
- Do not translate code identifiers, endpoint paths, env var names, or CLI flags.
- Do not use em dash in Indonesian UI copy; use colon, comma, or a new sentence.
- `lang` attribute for Indonesian pages is `id`; avoid `in`.
- Metadata title/description must exist in both languages and be under 160 characters where
  practical.
- The copy-page button copies the active locale, including localized headings.

---

## 7. ACCEPTANCE COMMANDS

```bash
cd C:/Users/Administrator/Projects/devsecops-hub/backend
C:/Users/Administrator/Projects/devsecops-hub-dev/venv/Scripts/python.exe -m pytest -q
# expected: >=302 passed, 0 failed
```

```bash
cd C:/Users/Administrator/Projects/devsecops-hub/frontend
bunx tsc --noEmit
bun run lint
node scripts/i18n-audit.mjs
node scripts/docs-audit.mjs
bun run build
# expected: exit 0 for all; i18n blocking 0; docs audit 0 errors
```

```bash
cd C:/Users/Administrator/Projects/devsecops-hub
node scripts/secret_scan.mjs
git status --short
```

Browser proof is mandatory for D3 and D5. Use an available browser harness or install Playwright in
a scratch directory. At minimum capture:

- `/docs` at 360, 768, 1280.
- `/docs/observability` and `/docs/capstone-pipeline` in EN.
- Same pages with `dsh_locale=id`.
- Search open, result selected, language toggle, copy-page feedback, mobile drawer open/closed.
- Unknown slug 404.

If no browser can be installed, mark D3/D5 **BLOCKED** with the exact error. Do not substitute a
static HTML dump for a screenshot.

---

## 8. EVIDENCE PACK

Create:

```text
docs/evidence/docs/
  README.md
  before/
  after/
  keyboard.md
  links.md
  docs-audit.txt
  build.txt
```

`README.md` must contain:

| Claim | Before | After | Evidence |
|---|---:|---:|---|
| Public docs pages | 6 | 28 | manifest + screenshots |
| EN/ID parity | 0% | 100% | docs-audit |
| Docs shell i18n keys | 0 | N | i18n audit |
| Search/TOC/mobile | partial | 10/10 | screenshots |
| Stale claims removed | no | yes | diff + docs-audit |
| Build/CI | green | green | Jenkins # on SHA |

No secret, cookie, customer data, or local password in evidence.

---

## 9. REPORT-BACK CONTRACT

After each phase:

```text
PHASE: D<0-5> — <title>
COMMIT: <sha>
PUSH: origin/main updated yes/no
PAGES: <en count>/<id count>
AUDIT: docs-audit <errors>; i18n <blocking>
TESTS: pytest <passed>; tsc <0>; lint <0>; build <ok>
BROWSER: <screenshots/checks or BLOCKED>
EVIDENCE: docs/evidence/docs/<file>
JENKINS: #<n> <SUCCESS/FAILURE> on <sha> (<duration> ms)
RESIDUAL: <honest gap>
```

At the end, state exactly why each score is 10/10, with a link to every proof. If a score is not
10/10, say so and give the exact missing page/check.

---

## 10. WHAT NOT TO DO

- Do not render `docs/evidence/**` or internal plans as public docs.
- Do not duplicate 28 pages in two prose files that can drift; use one source per locale and an
  audit.
- Do not add a search box that only filters the current page.
- Do not add a language toggle that only changes the URL but leaves the shell English.
- Do not translate code, endpoints, or env vars.
- Do not leave `Copy page`, `Copied!`, `Previous`, `Next`, `On this page`, `Sign In`, `Dashboard`,
  or aria-labels hardcoded.
- Do not claim 10/10 without browser screenshots at 360/768/1280 and a green docs-audit.
- Do not force-push, reset `main`, or touch unrelated Wave 4 implementation.

**Start with D0. The target is 10/10 only when the audit, screenshots, and bilingual parity all
pass.**
