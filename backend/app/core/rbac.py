from enum import StrEnum

from fastapi import Depends, HTTPException

from app.core.auth import AuthContext, auth_store, get_active_workspace


class WorkspaceRole(StrEnum):
    OWNER = "owner"
    APPSEC = "appsec"
    DEVELOPER = "developer"
    AUDITOR = "auditor"


class Permission(StrEnum):
    METRICS_READ = "metrics:read"
    FINDINGS_READ = "findings:read"
    FINDINGS_TRIAGE_FIX = "findings:triage_fix"
    FINDINGS_TRIAGE_RISK = "findings:triage_risk"
    SCANS_READ = "scans:read"
    SCANS_TRIGGER = "scans:trigger"
    SBOM_READ = "sbom:read"
    SBOM_WRITE = "sbom:write"
    EVIDENCE_EXPORT = "evidence:export"
    POLICIES_READ = "policies:read"
    POLICIES_WRITE = "policies:write"
    CONNECTORS_READ = "connectors:read"
    CONNECTORS_WRITE = "connectors:write"
    CONNECTORS_OPERATE = "connectors:operate"
    RECORDS_DELETE = "records:delete"
    RECORDS_PURGE = "records:purge"
    INTEL_SYNC = "intel:sync"
    SETTINGS_READ = "settings:read"
    SETTINGS_WRITE_POLICY = "settings:write_policy"
    SETTINGS_WRITE_SECURITY = "settings:write_security"
    MEMBERS_READ = "members:read"
    MEMBERS_WRITE = "members:write"
    AUDIT_READ = "audit:read"
    PROFILE_SELF = "profile:self"
    AUTH_SESSION = "auth:session"


ALL_PERMISSIONS: frozenset[Permission] = frozenset(Permission)
OWNER_ONLY_PERMISSIONS: frozenset[Permission] = frozenset({
    Permission.SETTINGS_WRITE_SECURITY,
    Permission.MEMBERS_WRITE,
    Permission.RECORDS_PURGE,
})
CUSTOM_ROLE_GRANTABLE_PERMISSIONS: frozenset[Permission] = ALL_PERMISSIONS - OWNER_ONLY_PERMISSIONS
_VALID_PERMISSION_BY_VALUE: dict[str, Permission] = {p.value: p for p in Permission}
_OWNER_ONLY_VALUES: frozenset[str] = frozenset(p.value for p in OWNER_ONLY_PERMISSIONS)

ROLE_PERMISSIONS: dict[WorkspaceRole, frozenset[Permission]] = {
    WorkspaceRole.OWNER: ALL_PERMISSIONS,
    WorkspaceRole.APPSEC: ALL_PERMISSIONS - frozenset({
        Permission.SETTINGS_WRITE_SECURITY,
        Permission.MEMBERS_WRITE,
    }),
    WorkspaceRole.DEVELOPER: frozenset({
        Permission.METRICS_READ,
        Permission.FINDINGS_READ,
        Permission.FINDINGS_TRIAGE_FIX,
        Permission.SCANS_READ,
        Permission.SCANS_TRIGGER,
        Permission.SBOM_READ,
        Permission.POLICIES_READ,
        Permission.PROFILE_SELF,
        Permission.AUTH_SESSION,
    }),
    WorkspaceRole.AUDITOR: frozenset({
        Permission.METRICS_READ,
        Permission.FINDINGS_READ,
        Permission.SCANS_READ,
        Permission.SBOM_READ,
        Permission.EVIDENCE_EXPORT,
        Permission.POLICIES_READ,
        Permission.CONNECTORS_READ,
        Permission.SETTINGS_READ,
        Permission.MEMBERS_READ,
        Permission.AUDIT_READ,
        Permission.PROFILE_SELF,
        Permission.AUTH_SESSION,
    }),
}


