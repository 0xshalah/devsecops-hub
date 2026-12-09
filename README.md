# DevSecOps Hub

Automated DevSecOps CI/CD pipeline and security control plane for fail-closed software delivery, SARIF/SBOM evidence tracking, and reproducible local verification.

Language: **English** | [Bahasa Indonesia](./README.id.md)

## Verified status

| Check | Result | Evidence |
|---|---|---|
| Backend and ASVS tests | `305 passed` | [Containerized Jenkins build #1](./docs/evidence/deployment/jenkins-build.txt) |
| Bilingual docs portal | `28` EN / `28` ID (`1809` i18n keys, `0` blocking) | [Docs evidence pack](./docs/evidence/docs/README.md) |
| Clean-room Docker demo | `8/8` binary gates pass | [Deployment evidence pack](./docs/evidence/deployment/README.md) |
| Archived CI artifacts | `13` files per build (`698,839 ms`) | [Jenkins build #1 log](./docs/evidence/deployment/jenkins-build.txt) |
| OWASP ZAP baseline DAST | `0 High`, `2 Medium` (CSP, anti-clickjacking), `7 Low`, `5 Info` | [ZAP baseline summary](./docs/evidence/capstone/zap/SUMMARY.md) |

## Capstone context

| Field | Value |
|---|---|
| Program Studi | Rekayasa Keamanan Siber <!-- EDIT ME --> |
| Jenjang | <!-- EDIT ME --> |
| Semester | 7 <!-- EDIT ME --> |
| Mahasiswa | <!-- EDIT ME --> |
| NIM | <!-- EDIT ME --> |
| Instansi Magang | <!-- EDIT ME --> |
| Dosen Pembimbing | <!-- EDIT ME --> |
| Tahun | <!-- EDIT ME --> |

## Problem statement, objectives, and scope

### Problem statement

- Security scanner outputs (SAST, SCA, secret scanning, container scanning, DAST) are scattered across CLI logs and incompatible formats, making triage slow and audit trails incomplete.
- Security checks in typical student and internship pipelines are advisory rather than fail-closed, so leaked secrets or fixable high-severity container vulnerabilities still reach staging.
- Releases ship without an SBOM or cryptographic provenance manifest, leaving no way to verify what packages and artifacts went into a deployed image.
- Local CI/CD setups often require manual Python, Node, Bun, PostgreSQL, Jenkins wizard, and plugin installation, preventing an examiner from reproducing the pipeline on a fresh clone.

### Objectives

- Provide a one-command Docker Compose environment (`db`, automatic SQL migrations, FastAPI backend, Next.js frontend, and pre-configured Jenkins) that starts from a clean clone without a `.env` file.
- Enforce fail-closed security gates in [Jenkinsfile](./Jenkinsfile) across unit/ASVS tests, secret scanning, Semgrep SAST, Trivy image scanning, migration checks, and Ed25519-signed release manifests.
- Produce verifiable, archived evidence (SARIF 2.1.0, CycloneDX SBOM, JUnit XML, signed provenance, OWASP ZAP baseline reports, and rollback timings) for every claim.
- Operate a multi-tenant control plane that ingests findings, scores risk with RBVM (`CVSS + EPSS + CISA KEV + exposure`), triggers two-way Jenkins builds, and records immutable audit logs.

> **Scope and honest limitations:** All Jenkins builds, Docker builds, Trivy/Semgrep scans, staging deployments (`compose.staging.yml`), and OWASP ZAP baseline scans ran on a single local host. Production compose exists in [`compose.prod.yml`](./compose.prod.yml), while [`docker-compose.yml`](./docker-compose.yml) is strictly for localhost demo and evaluation. External OCI registry push, keyless Sigstore Cosign OIDC attestation, cloud multi-host failover, authenticated active DAST, and paid external penetration testing are out of scope. ZAP baseline recorded `0 High` and `2 Medium` findings (missing CSP and anti-clickjacking headers on direct Next.js staging without Caddy); see [zap/SUMMARY.md](./docs/evidence/capstone/zap/SUMMARY.md).

## Architecture and pipeline

End-to-end automated DevSecOps CI/CD flow implemented in [Jenkinsfile](./Jenkinsfile) and documented in [docs/capstone/architecture.md](./docs/capstone/architecture.md):

```mermaid
flowchart LR
    A["Commit / Push"] --> B["Pre-configured Jenkins<br/>(JCasC + auto-seeded job)"]
    B --> C["Unit, ASVS & Audits<br/>(pytest 305 passed, tsc, lint, i18n, docs, readme)"]
    C --> D["Secret, SAST & SCA<br/>(secret_scan, Semgrep --error, pip-audit, bun audit)"]
    D --> E["Container Build<br/>(devsecops-hub-backend:&lt;sha&gt;)"]
    E --> F["Trivy Scan & SBOM<br/>(trivy.sarif, trivy-sbom.json)"]
    F --> G["Signed Release Gate<br/>(migration check + Ed25519 manifest)"]
    G --> H["Staging Deploy & Smoke<br/>(compose.staging.yml + smoke_test.sh)"]
    H --> I["ZAP Baseline DAST<br/>(0 High, 2 Medium)"]
    I --> J["Promote / Rollback<br/>& Control Plane"]
```

### Pipeline stages and security gates

| Stage | Tool / Script | Fail condition | Archived / stored artifact |
|---|---|---|---|
| Checkout & Docker probe | `git rev-parse --short HEAD`, `docker info` | Daemon unreachable or checkout error | Console log |
| Backend ASVS & unit tests | `pytest -q --junitxml=...` (`305 passed`) | Any failing test | `pytest.xml` |
| Frontend typecheck, lint & build | `tsc --noEmit`, `oxlint`, `bun run build` | Type, lint, or build error | Console log |
| i18n, docs & README audits | `i18n-audit.mjs`, `docs-audit.mjs`, `readme-audit.mjs` | Blocking i18n, docs, link, or metric drift | Console log |
| Secret scan | `node scripts/secret_scan.mjs` | Any high-confidence secret pattern (exit 1) | Console log (RED proof `#121`) |
| SAST | `semgrep/semgrep:latest` (`--config auto --error`) | Any blocking finding | `semgrep.sarif` |
| Container build | `docker build` (`devsecops-hub-backend:<sha>`) | Build failure | Local immutable image digest |
| Container scan & SBOM | `aquasec/trivy:0.58.1` (`vuln,secret`, CycloneDX) | Fixable `CRITICAL`/`HIGH` (`--exit-code 1`) | `trivy.sarif`, `trivy-sbom.json` |
| Migration & release signing gate | `release_migration_gate.py`, `build_release_artifact.py`, `verify_release_artifact.py` | Migration mismatch or invalid Ed25519 signature | `app-sbom.cdx.json`, `release-manifest.json`, `provenance.json`, `provenance.sig`, `signing-public.pem` |
| SCA to SARIF | `pip-audit`, `bun audit`, `scripts/ci/sca-to-sarif.mjs` | Conversion error; feeds hub SARIF gate | `pip-audit.json`, `bun-audit.json`, `sca-python.sarif`, `sca-node.sarif` |
| Staging deploy & smoke test | `compose.staging.yml`, `scripts/smoke_test.sh` | Unhealthy container or non-2xx smoke check | [`staging-deploy.log`](./docs/evidence/capstone/staging-deploy.log), [`smoke-green.txt`](./docs/evidence/capstone/smoke-green.txt) |
| Rollback & baseline DAST | `IMAGE_TAG=<prev_sha>` rollback, `zap-baseline.py` | Post-rollback smoke failure or High DAST alert | [`rollback.txt`](./docs/evidence/capstone/rollback.txt), [`zap-baseline.html`](./docs/evidence/capstone/zap/zap-baseline.html) |

All **13 archived artifacts** from containerized Jenkins build `#1` ([`jenkins-build.txt`](./docs/evidence/deployment/jenkins-build.txt)): `pytest.xml`, `semgrep.sarif`, `trivy.sarif`, `trivy-sbom.json`, `sca-python.sarif`, `sca-node.sarif`, `pip-audit.json`, `bun-audit.json`, `app-sbom.cdx.json`, `release-manifest.json`, `provenance.json`, `provenance.sig`, and `signing-public.pem`.

## Five capstone claims and visual proof

| # | Claim | Build / SHA | Evidence |
|---|---|---|---|
| 1 | A fake secret makes the pipeline **RED** | `#121 FAILURE` (`2eea23f5cd8f`) | [`pipeline-red.txt`](./docs/evidence/capstone/pipeline-red.txt), [`pipeline-red.png`](./docs/evidence/capstone/pipeline-red.png) |
| 2 | SAST, SCA, secret, container scan, and SBOM run | `#120 SUCCESS` (`eb5ceadfc0d0`), container `#1` (`698,839 ms`, `13` artifacts) | [`pipeline-green.txt`](./docs/evidence/capstone/pipeline-green.txt), [`pipeline-green.png`](./docs/evidence/capstone/pipeline-green.png), [`jenkins-build.txt`](./docs/evidence/deployment/jenkins-build.txt) |
| 3 | Real built images deploy to staging | `c99a745` (`compose.staging.yml`) | [`staging-ps.txt`](./docs/evidence/capstone/staging-ps.txt), [`staging-deploy.log`](./docs/evidence/capstone/staging-deploy.log), [`staging-status.png`](./docs/evidence/capstone/staging-status.png) |
| 4 | Smoke test and real image rollback work | `c99a745` <-> `eb5cead` (`16.83s` rollback, `14.95s` roll-forward) | [`smoke-green.txt`](./docs/evidence/capstone/smoke-green.txt), [`rollback.txt`](./docs/evidence/capstone/rollback.txt) |
| 5 | OWASP ZAP baseline DAST exists | `c99a745` (`0 High`, `2 Medium`, `7 Low`, `5 Info`) | [`zap-baseline.html`](./docs/evidence/capstone/zap/zap-baseline.html), [`zap-baseline.json`](./docs/evidence/capstone/zap/zap-baseline.json), [`zap/SUMMARY.md`](./docs/evidence/capstone/zap/SUMMARY.md) |

<table>
  <tr>
    <td align="center" width="33%">
      <a href="./docs/evidence/capstone/pipeline-red.png"><img src="./docs/evidence/capstone/pipeline-red.png" alt="Jenkins RED secret scan gate failure" width="100%" /></a><br />
      <sub>1. Fail-closed secret gate (RED #121)</sub>
    </td>
    <td align="center" width="33%">
      <a href="./docs/evidence/deployment/screenshots/jenkins-build.png"><img src="./docs/evidence/deployment/screenshots/jenkins-build.png" alt="Containerized Jenkins build 1 green with 13 artifacts" width="100%" /></a><br />
      <sub>2. Containerized Jenkins #1 GREEN (13 artifacts)</sub>
    </td>
    <td align="center" width="33%">
      <a href="./docs/evidence/deployment/screenshots/app-overview.png"><img src="./docs/evidence/deployment/screenshots/app-overview.png" alt="Control plane status page operational" width="100%" /></a><br />
      <sub>3. Control plane /status operational</sub>
    </td>
  </tr>
</table>

## Quickstart (zero-setup Docker demo)

Run the full stack (`db`, idempotent `migrate`, FastAPI `backend`, Next.js `frontend`, and pre-configured `jenkins` with auto-seeded `devsecops-hub-ci`) from a clean clone without `.env` and without host Python, Node, Bun, or Jenkins:

```bash
git clone https://github.com/0xshalah/devsecops-hub.git
cd devsecops-hub
docker compose up -d --build
```

| Service / Action | Endpoint or command | Notes |
|---|---|---|
| Frontend | `http://localhost:3000` | `/setup`, `/status`, bilingual `/docs` (`28` EN / `28` ID) |
| Backend API | `http://localhost:8000/api/v1/status` | Also `/health` and `/metrics`; Postgres stays internal (no host `5432`) |
| Jenkins | `http://localhost:8080` | No wizard; `admin` / `devsecops-local-demo` (**localhost-only demo password**, never for production; override via `JENKINS_ADMIN_PASSWORD`) |
| Optional profiles | `--profile observability`, `--profile mcp`, `--profile dast` | Prometheus `:9090` + Grafana `:3001`, MCP `:8001`, or one-shot ZAP baseline |
| Reset volumes | `docker compose down -v && docker compose up -d --build` | Wipes database and Jenkins volumes and re-runs migrations cleanly |

Clean-room timings recorded in [`docs/evidence/deployment/cold-start.txt`](./docs/evidence/deployment/cold-start.txt): `422.51s` uncached cold start, `39.44s` cached clean clone, `16.75s` warm restart, and `22.52s` reset from an empty database. Because the verification host already ran a Windows Jenkins service on port `8080`, clean-room evidence passed `JENKINS_PORT=8088`; a clean reviewer machine uses `8080` directly with no override.

## Examiner 5-step demo

1. **Check live health:** Open `http://localhost:3000/status` and `http://localhost:8000/api/v1/status` to verify the web UI, API, and migrated PostgreSQL 16 database report operational status.
2. **Verify bilingual documentation:** Open `http://localhost:3000/docs` and switch between English (`28` pages) and Indonesian (`28` pages).
3. **Run the containerized pipeline:** Open `http://localhost:8080`, log in with the localhost demo credentials, open the auto-seeded `devsecops-hub-ci` pipeline, click **Build Now**, and inspect the `13` archived artifacts.
4. **Run security tests or optional profiles:** Execute `pytest -m security -v` for the OWASP ASVS v5.0 suite, or start `docker compose --profile observability up -d` (Grafana `:3001` with auto-provisioned `ops/grafana/dashboard.json`).
5. **Confirm idempotent reset:** Run `docker compose down -v` followed by `docker compose up -d --build` and verify `/api/v1/status` and `/job/devsecops-hub-ci/api/json` return HTTP `200` again.

## Security standards mapping

| Domain / Standard | Implemented controls | Verification / Reference |
|---|---|---|
| OWASP ASVS v5.0 | JWT validation, strict CORS, RBAC/SoD, anti-IDOR `404`, SSRF guard, path traversal limits, AES-256-GCM, webhook anti-replay | [`docs/security/asvs-5-mapping.md`](./docs/security/asvs-5-mapping.md), [`backend/tests/test_security_asvs.py`](./backend/tests/test_security_asvs.py) |
| STRIDE threat model | System trust boundaries, attack surfaces, mitigations, and residual risks mapped to code | [`docs/security/threat-model.md`](./docs/security/threat-model.md) |
| Supply chain | CycloneDX 1.6 SBOM, Ed25519-signed release manifest, Trivy fail-closed scan; external OCI push and keyless Sigstore OIDC are out of scope | [`docs/evidence/capstone/README.md`](./docs/evidence/capstone/README.md), [`scripts/build_release_artifact.py`](./scripts/build_release_artifact.py) |
| RBVM & policy gates | Risk scoring from `CVSS + EPSS + CISA KEV + service exposure`, SARIF 2.1.0 deduplication, and fail-closed policy evaluation | [`PRD.md`](./PRD.md), [`docs/public/en/rbvm-policy-gates.md`](./docs/public/en/rbvm-policy-gates.md) |
| Defense in depth | PostgreSQL RLS on tenant tables, AES-256-GCM AAD credential encryption, SSRF blocklist, anti-IDOR `404`, immutable audit logs | [`backend/tests/test_security_asvs.py`](./backend/tests/test_security_asvs.py), [`docs/compliance/evidence-pack.md`](./docs/compliance/evidence-pack.md) |
| Production hardening | Non-root read-only containers, TLS via Caddy, `COOKIE_SECURE=true`, no Jenkins, and no Docker socket in production compose | [`compose.prod.yml`](./compose.prod.yml), [`backend/tests/test_deploy_guardrails.py`](./backend/tests/test_deploy_guardrails.py) |
| MCP & AI governance | Thin-wrapper MCP server over REST (`DEPLOY=false`), scoped tokens, human approval gates, and kill switch | [`mcp/`](./mcp/), [`docs/public/en/ai-mcp-governance.md`](./docs/public/en/ai-mcp-governance.md) |

## Repository map and documentation index

```text
devsecops-hub/
├── backend/         FastAPI control plane, RBVM engine, SARIF parser, 305 pytest tests
├── frontend/        Next.js 16 dashboard, bilingual /docs portal (28 EN / 28 ID)
├── mcp/             Thin-wrapper MCP server (Streamable HTTP + stdio, scan-only)
├── ops/             Pre-configured Jenkins image (JCasC + seed job), Prometheus, Grafana
├── migrations/      Ordered PostgreSQL schema and RLS migration scripts
├── scripts/ci/      SCA-to-SARIF converters and CI hub gate push helpers
└── docs/
    ├── capstone/    End-to-end CI/CD architecture flowchart and stage breakdown
    ├── evidence/    Capstone, clean-room deployment, docs, and README evidence packs
    ├── security/    STRIDE threat model and OWASP ASVS v5.0 mapping
    ├── runbooks/    Release, rollback, backup/restore, DR game day, observability
    └── public/      Bilingual documentation source (en/ and id/)
```

| Document | Purpose |
|---|---|
| [`PRD.md`](./PRD.md) | Full architecture, canonical domain entities, PostgreSQL schema, and API/MCP specs |
| [`DEPLOYMENT.md`](./DEPLOYMENT.md) | Local demo, staging (`compose.staging.yml`), and production (`compose.prod.yml`) deployment guide |
| [`Jenkinsfile`](./Jenkinsfile) | Declarative multi-stage DevSecOps CI/CD pipeline (Linux container and Windows compatible) |
| [`docs/capstone/architecture.md`](./docs/capstone/architecture.md) | Capstone pipeline flowchart and stage failure policies |
| [`docs/evidence/capstone/README.md`](./docs/evidence/capstone/README.md) | Five capstone claims with RED/GREEN builds, staging deploy, rollback drill, and ZAP baseline |
| [`docs/evidence/deployment/README.md`](./docs/evidence/deployment/README.md) | Clean-room clone `8/8` gate proof, cold/warm timings, and 5 Chrome CDP screenshots |
| [`docs/security/threat-model.md`](./docs/security/threat-model.md) | Formal STRIDE threat model and trust-boundary analysis |
| [`docs/security/asvs-5-mapping.md`](./docs/security/asvs-5-mapping.md) | OWASP ASVS v5.0 requirement-to-test traceability matrix |
| [`docs/compliance/evidence-pack.md`](./docs/compliance/evidence-pack.md) | Audit evidence pack structure and compliance artifacts |
| [`docs/runbooks/release.md`](./docs/runbooks/release.md) | Staging release verification and image rollback procedure |
| [`docs/public/en/introduction.md`](./docs/public/en/introduction.md) / [`docs/public/id/introduction.md`](./docs/public/id/introduction.md) | Source pages for the interactive `/docs` portal (`28` EN / `28` ID) |

## Verification commands and expected results

```bash
# Backend unit + OWASP ASVS v5.0 regression suite (expected: 305 passed, 0 failed)
cd backend && pytest -q
cd backend && pytest -m security -v

# Frontend typecheck, lint, i18n, docs audit, and build (expected: all exit 0)
cd frontend && bunx tsc --noEmit && bun run lint
cd frontend && node scripts/i18n-audit.mjs   # 1809 keys, 0 blocking
cd frontend && node scripts/docs-audit.mjs   # 28 EN / 28 ID, 0 errors
cd frontend && bun run build

# Repository README and secret hygiene gates (expected: readme_audit_ok, secret_scan_ok)
node scripts/readme-audit.mjs
node scripts/secret_scan.mjs
```

## Limitations and non-goals

- **Single-host execution:** Jenkins (`localhost:8080`), Docker build/scan, staging (`compose.staging.yml`), and OWASP ZAP run on a single host. Cloud multi-host failover is not part of this capstone.
- **No external OCI push or keyless Cosign OIDC:** Images are built, digested, and scanned locally; release manifests use Ed25519 signing keys (`--ephemeral-key` in CI) instead of public OIDC transparency logs.
- **Baseline passive DAST only:** OWASP ZAP ran passively against unauthenticated staging routes and reported `0 High`, `2 Medium` (missing CSP and anti-clickjacking headers on direct Next.js without Caddy), `7 Low`, and `5 Informational` alerts ([`zap/SUMMARY.md`](./docs/evidence/capstone/zap/SUMMARY.md)). Authenticated active DAST and external third-party penetration testing were not performed.
- **Demo vs production boundary:** Production compose exists in [`compose.prod.yml`](./compose.prod.yml) (guarded by [`test_deploy_guardrails.py`](./backend/tests/test_deploy_guardrails.py)), while [`docker-compose.yml`](./docker-compose.yml) mounts `/var/run/docker.sock` into the demo Jenkins container and uses a localhost-only demo password strictly for evaluation.

## Credits and repository notice

- Built as a Semester 7 Cybersecurity Engineering (Rekayasa Keamanan Siber) internship capstone project.
- Frontend dashboard shell builds on the Next.js + shadcn/ui starter attribution recorded in [`frontend/package.json`](./frontend/package.json).
- No separate `LICENSE` file is committed in this repository at this time; all rights remain with the repository author unless otherwise specified.
