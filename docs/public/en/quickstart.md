---
title: Quickstart
shortTitle: Quickstart
summary: Launch the complete stack (Postgres 16, migrations, backend, frontend, and pre-configured Jenkins) in one Docker Compose command.
status: implemented
owner: Platform Engineering Team
audience: Developers, platform engineers, capstone evaluators
lastVerifiedCommit: 66c1efa
---

## Purpose and Audience {#purpose}

This guide brings up the full DevSecOps Hub stack (PostgreSQL 16, automatic SQL migrations, FastAPI backend, Next.js 16 frontend, and pre-configured Jenkins with `devsecops-hub-ci` already registered) from a clean clone using a single Docker Compose command.

> [!NOTE]
> `docker-compose.yml` is for localhost evaluation and demos (no `.env` required). For immutable tagged staging drills use `compose.staging.yml` (`.env.staging.example`), and for hardened internet-facing deployments use `compose.prod.yml` with `.env.prod` and a TLS `Caddyfile`.

## Prerequisites {#prerequisites}

- Docker Engine with Compose v2 (`docker compose version`) — no host Python, Node, Bun, or Jenkins installation is required for the all-in-one Docker path.
- Optional for local non-container development: Python 3.12+ and Bun 1.4+.

## Step-by-Step Zero-Setup Startup {#startup-steps}

1. Clone and launch the complete stack with zero manual `.env` editing:

```bash title="One-command clean-clone startup (App + DB + Migrations + Jenkins)"
git clone https://github.com/0xshalah/devsecops-hub.git
cd devsecops-hub
docker compose up -d --build
docker compose ps
```

2. Verify backend, frontend, bilingual `/docs`, and auto-seeded Jenkins job:

```bash title="Verify health endpoints and auto-seeded Jenkins pipeline"
curl -fsS http://127.0.0.1:8000/api/v1/status
curl -fsS http://127.0.0.1:3000/status
curl -fsS http://127.0.0.1:3000/docs >/dev/null
curl -fsS -u admin:devsecops-local-demo http://127.0.0.1:8080/job/devsecops-hub-ci/api/json >/dev/null
```

3. Optional profiles (observability, MCP, DAST) or clean database reset:

```bash title="Enable optional observability/MCP profiles or reset volumes cleanly"
docker compose --profile observability --profile mcp up -d --build
docker compose down -v && docker compose up -d --build
```

## Expected Output {#expected-output}

`docker compose ps` reports healthy `db` (internal only, port `5432` not published), completed `migrate` (`0`), healthy `backend` (`:8000`), healthy `frontend` (`:3000`), and healthy `jenkins` (`:8080`):

```text title="Healthy all-in-one core services"
backend    Up (healthy)   0.0.0.0:8000->8000/tcp
db         Up (healthy)
frontend   Up (healthy)   0.0.0.0:3000->3000/tcp
jenkins    Up (healthy)   0.0.0.0:8080->8080/tcp
```

Open `http://localhost:3000/setup` on a fresh database to create the initial Owner account, browse `http://localhost:3000/docs`, or sign in to Jenkins at `http://localhost:8080` (`admin` / `devsecops-local-demo`) and run `devsecops-hub-ci`.

## Failure Modes and Recovery {#failure-modes}

| Failure | Cause | Fix |
| --- | --- | --- |
| Port `8080`, `8000`, or `3000` already in use on host | Another local server or host Jenkins occupies the port | Override via `JENKINS_PORT=8081 docker compose up -d --build` (or stop the conflicting process). |
| `migrate` container exits non-zero | Corrupted or interrupted SQL migration | Run `docker compose logs migrate`; for a clean demo reset run `docker compose down -v && docker compose up -d --build`. |
| Linux host blocks Docker socket inside non-root Jenkins | `/var/run/docker.sock` group mismatch | Pass `JENKINS_USER=1000:1000 DOCKER_GID=$(stat -c '%g' /var/run/docker.sock)` or keep the localhost demo default (`0:0`). |

## Security, Tenant Notes, and Related Links {#security-and-links}

- PostgreSQL is never exposed on a host port in `docker-compose.yml`; only internal Compose services reach `db:5432`.
- Demo defaults (`COOKIE_SECURE=false`, localhost Jenkins password, and `/var/run/docker.sock` in demo Jenkins) never appear in `compose.prod.yml` (verified in CI by `backend/tests/test_deploy_guardrails.py`).
- Next steps: [Connect Coding Agent](/docs/connect-coding-agent), [CI/CD Policy Gate](/docs/ci-policy-gate), and [Release Runbook](/docs/runbooks-release).
- Source verification: `docker-compose.yml`, `compose.staging.yml`, and `docs/runbooks/release.md`.
