'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { IconEdit, IconLogout, IconPlus, IconTrash } from '@tabler/icons-react';
import { toast } from 'sonner';
import { useI18n } from '@/components/i18n/locale-provider';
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
  const { t } = useI18n();
  const router = useRouter();
  const { me, loading, refreshPermissions } = usePermissions();
  const [switchingId, setSwitchingId] = useState<string | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [renameTarget, setRenameTarget] = useState<{ id: string; name: string } | null>(null);
  const [renameValue, setRenameValue] = useState('');
  const [renaming, setRenaming] = useState(false);
  const [summaries, setSummaries] = useState<Record<string, { member_count: number; role_counts: Record<string, number> }>>({});
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [roster, setRoster] = useState<{ id: string; user_id: string; role: string; created_at: string | null }[]>([]);
  const [rosterLoading, setRosterLoading] = useState(false);
  const [transferringId, setTransferringId] = useState<string | null>(null);

  const activeWorkspace = me?.active_workspace;
  const workspaces = me?.workspaces ?? [];

  useEffect(() => {
    let active = true;
    void apiFetch('/api/v1/workspaces')
      .then(async (res) => {
        if (!active || !res.ok) return;
        const body = await res.json();
        const next: Record<string, { member_count: number; role_counts: Record<string, number> }> = {};
        for (const item of Array.isArray(body.items) ? body.items : []) {
          next[String(item.id)] = {
            member_count: Number(item.member_count ?? 0),
            role_counts: item.role_counts ?? {}
          };
        }
        if (active) setSummaries(next);
      })
      .catch(() => null);
    return () => {
      active = false;
    };
  }, []);

  async function toggleMembers(workspaceId: string) {
    if (expandedId === workspaceId) {
      setExpandedId(null);
      return;
    }
    setExpandedId(workspaceId);
    setRoster([]);
    setRosterLoading(true);
    const res = await apiFetch(`/api/v1/workspaces/${workspaceId}/members`).catch(() => null);
    if (res?.ok) {
      const body = await res.json();
      setRoster(Array.isArray(body.items) ? body.items : []);
    }
    setRosterLoading(false);
  }

  async function handleArchive(workspace: { id: string; name: string }) {
    const typed = window.prompt(t('flex.workspaces.archiveConfirm', { name: workspace.name }));
    if (typed === null) return;
    if (typed.trim() !== workspace.name) {
      toast.error(t('flex.workspaces.archiveMismatch'));
      return;
    }
    const res = await apiFetch(
      `/api/v1/workspaces/${workspace.id}?confirm_name=${encodeURIComponent(typed.trim())}&reason=archived%20from%20workspaces%20page`,
      { method: 'DELETE' }
    ).catch(() => null);
    if (!res?.ok) {
      toast.error(t('flex.workspaces.archiveFailed'));
      return;
    }
    toast.success(t('flex.workspaces.archived', { name: workspace.name }));
    await refreshPermissions();
    router.refresh();
  }

  async function handleLeave(workspace: { id: string; name: string }) {
    if (!window.confirm(t('flex.workspaces.leaveConfirm', { name: workspace.name }))) return;
    const res = await apiFetch(`/api/v1/workspaces/${workspace.id}/leave`, {
      method: 'POST'
    }).catch(() => null);
    if (!res?.ok) {
      toast.error(t('flex.workspaces.leaveFailed'));
      return;
    }
    toast.success(t('flex.workspaces.left', { name: workspace.name }));
    await refreshPermissions();
    router.refresh();
  }

  async function handleTransferOwner(workspaceId: string, userId: string) {
    if (!window.confirm(t('flex.workspaces.transferConfirm'))) return;
    setTransferringId(userId);
    const res = await apiFetch(`/api/v1/workspaces/${workspaceId}/transfer-owner`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_id: userId })
    }).catch(() => null);
    setTransferringId(null);
    if (!res?.ok) {
      toast.error(t('flex.workspaces.transferFailed'));
      return;
    }
    toast.success(t('flex.workspaces.transferred'));
    await refreshPermissions();
    if (expandedId === workspaceId) void toggleMembers(workspaceId);
    router.refresh();
  }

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
        toast.success(t('pagesD.workspaces.toast.switched', { name: workspaceName }));
        router.refresh();
      } else {
        toast.error(t('pagesD.workspaces.toast.switchFailed'));
      }
    } finally {
      setSwitchingId(null);
    }
  }

  async function handleRenameSubmit(e: React.SyntheticEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!renameTarget) return;
    const clean = renameValue.trim();
    if (clean.length < 2) {
      toast.error(t('pagesD.workspaces.error.nameTooShort'));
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
      toast.success(t('pagesD.workspaces.toast.renamed'));
      router.refresh();
    } else {
      toast.error(t('pagesD.workspaces.toast.renameFailed'));
    }
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div>
            <h1 className='text-2xl font-semibold tracking-tight'>{t('pagesD.workspaces.title')}</h1>
            <p className='text-muted-foreground text-sm'>
              {t('pagesD.workspaces.subtitle')}
            </p>
          </div>
          <Button onClick={() => setCreateOpen(true)}>
            <IconPlus className='mr-1.5 h-4 w-4' />
            {t('pagesD.workspaces.new')}
          </Button>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>{t('pagesD.workspaces.cardTitle')}</CardTitle>
            <CardDescription>
              {t('pagesD.workspaces.cardDescription')}
            </CardDescription>
          </CardHeader>
          <CardContent className='space-y-3'>
            {loading && workspaces.length === 0 ? (
              <p className='text-muted-foreground text-sm'>{t('pagesD.workspaces.loading')}</p>
            ) : workspaces.length === 0 ? (
              <p className='text-muted-foreground text-sm'>{t('pagesD.workspaces.empty')}</p>
            ) : (
              workspaces.map((ws) => {
                const isActive = ws.id === activeWorkspace?.id;
                const isOwner = ws.role === 'owner';
                const summary = summaries[ws.id];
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
                        {isActive && <Badge variant='outline'>{t('pagesD.workspaces.active')}</Badge>}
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
                          {t('pagesD.workspaces.rename')}
                        </Button>
                      )}
                      <Button
                        size='sm'
                        variant={isActive ? 'outline' : 'default'}
                        disabled={isActive || switchingId === ws.id}
                        onClick={() => void handleSwitch(ws.id, ws.name)}
                      >
                        {isActive
                          ? t('pagesD.workspaces.current')
                          : switchingId === ws.id
                            ? t('pagesD.workspaces.switching')
                            : t('pagesD.workspaces.switch')}
                      </Button>
                    </div>
                    <div className='basis-full border-t pt-2'>
                      <div className='flex flex-wrap items-center gap-2 text-xs'>
                        <span className='text-muted-foreground'>
                          {t('pagesD.workspaces.members.summary', { count: summary?.member_count ?? 0 })}
                        </span>
                        {Object.entries(summary?.role_counts ?? {}).map(([role, count]) => (
                          <Badge key={role} variant='outline' className='capitalize'>
                            {role}: {count}
                          </Badge>
                        ))}
                        {isOwner ? (
                          <Button
                            size='sm'
                            variant='ghost'
                            className='ml-auto h-7 text-xs text-destructive'
                            onClick={() => void handleArchive({ id: ws.id, name: ws.name })}
                          >
                            <IconTrash className='mr-1 h-3.5 w-3.5' />
                            {t('flex.workspaces.archive')}
                          </Button>
                        ) : (
                          <Button
                            size='sm'
                            variant='ghost'
                            className='ml-auto h-7 text-xs'
                            onClick={() => void handleLeave({ id: ws.id, name: ws.name })}
                          >
                            <IconLogout className='mr-1 h-3.5 w-3.5' />
                            {t('flex.workspaces.leave')}
                          </Button>
                        )}
                        <Button
                          size='sm'
                          variant='ghost'
                          className='h-7 text-xs'
                          onClick={() => void toggleMembers(ws.id)}
                        >
                          {expandedId === ws.id
                            ? t('pagesD.workspaces.members.hide')
                            : t('pagesD.workspaces.members.show')}
                        </Button>
                      </div>
                      {expandedId === ws.id && (
                        <div className='mt-2 space-y-1'>
                          {rosterLoading ? (
                            <p className='text-muted-foreground text-xs'>
                              {t('pagesD.workspaces.members.loading')}
                            </p>
                          ) : roster.length === 0 ? (
                            <p className='text-muted-foreground text-xs'>{t('pagesD.workspaces.members.empty')}</p>
                          ) : (
                            roster.map((member) => (
                              <div
                                key={member.id}
                                className='bg-muted/40 flex flex-wrap items-center justify-between gap-2 rounded px-2 py-1 text-xs'
                              >
                                <span className='truncate font-mono'>{member.user_id}</span>
                                <div className='flex items-center gap-2'>
                                  <Badge variant='secondary' className='capitalize'>
                                    {member.role}
                                  </Badge>
                                  {isOwner && member.role !== 'owner' && (
                                    <Button
                                      size='sm'
                                      variant='ghost'
                                      className='h-6 px-2 text-xs'
                                      disabled={transferringId === member.user_id}
                                      onClick={() => void handleTransferOwner(ws.id, member.user_id)}
                                    >
                                      {t('flex.workspaces.transfer')}
                                    </Button>
                                  )}
                                  <span className='text-muted-foreground tabular-nums'>
                                    {member.created_at ? new Date(member.created_at).toLocaleDateString() : '-'}
                                  </span>
                                </div>
                              </div>
                            ))
                          )}
                        </div>
                      )}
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
            <DialogTitle>{t('pagesD.workspaces.renameTitle')}</DialogTitle>
            <DialogDescription>{t('pagesD.workspaces.renameDescription')}</DialogDescription>
          </DialogHeader>
          <form onSubmit={(e) => void handleRenameSubmit(e)} className='space-y-4'>
            <div className='space-y-1.5'>
              <Label htmlFor='rename-ws-input'>{t('pagesD.workspaces.nameLabel')}</Label>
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
                {t('common.cancel')}
              </Button>
              <Button type='submit' disabled={renaming}>
                {renaming ? t('pagesD.workspaces.saving') : t('pagesD.workspaces.saveName')}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </PageContainer>
  );
}
