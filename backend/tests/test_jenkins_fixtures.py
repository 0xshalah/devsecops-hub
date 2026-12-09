"""Phase B0 contract tests verifying real sanitized Jenkins API fixture shapes."""

import json
from pathlib import Path

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "jenkins"


def test_jenkins_build_success_fixture_contract():
    data = json.loads((FIXTURES_DIR / "build_success.json").read_text(encoding="utf-8"))
    assert isinstance(data["number"], int) and data["number"] > 0
    assert data["url"].startswith("http://jenkins.local:8080/job/devsecops-hub-ci/")
    assert data["building"] is False
    assert data["result"] == "SUCCESS"
    assert isinstance(data["duration"], int) and data["duration"] > 0
    assert isinstance(data["estimatedDuration"], int)
    assert isinstance(data["artifacts"], list) and len(data["artifacts"]) == 13
    names = {item["fileName"] for item in data["artifacts"]}
    assert {"pytest.xml", "semgrep.sarif", "trivy.sarif", "trivy-sbom.json", "app-sbom.cdx.json"} <= names


def test_jenkins_queue_fixtures_contract():
    blocked = json.loads((FIXTURES_DIR / "queue_blocked.json").read_text(encoding="utf-8"))
    assert blocked["blocked"] is True
    assert blocked["cancelled"] is False
    assert isinstance(blocked["why"], str) and len(blocked["why"]) > 0
    assert "executable" not in blocked

    executed = json.loads((FIXTURES_DIR / "queue_executable.json").read_text(encoding="utf-8"))
    assert executed["cancelled"] is False
    assert isinstance(executed["executable"]["number"], int)
    assert executed["executable"]["url"].startswith("http://jenkins.local:8080/job/")


def test_jenkins_wfapi_and_progressive_log_fixtures_contract():
    wf = json.loads((FIXTURES_DIR / "wfapi_describe.json").read_text(encoding="utf-8"))
    assert isinstance(wf["stages"], list) and len(wf["stages"]) >= 4
    stage_names = [s["name"] for s in wf["stages"]]
    assert "Checkout" in stage_names
    nested = [s for s in wf["stages"] if s.get("stageFlowNodes")]
    assert len(nested) >= 1

    c1 = (FIXTURES_DIR / "progressive_text_chunk1.txt").read_text(encoding="utf-8")
    c2 = (FIXTURES_DIR / "progressive_text_chunk2.txt").read_text(encoding="utf-8")
    assert len(c1.strip()) > 0
    assert len(c2.strip()) > 0
    assert c1 != c2
