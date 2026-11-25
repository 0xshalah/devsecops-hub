'use client';

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { apiFetch, AuthMeResponse, invalidateApiCache, setApiWorkspaceScope } from '@/lib/auth-client';

interface PermissionsContextValue {
  me: AuthMeResponse | null;
  permissions: ReadonlySet<string>;
  loading: boolean;
  can: (permission?: string) => boolean;
  canAny: (candidates: string[]) => boolean;
  refreshPermissions: () => Promise<void>;
}

const PermissionsContext = createContext<PermissionsContextValue>({
  me: null,
  permissions: new Set<string>(),
  loading: true,
  can: () => false,
  canAny: () => false,
  refreshPermissions: async () => {}
});

export function PermissionsProvider({ children }: { children: React.ReactNode }) {
  const [me, setMe] = useState<AuthMeResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshPermissions = useCallback(async () => {
    invalidateApiCache();
    const res = await apiFetch('/api/v1/auth/me', { cache: 'no-store' }).catch(() => null);
    if (res?.ok) {
      const payload = (await res.json()) as AuthMeResponse;
      setApiWorkspaceScope(payload.active_workspace?.id);
      setMe(payload);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function initPermissions() {
      const res = await apiFetch('/api/v1/auth/me').catch(() => null);
      if (cancelled) return;
      if (res?.ok) {
        const payload = (await res.json()) as AuthMeResponse;
        if (!cancelled) {
          setApiWorkspaceScope(payload.active_workspace?.id);
          setMe(payload);
        }
      }
      if (!cancelled) {
        setLoading(false);
      }
    }
    void initPermissions();
    return () => {
      cancelled = true;
    };
  }, []);

  const permissions = useMemo(() => new Set<string>(me?.permissions ?? []), [me]);
  const can = useCallback((permission?: string) => (!permission ? true : permissions.has(permission)), [permissions]);
  const canAny = useCallback((candidates: string[]) => candidates.some((p) => permissions.has(p)), [permissions]);

  const value = useMemo(
    () => ({ me, permissions, loading, can, canAny, refreshPermissions }),
    [me, permissions, loading, can, canAny, refreshPermissions]
  );

  return <PermissionsContext.Provider value={value}>{children}</PermissionsContext.Provider>;
}

export function usePermissions() {
  return useContext(PermissionsContext);
}

export function RequirePermission({
  permission,
  fallback = null,
  children
}: {
  permission: string;
  fallback?: React.ReactNode;
  children: React.ReactNode;
}) {
  const { can } = usePermissions();
  return can(permission) ? <>{children}</> : <>{fallback}</>;
}
