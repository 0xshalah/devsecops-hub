'use client';

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from 'recharts';
import { EvidenceExportMenu } from '@/components/evidence-export-menu';
import PageContainer from '@/components/layout/page-container';
import { ConnectCodingAgentCard } from '@/components/mcp/connect-coding-agent-card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { type ScanRunRealtimePayload, useScanRunsRealtime } from '@/hooks/use-scan-runs-realtime';
import { apiFetch } from '@/lib/auth-client';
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

const BUCKET_LABELS: Record<string, string> = {
  '0_7d': '0-7d',
  '8_30d': '8-30d',
  '31_90d': '31-90d',
  '90_plus_d': '90+d'
};

export function DevSecOpsOverview() {
  const router = useRouter();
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
      setData((prev) => {
        if (!prev) return prev;
        const existing = prev.recent_gate_runs.find((r) => r.id === payload.id);
        const updatedRun = {
          id: payload.id,
          service_id: payload.service_id,
          service_name: existing?.service_name ?? payload.service_id.slice(0, 8),
          git_sha: payload.git_sha,
          branch: existing?.branch ?? 'main',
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

  const primaryMttr = data?.mttr.kev.mean_days !== null ? data?.mttr.kev : data?.mttr.critical;
  const mttrTooltip = primaryMttr && primaryMttr.mean_days !== null
    ? `Median (P50): ${primaryMttr.median_days}d | P90: ${primaryMttr.p90_days}d | Target: <=${primaryMttr.sla_target_days}d`
    : 'No resolved findings in selected window';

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
            <h1 className='text-2xl font-semibold tracking-tight'>Security Overview</h1>
            <p className='text-muted-foreground text-sm'>
              Real-time RBVM posture, honest MTTR, Policy Gate pass rate, and backlog velocity.
            </p>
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
              {rtStatus === 'live' ? 'Live' : 'Reconnecting'}
            </Badge>
            <div className='flex rounded-md border p-0.5'>
              {(['30d', '90d', '180d'] as WindowKey[]).map((w) => (
                <Button key={w} size='sm' variant={windowKey === w ? 'default' : 'ghost'} className='h-7 px-2.5 text-xs' onClick={() => setWindowKey(w)}>
                  {w}
                </Button>
              ))}
            </div>
            <select
              aria-label='Filter by service'
              value={serviceId}
              onChange={(e) => setServiceId(e.target.value)}
              className='bg-background h-8 rounded-md border px-2.5 text-xs'
            >
              <option value=''>All Services</option>
              {(data?.top_at_risk_services ?? []).map((s) => (
                <option key={s.service_id} value={s.service_id}>{s.service_name}</option>
              ))}
            </select>
            <EvidenceExportMenu windowKey={windowKey} serviceId={serviceId || undefined} />
            <Button size='sm' variant='outline' onClick={loadOverview} disabled={loading}>
              {loading ? 'Loading...' : 'Refresh Data'}
            </Button>
          </div>
        </div>

        {/* Row 1: 4 Clickable KPI Cards */}
        <div className='grid gap-4 sm:grid-cols-2 lg:grid-cols-4'>
          <Card className='cursor-pointer transition hover:border-primary/50' onClick={() => router.push('/dashboard/findings?status=open&kev_only=true')}>
            <CardHeader className='pb-2'>
              <CardDescription>Open KEV &amp; Active Backlog</CardDescription>
              <CardTitle className='text-3xl tabular-nums'>{data ? data.summary.open_kev_count : '—'}</CardTitle>
            </CardHeader>
            <CardContent className='text-muted-foreground text-xs tabular-nums'>
              {data ? `${data.summary.open_total} total open · ${data.summary.risk_accepted_active_count} risk accepted` : 'Click to inspect open KEV'}
            </CardContent>
          </Card>

          <Card title={mttrTooltip}>
            <CardHeader className='pb-2'>
              <CardDescription>MTTR vs SLA Target (KEV/Crit)</CardDescription>
              <div className='flex items-center gap-2'>
                <CardTitle className='text-3xl tabular-nums'>
                  {primaryMttr && primaryMttr.mean_days !== null ? `${primaryMttr.mean_days}d` : '—'}
                </CardTitle>
                {primaryMttr && primaryMttr.sla_met !== null && (
                  <Badge variant={primaryMttr.sla_met ? 'default' : 'destructive'}>
                    {primaryMttr.sla_met ? 'Within SLA' : 'Breached'}
                  </Badge>
                )}
              </div>
            </CardHeader>
            <CardContent className='text-muted-foreground text-xs tabular-nums'>
              {primaryMttr && primaryMttr.median_days !== null
                ? `P50 ${primaryMttr.median_days}d · P90 ${primaryMttr.p90_days}d (target <=${primaryMttr.sla_target_days}d)`
                : 'Excludes false positives & accepted risk'}
            </CardContent>
          </Card>

          <Card className='cursor-pointer transition hover:border-primary/50' onClick={() => router.push('/dashboard/runs')}>
            <CardHeader className='pb-2'>
              <CardDescription>Policy Gate Pass Rate</CardDescription>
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
              {data ? `${data.policy_gate.total_runs} runs in ${windowKey} window` : 'Click to inspect scan runs'}
            </CardContent>
          </Card>

          <Card className='cursor-pointer transition hover:border-primary/50' onClick={() => router.push('/dashboard/findings?status=open&sla_overdue=true')}>
            <CardHeader className='pb-2'>
              <CardDescription>SLA Overdue Backlog</CardDescription>
              <CardTitle className='text-destructive text-3xl tabular-nums'>{data ? data.summary.sla_overdue_count : '—'}</CardTitle>
            </CardHeader>
            <CardContent className='text-muted-foreground text-xs tabular-nums'>
              {data ? `${data.summary.risk_accepted_expiring_soon_count} risk acceptances expiring <=7d` : 'Click to triage overdue'}
            </CardContent>
          </Card>
        </div>

        {/* Row 2: Burn-down & Age Buckets */}
        <div className='grid gap-4 lg:grid-cols-2'>
          <Card>
            <CardHeader>
              <CardTitle className='text-base'>Vulnerability Burn-down (Weekly)</CardTitle>
              <CardDescription>New vs resolved findings alongside net open backlog.</CardDescription>
            </CardHeader>
            <CardContent className='h-72'>
              <ResponsiveContainer width='100%' height='100%'>
                <ComposedChart data={data?.burndown ?? []}>
                  <CartesianGrid strokeDasharray='3 3' opacity={0.2} />
                  <XAxis dataKey='week_start' tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey='new_findings' name='New' fill='#ef4444' radius={[3, 3, 0, 0]} />
                  <Bar dataKey='resolved_findings' name='Resolved' fill='#22c55e' radius={[3, 3, 0, 0]} />
                  <Line type='monotone' dataKey='net_open_backlog' name='Open Backlog' stroke='#3b82f6' strokeWidth={2} />
                </ComposedChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className='flex flex-row items-start justify-between gap-2'>
              <div>
                <CardTitle className='text-base'>Open Backlog Age Buckets</CardTitle>
                <CardDescription>Click any bar segment to drill down into Findings.</CardDescription>
              </div>
              <div className='flex items-center gap-2'>
                <Switch id='toggle-ra' checked={showRiskAccepted} onCheckedChange={setShowRiskAccepted} />
                <Label htmlFor='toggle-ra' className='text-xs'>Risk Accepted</Label>
              </div>
            </CardHeader>
            <CardContent className='h-72'>
              <ResponsiveContainer width='100%' height='100%'>
                <BarChart data={ageChartRows}>
                  <CartesianGrid strokeDasharray='3 3' opacity={0.2} />
                  <XAxis dataKey='label' tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey='critical' stackId='a' name='Critical' fill='#dc2626' className='cursor-pointer' onClick={(e) => { const b = (e?.payload as { bucket?: string } | undefined)?.bucket; if (b) drillBucket(String(b), 'critical'); }} />
                  <Bar dataKey='high' stackId='a' name='High' fill='#f97316' className='cursor-pointer' onClick={(e) => { const b = (e?.payload as { bucket?: string } | undefined)?.bucket; if (b) drillBucket(String(b), 'high'); }} />
                  <Bar dataKey='medium' stackId='a' name='Medium' fill='#eab308' className='cursor-pointer' onClick={(e) => { const b = (e?.payload as { bucket?: string } | undefined)?.bucket; if (b) drillBucket(String(b), 'medium'); }} />
                  <Bar dataKey='low' stackId='a' name='Low' fill='#64748b' className='cursor-pointer' onClick={(e) => { const b = (e?.payload as { bucket?: string } | undefined)?.bucket; if (b) drillBucket(String(b), 'low'); }} />
                  {showRiskAccepted && (
                    <Bar dataKey='risk_accepted' stackId='a' name='Risk Accepted' fill='#8b5cf6' className='cursor-pointer' onClick={(e) => { const b = (e?.payload as { bucket?: string } | undefined)?.bucket; if (b) drillBucket(String(b), 'risk_accepted'); }} />
                  )}
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
        </div>

        {/* Row 3: Top At-Risk Services & Recent Policy Gate Verdicts */}
        <div className='grid gap-4 lg:grid-cols-2'>
          <Card>
            <CardHeader>
              <CardTitle className='text-base'>Top At-Risk Services</CardTitle>
              <CardDescription>Ranked by active KEV count and peak RBVM risk score.</CardDescription>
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
                    <div className='text-muted-foreground text-xs'>{svc.open_count} open findings</div>
                  </div>
                  <div className='flex items-center gap-2'>
                    {svc.kev_count > 0 && <Badge variant='destructive'>{svc.kev_count} KEV</Badge>}
                    <Badge variant='outline' className='font-mono'>Max {svc.max_risk_score.toFixed(1)}</Badge>
                  </div>
                </Link>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className='text-base'>Recent Policy Gate Verdicts</CardTitle>
              <CardDescription>Latest CI pipeline evaluations across tracked services.</CardDescription>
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
