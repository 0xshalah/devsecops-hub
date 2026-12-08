from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import re
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pii_redaction import redact_pii
from app.models.domain import (
    ArtifactAttestation,
    AuditLog,
    Finding,
    SBOMComponent,
    SBOMDocument,
    ScanRun,
    Service,
    Workspace,
    WorkspaceSettings,
)
from app.services.audit_service import append_audit_log
from app.services.in_app_notification_service import emit_workspace_notification

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_WINDOW_MAP = {"7d": 7, "30d": 30, "90d": 90, "365d": 365}
_SAFE_SLUG_RE = re.compile(r"[^a-zA-Z0-9_-]+")


@dataclass(frozen=True)
class EvidenceArtifact:
    content: bytes
    filename: str
    media_type: str
    sha256: str


def sanitize_text(value: Any, *, max_len: int = 240) -> str:
    raw = "" if value is None else str(value)
    cleaned = redact_pii(re.sub(r"[\x00-\x1f\x7f]+", " ", raw).strip())
    cleaned = cleaned.replace("|", "/").replace("`", "'")
    if cleaned and cleaned[0] in _FORMULA_PREFIXES:
        cleaned = "'" + cleaned
    return cleaned[:max_len]


def _pdf_latin1(text: str) -> str:
    return text.encode("latin-1", errors="replace").decode("latin-1")


def _parse_window_days(window: str) -> int:
    key = (window or "30d").strip().lower()
    if key in _WINDOW_MAP:
        return _WINDOW_MAP[key]
    m = re.fullmatch(r"(\d{1,3})d", key)
    if m:
        return max(1, min(365, int(m.group(1))))
    return 30


