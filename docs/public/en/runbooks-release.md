---
title: "Runbook: Release & Rollback"
shortTitle: Release Runbook
summary: Operator release checklist, local staging compose deployment, one-command rollback, and non-negotiable release guardrails.
status: implemented
owner: Release Engineering Team
audience: Release operators, DevOps engineers
lastVerifiedCommit: 877996c
---

## Purpose and Audience {#purpose}

Jenkins builds and tests; it never deploys silently. This runbook guides operators through building signed release artifacts, deploying immutable container tags to local staging (`compose.staging.yml`), running fail-closed smoke checks, and rolling back rapidly if a release regresses.

## Prerequisites {#prerequisites}

- Green Jenkins CI build on the exact commit SHA (`result=SUCCESS`).
- Fresh verified PostgreSQL backup (`scripts/backup_postgres.sh`).
- Passing migration dry-run (`scripts/migration_dry_run.sh`) and `scripts/release_migration_gate.py`.
- Gitignored `.env.staging` (local staging) or secret-manager `.env.prod` (production).

## Release Checklist and Commands {#checklist}

- Confirm `.env.staging` / `.env.prod` is present and not tracked in Git.
- Build and verify the Ed25519-signed release bundle (`scripts/build_release_artifact.sh`).
- Build tagged backend and frontend container images (`IMAGE_TAG=<short_sha>`).
- Deploy staging stack (`compose.staging.yml`) and wait for healthy containers.
- Run `scripts/smoke_test.sh` and confirm `smoke_ok` before promotion.

```bash title="Build signed artifact, deploy staging tag, and verify smoke checks"
bash scripts/build_release_artifact.sh artifacts/release

export IMAGE_TAG=$(git rev-parse --short HEAD)
docker build -t "devsecops-hub-backend:${IMAGE_TAG}" backend
docker build -t "devsecops-hub-frontend:${IMAGE_TAG}" frontend
docker compose -f compose.staging.yml up -d --wait
FRONTEND_URL=http://127.0.0.1:3010 bash scripts/smoke_test.sh http://127.0.0.1:8010
curl -fsS http://127.0.0.1:3010/status >/dev/null
```

## Rollback Procedure {#rollback}

Switch `IMAGE_TAG` back to the last known-good commit SHA (real container image switch, verified in **16.83 seconds** on local staging) and re-run smoke checks:

```bash title="Roll back staging container images and verify health"
export IMAGE_TAG=<previous_short_sha>
docker compose -f compose.staging.yml up -d --wait
FRONTEND_URL=http://127.0.0.1:3010 bash scripts/smoke_test.sh http://127.0.0.1:8010

# Or record rollback via the release helper script:
bash scripts/rollback_release.sh --env staging --target-url http://127.0.0.1:8010
```

If a release included an incompatible schema change, restore the pre-deploy database backup first before rolling back application images.

## Do Not Do This {#do-not-do-this}

> [!CAUTION]
> - **Do not** run `compose.prod.yml` for local staging without `.env.prod` and `Caddyfile`.
> - **Do not** deploy mutable `:latest` tags; always pin `IMAGE_TAG` to a verified short Git SHA.
> - **Do not** promote a release when `smoke_test.sh` or `verify_release_artifact.py` exits non-zero.
> - **Do not** drop or rename live database columns in the same release that stops reading them.

## Expected Output and Related Links {#expected-output}

- Passing deploy and rollback both print `smoke_ok base=http://127.0.0.1:8010 frontend=http://127.0.0.1:3010` and record audit entries in `/api/v1/platform/deployments`.
- External OCI registry push with keyless Cosign OIDC is **BLOCKED** in this local single-host environment (no external registry/OIDC credentials).
- Related docs: [Release & Deploy](/docs/release-deploy), [Migration Policy Runbook](/docs/runbooks-migration-policy), and [Capstone Pipeline](/docs/capstone-pipeline).
- Source verification: `docs/runbooks/release.md`, `scripts/deploy_release.py`, and `scripts/rollback_release.py`.
