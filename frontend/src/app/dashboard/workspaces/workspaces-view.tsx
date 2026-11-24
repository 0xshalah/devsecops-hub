'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import PageContainer from '@/components/layout/page-container';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { apiFetch } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

export default function WorkspacesView() {
  const router = useRouter();
  const { me, loading, refreshPermissions } = usePermissions();
  const [switchingId, setSwitchingId] = useState<string | null>(null);

  const activeWorkspace = me?.active_workspace;
  const workspaces = me?.workspaces ?? [];

  async function handleSwitch(workspaceId: string) {
    if (activeWorkspace?.id === workspaceId) return;
    setSwitchingId(workspaceId);
    try {
      const res = await apiFetch('/api/v1/auth/switch-workspace', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ workspace_id: workspaceId })
      }).catch(() => null);
      if (res?.ok) {
        await refreshPermissions();
        router.refresh();
      }
    } finally {
      setSwitchingId(null);
    }
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div>
          <h1 className='text-2xl font-semibold tracking-tight'>Workspaces</h1>
          <p className='text-muted-foreground text-sm'>
            Multi-tenant DevSecOps workspaces backed by InsForge Postgres and FastAPI RBAC.
          </p>
        </div>
        <Card>
          <CardHeader>
            <CardTitle>Your Workspaces</CardTitle>
            <CardDescription>Select an active workspace to scope findings, connectors, and policy gates.</CardDescription>
          </CardHeader>
          <CardContent className='space-y-3'>
            {loading && workspaces.length === 0 ? (
              <p className='text-muted-foreground text-sm'>Loading workspaces...</p>
            ) : workspaces.length === 0 ? (
              <p className='text-muted-foreground text-sm'>No workspace memberships found.</p>
            ) : (
              workspaces.map((ws) => {
                const isActive = ws.id === activeWorkspace?.id;
                return (
                  <div
                    key={ws.id}
                    className='flex flex-wrap items-center justify-between gap-3 rounded-md border p-3'
                  >
                    <div className='space-y-0.5'>
                      <div className='flex items-center gap-2 font-medium'>
                        <span>{ws.name}</span>
                        <Badge variant='secondary' className='capitalize'>
                          {ws.role}
                        </Badge>
                        {isActive && <Badge variant='outline'>Active</Badge>}
                      </div>
                      <p className='text-muted-foreground text-xs'>
                        {ws.slug} ({ws.mode})
                      </p>
                    </div>
                    <Button
                      size='sm'
                      variant={isActive ? 'outline' : 'default'}
                      disabled={isActive || switchingId === ws.id}
                      onClick={() => handleSwitch(ws.id)}
                    >
                      {isActive ? 'Current' : switchingId === ws.id ? 'Switching...' : 'Switch'}
                    </Button>
                  </div>
                );
              })
            )}
          </CardContent>
        </Card>
      </div>
    </PageContainer>
  );
}
