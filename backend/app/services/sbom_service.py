from dataclasses import dataclass, field
import gzip
import hashlib
import json
import re
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import case, desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.domain import Finding, SBOMComponent, SBOMDocument, Service, ThreatIntelCache
from app.services.audit_service import append_audit_log
from app.services.storage_service import StorageError, _clean_segment, get_storage_adapter

_CVE_RE = re.compile(r"^CVE-\d{4}-\d{4,}$", re.IGNORECASE)
_PURL_ECOSYSTEM_RE = re.compile(r"^pkg:([a-zA-Z0-9.+-]+)/")


class SBOMPayloadTooLargeError(ValueError):
    pass


@dataclass
class ParsedComponent:
    name: str
    version: str = ""
    purl: str = ""
    cpe: str | None = None
    ecosystem: str = "unknown"
    supplier: str | None = None
    license_expression: str | None = None
    sha256_hash: str | None = None
    is_direct: bool = True
    dependency_refs: list[str] = field(default_factory=list)
    bom_ref: str = ""


@dataclass
class ParsedSBOM:
    fmt: str
    spec_version: str
    serial_number_or_namespace: str
    tool_name: str
    tool_version: str
    components: list[ParsedComponent]
    vulnerabilities: list[dict[str, Any]]


def parse_ecosystem_from_purl(purl: str | None) -> str:
    if not purl:
        return "unknown"
    m = _PURL_ECOSYSTEM_RE.match(purl.strip())
    return m.group(1).lower() if m else "unknown"


def _extract_cdx_license(comp: dict[str, Any]) -> str | None:
    raw_licenses = comp.get("licenses") or []
    parts: list[str] = []
    for entry in raw_licenses:
        if not isinstance(entry, dict):
            continue
        if entry.get("expression"):
            parts.append(str(entry["expression"]).strip())
        elif isinstance(entry.get("license"), dict):
            lic = entry["license"]
            val = lic.get("id") or lic.get("name")
            if val:
                parts.append(str(val).strip())
    return " OR ".join(dict.fromkeys(parts)) if parts else None


def _extract_cdx_sha256(comp: dict[str, Any]) -> str | None:
    for h in comp.get("hashes") or []:
        if isinstance(h, dict) and str(h.get("alg", "")).upper().replace("-", "") == "SHA256":
            content = str(h.get("content", "")).strip()
            if content:
                return content
    return None


def _parse_cyclonedx(sbom: dict[str, Any]) -> ParsedSBOM:
    spec_version = str(sbom.get("specVersion", "")).strip()
    serial = str(sbom.get("serialNumber", "")).strip()
    meta = sbom.get("metadata") or {}
    tool_name, tool_version = "", ""
    tools = meta.get("tools")
    if isinstance(tools, list) and tools:
        first = tools[0]
        if isinstance(first, dict):
            tool_name = str(first.get("name", "")).strip()
            tool_version = str(first.get("version", "")).strip()
    elif isinstance(tools, dict):
        t_comps = tools.get("components") or tools.get("services") or []
        if t_comps and isinstance(t_comps[0], dict):
            tool_name = str(t_comps[0].get("name", "")).strip()
            tool_version = str(t_comps[0].get("version", "")).strip()

    dep_map: dict[str, list[str]] = {}
    transitive_refs: set[str] = set()
    root_ref = str((meta.get("component") or {}).get("bom-ref", "")).strip()
    direct_refs: set[str] = set()
    for dep in sbom.get("dependencies") or []:
        if not isinstance(dep, dict):
            continue
        ref = str(dep.get("ref", "")).strip()
        depends_on = [str(x).strip() for x in (dep.get("dependsOn") or []) if str(x).strip()]
        if ref:
            dep_map[ref] = depends_on
            if root_ref and ref == root_ref:
                direct_refs.update(depends_on)
            else:
                transitive_refs.update(depends_on)

    components: list[ParsedComponent] = []
    for comp in sbom.get("components") or []:
        if not isinstance(comp, dict):
            continue
        name = str(comp.get("name", "")).strip()
        if not name:
            continue
        purl = str(comp.get("purl", "")).strip()
        bom_ref = str(comp.get("bom-ref", "")).strip() or purl or name
        supplier_obj = comp.get("supplier")
        supplier = str(supplier_obj.get("name", "")).strip() if isinstance(supplier_obj, dict) else None
        is_direct = (bom_ref in direct_refs) if direct_refs else (bom_ref not in transitive_refs)
        components.append(
            ParsedComponent(
                name=name,
                version=str(comp.get("version", "")).strip(),
                purl=purl,
                cpe=str(comp.get("cpe")).strip() if comp.get("cpe") else None,
                ecosystem=parse_ecosystem_from_purl(purl),
                supplier=supplier or None,
                license_expression=_extract_cdx_license(comp),
                sha256_hash=_extract_cdx_sha256(comp),
                is_direct=is_direct,
                dependency_refs=dep_map.get(bom_ref, []),
                bom_ref=bom_ref,
            )
        )

    vulns = [v for v in (sbom.get("vulnerabilities") or []) if isinstance(v, dict)]
    return ParsedSBOM(
        fmt="cyclonedx",
        spec_version=spec_version,
        serial_number_or_namespace=serial,
        tool_name=tool_name,
        tool_version=tool_version,
        components=components,
        vulnerabilities=vulns,
    )


