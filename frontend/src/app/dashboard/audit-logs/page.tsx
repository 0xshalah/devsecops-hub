'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  IconChevronDown,
  IconChevronRight,
  IconDownload,
  IconLock,
  IconRefresh
} from '@tabler/icons-react';
import { AccessRestricted } from '@/components/access-restricted';
import { ColumnPicker, useColumnVisibility } from '@/components/column-picker';
import { useI18n } from '@/components/i18n/locale-provider';
import PageContainer from '@/components/layout/page-container';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { toast } from 'sonner';
import { apiFetch } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

const AUDIT_COLUMNS = [
  { key: 'action', labelKey: 'flex.columns.action' },
  { key: 'actor', labelKey: 'flex.columns.actor' },
  { key: 'resource', labelKey: 'flex.columns.resource' },
  { key: 'time', labelKey: 'flex.columns.time' }
] as const;

interface SavedAuditView {
  id: string;
  name: string;
  query: Record<string, string>;
  is_shared: boolean;
  is_mine?: boolean;
}

interface AuditLogItem {
  id: string;
  workspace_id: string;
  actor_id?: string | null;
  actor_type?: string;
  actor_email?: string | null;
  action: string;
  resource_type?: string;
  resource_id?: string | null;
  reason?: string | null;
  metadata_json?: Record<string, unknown>;
  metadata?: Record<string, unknown>;
  created_at: string;
}

function sanitizeCsvCell(value: unknown): string {
  const raw = value === null || value === undefined ? '' : String(value);
  const neutralized = /^[=+\-@\t\r]/.test(raw) ? `'${raw}` : raw;
  const escaped = neutralized.split(String.fromCharCode(34)).join(String.fromCharCode(34, 34));
  return String.fromCharCode(34) + escaped + String.fromCharCode(34);
}

