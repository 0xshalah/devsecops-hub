# Capstone Evidence Pack — Automated DevSecOps CI/CD Pipeline

This directory contains verifiable, command-backed evidence for the **Automated DevSecOps CI/CD Pipeline** capstone defense on `devsecops-hub`.

## Five Core Capstone Claims

| # | Claim | Evidence | SHA / Build |
|---|---|---|---|
| 1 | Pipeline blocks a secret | Red Jenkins console ([`pipeline-red.txt`](./pipeline-red.txt)) + screenshot ([`pipeline-red.png`](./pipeline-red.png)) failing at `Secret scan` (`secret_scan_failed` on temporary branch `demo/security-gate-red`, branch deleted after capture) | `2eea23f5cd8f` / Jenkins `#121 FAILURE` (`145,626 ms`) |
| 2 | SAST / SCA / secret / container scan run | Green Jenkins console ([`pipeline-green.txt`](./pipeline-green.txt)) + screenshot ([`pipeline-green.png`](./pipeline-green.png)) archiving 13 artifacts: `semgrep.sarif` (`2.01 MiB`, Semgrep `1.187.0 --error`), `trivy.sarif` (`479.70 KiB`, Trivy `0.58.1`), `trivy-sbom.json` (`275.17 KiB`, CycloneDX), `sca-python.sarif`, `sca-node.sarif`, `app-sbom.cdx.json`, `provenance.json`, `provenance.sig` | `eb5ceadfc0d0` / Jenkins `#120 SUCCESS` (`567,159 ms`) + final HEAD build (recorded in follow-up commit) |
| 3 | Real image deploys to staging | [`compose.staging.yml`](../../../compose.staging.yml) running real built images `devsecops-hub-backend:c99a745` (`sha256:5445f2c26cb2...`) and `devsecops-hub-frontend:c99a745` (`sha256:7de52f2f0f6d...`) + Postgres 16 + automated migration container: [`staging-ps.txt`](./staging-ps.txt), [`staging-deploy.log`](./staging-deploy.log), live screenshot [`staging-status.png`](./staging-status.png) | `c99a745f9466` (`compose.staging.yml` healthy on `:8010` / `:3010`) |
| 4 | Smoke and rollback work | Staging smoke output ([`smoke-green.txt`](./smoke-green.txt): `smoke_ok base=http://127.0.0.1:8010 frontend=http://127.0.0.1:3010`) + real container image rollback drill ([`rollback.txt`](./rollback.txt): `devsecops-hub-backend:c99a745` `5445f2c26cb2` -> `devsecops-hub-backend:eb5cead` `54d0050af980` in **16.83 s** with post-rollback `smoke_ok`, then rolled forward back to `c99a745` in **14.95 s**) | `c99a745` <-> `eb5cead` (`16.83 s` measured) |
| 5 | DAST baseline exists | OWASP ZAP `2.17.1` baseline scan against live staging (`http://host.docker.internal:3010`): [`zap/zap-baseline.html`](./zap/zap-baseline.html), [`zap/zap-baseline.json`](./zap/zap-baseline.json), [`zap/SUMMARY.md`](./zap/SUMMARY.md) (**0 High, 2 Medium, 7 Low, 5 Informational**), screenshot [`zap/zap-report.png`](./zap/zap-report.png) | `c99a745f9466` (scanned `2026-12-08 12:19:55 UTC`) |

## Additional Capstone Documentation

- Architecture & pipeline flowchart: [`docs/capstone/architecture.md`](../../capstone/architecture.md)
- Release & staging rollback runbook: [`docs/runbooks/release.md`](../../runbooks/release.md)
- Formal STRIDE threat model & OWASP ASVS 5.0 mapping (S1): [`docs/security/threat-model.md`](../../security/threat-model.md), [`docs/security/asvs-5-mapping.md`](../../security/asvs-5-mapping.md), [`docs/evidence/waves/S1.md`](../waves/S1.md)

## Scope & Honest Limitations

- **Local vs External**: Jenkins (`127.0.0.1:8080`), Docker build/scan, staging (`compose.staging.yml` on `:8010`/`:3010`), and OWASP ZAP all executed locally on a single host.
- **Not Claimed**: No external OCI registry push / keyless Sigstore Cosign OIDC attestation, no cloud multi-host production deployment, no paid external penetration test, and no authenticated active DAST scan.
- **Secret Hygiene**: All `.env.*` files (including `.env.staging`) are gitignored and never committed; the fake AWS example key in `pipeline-red.txt` is redacted while preserving the `secret_scan_failed` detection proof.
