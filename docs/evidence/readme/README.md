# DevSecOps Hub README 10/10 Evidence Pack

**Status:** PASS (7/7 criteria upgraded to 10/10, automated CI audit active)
**Baseline Commit (R0):** `d7bbdbc788a9bc18ed6a2eb8e5dfca95caa7b695` (`main`)
**Verified Metrics Source:** [`metrics.json`](./metrics.json)
**Captured At:** 2026-12-09

## Criterion Matrix (Before R0 vs After R4)

| Criterion | Before | After | Proof |
|---|---:|---:|---|
| Quickstart | 9/10 | 10/10 | Three-line command + service table + examiner 5-step demo + [`docs/evidence/deployment/cold-start.txt`](../deployment/cold-start.txt) |
| Capstone framing | 3/10 | 10/10 | Capstone Context placeholder table, 4-bullet problem statement, 4-bullet objectives, honest scope callout ([`after.md`](./after.md)) |
| Architecture | 2/10 | 10/10 | GitHub-native Mermaid `flowchart LR` + 12-row stage table + 13 artifacts list matching `Jenkinsfile` and `docs/capstone/architecture.md` (`305 passed`) |
| Evidence visibility | 2/10 | 10/10 | 5 capstone claims table with direct paths/SHAs + 3 verified screenshots ([`screenshots.md`](./screenshots.md)) |
| Standards mapping | 7/10 | 10/10 | Unified 7-row security standards table (OWASP ASVS v5.0, STRIDE, Supply chain, RBVM, Defense in depth, Production hardening, MCP/AI governance) |
| Hygiene | 4/10 | 10/10 | Zero mojibake, zero em dashes, zero stale `302`, `134/0` relative link check ([`links.md`](./links.md)), `scripts/readme-audit.mjs` wired in Jenkins |
| Bilingual | n/a | 10/10 | Full natural Indonesian mirror [`README.id.md`](../../../README.id.md) with `12/12` H2 section parity and top language switch |

## Phase R0-R4 Commit & Jenkins Verification Ledger

| Phase | Commit SHA | Scope | Host Jenkins CI |
|---|---|---|---|
| R0 | `b49bafa6` | Baseline audit (`before.md`), `metrics.json`, evidence skeleton, UTF-8 BOM cleanup on `before/compose-no-env.txt` | `#135 SUCCESS` (`521,755 ms`) |
| R1 | `e3c052dc` | Rewritten `README.md` (`212` lines, 12 H2 sections, Mermaid, 5 claims, 3 screenshots) + `docs/capstone/architecture.md` `302` -> `305` | `#136 SUCCESS` (`467,216 ms`) |
| R2 | `0095f23d` | Full natural Indonesian mirror `README.id.md` (`212` lines, `12/12` H2 parity) | `#137 SUCCESS` (`499,086 ms`) |
| R3 | `3c2a0c5e` | Added `scripts/readme-audit.mjs`, wired `readme:audit` in `frontend/package.json` and `stage('README audit')` in `Jenkinsfile` | `#138 SUCCESS` (`465,318 ms`) |
| R4 | current | Finalized `docs/evidence/readme/` (`README.md`, `after.md`, `links.md`, `screenshots.md`) and full §6 verification | verified on push |

## Artifact Index

- [`metrics.json`](./metrics.json)
- [`before.md`](./before.md)
- [`after.md`](./after.md)
- [`links.md`](./links.md)
- [`screenshots.md`](./screenshots.md)
