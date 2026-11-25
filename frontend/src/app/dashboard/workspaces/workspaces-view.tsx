'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { IconEdit, IconPlus } from '@tabler/icons-react';
import { toast } from 'sonner';
import PageContainer from '@/components/layout/page-container';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { CreateWorkspaceDialog } from '@/components/workspaces/create-workspace-dialog';
import { apiFetch, invalidateApiCache } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

export default function WorkspacesView() {
  const router = useRouter();
  const { me, loading, refreshPermissions } = usePermissions();
  const [switchingId, setSwitchingId] = useState<string | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [renameTarget, setRenameTarget] = useState<{ id: string; name: string } | null>(null);
  const [renameValue, setRenameValue] = useState('');
  const [renaming, setRenaming] = useState(false);

  const activeWorkspace = me?.active_workspace;
  const workspaces = me?.workspaces ?? [];

  async function handleSwitch(workspaceId: string, workspaceName: string) {
    if (activeWorkspace?.id === workspaceId) return;
    setSwitchingId(workspaceId);
    try {
      const res = await apiFetch('/api/v1/auth/switch-workspace', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ workspace_id: workspaceId })
      }).catch(() => null);
      if (res?.ok) {
        invalidateApiCache();
        await refreshPermissions();
        toast.success(`Switched to ${workspaceName}`);
        router.refresh();
      } else {
        toast.error('Failed to switch workspace');
      }
    } finally {
      setSwitchingId(null);
    }
  }

  async function handleRenameSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!renameTarget) return;
    const clean = renameValue.trim();
    if (clean.length < 2) {
      toast.error('Workspace name must be at least 2 characters.');
      return;
    }
    setRenaming(true);
    const res = await apiFetch(`/api/v1/workspaces/${renameTarget.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: clean })
    }).catch(() => null);
    setRenaming(false);
    if (res?.ok) {
      invalidateApiCache();
      await refreshPermissions();
      setRenameTarget(null);
      toast.success('Workspace renamed');
      router.refresh();
    } else {
      toast.error('Could not rename workspace');
    }
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div>
            <h1 className='text-2xl font-semibold tracking-tight'>Workspaces</h1>
            <p className='text-muted-foreground text-sm'>
              Manage isolated DevSecOps workspaces, active scope, and role-based access.
            </p>
          </div>
          <Button onClick={() => setCreateOpen(true)}>
            <IconPlus className='mr-1.5 h-4 w-4' />
            New Workspace
          </Button>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Your Workspaces</CardTitle>
            <CardDescription>
              Select an active workspace to scope services, findings, connectors, and release gates.
            </CardDescription>
          </CardHeader>
          <CardContent className='space-y-3'>
            {loading && workspaces.length === 0 ? (
              <p className='text-muted-foreground text-sm'>Loading workspaces...</p>
            ) : workspaces.length === 0 ? (
              <p className='text-muted-foreground text-sm'>No workspace memberships found.</p>
            ) : (
              workspaces.map((ws) => {
                const isActive = ws.id === activeWorkspace?.id;
                const isOwner = ws.role === 'owner';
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
                    <div className='flex items-center gap-2'>
                      {isOwner && (
                        <Button
                          size='sm'
                          variant='ghost'
                          onClick={() => {
                            setRenameTarget({ id: ws.id, name: ws.name });
                            setRenameValue(ws.name);
                          }}
                        >
                          <IconEdit className='mr-1 h-3.5 w-3.5' />
                          Rename
                        </Button>
                      )}
                      <Button
                        size='sm'
                        variant={isActive ? 'outline' : 'default'}
                        disabled={isActive || switchingId === ws.id}
                        onClick={() => void handleSwitch(ws.id, ws.name)}
                      >
                        {isActive ? 'Current' : switchingId === ws.id ? 'Switching...' : 'Switch'}
                      </Button>
                    </div>
                  </div>
                );
              })
            )}
          </CardContent>
        </Card>
      </div>

      <CreateWorkspaceDialog open={createOpen} onOpenChange={setCreateOpen} />

      <Dialog open={Boolean(renameTarget)} onOpenChange={(o) => !o && setRenameTarget(null)}>
        <DialogContent className='sm:max-w-sm'>
          <DialogHeader>
            <DialogTitle>Rename Workspace</DialogTitle>
            <DialogDescription>Update the display name for this workspace.</DialogDescription>
          </DialogHeader>
          <form onSubmit={(e) => void handleRenameSubmit(e)} className='space-y-4'>
            <div className='space-y-1.5'>
              <Label htmlFor='rename-ws-input'>Workspace Name</Label>
              <Input
                id='rename-ws-input'
                value={renameValue}
                onChange={(e) => setRenameValue(e.target.value)}
                minLength={2}
                maxLength={80}
                required
              />
            </div>
            <DialogFooter>
              <Button type='button' variant='outline' onClick={() => setRenameTarget(null)}>
                Cancel
              </Button>
              <Button type='submit' disabled={renaming}>
                {renaming ? 'Saving...' : 'Save Name'}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </PageContainer>
  );
}
