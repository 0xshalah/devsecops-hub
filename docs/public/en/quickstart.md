---
title: Quickstart
shortTitle: Quickstart
summary: Run DevSecOps Hub locally or in container staging with PostgreSQL 16, verified migrations, smoke checks, and first SARIF ingestion.
status: implemented
owner: Platform Engineering Team
audience: Developers, platform engineers, capstone evaluators
lastVerifiedCommit: 510f572
---

## Purpose and Audience {#purpose}

This guide brings up a complete DevSecOps Hub stack (PostgreSQL 16, database migrations, FastAPI backend, and Next.js 16 frontend) and verifies it with the same fail-closed smoke checks used in staging.

> [!NOTE]
> Use `compose.staging.yml` for local container staging. Do not use `compose.prod.yml` locally unless you have configured `.env.prod` and a TLS-enabled `Caddyfile`.

## Prerequisites {#prerequisites}

- Docker Engine with Compose v2 (`docker compose version`)
- Python 3.12+ (for local backend development and tests)
- Bun 1.4+ and Node 22+ (for frontend build and audits)
- A local `.env.staging` file (gitignored; never commit `.env.*` files)

## Step-by-Step Local Staging Startup {#startup-steps}

1. Build immutable tagged images from your current commit:

```bash title="Build tagged backend and frontend container images"
export IMAGE_TAG=$(git rev-parse --short HEAD)
docker build -t "devsecops-hub-backend:${IMAGE_TAG}" backend
docker build -t "devsecops-hub-frontend:${IMAGE_TAG}" frontend
```

2. Start PostgreSQL 16, run migrations, and bring up backend (`:8010`) and frontend (`:3010`):

```bash title="Start local staging stack and run smoke checks"
docker compose -f compose.staging.yml up -d --wait
docker compose -f compose.staging.yml ps
FRONTEND_URL=http://127.0.0.1:3010 bash scripts/smoke_test.sh http://127.0.0.1:8010
```

3. For iterative local development without rebuilding containers:

```bash title="Run backend tests and frontend dev server"
cd backend && python -m pytest -q
cd ../frontend && bun install --frozen-lockfile && bun run dev
```

## Expected Output {#expected-output}

The smoke check verifies liveness, readiness, status, metrics, and frontend reachability:

```text title="Passing staging smoke output"
smoke_ok base=http://127.0.0.1:8010 frontend=http://127.0.0.1:3010
```

Open `http://127.0.0.1:3010/setup` on a fresh database to create the initial Owner account, then navigate to `/dashboard/overview` or `/docs`.

## Failure Modes and Recovery {#failure-modes}

| Failure | Cause | Fix |
| --- | --- | --- |
| `migrate` container exits non-zero | Unapplied or mismatched SQL checksum | Run `python scripts/migration_checksums.py --verify` and inspect `docker compose -f compose.staging.yml logs migrate`. |
| Port `8010` or `3010` already allocated | Another local server is bound to the port | Stop the conflicting service or inspect listening sockets before re-running `compose up`. |
| `bun run build` fails on missing public env vars | Missing `.env.local` in `frontend/` | Set `NEXT_PUBLIC_APP_URL` and `BACKEND_INTERNAL_URL` in `frontend/.env.local` (never commit it). |

## Security, Tenant Notes, and Related Links {#security-and-links}

- Self-registration is disabled by default (`NEXT_PUBLIC_ALLOW_SELF_SIGNUP=false`); initial onboarding uses `/setup` once, followed by Owner invitations or SCIM provisioning.
- Rotate all placeholder secrets before exposing any instance beyond localhost.
- Next steps: [Connect Coding Agent](/docs/connect-coding-agent), [CI/CD Policy Gate](/docs/ci-policy-gate), and [Release Runbook](/docs/runbooks-release).
- Source verification: `compose.staging.yml` and `docs/runbooks/release.md`.
