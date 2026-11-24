from datetime import datetime, timedelta, timezone

from app.parsers.sarif import parse_sarif
from app.services.policy_gate import evaluate_policy_gate
from app.services.rbvm import compute_risk_score


def test_sarif_deduplicates_identical_findings():
    payload = {
        "runs": [
            {
                "tool": {"driver": {"name": "Semgrep", "rules": []}},
                "results": [
                    {
                        "ruleId": "python.lang.security.audit.eval",
                        "level": "error",
                        "message": {"text": "Avoid eval (CWE-95)"},
                        "locations": [{"physicalLocation": {"artifactLocation": {"uri": "app.py"}, "region": {"startLine": 12}}}],
                    },
                    {
                        "ruleId": "python.lang.security.audit.eval",
                        "level": "error",
                        "message": {"text": "Avoid eval (CWE-95)"},
                        "locations": [{"physicalLocation": {"artifactLocation": {"uri": "app.py"}, "region": {"startLine": 12}}}],
                    },
                ],
            }
        ]
    }
    findings = parse_sarif(payload, service_id="svc_demo")
    assert len(findings) == 1
    assert findings[0].cwe_id == "CWE-95"


def test_rbvm_prioritizes_kev_and_internet_facing_prod():
    kev_prod = compute_risk_score(cvss_score=7.5, epss_score=0.85, is_kev=True, asset_exposure="internet_facing_prod")
    low_dev = compute_risk_score(cvss_score=3.5, epss_score=0.01, is_kev=False, asset_exposure="dev")
    assert kev_prod.priority_band == "P0_CRITICAL"
    assert kev_prod.composite_risk_score >= 80.0
    assert low_dev.priority_band == "P3_LOW"


def test_policy_gate_fail_closed_and_respects_active_triage():
    kev_finding = {"cve_id": "CVE-2026-0001", "category": "sca", "is_kev": True, "priority_band": "P0_CRITICAL", "status": "open"}
    res_fail = evaluate_policy_gate([kev_finding], exposure="internet_facing_prod", fail_closed=True)
    assert res_fail.decision == "FAIL"

    accepted = {**kev_finding, "status": "risk_accepted", "triage_expires_at": datetime.now(timezone.utc) + timedelta(days=7)}
    res_pass = evaluate_policy_gate([accepted], exposure="internet_facing_prod", fail_closed=True)
    assert res_pass.decision == "PASS"
