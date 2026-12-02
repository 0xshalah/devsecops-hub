'use client';

import { useCallback, useEffect, useState } from 'react';
import {
  IconCheck,
  IconCopy,
  IconDownload,
  IconFileDescription,
  IconShieldCheck
} from '@tabler/icons-react';
import { AccessRestricted } from '@/components/access-restricted';
import { useOptionalI18n } from '@/components/i18n/locale-provider';
import PageContainer from '@/components/layout/page-container';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { apiFetch } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

interface ServiceOption {
  id: string;
  name: string;
}

interface ExportAuditRow {
  id: string;
  actor_email?: string | null;
  actor_id?: string | null;
  action: string;
  metadata_json?: Record<string, unknown>;
  metadata?: Record<string, unknown>;
  created_at: string;
}

interface EvidenceScheduleItem {
  id: string;
  name: string;
  format: 'markdown' | 'pdf';
  window: string;
  cadence: 'daily' | 'weekly' | 'monthly';
  enabled: boolean;
  next_run_at: string;
  last_run_at?: string | null;
  last_filename?: string | null;
  has_report: boolean;
}

const EXPORT_PAGE_SIZE = 20;

export default function EvidenceReportsPage() {
  const { t } = useOptionalI18n();
  const { can, loading: permLoading } = usePermissions();
  const canExport = can('evidence:export');
  const canReadAudit = can('audit:read');

  const [format, setFormat] = useState<'pdf' | 'markdown'>('pdf');
  const [windowRange, setWindowRange] = useState<'7d' | '30d' | '90d'>('30d');
  const [serviceId, setServiceId] = useState<string>('');
  const [services, setServices] = useState<ServiceOption[]>([]);
  const [recentExports, setRecentExports] = useState<ExportAuditRow[]>([]);
  const [exportAction, setExportAction] = useState('evidence_exported');
  const [exportActor, setExportActor] = useState('');
  const [exportOffset, setExportOffset] = useState(0);
  const [exportTotal, setExportTotal] = useState(0);
  const [exportLoading, setExportLoading] = useState(false);
  const [schedules, setSchedules] = useState<EvidenceScheduleItem[]>([]);
  const [scheduleName, setScheduleName] = useState('');
  const [scheduleCadence, setScheduleCadence] = useState<'daily' | 'weekly' | 'monthly'>('weekly');
  const [scheduleBusy, setScheduleBusy] = useState(false);

  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastSha256, setLastSha256] = useState<string | null>(null);
  const [lastFilename, setLastFilename] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const loadExportHistory = useCallback(
    async (next: { offset?: number; action?: string; actor?: string } = {}) => {
      const offset = next.offset ?? exportOffset;
      const action = next.action ?? exportAction;
      const actor = next.actor ?? exportActor;
      setExportLoading(true);
      const params = new URLSearchParams();
      params.set('limit', String(EXPORT_PAGE_SIZE));
      params.set('offset', String(offset));
      if (action) params.set('action', action);
      if (actor.trim()) params.set('actor_email', actor.trim());
      const res = await apiFetch(`/api/v1/audit-logs?${params.toString()}`).catch(() => null);
      if (res?.ok) {
        const body = await res.json();
        setRecentExports(Array.isArray(body.items) ? body.items : []);
        setExportTotal(Number(body.total ?? 0));
      }
      setExportLoading(false);
    },
    [exportAction, exportActor, exportOffset]
  );

  const loadContext = useCallback(async () => {
    const svcRes = await apiFetch('/api/v1/services').catch(() => null);
    if (svcRes?.ok) {
      const d = await svcRes.json();
      setServices(Array.isArray(d.items) ? d.items : []);
    }
  }, []);

  useEffect(() => {
    if (permLoading || !canExport) return;
    let active = true;
    void apiFetch('/api/v1/services')
      .then(async (svcRes) => {
        if (!active || !svcRes.ok) return;
        const d = await svcRes.json();
        if (active) setServices(Array.isArray(d.items) ? d.items : []);
      })
      .catch(() => null);
    if (canReadAudit) {
      void apiFetch(`/api/v1/audit-logs?limit=${EXPORT_PAGE_SIZE}&offset=0&action=evidence_exported`)
        .then(async (audRes) => {
          if (!active || !audRes.ok) return;
          const d = await audRes.json();
          if (active) {
            setRecentExports(Array.isArray(d.items) ? d.items : []);
            setExportTotal(Number(d.total ?? 0));
          }
        })
        .catch(() => null);
    }
    return () => {
      active = false;
    };
  }, [permLoading, canExport, canReadAudit]);

  useEffect(() => {
    if (permLoading || !canExport) return;
    let active = true;
    void apiFetch('/api/v1/evidence/schedules')
      .then(async (res) => {
        if (!active || !res.ok) return;
        const body = await res.json();
        if (active) setSchedules(Array.isArray(body.items) ? body.items : []);
      })
      .catch(() => null);
    return () => {
      active = false;
    };
  }, [permLoading, canExport]);

  async function createSchedule() {
    if (!scheduleName.trim()) return;
    setScheduleBusy(true);
    const res = await apiFetch('/api/v1/evidence/schedules', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: scheduleName.trim(),
        format,
        window: windowRange,
        service_id: serviceId || null,
        cadence: scheduleCadence
      })
    }).catch(() => null);
    setScheduleBusy(false);
    if (!res?.ok) {
      setError(t('flex.evidence.schedule.createFailed'));
      return;
    }
    const created = await res.json();
    setSchedules((prev) => [created, ...prev]);
    setScheduleName('');
  }

  async function runSchedule(id: string) {
    setScheduleBusy(true);
    const res = await apiFetch(`/api/v1/evidence/schedules/${id}/run`, { method: 'POST' }).catch(() => null);
    setScheduleBusy(false);
    if (!res?.ok) {
      setError(t('flex.evidence.schedule.runFailed'));
      return;
    }
    const updated = await res.json();
    setSchedules((prev) => prev.map((item) => (item.id === id ? updated : item)));
  }

  async function deleteSchedule(id: string) {
    const res = await apiFetch(`/api/v1/evidence/schedules/${id}`, { method: 'DELETE' }).catch(() => null);
    if (!res?.ok) {
      setError(t('flex.evidence.schedule.deleteFailed'));
      return;
    }
    setSchedules((prev) => prev.filter((item) => item.id !== id));
  }

  function applyExportFilters() {
    setExportOffset(0);
    void loadExportHistory({ offset: 0 });
  }

  function changeExportAction(action: string) {
    setExportAction(action);
    setExportOffset(0);
    void loadExportHistory({ offset: 0, action });
  }

  function resetExportFilters() {
    setExportAction('evidence_exported');
    setExportActor('');
    setExportOffset(0);
    void loadExportHistory({ offset: 0, action: 'evidence_exported', actor: '' });
  }

  function pageExports(direction: -1 | 1) {
    const next = Math.max(exportOffset + direction * EXPORT_PAGE_SIZE, 0);
    setExportOffset(next);
    void loadExportHistory({ offset: next });
  }

  if (permLoading) {
    return <PageContainer><div className='p-6 text-sm text-muted-foreground'>{t('pagesC.common.loadingPermissions')}</div></PageContainer>;
  }
  if (!canExport) {
    return <AccessRestricted requiredPermission='evidence:export' />;
  }

  async function handleExport(e: React.SyntheticEvent<HTMLFormElement>) {
    e.preventDefault();
    setExporting(true);
    setError(null);
    setCopied(false);

    const res = await apiFetch('/api/v1/evidence/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        format,
        window: windowRange,
        service_id: serviceId || null
      })
    }).catch(() => null);

    if (!res || !res.ok) {
      const body = res ? await res.json().catch(() => ({})) : {};
      setError(body.detail || t('pagesC.evidence.error.export'));
      setExporting(false);
      return;
    }

    const sha = res.headers.get('x-evidence-sha256');
    const disp = res.headers.get('content-disposition') || '';
    const fnMatch = disp.match(/filename="?([^";]+)"?/i);
    const filename = fnMatch ? fnMatch[1] : `devsecops-evidence-${windowRange}.${format === 'pdf' ? 'pdf' : 'md'}`;

    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);

    setLastSha256(sha);
    setLastFilename(filename);
    setExporting(false);
    void loadContext();
    setExportOffset(0);
    void loadExportHistory({ offset: 0 });
  }

  async function copySha() {
    if (!lastSha256) return;
    await navigator.clipboard.writeText(lastSha256).catch(() => null);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div>
          <h1 className='text-2xl font-bold tracking-tight'>{t('pagesC.evidence.title')}</h1>
          <p className='text-sm text-muted-foreground'>{t('pagesC.evidence.description')}</p>
        </div>

        <div className='grid gap-6 lg:grid-cols-12'>
          <Card className='lg:col-span-7'>
            <CardHeader>
              <CardTitle>{t('pagesC.evidence.form.title')}</CardTitle>
              <CardDescription>{t('pagesC.evidence.form.description')}</CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleExport} className='space-y-4'>
                <div className='grid gap-4 sm:grid-cols-3'>
                  <div className='space-y-1.5'>
                    <Label htmlFor='ev-format'>{t('pagesC.evidence.form.format')}</Label>
                    <select
                      id='ev-format'
                      value={format}
                      onChange={(e) => setFormat(e.target.value as 'pdf' | 'markdown')}
                      className='flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm'
                    >
                      <option value='pdf'>{t('pagesC.evidence.form.formatPdf')}</option>
                      <option value='markdown'>{t('pagesC.evidence.form.formatMarkdown')}</option>
                    </select>
                  </div>
                  <div className='space-y-1.5'>
                    <Label htmlFor='ev-window'>{t('pagesC.evidence.form.window')}</Label>
                    <select
                      id='ev-window'
                      value={windowRange}
                      onChange={(e) => setWindowRange(e.target.value as '7d' | '30d' | '90d')}
                      className='flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm'
                    >
                      <option value='7d'>{t('pagesC.evidence.form.window7d')}</option>
                      <option value='30d'>{t('pagesC.evidence.form.window30d')}</option>
                      <option value='90d'>{t('pagesC.evidence.form.window90d')}</option>
                    </select>
                  </div>
                  <div className='space-y-1.5'>
                    <Label htmlFor='ev-service'>{t('pagesC.evidence.form.serviceScope')}</Label>
                    <select
                      id='ev-service'
                      value={serviceId}
                      onChange={(e) => setServiceId(e.target.value)}
                      className='flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm'
                    >
                      <option value=''>{t('pagesC.evidence.form.allServices')}</option>
                      {services.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {error && (
                  <div className='rounded-md border border-destructive/40 bg-destructive/10 px-3.5 py-2 text-xs text-destructive'>
                    {error}
                  </div>
                )}

                <Button type='submit' disabled={exporting} className='w-full sm:w-auto'>
                  <IconDownload className='mr-2 h-4 w-4' />
                  {exporting
                    ? t('pagesC.evidence.action.generating')
                    : t('pagesC.evidence.action.generate', { format: format.toUpperCase() })}
                </Button>

                {lastSha256 && (
                  <div className='rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-xs'>
                    <div className='flex items-center justify-between gap-2'>
                      <span className='font-medium text-emerald-400'>
                        {t('pagesC.evidence.result.complete', { filename: lastFilename ?? '' })}
                      </span>
                      <Button type='button' variant='outline' size='sm' onClick={() => void copySha()}>
                        {copied ? <IconCheck className='mr-1 h-3.5 w-3.5' /> : <IconCopy className='mr-1 h-3.5 w-3.5' />}
                        {copied
                          ? t('common.copied')
                          : t('pagesC.evidence.result.copySha')}
                      </Button>
                    </div>
                    <div className='mt-2 break-all font-mono text-[11px] text-muted-foreground'>
                      X-Evidence-SHA256: <span className='text-foreground'>{lastSha256}</span>
                    </div>
                  </div>
                )}
              </form>
            </CardContent>
          </Card>

          <Card className='lg:col-span-5'>
            <CardHeader>
              <CardTitle className='flex items-center gap-2 text-base'>
                <IconShieldCheck className='h-4 w-4 text-emerald-400' />
                {t('pagesC.evidence.included.title')}
              </CardTitle>
            </CardHeader>
            <CardContent className='space-y-2.5 text-xs text-muted-foreground'>
              <div className='rounded-md border bg-muted/30 p-2.5'>
                <span className='font-medium text-foreground'>
                  {t('pagesC.evidence.included.executive.title')}
                </span>
                <p className='mt-0.5'>{t('pagesC.evidence.included.executive.body')}</p>
              </div>
              <div className='rounded-md border bg-muted/30 p-2.5'>
                <span className='font-medium text-foreground'>
                  {t('pagesC.evidence.included.owasp.title')}
                </span>
                <p className='mt-0.5'>{t('pagesC.evidence.included.owasp.body')}</p>
              </div>
              <div className='rounded-md border bg-muted/30 p-2.5'>
                <span className='font-medium text-foreground'>
                  {t('pagesC.evidence.included.supplyChain.title')}
                </span>
                <p className='mt-0.5'>{t('pagesC.evidence.included.supplyChain.body')}</p>
              </div>
              <div className='rounded-md border bg-muted/30 p-2.5'>
                <span className='font-medium text-foreground'>
                  {t('pagesC.evidence.included.audit.title')}
                </span>
                <p className='mt-0.5'>{t('pagesC.evidence.included.audit.body')}</p>
              </div>
            </CardContent>
          </Card>
        </div>

        <Card className='mt-4'>
          <CardHeader>
            <CardTitle className='text-base'>{t('flex.evidence.schedule.title')}</CardTitle>
            <CardDescription>{t('flex.evidence.schedule.description')}</CardDescription>
          </CardHeader>
          <CardContent className='space-y-3'>
            <div className='flex flex-wrap items-end gap-2'>
              <Input
                value={scheduleName}
                onChange={(e) => setScheduleName(e.target.value)}
                placeholder={t('flex.evidence.schedule.namePlaceholder')}
                className='h-9 w-64'
              />
              <select
                aria-label={t('flex.evidence.schedule.cadence')}
                value={scheduleCadence}
                onChange={(e) => setScheduleCadence(e.target.value as typeof scheduleCadence)}
                className='h-9 rounded-md border border-input bg-background px-3 text-sm'
              >
                <option value='daily'>{t('flex.evidence.schedule.daily')}</option>
                <option value='weekly'>{t('flex.evidence.schedule.weekly')}</option>
                <option value='monthly'>{t('flex.evidence.schedule.monthly')}</option>
              </select>
              <Button size='sm' disabled={scheduleBusy || !scheduleName.trim()} onClick={() => void createSchedule()}>
                {t('flex.evidence.schedule.create')}
              </Button>
              <span className='text-xs text-muted-foreground'>{t('flex.evidence.schedule.usesForm')}</span>
            </div>
            {schedules.length === 0 ? (
              <p className='py-3 text-xs text-muted-foreground'>{t('flex.evidence.schedule.empty')}</p>
            ) : (
              <div className='divide-y text-xs'>
                {schedules.map((item) => (
                  <div key={item.id} className='flex flex-wrap items-center justify-between gap-2 py-2'>
                    <div>
                      <div className='font-medium'>{item.name}</div>
                      <div className='text-muted-foreground'>
                        {item.cadence} · {item.format} · {item.window}
                        {item.next_run_at ? ` · next ${new Date(item.next_run_at).toLocaleString()}` : ''}
                      </div>
                    </div>
                    <div className='flex items-center gap-1.5'>
                      {item.has_report && (
                        <a
                          className='rounded-md border px-2 py-1 hover:bg-muted'
                          href={`/api/backend/api/v1/evidence/schedules/${item.id}/download`}
                        >
                          {t('flex.evidence.schedule.download')}
                        </a>
                      )}
                      <Button size='sm' variant='outline' disabled={scheduleBusy} onClick={() => void runSchedule(item.id)}>
                        {t('flex.evidence.schedule.run')}
                      </Button>
                      <Button size='sm' variant='ghost' disabled={scheduleBusy} onClick={() => void deleteSchedule(item.id)}>
                        {t('flex.evidence.schedule.delete')}
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className='flex items-center gap-2 text-base'>
              <IconFileDescription className='h-4 w-4' />
              {t('pagesC.evidence.recent.title')}
            </CardTitle>
            <CardDescription>{t('pagesC.evidence.recent.description')}</CardDescription>
          </CardHeader>
          <CardContent className='space-y-3'>
            <div className='flex flex-wrap items-center gap-2'>
              <select
                aria-label={t('flex.evidence.action')}
                value={exportAction}
                onChange={(e) => changeExportAction(e.target.value)}
                className='flex h-9 rounded-md border border-input bg-background px-3 py-1 text-sm'
              >
                <option value='evidence_exported'>{t('flex.evidence.actionExport')}</option>
                <option value=''>{t('flex.evidence.allActions')}</option>
              </select>
              <Input
                className='h-9 w-52'
                placeholder={t('flex.evidence.actorPlaceholder')}
                value={exportActor}
                onChange={(e) => setExportActor(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') applyExportFilters();
                }}
              />
              <Button size='sm' variant='outline' onClick={applyExportFilters} disabled={exportLoading}>
                {t('flex.evidence.apply')}
              </Button>
              <Button size='sm' variant='ghost' onClick={resetExportFilters} disabled={exportLoading}>
                {t('flex.evidence.reset')}
              </Button>
              <span className='ml-auto text-xs text-muted-foreground tabular-nums'>
                {t('flex.evidence.pager.showing', { shown: recentExports.length, total: exportTotal })}
              </span>
            </div>
            {exportLoading ? (
              <div className='py-6 text-center text-xs text-muted-foreground'>
                {t('pagesC.evidence.recent.loading')}
              </div>
            ) : recentExports.length === 0 ? (
              <div className='py-6 text-center text-xs text-muted-foreground'>
                {t('pagesC.evidence.recent.empty')}
              </div>
            ) : (
              <div className='divide-y text-xs'>
                {recentExports.map((row) => {
                  const meta = row.metadata_json ?? row.metadata ?? {};
                  return (
                    <div key={row.id} className='flex flex-wrap items-center justify-between gap-3 py-2.5'>
                      <div className='flex flex-wrap items-center gap-2'>
                        <Badge variant='outline' className='font-mono uppercase'>
                          {String(meta.format ?? 'report')}
                        </Badge>
                        <span className='font-medium'>{row.actor_email || row.actor_id || t('pagesC.evidence.recent.actorFallback')}</span>
                        {meta.window ? (
                          <span className='text-muted-foreground'>
                            {t('pagesC.evidence.recent.window', { window: String(meta.window) })}
                          </span>
                        ) : null}
                      </div>
                      <span className='font-mono text-[11px] text-muted-foreground tabular-nums'>
                        {row.created_at ? new Date(row.created_at).toLocaleString() : '-'}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
            <div className='flex items-center justify-between border-t pt-3'>
              <Button
                size='sm'
                variant='outline'
                disabled={exportOffset === 0 || exportLoading}
                onClick={() => pageExports(-1)}
              >
                {t('flex.evidence.pager.prev')}
              </Button>
              <span className='font-mono text-xs text-muted-foreground tabular-nums'>
                {exportOffset + Math.min(recentExports.length, EXPORT_PAGE_SIZE)} / {exportTotal}
              </span>
              <Button
                size='sm'
                variant='outline'
                disabled={exportOffset + EXPORT_PAGE_SIZE >= exportTotal || exportLoading}
                onClick={() => pageExports(1)}
              >
                {t('flex.evidence.pager.next')}
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </PageContainer>
  );
}
