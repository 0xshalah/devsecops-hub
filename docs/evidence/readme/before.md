# Baseline README Audit (Phase R0)

Captured on `2026-12-09` against commit `d7bbdbc788a9bc18ed6a2eb8e5dfca95caa7b695` (`main`).

## Baseline Measurements

- File: `README.md` (`91` lines, English only; `README.id.md` absent)
- Overall baseline score: `5.5/10`
- Mojibake detected: `7` occurrences of `â€”` in lines `44-50` (OWASP ASVS v5.0 bullets)
- Stale metric in `docs/capstone/architecture.md`: `302` appears on lines `9` and `24` (actual suite is `305 passed`)
- Mermaid architecture diagram in `README.md`: none
- Jenkins pipeline stage table in `README.md`: none
- Five capstone claims table in `README.md`: none
- Embedded verified screenshots in `README.md`: `0`
- Capstone Context academic table in `README.md`: none
- Problem statement, objectives, and honest limitations callout: none
- Examiner 5-step demo walkthrough: none
- Repository structure tree: none
- Documentation and evidence index links in `README.md`: `1` link (`PRD.md` only; `docs/evidence/capstone/README.md`, `docs/evidence/deployment/README.md`, `docs/capstone/architecture.md`, `docs/security/threat-model.md`, `docs/security/asvs-5-mapping.md`, `docs/compliance/evidence-pack.md`, `docs/runbooks/release.md` were not linked)
- Automated README audit script: none (`scripts/readme-audit.mjs` absent)

## Baseline Section Inventory (`README.md`, 91 lines)

1. `# devsecops-hub` (startup tagline: `Personal-First -> SaaS-Ready`)
2. `## Quickstart (Zero-Setup Docker Demo)` (lines 5-28)
3. `## Core Pillars` (lines 29-33)
4. `## Stack` (lines 34-39)
5. `## OWASP ASVS v5.0 Security Regression Suite` (lines 40-58, mojibake on lines 44-50)
6. `## Trigger a CI build from the dashboard` (lines 60-82, ad-hoc feature notes)
7. `## Working with large result sets` (lines 83-88, ad-hoc feature notes)
8. `## Documentation` (lines 90-91, single link to `PRD.md`)
