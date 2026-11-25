'use client';

import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { AccessRestricted } from '@/components/access-restricted';
import PageContainer from '@/components/layout/page-container';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { FindingDetailDrawer, type FindingItem, type FindingStatus } from '@/features/findings/finding-detail-drawer';
import { useScanRunsRealtime } from '@/hooks/use-scan-runs-realtime';
import { apiFetch } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

type FilterPreset = 'all_open' | 'kev' | 'high_epss' | 'sla_overdue' | 'risk_accepted';

const QUICK_CHIPS: { id: FilterPreset; label: string }[] = [
  { id: 'all_open', label: 'All Open' },
  { id: 'kev', label: 'KEV Active' },
  { id: 'high_epss', label: 'EPSS >= 0.5' },
  { id: 'sla_overdue', label: 'SLA Overdue' },
  { id: 'risk_accepted', label: 'Risk Accepted' }
];

function formatSlaLabel(item: FindingItem, nowMs: number): string {
  if (item.status === 'resolved') return 'Resolved';
  if (item.status === 'false_positive') return 'False Positive';
  if (item.status === 'risk_accepted') {
    return item.risk_accepted_until ? `Accepted until ${item.risk_accepted_until.slice(0, 10)}` : 'Risk Accepted';
  }
  if (!item.sla_due_at || nowMs <= 0) return 'No SLA';
  const diffDays = Math.ceil((new Date(item.sla_due_at).getTime() - nowMs) / 86_400_000);
  return diffDays < 0 ? `${Math.abs(diffDays)}d overdue` : `${diffDays}d left`;
}

function FindingsContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { me, can, loading: permLoading } = usePermissions();
  const canRead = can('findings:read');
  const workspaceId = me?.active_workspace?.id ?? null;

  const [query, setQuery] = useState(searchParams.get('q') ?? '');
  const [items, setItems] = useState<FindingItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<FindingItem | null>(null);
  const [lastSyncedAt, setLastSyncedAt] = useState<number>(0);

  const inFlightRef = useRef(false);
  const debounceTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const qParam = searchParams.get('q');
  const kevParam = searchParams.get('kev_only') === 'true' || searchParams.get('kev') === 'true';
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
    return params.toString();
  }, [ageBucketParam, kevParam, minEpssParam, overdueParam, qParam, serviceParam, severityParam, statusParam]);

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
    return <PageContainer><div className='p-6 text-sm text-muted-foreground'>Loading permissions...</div></PageContainer>;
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

  function handleSearchSubmit(e: React.FormEvent) {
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
    payload: { status: FindingStatus; triage_reason: string; risk_accepted_until?: string }
  ) {
    const res = await apiFetch(`/api/v1/findings/${findingId}/triage`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Triage update failed' }));
      throw new Error(err.detail ?? 'Triage update failed');
    }
    const updated: FindingItem = await res.json();
    setSelected(updated);
    setItems((prev) => prev.map((r) => (r.id === updated.id ? { ...r, ...updated } : r)));
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-4'>
        <div className='flex flex-wrap items-center justify-between gap-2'>
          <div>
            <h1 className='text-2xl font-semibold tracking-tight'>Security Findings</h1>
            <p className='text-muted-foreground text-sm tabular-nums'>
              Prioritized by RBVM Composite Risk Score {'\u00B7'} {total} findings matched
              {lastSyncedAt > 0 ? ` \u00B7 Last synced ${new Date(lastSyncedAt).toLocaleTimeString()}` : ''}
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
              {rtStatus === 'live' ? 'Live' : 'Reconnecting'}
            </Badge>
            {rtStatus !== 'live' && (
              <Button size='sm' variant='outline' onClick={reconnect}>
                Reconnect
              </Button>
            )}
            <Button size='sm' variant='outline' onClick={() => void fetchFindingsSilent(queryString)}>
              Refresh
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
                {chip.label}
              </Button>
            ))}
          </div>
          <form onSubmit={handleSearchSubmit} className='flex w-full max-w-sm gap-2'>
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder='Search CVE, rule ID, file, or service...'
            />
            <Button type='submit' variant='secondary'>Filter</Button>
          </form>
        </div>

        {(ageBucketParam || severityParam || serviceParam) && (
          <div className='flex flex-wrap items-center gap-2 text-xs'>
            <span className='text-muted-foreground'>Drill-down filters:</span>
            {ageBucketParam && (
              <Button size='sm' variant='secondary' className='h-6 px-2 text-xs' onClick={() => removeParam('age_bucket')}>
                Age: {ageBucketParam.replace('_', '-')} x
              </Button>
            )}
            {severityParam && (
              <Button size='sm' variant='secondary' className='h-6 px-2 text-xs' onClick={() => removeParam('severity')}>
                Severity: {severityParam} x
              </Button>
            )}
            {serviceParam && (
              <Button size='sm' variant='secondary' className='h-6 px-2 text-xs' onClick={() => removeParam('service_id')}>
                Service: {serviceParam} x
              </Button>
            )}
          </div>
        )}

        <div className='rounded-md border'>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className='w-28'>Risk Score</TableHead>
                <TableHead>Finding / CVE &amp; Rule ID</TableHead>
                <TableHead>Service &amp; File</TableHead>
                <TableHead>Threat Signals</TableHead>
                <TableHead className='w-40'>Status &amp; SLA</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {loading ? (
                <TableRow><TableCell colSpan={5} className='text-muted-foreground py-8 text-center text-sm'>Loading findings...</TableCell></TableRow>
              ) : items.length === 0 ? (
                <TableRow><TableCell colSpan={5} className='text-muted-foreground py-8 text-center text-sm'>No findings match the current filter.</TableCell></TableRow>
              ) : (
                items.map((item) => (
                  <TableRow
                    key={item.id}
                    className='cursor-pointer'
                    onClick={() => void handleSelectRow(item)}
                  >
                    <TableCell className='tabular-nums'>
                      <div className='font-mono text-sm font-semibold'>{item.composite_risk_score.toFixed(1)}</div>
                      <Badge variant={item.priority_band === 'P0_CRITICAL' ? 'destructive' : 'secondary'} className='mt-0.5 text-[10px]'>
                        {item.priority_band}
                      </Badge>
                    </TableCell>
                    <TableCell>
                      <div className='font-medium'>{item.title}</div>
                      <div className='text-muted-foreground font-mono text-xs'>
                        {item.cve_id ? `${item.cve_id} \u00B7 ` : ''}{item.rule_id} ({item.scanner_name})
                      </div>
                    </TableCell>
                    <TableCell className='font-mono text-xs'>
                      <div className='font-sans font-medium'>{item.service_name}</div>
                      <div className='text-muted-foreground'>{item.file_path}:{item.start_line}</div>
                    </TableCell>
                    <TableCell className='tabular-nums'>
                      <div className='flex flex-wrap gap-1'>
                        <Badge variant='outline'>CVSS {item.cvss_score.toFixed(1)}</Badge>
                        <Badge variant='outline'>EPSS {(item.epss_score * 100).toFixed(0)}%</Badge>
                        {item.is_kev && <Badge variant='destructive'>KEV</Badge>}
                      </div>
                    </TableCell>
                    <TableCell className='tabular-nums'>
                      <Badge variant='secondary'>{item.status}</Badge>
                      <div className={item.sla_overdue ? 'text-destructive mt-1 text-xs font-medium' : 'text-muted-foreground mt-1 text-xs'}>
                        {formatSlaLabel(item, lastSyncedAt)}
                      </div>
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </div>
      </div>

      <FindingDetailDrawer
        finding={selected}
        onClose={() => setSelected(null)}
        onSubmitTriage={handleTriageSubmit}
      />
    </PageContainer>
  );
}

export default function FindingsPage() {
  return (
    <Suspense fallback={<div className='p-6 text-sm'>Loading findings...</div>}>
      <FindingsContent />
    </Suspense>
  );
}
