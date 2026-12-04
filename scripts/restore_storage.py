#!/usr/bin/env python3
"""Restore SARIF/SBOM objects from a backup_storage.py directory.

Usage:
  python scripts/restore_storage.py --from backups/storage
  python scripts/restore_storage.py --from backups/storage --dry-run
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.storage_service import InsforgeStorageAdapter, StorageError


async def restore(root: Path, dry_run: bool) -> int:
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(f"manifest not found: {manifest_path}")
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    objects = payload.get("objects") or []
    adapter = None if dry_run else InsforgeStorageAdapter()
    if adapter is not None and not adapter.is_configured:
        raise SystemExit("InsForge storage is not configured; set INSFORGE_URL and INSFORGE_SERVICE_KEY")
    restored = 0
    for item in objects:
        if item.get("error"):
            continue
        path = (root / str(item["path"])).resolve()
        root_resolved = root.resolve()
        if root_resolved != path and root_resolved not in path.parents:
            raise SystemExit(f"unsafe manifest path: {item['path']}")
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != item.get("sha256"):
            raise SystemExit(f"checksum mismatch: {path}")
        if dry_run:
            print(f"would_restore bucket={item['bucket']} key={item['key']} bytes={len(data)}")
        else:
            try:
                assert adapter is not None
                await adapter.upload_bytes(
                    bucket=str(item["bucket"]),
                    key=str(item["key"]),
                    data=data,
                    content_type="application/gzip" if str(item["key"]).endswith(".gz") else "application/json",
                )
            except StorageError as exc:
                raise SystemExit(f"restore failed for {item['key']}: {exc}") from exc
            print(f"restored bucket={item['bucket']} key={item['key']} bytes={len(data)}")
        restored += 1
    return restored


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--from", dest="source", default="backups/storage")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    count = asyncio.run(restore(Path(args.source), args.dry_run))
    print(f"objects={count} dry_run={args.dry_run}")


if __name__ == "__main__":
    main()
