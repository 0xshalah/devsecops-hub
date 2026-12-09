# DevSecOps Hub — Deployment Runbook (Local Demo vs VPS Production vs Vercel)

Concise operational guide separating **zero-setup local Docker evaluation (`docker-compose.yml`)** from **hardened VPS Production (`compose.prod.yml` + Caddy auto-HTTPS)** and **Vercel Production**.

---

## 0. Local All-in-One Docker Demo (`docker-compose.yml` — Localhost Only)

Use the root [`docker-compose.yml`](./docker-compose.yml) for local demos, capstone evaluations, and onboarding. It requires **only Docker Engine + Compose v2** (no `.env` file, no host Python/Node/Bun/Jenkins):

```bash
git clone https://github.com/0xshalah/devsecops-hub.git
cd devsecops-hub
docker compose up -d --build
```

Services started automatically:
- `db` (`postgres:16-alpine`, internal network only — port `5432` is **not** published on host)
- `migrate` (idempotent bootstrap + all `migrations/*.sql`, exits `0`)
- `backend` (`http://localhost:8000/api/v1/status`)
- `frontend` (`http://localhost:3000`, `/setup`, `/status`, bilingual `/docs`)
- `jenkins` (`http://localhost:8080`, JCasC pre-configured admin `admin` / `devsecops-local-demo`, no wizard, auto-seeded `devsecops-hub-ci` pipeline)

Optional profiles:
- `--profile observability`: Prometheus (`:9090`) + Grafana (`:3001`, auto-loads `ops/grafana/dashboard.json`)
- `--profile mcp`: Streamable HTTP MCP server (`:8001`)
- `--profile dast`: One-shot OWASP ZAP baseline against `http://frontend:3000/status`

> **Security boundary:** Never expose `docker-compose.yml` to the public internet. Its local demo defaults (`AUTH_MODE=native`, `STORAGE_PROVIDER=local`, `COOKIE_SECURE=false`, auto-seeded `Local Demo Jenkins`, localhost demo password, `/var/run/docker.sock` mounted into demo Jenkins) are isolated from `compose.prod.yml` and verified by `backend/tests/test_deploy_guardrails.py`. For immutable tagged staging drills without Jenkins, copy `.env.staging.example` to `.env.staging` and use `compose.staging.yml`.

### Host Prerequisites & Troubleshooting (Ubuntu / LAN HTTP / IPv4-Only)

- **Zero-InsForge default:** `docker-compose.yml` runs in `AUTH_MODE=native` with `STORAGE_PROVIDER=local`, so `/setup`, `/login`, `/dashboard/*`, SARIF archiving, and the auto-seeded `Local Demo Jenkins` connector work without any external InsForge cloud or local InsForge server. To connect an external InsForge instance, set `AUTH_MODE=insforge`, `NEXT_PUBLIC_INSFORGE_URL`, and `NEXT_PUBLIC_INSFORGE_ANON_KEY`.
- **LAN HTTP access (`http://<LAN-IP>:3000`):** `COOKIE_SECURE=false` is enabled on both `backend` and `frontend` in `docker-compose.yml` so browsers accept session cookies on non-localhost HTTP LAN IPs during evaluation. For encrypted LAN or internet deployments, serve behind HTTPS (Caddy or `mkcert`) with `COOKIE_SECURE=true`.
- **Minimum disk space:** Reserve at least **15 GB free disk space** before running the full all-in-one build (`db`, `backend`, `frontend`, `jenkins`, and BuildKit layers).
- **IPv4-only Linux hosts (`network is unreachable` on IPv6 AAAA records):** `backend/Dockerfile` and `ops/jenkins/Dockerfile` force IPv4 for `apt-get` and `jenkins-plugin-cli`. If `docker pull` itself still attempts unreachable IPv6 addresses on an Ubuntu host, add `precedence ::ffff:0:0/96  100` to `/etc/gai.conf`, set `{"ipv6": false}` in `/etc/docker/daemon.json`, and run `sudo systemctl restart docker`.

---

## 1. GitHub Repository Secrets & Variables

Configure these under **GitHub Repository -> Settings -> Secrets and variables -> Actions** so `.github/workflows/ci.yml` and `.github/workflows/devsecops-gate.yml` run cleanly:

