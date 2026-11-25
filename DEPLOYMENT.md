# DevSecOps Hub â€” v1.0 Production Deployment Runbook

Concise operational checklist for deploying `devsecops-hub` behind automatic HTTPS (Caddy), wiring GitHub/OIDC SSO, and enabling fail-closed CI/CD security gates.

---

## 1. GitHub Repository Secrets & Variables

Configure these under **GitHub Repository -> Settings -> Secrets and variables -> Actions** so `.github/workflows/ci.yml` and `.github/workflows/devsecops-gate.yml` run cleanly:

| Type | Name | Required By | Purpose |
| --- | --- | --- | --- |
| **Variable** | `DEVSECOPS_HUB_URL` | `devsecops-gate.yml` | Base URL of your deployed control plane (e.g. `https://secops.example.com`) |
| **Secret** | `DEVSECOPS_HUB_TOKEN` | `devsecops-gate.yml` | Scoped CI ingestion Bearer token or MCP token (`dsh_mcp_...`) |
| **Secret** | `DEVSECOPS_WEBHOOK_SECRET` | `devsecops-gate.yml` | Workspace HMAC-SHA256 signing secret for `X-DSH-Signature` anti-replay verification |
| **Secret** | `NEXT_PUBLIC_INSFORGE_URL` | `ci.yml` (optional live build) | InsForge project base URL |
| **Secret** | `NEXT_PUBLIC_INSFORGE_ANON_KEY` | `ci.yml` (optional live build) | InsForge public anon key |

> Note: `.github/workflows/ci.yml` runs `pytest -m security -v`, `pytest -v`, `oxlint`, and `tsc --noEmit` automatically with isolated in-memory test credentialsâ€”no production secrets are required for PR checks.

---

## 2. Configure GitHub OAuth / Enterprise OIDC SSO

1. **Create a GitHub OAuth App** (GitHub -> Settings -> Developer settings -> OAuth Apps -> New OAuth App):
   - **Homepage URL**: `https://secops.example.com`
   - **Authorization callback URL**: `https://<your-project>.us-west.insforge.app/api/auth/oauth/github/callback`
2. **Register in InsForge Dashboard**:
   - Open **Authentication -> Providers -> GitHub**, paste the GitHub **Client ID** and **Client Secret**, and enable the provider.
   - Add `https://secops.example.com/auth/callback` to **Allowed Redirect URLs**.
3. **Enable in `.env.prod`**:
   - Set `NEXT_PUBLIC_ENABLE_GITHUB_SSO=true` (and optionally `NEXT_PUBLIC_OIDC_PROVIDER_ID=<provider-slug>` for Enterprise OIDC).
   - Keep `ALLOW_SELF_SIGNUP=false` for invite-only workspacesâ€”uninvited SSO logins are rejected with `403 Invite required for this workspace` and logged as `oauth_login_denied` in `audit_logs`.

---

## 3. Production Deploy (1-Command Docker Compose)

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

1. **Container & Health Checks:**
   ```bash
   docker compose -f compose.prod.yml ps
   curl -fsS [https://secops.example.com/api/v1/health/ready](https://secops.example.com/api/v1/health/ready)
   ```
2. **End-to-End Smoke Test (SARIF -> RBVM -> Policy Gate -> SBOM -> Evidence Export):**
   ```bash
   DEVSECOPS_HUB_URL=[https://secops.example.com](https://secops.example.com) python3 scripts/smoke_test_e2e.py
   ```
3. **Verify Security Headers:**
   ```bash
   curl -sI [https://secops.example.com](https://secops.example.com) | grep -iE 'strict-transport-security|x-content-type-options|referrer-policy|x-frame-options'
   ```
