from dataclasses import dataclass
import gzip
import hashlib
import json
from pathlib import Path
import re
from typing import Any

import httpx

from app.core.config import settings

_SAFE_SEGMENT = re.compile(r"[^a-zA-Z0-9._-]+")


class StorageError(RuntimeError):
    """Sanitized storage error safe to persist or surface without leaking secrets."""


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


def _clean_segment(raw: str, fallback: str) -> str:
    cleaned = _SAFE_SEGMENT.sub("-", (raw or "").strip()).strip(".-")
    return cleaned[:96] or fallback


def build_sarif_object_key(
    *, workspace_id: str, service_id: str, scan_run_id: str, scanner_name: str
) -> str:
    ws = _clean_segment(workspace_id, "ws")
    svc = _clean_segment(service_id, "svc")
    run = _clean_segment(scan_run_id, "run")
    scanner = _clean_segment(scanner_name.lower(), "sarif")
    return f"{ws}/{svc}/{run}/{scanner}.sarif.gz"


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
    """Server-side adapter for InsForge Private Storage REST API."""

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
        return f"{self.base_url}/api/storage/buckets/{bucket}/objects/{key}"

    async def upload_bytes(
        self, *, bucket: str, key: str, data: bytes, content_type: str = "application/gzip"
    ) -> None:
        if not self.is_configured:
            raise StorageError("InsForge Storage server credentials are not configured")
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.put(
                    self._object_url(bucket, key),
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
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(
                    self._object_url(bucket, key),
                    headers=self._auth_headers(),
                )
                resp.raise_for_status()
                return resp.content
        except httpx.TimeoutException as exc:
            raise StorageError("Storage download timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise StorageError(f"Storage download failed (HTTP {exc.response.status_code})") from exc
        except httpx.HTTPError as exc:
            raise StorageError("Storage endpoint unreachable") from exc

    async def delete_object(self, *, bucket: str, key: str) -> None:
        if not self.is_configured:
            raise StorageError("InsForge Storage server credentials are not configured")
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.delete(
                    self._object_url(bucket, key),
                    headers=self._auth_headers(),
                )
                if resp.status_code == 404:
                    return
                resp.raise_for_status()
        except httpx.TimeoutException as exc:
            raise StorageError("Storage delete timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise StorageError(f"Storage delete failed (HTTP {exc.response.status_code})") from exc
        except httpx.HTTPError as exc:
            raise StorageError("Storage endpoint unreachable") from exc


class LocalFilesystemStorageAdapter:
    """Self-hosted filesystem adapter for SARIF/SBOM archives without external BaaS."""

    def __init__(
        self,
        *,
        root_dir: str | None = None,
        bucket: str | None = None,
    ) -> None:
        raw_root = (root_dir if root_dir is not None else settings.local_storage_dir).strip()
        self.root = Path(raw_root or "/tmp/devsecops-hub-storage").resolve()
        self.bucket = (bucket or settings.insforge_storage_bucket or "sarif-archives").strip()

    @property
    def is_configured(self) -> bool:
        return True

    def _safe_path(self, bucket: str, key: str) -> Path:
        clean_bucket = _clean_segment(bucket, "sarif-archives")
        parts = [_clean_segment(seg, "seg") for seg in key.replace("\\", "/").split("/") if seg and seg not in {".", ".."}]
        if not parts:
            raise StorageError("Invalid storage object key")
        target = (self.root / clean_bucket / Path(*parts)).resolve()
        try:
            target.relative_to(self.root)
        except ValueError as exc:
            raise StorageError("Storage path traversal rejected") from exc
        return target

    async def upload_bytes(
        self, *, bucket: str, key: str, data: bytes, content_type: str = "application/gzip"
    ) -> None:
        _ = content_type
        target = self._safe_path(bucket, key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    async def download_bytes(self, *, bucket: str, key: str) -> bytes:
        target = self._safe_path(bucket, key)
        if not target.is_file():
            raise StorageError("Storage object not found (HTTP 404)")
        return target.read_bytes()

    async def delete_object(self, *, bucket: str, key: str) -> None:
        target = self._safe_path(bucket, key)
        if target.is_file():
            target.unlink()


_storage_adapter_override: Any | None = None


def set_storage_adapter_override(adapter: Any | None) -> None:
    global _storage_adapter_override
    _storage_adapter_override = adapter


def get_storage_adapter() -> Any:
    if _storage_adapter_override is not None:
        return _storage_adapter_override
    provider = (settings.storage_provider or "auto").strip().lower()
    if provider == "local":
        return LocalFilesystemStorageAdapter()
    if provider == "insforge":
        return InsforgeStorageAdapter()
    insforge_adapter = InsforgeStorageAdapter()
    if insforge_adapter.is_configured:
        return insforge_adapter
    if settings.local_storage_dir.strip():
        return LocalFilesystemStorageAdapter()
    return insforge_adapter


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
    bucket = getattr(adapter, "bucket", settings.insforge_storage_bucket or "sarif-archives")
    key = build_sarif_object_key(
        workspace_id=workspace_id,
        service_id=service_id,
        scan_run_id=scan_run_id,
        scanner_name=scanner_name,
    )
    await adapter.upload_bytes(bucket=bucket, key=key, data=compressed.data, content_type="application/gzip")
    return ArchivedSarifMeta(
        bucket=bucket,
        key=key,
        sha256=compressed.sha256,
        size_bytes=compressed.size_bytes,
    )
