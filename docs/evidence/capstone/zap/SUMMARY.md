# OWASP ZAP Baseline DAST Summary

- **Scanner**: OWASP ZAP `2.17.1` (`ghcr.io/zaproxy/zaproxy:stable`, `zap-baseline.py`)
- **Scan Date (UTC)**: `Tue, 8 Dec 2026 12:19:55`
- **Target**: `http://host.docker.internal:3010` (live local staging container `devsecops-hub-frontend:c99a745` backed by `devsecops-hub-backend:c99a745` + Postgres 16)
- **Artifacts**:
  - HTML Report: [`zap-baseline.html`](./zap-baseline.html) (99,959 bytes)
  - JSON Report: [`zap-baseline.json`](./zap-baseline.json) (37,204 bytes)
  - Automation Config: [`zap.yaml`](./zap.yaml)
  - Screenshot: [`zap-report.png`](./zap-report.png)

## Severity Summary

| Risk Level | Count | Policy Disposition |
|---|---:|---|
| **High** | **0** | Pass (0 High findings) |
| **Medium** | **2** | Tracked for response-header hardening (see table below) |
| **Low** | **7** | Informational / defense-in-depth hardening backlog |
| **Informational** | **5** | Baseline observation only |

## Alert Breakdown

| Risk (Confidence) | Alert | Instances | Assessment / Remediation Plan |
|---|---|---:|---|
| Medium (High) | Content Security Policy (CSP) Header Not Set | 5 | Staging runs direct Next.js container without Caddy reverse proxy (`Caddyfile.example` sets production headers). Add CSP header in Next.js `headers()` config for defense-in-depth outside Caddy. |
| Medium (Medium) | Missing Anti-clickjacking Header | 5 | Same as above: add `X-Frame-Options: DENY` and `frame-ancestors 'none'` in Next.js response headers in addition to reverse proxy. |
| Low (Medium) | Cross-Origin-Embedder-Policy Header Missing or Invalid | 2 | Low-risk isolation header; evaluate COEP alongside font/asset loading before enforcing. |
| Low (Medium) | Cross-Origin-Opener-Policy Header Missing or Invalid | 2 | Add `Cross-Origin-Opener-Policy: same-origin` in Next.js response headers. |
| Low (Medium) | Cross-Origin-Resource-Policy Header Missing or Invalid | 3 | Add `Cross-Origin-Resource-Policy: same-origin` for internal assets. |
| Low (Medium) | Permissions Policy Header Not Set | 5 | Add restrictive `Permissions-Policy` (`camera=(), microphone=(), geolocation=()`) header. |
| Low (Medium) | Server Leaks Information via `X-Powered-By` HTTP Response Header | 5 | Disable via `poweredByHeader: false` in `frontend/next.config.ts`. |
| Low (Low) | Timestamp Disclosure - Unix | 2 | Benign timestamps in Next.js/API metadata; no sensitive disclosure. |
| Low (Medium) | X-Content-Type-Options Header Missing | 5 | Add `X-Content-Type-Options: nosniff` globally on frontend responses (already enforced on SARIF downloads). |
| Informational (Medium) | Content-Type Header Missing | 3 | Redirect / empty responses; no security impact. |
| Informational (Medium) | Modern Web Application | 1 | Expected for Next.js 16 App Router. |
| Informational (Medium) | Non-Storable Content | 5 | Expected for dynamic `force-dynamic` `/status` and API routes (`no-store`). |
| Informational (Medium) | Storable and Cacheable Content | 1 | Expected for static hashed JS/CSS chunks. |
| Informational (Medium) | Storable but Non-Cacheable Content | 1 | Expected for revalidated static assets. |

## Policy Note

Baseline ZAP runs passively against the unauthenticated live staging routes (`/status`, `/`). Zero **High** findings were detected. Full authenticated active DAST / external third-party penetration testing remains outside local baseline scope and is documented honestly as not performed in this single-host environment.