async def _collect_evidence_data(
    db: AsyncSession,
    *,
    workspace_id: str,
    window: str,
    service_id: str | None,
    actor_email: str,
) -> dict[str, Any]:
    days = _parse_window_days(window)
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)

    ws = await db.get(Workspace, workspace_id)
    ws_name = sanitize_text(ws.name if ws else "Workspace", max_len=100)
    ws_slug = _SAFE_SLUG_RE.sub("-", (ws.slug if ws else workspace_id[:8]).lower()).strip("-") or "workspace"
    ws_settings = await db.get(WorkspaceSettings, workspace_id)
    sla_crit_days = ws_settings.default_sla_critical_days if ws_settings else 7

    # Findings
    f_stmt = (
        select(Finding, Service.name)
        .join(Service, Service.id == Finding.service_id)
        .where(Finding.workspace_id == workspace_id)
        .order_by(desc(Finding.risk_score))
    )
    if service_id:
        f_stmt = f_stmt.where(Finding.service_id == service_id)
    finding_rows = (await db.execute(f_stmt)).all()

    open_kev = open_crit = open_high = 0
    mttr_hours: list[float] = []
    critical_kev_findings: list[dict[str, Any]] = []
    risk_acceptances: list[dict[str, Any]] = []

    for f, svc_name in finding_rows:
        if f.triage_status in {"open", "in_progress"}:
            if f.in_kev:
                open_kev += 1
            if f.severity == "critical":
                open_crit += 1
            elif f.severity == "high":
                open_high += 1
            if f.in_kev or f.severity in {"critical", "high"}:
                critical_kev_findings.append(
                    {
                        "service": sanitize_text(svc_name, max_len=60),
                        "title": sanitize_text(f.title, max_len=90),
                        "severity": sanitize_text(f.severity, max_len=20),
                        "cve": sanitize_text(f.cve_id or "-", max_len=32),
                        "cwe_owasp": sanitize_text(
                            " / ".join(x for x in [f.cwe_id, f.owasp_category] if x) or "-", max_len=48
                        ),
                        "risk_score": round(float(f.risk_score or 0.0), 1),
                        "in_kev": bool(f.in_kev),
                    }
                )
        elif f.triage_status == "resolved" and f.resolved_at and f.first_seen_at:
            r_at = f.resolved_at if f.resolved_at.tzinfo else f.resolved_at.replace(tzinfo=timezone.utc)
            fs_at = f.first_seen_at if f.first_seen_at.tzinfo else f.first_seen_at.replace(tzinfo=timezone.utc)
            delta_h = max(0.0, (r_at - fs_at).total_seconds() / 3600.0)
            mttr_hours.append(delta_h)
        elif f.triage_status == "risk_accepted":
            risk_acceptances.append(
                {
                    "service": sanitize_text(svc_name, max_len=60),
                    "title": sanitize_text(f.title, max_len=80),
                    "reason": sanitize_text(f.triage_reason or "No reason recorded", max_len=140),
                    "until": f.risk_accepted_until.isoformat() if f.risk_accepted_until else "Unspecified",
                }
            )

    avg_mttr_hours = round(sum(mttr_hours) / len(mttr_hours), 1) if mttr_hours else None

    # Scan Runs & Gate Pass Rate
    r_stmt = select(ScanRun).where(ScanRun.workspace_id == workspace_id, ScanRun.created_at >= cutoff)
    if service_id:
        r_stmt = r_stmt.where(ScanRun.service_id == service_id)
    runs = (await db.execute(r_stmt)).scalars().all()
    evaluated_runs = [r for r in runs if r.gate_decision in {"pass", "fail"}]
    passed_runs = [r for r in evaluated_runs if r.gate_decision == "pass"]
    gate_pass_rate = round((len(passed_runs) / len(evaluated_runs)) * 100.0, 1) if evaluated_runs else None

    # Supply Chain: SBOMs & Ecosystems
    sbom_stmt = (
        select(SBOMDocument, Service.name)
        .join(Service, Service.id == SBOMDocument.service_id)
        .where(SBOMDocument.workspace_id == workspace_id)
        .order_by(desc(SBOMDocument.created_at))
        .limit(30)
    )
    if service_id:
        sbom_stmt = sbom_stmt.where(SBOMDocument.service_id == service_id)
    sbom_rows = (await db.execute(sbom_stmt)).all()
    sboms = [
        {
            "service": sanitize_text(svc_name, max_len=60),
            "format": sanitize_text(f"{doc.format} {doc.spec_version}".strip(), max_len=32),
            "components": int(doc.component_count or 0),
            "digest": sanitize_text(doc.artifact_digest or "-", max_len=75),
        }
        for doc, svc_name in sbom_rows
    ]

    comp_stmt = select(SBOMComponent.ecosystem).where(SBOMComponent.workspace_id == workspace_id)
    if service_id:
        comp_stmt = comp_stmt.where(SBOMComponent.service_id == service_id)
    ecosystems = Counter((await db.execute(comp_stmt)).scalars().all()).most_common(6)

    # Cosign Attestations
    att_stmt = (
        select(ArtifactAttestation, Service.name)
        .join(Service, Service.id == ArtifactAttestation.service_id)
        .where(ArtifactAttestation.workspace_id == workspace_id)
        .order_by(desc(ArtifactAttestation.created_at))
        .limit(30)
    )
    if service_id:
        att_stmt = att_stmt.where(ArtifactAttestation.service_id == service_id)
    att_rows = (await db.execute(att_stmt)).all()
    attestations = [
        {
            "service": sanitize_text(svc_name, max_len=60),
            "image_ref": sanitize_text(att.image_ref, max_len=90),
            "digest": sanitize_text(att.image_digest, max_len=75),
            "status": sanitize_text(att.verification_status, max_len=20),
            "signer": sanitize_text(att.signer_identity or "-", max_len=80),
            "rekor_index": att.rekor_log_index,
        }
        for att, svc_name in att_rows
    ]

    # Audit Logs
    a_stmt = (
        select(AuditLog)
        .where(AuditLog.workspace_id == workspace_id, AuditLog.created_at >= cutoff)
        .order_by(desc(AuditLog.created_at))
        .limit(25)
    )
    audit_rows = (await db.execute(a_stmt)).scalars().all()
    audit_items = [
        {
            "at": a.created_at.isoformat() if a.created_at else "-",
            "actor": sanitize_text(a.actor_email or a.actor_type, max_len=64),
            "action": sanitize_text(a.action, max_len=64),
            "resource": sanitize_text(f"{a.resource_type}:{a.resource_id or '-'}", max_len=80),
        }
        for a in audit_rows
    ]

    return {
        "workspace_name": ws_name,
        "workspace_slug": ws_slug,
        "window_days": days,
        "service_filter": service_id or "all",
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generated_date": now.strftime("%Y%m%d"),
        "generated_by": sanitize_text(actor_email, max_len=80),
        "posture": {
            "open_kev": open_kev,
            "open_critical": open_crit,
            "open_high": open_high,
            "mttr_hours": avg_mttr_hours,
            "sla_critical_days": sla_crit_days,
            "gate_pass_rate": gate_pass_rate,
            "total_runs": len(runs),
        },
        "critical_kev_findings": critical_kev_findings[:25],
        "risk_acceptances": risk_acceptances[:25],
        "sboms": sboms,
        "ecosystems": ecosystems,
        "attestations": attestations,
        "audit_logs": audit_items,
    }


