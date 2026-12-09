import asyncio
from dataclasses import dataclass
import gzip
import hashlib
import json
import os
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx

from app.core.config import settings
from app.services.s3_storage_adapter import S3StorageAdapter
from app.services.storage_keys import (
    VALID_STORAGE_PROVIDERS,
    StorageError,
    clean_storage_segment,
    validate_storage_object_key,
    validate_storage_provider,
)

_clean_segment = clean_storage_segment

__all__ = [
    "VALID_STORAGE_PROVIDERS",
    "ArchivedSarifMeta",
    "CompressedSarif",
    "InsforgeStorageAdapter",
    "LocalFilesystemStorageAdapter",
    "S3StorageAdapter",
    "SarifPayloadTooLargeError",
    "StorageError",
    "archive_sarif_for_run",
    "build_sarif_object_key",
    "compress_sarif_payload",
    "get_storage_adapter",
    "set_storage_adapter_override",
    "validate_storage_object_key",
    "validate_storage_provider",
]


class SarifPayloadTooLargeError(ValueError):
    pass


@dataclass(frozen=True)
class CompressedSarif:
    data: bytes
    sha256: str
    size_bytes: int


@dataclass(frozen=True)
class ArchivedSarifMeta:
    bucket: str
    key: str
    sha256: str
    size_bytes: int


def build_sarif_object_key(
    *, workspace_id: str, service_id: str, scan_run_id: str, scanner_name: str
) -> str:
    ws = clean_storage_segment(workspace_id, "ws")
    svc = clean_storage_segment(service_id, "svc")
    run = clean_storage_segment(scan_run_id, "run")
    scanner = clean_storage_segment(scanner_name.lower(), "sarif")
    return validate_storage_object_key(f"{ws}/{svc}/{run}/{scanner}.sarif.gz")


def compress_sarif_payload(sarif: dict[str, Any], *, max_bytes: int | None = None) -> CompressedSarif:
    limit = settings.max_sarif_upload_bytes if max_bytes is None else max_bytes
    raw_bytes = json.dumps(sarif, separators=(",", ":"), sort_keys=True).encode("utf-8")
    if len(raw_bytes) > limit:
        raise SarifPayloadTooLargeError(
            f"SARIF payload exceeds maximum allowed size ({limit} bytes)"
        )
    gz_bytes = gzip.compress(raw_bytes, compresslevel=6, mtime=0)
    if len(gz_bytes) > limit:
        raise SarifPayloadTooLargeError(
            f"Compressed SARIF archive exceeds maximum allowed size ({limit} bytes)"
        )
    digest = hashlib.sha256(gz_bytes).hexdigest()
    return CompressedSarif(data=gz_bytes, sha256=digest, size_bytes=len(gz_bytes))