function downloadFile(content: string, filename: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export default function AuditLogsPage() {
  const { t } = useI18n();
  const { can, loading: permLoading } = usePermissions();
  const canRead = can('audit:read');

  const [items, setItems] = useState<AuditLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [offset, setOffset] = useState(0);
  const limit = 100;

  const [actionFilter, setActionFilter] = useState('');
  const [actorFilter, setActorFilter] = useState('');
  const [windowFilter, setWindowFilter] = useState<'all' | '24h' | '7d' | '30d'>('all');
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [fetchedAt, setFetchedAt] = useState<number>(0);
  const [totalEntries, setTotalEntries] = useState(0);
  const [liveTail, setLiveTail] = useState<boolean>(false);
  const [views, setViews] = useState<SavedAuditView[]>([]);
  const [viewName, setViewName] = useState('');
  const [savingView, setSavingView] = useState(false);
  const [activeViewId, setActiveViewId] = useState('');
  const columns = useColumnVisibility('dsh.audit.columns');
  const inFlightRef = useRef<boolean>(false);

  const loadViews = useCallback(async () => {
    const res = await apiFetch('/api/v1/views?scope=audit_logs').catch(() => null);
    if (res?.ok) {
      const data = await res.json();
      setViews(Array.isArray(data.items) ? data.items : []);
    }
  }, []);

  const loadLogsSilent = useCallback(async (pageOffset: number) => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    try {
      const res = await apiFetch(`/api/v1/audit-logs?limit=${limit}&offset=${pageOffset}`).catch(() => null);
      if (res?.ok) {
        const data = await res.json();
        setItems(Array.isArray(data.items) ? data.items : []);
        setFetchedAt(Date.now());
      }
    } finally {
      inFlightRef.current = false;
    }
  }, [t]);

  const buildAuditQuery = useCallback(
    (pageOffset: number) => {
      const params = new URLSearchParams();
      params.set('limit', String(limit));
      params.set('offset', String(pageOffset));
      if (actionFilter.trim()) params.set('action', actionFilter.trim());
      if (actorFilter.trim()) params.set('actor_email', actorFilter.trim());
      if (windowFilter !== 'all') {
        const hours = windowFilter === '24h' ? 24 : windowFilter === '7d' ? 168 : 720;
        params.set('date_from', new Date(Date.now() - hours * 3600_000).toISOString());
      }
      return params.toString();
    },
    [actionFilter, actorFilter, windowFilter]
  );

  const loadLogs = useCallback(async (pageOffset: number) => {
    setLoading(true);
    setError(null);
    const res = await apiFetch(`/api/v1/audit-logs?${buildAuditQuery(pageOffset)}`).catch(() => null);
    if (!res || !res.ok) {
      setError(t('pagesD.audit.error.load'));
      setLoading(false);
      return;
    }
    const data = await res.json();
    setItems(Array.isArray(data.items) ? data.items : []);
    setTotalEntries(Number(data.total ?? (data.items ?? []).length));
    setFetchedAt(Date.now());
    setLoading(false);
  }, [t, buildAuditQuery]);

  useEffect(() => {
    if (permLoading || !canRead) return;
    let active = true;
    void apiFetch(`/api/v1/audit-logs?${buildAuditQuery(offset)}`)
      .then(async (res) => {
        if (!active) return;
        if (!res.ok) {
          setError(t('pagesD.audit.error.load'));
          setLoading(false);
          return;
        }
        const data = await res.json();
        if (!active) return;
        setItems(Array.isArray(data.items) ? data.items : []);
        setTotalEntries(Number(data.total ?? (data.items ?? []).length));
        setFetchedAt(Date.now());
        setLoading(false);
      })
      .catch(() => {
        if (!active) return;
        setError(t('pagesD.audit.error.load'));
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [permLoading, canRead, offset, buildAuditQuery, t]);

  useEffect(() => {
    if (!liveTail || permLoading || !canRead) return;
    const intervalId = setInterval(() => {
      if (typeof document !== 'undefined' && document.hidden) return;
      void loadLogsSilent(offset);
    }, 15_000);
    const onVisibility = () => {
      if (typeof document !== 'undefined' && !document.hidden) {
        void loadLogsSilent(offset);
      }
    };
    document.addEventListener('visibilitychange', onVisibility);
    return () => {
      clearInterval(intervalId);
      document.removeEventListener('visibilitychange', onVisibility);
    };
  }, [liveTail, permLoading, canRead, offset, loadLogsSilent]);

  const filtered = useMemo(() => {
    const now = fetchedAt;
    const windowMs =
      windowFilter === '24h'
        ? 86400000
        : windowFilter === '7d'
          ? 7 * 86400000
          : windowFilter === '30d'
            ? 30 * 86400000
            : null;
    const actQ = actionFilter.trim().toLowerCase();
    const usrQ = actorFilter.trim().toLowerCase();

    return items.filter((row) => {
      if (actQ && !row.action.toLowerCase().includes(actQ)) return false;
      const actorLabel = `${row.actor_email || ''} ${row.actor_id || ''} ${row.actor_type || ''}`.toLowerCase();
      if (usrQ && !actorLabel.includes(usrQ)) return false;
      if (windowMs !== null && now > 0 && row.created_at) {
        const ts = Date.parse(row.created_at);
        if (!Number.isNaN(ts) && now - ts > windowMs) return false;
      }
      return true;
    });
  }, [items, actionFilter, actorFilter, windowFilter, fetchedAt]);

  async function saveView() {
    const name = viewName.trim();
    if (!name) return;
    setSavingView(true);
    const res = await apiFetch('/api/v1/views', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name,
        scope: 'audit_logs',
        query: {
          action: actionFilter.trim(),
          actor_email: actorFilter.trim(),
          window: windowFilter
        }
      })
    }).catch(() => null);
    if (res?.ok) {
      toast.success(t('flex.audit.views.saved'));
      setViewName('');
      await loadViews();
    } else {
      toast.error(t('flex.audit.views.saveFailed'));
    }
    setSavingView(false);
  }

  function applyView(viewId: string) {
    setActiveViewId(viewId);
    if (!viewId) return;
    const view = views.find((item) => item.id === viewId);
    if (!view) return;
    const query = view.query ?? {};
    setActionFilter(query.action ?? '');
    setActorFilter(query.actor_email ?? '');
    const window = query.window;
    setWindowFilter(window === '24h' || window === '7d' || window === '30d' ? window : 'all');
    setOffset(0);
  }

  async function deleteView() {
    if (!activeViewId) return;
    const res = await apiFetch(`/api/v1/views/${activeViewId}`, { method: 'DELETE' }).catch(() => null);
    if (res?.ok) {
      toast.success(t('flex.audit.views.deleted'));
      setActiveViewId('');
      await loadViews();
    }
  }

  if (permLoading) {
    return <PageContainer><div className='p-6 text-sm text-muted-foreground'>{t('pagesD.audit.loadingPermissions')}</div></PageContainer>;
  }
  if (!canRead) {
    return <AccessRestricted requiredPermission='audit:read' />;
  }

  function exportCsv() {
    const headers = ['created_at', 'action', 'actor_type', 'actor_email', 'resource_type', 'resource_id', 'reason', 'metadata'];
    const rows = filtered.map((r) => {
      const meta = r.metadata_json ?? r.metadata ?? {};
      return [
        r.created_at,
        r.action,
        r.actor_type ?? 'human',
        r.actor_email ?? r.actor_id ?? '',
        r.resource_type ?? '',
        r.resource_id ?? '',
        r.reason ?? '',
        JSON.stringify(meta)
      ]
        .map(sanitizeCsvCell)
        .join(',');
    });
    downloadFile([headers.join(','), ...rows].join('\n'), `audit-logs-${Date.now()}.csv`, 'text/csv;charset=utf-8');
  }

  function exportJson() {
    downloadFile(JSON.stringify(filtered, null, 2), `audit-logs-${Date.now()}.json`, 'application/json');
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div>
            <div className='flex items-center gap-2'>
              <h1 className='text-2xl font-bold tracking-tight'>{t('pagesD.audit.title')}</h1>
              <p className='text-muted-foreground text-sm tabular-nums'>{t('flex.audit.total', { total: totalEntries })}</p>
              <Badge variant='secondary' className='gap-1 font-mono text-[11px]'>
                <IconLock className='h-3 w-3' />
                {t('pagesD.audit.badge')}
              </Badge>
            </div>
            <p className='text-sm text-muted-foreground'>
              {t('pagesD.audit.subtitle')}
            </p>
          </div>
          <div className='flex flex-wrap items-center gap-2'>
            <ColumnPicker
              label={t('flex.columns.label')}
              hidden={columns.hidden}
              toggle={columns.toggle}
              columns={AUDIT_COLUMNS.map((column) => ({ key: column.key, label: t(column.labelKey) }))}
            />
            <div className='flex items-center gap-2 rounded-md border px-2.5 py-1'>
              <Switch id='audit-live-tail' checked={liveTail} onCheckedChange={setLiveTail} />
              <Label htmlFor='audit-live-tail' className='cursor-pointer text-xs'>
                {t('pagesD.audit.liveTail')}
              </Label>
            </div>
            <Button variant='outline' size='sm' onClick={() => void loadLogs(offset)}>
              <IconRefresh className='mr-1.5 h-4 w-4' />
              {t('pagesD.audit.refresh')}
            </Button>
            <Button variant='outline' size='sm' onClick={exportCsv} disabled={filtered.length === 0}>
              <IconDownload className='mr-1.5 h-4 w-4' />
              {t('pagesD.audit.exportCsv')}
            </Button>
            <Button variant='outline' size='sm' onClick={exportJson} disabled={filtered.length === 0}>
              <IconDownload className='mr-1.5 h-4 w-4' />
              {t('pagesD.audit.exportJson')}
            </Button>
          </div>
        </div>

        <Card>
          <CardHeader className='pb-3'>
            <CardTitle className='text-sm'>{t('pagesD.audit.filter.title')}</CardTitle>
            <CardDescription className='text-xs tabular-nums'>
              {t('pagesD.audit.filter.summary', {
                shown: filtered.length,
                total: items.length,
                offset
              })}
              {fetchedAt > 0
                ? ` \u00B7 ${t('pagesD.audit.filter.lastUpdated', {
                    time: new Date(fetchedAt).toLocaleTimeString()
                  })}`
                : ''}
            </CardDescription>
          </CardHeader>
          <CardContent className='grid gap-3 md:grid-cols-3'>
            <div className='flex flex-wrap items-center gap-2 md:col-span-3'>
              <Input
                className='h-8 w-44'
                placeholder={t('flex.audit.views.namePlaceholder')}
                value={viewName}
                onChange={(e) => setViewName(e.target.value)}
              />
              <Button
                size='sm'
                variant='outline'
                onClick={() => void saveView()}
                disabled={!viewName.trim() || savingView}
              >
                {t('flex.audit.views.save')}
              </Button>
              <select
                aria-label={t('flex.audit.views.label')}
                value={activeViewId}
                onChange={(e) => applyView(e.target.value)}
                onFocus={() => void loadViews()}
                className='flex h-8 rounded-md border border-input bg-background px-2 text-xs'
              >
                <option value=''>{t('flex.audit.views.label')}</option>
                {views.map((view) => (
                  <option key={view.id} value={view.id}>
                    {view.name}
                  </option>
                ))}
              </select>
              {activeViewId && (
                <Button size='sm' variant='ghost' onClick={() => void deleteView()}>
                  {t('flex.audit.views.delete')}
                </Button>
              )}
            </div>
            <Input
              placeholder={t('pagesD.audit.filter.actionPlaceholder')}
              value={actionFilter}
              onChange={(e) => setActionFilter(e.target.value)}
            />
            <Input
              placeholder={t('pagesD.audit.filter.actorPlaceholder')}
              value={actorFilter}
              onChange={(e) => setActorFilter(e.target.value)}
            />
            <select
              aria-label={t('pagesD.audit.filter.timeRangeAria')}
              value={windowFilter}
              onChange={(e) => setWindowFilter(e.target.value as 'all' | '24h' | '7d' | '30d')}
              className='flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm'
            >
              <option value='all'>{t('pagesD.audit.filter.allTime')}</option>
              <option value='24h'>{t('pagesD.audit.filter.last24h')}</option>
              <option value='7d'>{t('pagesD.audit.filter.last7d')}</option>
              <option value='30d'>{t('pagesD.audit.filter.last30d')}</option>
            </select>
          </CardContent>
        </Card>

        {error && (
          <div className='rounded-md border border-destructive/40 bg-destructive/10 px-4 py-2.5 text-sm text-destructive'>
            {error}
          </div>
        )}

        <Card>
          <CardContent className='p-0'>
            {loading ? (
              <div className='p-6 text-sm text-muted-foreground'>{t('pagesD.audit.loading')}</div>
            ) : filtered.length === 0 ? (
              <div className='p-8 text-center text-sm text-muted-foreground'>
                {t('pagesD.audit.empty')}
              </div>
            ) : (
              <div className='divide-y'>
                {filtered.map((row) => {
                  const isExpanded = expandedId === row.id;
                  const meta = row.metadata_json ?? row.metadata ?? {};
                  return (
                    <div key={row.id} className='text-xs'>
                      <button
                        type='button'
                        onClick={() => setExpandedId(isExpanded ? null : row.id)}
                        className='flex w-full cursor-pointer items-center justify-between gap-4 px-4 py-3 text-left hover:bg-muted/40'
                      >
                        <div className='flex min-w-0 items-center gap-3'>
                          {isExpanded ? (
                            <IconChevronDown className='h-4 w-4 shrink-0 text-muted-foreground' />
                          ) : (
                            <IconChevronRight className='h-4 w-4 shrink-0 text-muted-foreground' />
                          )}
                          <div className='min-w-0'>
                            <div className='flex flex-wrap items-center gap-2'>
                              {columns.isVisible('action') && (
                                <Badge variant='outline' className='font-mono text-[11px]'>
                                  {row.action}
                                </Badge>
                              )}
                              {columns.isVisible('actor') && (
                                <span className='font-medium text-foreground'>
                                  {row.actor_email || row.actor_id || 'system'}
                                </span>
                              )}
                              {columns.isVisible('actor') && row.actor_type && (
                                <span className='text-[10px] uppercase text-muted-foreground'>
                                  ({row.actor_type})
                                </span>
                              )}
                            </div>
                            {columns.isVisible('resource') && row.resource_type && (
                              <div className='mt-0.5 truncate font-mono text-[11px] text-muted-foreground'>
                                {row.resource_type}
                                {row.resource_id ? `: ${row.resource_id}` : ''}
                              </div>
                            )}
                          </div>
                        </div>
                        {columns.isVisible('time') && (
                          <span className='shrink-0 font-mono text-[11px] text-muted-foreground tabular-nums'>
                            {row.created_at ? new Date(row.created_at).toLocaleString() : '-'}
                          </span>
                        )}
                      </button>
                      {isExpanded && (
                        <div className='border-t bg-muted/20 px-11 py-3'>
                          {row.reason && (
                            <div className='mb-2 text-xs'>
                              <span className='font-medium'>{t('pagesD.audit.reason')}</span> {row.reason}
                            </div>
                          )}
                          <pre className='overflow-x-auto rounded-md border bg-background p-3 font-mono text-[11px]'>
                            {JSON.stringify(meta, null, 2)}
                          </pre>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>

        <div className='flex items-center justify-between'>
          <Button
            variant='outline'
            size='sm'
            disabled={offset === 0}
            onClick={() => setOffset((o) => Math.max(0, o - limit))}
          >
            {t('pagesD.audit.prev')}
          </Button>
          <span className='font-mono text-xs text-muted-foreground tabular-nums'>
            {t('pagesD.audit.offset', { offset })}
          </span>
          <Button
            variant='outline'
            size='sm'
            disabled={items.length < limit}
            onClick={() => setOffset((o) => o + limit)}
          >
            {t('pagesD.audit.next')}
          </Button>
        </div>
      </div>
    </PageContainer>
  );
}
