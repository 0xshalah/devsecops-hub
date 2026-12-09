'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import {
  IconArrowUpRight,
  IconEdit,
  IconPlayerPlay,
  IconPlus,
  IconServer,
  IconTrash
} from '@tabler/icons-react';
import { toast } from 'sonner';
import { AccessRestricted } from '@/components/access-restricted';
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
import { useScanRunsRealtime } from '@/hooks/use-scan-runs-realtime';
import { apiFetch } from '@/lib/auth-client';
import { downloadCsv } from '@/lib/csv';
import { usePermissions } from '@/lib/permissions';

type ExposureTier = 'internet_facing_prod' | 'internal_prod' | 'staging' | 'dev';

interface ServiceItem {
  id: string;
  name: string;
  slug: string;
  exposure_tier: ExposureTier;
  repo_url?: string | null;
  default_branch: string;
  owner_team?: string | null;
  open_findings_count: number;
  open_kev_count: number;
  last_scan_verdict?: string | null;
  last_scan_at?: string | null;
}

interface CITargetOption {
  connector_id: string;
  name: string;
  environment: 'local' | 'vps' | 'cloud';
  job_name: string;
  eligible: boolean;
  reason: string | null;
  is_default: boolean;
}

interface CIBinding {
  service_id: string;
  connector_id: string;
  job_name: string;
  priority: number;
}

interface ScanAttempt {
  name: string;
  status: string;
  error?: string | null;
  queue_url?: string | null;
}

