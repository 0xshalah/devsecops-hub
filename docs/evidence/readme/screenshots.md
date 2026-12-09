# Embedded README Screenshots Inventory

All screenshots embedded in `README.md` and `README.id.md` are existing verified evidence PNGs already committed in the repository. No synthetic or mock screenshots were added.

| # | Relative Path | Size (Bytes) | Provenance / Source Run |
|---:|---|---:|---|
| 1 | `docs/evidence/capstone/pipeline-red.png` | `86,677` | Jenkins `#121 FAILURE` on `2eea23f5cd8f` (`Secret scan` fail-closed proof; see `docs/evidence/capstone/README.md`) |
| 2 | `docs/evidence/deployment/screenshots/jenkins-build.png` | `80,915` | Containerized Jenkins build `#1 SUCCESS` on clean-room clone `c11fed7f` (`698,839 ms`, `13` archived artifacts; see `docs/evidence/deployment/README.md`) |
| 3 | `docs/evidence/deployment/screenshots/app-overview.png` | `28,046` | Clean-room Docker stack live `/status` view (`Service status: Operational`, `Database: Up`; see `docs/evidence/deployment/README.md`) |

Additional linked (non-embedded) evidence screenshots referenced in the five claims table:

- `docs/evidence/capstone/pipeline-green.png` (Jenkins `#120 SUCCESS` on `eb5ceadfc0d0`)
- `docs/evidence/capstone/staging-status.png` (Live staging deployment `c99a745` on `compose.staging.yml`)
