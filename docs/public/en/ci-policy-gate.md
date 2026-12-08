---
title: CI/CD Policy Gate (Jenkins, GitHub Actions & GitLab CI)
shortTitle: CI/CD Policy Gate
summary: Enforce fail-closed CI release gates with HMAC-SHA256 anti-replay signing and canonical service_name SARIF ingestion.
status: implemented
owner: AppSec & Release Engineering
audience: DevOps engineers, CI maintainers, AppSec engineers
lastVerifiedCommit: 877996c
---

## Purpose and Audience {#purpose}

Connect Jenkins, GitHub Actions, or GitLab CI pipelines to DevSecOps Hub so every build uploads SARIF 2.1.0 findings and fails closed whenever a workspace policy gate evaluates to `FAIL` or the control plane is unreachable.

## Prerequisites {#prerequisites}

- A workspace CI/MCP token with `mcp:trigger` (`SCANS_TRIGGER`) stored as a CI secret (`DEVSECOPS_INGEST_KEY`).
- A workspace webhook signing secret configured in `/dashboard/settings` and stored as a CI secret (`DEVSECOPS_WEBHOOK_SECRET`).
- `DEVSECOPS_HUB_URL` pointing to your control plane base URL.
- A generated SARIF 2.1.0 report (for example `semgrep.sarif`, `trivy.sarif`, `sca-python.sarif`, or `sca-node.sarif`).

## HMAC-SHA256 Anti-Replay Header Contract {#hmac-contract}

All CI ingestion endpoints support HMAC-SHA256 signing with a 300-second timestamp skew window and persistent delivery ID deduplication (replayed delivery IDs are rejected with HTTP `409`).

| Header | Value Format | Purpose |
| --- | --- | --- |
| `Authorization` | `Bearer <DEVSECOPS_INGEST_KEY>` | Authenticates the workspace CI credential (`SCANS_TRIGGER`) |
| `X-DSH-Timestamp` | Unix epoch seconds (e.g. `1764000000`) | Bounded to `+/- 300s` replay window |
| `X-DSH-Signature` | `sha256=<hex_hmac>` | `HMAC-SHA256(secret, "{timestamp}." + raw_body)` |
| `X-DSH-Delivery-Id` | UUIDv4 | Single-use idempotency and anti-replay nonce (`409` on replay) |

## Fail-Closed Ingestion Steps {#ci-gate-steps}

Use `service_name` (human-readable service slug such as `devsecops-hub` or `$GITHUB_REPOSITORY`) in the `/api/v1/ingest/sarif` request body.

> [!IMPORTANT]
> `service_name` is the canonical ingestion contract in `backend/app/main.py` (`SarifIngestRequest`). Do not pass legacy UUID-only fields in new pipelines.

```python title="HMAC-Signed Fail-Closed Gate Step (Python)"
import hashlib, hmac, json, os, sys, time, urllib.request, uuid

hub_url = os.environ["DEVSECOPS_HUB_URL"].rstrip("/")
ingest_key = os.environ["DEVSECOPS_INGEST_KEY"].strip()
secret = os.environ["DEVSECOPS_WEBHOOK_SECRET"].strip()

def signed_post(path: str, payload: dict) -> dict:
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ts = str(int(time.time()))
    sig = "sha256=" + hmac.new(
        secret.encode("utf-8"),
        f"{ts}.".encode("ascii") + body,
        hashlib.sha256,
    ).hexdigest()
    req = urllib.request.Request(
        f"{hub_url}{path}",
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {ingest_key}",
            "X-DSH-Timestamp": ts,
            "X-DSH-Signature": sig,
            "X-DSH-Delivery-Id": str(uuid.uuid4()),
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))

res = signed_post("/api/v1/ingest/sarif", {
    "service_name": os.environ.get("SERVICE_NAME", "devsecops-hub"),
    "scanner_name": "semgrep",
    "external_run_id": os.environ.get("BUILD_NUMBER", "local-1"),
    "git_sha": os.environ["GIT_SHA"],
    "branch": os.environ.get("GIT_BRANCH", "main"),
    "sarif": json.load(open("semgrep.sarif", encoding="utf-8")),
})
if str(res.get("gate", {}).get("decision", "FAIL")).upper() == "FAIL":
    sys.exit(1)
```

In Jenkins (`Jenkinsfile`), SCA outputs (`pip-audit` and `bun audit`) are converted to SARIF and uploaded with `scripts/ci/push-sca.mjs`:

```bash title="Jenkins optional SARIF gate push"
node scripts/ci/push-sca.mjs \
  --hub "$DEVSECOPS_HUB_URL" \
  --token "$DEVSECOPS_INGEST_KEY" \
  --service "$SERVICE_NAME" \
  --dir backend/build-reports \
  --sha "$GIT_COMMIT"
```

## Expected Output {#expected-output}

When all workspace policy gates pass, `/api/v1/ingest/sarif` returns HTTP `200` with the deduplicated finding counts and `gate.decision: "PASS"`. On a blocking finding (for example an active CISA KEV or secret leak), `gate.decision` is `"FAIL"` and the CI step exits with code `1`.

## Failure Modes and Recovery {#failure-modes}

| HTTP Code | Cause | Recovery |
| --- | --- | --- |
| `401 Unauthorized` | Clock skew > 300s or wrong `DEVSECOPS_WEBHOOK_SECRET` | Sync CI runner NTP clock and re-check the signing secret in `/dashboard/settings`. |
| `409 Conflict` | Reused `X-DSH-Delivery-Id` nonce | Generate a fresh UUIDv4 per delivery attempt. |
| `413 Payload Too Large` | SARIF file exceeds `MAX_SARIF_UPLOAD_BYTES` | Filter out build artifacts or split scanner outputs per scanner. |
| `422 Unprocessable Entity` | Traversal characters in `scanner_name` or invalid SARIF 2.1.0 JSON | Validate JSON output and use alphanumeric scanner names (`semgrep`, `trivy`). |

## Security, Tenant Notes, and Related Links {#security-and-links}

- Never echo `DEVSECOPS_INGEST_KEY` or `DEVSECOPS_WEBHOOK_SECRET` in CI logs; Jenkins and GitHub Actions must mask them as secret credentials.
- `scanner_name` is strictly validated to prevent path traversal when archiving raw SARIF to object storage.
- Related guides: [SARIF, SBOM & Attestation](/docs/sarif-sbom-cosign), [RBVM & Policy Gates](/docs/rbvm-policy-gates), and [Capstone Pipeline](/docs/capstone-pipeline).
- Source verification: `Jenkinsfile`, `backend/app/main.py`, and `scripts/ci/push-sca.mjs`.
