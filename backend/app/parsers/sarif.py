from dataclasses import dataclass
import hashlib
import re
from typing import Any

CVE_RE = re.compile(r"CVE-\d{4}-\d{4,7}", re.IGNORECASE)
CWE_RE = re.compile(r"CWE-\d+", re.IGNORECASE)
LEVEL_TO_CVSS = {"error": 7.5, "warning": 5.0, "note": 2.5}


@dataclass(frozen=True)
class NormalizedFinding:
    fingerprint: str
    tool: str
    category: str
    rule_id: str
    title: str
    file_path: str
    start_line: int
    snippet: str
    cve_id: str | None
    cwe_id: str | None
    owasp_category: str | None
    cvss_score: float


def compute_fingerprint(rule_id: str, file_path: str, start_line: int, service_id: str) -> str:
    raw = f"{rule_id}|{file_path}|{start_line}|{service_id}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _infer_category(tool: str, rule_id: str) -> str:
    lowered = f"{tool} {rule_id}".lower()
    if "gitleaks" in lowered or "secret" in lowered or "api-key" in lowered:
        return "secret"
    if "trivy" in lowered and "cve-" in lowered:
        return "sca"
    if "checkov" in lowered or "tfsec" in lowered or "k8s" in lowered:
        return "iac"
    if "zap" in lowered:
        return "dast"
    return "sast"


def _extract_rule_index(run: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rules = run.get("tool", {}).get("driver", {}).get("rules") or []
    return {r["id"]: r for r in rules if isinstance(r, dict) and r.get("id")}


def _extract_owasp(tags: list[str]) -> str | None:
    for tag in tags:
        if "owasp" in tag.lower():
            return tag
    return None


def parse_sarif(payload: dict[str, Any], service_id: str) -> list[NormalizedFinding]:
    seen: dict[str, NormalizedFinding] = {}
    for run in payload.get("runs") or []:
        driver = run.get("tool", {}).get("driver", {})
        tool = str(driver.get("name", "unknown")).lower()
        rule_map = _extract_rule_index(run)
        for res in run.get("results") or []:
            rule_id = str(res.get("ruleId") or "unknown-rule")
            rule_meta = rule_map.get(rule_id, {})
            props = {**(rule_meta.get("properties") or {}), **(res.get("properties") or {})}
            tags = [str(t) for t in (props.get("tags") or [])]

            loc = ((res.get("locations") or [{}])[0]).get("physicalLocation") or {}
            file_path = str((loc.get("artifactLocation") or {}).get("uri") or "")
            region = loc.get("region") or {}
            start_line = int(region.get("startLine") or 0)
            snippet = str((region.get("snippet") or {}).get("text") or "")[:1000]
            message = str((res.get("message") or {}).get("text") or rule_id)[:300]

            blob = f"{rule_id} {message} {' '.join(tags)}"
            cve_match = CVE_RE.search(blob)
            cwe_match = CWE_RE.search(blob)
            level = str(res.get("level") or "warning").lower()
            cvss = float(props.get("security-severity") or LEVEL_TO_CVSS.get(level, 5.0))

            fp = compute_fingerprint(rule_id, file_path, start_line, service_id)
            seen[fp] = NormalizedFinding(
                fingerprint=fp,
                tool=tool,
                category=_infer_category(tool, rule_id),
                rule_id=rule_id,
                title=message,
                file_path=file_path,
                start_line=start_line,
                snippet=snippet,
                cve_id=cve_match.group(0).upper() if cve_match else None,
                cwe_id=cwe_match.group(0).upper() if cwe_match else None,
                owasp_category=_extract_owasp(tags),
                cvss_score=min(max(cvss, 0.0), 10.0),
            )
    return list(seen.values())
