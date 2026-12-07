#!/usr/bin/env python3
"""Back up SARIF/SBOM objects referenced by the database.

The SQL dump does not contain object storage. This script reads storage keys from `scan_runs`
and `sbom_documents`, downloads each object through the configured InsForge adapter, and writes a
checksummed local manifest.

Usage:
  python scripts/backup_storage.py --out backups/storage
  python scripts/backup_storage.py --out backups/storage --limit 100
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import select

from app.core.database import dispose_engine, get_session_factory
from app.models.domain import SBOMDocument, ScanRun
from app.services.storage_service import InsforgeStorageAdapter, StorageError


def _safe_path(root: Path, bucket: str, key: str) -> Path:
    bucket_part = bucket.replace("/", "_").replace("\\", "_")[:128] or "bucket"
    key_part = key.replace("\\", "/").lstrip("/")
    if ".." in key_part.split("/"):
        raise ValueError(f"unsafe storage key: {key}")
    candidate = (root / bucket_part / key_part).resolve()
    root_resolved = root.resolve()
    if root_resolved != candidate and root_resolved not in candidate.parents:
        raise ValueError(f"unsafe storage path: {key}")
    return candidate


async def _collect() -> list[tuple[str, str]]:
    factory = get_session_factory()
    async with factory() as db:
        sarif = (
            await db.execute(
                select(ScanRun.sarif_storage_bucket, ScanRun.sarif_storage_key).where(
                    ScanRun.sarif_storage_key.is_not(None),
                    ScanRun.deleted_at.is_(None),
                )
            )
        ).all()
        sbom = (
            await db.execute(
                select(SBOMDocument.storage_bucket, SBOMDocument.storage_key).where(
                    SBOMDocument.storage_key.is_not(None),
                    SBOMDocument.deleted_at.is_(None),
                )
            )
        ).all()
    seen: set[tuple[str, str]] = set()
    out: list[tuple[str, str]] = []
    for bucket, key in [*sarif, *sbom]:
        if bucket and key and (bucket, key) not in seen:
            seen.add((bucket, key))
            out.append((str(bucket), str(key)))
    return out


async def backup(out: Path, limit: int | None) -> int:
    adapter = InsforgeStorageAdapter()
    if not adapter.is_configured:
        raise SystemExit("InsForge storage is not configured; set INSFORGE_URL and INSFORGE_SERVICE_KEY")
    objects = await _collect()
    if limit:
        objects = objects[:limit]
    out.mkdir(parents=True, exist_ok=True)
    manifest: list[dict[str, object]] = []
    for bucket, key in objects:
        try:
            data = await adapter.download_bytes(bucket=bucket, key=key)
        except StorageError as exc:
            manifest.append({"bucket": bucket, "key": key, "error": str(exc)})
            continue
        path = _safe_path(out, bucket, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        manifest.append(
            {
                "bucket": bucket,
                "key": key,
                "path": path.relative_to(out.resolve()).as_posix(),
                "size_bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    payload = {
        "version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "count": len(manifest),
        "objects": manifest,
    }
    (out / "manifest.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return len(manifest)


async def main_async(args: argparse.Namespace) -> None:
    try:
        count = await backup(Path(args.out), args.limit)
        print(f"objects={count} out={args.out}")
    finally:
        await dispose_engine()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="backups/storage")
    parser.add_argument("--limit", type=int, default=None)
    asyncio.run(main_async(parser.parse_args()))


if __name__ == "__main__":
    main()
