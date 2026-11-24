from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.domain import ThreatIntelCache
from app.services.rbvm import fetch_cisa_kev_set, fetch_epss_scores


def _is_postgres(db: AsyncSession) -> bool:
    bind = db.get_bind()
    return bind is not None and bind.dialect.name == "postgresql"


async def bulk_upsert_threat_intel(
    db: AsyncSession,
    entries: list[dict[str, Any]],
    *,
    commit: bool = True,
) -> int:
    if not entries:
        return 0

    now = datetime.now(timezone.utc)
    normalized: dict[str, dict[str, Any]] = {}
    for item in entries:
        cve = str(item.get("cve_id") or "").strip().upper()
        if not cve:
            continue
        normalized[cve] = {
            "cve_id": cve,
            "epss_score": float(item.get("epss_score") or 0.0),
            "epss_percentile": item.get("epss_percentile"),
            "in_kev": bool(item.get("in_kev", False)),
            "kev_date_added": item.get("kev_date_added"),
            "kev_due_date": item.get("kev_due_date"),
            "fetched_at": now,
            "updated_at": now,
        }

    rows = list(normalized.values())
    if not rows:
        return 0

    if _is_postgres(db):
        stmt = pg_insert(ThreatIntelCache).values(rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=[ThreatIntelCache.cve_id],
            set_={
                "epss_score": stmt.excluded.epss_score,
                "epss_percentile": stmt.excluded.epss_percentile,
                "in_kev": stmt.excluded.in_kev,
                "kev_date_added": stmt.excluded.kev_date_added,
                "kev_due_date": stmt.excluded.kev_due_date,
                "fetched_at": func.now(),
                "updated_at": func.now(),
            },
        )
    else:
        stmt = sqlite_insert(ThreatIntelCache).values(rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=[ThreatIntelCache.cve_id],
            set_={
                "epss_score": stmt.excluded.epss_score,
                "epss_percentile": stmt.excluded.epss_percentile,
                "in_kev": stmt.excluded.in_kev,
                "kev_date_added": stmt.excluded.kev_date_added,
                "kev_due_date": stmt.excluded.kev_due_date,
                "fetched_at": now,
                "updated_at": now,
            },
        )

    await db.execute(stmt)
    if commit:
        await db.commit()
    return len(rows)


async def enrich_cves_batch(
    db: AsyncSession, cves: list[str]
) -> dict[str, dict[str, Any]]:
    """Single batch query for CVE threat intel (zero N+1 queries)."""
    unique = sorted({c.strip().upper() for c in cves if c and c.strip()})
    if not unique:
        return {}

    stmt = select(ThreatIntelCache).where(ThreatIntelCache.cve_id.in_(unique))
    rows = (await db.execute(stmt)).scalars().all()
    return {
        r.cve_id.upper(): {
            "epss_score": float(r.epss_score or 0.0),
            "epss_percentile": float(r.epss_percentile) if r.epss_percentile is not None else None,
            "in_kev": bool(r.in_kev),
            "kev_due_date": r.kev_due_date.isoformat() if isinstance(r.kev_due_date, date) else r.kev_due_date,
        }
        for r in rows
    }


async def sync_threat_intel_feeds(
    db: AsyncSession, *, extra_cves: list[str] | None = None
) -> dict[str, Any]:
    kev_set = await fetch_cisa_kev_set()
    target_cves = sorted(kev_set | {c.upper() for c in (extra_cves or []) if c})
    epss_map: dict[str, float] = {}
    # Chunk FIRST EPSS API requests to stay within URL length limits
    for i in range(0, len(target_cves), 100):
        chunk = target_cves[i : i + 100]
        try:
            epss_map.update(await fetch_epss_scores(chunk))
        except Exception:
            continue

    entries = [
        {
            "cve_id": cve,
            "epss_score": epss_map.get(cve, 0.0),
            "in_kev": cve in kev_set,
        }
        for cve in target_cves
    ]
    upserted = await bulk_upsert_threat_intel(db, entries, commit=True)
    return {"upserted_count": upserted, "kev_count": len(kev_set)}
