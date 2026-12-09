import asyncio
from typing import Any

from app.core.config import settings
from app.services.storage_keys import StorageError, validate_storage_object_key


class S3StorageAdapter:
    """S3-compatible object storage adapter (AWS S3, MinIO, Cloudflare R2, Spaces) via SigV4."""

    def __init__(
        self,
        *,
        endpoint_url: str | None = None,
        region: str | None = None,
        bucket: str | None = None,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        use_path_style: bool | None = None,
    ) -> None:
        self.endpoint_url = (
            endpoint_url if endpoint_url is not None else settings.s3_endpoint_url
        ).strip() or None
        self.region = (region if region is not None else settings.s3_region).strip() or "us-east-1"
        self.bucket = (
            bucket if bucket is not None else settings.s3_bucket
        ).strip() or "sarif-archives"
        self._access_key_id = (
            access_key_id if access_key_id is not None else settings.s3_access_key_id
        ).strip()
        self._secret_access_key = (
            secret_access_key if secret_access_key is not None else settings.s3_secret_access_key
        ).strip()
        self.use_path_style = (
            settings.s3_use_path_style if use_path_style is None else bool(use_path_style)
        )
        self._client: Any | None = None

    @property
    def is_configured(self) -> bool:
        return bool(self.bucket and self._access_key_id and self._secret_access_key)

    def _get_client(self) -> Any:
        if not self.is_configured:
            raise StorageError("S3 storage credentials are not configured")
        if self._client is None:
            import boto3
            from botocore.config import Config

            cfg = Config(
                signature_version="s3v4",
                s3={"addressing_style": "path" if self.use_path_style else "auto"},
                connect_timeout=5,
                read_timeout=15,
                retries={"max_attempts": 2, "mode": "standard"},
            )
            self._client = boto3.client(
                "s3",
                endpoint_url=self.endpoint_url,
                region_name=self.region,
                aws_access_key_id=self._access_key_id,
                aws_secret_access_key=self._secret_access_key,
                config=cfg,
            )
        return self._client

    @staticmethod
    def _is_not_found_exc(exc: Exception) -> bool:
        resp = getattr(exc, "response", None)
        if isinstance(resp, dict):
            code = str(resp.get("Error", {}).get("Code") or "")
            http_status = int(resp.get("ResponseMetadata", {}).get("HTTPStatusCode") or 0)
            if code in {"404", "NoSuchKey", "NotFound"}:
                return True
            if http_status == 404 and code != "NoSuchBucket":
                return True
        return False

    async def head_object(self, *, bucket: str, key: str) -> bool:
        clean_key = validate_storage_object_key(key)
        client = self._get_client()
        try:
            await asyncio.to_thread(client.head_object, Bucket=bucket, Key=clean_key)
            return True
        except Exception as exc:
            if self._is_not_found_exc(exc):
                return False
            raise StorageError("S3 storage head_object failed") from exc

    async def upload_bytes(
        self, *, bucket: str, key: str, data: bytes, content_type: str = "application/gzip"
    ) -> None:
        clean_key = validate_storage_object_key(key)
        client = self._get_client()
        try:
            await asyncio.to_thread(
                client.put_object,
                Bucket=bucket,
                Key=clean_key,
                Body=data,
                ContentType=content_type,
            )
        except Exception as exc:
            raise StorageError("S3 storage upload failed") from exc

    async def download_bytes(self, *, bucket: str, key: str) -> bytes:
        clean_key = validate_storage_object_key(key)
        exists = await self.head_object(bucket=bucket, key=clean_key)
        if not exists:
            raise StorageError("Storage object not found (HTTP 404)")
        client = self._get_client()

        def _fetch() -> bytes:
            obj = client.get_object(Bucket=bucket, Key=clean_key)
            body = obj["Body"]
            try:
                return bytes(body.read())
            finally:
                body.close()

        try:
            return await asyncio.to_thread(_fetch)
        except Exception as exc:
            if self._is_not_found_exc(exc):
                raise StorageError("Storage object not found (HTTP 404)") from exc
            raise StorageError("S3 storage download failed") from exc

    async def delete_object(self, *, bucket: str, key: str) -> None:
        clean_key = validate_storage_object_key(key)
        client = self._get_client()
        try:
            await asyncio.to_thread(client.delete_object, Bucket=bucket, Key=clean_key)
        except Exception as exc:
            if self._is_not_found_exc(exc):
                return
            raise StorageError("S3 storage delete failed") from exc

    async def health(self) -> dict[str, Any]:
        if not self.is_configured:
            return {"provider": "s3", "ok": False, "bucket": self.bucket}
        client = self._get_client()
        try:
            await asyncio.to_thread(client.head_bucket, Bucket=self.bucket)
            ok = True
        except Exception:
            ok = False
        return {"provider": "s3", "ok": ok, "bucket": self.bucket}
