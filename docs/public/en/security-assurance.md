---
title: Security Assurance, ASVS 5.0 & ZAP DAST
shortTitle: Security Assurance
summary: OWASP ASVS 5.0 control mapping, STRIDE threat model, automated CI security verification, and OWASP ZAP baseline DAST.
status: implemented
owner: Application Security Team
audience: Security assessors, auditors, AppSec engineers
lastVerifiedCommit: 510f572
---

## Purpose and Audience {#purpose}

This page summarizes how DevSecOps Hub verifies its own security posture in CI and staging: formal OWASP ASVS 5.0 control mapping (`docs/security/asvs-5-mapping.md`), STRIDE threat modeling (`docs/security/threat-model.md`), automated pytest regression suites, SAST/SCA/container scanning, and OWASP ZAP passive baseline DAST.

## Prerequisites {#prerequisites}

- Local Python backend environment (`pytest`) to run the ASVS and docs-mapping verification tests.
- Docker Engine and a running local staging stack (`compose.staging.yml`) to re-run OWASP ZAP baseline scans.

## ASVS 5.0 Control Verification and ZAP Baseline {#assurance-controls}

CI runs `backend/tests/test_security_docs_mapping.py` on every build to guarantee that every file path and pytest function referenced in `docs/security/asvs-5-mapping.md` still exists and passes.

| Assurance Layer | Tool / Suite | Verified Coverage |
| --- | --- | --- |
| OWASP ASVS 5.0 (V2–V14) | `backend/tests/test_security_asvs.py` + domain suites (`302 passed`) | Argon2 auth, MFA/step-up, SCIM, RBAC/ABAC, anti-BOLA `404`, AES-256-GCM AAD, SSRF DNS pinning, HMAC anti-replay |
| Secret Scanning | `node scripts/secret_scan.mjs` | Fail-closed CI gate blocking hardcoded credentials and private keys |
| SAST & Container Scan | Semgrep (`--config auto --error`) + Trivy `0.58.1` (`CRITICAL,HIGH --ignore-unfixed`) | Fail-closed Jenkins stages archiving `semgrep.sarif`, `trivy.sarif`, `trivy-sbom.json` |
| Baseline DAST | `ghcr.io/zaproxy/zaproxy:stable` (`zap-baseline.py`, ZAP `2.17.1`) | Passive scan against live staging (`http://host.docker.internal:3010`): **0 High, 2 Medium, 7 Low, 5 Informational** |

```bash title="Run ASVS regression suite and OWASP ZAP baseline against local staging"
cd backend && python -m pytest tests/test_security_asvs.py tests/test_security_docs_mapping.py tests/test_tenant_isolation.py -q

docker run --rm --add-host=host.docker.internal:host-gateway \
  -v "$PWD/zap-out:/zap/wrk:rw" \
  ghcr.io/zaproxy/zaproxy:stable \
  zap-baseline.py -t http://host.docker.internal:3010 -r zap-baseline.html -J zap-baseline.json
```

## Expected Output {#expected-output}

- Pytest reports `0 failed` across all ASVS, tenant-isolation, and documentation-mapping tests.
- ZAP baseline exits without High-risk alerts (`0 High`), generating `zap-baseline.html` and `zap-baseline.json` for review.

## Failure Modes and Recovery {#failure-modes}

| Failure | Cause | Recovery |
| --- | --- | --- |
| `test_security_docs_mapping.py` fails | A security file or test referenced in `asvs-5-mapping.md` was renamed or removed | Update both the implementation/test and `docs/security/asvs-5-mapping.md` in the same PR. |
| Semgrep or Trivy Jenkins stage exits `1` | New blocking SAST finding or fixable HIGH/CRITICAL container CVE | Remediate the finding or upgrade the base package; never silence gates without AppSec review. |
| ZAP cannot reach `host.docker.internal:3010` | Staging stack is stopped or firewall blocks container bridge | Start `compose.staging.yml` and confirm `curl -fsS http://127.0.0.1:3010/status`. |

## Security, Tenant Notes, and Related Links {#security-and-links}

- **Honest scope**: Current DAST proof is an unauthenticated passive ZAP baseline against local staging; authenticated active DAST and external third-party penetration tests are not claimed.
- Related guides: [Architecture](/docs/architecture), [Capstone Pipeline](/docs/capstone-pipeline), and [RBAC & Audit Evidence](/docs/rbac-audit-evidence).
- Source verification: `docs/security/asvs-5-mapping.md` and `docs/security/threat-model.md`.
