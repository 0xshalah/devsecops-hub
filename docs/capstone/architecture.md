# DevSecOps Hub - Capstone CI/CD Architecture

This document describes the automated DevSecOps CI/CD pipeline implemented in `Jenkinsfile` and verified against the local staging environment (`compose.staging.yml`).

## End-to-End Pipeline Flow

```mermaid
flowchart LR
    A["Commit / Push"] --> B["Unit & ASVS Tests<br/>(pytest 302 passed, tsc, lint, i18n)"]
    B --> C["SAST / SCA / Secret Scan<br/>(secret_scan.mjs, Semgrep 1.187.0, pip-audit, bun audit)"]
    C --> D["Container Image Build<br/>(devsecops-hub-backend:&lt;sha&gt;, frontend:&lt;sha&gt;)"]
    D --> E["Container Scan & SBOM<br/>(Trivy 0.58.1 SARIF + CycloneDX 1.6)"]
    E --> F["Policy & Release Gate<br/>(Fail-closed: Semgrep --error, Trivy HIGH/CRIT --ignore-unfixed, Migration + Signed Manifest)"]
    F --> G["Staging Deploy<br/>(compose.staging.yml: Postgres 16 + Migrate + Backend :8010 + Frontend :3010)"]
    G --> H["Smoke Test & Baseline DAST<br/>(smoke_test.sh + OWASP ZAP baseline)"]
    H --> I["Promote or Rollback<br/>(Switch IMAGE_TAG=&lt;prev_sha&gt; + re-smoke)"]
```

## Stage Breakdown

| Stage | Tool / Script | Failure Policy | Archived / Stored Evidence |
|---|---|---|---|
| **Checkout & Docker Probe** | `git rev-parse --short HEAD`, `docker info` | Fail-closed if Docker daemon unreachable | Jenkins console log |
| **Backend Tests** | `pytest -q --junitxml=...` (302 tests, ASVS + STRIDE mapping) | Fail on any test failure | `backend/build-reports/pytest.xml` |
| **Frontend Checks** | `bun install --frozen-lockfile`, `typecheck`, `lint`, `build`, `i18n-audit.mjs` | Fail on error or blocking i18n issue | Jenkins console log |
| **Secret Scan** | `node scripts/secret_scan.mjs` | Fail-closed (exit 1 on high-confidence pattern match) | Jenkins red/green console logs |
| **SAST** | `semgrep/semgrep:latest` (`1.187.0`, `--config auto --error`) | Fail-closed on any blocking finding | `backend/build-reports/semgrep.sarif` |
| **Container Build** | `docker build -t devsecops-hub-backend:<sha> backend` | Fail on build error | Real immutable image SHA256 |
| **Container Scan & SBOM** | `aquasec/trivy:0.58.1` (`vuln,secret`, CycloneDX 1.6) | Fail-closed (`--exit-code 1` on fixable CRITICAL/HIGH) | `trivy.sarif`, `trivy-sbom.json` |
| **Release & Migration Gate** | `release_migration_gate.py`, `build_release_artifact.py`, `verify_release_artifact.py` | Fail on checksum/signature/migration error | `release-manifest.json`, `provenance.sig`, `app-sbom.cdx.json` |
| **SCA to SARIF** | `pip-audit`, `bun audit`, `scripts/ci/sca-to-sarif.mjs` | Export SARIF for control-plane ingestion | `sca-python.sarif`, `sca-node.sarif` |
| **Staging Deploy & Smoke** | `compose.staging.yml`, `scripts/smoke_test.sh` | Fail on unhealthy container or non-2xx smoke | `staging-deploy.log`, `staging-ps.txt`, `smoke-green.txt` |
| **Rollback** | `IMAGE_TAG=<previous_sha> docker compose -f compose.staging.yml up -d` + smoke | Verify previous image healthy and passing smoke | `rollback.txt` |
| **Baseline DAST** | `ghcr.io/zaproxy/zaproxy:stable` (`zap-baseline.py`) | Passive baseline report (review High findings) | `zap-baseline.html`, `zap-baseline.json`, `zap/SUMMARY.md` |
