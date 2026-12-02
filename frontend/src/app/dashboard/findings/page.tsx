'use client';

import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { AccessRestricted } from '@/components/access-restricted';
import { ColumnPicker, useColumnVisibility } from '@/components/column-picker';
import { useI18n, useOptionalI18n } from '@/components/i18n/locale-provider';
import PageContainer from '@/components/layout/page-container';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle
} from '@/components/ui/dialog';
import { toast } from 'sonner';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { FindingDetailDrawer, type FindingItem, type FindingStatus } from '@/features/findings/finding-detail-drawer';
import { useScanRunsRealtime } from '@/hooks/use-scan-runs-realtime';
import { apiFetch } from '@/lib/auth-client';
import type { DictKey, Translator } from '@/lib/i18n/config';
import { usePermissions } from '@/lib/permissions';

type FilterPreset = 'all_open' | 'kev' | 'high_epss' | 'sla_overdue' | 'risk_accepted';

const SORT_OPTIONS: { value: string; labelKey: DictKey }[] = [
  { value: 'risk', labelKey: 'flex.findings.sort.risk' },
  { value: 'epss', labelKey: 'flex.findings.sort.epss' },
  { value: 'cvss', labelKey: 'flex.findings.sort.cvss' },
  { value: 'newest', labelKey: 'flex.findings.sort.newest' },
  { value: 'oldest', labelKey: 'flex.findings.sort.oldest' },
  { value: 'sla', labelKey: 'flex.findings.sort.sla' },
  { value: 'severity', labelKey: 'flex.findings.sort.severity' }
];

const QUICK_CHIPS: { id: FilterPreset; labelKey: DictKey }[] = [
  { id: 'all_open', labelKey: 'pagesA.findings.chip.allOpen' },
  { id: 'kev', labelKey: 'pagesA.findings.chip.kev' },
  { id: 'high_epss', labelKey: 'pagesA.findings.chip.highEpss' },
  { id: 'sla_overdue', labelKey: 'pagesA.findings.chip.slaOverdue' },
  { id: 'risk_accepted', labelKey: 'pagesA.findings.chip.riskAccepted' }
];

function formatSlaLabel(item: FindingItem, nowMs: number, t: Translator): string {
  if (item.status === 'resolved') return t('pagesA.findings.sla.resolved');
  if (item.status === 'false_positive') return t('pagesA.findings.sla.falsePositive');
  if (item.status === 'risk_accepted') {
    return item.risk_accepted_until
      ? t('pagesA.findings.sla.acceptedUntil', { date: item.risk_accepted_until.slice(0, 10) })
      : t('pagesA.findings.sla.riskAccepted');
  }
  if (!item.sla_due_at || nowMs <= 0) return t('pagesA.findings.sla.none');
  const diffDays = Math.ceil((new Date(item.sla_due_at).getTime() - nowMs) / 86_400_000);
  return diffDays < 0
    ? t('pagesA.findings.sla.overdue', { days: Math.abs(diffDays) })
    : t('pagesA.findings.sla.left', { days: diffDays });
}

function FindingsContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { t } = useI18n();
  const { me, can, loading: permLoading } = usePermissions();
  const canRead = can('findings:read');
  const workspaceId = me?.active_workspace?.id ?? null;

  const [query, setQuery] = useState(searchParams.get('q') ?? '');
  const [items, setItems] = useState<FindingItem[]>([]);
  const [total, setTotal] = useState(0);
  const [views, setViews] = useState<{ id: string; name: string; query: Record<string, string>; is_shared: boolean }[]>([]);
  const [viewName, setViewName] = useState('');
  const [savingView, setSavingView] = useState(false);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [bulkOpen, setBulkOpen] = useState(false);
  const [bulkStatus, setBulkStatus] = useState<'resolved' | 'in_progress' | 'false_positive'>('resolved');
  const [bulkReason, setBulkReason] = useState('');
  const [bulkBusy, setBulkBusy] = useState(false);
  const columns = useColumnVisibility('dsh.findings.columns');

  const loadViews = useCallback(async () => {
    const res = await apiFetch('/api/v1/views?scope=findings').catch(() => null);
    if (res?.ok) {
      const data = await res.json();
      setViews(data.items ?? []);
    }
  }, []);


  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<FindingItem | null>(null);
  const [lastSyncedAt, setLastSyncedAt] = useState<number>(0);

  const inFlightRef = useRef(false);
  const debounceTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const qParam = searchParams.get('q');
  const kevParam = searchParams.get('kev_only') === 'true' || searchParams.get('kev') === 'true';
  const pageParam = Math.max(Number(searchParams.get('page') ?? '1') || 1, 1);
  const sizeParam = Number(searchParams.get('page_size') ?? '20') || 20;
  const sortParam = (searchParams.get('sort') ?? 'risk') as 'risk' | 'epss' | 'cvss' | 'newest' | 'oldest' | 'sla' | 'severity';
  const overdueParam = searchParams.get('sla_overdue') === 'true';
  const minEpssParam = searchParams.get('min_epss');
  const statusParam = searchParams.get('status');
  const ageBucketParam = searchParams.get('age_bucket');
  const severityParam = searchParams.get('severity');
  const serviceParam = searchParams.get('service_id');

  const activeChip: FilterPreset =
    kevParam ? 'kev'
    : overdueParam ? 'sla_overdue'
    : minEpssParam ? 'high_epss'
    : statusParam === 'risk_accepted' ? 'risk_accepted'
    : 'all_open';

  const queryString = useMemo(() => {
    const params = new URLSearchParams();
    if (qParam) params.set('q', qParam);
    if (statusParam) params.set('status', statusParam);
    if (kevParam) params.set('kev_only', 'true');
    if (overdueParam) params.set('sla_overdue', 'true');
    if (minEpssParam) params.set('min_epss', minEpssParam);
    if (ageBucketParam) params.set('age_bucket', ageBucketParam);
    if (severityParam) params.set('severity', severityParam);
    if (serviceParam) params.set('service_id', serviceParam);
    params.set('sort', sortParam);
    params.set('page', String(pageParam));
    params.set('page_size', String(sizeParam));
    return params.toString();
  }, [ageBucketParam, kevParam, minEpssParam, overdueParam, qParam, serviceParam, severityParam, statusParam, sortParam, pageParam, sizeParam]);

  const fetchFindingsSilent = useCallback(async (qs: string) => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    try {
      const res = await apiFetch(`/api/v1/findings?${qs}`).catch(() => null);
      if (res?.ok) {
        const data = await res.json();
        setItems(data.items ?? []);
        setTotal(data.total ?? 0);
        setLastSyncedAt(Date.now());
      }
    } finally {
      inFlightRef.current = false;
    }
  }, []);

  useEffect(() => {
    if (permLoading || !canRead) return;
    let active = true;
    void apiFetch(`/api/v1/findings?${queryString}`)
      .then(async (res) => {
        if (!active) return;
        if (res.ok) {
          const data = await res.json();
          if (active) {
            setItems(data.items ?? []);
            setTotal(data.total ?? 0);
            setLastSyncedAt(Date.now());
          }
        }
        if (active) setLoading(false);
      })
      .catch(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [permLoading, canRead, queryString]);

  useEffect(() => {
    return () => {
      if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    };
  }, []);

  const handleRealtimeScanEvent = useCallback(() => {
    if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    debounceTimerRef.current = setTimeout(() => {
      void fetchFindingsSilent(queryString);
    }, 1000);
  }, [fetchFindingsSilent, queryString]);

  const { status: rtStatus, reconnect } = useScanRunsRealtime({
    workspaceId: canRead ? workspaceId : null,
    onEvent: handleRealtimeScanEvent
  });

  if (permLoading) {
    return <PageContainer><div className='p-6 text-sm text-muted-foreground'>{t('pagesA.findings.loadPermissions')}</div></PageContainer>;
  }
  if (!canRead) {
    return <AccessRestricted requiredPermission='findings:read' />;
  }

  function removeParam(key: string) {
    const next = new URLSearchParams(searchParams.toString());
    next.delete(key);
    router.replace(`/dashboard/findings?${next.toString()}`);
  }

  function applyChip(chip: FilterPreset) {
    const next = new URLSearchParams();
    if (query.trim()) next.set('q', query.trim());
    if (chip === 'all_open') next.set('status', 'open');
    if (chip === 'kev') {
      next.set('kev_only', 'true');
      next.set('status', 'open');
    }
    if (chip === 'high_epss') next.set('min_epss', '0.5');
    if (chip === 'sla_overdue') {
      next.set('sla_overdue', 'true');
      next.set('status', 'open');
    }
    if (chip === 'risk_accepted') next.set('status', 'risk_accepted');
    router.replace(`/dashboard/findings?${next.toString()}`);
  }

  function handleSearchSubmit(e: React.SyntheticEvent<HTMLFormElement>) {
    e.preventDefault();
    const next = new URLSearchParams(searchParams.toString());
    if (query.trim()) next.set('q', query.trim());
    else next.delete('q');
    router.replace(`/dashboard/findings?${next.toString()}`);
  }

  async function handleSelectRow(item: FindingItem) {
    setSelected(item);
    const res = await apiFetch(`/api/v1/findings/${item.id}`).catch(() => null);
    if (res?.ok) {
      setSelected(await res.json());
    }
  }

  async function handleTriageSubmit(
    findingId: string,
    payload: { status: FindingStatus; triage_reason: string; risk_accepted_until?: string; assigned_to?: string }
  ) {
    const res = await apiFetch(`/api/v1/findings/${findingId}/triage`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: t('pagesA.findings.triage.failed') }));
      throw new Error(err.detail ?? t('pagesA.findings.triage.failed'));
    }
    const updated: FindingItem = await res.json();
    setSelected(updated);
    setItems((prev) => prev.map((r) => (r.id === updated.id ? { ...r, ...updated } : r)));
  }

  function setParams(patch: Record<string, string | null>) {
    const next = new URLSearchParams(searchParams.toString());
    for (const [key, value] of Object.entries(patch)) {
      if (value === null || value === '') next.delete(key);
      else next.set(key, value);
    }
    // Any filter change restarts at page 1 unless the change is the page itself.
    if (!('page' in patch)) next.delete('page');
    router.replace(`/dashboard/findings?${next.toString()}`);
  }

  const totalPages = Math.max(Math.ceil(total / sizeParam), 1);

  async function saveView() {
    const name = viewName.trim();
    if (!name) return;
    setSavingView(true);
    const res = await apiFetch('/api/v1/views', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name,
        scope: 'findings',
        query: Object.fromEntries(new URLSearchParams(queryString).entries())
      })
    }).catch(() => null);
    if (res?.ok) {
      toast.success(t('flex.findings.views.saved'));
      setViewName('');
      await loadViews();
    } else {
      toast.error(t('flex.findings.views.saveFailed'));
    }
    setSavingView(false);
  }

  function applyView(viewQuery: Record<string, string>) {
    const next = new URLSearchParams();
    for (const [key, value] of Object.entries(viewQuery ?? {})) next.set(key, String(value));
    router.replace(`/dashboard/findings?${next.toString()}`);
  }

  async function deleteView(id: string) {
    const res = await apiFetch(`/api/v1/views/${id}`, { method: 'DELETE' }).catch(() => null);
    if (res?.ok) {
      toast.success(t('flex.findings.views.deleted'));
      await loadViews();
    }
  }

  async function bulkArchive() {
    if (selectedIds.length === 0) return;
    if (!window.confirm(t('flex.bulk.archiveConfirm', { count: selectedIds.length }))) return;
    setBulkBusy(true);
    const res = await apiFetch('/api/v1/records/bulk-archive', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        type: 'finding',
        ids: selectedIds,
        reason: t('flex.bulk.archiveReason')
      })
    }).catch(() => null);
    setBulkBusy(false);
    if (res?.ok) {
      const data = await res.json();
      toast.success(t('flex.bulk.archived', { count: data.count ?? selectedIds.length }));
      setSelectedIds([]);
      void fetchFindingsSilent(queryString);
    } else {
      toast.error(t('flex.bulk.archiveFailed'));
    }
  }

  async function submitBulkTriage() {
    if (selectedIds.length === 0) return;
    setBulkBusy(true);
    const res = await apiFetch('/api/v1/findings/bulk-triage', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        ids: selectedIds,
        status: bulkStatus,
        triage_reason: bulkReason.trim() || undefined
      })
    }).catch(() => null);
    if (res?.ok) {
      const data = await res.json();
      toast.success(t('flex.bulk.done', { count: data.updated_count ?? selectedIds.length }));
      setSelectedIds([]);
      setBulkOpen(false);
      setBulkReason('');
      void fetchFindingsSilent(queryString);
    } else {
      toast.error(t('pagesA.findings.triage.failed'));
    }
    setBulkBusy(false);
  }

  function toggleRow(id: string) {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }

  function toggleAll() {
    setSelectedIds((prev) => (prev.length === items.length ? [] : items.map((row) => row.id)));
  }

  function downloadCsv() {
    window.open(`/api/backend/api/v1/findings/export?${queryString}`, '_blank');
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-4'>
        <div className='flex flex-wrap items-center justify-between gap-2'>
          <div>
            <h1 className='text-2xl font-semibold tracking-tight'>{t('pagesA.findings.title')}</h1>
            <p className='text-muted-foreground text-sm tabular-nums'>
              {t('pagesA.findings.subtitle', { count: total })}
              {lastSyncedAt > 0 ? ` \u00B7 ${t('pagesA.findings.lastSynced', { time: new Date(lastSyncedAt).toLocaleTimeString() })}` : ''}
            </p>
          </div>
          <div className='flex items-center gap-2'>
            <Badge
              variant='outline'
              className={
                rtStatus === 'live'
                  ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
                  : 'border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-400'
              }
            >
              <span
                className={`mr-1.5 inline-block size-2 rounded-full ${
                  rtStatus === 'live' ? 'bg-emerald-500' : 'bg-amber-500'
                }`}
              />
              {rtStatus === 'live' ? t('pagesA.findings.realtime.live') : t('pagesA.findings.realtime.reconnecting')}
            </Badge>
            {rtStatus !== 'live' && (
              <Button size='sm' variant='outline' onClick={reconnect}>
                {t('pagesA.findings.actions.reconnect')}
              </Button>
            )}
            <Button size='sm' variant='outline' onClick={() => void fetchFindingsSilent(queryString)}>
              {t('pagesA.findings.actions.refresh')}
            </Button>
          </div>
        </div>

        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div className='flex flex-wrap gap-1.5'>
            {QUICK_CHIPS.map((chip) => (
              <Button
                key={chip.id}
                size='sm'
                variant={activeChip === chip.id ? 'default' : 'outline'}
                onClick={() => applyChip(chip.id)}
              >
                {t(chip.labelKey)}
              </Button>
            ))}
          </div>
          <form onSubmit={handleSearchSubmit} className='flex w-full max-w-sm gap-2'>
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t('pagesA.findings.search.placeholder')}
            />
            <Button type='submit' variant='secondary'>{t('pagesA.findings.actions.filter')}</Button>
          </form>
        </div>

        <div className='flex flex-wrap items-center gap-2'>
          <label className='text-muted-foreground flex items-center gap-2 text-xs'>
            {t('flex.findings.sort.label')}
            <select
              aria-label={t('flex.findings.sort.label')}
              value={sortParam}
              onChange={(e) => setParams({ sort: e.target.value })}
              className='border-input bg-background h-8 rounded-md border px-2 text-sm'
            >
              {SORT_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {t(option.labelKey)}
                </option>
              ))}
            </select>
          </label>
          <label className='text-muted-foreground flex items-center gap-2 text-xs'>
            {t('flex.findings.pageSize.label')}
            <select
              aria-label={t('flex.findings.pageSize.label')}
              value={String(sizeParam)}
              onChange={(e) => setParams({ page_size: e.target.value })}
              className='border-input bg-background h-8 rounded-md border px-2 text-sm'
            >
              {[20, 50, 100].map((size) => (
                <option key={size} value={size}>{size}</option>
              ))}
            </select>
          </label>
          <Button size='sm' variant='outline' onClick={downloadCsv}>
            {t('flex.findings.csv')}
          </Button>
          <ColumnPicker
            label={t('flex.columns.label')}
            hidden={columns.hidden}
            toggle={columns.toggle}
            columns={[
              { key: 'risk', label: t('flex.columns.risk') },
              { key: 'finding', label: t('flex.columns.finding') },
              { key: 'service', label: t('flex.columns.service') },
              { key: 'signals', label: t('flex.columns.signals') },
              { key: 'status', label: t('flex.columns.status') }
            ]}
          />
          <div className='ml-auto flex flex-wrap items-center gap-2'>
            <Input
              value={viewName}
              onChange={(e) => setViewName(e.target.value)}
              placeholder={t('flex.findings.views.namePlaceholder')}
              className='h-8 w-40'
              onFocus={() => void loadViews()}
            />
            <Button
              size='sm'
              variant='secondary'
              disabled={savingView || viewName.trim().length === 0}
              onClick={() => void saveView()}
            >
              {t('flex.findings.views.save')}
            </Button>
            {views.length > 0 && (
              <select
                aria-label={t('flex.findings.views.label')}
                value=''
                onFocus={() => void loadViews()}
                onChange={(e) => {
                  const found = views.find((view) => view.id === e.target.value);
                  if (found) applyView(found.query);
                }}
                className='border-input bg-background h-8 max-w-44 rounded-md border px-2 text-sm'
              >
                <option value=''>{t('flex.findings.views.label')}</option>
                {views.map((view) => (
                  <option key={view.id} value={view.id}>{view.name}</option>
                ))}
              </select>
            )}
            {views.map((view) => (
              <Button
                key={view.id}
                size='sm'
                variant='ghost'
                title={`${t('flex.findings.views.delete')}: ${view.name}`}
                onClick={() => void deleteView(view.id)}
              >
                x
              </Button>
            ))}
          </div>
        </div>

        {(ageBucketParam || severityParam || serviceParam) && (
          <div className='flex flex-wrap items-center gap-2 text-xs'>
            <span className='text-muted-foreground'>{t('pagesA.findings.drillDown')}</span>
            {ageBucketParam && (
              <Button size='sm' variant='secondary' className='h-6 px-2 text-xs' onClick={() => removeParam('age_bucket')}>
                {t('pagesA.findings.drill.age', { value: ageBucketParam.replace('_', '-') })} x
              </Button>
            )}
            {severityParam && (
              <Button size='sm' variant='secondary' className='h-6 px-2 text-xs' onClick={() => removeParam('severity')}>
                {t('pagesA.findings.drill.severity', { value: severityParam })} x
              </Button>
            )}
            {serviceParam && (
              <Button size='sm' variant='secondary' className='h-6 px-2 text-xs' onClick={() => removeParam('service_id')}>
                {t('pagesA.findings.drill.service', { value: serviceParam })} x
              </Button>
            )}
          </div>
        )}

        <div className='rounded-md border'>
        {selectedIds.length > 0 && (
          <div className='flex flex-wrap items-center justify-between gap-2 rounded-md border px-3 py-2'>
            <p className='text-xs tabular-nums'>{t('flex.bulk.selected', { count: selectedIds.length })}</p>
            <div className='flex items-center gap-2'>
              <Button size='sm' variant='ghost' onClick={() => setSelectedIds([])}>
                {t('flex.bulk.clear')}
              </Button>
              <Button size='sm' onClick={() => setBulkOpen(true)}>
                {t('flex.bulk.triage')}
              </Button>
              <Button size='sm' variant='outline' disabled={bulkBusy} onClick={() => void bulkArchive()}>
                {t('flex.bulk.archive')}
              </Button>
            </div>
          </div>
        )}

          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className='w-8'>
                  <input
                    type='checkbox'
                    aria-label={t('flex.bulk.selectAll')}
                    className='size-3.5'
                    checked={items.length > 0 && selectedIds.length === items.length}
                    onChange={toggleAll}
                  />
                </TableHead>
                {columns.isVisible('risk') && <TableHead className='w-28'>{t('pagesA.findings.columns.riskScore')}</TableHead>}
                {columns.isVisible('finding') && <TableHead>{t('pagesA.findings.columns.finding')}</TableHead>}
                {columns.isVisible('service') && <TableHead>{t('pagesA.findings.columns.service')}</TableHead>}
                {columns.isVisible('signals') && <TableHead>{t('pagesA.findings.columns.signals')}</TableHead>}
                {columns.isVisible('status') && <TableHead className='w-40'>{t('pagesA.findings.columns.status')}</TableHead>}
              </TableRow>
            </TableHeader>
            <TableBody>
              {loading ? (
                <TableRow><TableCell colSpan={6} className='text-muted-foreground py-8 text-center text-sm'>{t('pagesA.findings.loading')}</TableCell></TableRow>
              ) : items.length === 0 ? (
                <TableRow><TableCell colSpan={6} className='text-muted-foreground py-8 text-center text-sm'>{t('pagesA.findings.empty')}</TableCell></TableRow>
              ) : (
                items.map((item) => (
                  <TableRow
                    key={item.id}
                    className='cursor-pointer'
                    onClick={() => void handleSelectRow(item)}
                  >
                    <TableCell onClick={(event) => event.stopPropagation()}>
                      <input
                        type='checkbox'
                        className='size-3.5'
                        aria-label={item.title}
                        checked={selectedIds.includes(item.id)}
                        onChange={() => toggleRow(item.id)}
                      />
                    </TableCell>
                    {columns.isVisible('risk') && <TableCell className='tabular-nums'>
                      <div className='font-mono text-sm font-semibold'>{item.composite_risk_score.toFixed(1)}</div>
                      <Badge variant={item.priority_band === 'P0_CRITICAL' ? 'destructive' : 'secondary'} className='mt-0.5 text-[10px]'>
                        {item.priority_band}
                      </Badge>
                    </TableCell>}
                    {columns.isVisible('finding') && <TableCell>
                      <div className='font-medium'>{item.title}</div>
                      <div className='text-muted-foreground font-mono text-xs'>
                        {item.cve_id ? `${item.cve_id} \u00B7 ` : ''}{item.rule_id} ({item.scanner_name})
                      </div>
                    </TableCell>}
                    {columns.isVisible('service') && <TableCell className='font-mono text-xs'>
                      <div className='font-sans font-medium'>{item.service_name}</div>
                      <div className='text-muted-foreground'>{item.file_path}:{item.start_line}</div>
                    </TableCell>}
                    {columns.isVisible('signals') && <TableCell className='tabular-nums'>
                      <div className='flex flex-wrap gap-1'>
                        <Badge variant='outline'>CVSS {item.cvss_score.toFixed(1)}</Badge>
                        <Badge variant='outline'>EPSS {(item.epss_score * 100).toFixed(0)}%</Badge>
                        {item.is_kev && <Badge variant='destructive'>KEV</Badge>}
                      </div>
                    </TableCell>}
                    {columns.isVisible('status') && <TableCell className='tabular-nums'>
                      <Badge variant='secondary'>{item.status}</Badge>
                      <div className={item.sla_overdue ? 'text-destructive mt-1 text-xs font-medium' : 'text-muted-foreground mt-1 text-xs'}>
                        {formatSlaLabel(item, lastSyncedAt, t)}
                      </div>
                    </TableCell>}
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </div>
        <div className='flex flex-wrap items-center justify-between gap-2'>
          <p className='text-muted-foreground text-xs tabular-nums'>
            {t('flex.findings.pager.showing', { shown: items.length, total })}
          </p>
          <div className='flex items-center gap-2'>
            <Button
              size='sm'
              variant='outline'
              disabled={pageParam <= 1}
              onClick={() => setParams({ page: String(pageParam - 1) })}
            >
              {t('flex.findings.pager.prev')}
            </Button>
            <span className='text-muted-foreground text-xs tabular-nums'>
              {t('flex.findings.pager.of', { page: pageParam, pages: totalPages })}
            </span>
            <Button
              size='sm'
              variant='outline'
              disabled={pageParam >= totalPages}
              onClick={() => setParams({ page: String(pageParam + 1) })}
            >
              {t('flex.findings.pager.next')}
            </Button>
          </div>
        </div>
      </div>

      <Dialog open={bulkOpen} onOpenChange={setBulkOpen}>
        <DialogContent className='sm:max-w-md'>
          <DialogHeader>
            <DialogTitle>{t('flex.bulk.triage')}</DialogTitle>
          </DialogHeader>
          <div className='space-y-3'>
            <p className='text-muted-foreground text-xs tabular-nums'>
              {t('flex.bulk.selected', { count: selectedIds.length })}
            </p>
            <div className='space-y-1.5'>
              <label htmlFor='bulk-status' className='text-sm font-medium'>
                {t('flex.bulk.status')}
              </label>
              <select
                id='bulk-status'
                value={bulkStatus}
                onChange={(e) => setBulkStatus(e.target.value as 'resolved' | 'in_progress' | 'false_positive')}
                className='border-input bg-background h-9 w-full rounded-md border px-2 text-sm'
              >
                <option value='in_progress'>in_progress</option>
                <option value='resolved'>resolved</option>
                <option value='false_positive'>false_positive</option>
              </select>
            </div>
            <div className='space-y-1.5'>
              <label htmlFor='bulk-reason' className='text-sm font-medium'>
                {t('flex.bulk.reason')}
              </label>
              <Input
                id='bulk-reason'
                value={bulkReason}
                onChange={(e) => setBulkReason(e.target.value)}
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant='outline' onClick={() => setBulkOpen(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              disabled={bulkBusy || (bulkStatus === 'false_positive' && bulkReason.trim().length === 0)}
              onClick={() => void submitBulkTriage()}
            >
              {t('flex.bulk.apply')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <FindingDetailDrawer
        key={selected?.id ?? 'none'}
        finding={selected}
        onClose={() => setSelected(null)}
        onSubmitTriage={handleTriageSubmit}
      />
    </PageContainer>
  );
}

export default function FindingsPage() {
  const { t } = useOptionalI18n();
  return (
    <Suspense fallback={<div className='p-6 text-sm'>{t('pagesA.findings.loading')}</div>}>
      <FindingsContent />
    </Suspense>
  );
}
