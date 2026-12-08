# DevSecOps Hub — README 10/10 GOLDEN PROMPT

**Hand this entire file to the implementation agent. Do not paraphrase it.**
**Spec body is English because it is code-facing; final report in Indonesian.**

---

## 0. MISSION

Rewrite the repository front page so a capstone examiner can understand, trust, and verify the work
in **two minutes**, without reading the source tree first.

Target:

| Area | Current | Target |
|---|---:|---:|
| `README.md` quality | **5.5/10** | **10/10** |
| Capstone framing | 3/10 | 10/10 |
| Architecture visibility | 2/10 | 10/10 |
| Evidence visibility | 2/10 | 10/10 |
| Standards mapping | 7/10 | 10/10 |
| Hygiene and narrative | 4/10 | 10/10 |

The README must sell nothing that the repository cannot prove. Every number, screenshot, build
number, and claim needs a link to a real file. No marketing adjectives without a proof link.

This is a documentation task. Do not change application behavior, deployment behavior, or the
security model.

---

## 1. VERIFIED CURRENT FACTS (2026-12-08)

| Fact | Reality |
|---|---|
| Repo | `C:\Users\Administrator\Projects\devsecops-hub` |
| Branch | `main`, clean except one deployment evidence file (see below) |
| HEAD | `2237220 docs(evidence): add E5 clean-room clone proof...` |
| `README.md` | **91 lines**, startup-style opening, missing capstone framing and architecture |
| Tests | **305 passed** in the containerized Jenkins build |
| Docs | **28 English / 28 Indonesian** pages; docs-audit 0 errors |
| i18n | **1809 keys, 0 blocking** |
| Clean-room deployment | **8/8 gates pass**; uncached cold **422.51s**, cached **39.44s**, warm **16.75s**, reset **22.52s** |
| Jenkins | containerized job `#1 SUCCESS`, **698,839 ms**, **13 artifacts** |
| Capstone RED build | `#121 FAILURE` on fake secret, `2eea23f5cd8f` |
| Capstone GREEN build | `#120 SUCCESS` on `eb5ceadfc0d0`; final HEAD build follows |
| Staging | real images `c99a745`, smoke green, rollback **16.83s**, roll-forward **14.95s** |
| ZAP | **0 High**, 2 Medium, 7 Low, 5 Informational |
| Known text bug | mojibake `â€”` in `README.md` ASVS bullets (lines 44–50) |
| Stale metric | `docs/capstone/architecture.md` says `302 tests`; should be **305** |
| Existing evidence | `docs/evidence/capstone/`, `docs/evidence/deployment/`, `docs/capstone/architecture.md`, `docs/security/threat-model.md`, `docs/security/asvs-5-mapping.md`, `docs/compliance/evidence-pack.md` |
| Screenshots | real PNGs under `docs/evidence/capstone/` and `docs/evidence/deployment/screenshots/` |
| Dirty file | `docs/evidence/deployment/before/compose-no-env.txt` is modified; inspect before staging |

Do not invent metrics. Do not use “production-grade” unless the limitation table says what is local
and what is blocked.

---

## 2. DEFINITION OF 10/10

### 2.1 Opening and academic framing — 10

- Title and one-sentence value proposition centered on **Automated DevSecOps CI/CD Pipeline and
  Security Control Plane**, not “personal-first SaaS”.
- A short **Capstone Context** table with fields:
  `Program Studi`, `Jenjang`, `Semester`, `Mahasiswa`, `NIM`, `Instansi Magang`,
  `Dosen Pembimbing`, `Tahun`.
  Use clearly marked placeholders (`<!-- EDIT ME -->`) rather than guessing. The student can fill
  them, but the template must be complete.
- **Problem statement** in 4 bullets: fragmented scanner output, optional security gates, secret and
  supply-chain risk, and non-reproducible local setup.
- **Objectives** in 4 bullets: one-command environment, fail-closed pipeline, evidence-backed
  controls, and a control plane that records decisions.
- **Scope and honest limitations** in its own callout: local single host, no external OCI registry,
  no keyless Sigstore OIDC, no paid external penetration test, baseline ZAP only, no cloud
  multi-host failover.

### 2.2 Architecture and pipeline — 10

