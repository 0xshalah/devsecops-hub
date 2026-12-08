# Phase E0 Design Note — Zero-Setup All-in-One Docker Deployment

**Baseline Commit:** `f98c74031782d380fad2285345ed0dc872288f48` (`main`)
**Captured At:** 2026-12-08

## 1. Baseline Failure Audit (`before/compose-no-env.txt`)

Running `docker compose config` against the pre-change `docker-compose.yml` on a clean checkout with no `.env` fails immediately:

- **Exit code:** `1` (`env file ...\.env not found`)
- **Missing database migrations:** `docker-compose.yml` starts Postgres 16 with no `migrate` service, leaving tables uninitialized.
- **Outdated frontend wiring:** uses legacy `NEXT_PUBLIC_API_URL` instead of `FASTAPI_BACKEND_URL=http://backend:8000`.
- **Exposed database port:** publishes `5432:5432` directly on the host.
- **Zero Jenkins containerization:** Jenkins is installed manually on the host with manual wizard, manual plugins, manual job creation, and Windows-only `PATH_EXTRA` / `npipe:////./pipe/kiri` assumptions in `Jenkinsfile`.

## 2. Target Port Allocation & Network Plan

| Service | Container Port | Host Port | Network / Exposure |
|---|---:|---|---|
| `db` (`postgres:16-alpine`) | `5432` | **Not published** | Internal Compose bridge only; named volume `pgdata` |
| `migrate` (`postgres:16-alpine`) | N/A | N/A | One-shot init: `staging_bootstrap.sql` + idempotent `migrations/*.sql` ledger |
| `backend` (FastAPI) | `8000` | `${BACKEND_PORT:-8000}:8000` | Localhost API + `/api/v1/status`, `/health`, `/metrics` |
| `frontend` (Next.js 16) | `3000` | `${FRONTEND_PORT:-3000}:3000` | Localhost UI, `/setup`, `/status`, `/docs` (EN + ID) |
| `jenkins` (Custom LTS + JCasC) | `8080` | `${JENKINS_PORT:-8080}:8080` | Pre-configured admin, zero wizard, auto-seeded `devsecops-hub-ci` job |
| `prometheus` (`--profile observability`) | `9090` | `${PROMETHEUS_PORT:-9090}:9090` | Optional profile scraping `backend:8000/metrics` |
| `grafana` (`--profile observability`) | `3000` | `${GRAFANA_PORT:-3001}:3000` | Optional profile auto-provisioning `ops/grafana/dashboard.json` |
| `mcp` (`--profile mcp`) | `8001` | `${MCP_PORT:-8001}:8001` | Optional Streamable HTTP MCP server targeting `http://backend:8000` |
| `zap` (`--profile dast`) | N/A | N/A | Optional one-shot OWASP ZAP baseline against `http://frontend:3000/status` |

> Note: On this Windows development host, the pre-existing host Jenkins service occupies port `8080`. The Compose file defaults to `8080` so any clean reviewer host gets `http://localhost:8080` automatically, while `JENKINS_PORT` can override the host port when testing alongside an existing host Jenkins.

## 3. Docker-out-of-Docker (DooD) Strategy

- Probe result on host Docker engine (`ServerVersion=27.5.1 OSType=linux`):
  `stat -c "%u:%g %a" /var/run/docker.sock` -> `0:0 600`.
- Because the mounted socket is `0:0 600` on this host engine (group bits are `0`), non-root `group_add` alone cannot open it here. The demo `docker-compose.yml` therefore supports `user: "${JENKINS_USER:-0:0}"` and `group_add: ["${DOCKER_GID:-0}"]`, keeping non-root opt-in for Linux hosts with `660` Docker sockets while remaining 100% localhost demo-only.
- **Production guardrail:** `compose.prod.yml` NEVER mounts `/var/run/docker.sock` and NEVER includes Jenkins or demo defaults (verified by an automated pytest test).
- **Volume-safe sibling containers (Semgrep & Trivy):** Inside containerized Jenkins, `$WORKSPACE` lives on the named volume `jenkins_home` (`/var/jenkins_home`). Sibling scanner containers (`semgrep/semgrep:latest`, `aquasec/trivy:0.58.1`) will mount `--volumes-from "${HOSTNAME}"` with `-w "${WORKSPACE}"` (or shared `jenkins_home` mount) so the Docker daemon resolves the exact workspace without needing host-side absolute path translation.