def _parse_spdx(sbom: dict[str, Any]) -> ParsedSBOM:
    spec_version = str(sbom.get("spdxVersion", "")).replace("SPDX-", "").strip()
    namespace = str(sbom.get("documentNamespace", "")).strip()
    tool_name, tool_version = "", ""
    for creator in (sbom.get("creationInfo") or {}).get("creators") or []:
        c_str = str(creator).strip()
        if c_str.lower().startswith("tool:"):
            raw_tool = c_str.split(":", 1)[1].strip()
            if "-" in raw_tool:
                tool_name, tool_version = raw_tool.rsplit("-", 1)
            else:
                tool_name = raw_tool
            break

    dep_map: dict[str, list[str]] = {}
    described_ids: set[str] = set()
    direct_ids: set[str] = set()
    for rel in sbom.get("relationships") or []:
        if not isinstance(rel, dict):
            continue
        rtype = str(rel.get("relationshipType", "")).upper()
        src = str(rel.get("spdxElementId", "")).strip()
        dst = str(rel.get("relatedSpdxElement", "")).strip()
        if rtype == "DESCRIBES" and dst:
            described_ids.add(dst)
        elif rtype == "DEPENDS_ON" and src and dst:
            dep_map.setdefault(src, []).append(dst)
            if src in described_ids:
                direct_ids.add(dst)

    components: list[ParsedComponent] = []
    for pkg in sbom.get("packages") or []:
        if not isinstance(pkg, dict):
            continue
        name = str(pkg.get("name", "")).strip()
        if not name:
            continue
        spdx_id = str(pkg.get("SPDXID", "")).strip()
        purl, cpe = "", None
        for ext in pkg.get("externalRefs") or []:
            if not isinstance(ext, dict):
                continue
            ref_type = str(ext.get("referenceType", "")).lower()
            locator = str(ext.get("referenceLocator", "")).strip()
            if ref_type == "purl" and locator:
                purl = locator
            elif "cpe" in ref_type and locator:
                cpe = locator
        sha256_hash = None
        for chk in pkg.get("checksums") or []:
            if isinstance(chk, dict) and str(chk.get("algorithm", "")).upper() == "SHA256":
                sha256_hash = str(chk.get("checksumValue", "")).strip() or None
                break
        lic = pkg.get("licenseConcluded") or pkg.get("licenseDeclared")
        if lic in {"NOASSERTION", "NONE", ""}:
            lic = None
        supplier = pkg.get("supplier")
        if supplier in {"NOASSERTION", "NONE", ""}:
            supplier = None
        is_direct = (spdx_id in direct_ids) if direct_ids else True
        components.append(
            ParsedComponent(
                name=name,
                version=str(pkg.get("versionInfo", "")).strip(),
                purl=purl,
                cpe=cpe,
                ecosystem=parse_ecosystem_from_purl(purl),
                supplier=str(supplier).strip() if supplier else None,
                license_expression=str(lic).strip() if lic else None,
                sha256_hash=sha256_hash,
                is_direct=is_direct,
                dependency_refs=dep_map.get(spdx_id, []),
                bom_ref=spdx_id or name,
            )
        )

    return ParsedSBOM(
        fmt="spdx",
        spec_version=spec_version,
        serial_number_or_namespace=namespace,
        tool_name=tool_name,
        tool_version=tool_version,
        components=components,
        vulnerabilities=[],
    )