- A Mermaid `flowchart LR` that renders on GitHub: commit → preconfigured Jenkins → tests →
  secret/SAST/SCA → Docker build → Trivy scan/SBOM → signed release gate → staging smoke → ZAP
  baseline → promote/rollback/control plane.
- A stage table with at least 12 rows: stage, tool, fail condition, artifact. Include the 13
  archived artifacts.
- The diagram must match `Jenkinsfile` and `docs/capstone/architecture.md`; do not invent stages.
- Correct numbers: **305 tests**, not 302. Fix `docs/capstone/architecture.md` in the same batch.

### 2.3 Five capstone claims with visual proof — 10

Each claim must be a row in a table with a direct evidence path and a build/SHA:

1. A fake secret makes the pipeline **RED**: `pipeline-red.txt`, `pipeline-red.png`, `#121`.
2. SAST, SCA, secret, container scan, and SBOM run: `pipeline-green.txt`, `pipeline-green.png`,
   `#120`, 13 artifacts.
3. A real image deploys to staging: `staging-ps.txt`, `staging-deploy.log`, `staging-status.png`,
   `c99a745`.
4. Smoke and rollback work: `smoke-green.txt`, `rollback.txt`, 16.83s / 14.95s.
5. ZAP baseline exists: `zap-baseline.html`, `zap-baseline.json`, `zap/SUMMARY.md`, 0 High.

Embed 2–3 actual screenshots with relative paths. Use small markdown/HTML width or a two-column
table so the README is not one giant image. Do not use screenshots that are not in the repo.

### 2.4 Quickstart and reviewer flow — 10

Keep the proven three-line command:

```bash
git clone https://github.com/0xshalah/devsecops-hub.git
cd devsecops-hub
docker compose up -d --build
```

Add a compact table:

- Frontend `http://localhost:3000` (`/setup`, `/status`, `/docs` EN/ID)
- Backend `http://localhost:8000/api/v1/status`
- Jenkins `http://localhost:8080` (`admin` / `devsecops-local-demo`, demo only)
- Profiles `observability`, `mcp`, `dast`
- Reset `docker compose down -v`

Add the **5-step examiner demo**:

1. Check `/status` and `/api/v1/status`.
2. Open `/docs`, switch EN ↔ ID.
3. Open Jenkins, see the pre-seeded job, click Build Now, inspect 13 artifacts.
4. Run `pytest -m security -v` or a profile.
5. Run `docker compose down -v` and bring it up again.

Include the measured timings:
`422.51s` uncached, `39.44s` cached, `16.75s` warm, `22.52s` reset. State that the host had a
pre-existing Jenkins on 8080, so evidence used 8088; a clean reviewer machine uses 8080.

### 2.5 Security standards mapping — 10

One table, not prose fragments:

- OWASP ASVS v5.0 → `docs/security/asvs-5-mapping.md`, `backend/tests/test_security_asvs.py`
- STRIDE threat model → `docs/security/threat-model.md`
- Supply chain → CycloneDX SBOM, Ed25519-signed manifest, Trivy; external OCI/keyless is BLOCKED
- RBVM → CVSS + EPSS + CISA KEV + exposure, policy gate
- Defense in depth → RLS, AES-256-GCM, SSRF guard, anti-IDOR 404, immutable audit
- Production hardening → `compose.prod.yml` non-root, read-only, no Docker socket, no Jenkins
- MCP/AI governance → scoped tokens, approvals, kill switch

Fix every mojibake character. The README must be valid UTF-8 and render clean on GitHub.

### 2.6 Repository map and documentation index — 10

- A short tree: `backend/`, `frontend/`, `mcp-server/` or `mcp/`, `ops/`, `migrations/`,
  `scripts/ci/`, `docs/capstone/`, `docs/evidence/`, `docs/security/`, `docs/runbooks/`,
  `docs/public/`.
- A table of links to `PRD.md`, `DEPLOYMENT.md`, `Jenkinsfile`,
  `docs/capstone/architecture.md`, `docs/evidence/capstone/README.md`,
  `docs/evidence/deployment/README.md`, `docs/security/threat-model.md`,
  `docs/security/asvs-5-mapping.md`, `docs/compliance/evidence-pack.md`,
  `docs/runbooks/release.md`, and the `/docs` portal.