MCP_SCOPE_PERMISSIONS: dict[str, frozenset[Permission]] = {
    "mcp:read": frozenset({
        Permission.METRICS_READ,
        Permission.FINDINGS_READ,
        Permission.SCANS_READ,
        Permission.SBOM_READ,
        Permission.POLICIES_READ,
    }),
    "mcp:trigger": frozenset({
        Permission.SCANS_TRIGGER,
    }),
    "mcp:triage_propose": frozenset({
        Permission.FINDINGS_TRIAGE_FIX,
    }),
}


def get_role_permissions(role: str | WorkspaceRole) -> frozenset[Permission]:
    try:
        enum_role = role if isinstance(role, WorkspaceRole) else WorkspaceRole(str(role).lower())
    except ValueError:
        return frozenset()
    return ROLE_PERMISSIONS.get(enum_role, frozenset())


def validate_custom_role_permissions(raw_permissions: list[str]) -> tuple[list[str], list[str], list[str]]:
    """Return (valid_grantable, unknown, forbidden_owner_only) sorted permission strings."""
    valid: set[str] = set()
    unknown: set[str] = set()
    forbidden: set[str] = set()
    for raw in raw_permissions:
        perm = str(raw).strip()
        if not perm:
            continue
        if perm not in _VALID_PERMISSION_BY_VALUE:
            unknown.add(perm)
        elif perm in _OWNER_ONLY_VALUES:
            forbidden.add(perm)
        else:
            valid.add(perm)
    return sorted(valid), sorted(unknown), sorted(forbidden)


def check_abac_conditions(ctx: AuthContext, attributes: dict[str, str | None]) -> bool:
    """Evaluate optional custom-role ABAC conditions against resource attributes."""
    conditions = ctx.role_conditions or {}
    if not conditions:
        return True
    allowed_exposures = conditions.get("allowed_exposures")
    if isinstance(allowed_exposures, list) and attributes.get("exposure") is not None:
        if attributes["exposure"] not in allowed_exposures:
            return False
    allowed_categories = conditions.get("allowed_categories")
    if isinstance(allowed_categories, list) and attributes.get("category") is not None:
        if attributes["category"] not in allowed_categories:
            return False
    return True


def get_context_permissions(ctx: AuthContext) -> frozenset[Permission]:
    if ctx.mcp_scopes is not None:
        perms: set[Permission] = set()
        for scope in ctx.mcp_scopes:
            perms.update(MCP_SCOPE_PERMISSIONS.get(scope, frozenset()))
        return frozenset(perms)
    if ctx.custom_permissions is not None:
        return frozenset(
            _VALID_PERMISSION_BY_VALUE[p]
            for p in ctx.custom_permissions
            if p in _VALID_PERMISSION_BY_VALUE and p not in _OWNER_ONLY_VALUES
        )
    return get_role_permissions(ctx.role)


def ensure_permission(ctx: AuthContext, permission: Permission) -> None:
    granted = get_context_permissions(ctx)
    if permission not in granted:
        auth_store.log_audit(
            workspace_id=ctx.workspace_id,
            action="rbac_denied",
            user=ctx.user,
            target_id=permission.value,
            metadata={"role": ctx.role, "required_permission": permission.value},
        )
        raise HTTPException(status_code=403, detail="Forbidden")


def require_permission(*required: Permission):
    req_set = frozenset(required)

    def _guard(ctx: AuthContext = Depends(get_active_workspace)) -> AuthContext:
        granted = get_context_permissions(ctx)
        if not req_set.issubset(granted):
            raise HTTPException(status_code=403, detail="Forbidden")
        return ctx

    return _guard


def require_any_permission(*candidates: Permission):
    cand_set = frozenset(candidates)

    def _guard(ctx: AuthContext = Depends(get_active_workspace)) -> AuthContext:
        granted = get_context_permissions(ctx)
        if granted.isdisjoint(cand_set):
            raise HTTPException(status_code=403, detail="Forbidden")
        return ctx

    return _guard
