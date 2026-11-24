# devsecops-hub

Automated DevSecOps Control Plane, Two-Way CI Orchestrator, and AI-Ready Security Dashboard (Personal-First -> SaaS-Ready).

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

## Documentation
- Full architecture, PostgreSQL schema, connector interfaces, MCP specifications, and 4-phase roadmap: [`PRD.md`](./PRD.md)