- No dead relative links. Use a link checker.

### 2.7 Bilingual README — 10

Default strategy:

- `README.md` is professional **English**.
- `README.id.md` is a full **Indonesian** mirror, not a one-paragraph summary.
- Each has a top language switch: `[Bahasa Indonesia](./README.id.md)` / `[English](./README.md)`.
- Both have the same section order, same evidence links, same metrics, same screenshots.
- Technical terms (SARIF, SBOM, SAST, SCA, DAST, RBAC, MCP, Jenkins, Docker, Trivy, Semgrep) stay
  English in the Indonesian version.
- No machine-translation prose. Rewrite naturally.
- If the owner explicitly wants only one language, keep the chosen file and record the decision in
  `docs/evidence/readme/README.md`; do not silently drop the mirror.

### 2.8 Automated README audit — 10

Add `scripts/readme-audit.mjs` and `docs/evidence/readme/metrics.json`.

`metrics.json` is the single source of truth for numbers used in the README:

```json
{
  "verified_at": "2026-12-08",
  "verified_commit": "<sha>",
  "tests_passed": 305,
  "docs_en": 28,
  "docs_id": 28,
  "clean_room_gates": "8/8",
  "artifacts": 13,
  "cold_start_seconds": 422.51,
  "cached_start_seconds": 39.44,
  "warm_seconds": 16.75,
  "reset_seconds": 22.52,
  "jenkins_build": 1,
  "jenkins_duration_ms": 698839,
  "zap_high": 0,
  "zap_medium": 2,
  "zap_low": 7,
  "zap_info": 5
}
```

The audit must fail on:

- Missing required sections in either README.
- Every relative link or image path not existing.
- Mojibake (`â€”`, `Ã`, `Â`) or invalid UTF-8.
- Missing evidence links for any of the five claims.
- Metrics in README mismatching `metrics.json`.
- Different section counts between EN and ID.
- `302` appearing in README or `docs/capstone/architecture.md`.
- A bare claim without a link (manual allowlist for prose).

Add `node scripts/readme-audit.mjs` to the frontend scripts and Jenkins after docs-audit.

---

## 3. REQUIRED README STRUCTURE (in order)

1. Title, one-line tagline, language switch.
2. Badge/status strip: `305 tests`, `28 EN / 28 ID docs`, `8/8 clean-room gates`, `13 artifacts`,
   `0 High ZAP`. Each item links to evidence; no external build badge unless it is real.
3. Capstone Context table with placeholders.
4. Problem statement, objectives, scope/limitations.
5. Architecture Mermaid + stage table + artifact list.
6. Five claims table + 2–3 screenshots.
7. Quickstart, ports, demo credentials, timings, reset.
8. Examiner 5-step demo.
9. Security standards mapping.
10. Repository map + documentation/evidence index.
11. Verification commands and expected results.
12. Limitations and non-goals.
13. License/credits/acknowledgements, if the repo already has them.

Do not put the academic identity table after the evidence; it belongs near the top so an examiner
knows what they are reading.

---

## 4. CONTENT RULES

- Every claim has a relative link. Prefer `docs/evidence/...` over adjectives.
- Use `305 passed`, `28/28`, `8/8`, `13`, `0 High` exactly; do not round or invent.
- State that ZAP has **2 Medium** findings (CSP and anti-clickjacking) and link the summary; do not
  write “ZAP clean”.
- State that the pipeline is local single-host and that external OCI push, keyless Cosign, cloud
  multi-host, and paid pen test are out of scope.
- Do not call the demo Jenkins password secure. Mark it localhost-only.
- Do not claim “production ready”. Say “production compose exists; demo is local”.
- No em dash in Indonesian copy; use colon, comma, or a new sentence.
- Keep the README readable on mobile: short paragraphs, tables, no wall of text.

---

## 5. SCREENSHOT RULES

Use only these existing files unless new real screenshots are captured:

```text
docs/evidence/capstone/pipeline-red.png
docs/evidence/capstone/pipeline-green.png
docs/evidence/capstone/staging-status.png
docs/evidence/capstone/zap/zap-report.png
docs/evidence/deployment/screenshots/app-overview.png
docs/evidence/deployment/screenshots/docs-en.png
docs/evidence/deployment/screenshots/docs-id.png
docs/evidence/deployment/screenshots/jenkins-job.png
docs/evidence/deployment/screenshots/jenkins-build.png
```