| Type | Name | Required By | Purpose |
| --- | --- | --- | --- |
| **Variable** | `DEVSECOPS_HUB_URL` | `devsecops-gate.yml` | Base URL of your deployed control plane (e.g. `https://devsecops-hub-api.vercel.app` or `https://secops.example.com`) |
| **Secret** | `DEVSECOPS_INGEST_KEY` | `devsecops-gate.yml` | Scoped CI ingestion Bearer token or MCP token (`dsh_mcp_...`) |
| **Variable** | `DEVSECOPS_CI_CONNECTION_ID` | `devsecops-gate.yml` | Optional CI connector UUID for correlating scan runs |
| **Secret** | `DEVSECOPS_WEBHOOK_SECRET` | `devsecops-gate.yml` | Workspace HMAC-SHA256 signing secret for `X-DSH-Signature` anti-replay verification |
| **Secret** | `NEXT_PUBLIC_INSFORGE_URL` | `ci.yml` (optional live build) | Optional InsForge project base URL (`https://<your-insforge-project>.insforge.app`) |
| **Secret** | `NEXT_PUBLIC_INSFORGE_ANON_KEY` | `ci.yml` (optional live build) | InsForge public anon key |

> Note: `.github/workflows/ci.yml` runs `pytest -m security -v`, `pytest -v`, `oxlint`, and `tsc --noEmit` automatically with isolated in-memory test credentialsâ€”no production secrets are required for PR checks.

---

## 2. Configure GitHub OAuth / Enterprise OIDC SSO

1. **Create a GitHub OAuth App** (GitHub -> Settings -> Developer settings -> OAuth Apps -> New OAuth App):
   - **Homepage URL**: `https://<frontend-domain>.vercel.app` (or `https://secops.example.com`)
   - **Authorization callback URL**: `https://<your-insforge-project>.insforge.app/api/auth/oauth/github/callback`
2. **Register in InsForge Dashboard**:
   - Open **Authentication -> Providers -> GitHub**, paste the GitHub **Client ID** and **Client Secret**, and enable the provider.
   - Add `https://<frontend-domain>.vercel.app/auth/callback` (and your custom domain `/auth/callback` if any) to **Allowed Redirect URLs**.
3. **Enforce Invite-Only Policy**:
   - Keep `ALLOW_SELF_SIGNUP=false` for invite-only workspacesâ€”uninvited SSO logins are rejected with `403 Invite required for this workspace` and recorded as `oauth_login_denied` in `audit_logs`.

---

## Deploying on Vercel (Recommended Fast Path)

Use the **2 Vercel Projects from 1 GitHub Monorepo** pattern (most stable, independent cold starts, zero root `vercel.json` conflicts):

### Project 1 â€” Backend API (`devsecops-hub-api`)
- **Root Directory**: `backend`
- **Entrypoint**: `backend/api/index.py` + `backend/vercel.json` (`maxDuration: 60s`, daily Vercel Cron at `03:00 UTC` calling `GET /api/v1/cron/retention`)
- **Environment Variables (Production)**:

| Variable | Recommended Value / Example |
| --- | --- |
| `SERVERLESS_MODE` | `true` (enables SQLAlchemy `NullPool` for serverless/Fluid Compute) |
| `DB_POOLER_MODE` | `true` (disables prepared statement cache for PgBouncer) |
| `COOKIE_SECURE` | `true` |
| `VERCEL_SUPPORT_LARGE_REQUEST_BODY` | `1` (raises Vercel body limit for SARIF/SBOM uploads) |
| `MAX_SARIF_UPLOAD_BYTES` | `18874368` (18 MiB safe ceiling under Vercel payload cap) |
| `MAX_SBOM_UPLOAD_BYTES` | `18874368` (18 MiB safe ceiling under Vercel payload cap) |
| `ALLOWED_ORIGINS` | `https://<frontend-domain>.vercel.app` (comma-separate custom domains) |
| `ALLOW_SELF_SIGNUP` | `false` |
| `DATABASE_URL` | `postgresql+asyncpg://postgres:<password>@<host>:5432/postgres` |
| `DATABASE_SSL_MODE` | `require` |
| `INSFORGE_URL` | `https://<your-insforge-project>.insforge.app` (optional) |
| `INSFORGE_ANON_KEY` | `<your-insforge-anon-key>` |
| `INSFORGE_SERVICE_KEY` | `<your-insforge-service-role-key>` |
| `INSFORGE_JWT_SECRET` | `<your-insforge-jwt-secret>` (if HS256) |
| `INSFORGE_STORAGE_BUCKET` | `sarif-archives` |
| `JWT_SECRET` | `<random-32-byte-base64>` |
| `CREDENTIALS_ENCRYPTION_KEY` | `<random-32-byte-base64>` (AES-256-GCM master key for connectors/notifiers) |
| `API_TOKEN_HMAC_SECRET` | `<random-32-byte-base64>` (default HMAC webhook secret) |
| `CRON_SECRET` | `<random-32-byte-hex>` (Vercel automatically sends `Authorization: Bearer <CRON_SECRET>` to `/api/v1/cron/retention`) |

