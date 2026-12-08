# Release runbook

The Jenkins job builds and tests; it does not deploy. Deployment remains an explicit operator step so
a green test run cannot silently ship.

## Preconditions

- `.env.prod` exists and is not in git.
- `METRICS_TOKEN`, `CRON_SECRET`, `INSFORGE_JWT_SECRET`, and encryption keys come from the secret
  manager, not chat.
- A fresh backup exists (`scripts/backup_postgres.sh` or the `backup` sidecar).
- Migration dry-run passed (`scripts/migration_dry_run.sh`).

## Deploy & promote

```bash
# 1. Build immutable manifest + CycloneDX 1.5 SBOM + Ed25519 provenance
bash scripts/build_release_artifact.sh artifacts/release

# 2. Deploy to staging (runs migration gate + fail-closed smoke test)
bash scripts/deploy_release.sh --env staging --target-url http://127.0.0.1:8000

# 3. Promote verified staging SHA to production
bash scripts/deploy_release.sh --env production --action promote --target-url http://127.0.0.1:8000
```

Every deploy, promote, and rollback is recorded via `POST /api/v1/platform/deployments` (and `POST /api/v1/platform/deployments/rollback`) with `actor`, `git_sha`, `environment`, `smoke_passed`, and measured `duration_seconds`.

## Local container staging deploy & rollback (`compose.staging.yml`)

Do not use `compose.prod.yml` for local staging (it requires `.env.prod` and `Caddyfile`). Use `compose.staging.yml` with a local-only `.env.staging` (ignored by `.gitignore`):

```bash
export IMAGE_TAG=$(git rev-parse --short HEAD)
docker build -t "devsecops-hub-backend:${IMAGE_TAG}" backend
docker build -t "devsecops-hub-frontend:${IMAGE_TAG}" frontend
docker compose -f compose.staging.yml up -d --wait
docker compose -f compose.staging.yml ps
FRONTEND_URL=http://127.0.0.1:3010 bash scripts/smoke_test.sh http://127.0.0.1:8010
curl -fsS http://127.0.0.1:3010/status >/dev/null
```

To roll back to a previous known-good container image tag (real image switch, not a JSON pointer):

```bash
export IMAGE_TAG=<previous_short_sha>
docker compose -f compose.staging.yml up -d --wait
FRONTEND_URL=http://127.0.0.1:3010 bash scripts/smoke_test.sh http://127.0.0.1:8010
```

## One-command rollback

```bash
bash scripts/rollback_release.sh --env staging --target-url http://127.0.0.1:8000
```

Target: under 10 minutes on the same host (measured `< 2s` locally). If a migration is not backward compatible, restore the pre-deploy backup first, then roll back the code. A migration must follow expand/contract: add columns/tables, deploy code that tolerates both shapes, then remove old columns in a later release.

## What is not implemented / BLOCKED

- External OCI container registry push with keyless Sigstore/Cosign OIDC (BLOCKED: no external registry/OIDC credentials).
- Multi-host blue-green load balancer switching (single-host environment).