export default function ServicesPage() {
  const router = useRouter();
  const { t } = useI18n();
  const { me, can, loading: permLoading } = usePermissions();
  const canRead = can('metrics:read');
  const canWrite = can('policies:write');
  const canBindCi = can('connectors:write');
  const canDelete = can('records:delete');
  const canTrigger = can('scans:trigger');
  const workspaceId = me?.active_workspace?.id ?? null;
  const inFlightRef = useRef(false);
  const debounceTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const [items, setItems] = useState<ServiceItem[]>([]);
  const [search, setSearch] = useState('');
  const [exposure, setExposure] = useState('');
  const [sortBy, setSortBy] = useState<'name' | 'findings' | 'kev'>('name');
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  // Add / Edit service modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<ServiceItem | null>(null);
  const [name, setName] = useState('');
  const [exposureTier, setExposureTier] = useState<ExposureTier>('internal_prod');
  const [repoUrl, setRepoUrl] = useState('');
  const [defaultBranch, setDefaultBranch] = useState('main');
  const [ownerTeam, setOwnerTeam] = useState('');
  const [saving, setSaving] = useState(false);

  // Quick Run Scan modal
  const [scanTarget, setScanTarget] = useState<ServiceItem | null>(null);
  const [scanBranch, setScanBranch] = useState('main');
  const [scanAttempts, setScanAttempts] = useState<ScanAttempt[]>([]);
  const [triggering, setTriggering] = useState(false);

  // CI target binding
  const [ciTargets, setCiTargets] = useState<CITargetOption[]>([]);
  const [ciBindings, setCiBindings] = useState<CIBinding[]>([]);
  const [ciDialogService, setCiDialogService] = useState<ServiceItem | null>(null);
  const [ciConnectorId, setCiConnectorId] = useState('');
  const [ciJobName, setCiJobName] = useState('devsecops-hub-ci');
  const [ciPriority, setCiPriority] = useState(100);
  const [ciSaving, setCiSaving] = useState(false);

  // Archive service with a dependency preview
  const [archiveTarget, setArchiveTarget] = useState<ServiceItem | null>(null);
  const [archiveImpact, setArchiveImpact] = useState<Record<string, number> | null>(null);
  const [archiving, setArchiving] = useState(false);
  const [views, setViews] = useState<Array<{ id: string; name: string; query: Record<string, string> }>>([]);
  const [viewName, setViewName] = useState('');
  const [viewBusy, setViewBusy] = useState(false);
  const [selectedViewId, setSelectedViewId] = useState('');

  const exposureLabels: Record<ExposureTier, string> = {
    internet_facing_prod: t('pagesB.services.exposure.internetFacingProd'),
    internal_prod: t('pagesB.services.exposure.internalProd'),
    staging: t('pagesB.services.exposure.staging'),
    dev: t('pagesB.services.exposure.dev')
  };

  const loadServicesSilent = useCallback(async () => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    try {
      const res = await apiFetch('/api/v1/services').catch(() => null);
      if (res?.ok) {
        const d = await res.json();
        setItems(Array.isArray(d.items) ? d.items : []);
      }
    } finally {
      inFlightRef.current = false;
    }
  }, []);

  const loadServices = useCallback(async () => {
    setLoading(true);
    setError(false);
    const res = await apiFetch('/api/v1/services').catch(() => null);
    if (!res?.ok) {
      setError(true);
      setLoading(false);
      return;
    }
    const d = await res.json();
    setItems(Array.isArray(d.items) ? d.items : []);
    setLoading(false);
  }, []);

  const loadCiTargets = useCallback(async () => {
    const res = await apiFetch('/api/v1/ci/targets').catch(() => null);
    if (!res?.ok) return;
    const body = await res.json().catch(() => null);
    setCiTargets(Array.isArray(body?.items) ? body.items : []);
    setCiBindings(Array.isArray(body?.bindings) ? body.bindings : []);
  }, []);

  useEffect(() => {
    if (permLoading || !canRead) return;
    let active = true;
    void apiFetch('/api/v1/views?scope=services')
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

  async function saveServiceView() {
    if (!viewName.trim()) return;
    setViewBusy(true);
    const res = await apiFetch('/api/v1/views', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: viewName.trim(),
        scope: 'services',
        query: { q: search, exposure, sort: sortBy }
      })
    }).catch(() => null);
    setViewBusy(false);
    if (!res?.ok) {
      const body = res ? await res.json().catch(() => ({})) : {};
      toast.error(String(body.detail ?? t('flex.services.views.saveFailed')));
      return;
    }
    const created = await res.json();
    setViews((prev) => [...prev, created]);
    setViewName('');
    toast.success(t('flex.services.views.saved'));
  }

  function applyServiceView(id: string) {
    setSelectedViewId(id);
    const view = views.find((item) => item.id === id);
    if (!view) return;
    setSearch(String(view.query.q ?? ''));
    setExposure(String(view.query.exposure ?? ''));
    setSortBy((view.query.sort as 'name' | 'findings' | 'kev') ?? 'name');
    setPage(1);
  }

  async function deleteServiceView(id: string) {
    const res = await apiFetch(`/api/v1/views/${id}`, { method: 'DELETE' }).catch(() => null);
    if (!res?.ok) {
      toast.error(t('flex.services.views.deleteFailed'));
      return;
    }
    setViews((prev) => prev.filter((item) => item.id !== id));
    if (selectedViewId === id) setSelectedViewId('');
  }

  useEffect(() => {
    if (permLoading || !canRead) return;
    let active = true;
    void apiFetch('/api/v1/ci/targets')
      .then(async (res) => {
        if (!active || !res.ok) return;
        const body = await res.json().catch(() => null);
        if (!active) return;
        setCiTargets(Array.isArray(body?.items) ? body.items : []);
        setCiBindings(Array.isArray(body?.bindings) ? body.bindings : []);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [permLoading, canRead]);

  useEffect(() => {
    if (permLoading || !canRead) return;
    let active = true;
    void apiFetch('/api/v1/services')
      .then(async (res) => {
        if (!active) return;
        if (!res.ok) {
          setError(true);
          setLoading(false);
          return;
        }
        const d = await res.json();
        if (!active) return;
        setItems(Array.isArray(d.items) ? d.items : []);
        setLoading(false);
      })
      .catch(() => {
        if (!active) return;
        setError(true);
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [permLoading, canRead]);

  useEffect(() => {
    return () => {
      if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    };
  }, []);

  const handleRealtimeEvent = useCallback(() => {
    if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    debounceTimerRef.current = setTimeout(() => {
      void loadServicesSilent();
    }, 1000);
  }, [loadServicesSilent]);

  const { status: rtStatus, reconnect } = useScanRunsRealtime({
    workspaceId: canRead ? workspaceId : null,
    onEvent: handleRealtimeEvent
  });

  const searchParams = useSearchParams();
  const newParam = searchParams.get('new');
  useEffect(() => {
    if (!permLoading && canWrite && newParam === '1') {
      openAdd();
    }
  }, [permLoading, canWrite, newParam]);

  if (permLoading) {
    return (
      <PageContainer>
        <div className='p-6 text-sm text-muted-foreground'>{t('pagesB.common.loadingPermissions')}</div>
      </PageContainer>
    );
  }
  if (!canRead) {
    return <AccessRestricted requiredPermission='metrics:read' />;
  }

  function openAdd() {
    setEditing(null);
    setName('');
    setExposureTier('internal_prod');
    setRepoUrl('');
    setDefaultBranch('main');
    setOwnerTeam('');
    setModalOpen(true);
  }

  function openEdit(svc: ServiceItem) {
    setEditing(svc);
    setName(svc.name);
    setExposureTier(svc.exposure_tier || 'internal_prod');
    setRepoUrl(svc.repo_url || '');
    setDefaultBranch(svc.default_branch || 'main');
    setOwnerTeam(svc.owner_team || '');
    setModalOpen(true);
  }

  async function handleSaveService(e: React.SyntheticEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!canWrite) return;
    setSaving(true);
    const url = editing ? `/api/v1/services/${editing.id}` : '/api/v1/services';
    const method = editing ? 'PATCH' : 'POST';
    const res = await apiFetch(url, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: name.trim(),
        exposure_tier: exposureTier,
        repo_url: repoUrl.trim() || null,
        default_branch: defaultBranch.trim() || 'main',
        owner_team: ownerTeam.trim() || null
      })
    }).catch(() => null);
    setSaving(false);
    if (!res?.ok) {
      const body = res ? await res.json().catch(() => ({})) : {};
      toast.error(body.detail || t('pagesB.services.toast.saveFailed'));
      return;
    }
    toast.success(editing ? t('pagesB.services.toast.updated') : t('pagesB.services.toast.created'));
    setModalOpen(false);
    void loadServices();
  }

  async function handleQuickScan(e: React.SyntheticEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!scanTarget || !canTrigger) return;
    setTriggering(true);
    setScanAttempts([]);
    const res = await apiFetch('/api/v1/ci/trigger', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        service_id: scanTarget.id,
        parameters: {
          SERVICE_NAME: scanTarget.name,
          BRANCH: scanBranch.trim() || scanTarget.default_branch || 'main'
        }
      })
    }).catch(() => null);
    setTriggering(false);
    const body = res ? await res.json().catch(() => null) : null;
    const attempts: ScanAttempt[] = Array.isArray(body?.attempts) ? body.attempts : [];
    setScanAttempts(attempts);
    if (res?.ok) {
      toast.success(
        t('flex.services.scan.queuedOn', {
          name: String(body?.connector_name ?? 'Jenkins')
        }),
        { description: String(body?.job_name ?? '') }
      );
      setScanTarget(null);
      if (typeof body?.build_id === 'string' && body.build_id) {
        router.push(`/dashboard/builds/${body.build_id}`);
        return;
      }
      void loadServices();
      return;
    }
    if (body?.status === 'unknown') {
      toast.error(t('flex.services.scan.unknown'));
      return;
    }
    const firstError = attempts.find((attempt) => attempt.error)?.error;
    toast.error(String(firstError ?? body?.error ?? t('pagesB.services.toast.queueFailed')));
  }

  function bindingFor(serviceId: string): CIBinding | undefined {
    return ciBindings.find((binding) => binding.service_id === serviceId);
  }

  function openCiDialog(service: ServiceItem) {
    const binding = bindingFor(service.id);
    const fallback = ciTargets.find((target) => target.is_default) ?? ciTargets[0];
    setCiDialogService(service);
    setCiConnectorId(binding?.connector_id ?? fallback?.connector_id ?? '');
    setCiJobName(binding?.job_name ?? fallback?.job_name ?? 'devsecops-hub-ci');
    setCiPriority(binding?.priority ?? 100);
  }

  async function saveCiTarget() {
    if (!ciDialogService || !ciConnectorId || !ciJobName.trim()) return;
    setCiSaving(true);
    const res = await apiFetch(`/api/v1/services/${ciDialogService.id}/ci-target`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        connector_id: ciConnectorId,
        job_name: ciJobName.trim(),
        priority: ciPriority
      })
    }).catch(() => null);
    setCiSaving(false);
    if (!res?.ok) {
      const body = res ? await res.json().catch(() => null) : null;
      toast.error(String(body?.detail ?? t('pagesB.services.toast.saveFailed')));
      return;
    }
    toast.success(t('flex.services.ciTarget.saved'));
    setCiDialogService(null);
    void loadCiTargets();
  }

  async function clearCiTarget() {
    if (!ciDialogService) return;
    const binding = bindingFor(ciDialogService.id);
    if (!binding) {
      setCiDialogService(null);
      return;
    }
    setCiSaving(true);
    const res = await apiFetch(
      `/api/v1/services/${ciDialogService.id}/ci-target?connector_id=${encodeURIComponent(binding.connector_id)}`,
      { method: 'DELETE' }
    ).catch(() => null);
    setCiSaving(false);
    if (!res?.ok) {
      toast.error(t('pagesB.services.toast.saveFailed'));
      return;
    }
    toast.success(t('flex.services.ciTarget.cleared'));
    setCiDialogService(null);
    void loadCiTargets();
  }

  async function openArchiveDialog(service: ServiceItem) {
    setArchiveTarget(service);
    setArchiveImpact(null);
    const res = await apiFetch(`/api/v1/services/${service.id}/deletion-impact`).catch(() => null);
    if (res?.ok) {
      const body = await res.json().catch(() => null);
      setArchiveImpact(body?.counts ?? null);
    }
  }

  async function archiveService() {
    if (!archiveTarget) return;
    setArchiving(true);
    const res = await apiFetch(
      `/api/v1/services/${archiveTarget.id}?reason=${encodeURIComponent(t('flex.services.archive.reason'))}`,
      { method: 'DELETE' }
    ).catch(() => null);
    setArchiving(false);
    if (!res?.ok) {
      toast.error(t('flex.services.archive.failed'));
      return;
    }
    toast.success(t('flex.services.archive.done', { name: archiveTarget.name }));
    setArchiveTarget(null);
    setArchiveImpact(null);
    void loadServices();
    void loadCiTargets();
  }

  const searchTerm = search.trim().toLowerCase();
  const shown = items
    .filter((row: ServiceItem) => (exposure ? row.exposure_tier === exposure : true))
    .filter((row: ServiceItem) =>
      searchTerm ? JSON.stringify(row).toLowerCase().includes(searchTerm) : true
    )
    .toSorted((a, b) => {
      if (sortBy === 'findings') return b.open_findings_count - a.open_findings_count;
      if (sortBy === 'kev') return b.open_kev_count - a.open_kev_count;
      return a.name.localeCompare(b.name);
    });

  const SERVICE_PAGE_SIZE = 12;
  const pageCount = Math.max(Math.ceil(shown.length / SERVICE_PAGE_SIZE), 1);
  const safePage = Math.min(page, pageCount);
  const pagedServices = shown.slice((safePage - 1) * SERVICE_PAGE_SIZE, safePage * SERVICE_PAGE_SIZE);

  function exportServices() {
    downloadCsv(
      `services.csv`,
      ['name', 'exposure', 'owner_team', 'default_branch', 'repo_url', 'open_findings', 'open_kev', 'last_scan_verdict', 'last_scan_at'],
      shown.map((row) => [
        row.name,
        row.exposure_tier,
        row.owner_team ?? '',
        row.default_branch,
        row.repo_url ?? '',
        row.open_findings_count,
        row.open_kev_count,
        row.last_scan_verdict ?? '',
        row.last_scan_at ?? ''
      ])
    );
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div>
            <h1 className='text-2xl font-bold tracking-tight'>{t('pagesB.services.title')}</h1>
            <p className='text-sm text-muted-foreground'>{t('pagesB.services.description')}</p>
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
            <Button size='sm' variant='outline' onClick={exportServices} disabled={shown.length === 0}>
              {t('flex.services.csv')}
            </Button>
            {canWrite && (
              <Button onClick={openAdd}>
                <IconPlus className='mr-1.5 h-4 w-4' />
                {t('pagesB.services.add')}
              </Button>
            )}
          </div>
        </div>

        {error && (
          <div className='rounded-md border border-destructive/40 bg-destructive/10 px-4 py-2.5 text-sm text-destructive'>
            {t('pagesB.services.error.load')}
          </div>
        )}

        {loading ? (
          <div className='text-sm text-muted-foreground'>{t('pagesB.services.loading')}</div>
        ) : items.length === 0 ? (
          <Card>
            <CardContent className='flex flex-col items-center justify-center py-12 text-center'>
              <IconServer className='mb-3 h-10 w-10 text-muted-foreground/60' />
              <p className='text-sm font-medium'>{t('pagesB.services.empty.title')}</p>
              <p className='mt-1 text-xs text-muted-foreground'>{t('pagesB.services.empty.body')}</p>
            </CardContent>
          </Card>
        ) : (
          <div className='grid gap-4 md:grid-cols-2 lg:grid-cols-3'>            <div className='md:col-span-2 lg:col-span-3 flex flex-wrap items-center gap-2'>
              <Input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder={t('flex.search.services')}
                className='max-w-sm'
              />
              <select
                aria-label={t('flex.findings.sort.label')}
                value={sortBy}
                onChange={(e) => {
                  setSortBy(e.target.value as 'name' | 'findings' | 'kev');
                  setPage(1);
                }}
                className="border-input bg-background h-8 rounded-md border px-2 text-sm"
              >
                <option value='name'>name</option>
                <option value='findings'>open findings</option>
                <option value='kev'>open KEV</option>
              </select>
              <select
                aria-label={t('flex.services.exposure')}
                value={exposure}
                onChange={(e) => {
                  setExposure(e.target.value);
                  setPage(1);
                }}
                className="border-input bg-background h-8 rounded-md border px-2 text-sm"
              >
                <option value=''>{t('flex.services.anyExposure')}</option>
                <option value='internet_facing_prod'>internet_facing_prod</option>
                <option value='internal_prod'>internal_prod</option>
                <option value='staging'>staging</option>
                <option value='dev'>dev</option>
              </select>
              {views.length > 0 && (
                <select
                  aria-label={t('flex.services.views.label')}
                  value={selectedViewId}
                  onChange={(e) => e.target.value && applyServiceView(e.target.value)}
                  className="border-input bg-background h-8 rounded-md border px-2 text-sm"
                >
                  <option value=''>{t('flex.services.views.label')}</option>
                  {views.map((view) => (
                    <option key={view.id} value={view.id}>{view.name}</option>
                  ))}
                </select>
              )}
              {canWrite && (
                <div className='flex items-center gap-1'>
                  <Input
                    value={viewName}
                    onChange={(e) => setViewName(e.target.value)}
                    placeholder={t('flex.services.views.namePlaceholder')}
                    className='h-8 w-40 text-xs'
                  />
                  <Button
                    size='sm'
                    variant='outline'
                    disabled={viewBusy || !viewName.trim()}
                    onClick={() => void saveServiceView()}
                  >
                    {t('flex.services.views.save')}
                  </Button>
                  {views.length > 0 && (
                    <Button
                      size='sm'
                      variant='ghost'
                      aria-label={t('flex.services.views.delete')}
                      disabled={!selectedViewId}
                      onClick={() => void deleteServiceView(selectedViewId)}
                    >
                      <IconTrash className='h-3.5 w-3.5' />
                    </Button>
                  )}
                </div>
              )}
            </div>

            {pagedServices.map((svc) => (
              <Card key={svc.id} className='flex flex-col justify-between'>
                <CardHeader className='space-y-1.5'>
                  <div className='flex items-start justify-between gap-2'>
                    <div className='min-w-0'>
                      <CardTitle className='truncate text-base'>{svc.name}</CardTitle>
                      <CardDescription className='truncate font-mono text-xs'>{svc.slug}</CardDescription>
                    </div>
                    <div className='flex items-center gap-1'>
                      {canDelete && (
                        <Button
                          size='icon'
                          variant='ghost'
                          aria-label={t('flex.services.archive.confirm')}
                          onClick={() => void openArchiveDialog(svc)}
                        >
                          <IconTrash className='h-4 w-4 text-destructive' />
                        </Button>
                      )}
                      {canWrite && (
                        <Button
                          size='icon'
                          variant='ghost'
                          aria-label={t('pagesB.services.card.editAria')}
                          onClick={() => openEdit(svc)}
                        >
                          <IconEdit className='h-4 w-4' />
                        </Button>
                      )}
                    </div>
                  </div>
                  <div className='flex flex-wrap gap-1.5 pt-1'>
                    <Badge variant={svc.exposure_tier === 'internet_facing_prod' ? 'destructive' : 'secondary'}>
                      {exposureLabels[svc.exposure_tier] ?? svc.exposure_tier}
                    </Badge>
                    <Badge
                      variant={
                        svc.last_scan_verdict === 'FAIL'
                          ? 'destructive'
                          : svc.last_scan_verdict === 'PASS'
                            ? 'default'
                            : 'outline'
                      }
                    >
                      {t('pagesB.services.card.gate', {
                        verdict: svc.last_scan_verdict ?? t('pagesB.services.card.noRuns')
                      })}
                    </Badge>
                    {bindingFor(svc.id) && (
                      <Badge variant='secondary'>
                        {t('flex.services.ciTarget.bound', {
                          name:
                            ciTargets.find(
                              (target) => target.connector_id === bindingFor(svc.id)?.connector_id
                            )?.name ?? 'Jenkins'
                        })}
                      </Badge>
                    )}
                  </div>
                </CardHeader>
                <CardContent className='space-y-4'>
                  <div className='grid grid-cols-2 gap-2 rounded-md border bg-muted/30 p-3 text-xs tabular-nums'>
                    <div>
                      <div className='text-muted-foreground'>{t('pagesB.services.card.openFindings')}</div>
                      <div className='text-lg font-semibold'>{svc.open_findings_count}</div>
                    </div>
                    <div>
                      <div className='text-muted-foreground'>{t('pagesB.services.card.openKev')}</div>
                      <div className={`text-lg font-semibold ${svc.open_kev_count > 0 ? 'text-destructive' : ''}`}>
                        {svc.open_kev_count}
                      </div>
                    </div>
                  </div>

                  <div className='flex flex-wrap items-center justify-between gap-2'>
                    <Button
                      size='sm'
                      variant='outline'
                      render={
                        <Link
                          href={`/dashboard/findings?service_id=${encodeURIComponent(svc.id)}`}
                          aria-label={t('pagesB.services.card.findingsAria', { name: svc.name })}
                        />
                      }
                    >
                      {t('pagesB.services.card.findings')}
                      <IconArrowUpRight className='ml-1 h-3.5 w-3.5' />
                    </Button>
                    {canBindCi && (
                      <Button size='sm' variant='outline' onClick={() => openCiDialog(svc)}>
                        {t('flex.services.ciTarget')}
                      </Button>
                    )}
                    {canTrigger && (
                      <Button
                        size='sm'
                        onClick={() => {
                          setScanTarget(svc);
                          setScanBranch(svc.default_branch || 'main');
                        }}
                      >
                        <IconPlayerPlay className='mr-1.5 h-3.5 w-3.5' />
                        {t('pagesB.services.card.runScan')}
                      </Button>
                    )}
                  </div>
                </CardContent>
              </Card>
            ))}
            <div className='md:col-span-2 lg:col-span-3 flex items-center justify-between border-t pt-3'>
              <Button
                size='sm'
                variant='outline'
                disabled={safePage === 1}
                onClick={() => setPage(Math.max(1, safePage - 1))}
              >
                {t('flex.services.pager.prev')}
              </Button>
              <span className='font-mono text-xs text-muted-foreground tabular-nums'>
                {t('flex.services.pager.showing', { shown: pagedServices.length, total: shown.length })}
              </span>
              <Button
                size='sm'
                variant='outline'
                disabled={safePage >= pageCount}
                onClick={() => setPage(Math.min(pageCount, safePage + 1))}
              >
                {t('flex.services.pager.next')}
              </Button>
            </div>
          </div>
        )}

        {/* Add / Edit Service Modal */}
        <Dialog open={modalOpen} onOpenChange={setModalOpen}>
          <DialogContent className='sm:max-w-md'>
            <DialogHeader>
              <DialogTitle>
                {editing ? t('pagesB.services.dialog.editTitle') : t('pagesB.services.dialog.addTitle')}
              </DialogTitle>
              <DialogDescription>{t('pagesB.services.dialog.description')}</DialogDescription>
            </DialogHeader>
            <form onSubmit={handleSaveService} className='space-y-4'>
              <div className='space-y-1.5'>
                <Label htmlFor='svc-name'>{t('pagesB.services.form.name')}</Label>
                <Input id='svc-name' required placeholder='payments-api' value={name} onChange={(e) => setName(e.target.value)} />
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='svc-tier'>{t('pagesB.services.form.tier')}</Label>
                <select
                  id='svc-tier'
                  value={exposureTier}
                  onChange={(e) => setExposureTier(e.target.value as ExposureTier)}
                  className='bg-background h-9 w-full rounded-md border px-3 text-sm'
                >
                  <option value='internet_facing_prod'>{t('pagesB.services.form.tier.internetFacingProd')}</option>
                  <option value='internal_prod'>{t('pagesB.services.form.tier.internalProd')}</option>
                  <option value='staging'>{t('pagesB.services.form.tier.staging')}</option>
                  <option value='dev'>{t('pagesB.services.form.tier.dev')}</option>
                </select>
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='svc-repo'>{t('pagesB.services.form.repo')}</Label>
                <Input id='svc-repo' placeholder='https://github.com/org/payments-api' value={repoUrl} onChange={(e) => setRepoUrl(e.target.value)} />
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='svc-branch'>{t('pagesB.services.form.branch')}</Label>
                <Input id='svc-branch' required value={defaultBranch} onChange={(e) => setDefaultBranch(e.target.value)} />
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='svc-owner'>{t('flex.services.ownerTeam')}</Label>
                <Input
                  id='svc-owner'
                  value={ownerTeam}
                  onChange={(e) => setOwnerTeam(e.target.value)}
                  placeholder={t('flex.services.ownerTeamPlaceholder')}
                />
              </div>
              <DialogFooter>
                <Button type='button' variant='outline' onClick={() => setModalOpen(false)}>
                  {t('pagesB.services.form.cancel')}
                </Button>
                <Button type='submit' disabled={saving}>
                  {saving
                    ? t('pagesB.services.form.saving')
                    : editing
                      ? t('pagesB.services.form.saveChanges')
                      : t('pagesB.services.form.create')}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>

        {/* Quick Run Scan Modal */}
        <Dialog open={Boolean(scanTarget)} onOpenChange={(o) => !o && setScanTarget(null)}>
          <DialogContent className='sm:max-w-md'>
            <DialogHeader>
              <DialogTitle>{t('pagesB.services.scan.title', { name: scanTarget?.name ?? '' })}</DialogTitle>
              <DialogDescription>{t('pagesB.services.scan.description')}</DialogDescription>
            </DialogHeader>
            <form onSubmit={handleQuickScan} className='space-y-4'>
              <div className='space-y-1.5'>
                <Label htmlFor='quick-branch'>{t('pagesB.services.scan.branch')}</Label>
                <Input id='quick-branch' required value={scanBranch} onChange={(e) => setScanBranch(e.target.value)} />
              </div>
              {scanAttempts.length > 0 && (
                <div className='space-y-1 rounded-md border p-2 text-xs'>
                  <div className='text-muted-foreground'>{t('flex.services.scan.attempts')}</div>
                  {scanAttempts.map((attempt, index) => (
                    <div key={`${attempt.name}-${index}`} className='flex items-start justify-between gap-2'>
                      <span className='font-mono'>{attempt.name}</span>
                      <span
                        className={
                          attempt.status === 'queued'
                            ? 'text-emerald-600'
                            : attempt.status === 'unknown'
                              ? 'text-amber-600'
                              : 'text-destructive'
                        }
                      >
                        {attempt.status}
                      </span>
                    </div>
                  ))}
                  {scanAttempts.some((attempt) => attempt.status === 'unknown') && (
                    <p className='text-amber-600'>{t('flex.services.scan.unknown')}</p>
                  )}
                </div>
              )}
              <DialogFooter>
                <Button type='button' variant='outline' onClick={() => setScanTarget(null)}>
                  {t('pagesB.services.scan.cancel')}
                </Button>
                <Button type='submit' disabled={triggering}>
                  {triggering ? t('pagesB.services.scan.queueing') : t('pagesB.services.scan.trigger')}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>

        <Dialog open={Boolean(archiveTarget)} onOpenChange={(open) => !open && setArchiveTarget(null)}>
          <DialogContent className='sm:max-w-md'>
            <DialogHeader>
              <DialogTitle>{t('flex.services.archive.title')}</DialogTitle>
              <DialogDescription>{t('flex.services.archive.description')}</DialogDescription>
            </DialogHeader>
            <div className='space-y-3 text-sm'>
              <div className='font-medium'>{archiveTarget?.name}</div>
              <div className='rounded-md border p-3'>
                <div className='text-muted-foreground mb-2 text-xs'>{t('flex.services.archive.impact')}</div>
                {archiveImpact ? (
                  <div className='grid grid-cols-2 gap-2 text-xs tabular-nums'>
                    <div className='flex justify-between'><span>{t('flex.services.archive.findings')}</span><span>{archiveImpact.findings ?? 0}</span></div>
                    <div className='flex justify-between'><span>{t('flex.services.archive.scanRuns')}</span><span>{archiveImpact.scan_runs ?? 0}</span></div>
                    <div className='flex justify-between'><span>{t('flex.services.archive.sbom')}</span><span>{archiveImpact.sbom_documents ?? 0}</span></div>
                    <div className='flex justify-between'><span>{t('flex.services.archive.attestations')}</span><span>{archiveImpact.attestations ?? 0}</span></div>
                    <div className='flex justify-between'><span>{t('flex.services.archive.ciTargets')}</span><span>{archiveImpact.ci_targets ?? 0}</span></div>
                  </div>
                ) : (
                  <p className='text-muted-foreground text-xs'>{t('flex.services.archive.noImpact')}</p>
                )}
              </div>
            </div>
            <DialogFooter>
              <Button variant='outline' onClick={() => setArchiveTarget(null)}>
                {t('pagesB.services.form.cancel')}
              </Button>
              <Button variant='destructive' disabled={archiving} onClick={() => void archiveService()}>
                {archiving ? t('pagesB.services.form.saving') : t('flex.services.archive.confirm')}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>

        <Dialog open={Boolean(ciDialogService)} onOpenChange={(o) => !o && setCiDialogService(null)}>
          <DialogContent className='sm:max-w-md'>
            <DialogHeader>
              <DialogTitle>{t('flex.services.ciTarget.title')}</DialogTitle>
              <DialogDescription>{t('flex.services.ciTarget.description')}</DialogDescription>
            </DialogHeader>
            <div className='space-y-4'>
              {ciTargets.length === 0 ? (
                <p className='text-muted-foreground text-sm'>{t('flex.services.ciTarget.none')}</p>
              ) : (
                <>
                  <div className='space-y-1.5'>
                    <Label htmlFor='ci-connector'>{t('flex.services.ciTarget.connector')}</Label>
                    <select
                      id='ci-connector'
                      value={ciConnectorId}
                      onChange={(e) => {
                        setCiConnectorId(e.target.value);
                        const target = ciTargets.find((item) => item.connector_id === e.target.value);
                        if (target?.job_name) setCiJobName(target.job_name);
                      }}
                      className='bg-background h-9 w-full rounded-md border px-3 text-sm'
                    >
                      {ciTargets.map((target) => (
                        <option
                          key={target.connector_id}
                          value={target.connector_id}
                          disabled={!target.eligible}
                        >
                          {target.name} · {target.environment}
                          {target.eligible ? '' : ` (${target.reason ?? 'unavailable'})`}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className='grid gap-3 sm:grid-cols-2'>
                    <div className='space-y-1.5'>
                      <Label htmlFor='ci-job'>{t('flex.services.ciTarget.job')}</Label>
                      <Input
                        id='ci-job'
                        value={ciJobName}
                        onChange={(e) => setCiJobName(e.target.value)}
                        placeholder='devsecops-hub-ci'
                      />
                    </div>
                    <div className='space-y-1.5'>
                      <Label htmlFor='ci-priority'>{t('flex.services.ciTarget.priority')}</Label>
                      <Input
                        id='ci-priority'
                        type='number'
                        min={0}
                        max={10000}
                        value={ciPriority}
                        onChange={(e) => setCiPriority(Number(e.target.value) || 0)}
                      />
                    </div>
                  </div>
                </>
              )}
            </div>
            <DialogFooter>
              {ciDialogService && bindingFor(ciDialogService.id) && (
                <Button type='button' variant='ghost' disabled={ciSaving} onClick={() => void clearCiTarget()}>
                  {t('flex.services.ciTarget.clear')}
                </Button>
              )}
              <Button type='button' variant='outline' onClick={() => setCiDialogService(null)}>
                {t('pagesB.services.form.cancel')}
              </Button>
              <Button
                type='button'
                disabled={ciSaving || !ciConnectorId || !ciJobName.trim()}
                onClick={() => void saveCiTarget()}
              >
                {ciSaving ? t('pagesB.services.form.saving') : t('flex.services.ciTarget.save')}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>
    </PageContainer>
  );
}
