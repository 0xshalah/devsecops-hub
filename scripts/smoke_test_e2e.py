#!/usr/bin/env python3
"""DevSecOps Hub End-to-End Local Smoke Test (Python stdlib-only).

Usage:
    python scripts/smoke_test_e2e.py

Reads HUB_URL (default http://127.0.0.1:8000), INGEST_KEY, WEBHOOK_SECRET,
and CI_CONNECTION_ID from environment variables (with fallback to backend/.env
for WEBHOOK_SECRET / API_TOKEN_HMAC_SECRET). Never prints secret values.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request
import uuid


def _load_dotenv_map(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def _sign(body: bytes, ts: int, secret: str) -> str:
    msg = f"{ts}.".encode("ascii") + body
    return "sha256=" + hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def _request(
    method: str,
    url: str,
    *,
    payload: dict | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict | str]:
    data = json.dumps(payload, separators=(",", ":")).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw)
            except json.JSONDecodeError:
                return resp.status, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, raw
    except Exception as exc:
        return 0, str(exc)


def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]
    env_file = _load_dotenv_map(repo_root / "backend" / ".env")

    hub_url = os.environ.get("HUB_URL", "http://127.0.0.1:8000").rstrip("/")
    ingest_key = os.environ.get("INGEST_KEY", "").strip()
    webhook_secret = (
        os.environ.get("WEBHOOK_SECRET")
        or os.environ.get("API_TOKEN_HMAC_SECRET")
        or env_file.get("API_TOKEN_HMAC_SECRET", "")
    ).strip()
    ci_conn_id = os.environ.get("CI_CONNECTION_ID", "").strip() or None

    results: list[tuple[str, bool, str]] = []

    # 1. Health & Live InsForge Postgres check
    st, body = _request("GET", f"{hub_url}/api/v1/health")
    ok_health = st == 200 and isinstance(body, dict) and body.get("database") == "connected"
    results.append(("GET /api/v1/health (Postgres)", ok_health, f"HTTP {st}"))

    if not ingest_key or not webhook_secret:
        results.append((
            "Auth/HMAC preconditions",
            False,
            "Set INGEST_KEY and WEBHOOK_SECRET env vars to run authenticated ingest checks",
        ))
        _print_table(results)
        return 1

    def signed_post(path: str, payload: dict, *, ts_override: int | None = None) -> tuple[int, dict | str]:
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        ts = int(time.time()) if ts_override is None else ts_override
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {ingest_key}",
            "X-DSH-Timestamp": str(ts),
            "X-DSH-Signature": _sign(raw, ts, webhook_secret),
            "X-DSH-Delivery-Id": str(uuid.uuid4()),
        }
        return _request("POST", f"{hub_url}{path}", payload=payload, headers=headers)

    run_key = f"smoke-{uuid.uuid4().hex[:8]}"
    git_sha = hashlib.sha1(run_key.encode()).hexdigest()
    digest = "sha256:" + hashlib.sha256(run_key.encode()).hexdigest()

    # 2. SARIF 2.1.0 ingest + 4-tuple idempotency check
    sarif_payload = {
        "service_id": "smoke-test-service",
        "scanner_name": "semgrep",
        "ci_connection_id": ci_conn_id,
        "external_run_id": run_key,
        "git_sha": git_sha,
        "branch": "main",
        "sarif": {
            "version": "2.1.0",
            "runs": [
                {
                    "tool": {"driver": {"name": "semgrep", "rules": [{"id": "SMOKE-001"}]}},
                    "results": [
                        {
                            "ruleId": "SMOKE-001",
                            "level": "warning",
                            "message": {"text": "Smoke test finding"},
                            "locations": [
                                {
                                    "physicalLocation": {
                                        "artifactLocation": {"uri": "app/smoke.py"},
                                        "region": {"startLine": 10},
                                    }
                                }
                            ],
                        }
                    ],
                }
            ],
        },
    }
    st1, b1 = signed_post("/api/v1/ingest/sarif", sarif_payload)
    st2, b2 = signed_post("/api/v1/ingest/sarif", sarif_payload)
    idemp_ok = (
        st1 == 200
        and st2 == 200
        and isinstance(b1, dict)
        and isinstance(b2, dict)
        and (b2.get("duplicate") is True or b1.get("scan_run_id") == b2.get("scan_run_id"))
    )
    results.append(("POST /api/v1/ingest/sarif + 4-tuple idempotency", idemp_ok, f"HTTP {st1} / {st2}"))

    # 3. CycloneDX 1.6 SBOM ingest
    sbom_payload = {
        "service_id": "smoke-test-service",
        "artifact_digest": digest,
        "git_sha": git_sha,
        "sbom": {
            "bomFormat": "CycloneDX",
            "specVersion": "1.6",
            "components": [
                {
                    "name": "fastapi",
                    "version": "0.165.0",
                    "purl": "pkg:pypi/fastapi@0.165.0",
                    "licenses": [{"license": {"id": "MIT"}}],
                }
            ],
        },
    }
    st_sbom, _ = signed_post("/api/v1/ingest/sbom", sbom_payload)
    results.append(("POST /api/v1/ingest/sbom (CycloneDX 1.6)", st_sbom == 201, f"HTTP {st_sbom}"))

    # 4. Cosign Attestation ingest
    att_payload = {
        "service_id": "smoke-test-service",
        "image_ref": f"ghcr.io/local/smoke-test:{git_sha[:7]}",
        "image_digest": digest,
        "verification_status": "verified",
        "signature_type": "keyless_fulcio",
        "signer_identity": "https://github.com/local/devsecops-hub/.github/workflows/devsecops-gate.yml@refs/heads/main",
        "oidc_issuer": "https://token.actions.githubusercontent.com",
        "predicate_types": ["https://cyclonedx.org/bom"],
    }
    st_att, _ = signed_post("/api/v1/ingest/attestation", att_payload)
    results.append(("POST /api/v1/ingest/attestation (Cosign sha256)", st_att == 201, f"HTTP {st_att}"))

    # 5. Negative anti-replay test (timestamp 10 minutes ago MUST return 401)
    st_stale, _ = signed_post("/api/v1/ingest/sarif", sarif_payload, ts_override=int(time.time()) - 600)
    results.append(("Negative anti-replay (10m stale ts -> 401)", st_stale == 401, f"HTTP {st_stale}"))

    _print_table(results)
    return 0 if all(ok for _, ok, _ in results) else 1


def _print_table(rows: list[tuple[str, bool, str]]) -> None:
    print("\nDevSecOps Hub E2E Smoke Test Results")
    print("=" * 72)
    for label, ok, detail in rows:
        tag = "[PASS]" if ok else "[FAIL]"
        print(f"{tag} {label:<48} {detail}")
    print("=" * 72)


if __name__ == "__main__":
    sys.exit(main())