def parse_sbom_document(sbom: dict[str, Any]) -> ParsedSBOM:
    if str(sbom.get("bomFormat", "")).strip() == "CycloneDX":
        return _parse_cyclonedx(sbom)
    if str(sbom.get("spdxVersion", "")).strip().startswith("SPDX-2."):
        return _parse_spdx(sbom)
    raise ValueError("Unsupported SBOM format; expected CycloneDX (1.4-1.7) or SPDX 2.x JSON")


async def _resolve_or_create_service(db: AsyncSession, workspace_id: str, service_ref: str) -> Service:
    ref = service_ref.strip()
    svc: Service | None = None
    try:
        UUID(ref)
        svc = (
            await db.execute(
                select(Service).where(Service.id == ref, Service.workspace_id == workspace_id)
            )
        ).scalar_one_or_none()
    except ValueError:
        pass
    if svc is None:
        svc = (
            await db.execute(
                select(Service).where(Service.workspace_id == workspace_id, Service.name == ref)
            )
        ).scalar_one_or_none()
    if svc is None:
        try:
            async with db.begin_nested():
                svc = Service(id=str(uuid4()), workspace_id=workspace_id, name=ref)
                db.add(svc)
                await db.flush()
        except IntegrityError:
            svc = (
                await db.execute(
                    select(Service).where(Service.workspace_id == workspace_id, Service.name == ref)
                )
            ).scalar_one()
    return svc