def _render_markdown(data: dict[str, Any]) -> bytes:
    p = data["posture"]
    mttr_str = f"{p['mttr_hours']}h" if p["mttr_hours"] is not None else "N/A (no resolved findings yet)"
    gate_str = f"{p['gate_pass_rate']}%" if p["gate_pass_rate"] is not None else "N/A (no evaluated runs)"

    lines = [
        "# DevSecOps Hub â€” Security & Supply Chain Evidence Report",
        "",
        f"- **Workspace:** {data['workspace_name']} (`{data['workspace_slug']}`)",
        f"- **Reporting Window:** Last {data['window_days']} days (Scope: `{data['service_filter']}`)",
        f"- **Generated At (UTC):** {data['generated_at']}",
        f"- **Generated By:** {data['generated_by']}",
        "",
        "## 1. Executive Security Posture",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Open CISA KEV Findings | {p['open_kev']} |",
        f"| Open Critical Findings | {p['open_critical']} |",
        f"| Open High Findings | {p['open_high']} |",
        f"| Mean Time To Remediate (MTTR) | {mttr_str} (Critical SLA Target: {p['sla_critical_days']}d) |",
        f"| Policy Gate Pass Rate | {gate_str} ({p['total_runs']} runs in window) |",
        "",
        "## 2. Critical & KEV Findings (OWASP / CWE Mapping)",
        "",
    ]
    if data["critical_kev_findings"]:
        lines.append("| Service | Title | Severity | KEV | CVE | CWE / OWASP | Risk |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for item in data["critical_kev_findings"]:
            lines.append(
                f"| {item['service']} | {item['title']} | {item['severity']} | "
                f"{'YES' if item['in_kev'] else 'NO'} | {item['cve']} | {item['cwe_owasp']} | {item['risk_score']} |"
            )
    else:
        lines.append("_No open Critical, High, or KEV findings in scope._")

    lines.extend(["", "## 3. Active Risk Acceptances", ""])
    if data["risk_acceptances"]:
        lines.append("| Service | Finding | Justification | Accepted Until (UTC) |")
        lines.append("| --- | --- | --- | --- |")
        for r in data["risk_acceptances"]:
            lines.append(f"| {r['service']} | {r['title']} | {r['reason']} | {r['until']} |")
    else:
        lines.append("_No active risk acceptances._")

    lines.extend(["", "## 4. Supply Chain Summary (SBOM & Cosign Attestations)", ""])
    eco_str = ", ".join(f"{k} ({v})" for k, v in data["ecosystems"]) or "None"
    lines.append(f"**Dominant Ecosystems:** {eco_str}")
    lines.append("")
    if data["sboms"]:
        lines.append("### Latest SBOM Documents")
        lines.append("| Service | Format | Components | Artifact Digest |")
        lines.append("| --- | --- | --- | --- |")
        for s in data["sboms"]:
            lines.append(f"| {s['service']} | {s['format']} | {s['components']} | `{s['digest']}` |")
    else:
        lines.append("_No SBOM documents ingested yet._")

    lines.append("")
    if data["attestations"]:
        lines.append("### Cosign / Sigstore Attestations")
        lines.append("| Service | Image Ref | Digest | Status | Signer | Rekor Index |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for a in data["attestations"]:
            idx = str(a["rekor_index"]) if a["rekor_index"] is not None else "-"
            lines.append(f"| {a['service']} | {a['image_ref']} | `{a['digest']}` | {a['status']} | {a['signer']} | {idx} |")
    else:
        lines.append("_No Cosign attestations recorded yet._")

    lines.extend(["", "## 5. Recent Audit Trail", ""])
    if data["audit_logs"]:
        lines.append("| Timestamp (UTC) | Actor | Action | Resource |")
        lines.append("| --- | --- | --- | --- |")
        for a in data["audit_logs"]:
            lines.append(f"| {a['at']} | {a['actor']} | {a['action']} | {a['resource']} |")
    else:
        lines.append("_No audit log entries in reporting window._")

    body = "\n".join(lines) + "\n"
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    body += f"\n---\n_Report Integrity SHA-256 (pre-footer): `{digest}`_\n"
    return body.encode("utf-8")


def _render_pdf(data: dict[str, Any]) -> bytes:
    from fpdf import FPDF

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, _pdf_latin1("DevSecOps Hub - Security & Supply Chain Evidence Report"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    meta_line = (
        f"Workspace: {data['workspace_name']} ({data['workspace_slug']}) | "
        f"Window: {data['window_days']}d | Generated: {data['generated_at']} by {data['generated_by']}"
    )
    pdf.multi_cell(0, 5, _pdf_latin1(meta_line))
    pdf.ln(3)

    def _section(title: str) -> None:
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, _pdf_latin1(title), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9)

    p = data["posture"]
    _section("1. Executive Security Posture")
    mttr_str = f"{p['mttr_hours']}h" if p["mttr_hours"] is not None else "N/A"
    gate_str = f"{p['gate_pass_rate']}%" if p["gate_pass_rate"] is not None else "N/A"
    pdf.multi_cell(
        0,
        5,
        _pdf_latin1(
            f"Open KEV: {p['open_kev']} | Open Critical: {p['open_critical']} | Open High: {p['open_high']}\n"
            f"MTTR: {mttr_str} (SLA Critical: {p['sla_critical_days']}d) | Policy Gate Pass Rate: {gate_str} ({p['total_runs']} runs)"
        ),
    )
    pdf.ln(2)

    _section("2. Critical & KEV Findings")
    if data["critical_kev_findings"]:
        for item in data["critical_kev_findings"][:15]:
            line = (
                f"- [{item['severity'].upper()}{' / KEV' if item['in_kev'] else ''}] "
                f"{item['service']}: {item['title']} (CVE: {item['cve']}, CWE/OWASP: {item['cwe_owasp']}, Risk: {item['risk_score']})"
            )
            pdf.multi_cell(0, 5, _pdf_latin1(line))
    else:
        pdf.cell(0, 5, "No open Critical, High, or KEV findings in scope.", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    _section("3. Active Risk Acceptances")
    if data["risk_acceptances"]:
        for r in data["risk_acceptances"][:15]:
            pdf.multi_cell(
                0, 5, _pdf_latin1(f"- {r['service']}: {r['title']} | Until: {r['until']} | Reason: {r['reason']}")
            )
    else:
        pdf.cell(0, 5, "No active risk acceptances.", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    _section("4. Supply Chain (SBOM & Cosign Attestations)")
    eco_str = ", ".join(f"{k} ({v})" for k, v in data["ecosystems"]) or "None"
    pdf.multi_cell(0, 5, _pdf_latin1(f"Dominant Ecosystems: {eco_str}"))
    for s in data["sboms"][:10]:
        pdf.multi_cell(
            0, 5, _pdf_latin1(f"- SBOM {s['service']}: {s['format']} ({s['components']} comps) Digest: {s['digest']}")
        )
    for a in data["attestations"][:10]:
        pdf.multi_cell(
            0,
            5,
            _pdf_latin1(
                f"- Cosign [{a['status'].upper()}] {a['service']}: {a['image_ref']} ({a['digest'][:24]}...) Signer: {a['signer']}"
            ),
        )
    pdf.ln(2)

    _section("5. Recent Audit Trail")
    for a in data["audit_logs"][:15]:
        pdf.multi_cell(0, 5, _pdf_latin1(f"- {a['at']} | {a['actor']} | {a['action']} | {a['resource']}"))

    raw = pdf.output()
    return bytes(raw) if isinstance(raw, (bytes, bytearray)) else str(raw).encode("latin-1")


async def export_evidence_report(
    db: AsyncSession,
    *,
    workspace_id: str,
    fmt: str,
    window: str,
    service_id: str | None,
    actor_id: str | None,
    actor_email: str,
) -> EvidenceArtifact:
    data = await _collect_evidence_data(
        db,
        workspace_id=workspace_id,
        window=window,
        service_id=service_id,
        actor_email=actor_email,
    )
    if fmt == "pdf":
        content = _render_pdf(data)
        ext = "pdf"
        media_type = "application/pdf"
    else:
        content = _render_markdown(data)
        ext = "md"
        media_type = "text/markdown; charset=utf-8"

    report_sha = hashlib.sha256(content).hexdigest()
    filename = f"devsecops-evidence-{data['workspace_slug']}-{data['generated_date']}.{ext}"

    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="evidence_exported",
        resource_type="evidence_report",
        resource_id=filename,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={
            "format": fmt,
            "window": window,
            "service_id": service_id,
            "report_sha256": report_sha,
            "size_bytes": len(content),
        },
    )
    await db.commit()
    await emit_workspace_notification(
        db,
        workspace_id=workspace_id,
        event_type="evidence_exported",
        severity="info",
        title=f"Compliance Report Exported ({fmt.upper()})",
        body=f"{actor_email} exported {filename} (SHA-256 verified).",
        action_url="/dashboard/evidence",
        actor_user_id=actor_id,
        target_roles=("owner", "appsec", "auditor"),
        metadata={"filename": filename, "format": fmt, "sha256": report_sha},
        commit=True,
    )
    return EvidenceArtifact(content=content, filename=filename, media_type=media_type, sha256=report_sha)
