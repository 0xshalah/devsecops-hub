# Privacy, Data Residency, and Subprocessor Register

This document defines where customer data is stored, which subprocessors process data on behalf of DevSecOps Hub, how cross-border transfers are controlled, and how PII is redacted across logs, evidence exports, and notifications.

## Data Residency

- **Managed SaaS default region**: `ap-southeast` (Southeast Asia, Singapore) via InsForge managed PostgreSQL and private object storage.
- **Self-hosted / Dedicated deployment**: Operators running `compose.prod.yml` pin all PostgreSQL data, encrypted backups, and local SARIF/SBOM storage strictly inside their own chosen region and VPC with zero outbound customer-data replication.
- **Region pinning**: Each workspace lives in a single primary PostgreSQL database; cross-region replication is disabled by default unless explicitly provisioned by the customer's infrastructure operator.

## Subprocessor Register

| Subprocessor | Purpose | Data Categories | Primary Region | Customer Opt-In / Optional |
|---|---|---|---|---|
| **InsForge** | Managed PostgreSQL, Auth (`auth.users`), Private Storage (`sarif-archives`), Realtime pub/sub | Account identity (email, UUID), workspace security posture, gzipped SARIF archives | `ap-southeast` | Required for managed SaaS; replaced by self-hosted PostgreSQL in on-prem deployments |
| **Vercel** (optional hosting) | Frontend Next.js edge/serverless delivery | Transient HTTP request metadata & HttpOnly session cookies | Global edge / operator-selected region | Optional (self-hostable via Docker Compose) |
| **GitHub / GitLab / Jenkins** (customer-configured) | Outbound CI scan triggers & inbound SARIF/webhook ingestion | Repository names, branch/commit SHA, build status | Customer's CI region | Optional (only when configured by workspace owner) |
| **Slack / Discord / WhatsApp** (customer-configured) | Outbound security alert notifications (PII-redacted summaries only) | Service name, gate verdict, KEV/critical counts | Vendor cloud region | Optional (only when configured by workspace owner) |
| **FIRST EPSS API** | Inbound read-only CVE exploit probability lookup | Public CVE IDs only (zero customer PII or code) | Global CDN | Outbound public threat-intel sync |
| **CISA KEV Catalog** | Inbound read-only Known Exploited Vulnerabilities feed | Public catalog download (zero customer data sent) | US public HTTPS feed | Outbound public threat-intel sync |

## Cross-Border Transfer Safeguards

- All external subprocessor connections use TLS 1.2+ with strict SSRF destination validation (`backend/app/core/ssrf.py`) and no redirect following.
- Connector API tokens and webhook secrets are encrypted at rest with tenant-bound AES-256-GCM (`backend/app/core/crypto.py`) and never sent to third-party threat-intel feeds.
- Outbound notifications and evidence exports are passed through centralized PII redaction (`backend/app/core/pii_redaction.py`) to strip emails, phone numbers, national IDs/SSNs, JWTs, and bearer tokens before leaving the application boundary.

## PII Redaction Controls

- **Structured access & application logs**: `JsonLogFormatter` (`backend/app/core/request_context.py`) applies `redact_pii` / `redact_value` to every emitted log message and structured metadata field.
- **Evidence exports (Markdown & PDF)**: `sanitize_text` (`backend/app/services/evidence_service.py`) scrubs emails, phone numbers, national IDs, and bearer secrets alongside CSV/Markdown formula neutralization.
- **Notifications (in-app, Slack, Discord, WhatsApp)**: Both `emit_workspace_notification` and outbound notifier formatters (`backend/app/notifiers/providers.py`) pass all titles and summaries through `redact_pii`.
- **Verification**: Enforced in CI by `backend/tests/test_pii_redaction.py`.
