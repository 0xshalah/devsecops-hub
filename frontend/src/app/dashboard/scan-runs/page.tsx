'use client';

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { IconPlayerPlay, IconTrash, IconUpload } from '@tabler/icons-react';
import { toast } from 'sonner';
import { AccessRestricted } from '@/components/access-restricted';
import { ColumnPicker, useColumnVisibility } from '@/components/column-picker';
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow
} from '@/components/ui/table';
import { type ScanRunRealtimePayload, useScanRunsRealtime } from '@/hooks/use-scan-runs-realtime';
import { apiFetch } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

interface ScanRunItem {
  id: string;
  service_id: string;
  service_name: string;
  ci_build_id?: string | null;
  scanner_name: string;
  external_run_id: string;
  branch: string;
  git_sha: string;
  status: string;
  gate_decision: string | null;
  findings_count: number;
  sarif_archive_status: 'pending' | 'archived' | 'failed' | 'pruned';
  sarif_size_bytes?: number | null;
  started_at?: string | null;
}

const MAX_SARIF_BYTES = 18 * 1024 * 1024;
const SAFE_SCANNER_RE = /^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$/;

interface ServiceChoice {
  id: string;
  name: string;
  default_branch?: string;
}

export default function ScanRunsPage() {
  const { t } = useI18n();
  const { me, can, loading: permLoading } = usePermissions();
  const canRead = can('scans:read');
  const canTrigger = can('scans:trigger');
  const canDelete = can('records:delete');
  const workspaceId = me?.active_workspace?.id ?? null;

  const [runs, setRuns] = useState<ScanRunItem[]>([]);
  const [services, setServices] = useState<ServiceChoice[]>([]);
  const [loading, setLoading] = useState(true);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [notice, setNotice] = useState(false);

  // Trigger scan modal state
  const [triggerOpen, setTriggerOpen] = useState(false);
  const [selectedServiceId, setSelectedServiceId] = useState('');
  const [branch, setBranch] = useState('main');
  const [triggering, setTriggering] = useState(false);

  // Upload SARIF modal state
  const [sarifOpen, setSarifOpen] = useState(false);
  const [sarifServiceId, setSarifServiceId] = useState('');
  const [sarifScanner, setSarifScanner] = useState<'semgrep' | 'trivy' | 'gitleaks' | 'bandit' | 'custom'>('semgrep');
  const [customScanner, setCustomScanner] = useState('');
  const [sarifBranch, setSarifBranch] = useState('main');
  const [sarifGitSha, setSarifGitSha] = useState('');
  const [sarifFile, setSarifFile] = useState<File | null>(null);
  const [sarifUploading, setSarifUploading] = useState(false);
  const [runTotal, setRunTotal] = useState(0);
  const [runPage, setRunPage] = useState(1);
  const [filterService, setFilterService] = useState('');
  const [filterGate, setFilterGate] = useState('');
  const [filterStatus, setFilterStatus] = useState('');
  const [filterQ, setFilterQ] = useState('');
  const [filterFrom, setFilterFrom] = useState('');
  const [filterTo, setFilterTo] = useState('');
  const [filterSort, setFilterSort] = useState<'newest' | 'oldest' | 'gate'>('newest');
  const columns = useColumnVisibility('dsh.scan-runs.columns');
  const [views, setViews] = useState<{ id: string; name: string; query: Record<string, string> }[]>([]);
  const [viewName, setViewName] = useState('');
  const [savingView, setSavingView] = useState(false);

  function runQuery(page: number) {
    const params = new URLSearchParams();
    if (filterService) params.set('service_id', filterService);
    if (filterGate) params.set('gate_decision', filterGate);
    if (filterStatus) params.set('status', filterStatus);
    if (filterQ.trim()) params.set('q', filterQ.trim());
    if (filterFrom) params.set('date_from', new Date(`${filterFrom}T00:00:00Z`).toISOString());
    if (filterTo) params.set('date_to', new Date(`${filterTo}T23:59:59Z`).toISOString());
    params.set('sort', filterSort);
    params.set('page', String(page));
    params.set('page_size', '50');
    return params.toString();
  }

  const loadViews = useCallback(async () => {
    const res = await apiFetch('/api/v1/views?scope=scan_runs').catch(() => null);
    if (res?.ok) {
      const data = await res.json();
      setViews(data.items ?? []);
    }
  }, []);

  const currentFilters = {
    service_id: filterService,
    gate_decision: filterGate,
    status: filterStatus,
    q: filterQ.trim(),
    date_from: filterFrom,
    date_to: filterTo,
    sort: filterSort
  };

  async function saveView() {
    const name = viewName.trim();
    if (!name) return;
    setSavingView(true);
    const res = await apiFetch('/api/v1/views', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, scope: 'scan_runs', query: currentFilters })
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

  function applyView(query: Record<string, string>) {
    setFilterService(query.service_id ?? '');
    setFilterGate(query.gate_decision ?? '');
    setFilterStatus(query.status ?? '');
    setFilterQ(query.q ?? '');
    setFilterFrom(query.date_from ?? '');
    setFilterTo(query.date_to ?? '');
    setFilterSort((query.sort as 'newest' | 'oldest' | 'gate') ?? 'newest');
    setRunPage(1);
  }

  const loadFilteredRuns = useCallback(
    async (page: number) => {
      setLoading(true);
      try {
        const res = await apiFetch(`/api/v1/scan-runs?${runQuery(page)}`).catch(() => null);
        if (res?.ok) {
          const data = await res.json();
          setRuns(data.items ?? []);
          setRunTotal(Number(data.total ?? (data.items ?? []).length));
        }
      } finally {
        setLoading(false);
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [filterService, filterGate, filterStatus, filterQ, filterFrom, filterTo, filterSort]
  );

  useEffect(() => {
    if (permLoading || !canRead) return;
    void loadFilteredRuns(runPage);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadFilteredRuns, runPage, permLoading, canRead]);

  const fetchRuns = useCallback(async () => {
    setLoading(true);
    try {
      const [runsRes, svcRes] = await Promise.all([
        apiFetch('/api/v1/scan-runs').catch(() => null),
        apiFetch('/api/v1/services').catch(() => null)
      ]);
      if (runsRes?.ok) {
        const data = await runsRes.json();
        setRuns(data.items ?? []);
      }
      if (svcRes?.ok) {
        const d = await svcRes.json();
        const list: ServiceChoice[] = Array.isArray(d.items) ? d.items : [];
        setServices(list);
        if (list.length > 0) {
          setSelectedServiceId((cur) => cur || list[0].id);
          setBranch((cur) => cur || list[0].default_branch || 'main');
        }
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (permLoading || !canRead) return;
    let active = true;
    void Promise.all([
      apiFetch('/api/v1/scan-runs').catch(() => null),
      apiFetch('/api/v1/services').catch(() => null)
    ]).then(async ([runsRes, svcRes]) => {
      if (!active) return;
      if (runsRes?.ok) {
        const data = await runsRes.json();
        if (active) setRuns(data.items ?? []);
      }
      if (svcRes?.ok) {
        const d = await svcRes.json();
        const list: ServiceChoice[] = Array.isArray(d.items) ? d.items : [];
        if (active) {
          setServices(list);
          if (list.length > 0) {
            setSelectedServiceId((cur) => cur || list[0].id);
            setSarifServiceId((cur) => cur || list[0].name);
            setBranch((cur) => cur || list[0].default_branch || 'main');
          }
        }
      }
      if (active) setLoading(false);
    });
    return () => {
      active = false;
    };
  }, [permLoading, canRead]);

  const handleRealtimeEvent = useCallback(
    (_eventType: 'insert_scan_run' | 'update_scan_run', payload: ScanRunRealtimePayload) => {
      setRuns((prev) => {
        const existingIndex = prev.findIndex((r) => r.id === payload.id);
        const patched: ScanRunItem = {
          id: payload.id,
          service_id: payload.service_id,
          service_name: existingIndex >= 0 ? prev[existingIndex].service_name : payload.service_id.slice(0, 8),
          scanner_name: payload.scanner_name,
          external_run_id: payload.external_run_id,
          branch: existingIndex >= 0 ? prev[existingIndex].branch : 'main',
          git_sha: payload.git_sha,
          status: payload.status,
          gate_decision: payload.policy_verdict,
          findings_count: payload.findings_summary?.total ?? (existingIndex >= 0 ? prev[existingIndex].findings_count : 0),
          sarif_archive_status: payload.sarif_archive_status,
          started_at: payload.created_at ?? (existingIndex >= 0 ? prev[existingIndex].started_at : null)
        };
        if (existingIndex >= 0) {
          const next = [...prev];
          next[existingIndex] = { ...prev[existingIndex], ...patched };
          return next;
        }
        return [patched, ...prev];
      });
    },
    []
  );

  const { status: rtStatus, reconnect } = useScanRunsRealtime({
    workspaceId,
    onEvent: handleRealtimeEvent
  });

  if (permLoading) {
    return (
      <PageContainer>
        <div className='p-6 text-sm text-muted-foreground'>{t('pagesB.common.loadingPermissions')}</div>
      </PageContainer>
    );
  }
  if (!canRead) {
    return <AccessRestricted requiredPermission='scans:read' />;
  }

  async function handleTriggerScan(e: React.SyntheticEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!canTrigger || !selectedServiceId.trim()) return;
    setTriggering(true);
    const res = await apiFetch('/api/v1/scan-runs/trigger', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        service_id: selectedServiceId.trim(),
        branch: branch.trim() || 'main'
      })
    }).catch(() => null);
    setTriggering(false);
    if (!res?.ok) {
      const body = res ? await res.json().catch(() => ({})) : {};
      toast.error(body.detail || t('pagesB.scanRuns.toast.triggerFailed'));
      return;
    }
    toast.success(t('pagesB.scanRuns.toast.triggered'));
    setTriggerOpen(false);
    void fetchRuns();
  }

  async function archiveRun(run: ScanRunItem) {
    if (!window.confirm(t('flex.scanRuns.archiveConfirm', { name: run.service_name }))) return;
    const res = await apiFetch(`/api/v1/scan-runs/${run.id}`, { method: 'DELETE' }).catch(() => null);
    if (!res?.ok) {
      toast.error(t('flex.scanRuns.archiveFailed'));
      return;
    }
    toast.success(t('flex.scanRuns.archived', { name: run.service_name }));
    void fetchRuns();
  }

  async function handleUploadSarif(e: React.SyntheticEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!canTrigger || !sarifServiceId.trim() || !sarifFile) return;
    if (sarifFile.size > MAX_SARIF_BYTES) {
      toast.error(t('pagesB.scanRuns.toast.fileTooLarge'));
      return;
    }
    const resolvedScanner = sarifScanner === 'custom' ? customScanner.trim() : sarifScanner;
    if (!resolvedScanner || !SAFE_SCANNER_RE.test(resolvedScanner)) {
      toast.error(t('pagesB.scanRuns.toast.scannerInvalid'));
      return;
    }
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(await sarifFile.text()) as Record<string, unknown>;
    } catch {
      toast.error(t('pagesB.scanRuns.toast.invalidJson'));
      return;
    }
    if (parsed.version !== '2.1.0' || !Array.isArray(parsed.runs)) {
      toast.error(t('pagesB.scanRuns.toast.invalidSarif'));
      return;
    }

    setSarifUploading(true);
    const manualSha = sarifGitSha.trim() || `manual-${Date.now().toString(16)}`;
    const res = await apiFetch('/api/v1/ingest/sarif', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        service_id: sarifServiceId.trim(),
        scanner_name: resolvedScanner,
        branch: sarifBranch.trim() || 'main',
        git_sha: manualSha,
        sarif: parsed
      })
    }).catch(() => null);
    setSarifUploading(false);
    if (!res?.ok) {
      const body = res ? await res.json().catch(() => ({})) : {};
      toast.error(body.detail || t('pagesB.scanRuns.toast.ingestFailed'));
      return;
    }
    const data = await res.json().catch(() => ({}));
    const verdict = String(data.gate_decision ?? data.policy_verdict ?? 'PASS').toUpperCase();
    const count = Number(data.findings_count ?? data.ingested_findings ?? 0);
    toast.success(t('pagesB.scanRuns.toast.ingestSuccess', { verdict, count }));
    setSarifOpen(false);
    setSarifFile(null);
    setSarifGitSha('');
    void fetchRuns();
  }

  async function handleDownloadSarif(run: ScanRunItem) {
    setDownloadingId(run.id);
    setNotice(false);
    try {
      const res = await apiFetch(`/api/v1/scan-runs/${run.id}/sarif`);
      if (!res.ok) {
        setNotice(true);
        return;
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${run.scanner_name || 'sarif'}-${run.id}.sarif.gz`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } finally {
      setDownloadingId(null);
    }
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div>
            <h1 className='text-2xl font-semibold tracking-tight'>{t('pagesB.scanRuns.title')}</h1>
            <p className='text-muted-foreground text-sm'>{t('pagesB.scanRuns.description')}</p>
          </div>
          <div className='flex flex-wrap items-center gap-2'>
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
              {rtStatus === 'live' ? t('pagesB.common.live') : t('pagesB.common.reconnecting')}
            </Badge>
            {rtStatus !== 'live' && (
              <Button size='sm' variant='outline' onClick={reconnect}>
                {t('pagesB.common.reconnect')}
              </Button>
            )}
            <Button size='sm' variant='outline' onClick={() => void fetchRuns()} disabled={loading}>
              {t('pagesB.scanRuns.refresh')}
            </Button>
            {canTrigger && (
              <>
                <Button size='sm' variant='outline' onClick={() => setSarifOpen(true)}>
                  <IconUpload className='mr-1.5 h-4 w-4' />
                  {t('pagesB.scanRuns.uploadSarif')}
                </Button>
                <Button size='sm' onClick={() => setTriggerOpen(true)}>
                  <IconPlayerPlay className='mr-1.5 h-4 w-4' />
                  {t('pagesB.scanRuns.runScan')}
                </Button>
              </>
            )}
          </div>
        </div>

        <div className='flex flex-wrap items-end gap-2'>
          <label className='text-muted-foreground flex flex-col gap-1 text-xs'>
            {t('flex.scanRuns.filter.service')}
            <select
              aria-label={t('flex.scanRuns.filter.service')}
              value={filterService}
              onChange={(e) => { setFilterService(e.target.value); setRunPage(1); }}
              className="border-input bg-background h-8 rounded-md border px-2 text-sm"
            >
              <option value=''>{t('flex.scanRuns.filter.allServices')}</option>
              {services.map((svc) => (
                <option key={svc.id} value={svc.id}>{svc.name}</option>
              ))}
            </select>
          </label>
          <label className='text-muted-foreground flex flex-col gap-1 text-xs'>
            {t('flex.scanRuns.filter.gate')}
            <select
              aria-label={t('flex.scanRuns.filter.gate')}
              value={filterGate}
              onChange={(e) => { setFilterGate(e.target.value); setRunPage(1); }}
              className="border-input bg-background h-8 rounded-md border px-2 text-sm"
            >
              <option value=''>{t('flex.scanRuns.filter.allGates')}</option>
              <option value='FAIL'>FAIL</option>
              <option value='WARN'>WARN</option>
              <option value='PASS'>PASS</option>
            </select>
          </label>
          <label className='text-muted-foreground flex flex-col gap-1 text-xs'>
            {t('flex.scanRuns.filter.status')}
            <input
              aria-label={t('flex.scanRuns.filter.status')}
              value={filterStatus}
              onChange={(e) => { setFilterStatus(e.target.value); setRunPage(1); }}
              placeholder={t('flex.scanRuns.filter.allStatuses')}
              className="border-input bg-background h-8 rounded-md border px-2 text-sm w-32"
            />
          </label>
          <label className='text-muted-foreground flex flex-col gap-1 text-xs'>
            {t('flex.scanRuns.filter.q')}
            <input
              aria-label={t('flex.scanRuns.filter.q')}
              value={filterQ}
              onChange={(e) => { setFilterQ(e.target.value); setRunPage(1); }}
              placeholder={t('flex.scanRuns.filter.qPlaceholder')}
              className="border-input bg-background h-8 rounded-md border px-2 text-sm w-48"
            />
          </label>
          <label className='text-muted-foreground flex flex-col gap-1 text-xs'>
            {t('flex.scanRuns.filter.from')}
            <input type='date' value={filterFrom} onChange={(e) => { setFilterFrom(e.target.value); setRunPage(1); }} className="border-input bg-background h-8 rounded-md border px-2 text-sm" />
          </label>
          <label className='text-muted-foreground flex flex-col gap-1 text-xs'>
            {t('flex.scanRuns.filter.to')}
            <input type='date' value={filterTo} onChange={(e) => { setFilterTo(e.target.value); setRunPage(1); }} className="border-input bg-background h-8 rounded-md border px-2 text-sm" />
          </label>
          <label className='text-muted-foreground flex flex-col gap-1 text-xs'>
            {t('flex.findings.sort.label')}
            <select
              aria-label={t('flex.findings.sort.label')}
              value={filterSort}
              onChange={(e) => { setFilterSort(e.target.value as 'newest' | 'oldest' | 'gate'); setRunPage(1); }}
              className="border-input bg-background h-8 rounded-md border px-2 text-sm"
            >
              <option value='newest'>{t('flex.scanRuns.sort.newest')}</option>
              <option value='oldest'>{t('flex.scanRuns.sort.oldest')}</option>
              <option value='gate'>{t('flex.scanRuns.sort.gate')}</option>
            </select>
          </label>
          <Button
            size='sm'
            variant='outline'
            onClick={() => {
              setFilterService('');
              setFilterGate('');
              setFilterStatus('');
              setFilterQ('');
              setFilterFrom('');
              setFilterTo('');
              setFilterSort('newest');
              setRunPage(1);
            }}
          >
            {t('flex.scanRuns.filter.reset')}
          </Button>
          <Input
            value={viewName}
            onChange={(e) => setViewName(e.target.value)}
            onFocus={() => void loadViews()}
            placeholder={t('flex.findings.views.namePlaceholder')}
            className='h-8 w-36'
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
              onChange={(e) => {
                const found = views.find((view) => view.id === e.target.value);
                if (found) applyView(found.query);
              }}
              className='border-input bg-background h-8 max-w-40 rounded-md border px-2 text-sm'
            >
              <option value=''>{t('flex.findings.views.label')}</option>
              {views.map((view) => (
                <option key={view.id} value={view.id}>{view.name}</option>
              ))}
            </select>
          )}
          <Button
            size='sm'
            variant='outline'
            onClick={() => window.open(`/api/backend/api/v1/scan-runs/export?${runQuery(1)}`, '_blank')}
          >
            {t('flex.findings.csv')}
          </Button>
          <ColumnPicker
            label={t('flex.columns.label')}
            hidden={columns.hidden}
            toggle={columns.toggle}
            columns={[
              { key: 'service', label: t('flex.columns.service') },
              { key: 'scanner', label: t('flex.columns.scanner') },
              { key: 'branch', label: t('flex.columns.branch') },
              { key: 'verdict', label: t('flex.columns.verdict') },
              { key: 'findings', label: t('flex.columns.findings') },
              { key: 'sarif', label: t('flex.columns.sarif') }
            ]}
          />
        </div>

        {notice && (
          <p className='text-destructive rounded-md border px-3 py-2 text-sm'>
            {t('pagesB.scanRuns.notice.sarifUnavailable')}
          </p>
        )}

        <Card>
          <CardHeader>
            <CardTitle>{t('pagesB.scanRuns.card.title')}</CardTitle>
            <CardDescription>{t('pagesB.scanRuns.card.description')}</CardDescription>
          </CardHeader>
          <CardContent>
            {loading && runs.length === 0 ? (
              <p className='text-muted-foreground text-sm'>{t('pagesB.scanRuns.loading')}</p>
            ) : runs.length === 0 ? (
              <p className='text-muted-foreground text-sm'>{t('pagesB.scanRuns.empty')}</p>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    {columns.isVisible('service') && <TableHead>{t('pagesB.scanRuns.table.service')}</TableHead>}
                    {columns.isVisible('scanner') && <TableHead>{t('pagesB.scanRuns.table.scanner')}</TableHead>}
                    {columns.isVisible('branch') && <TableHead>{t('pagesB.scanRuns.table.branchSha')}</TableHead>}
                    {columns.isVisible('verdict') && <TableHead>{t('pagesB.scanRuns.table.verdict')}</TableHead>}
                    {columns.isVisible('findings') && <TableHead className='text-right'>{t('pagesB.scanRuns.table.findings')}</TableHead>}
                    {columns.isVisible('sarif') && <TableHead>{t('pagesB.scanRuns.table.sarif')}</TableHead>}
                    <TableHead className='w-10' />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {runs.map((run) => (
                    <TableRow key={run.id}>
                      {columns.isVisible('service') && <TableCell className='font-medium'>{run.service_name}</TableCell>}
                      {columns.isVisible('scanner') && <TableCell className='uppercase text-xs'>{run.scanner_name}</TableCell>}
                      {columns.isVisible('branch') && <TableCell className='font-mono text-xs'>
                        <div>
                          {run.branch} {'\u00B7'} {(run.git_sha || '-').slice(0, 7)}
                        </div>
                        {run.ci_build_id ? (
                          <Link
                            href={`/dashboard/builds/${run.ci_build_id}`}
                            className='text-sky-400 underline-offset-4 hover:underline'
                          >
                            CI Build #{run.external_run_id}
                          </Link>
                        ) : (
                          <span className='text-muted-foreground text-[11px]'>unlinked</span>
                        )}
                      </TableCell>}
                      {columns.isVisible('verdict') && <TableCell>
                        <Badge
                          variant={
                            run.gate_decision === 'FAIL'
                              ? 'destructive'
                              : run.gate_decision === 'WARN'
                                ? 'secondary'
                                : 'outline'
                          }
                        >
                          {run.gate_decision ?? run.status}
                        </Badge>
                      </TableCell>}
                      {columns.isVisible('findings') && <TableCell className='text-right tabular-nums'>{run.findings_count}</TableCell>}
                      {columns.isVisible('sarif') && <TableCell>
                        {run.sarif_archive_status === 'archived' ? (
                          <Button
                            size='sm'
                            variant='outline'
                            disabled={downloadingId === run.id}
                            onClick={() => void handleDownloadSarif(run)}
                          >
                            {downloadingId === run.id
                              ? t('pagesB.scanRuns.sarif.downloading')
                              : t('pagesB.scanRuns.sarif.download')}
                          </Button>
                        ) : run.sarif_archive_status === 'pruned' ? (
                          <Badge variant='secondary'>{t('pagesB.scanRuns.sarif.pruned')}</Badge>
                        ) : run.sarif_archive_status === 'failed' ? (
                          <Badge variant='destructive'>{t('pagesB.scanRuns.sarif.failed')}</Badge>
                        ) : (
                          <Badge variant='outline'>{t('pagesB.scanRuns.sarif.pending')}</Badge>
                        )}
                      </TableCell>}
                      <TableCell className='text-right'>
                        {canDelete && (
                          <Button
                            size='icon'
                            variant='ghost'
                            aria-label={t('flex.scanRuns.archive')}
                            onClick={() => void archiveRun(run)}
                          >
                            <IconTrash className='h-4 w-4 text-destructive' />
                          </Button>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
            <div className='mt-3 flex flex-wrap items-center justify-between gap-2'>
              <p className='text-muted-foreground text-xs tabular-nums'>
                {t('flex.scanRuns.pager.showing', { shown: runs.length, total: runTotal })}
              </p>
              <div className='flex items-center gap-2'>
                <Button size='sm' variant='outline' disabled={runPage <= 1} onClick={() => setRunPage(runPage - 1)}>
                  {t('flex.findings.pager.prev')}
                </Button>
                <span className='text-muted-foreground text-xs tabular-nums'>
                  {t('flex.findings.pager.of', { page: runPage, pages: Math.max(Math.ceil(runTotal / 50), 1) })}
                </span>
                <Button
                  size='sm'
                  variant='outline'
                  disabled={runPage >= Math.max(Math.ceil(runTotal / 50), 1)}
                  onClick={() => setRunPage(runPage + 1)}
                >
                  {t('flex.findings.pager.next')}
                </Button>
              </div>
            </div>

          </CardContent>
        </Card>

        <Dialog open={triggerOpen} onOpenChange={setTriggerOpen}>
          <DialogContent className='sm:max-w-md'>
            <DialogHeader>
              <DialogTitle>{t('pagesB.scanRuns.trigger.title')}</DialogTitle>
              <DialogDescription>{t('pagesB.scanRuns.trigger.description')}</DialogDescription>
            </DialogHeader>
            <form onSubmit={handleTriggerScan} className='space-y-4'>
              <div className='space-y-1.5'>
                <Label htmlFor='trig-svc'>{t('pagesB.scanRuns.trigger.service')}</Label>
                {services.length > 0 ? (
                  <select
                    id='trig-svc'
                    value={selectedServiceId}
                    onChange={(e) => {
                      const id = e.target.value;
                      setSelectedServiceId(id);
                      const found = services.find((s) => s.id === id);
                      if (found?.default_branch) setBranch(found.default_branch);
                    }}
                    className='bg-background h-9 w-full rounded-md border px-3 text-sm'
                  >
                    {services.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                      </option>
                    ))}
                  </select>
                ) : (
                  <Input
                    id='trig-svc'
                    required
                    placeholder={t('pagesB.scanRuns.trigger.servicePlaceholder')}
                    value={selectedServiceId}
                    onChange={(e) => setSelectedServiceId(e.target.value)}
                  />
                )}
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='trig-branch'>{t('pagesB.scanRuns.trigger.branch')}</Label>
                <Input
                  id='trig-branch'
                  required
                  placeholder='main'
                  value={branch}
                  onChange={(e) => setBranch(e.target.value)}
                />
              </div>
              <DialogFooter>
                <Button type='button' variant='outline' onClick={() => setTriggerOpen(false)}>
                  {t('pagesB.scanRuns.trigger.cancel')}
                </Button>
                <Button type='submit' disabled={triggering || !selectedServiceId.trim()}>
                  {triggering ? t('pagesB.scanRuns.trigger.queueing') : t('pagesB.scanRuns.trigger.submit')}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>

        <Dialog open={sarifOpen} onOpenChange={setSarifOpen}>
          <DialogContent className='sm:max-w-md'>
            <DialogHeader>
              <DialogTitle>{t('pagesB.scanRuns.sarifDialog.title')}</DialogTitle>
              <DialogDescription>{t('pagesB.scanRuns.sarifDialog.description')}</DialogDescription>
            </DialogHeader>
            <form onSubmit={handleUploadSarif} className='space-y-4'>
              <div className='space-y-1.5'>
                <Label htmlFor='sarif-svc'>{t('pagesB.scanRuns.sarifDialog.service')}</Label>
                {services.length > 0 ? (
                  <select
                    id='sarif-svc'
                    value={sarifServiceId}
                    onChange={(e) => setSarifServiceId(e.target.value)}
                    className='bg-background h-9 w-full rounded-md border px-3 text-sm'
                  >
                    {services.map((s) => (
                      <option key={s.id} value={s.name}>
                        {s.name}
                      </option>
                    ))}
                  </select>
                ) : (
                  <Input
                    id='sarif-svc'
                    required
                    placeholder='payments-api'
                    value={sarifServiceId}
                    onChange={(e) => setSarifServiceId(e.target.value)}
                  />
                )}
              </div>
              <div className='grid gap-3 sm:grid-cols-2'>
                <div className='space-y-1.5'>
                  <Label htmlFor='sarif-scanner'>{t('pagesB.scanRuns.sarifDialog.scanner')}</Label>
                  <select
                    id='sarif-scanner'
                    value={sarifScanner}
                    onChange={(e) => setSarifScanner(e.target.value as 'semgrep' | 'trivy' | 'gitleaks' | 'bandit' | 'custom')}
                    className='bg-background h-9 w-full rounded-md border px-3 text-sm'
                  >
                    <option value='semgrep'>Semgrep</option>
                    <option value='trivy'>Trivy</option>
                    <option value='gitleaks'>Gitleaks</option>
                    <option value='bandit'>Bandit</option>
                    <option value='custom'>{t('pagesB.scanRuns.sarifDialog.scannerCustomOption')}</option>
                  </select>
                </div>
                <div className='space-y-1.5'>
                  <Label htmlFor='sarif-branch'>{t('pagesB.scanRuns.sarifDialog.branch')}</Label>
                  <Input
                    id='sarif-branch'
                    required
                    value={sarifBranch}
                    onChange={(e) => setSarifBranch(e.target.value)}
                  />
                </div>
              </div>
              {sarifScanner === 'custom' && (
                <div className='space-y-1.5'>
                  <Label htmlFor='sarif-custom-scanner'>{t('pagesB.scanRuns.sarifDialog.customScanner')}</Label>
                  <Input
                    id='sarif-custom-scanner'
                    required
                    placeholder='checkov'
                    value={customScanner}
                    onChange={(e) => setCustomScanner(e.target.value)}
                  />
                </div>
              )}
              <div className='space-y-1.5'>
                <Label htmlFor='sarif-sha'>{t('pagesB.scanRuns.sarifDialog.gitSha')}</Label>
                <Input
                  id='sarif-sha'
                  placeholder={t('pagesB.scanRuns.sarifDialog.gitShaPlaceholder')}
                  value={sarifGitSha}
                  onChange={(e) => setSarifGitSha(e.target.value)}
                  className='font-mono text-xs'
                />
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='sarif-file'>{t('pagesB.scanRuns.sarifDialog.file')}</Label>
                <Input
                  id='sarif-file'
                  type='file'
                  accept='.sarif,.json,application/json'
                  required
                  onChange={(e) => setSarifFile(e.target.files?.[0] ?? null)}
                />
              </div>
              <DialogFooter>
                <Button type='button' variant='outline' onClick={() => setSarifOpen(false)}>
                  {t('pagesB.scanRuns.sarifDialog.cancel')}
                </Button>
                <Button type='submit' disabled={sarifUploading || !sarifFile}>
                  {sarifUploading
                    ? t('pagesB.scanRuns.sarifDialog.evaluating')
                    : t('pagesB.scanRuns.sarifDialog.submit')}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      </div>
    </PageContainer>
  );
}
