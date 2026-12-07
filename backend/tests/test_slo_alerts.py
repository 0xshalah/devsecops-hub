from pathlib import Path
import re

from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.metrics import reset_metrics
from app.main import app

ROOT_DIR = Path(__file__).resolve().parents[2]


def _github_slug(heading: str) -> str:
    slug = heading.strip().lower()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"\s+", "-", slug)
    return slug


def _extract_alerts(rule_path: Path) -> list[tuple[str, str]]:
    text = rule_path.read_text(encoding="utf-8")
    blocks: list[tuple[str, str]] = []
    matches = list(re.finditer(r"^\s*-\s+alert:\s*(\S+)\s*$", text, re.MULTILINE))
    for idx, m in enumerate(matches):
        start = m.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        blocks.append((m.group(1), text[start:end]))
    return blocks


def test_cron_failure_records_error_counter_and_timestamp(monkeypatch):
    reset_metrics()
    previous = settings.cron_secret
    settings.cron_secret = "test-cron-secret"

    async def _boom(*_args, **_kwargs):
        raise RuntimeError("retention job failed")

    monkeypatch.setattr("app.main.run_sarif_retention_cleanup", _boom)
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get(
            "/api/v1/cron/retention",
            headers={"Authorization": "Bearer test-cron-secret"},
        )
        assert resp.status_code == 500
    finally:
        settings.cron_secret = previous

    metrics_text = TestClient(app).get("/metrics").text
    assert 'cron_runs_total{job="retention",status="error"} 1.0' in metrics_text
    assert 'cron_last_failure_timestamp_seconds{job="retention"}' in metrics_text


def test_unauthorized_cron_call_does_not_record_run():
    reset_metrics()
    previous = settings.cron_secret
    settings.cron_secret = "test-cron-secret"
    try:
        client = TestClient(app)
        resp = client.get(
            "/api/v1/cron/retention",
            headers={"Authorization": "Bearer wrong-secret"},
        )
        assert resp.status_code == 401
    finally:
        settings.cron_secret = previous

    metrics_text = TestClient(app).get("/metrics").text
    assert 'cron_runs_total{job="retention"' not in metrics_text


def test_all_prometheus_alerts_have_severity_and_valid_runbook_anchors():
    rule_files = [
        ROOT_DIR / "ops" / "prometheus" / "alerts.yml",
        ROOT_DIR / "ops" / "prometheus" / "slo.rules.yml",
    ]
    alert_names: set[str] = set()
    for rule_file in rule_files:
        assert rule_file.is_file(), f"Missing rule file: {rule_file}"
        alerts = _extract_alerts(rule_file)
        assert alerts, f"No alerts found in {rule_file}"
        for name, block in alerts:
            alert_names.add(name)
            assert re.search(r"^\s+severity:\s*(critical|warning|info)\s*$", block, re.MULTILINE), (
                f"Alert {name} missing valid severity"
            )
            rb_match = re.search(r'^\s+runbook:\s*"([^"]+)"\s*$', block, re.MULTILINE)
            assert rb_match, f"Alert {name} missing runbook annotation"
            target = rb_match.group(1)
            assert "#" in target, f"Alert {name} runbook missing #anchor: {target}"
            rel_path, anchor = target.split("#", 1)
            doc_path = ROOT_DIR / rel_path
            assert doc_path.is_file(), f"Alert {name} runbook file missing: {doc_path}"
            headings = re.findall(r"^#{1,6}\s+(.+)$", doc_path.read_text(encoding="utf-8"), re.MULTILINE)
            slugs = {_github_slug(h) for h in headings}
            assert anchor in slugs, f"Alert {name} anchor #{anchor} not found in {rel_path} (found: {sorted(slugs)})"

    for expected in (
        "DevSecOpsHubServerErrors",
        "DevSecOpsHubCronFailed",
        "DevSecOpsHubErrorBudgetFastBurn",
        "DevSecOpsHubErrorBudgetSlowBurn",
    ):
        assert expected in alert_names
