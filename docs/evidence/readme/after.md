# Final README Audit (Phase R4)

Captured on `2026-12-09` after completing Phases R0-R3 (`README.md`, `README.id.md`, `docs/capstone/architecture.md`, `scripts/readme-audit.mjs`, `frontend/package.json`, and `Jenkinsfile`).

## Final Measurements

- `README.md` (English): `212` lines, `12` H2 sections + H1 title, `67` checked relative links/images (`0` broken)
- `README.id.md` (Indonesian mirror): `212` lines, `12` H2 sections + H1 title, `67` checked relative links/images (`0` broken)
- Total relative links/images verified: `134/0` (`134` checked, `0` broken)
- Mojibake (`â€”`, `Ã`, `Â`, replacement chars): `0`
- Em dashes (`—`) or en dashes (`–`) in prose: `0`
- Stale `302` test count in `README.md`, `README.id.md`, or `docs/capstone/architecture.md`: `0` (updated to `305 passed`)
- Bare claims without relative proof links in status/claims tables: `0`
- Forbidden unverified marketing phrases (`production-ready`, `ZAP clean`, `zero vulnerabilities`, `fully compliant`, `pen-tested`): `0`
- Single source of truth metrics file: [`metrics.json`](./metrics.json)
- Automated CI enforcement: `node scripts/readme-audit.mjs` (`readme_audit_ok`) wired into `frontend/package.json` (`readme:audit`) and `Jenkinsfile` (`stage('README audit')` directly after `stage('Docs audit')`)

## Required Section Parity (`12` H2 Sections Each)

| # | `README.md` (English) | `README.id.md` (Indonesian) |
|---:|---|---|
| 1 | `## Verified status` | `## Status terverifikasi` |
| 2 | `## Capstone context` | `## Konteks capstone` |
| 3 | `## Problem statement, objectives, and scope` | `## Rumusan masalah, tujuan, dan ruang lingkup` |
| 4 | `## Architecture and pipeline` | `## Arsitektur dan pipeline` |
| 5 | `## Five capstone claims and visual proof` | `## Lima klaim capstone dan bukti visual` |
| 6 | `## Quickstart (zero-setup Docker demo)` | `## Mulai cepat (demo Docker tanpa setup)` |
| 7 | `## Examiner 5-step demo` | `## Panduan demo 5 langkah untuk penguji` |
| 8 | `## Security standards mapping` | `## Pemetaan standar keamanan siber` |
| 9 | `## Repository map and documentation index` | `## Peta repositori dan indeks dokumentasi` |
| 10 | `## Verification commands and expected results` | `## Perintah verifikasi dan hasil yang diharapkan` |
| 11 | `## Limitations and non-goals` | `## Batasan dan hal di luar tujuan proyek` |
| 12 | `## Credits and repository notice` | `## Kredit dan catatan repositori` |
