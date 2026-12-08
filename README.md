# devsecops-hub

Automated DevSecOps Control Plane, Two-Way CI Orchestrator, and AI-Ready Security Dashboard (Personal-First -> SaaS-Ready).

## Quickstart (Zero-Setup Docker Demo)

Run the full control plane (PostgreSQL 16 + automatic migrations + FastAPI backend + Next.js 16 frontend + pre-configured Jenkins with auto-seeded `devsecops-hub-ci` pipeline) from a clean clone with **no `.env` file and no host Python/Node/Bun/Jenkins installation**:

```bash
git clone https://github.com/0xshalah/devsecops-hub.git
cd devsecops-hub
docker compose up -d --build
```

Once healthy:

- **Frontend (`/setup`, `/status`, bilingual `/docs` EN/ID):** `http://localhost:3000`
- **Backend API (`/api/v1/status`, `/health`, `/metrics`):** `http://localhost:8000/api/v1/status`
- **Jenkins (no wizard, job `devsecops-hub-ci` pre-registered):** `http://localhost:8080`
  - Localhost demo login: `admin` / `devsecops-local-demo` (override via `JENKINS_ADMIN_PASSWORD`; **never use in production**)
- **Optional profiles:**
  - `docker compose --profile observability up -d` (Prometheus `:9090` + Grafana `:3001` with `ops/grafana/dashboard.json`)
  - `docker compose --profile mcp up -d --build` (Streamable HTTP MCP `:8001`)
  - `docker compose --profile dast run --rm zap` (one-shot OWASP ZAP baseline against `http://frontend:3000/status`)
- **Reset database & volumes:** `docker compose down -v && docker compose up -d --build`

> **Production separation:** `docker-compose.yml` is strictly for localhost demos/evaluation (mounts `/var/run/docker.sock` into the demo Jenkins service only). Production deployments must use [`compose.prod.yml`](./compose.prod.yml) (no Jenkins, no Docker socket, read-only containers, TLS Caddy); see [`DEPLOYMENT.md`](./DEPLOYMENT.md).

## Core Pillars
1. **Control Plane Dashboard**: Pipeline runs, unified security findings, triage workflow, Policy-as-Code gates, CycloneDX SBOM explorer, Cosign digest verification, and automated evidence report export.
2. **Two-Way CI Connectors**: Trigger pipelines and observe live stage progress/artifacts across Jenkins, GitHub Actions, and GitLab CI without executing untrusted builds on the control plane.
3. **Thin-Wrapper MCP Server**: Allow AI coding agents (Claude Code, Cursor, CLI) to inspect findings, search SBOMs, and trigger scan-only runs under strict RBAC, scoped tokens, and human-in-the-loop guardrails.

## Stack
- **Frontend**: Next.js 16 (TypeScript) + Tailwind CSS v4 + shadcn/ui + TanStack (Table/Query/Form)
- **Backend**: FastAPI (Python)
- **Database**: PostgreSQL
- **AI Interface**: Model Context Protocol (Streamable HTTP + stdio)

## OWASP ASVS v5.0 Security Regression Suite

Automated, 100% offline and deterministic security regression tests live in [`backend/tests/test_security_asvs.py`](./backend/tests/test_security_asvs.py) (registered under the `security` pytest marker in [`backend/pytest.ini`](./backend/pytest.ini)):

- **Auth, JWT & CORS (`TestASVSAuthJWTAndCORS`)** â€” Rejects missing, 1-byte tampered, `alg: none`, expired, and invalid-`sub` JWTs with sanitized `401` responses; enforces strict CORS without untrusted reflection or `*` with credentials.
- **RBAC, SoD & Mass Assignment (`TestASVSRBACAndSoD`)** â€” Blocks Developer HTTP bypasses, enforces Segregation of Duties on finding triage (`false_positive`/`risk_accepted` + `max_risk_acceptance_days` cap), atomic settings split-guard, strict Auditor read-only across all mutations, and Last-Owner protection.
- **Anti-IDOR & Tenant Isolation (`TestASVSAntiIDORAndTenantIsolation`)** â€” Enforces `404` (never `403`) across cross-tenant findings, connectors, scan runs, SARIF archives, policies, and memberships, plus header-spoofing and list isolation.
- **SSRF Guard & Redirects (`TestASVSSSRFGuardAndRedirects`)** â€” Blocks cloud metadata, RFC1918/loopback, decimal/hex/octal obfuscated IPs, DNS rebinding, non-HTTPS schemes, and `3xx` redirects.
- **Storage Traversal & Safe Downloads (`TestASVSStorageTraversalAndDownload`)** â€” Rejects traversal `scanner_name` (`422`), enforces `max_sarif_upload_bytes` (`413`), verifies `Content-Disposition: attachment` + `X-Content-Type-Options: nosniff` + `sarif_downloaded` audit trail.
- **Crypto, Masking & Webhook Anti-Replay (`TestASVSCryptoMaskingAndWebhookReplay`)** â€” Validates AES-256-GCM AAD tenant binding, nonce uniqueness, tamper rejection, response secret masking, and CI webhook HMAC signature, 5-minute skew, and delivery-ID replay (`409`).
- **Static RLS & Realtime SQL Guard (`TestASVSStaticRLSMigrationGuard`)** â€” Verifies `ENABLE ROW LEVEL SECURITY` on all tenant tables, read-only `SELECT`-only policy on `realtime.messages`, and absence of permissive `USING (true)` policies.

```bash
# Run only the OWASP ASVS v5.0 CI/CD security gate
cd backend && pytest -m security -v

# Run the full backend test suite
cd backend && pytest -v
```

## Trigger a CI build from the dashboard

The hub is not only a receiver. If you register a Jenkins connector, the CI Connectors page can queue
a build directly, so the whole loop is visible in one place:

1. Settings -> *Private connector allowlist*: add the Jenkins host (`127.0.0.1` for a laptop Jenkins).
2. CI Connectors -> add a connector with provider `jenkins`, base URL (`http://127.0.0.1:8080`), and the
   API token stored as `username:apiToken` (AES-256-GCM at rest, never returned by the API).
3. Optional: set the default job name on the connector (folder jobs such as `folder/job` are allowed).
4. Press **Run build**. The hub calls `POST /job/<job>/build` (falling back to `buildWithParameters` for
   parameterized jobs), with the CSRF crumb of the same session, and records `connector.build_triggered`
   in the audit log. The pipeline then reports back through `scripts/ci/push-sca.mjs`.

Permissions: `connectors:operate` (owner/appsec). Developers and auditors get 403, and a request for a
connector outside your workspace returns 404, not 403.

Notes: plain `http://` is only accepted for hosts in the workspace allowlist; everything else must be
HTTPS. A public deployment (Vercel) cannot reach a Jenkins on your laptop, so the button needs a tunnel
or a publicly reachable controller.

See `docs/demo-simular-box.md` for a verified cross-machine run: the hub triggers a Jenkins in a
remote VM over an SSH tunnel, and the build pushes its SARIF back, where the hub decides the gate.

## Working with large result sets

Every list is server-driven: paging with a real total, sorting by risk signals, filters that survive
in the URL (findings) or the filter bar (scan runs, audit trail), a CSV export that reuses the exact
same filter builder, and saved views stored per workspace and user. Small lists (services, policies,
connectors, MCP tokens) have an inline search.

## Documentation
- Full architecture, PostgreSQL schema, connector interfaces, MCP specifications, and 4-phase roadmap: [`PRD.md`](./PRD.md)
