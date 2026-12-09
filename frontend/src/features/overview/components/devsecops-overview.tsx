'use client';

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { IconDownload } from '@tabler/icons-react';
import { EvidenceExportMenu } from '@/components/evidence-export-menu';
import { useI18n } from '@/components/i18n/locale-provider';
import PageContainer from '@/components/layout/page-container';
import { ConnectCodingAgentCard } from '@/components/mcp/connect-coding-agent-card';
import { GettingStartedChecklist } from '@/components/onboarding/getting-started-checklist';
import { Badge } from '@/components/ui/badge';
import { InfoHint } from '@/components/ui/info-hint';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { RealtimePageBadge } from '@/components/realtime/connection-status-chip';
import { useOverviewRealtime } from '@/hooks/use-domain-realtime';
import { type ScanRunRealtimePayload, useScanRunsRealtime } from '@/hooks/use-scan-runs-realtime';
import { apiFetch, invalidateApiCache } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

type WindowKey = '30d' | '90d' | '180d';

interface MttrTier {
  count: number;
  mean_days: number | null;
  median_days: number | null;
  p90_days: number | null;
  sla_target_days: number;
  sla_met: boolean | null;
}

interface OverviewPayload {
  window: WindowKey;
  service_id: string | null;
  summary: {
    open_total: number;
    open_kev_count: number;
    sla_overdue_count: number;
    risk_accepted_active_count: number;
    risk_accepted_expiring_soon_count: number;
  };
  mttr: Record<'kev' | 'critical' | 'high' | 'medium' | 'low', MttrTier>;
  policy_gate: {
    total_runs: number;
    pass_pct: number | null;
    warn_pct: number | null;
    fail_pct: number | null;
    pass_rate_delta_pct: number | null;
    top_block_reasons: { reason: string; count: number }[];
  };
  burndown: { week_start: string; new_findings: number; resolved_findings: number; net_open_backlog: number }[];
  age_buckets: { bucket: string; critical: number; high: number; medium: number; low: number; risk_accepted: number }[];
  top_at_risk_services: { service_id: string; service_name: string; open_count: number; kev_count: number; max_risk_score: number }[];
  recent_gate_runs: { id: string; service_id: string; service_name: string; git_sha: string; branch: string; gate_decision: string; started_at: string }[];
}

const AGENT_CARD_DISMISS_KEY = 'dsh_dismiss_agent_card';
const emptySubscribe = () => () => {};
function useStoredAgentCardDismissed(): boolean {
  return useSyncExternalStore(
    emptySubscribe,
    () => {
      try {
        return typeof window !== 'undefined' && window.localStorage.getItem(AGENT_CARD_DISMISS_KEY) === '1';
      } catch {
        return false;
      }
    },
    () => true
  );
}

const OverviewCharts = dynamic(
  () => import('./overview-charts').then((m) => m.OverviewCharts),
  {
    ssr: false,
    loading: () => (
      <div className='grid gap-4 lg:grid-cols-2'>
        <Card>
          <CardHeader>
            <Skeleton className='h-5 w-48' />
            <Skeleton className='h-4 w-64' />
          </CardHeader>
          <CardContent className='h-72'>
            <Skeleton className='h-full w-full rounded-lg' />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <Skeleton className='h-5 w-44' />
            <Skeleton className='h-4 w-60' />
          </CardHeader>
          <CardContent className='h-72'>
            <Skeleton className='h-full w-full rounded-lg' />
          </CardContent>
        </Card>
      </div>
    )
  }
);

const BUCKET_LABELS: Record<string, string> = {
  '0_7d': '0-7d',
  '8_30d': '8-30d',
  '31_90d': '31-90d',
  '90_plus_d': '90+d'
};

