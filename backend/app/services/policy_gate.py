from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class GateEvaluation:
    decision: str
    blocking_reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _is_suppressed(finding: dict[str, Any], now: datetime) -> bool:
    status = str(finding.get("status") or "open")
    if status in {"fixed", "false_positive"}:
        return True
    if status == "risk_accepted":
        expires_at = finding.get("triage_expires_at")
        return expires_at is None or expires_at > now
    return False


def evaluate_policy_gate(
    findings: list[dict[str, Any]],
    exposure: str = "internal_prod",
    fail_closed: bool = True,
    epss_block_threshold: float = 0.7,
) -> GateEvaluation:
    now = datetime.now(timezone.utc)
    blocking: list[str] = []
    warnings: list[str] = []

    for f in findings:
        if _is_suppressed(f, now):
            continue
        fid = f.get("cve_id") or f.get("rule_id") or "finding"
        if f.get("category") == "secret":
            blocking.append(f"Hardcoded secret detected: {fid}")
        elif f.get("is_kev"):
            blocking.append(f"CISA KEV actively exploited vulnerability: {fid}")
        elif exposure == "internet_facing_prod" and float(f.get("epss_score") or 0.0) >= epss_block_threshold:
            blocking.append(f"High-EPSS vulnerability on internet-facing prod: {fid}")
        elif f.get("priority_band") == "P0_CRITICAL":
            blocking.append(f"P0 critical risk finding: {fid}")
        elif f.get("priority_band") in {"P1_HIGH", "P2_MEDIUM"}:
            warnings.append(f"{f.get('priority_band')} finding (advisory): {fid}")

    if blocking and fail_closed:
        return GateEvaluation(decision="FAIL", blocking_reasons=blocking, warnings=warnings)
    if warnings:
        return GateEvaluation(decision="WARN", blocking_reasons=[], warnings=warnings)
    return GateEvaluation(decision="PASS", blocking_reasons=[], warnings=[])