async def ingest_sbom_document(
    db: AsyncSession,
    *,
    workspace_id: str,
    service_id: str,
    sbom: dict[str, Any],
    artifact_digest: str = "",
    git_sha: str = "",
    scan_run_id: str | None = None,
    actor_id: str | None = None,
    actor_email: str | None = None,
) -> dict[str, Any]:
    raw_bytes = json.dumps(sbom, separators=(",", ":"), sort_keys=True).encode("utf-8")
    if len(raw_bytes) > settings.max_sbom_upload_bytes:
        raise SBOMPayloadTooLargeError(
            f"SBOM payload exceeds maximum allowed size ({settings.max_sbom_upload_bytes} bytes)"
        )

    parsed = parse_sbom_document(sbom)
    service = await _resolve_or_create_service(db, workspace_id, service_id)
    doc_id = str(uuid4())
    gz_bytes = gzip.compress(raw_bytes, compresslevel=6, mtime=0)
    doc_sha256 = hashlib.sha256(gz_bytes).hexdigest()

    storage_bucket: str | None = None
    storage_key: str | None = None
    try:
        adapter = get_storage_adapter()
        bucket = getattr(adapter, "bucket", settings.insforge_storage_bucket or "sarif-archives")
        ws_seg = _clean_segment(workspace_id, "ws")
        svc_seg = _clean_segment(service.id, "svc")
        key = f"{ws_seg}/{svc_seg}/sbom/{doc_id}/{parsed.fmt}.sbom.json.gz"
        await adapter.upload_bytes(bucket=bucket, key=key, data=gz_bytes, content_type="application/gzip")
        storage_bucket, storage_key = bucket, key
    except (StorageError, Exception):
        storage_bucket, storage_key = None, None

    doc = SBOMDocument(
        id=doc_id,
        workspace_id=workspace_id,
        service_id=service.id,
        scan_run_id=scan_run_id,
        format=parsed.fmt,
        spec_version=parsed.spec_version,
        serial_number_or_namespace=parsed.serial_number_or_namespace,
        tool_name=parsed.tool_name,
        tool_version=parsed.tool_version,
        artifact_digest=artifact_digest.strip(),
        git_sha=git_sha.strip(),
        component_count=len(parsed.components),
        storage_bucket=storage_bucket,
        storage_key=storage_key,
        document_sha256=doc_sha256,
    )
    db.add(doc)
    await db.flush()

    for c in parsed.components:
        db.add(
            SBOMComponent(
                id=str(uuid4()),
                workspace_id=workspace_id,
                sbom_document_id=doc.id,
                service_id=service.id,
                name=c.name,
                version=c.version,
                purl=c.purl,
                cpe=c.cpe,
                ecosystem=c.ecosystem,
                supplier=c.supplier,
                license_expression=c.license_expression,
                sha256_hash=c.sha256_hash,
                is_direct=c.is_direct,
                dependency_refs=c.dependency_refs,
            )
        )

    # Correlate embedded CycloneDX vulnerabilities with threat_intel_cache
    correlated_vulns: list[dict[str, Any]] = []
    cve_ids = [
        str(v.get("id", "")).upper()
        for v in parsed.vulnerabilities
        if _CVE_RE.match(str(v.get("id", "")).strip())
    ]
    if cve_ids:
        ti_rows = (
            await db.execute(select(ThreatIntelCache).where(ThreatIntelCache.cve_id.in_(cve_ids)))
        ).scalars().all()
        ti_map = {row.cve_id: row for row in ti_rows}
        for v in parsed.vulnerabilities:
            vid = str(v.get("id", "")).upper().strip()
            if not _CVE_RE.match(vid):
                continue
            ti = ti_map.get(vid)
            correlated_vulns.append(
                {
                    "cve_id": vid,
                    "epss_score": float(ti.epss_score) if ti else 0.0,
                    "in_kev": bool(ti.in_kev) if ti else False,
                    "affects": [a.get("ref") for a in (v.get("affects") or []) if isinstance(a, dict)],
                }
            )

    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="sbom.ingested",
        resource_type="sbom_document",
        resource_id=doc.id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={
            "service_id": service.id,
            "format": parsed.fmt,
            "spec_version": parsed.spec_version,
            "component_count": len(parsed.components),
            "artifact_digest": doc.artifact_digest,
        },
    )
    await db.commit()
    return {
        "id": doc.id,
        "workspace_id": doc.workspace_id,
        "service_id": service.id,
        "service_name": service.name,
        "format": doc.format,
        "spec_version": doc.spec_version,
        "tool_name": doc.tool_name,
        "tool_version": doc.tool_version,
        "artifact_digest": doc.artifact_digest,
        "git_sha": doc.git_sha,
        "component_count": doc.component_count,
        "document_sha256": doc.document_sha256,
        "archived": bool(storage_key),
        "correlated_vulnerabilities": correlated_vulns,
        "created_at": doc.created_at.isoformat() if doc.created_at else None,
    }


