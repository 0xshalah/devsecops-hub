---
title: SARIF 2.1.0, SBOM & Artifact Attestation
shortTitle: SARIF, SBOM & Attestation
summary: Ingest SAST/SCA SARIF, index CycloneDX/SPDX SBOMs, sign local Ed25519 provenance, and understand Cosign OIDC status.
status: partial
owner: Supply Chain Security Team
audience: AppSec engineers, release engineers, compliance auditors
lastVerifiedCommit: 877996c
---

## Purpose and Audience {#purpose}

DevSecOps Hub correlates static findings, software dependency graphs, and cryptographic build provenance into one workspace supply-chain view (`/dashboard/supply-chain`).

> [!WARNING]
> **Status transparency (`partial`)**: SARIF 2.1.0 ingestion, CycloneDX/SPDX SBOM indexing, Trivy image scanning, and local SLSA v1.0 + Ed25519 release provenance are **implemented and verified in Jenkins**. Pushing signed container images to an external OCI registry with **keyless Cosign OIDC** is **BLOCKED** in the current local Jenkins environment because no external registry or OIDC signing identity is provisioned; the keyless Cosign commands below apply to external GitHub Actions workflows only.

## Prerequisites {#prerequisites}

- A scoped CI token (`SCANS_TRIGGER` for SARIF, `SBOM_WRITE` for SBOM/attestation ingestion).
- For Jenkins local provenance: Python 3.12 with `cryptography`, Docker, and `aquasec/trivy:0.58.1`.
- For GitHub Actions OCI signing (external workflow path): `id-token: write` permission and registry push credentials.

## Standardized Ingestion Endpoints {#ingest-endpoints}

| Endpoint | Accepted Format | Key Behavior |
| --- | --- | --- |
| `POST /api/v1/ingest/sarif` | SARIF 2.1.0 JSON | Deduplicates by `sha256(rule_id \| file_path \| start_line \| service_id)`, preserves `first_seen_at`, evaluates Policy Gate |
| `POST /api/v1/ingest/sbom` | CycloneDX 1.4-1.7 or SPDX 2.x JSON | Extracts components, PURLs, licenses, and correlates embedded CVEs |
| `POST /api/v1/ingest/attestation` | Cosign v3 / SLSA provenance metadata | Records immutable `sha256:` image digest, signer identity, and verification status |

## Current Jenkins Local Path vs GitHub Actions Path {#jenkins-vs-gha}

### Current Jenkins Local Path (Implemented and Verified)

In `Jenkinsfile`, container images are scanned with Trivy (`0.58.1`) to produce `trivy.sarif` and CycloneDX `trivy-sbom.json`, and release artifacts are signed locally with Ed25519 (`scripts/build_release_artifact.py` and `scripts/verify_release_artifact.py`):

```bash title="Local Jenkins Trivy SBOM and Ed25519 provenance verification"
python scripts/build_release_artifact.py --out-dir artifacts/release --ephemeral-key
python scripts/verify_release_artifact.py --dir artifacts/release
```

### External GitHub Actions Workflow Path (Keyless Cosign — BLOCKED in Local Jenkins)

When running in GitHub Actions with an external OCI registry, pin images strictly by immutable `sha256:<64-hex>` digest rather than `:latest`:

```bash title="GitHub Actions Trivy CycloneDX + keyless Cosign v3 (external workflow path)"
IMAGE_REF="ghcr.io/org/service@sha256:<64-hex-digest>"
trivy image --scanners vuln,secret --format sarif --output trivy.sarif "$IMAGE_REF"
trivy image --format cyclonedx --output sbom-cyclonedx.json "$IMAGE_REF"
cosign sign --yes --new-bundle-format "$IMAGE_REF"
cosign verify --new-bundle-format \
  --certificate-identity="https://github.com/org/repo/.github/workflows/devsecops-gate.yml@refs/heads/main" \
  --certificate-oidc-issuer="https://token.actions.githubusercontent.com" \
  "$IMAGE_REF"
```

## Expected Output {#expected-output}

Local provenance build and verification print exact digest and component counts:

```text title="Local Ed25519 provenance verification output"
release_artifact_built sha=877996c manifest_sha256=... sbom_components=78
verify_release_ok sha=877996c components=78 subjects=2
```

## Failure Modes and Recovery {#failure-modes}

| Failure | Cause | Recovery |
| --- | --- | --- |
| `verify_release_artifact.py` exits `1` | 1-byte tamper in `app-sbom.cdx.json` or `provenance.json` | Rebuild from a clean Git checkout; never bypass signature verification. |
| `422` on `/api/v1/ingest/attestation` | Mutable image tag (`:latest`) supplied instead of `sha256:<64-hex>` | Resolve and submit the immutable image digest from `docker image inspect`. |
| Trivy stage fails with exit `1` | Fixable `CRITICAL` or `HIGH` container vulnerability found | Upgrade the base image or vulnerable OS/Python package and re-run Jenkins. |

## Security, Tenant Notes, and Related Links {#security-and-links}

- Raw SARIF downloads (`GET /api/v1/scan-runs/{run_id}/sarif`) enforce workspace checks before touching storage and return `X-Content-Type-Options: nosniff` + `Content-Disposition: attachment`.
- Ephemeral signing keys stay in process memory and are never written to Git.
- Related guides: [CI/CD Policy Gate](/docs/ci-policy-gate), [Release & Deploy](/docs/release-deploy), and [Capstone Pipeline](/docs/capstone-pipeline).
- Source verification: `backend/app/routes/sbom.py`, `backend/app/routes/attestations.py`, and `scripts/build_release_artifact.py`.
