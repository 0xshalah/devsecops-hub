import os
from pathlib import Path
import secrets
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ROOT_DIR = _BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(_BACKEND_DIR / ".env"), str(_ROOT_DIR / ".env")),
        extra="ignore",
    )

    app_name: str = "devsecops-hub"
    app_base_url: str = "http://localhost:3000"
    database_url: str = "postgresql+asyncpg://devsecops:devsecops@127.0.0.1:5432/devsecops_hub"
    database_ssl_mode: str = "require"
    db_pooler_mode: bool = False
    db_pool_recycle: int = 1800
    serverless_mode: bool = False
    use_in_memory_auth: bool = False
    cron_secret: str = ""
    metrics_token: str = ""
    maintenance_mode: bool = False
    mcp_enabled: bool = True
    trace_sample_rate: float = 1.0
    trace_buffer_size: int = 1000
    backup_status_file: str = ""

    # InsForge Hybrid Auth, Managed Postgres & Private Storage
    insforge_url: str = ""
    insforge_anon_key: str = ""
    insforge_service_key: str = ""
    insforge_service_role_key: str = ""
    insforge_jwks_url: str = ""
    insforge_jwt_secret: str = ""
    insforge_jwt_audience: str = ""
    insforge_storage_bucket: str = "sarif-archives"
    storage_provider: str = "auto"  # "auto" | "local" | "s3" | "insforge"
    storage_local_path: str = ""
    local_storage_dir: str = ""
    s3_endpoint_url: str = ""
    s3_region: str = ""
    s3_bucket: str = "sarif-archives"
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_use_path_style: bool = False
    demo_jenkins_url: str = ""
    demo_jenkins_credentials: str = ""
    demo_jenkins_job: str = "devsecops-hub-ci"
    max_sarif_upload_bytes: int = 25 * 1024 * 1024
    max_sbom_upload_bytes: int = 25 * 1024 * 1024

    jwt_secret: str = Field(default_factory=lambda: secrets.token_urlsafe(32))
    api_token_hmac_secret: str = ""
    credentials_encryption_key: str = ""
    allowed_origins: str = "http://localhost:3000"
    cookie_secure: bool = True
    allow_self_signup: bool = False
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    session_idle_timeout_minutes: int = 480
    login_rate_limit_attempts: int = 5
    login_rate_limit_window_seconds: int = 300
    api_rate_limit_enabled: bool = True
    tenant_rate_limit_requests: int = 1200
    token_rate_limit_requests: int = 300
    provider_rate_limit_requests: int = 120
    provider_rate_limit_window_seconds: int = 60
    api_rate_limit_window_seconds: int = 60
    max_in_flight_requests: int = 256
    allow_private_connector_hosts: str = ""
    jenkins_health_probe_seconds: int = 0
    jenkins_health_stale_seconds: int = 300
    ci_build_poll_interval_seconds: float = 2.0
    ci_build_max_log_bytes: int = 2 * 1024 * 1024
    ci_build_max_artifact_bytes: int = 50 * 1024 * 1024
    ci_build_max_sse_per_workspace: int = 20
    realtime_event_retention_hours: int = 168
    realtime_max_sse_per_workspace: int = 100
    realtime_max_sse_per_user: int = 60
    realtime_subscriber_queue_size: int = 200
    realtime_heartbeat_seconds: float = 15.0
    realtime_db_poll_seconds: float = 1.0
    epss_api_url: str = "https://api.first.org/data/v1/epss"
    cisa_kev_url: str = (
        "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
    )

    @property
    def is_serverless(self) -> bool:
        return self.serverless_mode or os.getenv("VERCEL") == "1"

    @property
    def resolved_storage_local_path(self) -> str:
        return self.storage_local_path.strip() or self.local_storage_dir.strip()

    @property
    def is_cookie_secure(self) -> bool:
        return True if self.is_serverless else self.cookie_secure

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip() and o.strip() != "*"]

    @property
    def private_connector_allowlist(self) -> list[str]:
        return [h.strip() for h in self.allow_private_connector_hosts.split(",") if h.strip()]

    @property
    def resolved_jwks_url(self) -> str:
        if self.insforge_jwks_url.strip():
            raw = self.insforge_jwks_url.strip()
            if raw.endswith("/api/auth/.well-known/jwks.json"):
                return raw.replace("/api/auth/.well-known/jwks.json", "/.well-known/jwks.json")
            return raw
        if self.insforge_url.strip():
            return f"{self.insforge_url.rstrip('/')}/.well-known/jwks.json"
        return ""

    @property
    def async_database_url(self) -> str:
        raw = self.database_url.strip()
        if raw.startswith("postgres://"):
            raw = "postgresql+asyncpg://" + raw[len("postgres://") :]
        elif raw.startswith("postgresql://"):
            raw = "postgresql+asyncpg://" + raw[len("postgresql://") :]
        parts = urlsplit(raw)
        if parts.scheme.startswith("postgresql+asyncpg") and parts.query:
            # asyncpg does not accept sslmode in the URL query string; handle via connect_args
            filtered = [(k, v) for k, v in parse_qsl(parts.query) if k.lower() != "sslmode"]
            return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(filtered), parts.fragment))
        return raw

    @property
    def requires_db_ssl(self) -> bool:
        raw = self.database_url.strip().lower()
        if raw.startswith("sqlite"):
            return False
        if "sslmode=disable" in raw:
            return False
        if "sslmode=require" in raw or "sslmode=verify" in raw:
            return True
        host = (urlsplit(raw).hostname or "").lower()
        if host in {"127.0.0.1", "localhost", "postgres", "db"}:
            return False
        return self.database_ssl_mode.lower() in {"require", "verify-ca", "verify-full"}


settings = Settings()
