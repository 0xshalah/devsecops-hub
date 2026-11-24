'use client';

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { apiFetch, AuthMeResponse } from '@/lib/auth-client';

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
    const res = await apiFetch('/api/v1/auth/me').catch(() => null);
    if (res?.ok) {
      setMe(await res.json());
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    void refreshPermissions();
  }, [refreshPermissions]);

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