async def list_sbom_documents_db(
    db: AsyncSession,
    workspace_id: str,
    *,
    service_id: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    stmt = (
        select(SBOMDocument, Service.name)
        .join(Service, Service.id == SBOMDocument.service_id)
        .where(
            SBOMDocument.workspace_id == workspace_id,
            SBOMDocument.deleted_at.is_(None),
            Service.deleted_at.is_(None),
        )
        .order_by(desc(SBOMDocument.created_at))
        .limit(limit)
    )
    if service_id:
        stmt = stmt.where(SBOMDocument.service_id == service_id)
    rows = (await db.execute(stmt)).all()
    return [
        {
            "id": doc.id,
            "workspace_id": doc.workspace_id,
            "service_id": doc.service_id,
            "service_name": svc_name,
            "scan_run_id": doc.scan_run_id,
            "format": doc.format,
            "spec_version": doc.spec_version,
            "serial_number_or_namespace": doc.serial_number_or_namespace,
            "tool_name": doc.tool_name,
            "tool_version": doc.tool_version,
            "artifact_digest": doc.artifact_digest,
            "git_sha": doc.git_sha,
            "component_count": doc.component_count,
            "document_sha256": doc.document_sha256,
            "created_at": doc.created_at.isoformat() if doc.created_at else None,
        }
        for doc, svc_name in rows
    ]


async def get_sbom_document_detail_db(
    db: AsyncSession, workspace_id: str, document_id: str
) -> dict[str, Any]:
    row = (
        await db.execute(
            select(SBOMDocument, Service.name)
            .join(Service, Service.id == SBOMDocument.service_id)
            .where(
                SBOMDocument.id == document_id,
                SBOMDocument.workspace_id == workspace_id,
                SBOMDocument.deleted_at.is_(None),
                Service.deleted_at.is_(None),
            )
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="SBOM document not found")
    doc, svc_name = row
    comps = (
        await db.execute(
            select(SBOMComponent)
            .where(SBOMComponent.sbom_document_id == doc.id, SBOMComponent.workspace_id == workspace_id)
            .order_by(SBOMComponent.name.asc())
        )
    ).scalars().all()
    return {
        "id": doc.id,
        "workspace_id": doc.workspace_id,
        "service_id": doc.service_id,
        "service_name": svc_name,
        "format": doc.format,
        "spec_version": doc.spec_version,
        "serial_number_or_namespace": doc.serial_number_or_namespace,
        "tool_name": doc.tool_name,
        "tool_version": doc.tool_version,
        "artifact_digest": doc.artifact_digest,
        "git_sha": doc.git_sha,
        "component_count": doc.component_count,
        "document_sha256": doc.document_sha256,
        "created_at": doc.created_at.isoformat() if doc.created_at else None,
        "components": [
            {
                "id": c.id,
                "name": c.name,
                "version": c.version,
                "purl": c.purl,
                "cpe": c.cpe,
                "ecosystem": c.ecosystem,
                "supplier": c.supplier,
                "license_expression": c.license_expression,
                "sha256_hash": c.sha256_hash,
                "is_direct": c.is_direct,
                "dependency_refs": list(c.dependency_refs or []),
            }
            for c in comps
        ],
    }


async def search_sbom_cross_service_db(
    db: AsyncSession,
    workspace_id: str,
    *,
    q: str | None = None,
    ecosystem: str | None = None,
    license_filter: str | None = None,
    service_id: str | None = None,
    kev_only: bool = False,
    limit: int = 100,
) -> dict[str, Any]:
    query = (q or "").strip()

    # CVE-centric cross-service correlation mode
    if query and _CVE_RE.match(query):
        cve_upper = query.upper()
        ti = await db.get(ThreatIntelCache, cve_upper)
        f_stmt = (
            select(Finding, Service.name)
            .join(Service, Service.id == Finding.service_id)
            .where(Finding.workspace_id == workspace_id, func.upper(Finding.cve_id) == cve_upper)
        )
        if service_id:
            f_stmt = f_stmt.where(Finding.service_id == service_id)
        if kev_only:
            f_stmt = f_stmt.where(Finding.in_kev.is_(True))
        finding_rows = (await db.execute(f_stmt)).all()

        items: list[dict[str, Any]] = []
        for f, svc_name in finding_rows:
            latest_doc = (
                await db.execute(
                    select(SBOMDocument)
                    .where(SBOMDocument.workspace_id == workspace_id, SBOMDocument.service_id == f.service_id)
                    .order_by(desc(SBOMDocument.created_at))
                    .limit(1)
                )
            ).scalar_one_or_none()
            comp_row: SBOMComponent | None = None
            if latest_doc is not None:
                comp_stmt = select(SBOMComponent).where(
                    SBOMComponent.workspace_id == workspace_id,
                    SBOMComponent.sbom_document_id == latest_doc.id,
                )
                if ecosystem:
                    comp_stmt = comp_stmt.where(SBOMComponent.ecosystem == ecosystem.lower())
                comp_row = (await db.execute(comp_stmt.limit(1))).scalar_one_or_none()
            items.append(
                {
                    "match_type": "cve",
                    "cve_id": cve_upper,
                    "finding_id": f.id,
                    "service_id": f.service_id,
                    "service_name": svc_name,
                    "component_name": comp_row.name if comp_row else f.rule_id,
                    "version": comp_row.version if comp_row else "",
                    "purl": comp_row.purl if comp_row else "",
                    "ecosystem": comp_row.ecosystem if comp_row else "unknown",
                    "license_expression": comp_row.license_expression if comp_row else None,
                    "artifact_digest": latest_doc.artifact_digest if latest_doc else "",
                    "epss_score": float(ti.epss_score) if ti else float(f.epss_score or 0.0),
                    "in_kev": bool(ti.in_kev) if ti else bool(f.in_kev),
                    "severity": f.severity,
                    "triage_status": f.triage_status,
                }
            )
        return {"mode": "cve", "query": cve_upper, "total": len(items), "items": items}

    # Package / PURL / Ecosystem / License cross-service search
    stmt = (
        select(SBOMComponent, SBOMDocument, Service.name)
        .join(SBOMDocument, SBOMDocument.id == SBOMComponent.sbom_document_id)
        .join(Service, Service.id == SBOMComponent.service_id)
        .where(SBOMComponent.workspace_id == workspace_id)
    )
    if query:
        like = f"%{query.lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(SBOMComponent.name).like(like),
                func.lower(SBOMComponent.purl).like(like),
                func.lower(SBOMComponent.version).like(like),
            )
        )
    if ecosystem:
        stmt = stmt.where(SBOMComponent.ecosystem == ecosystem.strip().lower())
    if license_filter:
        stmt = stmt.where(func.lower(SBOMComponent.license_expression).like(f"%{license_filter.strip().lower()}%"))
    if service_id:
        stmt = stmt.where(SBOMComponent.service_id == service_id)
    stmt = stmt.order_by(SBOMComponent.name.asc(), SBOMComponent.version.asc()).limit(limit)
    rows = (await db.execute(stmt)).all()

    svc_ids = list({c.service_id for c, _, _ in rows})
    kev_svc_map: dict[str, tuple[bool, float]] = {}
    if svc_ids:
        f_stats = (
            await db.execute(
                select(
                    Finding.service_id,
                    func.max(Finding.epss_score),
                    func.sum(case((Finding.in_kev.is_(True), 1), else_=0)),
                )
                .where(Finding.workspace_id == workspace_id, Finding.service_id.in_(svc_ids), Finding.triage_status == "open")
                .group_by(Finding.service_id)
            )
        ).all()
        for sid, max_epss, kev_sum in f_stats:
            kev_svc_map[sid] = (bool(kev_sum and int(kev_sum) > 0), float(max_epss or 0.0))

    items = []
    for comp, doc, svc_name in rows:
        has_kev, max_epss = kev_svc_map.get(comp.service_id, (False, 0.0))
        if kev_only and not has_kev:
            continue
        items.append(
            {
                "match_type": "component",
                "component_id": comp.id,
                "sbom_document_id": doc.id,
                "service_id": comp.service_id,
                "service_name": svc_name,
                "component_name": comp.name,
                "version": comp.version,
                "purl": comp.purl,
                "ecosystem": comp.ecosystem,
                "license_expression": comp.license_expression,
                "is_direct": comp.is_direct,
                "artifact_digest": doc.artifact_digest,
                "epss_score": max_epss,
                "in_kev": has_kev,
            }
        )
    return {"mode": "package", "query": query, "total": len(items), "items": items}
