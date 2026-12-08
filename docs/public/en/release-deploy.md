---
title: Release Engineering, Staging & Feature Flags
shortTitle: Release & Deploy
summary: Immutable Ed25519 release bundles, migration gates, local staging compose deploy/rollback, and server-side canary feature flags.
status: implemented
owner: Release Engineering Team
audience: Release engineers, DevOps operators, platform leads
lastVerifiedCommit: 877996c
---

## Purpose and Audience {#purpose}

DevSecOps Hub separates automated CI verification (`Jenkinsfile`) from explicit deployment. Operators generate signed release artifacts, verify migration safety, deploy immutable container image tags to staging (`compose.staging.yml`), record deployments and rollbacks in `/api/v1/platform/deployments`, and roll out risky changes incrementally with server-side canary feature flags.

## Prerequisites {#prerequisites}

- A green Jenkins build on the exact target commit SHA.
- Local `.env.staging` (gitignored) for `compose.staging.yml`, or secret-manager-backed `.env.prod` for production.
- `settings:write_policy` or `Owner` permissions for recording deployments and managing feature flags.

## Release Artifacts, Deployment, and Feature Flags {#release-workflows}

| Capability | Script / Endpoint | Purpose |
| --- | --- | --- |
| Build signed artifact | `scripts/build_release_artifact.py` | Creates `release-manifest.json`, CycloneDX 1.5 `app-sbom.cdx.json`, SLSA v1.0 `provenance.json`, and Ed25519 `provenance.sig` |
| Verify artifact | `scripts/verify_release_artifact.py` | Verifies Ed25519 signature and subject SHA-256 digests (fails on 1-byte tamper) |
| Migration gate | `scripts/release_migration_gate.py` | Fails release if checksums, rollback files, or idempotency guards fail |
| Deployment ledger | `GET/POST /api/v1/platform/deployments`, `POST /api/v1/platform/deployments/rollback` | Records `actor`, `git_sha`, `environment`, `smoke_passed`, and `duration_seconds` |
| Feature flags & canary | `GET/PUT /api/v1/platform/feature-flags/{flag_key}`, `.../evaluate`, `.../canary-probe` | Deterministic percentage rollout (`0-100%`) enforced server-side per workspace |

```bash title="Verify migration gate, build signed bundle, and deploy staging image tag"
python scripts/release_migration_gate.py
python scripts/build_release_artifact.py --out-dir artifacts/release --ephemeral-key
python scripts/verify_release_artifact.py --dir artifacts/release

export IMAGE_TAG=$(git rev-parse --short HEAD)
docker compose -f compose.staging.yml up -d --wait
FRONTEND_URL=http://127.0.0.1:3010 bash scripts/smoke_test.sh http://127.0.0.1:8010
```

```bash title="Configure a 10% canary feature flag rollout"
curl -fsS -X PUT -b cookies.txt -H "Content-Type: application/json" \
  "{{ORIGIN}}/api/v1/platform/feature-flags/new-triage-engine" \
  -d '{"enabled":true,"rollout_percentage":10,"description":"Canary rollout for triage v2"}'
```

## Expected Output {#expected-output}

- `verify_release_artifact.py` outputs `verify_release_ok` with exact `git_sha` and SBOM component count.
- `smoke_test.sh` outputs `smoke_ok base=http://127.0.0.1:8010 frontend=http://127.0.0.1:3010`.
- Rollback to a prior `IMAGE_TAG` completes and passes smoke checks in under 20 seconds on local staging (`16.83s` measured in Capstone verification).

## Failure Modes and Recovery {#failure-modes}

| Failure | Cause | Recovery |
| --- | --- | --- |
| `smoke_test.sh` exits non-zero after deploy | New image fails `/api/v1/health/ready` or `/status` | Immediately set `IMAGE_TAG=<previous_sha>` and run `docker compose -f compose.staging.yml up -d --wait`. |
| `release_migration_gate.py` fails | Edited applied migration or missing `.down.sql` rollback | Add a forward migration + rollback and run `python scripts/migration_checksums.py --update`. |
| Canary cohort experiences elevated 5xx | Feature bug under canary flag | Set `rollout_percentage: 0` or `enabled: false` via `PUT /api/v1/platform/feature-flags/{flag_key}`. |

## Security, Tenant Notes, and Related Links {#security-and-links}

- External OCI registry push with keyless Cosign OIDC is explicitly **BLOCKED** in this local single-host environment; local Ed25519 signing and image digest verification are enforced instead.
- Feature flag evaluation and deployment ledgers are workspace-scoped.
- Related guides: [Release Runbook](/docs/runbooks-release), [Migration Policy Runbook](/docs/runbooks-migration-policy), and [Capstone Pipeline](/docs/capstone-pipeline).
- Source verification: `docs/runbooks/release.md`, `backend/app/routes/release_ops.py`, and `backend/app/routes/feature_flags.py`.