### Project 2 â€” Frontend Console (`devsecops-hub`)
- **Root Directory**: `frontend`
- **Framework Preset**: Next.js (`frontend/vercel.json` attaches HSTS, `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`; `output: 'standalone'` stays disabled on Vercel and enabled only when `DOCKER_BUILD=1`)
- **Environment Variables (Production)**:

| Variable | Recommended Value / Example |
| --- | --- |
| `BACKEND_INTERNAL_URL` | `https://<api-project>.vercel.app` |
| `NEXT_PUBLIC_INSFORGE_URL` | `https://<your-insforge-project>.insforge.app` (optional) |
| `NEXT_PUBLIC_INSFORGE_ANON_KEY` | `<your-insforge-anon-key>` |
| `NEXT_PUBLIC_ENABLE_GITHUB_SSO` | `true` |
| `NEXT_PUBLIC_OIDC_PROVIDER_ID` | *(optional Enterprise OIDC provider slug)* |
| `NEXT_PUBLIC_ALLOW_SELF_SIGNUP` | `false` |
| `NEXT_PUBLIC_SENTRY_DISABLED` | `1` |

> **Advanced Alternative â€” Vercel Services (Same-Origin):** If you consolidate both services under a single domain using Vercel Services / rewrites routing `/api/v1/*` to FastAPI, set `BACKEND_INTERNAL_URL=/` on the frontend project; the BFF proxy (`/api/backend/[...path]`) and `/auth/callback` resolve relative origins automatically.

### All-in-Vercel vs. VPS Docker (`compose.prod.yml`) â€” Architecture Guidance
- **Use All-in-Vercel** for fastest zero-ops SaaS/cloud teams using GitHub Actions, public/cloud GitLab, InsForge Managed Postgres, and SARIF/SBOM payloads under 18 MiB.
- **Move `backend` + `mcp` to VPS Docker (`compose.prod.yml`)** (while optionally keeping `frontend` on Vercel) when you need: (1) private LAN/VPN connectivity to self-hosted Jenkins, (2) SARIF/SBOM uploads larger than 20 MiB, or (3) a long-lived Streamable-HTTP MCP server (`:8001`) for internal AI coding agents.

---

## 3. Docker Compose Production Deploy (Self-Hosted / VPS)

### Prerequisites
- Docker Engine 24+ with Docker Compose v2
- DNS `A`/`AAAA` record pointing `secops.example.com` to your server (`80/tcp` and `443/tcp` open)

### Prepare Configuration
```bash
cp .env.prod.example .env.prod
cp Caddyfile.example Caddyfile
# Edit .env.prod with real credentials & domain, and set your domain in Caddyfile
chmod 600 .env.prod
```

### Launch Core Stack (Caddy + Frontend + Backend)
```bash
docker compose --env-file .env.prod -f compose.prod.yml up -d --build
```

### Launch with Optional Streamable-HTTP MCP Server
```bash
docker compose --env-file .env.prod -f compose.prod.yml --profile mcp up -d --build
```

> **Network Isolation:** Only `caddy` binds host ports `80/443`. `backend` (`:8000`), `frontend` (`:3000`), and `mcp` (`:8001`) run as non-root users on the internal `devsecops_internal` bridge with `no-new-privileges:true` and read-only root filesystems.

---

## 4. Post-Deploy Verification

1. **Health Checks:**
   ```bash
   curl -fsS https://<frontend-domain>/api/health
   curl -fsS https://<api-domain>/api/v1/health/ready
   ```
2. **End-to-End Smoke Test (SARIF -> RBVM -> Policy Gate -> SBOM -> Evidence Export):**
   ```bash
   DEVSECOPS_HUB_URL=https://<api-domain> python3 scripts/smoke_test_e2e.py
   ```
3. **Verify Security Headers:**
   ```bash
   curl -sI https://<frontend-domain> | grep -iE 'strict-transport-security|x-content-type-options|referrer-policy|x-frame-options'
   ```
