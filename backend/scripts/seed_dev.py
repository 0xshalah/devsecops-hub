"""Idempotent development seed script for DevSecOps Hub (PostgreSQL / InsForge).

Safe to execute repeatedly: uses ON CONFLICT DO NOTHING with deterministic UUIDs.
Usage:
    cd backend && python -m scripts.seed_dev
"""

import asyncio
from datetime import timedelta
import sys
from pathlib import Path
from uuid import NAMESPACE_DNS, uuid5

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import dispose_engine, get_session_factory
from app.models.domain import (
    Finding,
    PolicyGate,
    ScanRun,
    Service,
    ThreatIntelCache,
    Workspace,
    WorkspaceSettings,
)
from app.parsers.sarif import compute_fingerprint
from app.services.rbvm import compute_risk_score
from app.services.settings_service import utcnow

BAND_TO_SEVERITY = {
    "P0_CRITICAL": "critical",
    "P1_HIGH": "high",
    "P2_MEDIUM": "medium",
    "P3_LOW": "low",
}


def _det_uuid(key: str) -> str:
    return str(uuid5(NAMESPACE_DNS, f"devsecops-hub.seed.{key}"))


def _insert_do_nothing(db: AsyncSession, model, values: dict | list[dict]):
    bind = db.get_bind()
    fn = pg_insert if (bind is not None and bind.dialect.name == "postgresql") else sqlite_insert
    return fn(model).values(values).on_conflict_do_nothing()


