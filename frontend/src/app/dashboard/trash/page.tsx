'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import { IconRotateClockwise, IconTrash } from '@tabler/icons-react';
import { toast } from 'sonner';
import { AccessRestricted } from '@/components/access-restricted';
import { useI18n } from '@/components/i18n/locale-provider';
import PageContainer from '@/components/layout/page-container';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle
} from '@/components/ui/dialog';
import { apiFetch } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

interface TrashItem {
  type: string;
  id: string;
  name: string;
  deleted_at: string | null;
  purge_after: string | null;
  deleted_by: string | null;
  reason: string | null;
}

const TYPE_KEYS = {
  service: 'flex.trash.type.service',
  finding: 'flex.trash.type.finding',
  scan_run: 'flex.trash.type.scanRun',
  connector: 'flex.trash.type.connector',
  policy: 'flex.trash.type.policy',
  sbom: 'flex.trash.type.sbom',
  attestation: 'flex.trash.type.attestation',
  notifier: 'flex.trash.type.notifier',
  view: 'flex.trash.type.view',
  workspace: 'flex.trash.type.workspace'
} as const;

function typeKey(type: string) {
  return TYPE_KEYS[type as keyof typeof TYPE_KEYS] ?? 'flex.trash.type.other';
}

export default function TrashPage() {
  const { t } = useI18n();
  const { can, loading: permLoading } = usePermissions();
  const canRead = can('records:delete') || can('audit:read');
  const canDelete = can('records:delete');
  const canPurge = can('records:purge');

  const [items, setItems] = useState<TrashItem[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [filter, setFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [purgeTarget, setPurgeTarget] = useState<TrashItem | null>(null);
  const [purging, setPurging] = useState(false);
  const [views, setViews] = useState<Array<{ id: string; name: string; query: Record<string, string> }>>([]);
  const [viewName, setViewName] = useState('');
  const [selectedViewId, setSelectedViewId] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    const res = await apiFetch('/api/v1/trash', { cache: 'no-store' }).catch(() => null);
    if (res?.ok) {
      const body = await res.json();
      setItems(Array.isArray(body.items) ? body.items : []);
      setCounts(body.counts ?? {});
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    if (permLoading || !canRead) return;
    let active = true;
    void apiFetch('/api/v1/trash', { cache: 'no-store' })
      .then(async (res) => {
        if (!res.ok) return;
        const body = await res.json();
        if (!active) return;
        setItems(Array.isArray(body.items) ? body.items : []);
        setCounts(body.counts ?? {});
      })
      .catch(() => undefined)
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [permLoading, canRead]);

  const shown = useMemo(
    () => (filter ? items.filter((item) => item.type === filter) : items),
    [filter, items]
  );

  useEffect(() => {
    if (permLoading || !canRead) return;
    let active = true;
    void apiFetch('/api/v1/views?scope=trash')
      .then(async (res) => {
        if (!active || !res.ok) return;
        const body = await res.json();
        if (active) setViews(Array.isArray(body.items) ? body.items : []);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [permLoading, canRead]);

  async function saveTrashView() {
    if (!viewName.trim()) return;
    const res = await apiFetch('/api/v1/views', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: viewName.trim(), scope: 'trash', query: { type: filter } })
    }).catch(() => null);
    if (!res?.ok) {
      const body = res ? await res.json().catch(() => ({})) : {};
      toast.error(String(body.detail ?? t('flex.trash.views.saveFailed')));
      return;
    }
    const created = await res.json();
    setViews((prev) => [...prev, created]);
    setViewName('');
    toast.success(t('flex.trash.views.saved'));
  }

  function applyTrashView(id: string) {
    setSelectedViewId(id);
    const view = views.find((item) => item.id === id);
    if (!view) return;
    setFilter(String(view.query.type ?? ''));
  }

  async function deleteTrashView(id: string) {
    const res = await apiFetch(`/api/v1/views/${id}`, { method: 'DELETE' }).catch(() => null);
    if (!res?.ok) {
      toast.error(t('flex.trash.views.deleteFailed'));
      return;
    }
    setViews((prev) => prev.filter((item) => item.id !== id));
    if (selectedViewId === id) setSelectedViewId('');
  }

  async function restore(item: TrashItem) {
    setBusyId(item.id);
    const res = await apiFetch('/api/v1/records/bulk-restore', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: item.type, ids: [item.id] })
    }).catch(() => null);
    setBusyId(null);
    if (!res?.ok) {
      toast.error(t('flex.trash.error'));
      return;
    }
    toast.success(t('flex.trash.restored', { name: item.name }));
    void load();
  }

  async function purge() {
    if (!purgeTarget) return;
    setPurging(true);
    const res = await apiFetch('/api/v1/records/bulk-purge', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: purgeTarget.type, ids: [purgeTarget.id], force: true })
    }).catch(() => null);
    setPurging(false);
    setPurgeTarget(null);
    if (!res?.ok) {
      toast.error(t('flex.trash.error'));
      return;
    }
    toast.success(t('flex.trash.purged', { name: purgeTarget.name }));
    void load();
  }

  async function purgeExpired() {
    const res = await apiFetch('/api/v1/trash/purge-expired', { method: 'POST' }).catch(() => null);
    if (!res?.ok) {
      toast.error(t('flex.trash.error'));
      return;
    }
    toast.success(t('flex.trash.expiredPurged'));
    void load();
  }

  if (permLoading) {
    return <PageContainer><p className='text-muted-foreground text-sm'>{t('flex.trash.loading')}</p></PageContainer>;
  }
  if (!canRead) {
    return <AccessRestricted requiredPermission='records:delete' />;
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-start justify-between gap-3'>
          <div>
            <h1 className='text-2xl font-semibold tracking-tight'>{t('flex.trash.title')}</h1>
            <p className='text-muted-foreground text-sm'>{t('flex.trash.subtitle')}</p>
          </div>
          {canPurge && (
            <Button variant='outline' size='sm' onClick={() => void purgeExpired()}>
              <IconTrash className='mr-1.5 h-4 w-4' />
              {t('flex.trash.purgeExpired')}
            </Button>
          )}
        </div>

        <div className='grid gap-2 sm:grid-cols-3 lg:grid-cols-5'>
          {Object.entries(counts)
            .filter(([, value]) => value > 0)
            .map(([key, value]) => (
              <Card key={key}>
                <CardContent className='p-3'>
                  <div className='text-muted-foreground text-xs'>{t(typeKey(key))}</div>
                  <div className='text-xl font-semibold tabular-nums'>{value}</div>
                </CardContent>
              </Card>
            ))}
        </div>

        <Card>
          <CardHeader className='flex flex-row items-start justify-between gap-3'>
            <div>
              <CardTitle className='text-base'>{t('flex.trash.listTitle')}</CardTitle>
              <CardDescription>{t('flex.trash.listDescription')}</CardDescription>
            </div>
            <div className='flex flex-wrap items-center gap-2'>
              <select
                aria-label={t('flex.trash.type')}
                value={filter}
                onChange={(event) => setFilter(event.target.value)}
                className='border-input bg-background h-8 rounded-md border px-2 text-sm'
              >
                <option value=''>{t('flex.trash.allTypes')}</option>
                {Object.keys(TYPE_KEYS).map((key) => (
                  <option key={key} value={key}>
                    {t(typeKey(key))}
                  </option>
                ))}
              </select>
              {views.length > 0 && (
                <select
                  aria-label={t('flex.trash.views.label')}
                  value={selectedViewId}
                  onChange={(event) => event.target.value && applyTrashView(event.target.value)}
                  className='border-input bg-background h-8 rounded-md border px-2 text-sm'
                >
                  <option value=''>{t('flex.trash.views.label')}</option>
                  {views.map((view) => (
                    <option key={view.id} value={view.id}>{view.name}</option>
                  ))}
                </select>
              )}
              {canDelete && (
                <div className='flex items-center gap-1'>
                  <Input
                    value={viewName}
                    onChange={(event) => setViewName(event.target.value)}
                    placeholder={t('flex.trash.views.namePlaceholder')}
                    className='h-8 w-36 text-xs'
                  />
                  <Button size='sm' variant='outline' disabled={!viewName.trim()} onClick={() => void saveTrashView()}>
                    {t('flex.trash.views.save')}
                  </Button>
                  {views.length > 0 && (
                    <Button
                      size='sm'
                      variant='ghost'
                      aria-label={t('flex.trash.views.delete')}
                      disabled={!selectedViewId}
                      onClick={() => void deleteTrashView(selectedViewId)}
                    >
                      <IconTrash className='h-3.5 w-3.5' />
                    </Button>
                  )}
                </div>
              )}
            </div>
          </CardHeader>
          <CardContent>
            {loading ? (
              <p className='text-muted-foreground text-sm'>{t('flex.trash.loading')}</p>
            ) : shown.length === 0 ? (
              <p className='text-muted-foreground text-sm'>{t('flex.trash.empty')}</p>
            ) : (
              <div className='overflow-x-auto rounded-md border'>
                <table className='w-full text-left text-sm'>
                  <thead className='bg-muted/50 text-muted-foreground text-xs uppercase'>
                    <tr>
                      <th className='px-3 py-2'>{t('flex.trash.name')}</th>
                      <th className='px-3 py-2'>{t('flex.trash.type')}</th>
                      <th className='px-3 py-2'>{t('flex.trash.deletedAt')}</th>
                      <th className='px-3 py-2'>{t('flex.trash.purgeAfter')}</th>
                      <th className='px-3 py-2'>{t('flex.trash.reason')}</th>
                      <th className='px-3 py-2 text-right'>{t('flex.trash.actions')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {shown.map((item) => (
                      <tr key={`${item.type}-${item.id}`} className='border-t'>
                        <td className='max-w-[18rem] truncate px-3 py-2 font-medium'>{item.name}</td>
                        <td className='px-3 py-2'>
                          <Badge variant='secondary'>{t(typeKey(item.type))}</Badge>
                        </td>
                        <td className='text-muted-foreground px-3 py-2 font-mono text-xs'>
                          {item.deleted_at ? item.deleted_at.slice(0, 16).replace('T', ' ') : '-'}
                        </td>
                        <td className='text-muted-foreground px-3 py-2 font-mono text-xs'>
                          {item.purge_after ? item.purge_after.slice(0, 10) : '-'}
                        </td>
                        <td className='text-muted-foreground max-w-[16rem] truncate px-3 py-2 text-xs'>
                          {item.reason ?? '-'}
                        </td>
                        <td className='px-3 py-2 text-right'>
                          <div className='flex justify-end gap-1'>
                            {canDelete && (
                              <Button
                                size='sm'
                                variant='outline'
                                disabled={busyId === item.id}
                                onClick={() => void restore(item)}
                              >
                                <IconRotateClockwise className='mr-1 h-3.5 w-3.5' />
                                {t('flex.trash.restore')}
                              </Button>
                            )}
                            {canPurge && (
                              <Button
                                size='sm'
                                variant='destructive'
                                disabled={busyId === item.id}
                                onClick={() => setPurgeTarget(item)}
                              >
                                <IconTrash className='mr-1 h-3.5 w-3.5' />
                                {t('flex.trash.purge')}
                              </Button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Dialog open={Boolean(purgeTarget)} onOpenChange={(open) => !open && setPurgeTarget(null)}>
        <DialogContent className='sm:max-w-md'>
          <DialogHeader>
            <DialogTitle>{t('flex.trash.purgeTitle')}</DialogTitle>
            <DialogDescription>
              {t('flex.trash.purgeDescription', { name: purgeTarget?.name ?? '' })}
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant='outline' onClick={() => setPurgeTarget(null)}>
              {t('common.cancel')}
            </Button>
            <Button variant='destructive' disabled={purging} onClick={() => void purge()}>
              {purging ? t('flex.trash.purging') : t('flex.trash.purgeConfirm')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </PageContainer>
  );
}