class InsforgeStorageAdapter:
    """Optional server-side adapter for InsForge Private Storage REST API."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        service_key: str | None = None,
        bucket: str | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.base_url = (base_url if base_url is not None else settings.insforge_url).rstrip("/")
        self.service_key = (
            service_key
            if service_key is not None
            else (settings.insforge_service_key or settings.insforge_service_role_key)
        ).strip()
        self.bucket = (bucket or settings.insforge_storage_bucket or "sarif-archives").strip()
        self.timeout = timeout

    @property
    def is_configured(self) -> bool:
        return bool(self.base_url and self.service_key)

    def _auth_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.service_key}",
            "apikey": self.service_key,
        }

    def _object_url(self, bucket: str, key: str) -> str:
        clean_key = validate_storage_object_key(key)
        return f"{self.base_url}/api/storage/buckets/{bucket}/objects/{clean_key}"

    async def upload_bytes(
        self, *, bucket: str, key: str, data: bytes, content_type: str = "application/gzip"
    ) -> None:
        if not self.is_configured:
            raise StorageError("InsForge Storage server credentials are not configured")
        url = self._object_url(bucket, key)
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.put(
                    url,
                    content=data,
                    headers={**self._auth_headers(), "Content-Type": content_type},
                )
                resp.raise_for_status()
        except httpx.TimeoutException as exc:
            raise StorageError("Storage upload timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise StorageError(f"Storage upload failed (HTTP {exc.response.status_code})") from exc
        except httpx.HTTPError as exc:
            raise StorageError("Storage endpoint unreachable") from exc

    async def download_bytes(self, *, bucket: str, key: str) -> bytes:
        if not self.is_configured:
            raise StorageError("InsForge Storage server credentials are not configured")
        url = self._object_url(bucket, key)
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(url, headers=self._auth_headers())
                if resp.status_code == 404:
                    raise StorageError("Storage object not found (HTTP 404)")
                resp.raise_for_status()
                return resp.content
        except StorageError:
            raise
        except httpx.TimeoutException as exc:
            raise StorageError("Storage download timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise StorageError(f"Storage download failed (HTTP {exc.response.status_code})") from exc
        except httpx.HTTPError as exc:
            raise StorageError("Storage endpoint unreachable") from exc

    async def delete_object(self, *, bucket: str, key: str) -> None:
        if not self.is_configured:
            raise StorageError("InsForge Storage server credentials are not configured")
        url = self._object_url(bucket, key)
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.delete(url, headers=self._auth_headers())
                if resp.status_code == 404:
                    return
                resp.raise_for_status()
        except httpx.TimeoutException as exc:
            raise StorageError("Storage delete timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise StorageError(f"Storage delete failed (HTTP {exc.response.status_code})") from exc
        except httpx.HTTPError as exc:
            raise StorageError("Storage endpoint unreachable") from exc

    async def health(self) -> dict[str, Any]:
        return {"provider": "insforge", "ok": self.is_configured, "bucket": self.bucket}


class LocalFilesystemStorageAdapter:
    """Self-hosted atomic filesystem adapter with read-time SHA-256 verification."""

    def __init__(self, *, root_dir: str | None = None, bucket: str | None = None) -> None:
        raw_root = (
            root_dir if root_dir is not None else settings.resolved_storage_local_path
        ).strip()
        self.root = Path(raw_root or "/var/lib/devsecops-hub/storage").resolve()
        self.bucket = (
            bucket or settings.s3_bucket or settings.insforge_storage_bucket or "sarif-archives"
        ).strip()

    @property
    def is_configured(self) -> bool:
        return True

    def _safe_path(self, bucket: str, key: str) -> Path:
        clean_key = validate_storage_object_key(key)
        clean_bucket = clean_storage_segment(bucket, "sarif-archives")
        parts = [clean_storage_segment(seg, "seg") for seg in clean_key.split("/")]
        if any(orig != clean for orig, clean in zip(clean_key.split("/"), parts, strict=True)):
            raise StorageError("Unsafe characters rejected in storage object key")
        target = (self.root / clean_bucket / Path(*parts)).resolve()
        try:
            target.relative_to(self.root)
        except ValueError as exc:
            raise StorageError("Storage path traversal rejected") from exc
        return target

    @staticmethod
    def _sha_sidecar(target: Path) -> Path:
        return target.with_name(f"{target.name}.sha256")

    @staticmethod
    def _fs_str(path: Path) -> str:
        raw = str(path)
        if os.name == "nt" and not raw.startswith("\\\\?\\") and len(raw) >= 240:
            return f"\\\\?\\{raw}"
        return raw

    @classmethod
    def _atomic_write(cls, target: Path, payload: bytes) -> None:
        os.makedirs(cls._fs_str(target.parent), exist_ok=True)
        tmp = target.with_name(f".{uuid4().hex[:12]}.tmp")
        tmp_s = cls._fs_str(tmp)
        target_s = cls._fs_str(target)
        try:
            with open(tmp_s, "wb") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_s, target_s)
        finally:
            if os.path.exists(tmp_s):
                try:
                    os.unlink(tmp_s)
                except OSError:
                    pass

    async def upload_bytes(
        self, *, bucket: str, key: str, data: bytes, content_type: str = "application/gzip"
    ) -> None:
        _ = content_type
        target = self._safe_path(bucket, key)
        digest = hashlib.sha256(data).hexdigest().encode("ascii")

        def _write() -> None:
            self._atomic_write(target, data)
            self._atomic_write(self._sha_sidecar(target), digest)

        try:
            await asyncio.to_thread(_write)
        except StorageError:
            raise
        except OSError as exc:
            raise StorageError("Local storage write failed") from exc

    async def download_bytes(self, *, bucket: str, key: str) -> bytes:
        target = self._safe_path(bucket, key)
        target_s = self._fs_str(target)
        if not os.path.isfile(target_s):
            raise StorageError("Storage object not found (HTTP 404)")

        def _read_bytes(p: str) -> bytes:
            with open(p, "rb") as fh:
                return fh.read()

        raw = await asyncio.to_thread(_read_bytes, target_s)
        sidecar_s = self._fs_str(self._sha_sidecar(target))
        if os.path.isfile(sidecar_s):
            expected = (await asyncio.to_thread(_read_bytes, sidecar_s)).decode("ascii").strip()
            actual = hashlib.sha256(raw).hexdigest()
            if expected and actual != expected:
                raise StorageError("Storage object integrity check failed (SHA-256 mismatch)")
        return raw

    async def delete_object(self, *, bucket: str, key: str) -> None:
        target_s = self._fs_str(self._safe_path(bucket, key))
        sidecar_s = self._fs_str(self._sha_sidecar(self._safe_path(bucket, key)))

        def _delete() -> None:
            if os.path.isfile(target_s):
                os.unlink(target_s)
            if os.path.isfile(sidecar_s):
                os.unlink(sidecar_s)

        await asyncio.to_thread(_delete)

    async def health(self) -> dict[str, Any]:
        def _probe() -> bool:
            self.root.mkdir(parents=True, exist_ok=True)
            probe = self.root / f".health-{uuid4().hex}.tmp"
            probe.write_bytes(b"ok")
            probe.unlink()
            return True

        try:
            ok = await asyncio.to_thread(_probe)
        except OSError:
            ok = False
        return {"provider": "local", "ok": ok, "bucket": self.bucket}


_storage_adapter_override: Any | None = None


def set_storage_adapter_override(adapter: Any | None) -> None:
    global _storage_adapter_override
    _storage_adapter_override = adapter


def get_storage_adapter() -> Any:
    if _storage_adapter_override is not None:
        return _storage_adapter_override
    provider = validate_storage_provider(settings.storage_provider)
    if provider == "s3":
        return S3StorageAdapter()
    if provider == "local":
        return LocalFilesystemStorageAdapter()
    if provider == "insforge":
        return InsforgeStorageAdapter()
    if settings.resolved_storage_local_path:
        return LocalFilesystemStorageAdapter()
    return InsforgeStorageAdapter()


async def archive_sarif_for_run(
    *,
    workspace_id: str,
    service_id: str,
    scan_run_id: str,
    scanner_name: str,
    sarif: dict[str, Any],
) -> ArchivedSarifMeta:
    compressed = compress_sarif_payload(sarif)
    adapter = get_storage_adapter()
    bucket = getattr(
        adapter,
        "bucket",
        settings.s3_bucket or settings.insforge_storage_bucket or "sarif-archives",
    )
    key = build_sarif_object_key(
        workspace_id=workspace_id,
        service_id=service_id,
        scan_run_id=scan_run_id,
        scanner_name=scanner_name,
    )
    await adapter.upload_bytes(
        bucket=bucket,
        key=key,
        data=compressed.data,
        content_type="application/gzip",
    )
    return ArchivedSarifMeta(
        bucket=bucket,
        key=key,
        sha256=compressed.sha256,
        size_bytes=compressed.size_bytes,
    )
