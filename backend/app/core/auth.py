from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Any
from uuid import UUID, uuid4

from fastapi import Depends, HTTPException, Request, Response
import jwt
from pwdlib import PasswordHash

from app.core.config import settings
from app.core.database import is_postgres_configured, load_insforge_user_context
from app.core.rate_limit import enforce_api_rate_limit
from app.core.request_context import bind_auth, bind_rate_limit

ACCESS_COOKIE = "dsh_access"
REFRESH_COOKIE = "dsh_refresh"
ACTIVE_WORKSPACE_COOKIE = "dsh_active_workspace"
MIN_PASSWORD_LENGTH = 12
VALID_ROLES = {"owner", "appsec", "developer", "auditor"}
_ASYMMETRIC_ALGS = {"RS256", "RS384", "RS512", "ES256", "ES384", "ES512", "EdDSA"}
_SYMMETRIC_ALGS = {"HS256", "HS384", "HS512"}

password_hasher = PasswordHash.recommended()
_jwks_client_cache: tuple[str, jwt.PyJWKClient] | None = None


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters")
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return password_hasher.verify(password, password_hash)


def hash_refresh_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _get_jwks_client(jwks_url: str) -> jwt.PyJWKClient:
    global _jwks_client_cache
    if _jwks_client_cache is None or _jwks_client_cache[0] != jwks_url:
        _jwks_client_cache = (jwks_url, jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=300))
    return _jwks_client_cache[1]


def verify_insforge_jwt(token: str) -> dict[str, Any]:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Malformed InsForge access token") from exc

    alg = str(header.get("alg", "")).strip()
    if not alg or alg.lower() == "none":
        raise HTTPException(status_code=401, detail="Unsupported JWT algorithm")

    decode_options = {
        "require": ["sub", "exp"],
        "verify_aud": bool(settings.insforge_jwt_audience),
    }
    decode_kwargs: dict[str, Any] = {"options": decode_options}
    if settings.insforge_jwt_audience:
        decode_kwargs["audience"] = settings.insforge_jwt_audience

    try:
        if alg in _ASYMMETRIC_ALGS:
            jwks_url = settings.resolved_jwks_url
            if not jwks_url:
                raise HTTPException(status_code=401, detail="InsForge JWKS URL is not configured")
            signing_key = _get_jwks_client(jwks_url).get_signing_key_from_jwt(token)
            claims = jwt.decode(token, signing_key.key, algorithms=[alg], **decode_kwargs)
        elif alg in _SYMMETRIC_ALGS:
            secret = settings.insforge_jwt_secret.strip()
            if not secret:
                raise HTTPException(status_code=401, detail="InsForge JWT secret is not configured")
            claims = jwt.decode(token, secret, algorithms=[alg], **decode_kwargs)
        else:
            raise HTTPException(status_code=401, detail="Unsupported JWT algorithm")
    except HTTPException:
        raise
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired InsForge session") from exc

    sub = str(claims.get("sub", "")).strip()
    if not sub:
        raise HTTPException(status_code=401, detail="InsForge token missing subject claim")
    # The subject is an identity key: InsForge issues UUIDs, and the Postgres
    # path rejects anything else. Enforce it here so the in-memory fallback
    # cannot mint users keyed on arbitrary attacker-chosen strings.
    try:
        claims["sub"] = str(UUID(sub))
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid InsForge subject claim") from exc
    return claims