async def seed_dev_data(db: AsyncSession) -> dict[str, int]:
    now = utcnow()
    ws_id = _det_uuid("workspace.primary")

    await db.execute(
        _insert_do_nothing(
            db,
            Workspace,
            {
                "id": ws_id,
                "name": "Primary SecOps",
                "slug": "primary-secops",
                "mode": "personal",
                "created_at": now,
                "updated_at": now,
            },
        )
    )
    await db.execute(
        _insert_do_nothing(
            db,
            WorkspaceSettings,
            {
                "workspace_id": ws_id,
                "mode": "personal",
                "timezone": "Asia/Jakarta",
                "raw_sarif_retention_days": 90,
                "max_risk_acceptance_days": 90,
                "updated_at": now,
            },
        )
    )

    services_spec = [
        ("svc_api", "tollgate-api", "https://github.com/acme/tollgate-api", "internet_facing_prod", "critical"),
        ("svc_web", "tollgate-web", "https://github.com/acme/tollgate-web", "internet_facing_prod", "high"),
        ("svc_worker", "ci-ingest-worker", "https://github.com/acme/ci-ingest-worker", "internal_prod", "medium"),
    ]
    svc_ids: dict[str, str] = {}
    for key, name, repo, exposure, crit in services_spec:
        sid = _det_uuid(f"service.{key}")
        svc_ids[key] = sid
        await db.execute(
            _insert_do_nothing(
                db,
                Service,
                {
                    "id": sid,
                    "workspace_id": ws_id,
                    "name": name,
                    "repo_url": repo,
                    "default_branch": "main",
                    "exposure": exposure,
                    "criticality": crit,
                    "created_at": now,
                    "updated_at": now,
                },
            )
        )

    threat_rows = [
        {"cve_id": "CVE-2026-48710", "epss_score": 0.89, "in_kev": True, "fetched_at": now, "updated_at": now},
        {"cve_id": "CVE-2026-54283", "epss_score": 0.64, "in_kev": True, "fetched_at": now, "updated_at": now},
        {"cve_id": "CVE-2026-106435", "epss_score": 0.78, "in_kev": False, "fetched_at": now, "updated_at": now},
        {"cve_id": "CVE-2026-31012", "epss_score": 0.54, "in_kev": False, "fetched_at": now, "updated_at": now},
    ]
    await db.execute(_insert_do_nothing(db, ThreatIntelCache, threat_rows))

    runs_spec = [
        ("run_108", "svc_api", "a1b2c3d", "main", "FAIL", ["CISA KEV actively exploited vulnerability: CVE-2026-48710"], 1),
        ("run_107", "svc_web", "d4e5f6a", "main", "PASS", [], 2),
        ("run_106", "svc_worker", "b7c8d9e", "main", "FAIL", ["Hardcoded secret detected: generic-api-key"], 4),
        ("run_105", "svc_api", "f0a1b2c", "feat/ssrf", "WARN", [], 6),
        ("run_104", "svc_web", "c3d4e5f", "main", "PASS", [], 9),
        ("run_095", "svc_api", "aa11bb2", "main", "FAIL", ["CISA KEV actively exploited vulnerability: CVE-2026-48710"], 35),
        ("run_094", "svc_web", "cc33dd4", "main", "PASS", [], 40),
    ]
    run_ids: dict[str, str] = {}
    for key, svc_key, sha, branch, decision, reasons, age_d in runs_spec:
        rid = _det_uuid(f"scan_run.{key}")
        run_ids[key] = rid
        ts = now - timedelta(days=age_d)
        await db.execute(
            _insert_do_nothing(
                db,
                ScanRun,
                {
                    "id": rid,
                    "workspace_id": ws_id,
                    "service_id": svc_ids[svc_key],
                    "provider": "github",
                    "external_run_id": key,
                    "scanner_name": "trivy",
                    "trigger_source": "ci_webhook",
                    "branch": branch,
                    "commit_sha": sha,
                    "status": "completed",
                    "gate_decision": decision,
                    "blocking_reasons": reasons,
                    "findings_count": 2,
                    "started_at": ts,
                    "completed_at": ts,
                    "created_at": ts,
                },
            )
        )

    await db.execute(
        _insert_do_nothing(
            db,
            PolicyGate,
            {
                "id": _det_uuid("policy.default"),
                "workspace_id": ws_id,
                "name": "Default Fail-Closed Production Gate",
                "decision": "pass",
                "fail_closed": True,
                "rules_json": {"block_on_kev": True, "epss_block_threshold": 0.7},
                "enabled": True,
                "evaluated_at": now,
            },
        )
    )

    findings_spec = [
        ("fnd_01", "svc_api", "internet_facing_prod", "trivy", "sca", "CVE-2026-48710", "Starlette Host header URL path injection", "backend/requirements.txt", 14, "CVE-2026-48710", "CWE-644", "OWASP-A01:2021", 9.1, 0.89, True, "open", 12, None),
        ("fnd_02", "svc_api", "internet_facing_prod", "semgrep", "sast", "python.fastapi.ssrf-unvalidated-url", "Unvalidated outbound connector URL enables SSRF", "backend/app/connectors/jenkins.py", 28, None, "CWE-918", "OWASP-A10:2021", 8.6, 0.72, False, "open", 15, None),
        ("fnd_03", "svc_web", "internet_facing_prod", "trivy", "sca", "CVE-2026-54283", "Unbounded urlencoded form fields cause event-loop DoS", "frontend/package.json", 42, "CVE-2026-54283", "CWE-400", "OWASP-A06:2021", 7.8, 0.64, True, "in_progress", 4, None),
        ("fnd_04", "svc_worker", "internal_prod", "gitleaks", "secret", "generic-api-key", "Potential hardcoded webhook token in fixture", "tests/fixtures/webhook_sample.py", 19, None, "CWE-798", "OWASP-A07:2021", 8.0, 0.0, False, "open", 2, None),
        ("fnd_05", "svc_api", "internet_facing_prod", "trivy", "sca", "CVE-2026-106435", "PyMongo C-extension BSON regex out-of-bounds read", "backend/requirements.txt", 12, "CVE-2026-106435", "CWE-125", "OWASP-A06:2021", 7.5, 0.78, False, "open", 22, None),
        ("fnd_06", "svc_web", "internet_facing_prod", "semgrep", "sast", "ts.react.dangerously-set-inner-html", "Unsanitized markdown rendered with dangerouslySetInnerHTML", "frontend/src/components/markdown.tsx", 33, None, "CWE-79", "OWASP-A03:2021", 6.8, 0.35, False, "open", 3, None),
        ("fnd_07", "svc_worker", "internal_prod", "trivy", "iac", "KSV014", "Container root filesystem is not read-only", "k8s/worker.yaml", 51, None, "CWE-732", "OWASP-A05:2021", 5.5, 0.12, False, "risk_accepted", 20, None),
        ("fnd_08", "svc_api", "internet_facing_prod", "trivy", "sca", "CVE-2026-31012", "Zod schema parsing memory exhaustion", "frontend/package.json", 77, "CVE-2026-31012", "CWE-400", "OWASP-A06:2021", 7.5, 0.54, False, "resolved", 8, 3),
        ("fnd_09", "svc_web", "internet_facing_prod", "semgrep", "sast", "python.insecure-random", "Non-cryptographic random used in demo seed", "database/seed.py", 29, None, "CWE-338", "OWASP-A02:2021", 3.1, 0.02, False, "false_positive", 12, None),
        ("fnd_10", "svc_worker", "internal_prod", "checkov", "iac", "CKV_K8S_21", "Default namespace used in worker manifest", "k8s/worker.yaml", 8, None, "CWE-250", "OWASP-A05:2021", 4.8, 0.08, False, "open", 95, None),
    ]
    sla_days_map = {"kev": 7, "P0_CRITICAL": 7, "P1_HIGH": 14, "P2_MEDIUM": 30, "P3_LOW": 90}
    for fkey, svc_key, exp, tool, cat, rule_id, title, path, line, cve, cwe, owasp, cvss, epss, kev, st, age_d, res_d in findings_spec:
        sid = svc_ids[svc_key]
        risk = compute_risk_score(cvss, epss, kev, exp)
        sev = BAND_TO_SEVERITY.get(risk.priority_band, "low")
        first_seen = now - timedelta(days=age_d)
        sla_due = first_seen + timedelta(days=sla_days_map["kev"] if kev else sla_days_map[risk.priority_band])
        await db.execute(
            _insert_do_nothing(
                db,
                Finding,
                {
                    "id": _det_uuid(f"finding.{fkey}"),
                    "workspace_id": ws_id,
                    "service_id": sid,
                    "first_scan_run_id": run_ids["run_108"],
                    "latest_scan_run_id": run_ids["run_108"],
                    "fingerprint": compute_fingerprint(rule_id, path, line, sid),
                    "scanner_name": tool,
                    "category": cat,
                    "rule_id": rule_id,
                    "title": title,
                    "file_path": path,
                    "start_line": line,
                    "snippet": f"# {path}:{line}",
                    "severity": sev,
                    "cve_id": cve,
                    "cwe_id": cwe,
                    "owasp_category": owasp,
                    "cvss_score": cvss,
                    "epss_score": epss,
                    "in_kev": kev,
                    "risk_score": risk.composite_risk_score,
                    "risk_tier": sev,
                    "priority_band": risk.priority_band,
                    "triage_status": st,
                    "triage_reason": "Accepted until Q1 hardening" if st == "risk_accepted" else ("Test fixture only" if st == "false_positive" else None),
                    "risk_accepted_until": (now + timedelta(days=30)) if st == "risk_accepted" else None,
                    "first_seen_at": first_seen,
                    "last_seen_at": now - timedelta(hours=2),
                    "sla_due_at": sla_due,
                    "resolved_at": (now - timedelta(days=res_d)) if res_d is not None else None,
                    "created_at": first_seen,
                    "updated_at": now,
                },
            )
        )

    await db.commit()
    return {"workspaces": 1, "services": len(services_spec), "scan_runs": len(runs_spec), "findings": len(findings_spec)}


async def _main() -> None:
    factory = get_session_factory()
    async with factory() as db:
        summary = await seed_dev_data(db)
        print("Seeded dev data (idempotent):", summary)
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(_main())
