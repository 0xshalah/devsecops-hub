# Release runbook

The Jenkins job builds and tests; it does not deploy. Deployment remains an explicit operator step so
a green test run cannot silently ship.

## Preconditions

- `.env.prod` exists and is not in git.
- `METRICS_TOKEN`, `CRON_SECRET`, `INSFORGE_JWT_SECRET`, and encryption keys come from the secret
  manager, not chat.
- A fresh backup exists (`scripts/backup_postgres.sh` or the `backup` sidecar).
- Migration dry-run passed (`scripts/migration_dry_run.sh`).

## Deploy

```bash
docker compose -f compose.prod.yml build
docker compose -f compose.prod.yml up -d
bash scripts/smoke_test.sh http://127.0.0.1:8000
```

Smoke must pass before the release is called complete. Record the commit SHA and the smoke result in
the deploy log.

## Rollback

There is no immutable image registry yet, so rollback is a code rollback plus rebuild:

```bash
git revert --no-edit <bad-sha>
docker compose -f compose.prod.yml build
docker compose -f compose.prod.yml up -d
bash scripts/smoke_test.sh http://127.0.0.1:8000
```

Target: under 10 minutes on the same host. If a migration is not backward compatible, restore the
pre-deploy backup first, then roll back the code. A migration must follow expand/contract:
add columns/tables, deploy code that tolerates both shapes, then remove old columns in a later
release.

## Feature flags

There is no runtime flag service. The safe switch today is an environment variable plus restart
(`MCP_ENABLED`, `MAINTENANCE_MODE`). Do not add a flag that only hides UI while the API stays open.

## What is not implemented

- Immutable image digest/signature/provenance.
- Canary or blue-green traffic splitting.
- Automatic changelog generation.
- A one-command rollback with a previously published image.

These are open Wave 3 items, not claims.