def issue_access_token(user_id: str, session_id: str, workspace_id: str, role: str) -> str:
    now = utcnow()
    payload = {
        "sub": user_id,
        "sid": session_id,
        "ws": workspace_id,
        "role": role,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.access_token_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        claims = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired session") from exc
    if claims.get("type") != "access" or not claims.get("sub") or not claims.get("sid"):
        raise HTTPException(status_code=401, detail="Malformed access token")
    return claims


def set_auth_cookies(response: Response, access_token: str, refresh_token: str | None = None) -> None:
    response.set_cookie(
        key=ACCESS_COOKIE,
        value=access_token,
        httponly=True,
        secure=settings.is_cookie_secure,
        samesite="lax",
        path="/",
        max_age=settings.access_token_expire_minutes * 60,
    )
    if refresh_token is not None:
        response.set_cookie(
            key=REFRESH_COOKIE,
            value=refresh_token,
            httponly=True,
            secure=settings.is_cookie_secure,
            samesite="lax",
            path="/",
            max_age=settings.refresh_token_expire_days * 86400,
        )


def set_active_workspace_cookie(response: Response, workspace_id: str) -> None:
    response.set_cookie(
        key=ACTIVE_WORKSPACE_COOKIE,
        value=workspace_id,
        httponly=True,
        secure=settings.is_cookie_secure,
        samesite="lax",
        path="/",
        max_age=settings.refresh_token_expire_days * 86400,
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(key=ACCESS_COOKIE, path="/")
    response.delete_cookie(key=REFRESH_COOKIE, path="/")
    response.delete_cookie(key=REFRESH_COOKIE, path="/api/v1/auth")
    response.delete_cookie(key=ACTIVE_WORKSPACE_COOKIE, path="/")


@dataclass
class UserRecord:
    id: str
    email: str
    full_name: str
    password_hash: str
    avatar_url: str | None = None
    is_active: bool = True
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)


@dataclass
class WorkspaceRecord:
    id: str
    name: str
    slug: str
    mode: str = "personal"
    created_at: datetime = field(default_factory=utcnow)


@dataclass
class MembershipRecord:
    id: str
    user_id: str
    workspace_id: str
    role: str


@dataclass
class SessionRecord:
    id: str
    user_id: str
    active_workspace_id: str
    refresh_token_hash: str
    token_family_id: str
    user_agent: str
    ip_address: str
    expires_at: datetime
    revoked_at: datetime | None = None
    last_seen_at: datetime = field(default_factory=utcnow)
    created_at: datetime = field(default_factory=utcnow)


@dataclass(frozen=True)
class AuthContext:
    user: UserRecord
    session: SessionRecord
    workspace: WorkspaceRecord
    role: str
    workspaces: list[dict[str, Any]] | None = None
    auth_provider: str = "local"
    mcp_scopes: frozenset[str] | None = None
    custom_permissions: frozenset[str] | None = None
    role_conditions: dict[str, Any] = field(default_factory=dict)

    @property
    def workspace_id(self) -> str:
        return self.workspace.id


class AuthStore:
    def __init__(self) -> None:
        self.users: dict[str, UserRecord] = {}
        self.users_by_email: dict[str, str] = {}
        self.workspaces: dict[str, WorkspaceRecord] = {}
        self.memberships: dict[tuple[str, str], MembershipRecord] = {}
        self.sessions: dict[str, SessionRecord] = {}
        self.sessions_by_hash: dict[str, str] = {}
        self.audit_logs: list[dict[str, Any]] = []
        self.login_failures: dict[tuple[str, str], list[datetime]] = {}

    def reset(self) -> None:
        self.users.clear()
        self.users_by_email.clear()
        self.workspaces.clear()
        self.memberships.clear()
        self.sessions.clear()
        self.sessions_by_hash.clear()
        self.audit_logs.clear()
        self.login_failures.clear()

    def log_audit(
        self,
        *,
        workspace_id: str,
        action: str,
        user: UserRecord | None = None,
        actor_email: str | None = None,
        target_id: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.audit_logs.append(
            {
                "id": f"aud_{uuid4().hex[:10]}",
                "workspace_id": workspace_id,
                "actor_type": "human",
                "actor_id": user.id if user else "anonymous",
                "actor_user_id": user.id if user else None,
                "actor_email": user.email if user else actor_email,
                "action": action,
                "target_id": target_id,
                "metadata_json": metadata or {},
                "created_at": utcnow().isoformat(),
            }
        )

    def check_login_rate_limit(self, ip: str, email: str) -> None:
        key = (ip, email.lower())
        cutoff = utcnow() - timedelta(seconds=settings.login_rate_limit_window_seconds)
        recent = [t for t in self.login_failures.get(key, []) if t > cutoff]
        self.login_failures[key] = recent
        if len(recent) >= settings.login_rate_limit_attempts:
            raise HTTPException(
                status_code=429,
                detail="Too many failed login attempts; try again later",
                headers={"Retry-After": str(settings.login_rate_limit_window_seconds)},
            )

    def record_login_failure(self, ip: str, email: str) -> None:
        key = (ip, email.lower())
        self.login_failures.setdefault(key, []).append(utcnow())

    def clear_login_failures(self, ip: str, email: str) -> None:
        self.login_failures.pop((ip, email.lower()), None)

    def create_user(
        self,
        *,
        email: str,
        full_name: str,
        password: str,
        avatar_url: str | None = None,
        user_id: str | None = None,
    ) -> UserRecord:
        norm_email = email.strip().lower()
        if norm_email in self.users_by_email:
            raise ValueError("Email already registered")
        rec = UserRecord(
            id=user_id or f"usr_{uuid4().hex[:10]}",
            email=norm_email,
            full_name=full_name.strip(),
            password_hash=hash_password(password),
            avatar_url=avatar_url,
        )
        self.users[rec.id] = rec
        self.users_by_email[norm_email] = rec.id
        return rec

    def create_workspace(self, *, name: str, mode: str = "personal", workspace_id: str | None = None) -> WorkspaceRecord:
        wid = workspace_id or f"ws_{uuid4().hex[:10]}"
        slug = f"{name.lower().replace(' ', '-')}-{wid[-4:]}"
        ws = WorkspaceRecord(id=wid, name=name.strip(), slug=slug, mode=mode)
        self.workspaces[ws.id] = ws
        return ws

    def add_membership(self, user_id: str, workspace_id: str, role: str) -> MembershipRecord:
        if role not in VALID_ROLES and not role.startswith("custom:"):
            raise ValueError(f"Invalid role: {role}")
        mem = MembershipRecord(id=f"mem_{uuid4().hex[:10]}", user_id=user_id, workspace_id=workspace_id, role=role)
        self.memberships[(user_id, workspace_id)] = mem
        return mem

    def user_workspaces(self, user_id: str) -> list[dict[str, Any]]:
        items = []
        for (uid, wid), mem in self.memberships.items():
            if uid == user_id and wid in self.workspaces:
                ws = self.workspaces[wid]
                items.append({"id": ws.id, "name": ws.name, "slug": ws.slug, "mode": ws.mode, "role": mem.role})
        return items

    def create_session(
        self,
        *,
        user_id: str,
        workspace_id: str,
        user_agent: str,
        ip_address: str,
        token_family_id: str | None = None,
    ) -> tuple[SessionRecord, str]:
        raw_refresh = secrets.token_urlsafe(48)
        r_hash = hash_refresh_token(raw_refresh)
        now = utcnow()
        ses = SessionRecord(
            id=f"ses_{uuid4().hex[:10]}",
            user_id=user_id,
            active_workspace_id=workspace_id,
            refresh_token_hash=r_hash,
            token_family_id=token_family_id or f"fam_{uuid4().hex[:10]}",
            user_agent=user_agent[:256],
            ip_address=ip_address[:64],
            expires_at=now + timedelta(days=settings.refresh_token_expire_days),
            last_seen_at=now,
            created_at=now,
        )
        self.sessions[ses.id] = ses
        self.sessions_by_hash[r_hash] = ses.id
        return ses, raw_refresh

    def revoke_family(self, family_id: str) -> int:
        now = utcnow()
        count = 0
        for ses in self.sessions.values():
            if ses.token_family_id == family_id and ses.revoked_at is None:
                ses.revoked_at = now
                count += 1
        return count


auth_store = AuthStore()


def _extract_bearer_token(request: Request) -> str | None:
    raw = request.headers.get("authorization", "").strip()
    if not raw:
        return None
    parts = raw.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(status_code=401, detail="Invalid Authorization header")
    return parts[1].strip()


async def _resolve_insforge_context(request: Request, bearer_token: str) -> AuthContext:
    claims = verify_insforge_jwt(bearer_token)
    user_id = str(claims["sub"])
    email_claim = str(claims.get("email", "")).strip().lower()
    meta = claims.get("user_metadata") if isinstance(claims.get("user_metadata"), dict) else {}
    name_claim = str(claims.get("name") or meta.get("name") or meta.get("full_name") or "").strip()
    avatar_claim = claims.get("avatar_url") or meta.get("avatar_url")
    requested_ws = (
        request.headers.get("x-workspace-id") or request.cookies.get(ACTIVE_WORKSPACE_COOKIE) or ""
    ).strip() or None

    ua = request.headers.get("user-agent", "unknown")[:256]
    ip = (request.client.host if request.client else "127.0.0.1")[:64]
    now = utcnow()

    if is_postgres_configured():
        pg_ctx = await load_insforge_user_context(
            user_id=user_id,
            requested_workspace_id=requested_ws,
            email_hint=email_claim or None,
            name_hint=name_claim or None,
            avatar_hint=str(avatar_claim) if avatar_claim else None,
        )
        user = UserRecord(
            id=pg_ctx.user_id,
            email=pg_ctx.email,
            full_name=pg_ctx.full_name,
            password_hash="",
            avatar_url=pg_ctx.avatar_url,
        )
        ws = WorkspaceRecord(
            id=pg_ctx.active_workspace.id,
            name=pg_ctx.active_workspace.name,
            slug=pg_ctx.active_workspace.slug,
            mode=pg_ctx.active_workspace.mode,
        )
        ses = SessionRecord(
            id=f"insforge_{claims.get('jti', user_id[:12])}",
            user_id=user.id,
            active_workspace_id=ws.id,
            refresh_token_hash="",
            token_family_id="insforge",
            user_agent=ua,
            ip_address=ip,
            expires_at=datetime.fromtimestamp(int(claims["exp"]), tz=timezone.utc),
            last_seen_at=now,
            created_at=now,
        )
        ws_list = [
            {"id": w.id, "name": w.name, "slug": w.slug, "mode": w.mode, "role": w.role}
            for w in pg_ctx.workspaces
        ]
        return AuthContext(
            user=user,
            session=ses,
            workspace=ws,
            role=pg_ctx.active_workspace.role,
            workspaces=ws_list,
            auth_provider="insforge",
        )

    # Local test / in-memory fallback for pytest
    user = auth_store.users.get(user_id)
    if user is None:
        user = UserRecord(
            id=user_id,
            email=email_claim or f"{user_id[:8]}@insforge.local",
            full_name=name_claim or (email_claim.split("@")[0] if email_claim else "InsForge User"),
            password_hash="",
            avatar_url=str(avatar_claim) if avatar_claim else None,
        )
        auth_store.users[user.id] = user
        auth_store.users_by_email[user.email] = user.id

    ws_list = auth_store.user_workspaces(user.id)
    if not ws_list:
        if not settings.allow_self_signup and len(auth_store.workspaces) > 0:
            first_ws_id = next(iter(auth_store.workspaces.keys()))
            auth_store.log_audit(
                workspace_id=first_ws_id,
                action="oauth_login_denied",
                user=user,
                target_id=user.id,
                metadata={"reason": "invite_required", "ip": ip},
            )
            raise HTTPException(status_code=403, detail="Invite required for this workspace")
        ws = auth_store.create_workspace(name=f"{user.full_name} Workspace", mode="personal")
        auth_store.add_membership(user.id, ws.id, "owner")
        ws_list = auth_store.user_workspaces(user.id)

    chosen = ws_list[0]
    if requested_ws:
        matched = next((w for w in ws_list if w["id"] == requested_ws), None)
        if matched is None:
            raise HTTPException(status_code=403, detail="Workspace access revoked")
        chosen = matched

    ws = auth_store.workspaces[chosen["id"]]
    ses = SessionRecord(
        id=f"insforge_{claims.get('jti', user_id[:12])}",
        user_id=user.id,
        active_workspace_id=ws.id,
        refresh_token_hash="",
        token_family_id="insforge",
        user_agent=ua,
        ip_address=ip,
        expires_at=datetime.fromtimestamp(int(claims["exp"]), tz=timezone.utc),
        last_seen_at=now,
        created_at=now,
    )
    return AuthContext(
        user=user,
        session=ses,
        workspace=ws,
        role=chosen["role"],
        workspaces=ws_list,
        auth_provider="insforge",
    )


async def _resolve_mcp_token_context(request: Request, raw_token: str) -> AuthContext:
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import async_sessionmaker
    from app.core.database import get_engine
    from app.models.domain import MCPToken, Workspace

    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    now = utcnow()
    session_factory = async_sessionmaker(get_engine(), expire_on_commit=False)
    async with session_factory() as db:
        tok = (await db.execute(select(MCPToken).where(MCPToken.token_hash == token_hash))).scalar_one_or_none()
        if tok is None or tok.revoked_at is not None:
            raise HTTPException(status_code=401, detail="Invalid or revoked MCP token")
        exp = tok.expires_at if tok.expires_at.tzinfo else tok.expires_at.replace(tzinfo=timezone.utc)
        if exp <= now:
            raise HTTPException(status_code=401, detail="MCP token expired")
        ws_row = await db.get(Workspace, tok.workspace_id)
        if ws_row is None:
            raise HTTPException(status_code=401, detail="Workspace not found for MCP token")
        tok.last_used_at = now
        await db.commit()
        scopes = frozenset(str(s) for s in (tok.scopes or []))
        actor_label = f"mcp_token:{tok.name}"
        user = UserRecord(
            id=tok.id,
            email=actor_label,
            full_name=actor_label,
            password_hash="",
        )
        ws = WorkspaceRecord(
            id=ws_row.id,
            name=ws_row.name,
            slug=ws_row.slug,
            mode=ws_row.mode,
        )
        ua = request.headers.get("user-agent", "mcp-client")[:256]
        ip = (request.client.host if request.client else "127.0.0.1")[:64]
        ses = SessionRecord(
            id=f"mcp_{tok.id[:12]}",
            user_id=user.id,
            active_workspace_id=ws.id,
            refresh_token_hash="",
            token_family_id="mcp_token",
            user_agent=ua,
            ip_address=ip,
            expires_at=exp,
            last_seen_at=now,
            created_at=now,
        )
        return AuthContext(
            user=user,
            session=ses,
            workspace=ws,
            role="mcp_token",
            workspaces=[{"id": ws.id, "name": ws.name, "slug": ws.slug, "mode": ws.mode, "role": "mcp_token"}],
            auth_provider="mcp_token",
            mcp_scopes=scopes,
        )


async def _resolve_service_account_context(request: Request, raw_token: str) -> AuthContext:
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import async_sessionmaker
    from app.core.database import get_engine
    from app.models.domain import ServiceAccount, Workspace

    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    now = utcnow()
    session_factory = async_sessionmaker(get_engine(), expire_on_commit=False)
    async with session_factory() as db:
        sa = (
            await db.execute(select(ServiceAccount).where(ServiceAccount.token_hash == token_hash))
        ).scalar_one_or_none()
        if sa is None or sa.revoked_at is not None:
            raise HTTPException(status_code=401, detail="Invalid or revoked service account token")
        exp = sa.expires_at if sa.expires_at.tzinfo else sa.expires_at.replace(tzinfo=timezone.utc)
        if exp <= now:
            raise HTTPException(status_code=401, detail="Service account token expired")
        ws_row = await db.get(Workspace, sa.workspace_id)
        if ws_row is None:
            raise HTTPException(status_code=401, detail="Workspace not found for service account")
        sa.last_used_at = now
        await db.commit()
        scopes = frozenset(str(s) for s in (sa.scopes_json or []))
        actor_label = f"service_account:{sa.name}"
        user = UserRecord(id=sa.id, email=actor_label, full_name=actor_label, password_hash="")
        ws = WorkspaceRecord(id=ws_row.id, name=ws_row.name, slug=ws_row.slug, mode=ws_row.mode)
        ua = request.headers.get("user-agent", "service-account")[:256]
        ip = (request.client.host if request.client else "127.0.0.1")[:64]
        ses = SessionRecord(
            id=f"sa_{sa.id[:12]}",
            user_id=user.id,
            active_workspace_id=ws.id,
            refresh_token_hash="",
            token_family_id="service_account",
            user_agent=ua,
            ip_address=ip,
            expires_at=exp,
            last_seen_at=now,
            created_at=now,
        )
        return AuthContext(
            user=user,
            session=ses,
            workspace=ws,
            role="service_account",
            workspaces=[{"id": ws.id, "name": ws.name, "slug": ws.slug, "mode": ws.mode, "role": "service_account"}],
            auth_provider="service_account",
            custom_permissions=scopes,
        )


async def _resolve_active_workspace(request: Request) -> AuthContext:
    bearer = _extract_bearer_token(request)
    if bearer is not None:
        if bearer.startswith("dsh_mcp_"):
            if not settings.mcp_enabled:
                raise HTTPException(status_code=403, detail="MCP access is disabled by the operator")
            return await _resolve_mcp_token_context(request, bearer)
        if bearer.startswith("dsh_sa_"):
            return await _resolve_service_account_context(request, bearer)
        return await _resolve_insforge_context(request, bearer)

    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required")
    claims = decode_access_token(token)
    sid = str(claims["sid"])
    if sid.startswith("pg_") and is_postgres_configured():
        from app.services.native_pg_auth import build_pg_auth_context

        requested_ws = (
            request.headers.get("x-workspace-id")
            or request.cookies.get(ACTIVE_WORKSPACE_COOKIE)
            or str(claims.get("ws") or "")
            or None
        )
        pg_ctx = await load_insforge_user_context(
            user_id=str(claims["sub"]),
            requested_workspace_id=requested_ws,
        )
        ua = request.headers.get("user-agent", "browser")
        ip = request.client.host if request.client else "127.0.0.1"
        return build_pg_auth_context(pg_ctx, session_id=sid, user_agent=ua, ip_address=ip)
    ses = auth_store.sessions.get(sid)
    now = utcnow()
    if ses is None or ses.revoked_at is not None or ses.expires_at <= now:
        raise HTTPException(status_code=401, detail="Session revoked or expired")
    idle_limit = int(settings.session_idle_timeout_minutes) * 60
    if idle_limit > 0 and (now - ses.last_seen_at).total_seconds() > idle_limit:
        ses.revoked_at = now
        raise HTTPException(status_code=401, detail="Session expired due to inactivity")
    user = auth_store.users.get(str(claims["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="User inactive or missing")
    ws_id = ses.active_workspace_id
    mem = auth_store.memberships.get((user.id, ws_id))
    ws = auth_store.workspaces.get(ws_id)
    if mem is None or ws is None:
        raise HTTPException(status_code=403, detail="Workspace access revoked")
    ses.last_seen_at = now
    return AuthContext(user=user, session=ses, workspace=ws, role=mem.role)


async def _attach_custom_role(ctx: AuthContext) -> AuthContext:
    if ctx.mcp_scopes is not None or not str(ctx.role).startswith("custom:"):
        return ctx
    slug = str(ctx.role)[len("custom:") :]
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import async_sessionmaker
    from app.core.database import get_engine
    from app.models.domain import CustomRole

    factory = async_sessionmaker(get_engine(), expire_on_commit=False)
    async with factory() as db:
        row = (
            await db.execute(
                select(CustomRole).where(
                    CustomRole.workspace_id == ctx.workspace_id,
                    CustomRole.slug == slug,
                )
            )
        ).scalar_one_or_none()
    if row is None:
        return replace(ctx, custom_permissions=frozenset(), role_conditions={})
    perms = frozenset(str(p) for p in (row.permissions_json or []))
    return replace(ctx, custom_permissions=perms, role_conditions=dict(row.conditions_json or {}))


async def get_active_workspace(request: Request) -> AuthContext:
    ctx = await _resolve_active_workspace(request)
    ctx = await _attach_custom_role(ctx)
    actor_type = (
        "mcp"
        if ctx.auth_provider == "mcp_token"
        else ("service_account" if ctx.auth_provider == "service_account" else "human")
    )
    bind_auth(request, ctx.workspace_id, actor_type)
    token_id = ctx.user.id if ctx.auth_provider in ("mcp_token", "service_account") else None
    decision = enforce_api_rate_limit(workspace_id=ctx.workspace_id, token_id=token_id)
    if decision is not None:
        bind_rate_limit(request, decision.limit, decision.remaining)
    return ctx


async def get_current_user(ctx: AuthContext = Depends(get_active_workspace)) -> UserRecord:
    return ctx.user


def require_role(*allowed_roles: str):
    allowed = set(allowed_roles)

    def _guard(ctx: AuthContext = Depends(get_active_workspace)) -> AuthContext:
        if ctx.role not in allowed:
            raise HTTPException(status_code=403, detail="Insufficient workspace role")
        return ctx

    return _guard
