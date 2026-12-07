import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import threading

import pytest

from app.core.config import settings
from app.services.storage_service import InsforgeStorageAdapter, StorageError

ROOT_DIR = Path(__file__).resolve().parents[2]


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.asyncio
async def test_storage_stub_backup_wipe_and_restore_roundtrip(tmp_path: Path):
    stub_path = ROOT_DIR / "scripts" / "dev" / "storage_stub.py"
    assert stub_path.is_file(), "scripts/dev/storage_stub.py missing"
    stub_mod = _load_module("storage_stub", stub_path)
    restore_mod = _load_module("restore_storage", ROOT_DIR / "scripts" / "restore_storage.py")

    storage_root = tmp_path / "stub_objects"
    backup_dir = tmp_path / "backup_out"
    storage_root.mkdir()
    backup_dir.mkdir()

    server = stub_mod.create_server("127.0.0.1", 0, storage_root, service_key="stub-test-key")
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    prev_url = settings.insforge_url
    prev_key = settings.insforge_service_key
    settings.insforge_url = f"http://127.0.0.1:{port}"
    settings.insforge_service_key = "stub-test-key"
    try:
        adapter = InsforgeStorageAdapter()
        payload_a = b'{"runs":[{"tool":{"driver":{"name":"semgrep"}}}]}'
        payload_b = b'{"bomFormat":"CycloneDX","specVersion":"1.5"}'
        objects = [
            ("sarif-archives", "ws1/svc1/run1/semgrep.sarif.gz", payload_a),
            ("sarif-archives", "ws1/svc1/sbom1/cdx.json", payload_b),
        ]

        for bucket, key, data in objects:
            await adapter.upload_bytes(bucket=bucket, key=key, data=data)

        # Back up objects to local manifest
        manifest_entries = []
        for bucket, key, _expected in objects:
            downloaded = await adapter.download_bytes(bucket=bucket, key=key)
            target = backup_dir / bucket / key
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(downloaded)
            manifest_entries.append(
                {
                    "bucket": bucket,
                    "key": key,
                    "path": str(target.relative_to(backup_dir)),
                    "size_bytes": len(downloaded),
                    "sha256": hashlib.sha256(downloaded).hexdigest(),
                }
            )
        (backup_dir / "manifest.json").write_text(
            json.dumps({"version": 1, "count": len(manifest_entries), "objects": manifest_entries}),
            encoding="utf-8",
        )

        # Simulate complete object storage loss
        shutil.rmtree(storage_root)
        storage_root.mkdir()
        with pytest.raises(StorageError):
            await adapter.download_bytes(bucket="sarif-archives", key="ws1/svc1/run1/semgrep.sarif.gz")

        # Dry-run verify, then restore
        dry_count = await restore_mod.restore(backup_dir, dry_run=True)
        assert dry_count == 2
        restored_count = await restore_mod.restore(backup_dir, dry_run=False)
        assert restored_count == 2

        # Verify checksums after restore
        for bucket, key, expected in objects:
            got = await adapter.download_bytes(bucket=bucket, key=key)
            assert hashlib.sha256(got).hexdigest() == hashlib.sha256(expected).hexdigest()
    finally:
        settings.insforge_url = prev_url
        settings.insforge_service_key = prev_key
        server.shutdown()
        server.server_close()