Use relative paths from the repository root. Do not commit a new image that is a screenshot of a
mock or a stale run. If you capture a new one, record the URL, date, commit, and command in
`docs/evidence/readme/README.md`.

---

## 6. VERIFICATION COMMANDS

```bash
cd C:/Users/Administrator/Projects/devsecops-hub/backend
C:/Users/Administrator/Projects/devsecops-hub-dev/venv/Scripts/python.exe -m pytest -q
# expected current: 305 passed
```

```bash
cd C:/Users/Administrator/Projects/devsecops-hub/frontend
bunx tsc --noEmit
bun run lint
node scripts/i18n-audit.mjs
node scripts/docs-audit.mjs
bun run build
# expected: all exit 0; i18n blocking 0; docs audit 28/28 errors 0
```

```bash
cd C:/Users/Administrator/Projects/devsecops-hub
node scripts/readme-audit.mjs
node scripts/secret_scan.mjs
# expected: readme_audit_ok; secret_scan_ok
```

The README audit must be added to Jenkins after docs-audit, so a future stale metric fails CI.

---

## 7. EVIDENCE PACK

Create:

```text
docs/evidence/readme/
  README.md
  metrics.json
  before.md
  after.md
  links.md
  screenshots.md
```

`README.md` contains:

| Criterion | Before | After | Proof |
|---|---:|---:|---|
| Quickstart | 9/10 | 10/10 | command + cold-start link |
| Capstone framing | 3/10 | 10/10 | problem/objectives/scope |
| Architecture | 2/10 | 10/10 | Mermaid + stage table |
| Evidence visibility | 2/10 | 10/10 | 5 claims + screenshots |
| Standards mapping | 7/10 | 10/10 | table + links |
| Hygiene | 4/10 | 10/10 | no mojibake, link audit |
| Bilingual | n/a | 10/10 | EN/ID section parity |

No secret, local password, cookie, or private path in the evidence pack.

---

## 8. NON-NEGOTIABLES

1. Do not change application or deployment behavior. This is README plus audit only.
2. Do not overwrite the dirty deployment evidence file; inspect it and stage it deliberately.
3. Do not invent names, NIM, supervisor, or institution. Use placeholders.
4. Do not claim a metric that is not in `metrics.json` and its underlying evidence.
5. Do not use a screenshot from an unverified run.
6. Do not drop the Indonesian mirror to save time; 10/10 requires both.
7. Do not use `git add -A` after a long command; stage explicit paths.
8. One phase = one commit; push; run Jenkins on the exact SHA.
9. Do not put a real password in README. The demo password is documented as localhost-only.
10. Do not claim 10/10 if `readme-audit`, docs-audit, or the link check fails.

---

## 9. REPORT-BACK CONTRACT

After each phase:

```text
PHASE: R<0-4> — <title>
COMMIT: <sha>
FILES: README.md, README.id.md, scripts/readme-audit.mjs, docs/evidence/readme/*
AUDIT: readme-audit <errors>; docs-audit <errors>; i18n <blocking>
TESTS: pytest <passed>; tsc <0>; lint <0>; build <ok>
LINKS: <count checked>/<broken>
SCREENSHOTS: <paths or none>
JENKINS: #<n> <SUCCESS/FAILURE> on <sha> (<duration> ms)
RESIDUAL: <honest gap>
```

At the end, explain in five lines why the README is now 10/10, with the exact evidence links. If it
is not, say which criterion is below 10.

---

## 10. WHAT NOT TO DO

- Do not turn the README into a 1,000-line thesis. Aim for 200–350 lines per language.
- Do not duplicate the full `docs/` content; summarize and link.
- Do not use startup pitch language without evidence.
- Do not leave `â€”` or other mojibake.
- Do not leave `302 passed` anywhere; the current suite is 305.
- Do not claim “production ready”, “pen-tested”, “zero vulnerabilities”, or “fully compliant”.
- Do not make the README depend on Jenkins being publicly reachable; Jenkins is local.
- Do not remove the honest limitations section to make the project look stronger.

**Start with R0: audit the current README, collect exact metrics, and write the before/after evidence
skeleton.**
