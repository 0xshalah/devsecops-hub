---
title: Capstone Automated DevSecOps CI/CD Pipeline
shortTitle: Capstone Pipeline
summary: Verified Jenkinsfile security gates, red/green proof, Trivy/Semgrep SARIF & SBOM, staging deploy/rollback, and OWASP ZAP DAST.
status: implemented
owner: DevSecOps Capstone Team
audience: Evaluators, security auditors, release engineers, operators
lastVerifiedCommit: 510f572
---

## Purpose and Audience {#purpose}

This page documents the end-to-end automated DevSecOps CI/CD pipeline defined in `Jenkinsfile` and verified against the local staging environment (`compose.staging.yml`). Evaluators and operators can reproduce every build, security gate, staging deploy, rollback drill, and baseline DAST scan from this repository.

## Prerequisites {#prerequisites}

- Local Jenkins controller (`http://127.0.0.1:8080`, job `devsecops-hub-ci`) with Python 3.12, Bun 1.4+, Node 22+, Git, and Docker available on the agent.
- Local `.env.staging` (gitignored) for deploying `compose.staging.yml` on ports `8010` (backend) and `3010` (frontend).

## Exact Jenkins Pipeline Stages {#jenkins-stages}

Every commit on `main` executes the following fail-closed stages in `Jenkinsfile`:

| Stage | Tool / Command | Failure Policy | Archived Artifacts |
| --- | --- | --- | --- |
| Checkout & Docker Probe | `git rev-parse --short HEAD`, `docker info` | Fail if Docker daemon unreachable | Console log |
| Backend Tests | `pytest -q --junitxml=build-reports/pytest.xml` (`302 passed`) | Fail on any test failure | `pytest.xml` |
| Frontend Checks | `bun install --frozen-lockfile`, `typecheck`, `lint`, `build` | Fail on error | Console log |
| i18n & Docs Audit | `node scripts/i18n-audit.mjs`, `node scripts/docs-audit.mjs` | Fail on blocking i18n or docs parity/accuracy error | Console log |
| Secret Scan | `node scripts/secret_scan.mjs` | Fail-closed (exit `1` on secret pattern) | Console log |
| SAST: Semgrep | `semgrep/semgrep:latest` (`--config auto --sarif --error backend`) | Fail-closed on blocking finding | `semgrep.sarif` |
| Container Build | `docker build -t devsecops-hub-backend:<sha> backend` | Fail on build error | Image digest |
| Container Scan & SBOM | `aquasec/trivy:0.58.1` (`vuln,secret`, CycloneDX) | Fail-closed on fixable `CRITICAL`/`HIGH` | `trivy.sarif`, `trivy-sbom.json` |
| Release & Migration Gate | `release_migration_gate.py`, `build_release_artifact.py`, `verify_release_artifact.py` | Fail on migration/signature tamper | `release-manifest.json`, `app-sbom.cdx.json`, `provenance.json`, `provenance.sig` |
| SCA to SARIF | `pip-audit`, `bun audit`, `scripts/ci/sca-to-sarif.mjs` | Convert SCA findings to SARIF 2.1.0 | `sca-python.sarif`, `sca-node.sarif` |
| Optional Smoke & Gate Push | `release_smoke_gate.py`, `scripts/ci/push-sca.mjs` | Fail-closed when target URL provided | Console log |

## Verified Capstone Proof and Commands {#verified-proof}

| Claim | Verified Proof | Build / Measurement |
| --- | --- | --- |
| Secret gate blocks leaks | Temporary branch `demo/security-gate-red` failed at `Secret scan` (`secret_scan_failed`), then branch deleted | Jenkins `#121 FAILURE` (`2eea23f5cd8f`, `145,626 ms`) |
| Full SAST/SCA/Container/SBOM pass | 13 archived build artifacts including `semgrep.sarif`, `trivy.sarif`, `trivy-sbom.json`, `provenance.sig` | Jenkins `#120 SUCCESS` (`eb5ceadfc0d0`) and `#122 SUCCESS` (`5703873729c1`) |
| Staging image deploy | `compose.staging.yml` running tagged backend + frontend images + Postgres 16 + migration | Healthy on `:8010` and `:3010`, `smoke_ok` |
| Real container rollback | Switched `devsecops-hub-backend` image tag `c99a745` -> `eb5cead` with post-rollback `smoke_ok` | **16.83 seconds** measured rollback |
| Baseline DAST scan | OWASP ZAP `2.17.1` passive baseline against live staging `:3010` | **0 High**, 2 Medium, 7 Low, 5 Informational |

```bash title="Reproduce staging deploy, smoke check, rollback, and ZAP baseline locally"
export IMAGE_TAG=$(git rev-parse --short HEAD)
docker build -t "devsecops-hub-backend:${IMAGE_TAG}" backend
docker build -t "devsecops-hub-frontend:${IMAGE_TAG}" frontend
docker compose -f compose.staging.yml up -d --wait
FRONTEND_URL=http://127.0.0.1:3010 bash scripts/smoke_test.sh http://127.0.0.1:8010

# Rollback drill to previous verified tag:
export IMAGE_TAG=<previous_short_sha>
docker compose -f compose.staging.yml up -d --wait
FRONTEND_URL=http://127.0.0.1:3010 bash scripts/smoke_test.sh http://127.0.0.1:8010
```

## Expected Output and Failure Modes {#failure-modes}

- A clean commit exits `0` across all Jenkins stages (`result=SUCCESS`) and archives SARIF, CycloneDX SBOM, and Ed25519 provenance files.
- If a secret, blocking Semgrep finding, fixable HIGH/CRITICAL container CVE, or stale docs claim is introduced, the corresponding stage aborts the pipeline immediately before staging promotion.

## Security, Tenant Notes, and Honest Scope {#security-and-links}

- **Honest scope**: Jenkins, Docker build/scan, `compose.staging.yml`, and OWASP ZAP all execute on a single local host. External OCI registry push with keyless Cosign OIDC is **BLOCKED** (no external registry/OIDC credentials), and cloud multi-host blue-green deployment or authenticated active DAST are not claimed.
- **Secret hygiene**: `.env.staging` and Jenkins credentials never enter Git or public docs.
- Related docs: [Architecture](/docs/architecture), [Release Runbook](/docs/runbooks-release), and [Security Assurance](/docs/security-assurance).
- Source verification: `Jenkinsfile`, `compose.staging.yml`, and `docs/capstone/architecture.md`.