export function DevSecOpsOverview() {
  const router = useRouter();
  const { t } = useI18n();
  const { me } = usePermissions();
  const workspaceId = me?.active_workspace?.id ?? null;
  const [windowKey, setWindowKey] = useState<WindowKey>('30d');
  const [serviceId, setServiceId] = useState<string>('');
  const [showRiskAccepted, setShowRiskAccepted] = useState(false);
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<OverviewPayload | null>(null);
  const storedDismissed = useStoredAgentCardDismissed();
  const [localDismissed, setLocalDismissed] = useState(false);
  const agentCardDismissed = storedDismissed || localDismissed;
  const refetchTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  function handleDismissAgentCard() {
    setLocalDismissed(true);
    try {
      window.localStorage.setItem(AGENT_CARD_DISMISS_KEY, '1');
    } catch {
      // Ignore storage quota or privacy-mode errors
    }
  }

  const loadOverview = useCallback(async () => {
    const params = new URLSearchParams({ window: windowKey });
    if (serviceId) params.set('service_id', serviceId);
    if (workspaceId) params.set('_ws', workspaceId);
    const res = await apiFetch(`/api/v1/metrics/overview?${params.toString()}`).catch(() => null);
    if (res?.ok) {
      setData(await res.json());
    }
    setLoading(false);
  }, [serviceId, windowKey, workspaceId]);

  useEffect(() => {
    let cancelled = false;
    async function run() {
      const params = new URLSearchParams({ window: windowKey });
      if (serviceId) params.set('service_id', serviceId);
      if (workspaceId) params.set('_ws', workspaceId);
      const res = await apiFetch(`/api/v1/metrics/overview?${params.toString()}`).catch(() => null);
      if (cancelled) return;
      if (res?.ok) {
        const body = (await res.json()) as OverviewPayload;
        if (!cancelled) setData(body);
      }
      if (!cancelled) setLoading(false);
    }
    void run();
    return () => {
      cancelled = true;
    };
  }, [serviceId, windowKey, workspaceId]);

  useEffect(() => {
    return () => {
      if (refetchTimerRef.current) clearTimeout(refetchTimerRef.current);
    };
  }, []);

  const handleScanRunEvent = useCallback(
    (_eventType: 'insert_scan_run' | 'update_scan_run', payload: ScanRunRealtimePayload) => {
      invalidateApiCache();
      setData((prev) => {
        if (!prev) return prev;
        const existing = prev.recent_gate_runs.find((r) => r.id === payload.id);
        const updatedRun = {
          id: payload.id,
          service_id: payload.service_id,
          service_name: payload.service_name ?? existing?.service_name ?? payload.service_id.slice(0, 8),
          git_sha: payload.git_sha,
          branch: payload.branch ?? existing?.branch ?? 'main',
          gate_decision: payload.policy_verdict ?? payload.status,
          started_at: payload.created_at ?? existing?.started_at ?? new Date().toISOString()
        };
        const deduped = [updatedRun, ...prev.recent_gate_runs.filter((r) => r.id !== payload.id)].slice(0, 5);
        return { ...prev, recent_gate_runs: deduped };
      });
      if (refetchTimerRef.current) clearTimeout(refetchTimerRef.current);
      refetchTimerRef.current = setTimeout(() => {
        void loadOverview();
      }, 800);
    },
    [loadOverview]
  );

  const { status: rtStatus } = useScanRunsRealtime({
    workspaceId,
    onEvent: handleScanRunEvent
  });

  useOverviewRealtime(
    useCallback(() => {
      invalidateApiCache();
      if (refetchTimerRef.current) clearTimeout(refetchTimerRef.current);
      refetchTimerRef.current = setTimeout(() => {
        void loadOverview();
      }, 400);
    }, [loadOverview])
  );

  const primaryMttr = data?.mttr.kev.mean_days !== null ? data?.mttr.kev : data?.mttr.critical;
  const mttrTooltip = primaryMttr && primaryMttr.mean_days !== null
    ? t('pagesA.overview.kpi.mttr.tooltip', {
        p50: String(primaryMttr.median_days),
        p90: String(primaryMttr.p90_days),
        target: primaryMttr.sla_target_days
      })
    : t('pagesA.overview.kpi.mttr.tooltipEmpty');

  function downloadMetricsJson() {
    if (!data) return;
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    const suffix = data.service_id ? `-${data.service_id.slice(0, 8)}` : '';
    a.href = url;
    a.download = `devsecops-overview-${data.window}${suffix}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function drillBucket(bucket: string, severity?: string) {
    const params = new URLSearchParams({ age_bucket: bucket });
    if (severity === 'risk_accepted') {
      params.set('status', 'risk_accepted');
    } else {
      params.set('status', 'open');
      if (severity) params.set('severity', severity);
    }
    if (serviceId) params.set('service_id', serviceId);
    router.push(`/dashboard/findings?${params.toString()}`);
  }

  const ageChartRows = (data?.age_buckets ?? []).map((b) => ({ ...b, label: BUCKET_LABELS[b.bucket] ?? b.bucket }));

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div>
            <h1 className='text-2xl font-semibold tracking-tight'>{t('pagesA.overview.title')}</h1>
            <p className='text-muted-foreground text-sm'>
              {t('pagesA.overview.subtitle')}
            </p>
          </div>
          <div className='flex flex-wrap items-center gap-2'>
            <RealtimePageBadge status={rtStatus} />
            <div className='flex rounded-md border p-0.5'>
              {(['30d', '90d', '180d'] as WindowKey[]).map((w) => (
                <Button key={w} size='sm' variant={windowKey === w ? 'default' : 'ghost'} className='h-7 px-2.5 text-xs' onClick={() => setWindowKey(w)}>
                  {w}
                </Button>
              ))}
            </div>
            <select
              aria-label={t('pagesA.overview.filter.serviceAria')}
              value={serviceId}
              onChange={(e) => setServiceId(e.target.value)}
              className='bg-background h-8 rounded-md border px-2.5 text-xs'
            >
              <option value=''>{t('pagesA.overview.filter.allServices')}</option>
              {(data?.top_at_risk_services ?? []).map((s) => (
                <option key={s.service_id} value={s.service_id}>{s.service_name}</option>
              ))}
            </select>
            <EvidenceExportMenu windowKey={windowKey} serviceId={serviceId || undefined} />
            <Button size='sm' variant='outline' onClick={downloadMetricsJson} disabled={!data}>
              <IconDownload className='mr-1.5 h-4 w-4' />
              {t('flex.overview.downloadJson')}
            </Button>
            <Button size='sm' variant='outline' onClick={loadOverview} disabled={loading}>
              {loading ? t('pagesA.overview.actions.loading') : t('pagesA.overview.actions.refresh')}
            </Button>
          </div>
        </div>

        {/* Row 1: 4 Clickable KPI Cards */}
        <div data-tour='overview-kpi' className='grid gap-4 sm:grid-cols-2 lg:grid-cols-4'>
          <Card className='cursor-pointer transition hover:border-primary/50' onClick={() => router.push('/dashboard/findings?status=open&kev_only=true')}>
            <CardHeader className='pb-2'>
              <CardDescription className='flex items-center gap-1'><span>{t('pagesA.overview.kpi.exploited.title')}</span><InfoHint label={t('pagesA.overview.kpi.exploited.hintLabel')} text={t('pagesA.overview.kpi.exploited.hintText')} /></CardDescription>
              <CardTitle className='text-3xl tabular-nums'>{data ? data.summary.open_kev_count : '—'}</CardTitle>
            </CardHeader>
            <CardContent className='text-muted-foreground text-xs tabular-nums'>
              {data ? t('pagesA.overview.kpi.exploited.footer', { open: data.summary.open_total, accepted: data.summary.risk_accepted_active_count }) : t('pagesA.overview.kpi.exploited.cta')}
            </CardContent>
          </Card>

          <Card title={mttrTooltip}>
            <CardHeader className='pb-2'>
              <CardDescription className='flex items-center gap-1'><span>{t('pagesA.overview.kpi.mttr.title')}</span><InfoHint label={t('pagesA.overview.kpi.mttr.hintLabel')} text={t('pagesA.overview.kpi.mttr.hintText')} /></CardDescription>
              <div className='flex items-center gap-2'>
                <CardTitle className='text-3xl tabular-nums'>
                  {primaryMttr && primaryMttr.mean_days !== null ? `${primaryMttr.mean_days}d` : '—'}
                </CardTitle>
                {primaryMttr && primaryMttr.sla_met !== null && (
                  <Badge variant={primaryMttr.sla_met ? 'default' : 'destructive'}>
                    {primaryMttr.sla_met ? t('pagesA.overview.kpi.mttr.withinSla') : t('pagesA.overview.kpi.mttr.breached')}
                  </Badge>
                )}
              </div>
            </CardHeader>
            <CardContent className='text-muted-foreground text-xs tabular-nums'>
              {primaryMttr && primaryMttr.median_days !== null
                ? t('pagesA.overview.kpi.mttr.footer', { p50: primaryMttr.median_days, p90: String(primaryMttr.p90_days), target: primaryMttr.sla_target_days })
                : t('pagesA.overview.kpi.mttr.footerEmpty')}
            </CardContent>
          </Card>

          <Card className='cursor-pointer transition hover:border-primary/50' onClick={() => router.push('/dashboard/runs')}>
            <CardHeader className='pb-2'>
              <CardDescription>{t('pagesA.overview.kpi.gate.title')}</CardDescription>
              <div className='flex items-center gap-2'>
                <CardTitle className='text-3xl tabular-nums'>
                  {data?.policy_gate.pass_pct !== null && data?.policy_gate.pass_pct !== undefined ? `${data.policy_gate.pass_pct}%` : '—'}
                </CardTitle>
                {data?.policy_gate.pass_rate_delta_pct !== null && data?.policy_gate.pass_rate_delta_pct !== undefined && (
                  <Badge variant={data.policy_gate.pass_rate_delta_pct >= 0 ? 'secondary' : 'destructive'} className='tabular-nums'>
                    {data.policy_gate.pass_rate_delta_pct >= 0 ? '+' : ''}{data.policy_gate.pass_rate_delta_pct}%
                  </Badge>
                )}
              </div>
            </CardHeader>
            <CardContent className='text-muted-foreground text-xs tabular-nums'>
              {data ? t('pagesA.overview.kpi.gate.footer', { runs: data.policy_gate.total_runs, window: windowKey }) : t('pagesA.overview.kpi.gate.cta')}
            </CardContent>
          </Card>

          <Card className='cursor-pointer transition hover:border-primary/50' onClick={() => router.push('/dashboard/findings?status=open&sla_overdue=true')}>
            <CardHeader className='pb-2'>
              <CardDescription>{t('pagesA.overview.kpi.overdue.title')}</CardDescription>
              <CardTitle className='text-destructive text-3xl tabular-nums'>{data ? data.summary.sla_overdue_count : '—'}</CardTitle>
            </CardHeader>
            <CardContent className='text-muted-foreground text-xs tabular-nums'>
              {data ? t('pagesA.overview.kpi.overdue.footer', { count: data.summary.risk_accepted_expiring_soon_count }) : t('pagesA.overview.kpi.overdue.cta')}
            </CardContent>
          </Card>
        </div>

        {/* Row 2: Burn-down & Age Buckets (dynamically loaded to keep initial JS slim) */}
        <OverviewCharts
          burndown={data?.burndown ?? []}
          ageChartRows={ageChartRows}
          showRiskAccepted={showRiskAccepted}
          onToggleRiskAccepted={setShowRiskAccepted}
          onDrillBucket={drillBucket}
        />

        {/* Row 3: Top At-Risk Services & Recent Policy Gate Verdicts */}
        <div className='grid gap-4 lg:grid-cols-2'>
          <Card>
            <CardHeader>
              <CardTitle className='text-base'>{t('pagesA.overview.services.title')}</CardTitle>
              <CardDescription>{t('pagesA.overview.services.description')}</CardDescription>
            </CardHeader>
            <CardContent className='space-y-2 text-sm tabular-nums'>
              {(data?.top_at_risk_services ?? []).map((svc) => (
                <Link
                  key={svc.service_id}
                  href={`/dashboard/findings?service_id=${svc.service_id}&status=open`}
                  className='hover:bg-muted/50 flex items-center justify-between rounded-md border p-3 transition'
                >
                  <div>
                    <div className='font-medium'>{svc.service_name}</div>
                    <div className='text-muted-foreground text-xs'>{t('pagesA.overview.services.openFindings', { count: svc.open_count })}</div>
                  </div>
                  <div className='flex items-center gap-2'>
                    {svc.kev_count > 0 && <Badge variant='destructive'>{t('pagesA.overview.services.kevBadge', { count: svc.kev_count })}</Badge>}
                    <Badge variant='outline' className='font-mono'>{t('pagesA.overview.services.maxBadge', { score: svc.max_risk_score.toFixed(1) })}</Badge>
                  </div>
                </Link>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className='text-base'>{t('pagesA.overview.gateRuns.title')}</CardTitle>
              <CardDescription>{t('pagesA.overview.gateRuns.description')}</CardDescription>
            </CardHeader>
            <CardContent className='space-y-2 text-sm tabular-nums'>
              {(data?.recent_gate_runs ?? []).map((run) => (
                <Link
                  key={run.id}
                  href={`/dashboard/runs?run_id=${run.id}`}
                  className='hover:bg-muted/50 flex items-center justify-between rounded-md border p-3 transition'
                >
                  <div>
                    <div className='font-medium'>{run.service_name} <span className='text-muted-foreground font-mono text-xs'>({run.branch}@{run.git_sha})</span></div>
                    <div className='text-muted-foreground text-xs'>{run.started_at.slice(0, 16).replace('T', ' ')}</div>
                  </div>
                  <Badge variant={run.gate_decision === 'PASS' ? 'default' : run.gate_decision === 'WARN' ? 'secondary' : 'destructive'}>
                    {run.gate_decision}
                  </Badge>
                </Link>
              ))}
            </CardContent>
          </Card>
        </div>

        <GettingStartedChecklist />

        {!agentCardDismissed && (
          <ConnectCodingAgentCard
            dismissible
            onDismiss={handleDismissAgentCard}
            workspaceSlug={me?.active_workspace?.slug ?? null}
          />
        )}
      </div>
    </PageContainer>
  );
}
