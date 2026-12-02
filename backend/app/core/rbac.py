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


def get_context_permissions(ctx: AuthContext) -> frozenset[Permission]:
    if ctx.mcp_scopes is not None:
        perms: set[Permission] = set()
        for scope in ctx.mcp_scopes:
            perms.update(MCP_SCOPE_PERMISSIONS.get(scope, frozenset()))
        return frozenset(perms)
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
