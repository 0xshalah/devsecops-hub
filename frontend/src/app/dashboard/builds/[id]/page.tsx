'use client';

import { use, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import {
  IconAlertTriangle,
  IconArrowLeft,
  IconDownload,
  IconPlayerStop
} from '@tabler/icons-react';
import { AccessRestricted } from '@/components/access-restricted';
import {
  BuildStatusBadge,
  formatBytes,
  formatDurationMs,
  isTerminalBuildStatus
} from '@/components/builds/build-types';
import { ConsoleViewer } from '@/components/builds/console-viewer';
import { StageTimeline } from '@/components/builds/stage-timeline';
import { StopBuildDialog } from '@/components/builds/stop-build-dialog';
import { useBuildStream } from '@/components/builds/use-build-stream';
import { useI18n } from '@/components/i18n/locale-provider';
import PageContainer from '@/components/layout/page-container';
import { Badge } from '@/components/ui/badge';
import { Button, buttonVariants } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow
} from '@/components/ui/table';
import { API_BASE } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

export default function CIBuildDetailPage({
  params
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const { t } = useI18n();
  const { can, loading: permLoading } = usePermissions();
  const canRead = can('scans:read') || can('connectors:read');
  const canOperate = can('connectors:operate');
  const canTrigger = can('scans:trigger');

  const { build, chunks, streamMode, loading, error, reload } = useBuildStream(id);
  const [stopOpen, setStopOpen] = useState(false);
  const [nowMs, setNowMs] = useState(() => Date.now());

  const terminal = isTerminalBuildStatus(build?.status);

  useEffect(() => {
    if (!build || terminal) return;
    const timer = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [build, terminal]);

  const elapsedMs = useMemo(() => {
    if (!build) return null;
    if (terminal && build.duration_ms != null) return build.duration_ms;
    const anchor = build.started_at || build.created_at;
    if (!anchor) return build.duration_ms ?? null;
    return Math.max(0, nowMs - new Date(anchor).getTime());
  }, [build, terminal, nowMs]);

  const progressPct = useMemo(() => {
    if (!build || terminal) return build?.status === 'success' ? 100 : null;
    if (!build.estimated_duration_ms || build.estimated_duration_ms <= 0 || elapsedMs == null) {
      return null;
    }
    return Math.min(99, Math.round((elapsedMs / build.estimated_duration_ms) * 100));
  }, [build, terminal, elapsedMs]);

  const isStale = useMemo(() => {
    if (!build || terminal || !build.last_polled_at) return false;
    return nowMs - new Date(build.last_polled_at).getTime() > 45_000;
  }, [build, terminal, nowMs]);

  if (!permLoading && !canRead) {
    return (
      <PageContainer>
        <AccessRestricted />
      </PageContainer>
    );
  }

  if (loading) {
    return (
      <PageContainer>
        <p className='text-muted-foreground py-12 text-center text-sm'>{t('builds.loading')}</p>
      </PageContainer>
    );
  }

  if (error === 'not_found' || !build) {
    return (
      <PageContainer>
        <div className='space-y-4 py-12 text-center'>
          <p className='text-sm text-rose-300'>{t('builds.notFound')}</p>
          <Link href='/dashboard/builds' className={buttonVariants({ variant: 'outline' })}>
            <IconArrowLeft className='mr-1.5 h-4 w-4' />
            {t('builds.backToList')}
          </Link>
        </div>
      </PageContainer>
    );
  }

  const canStopThisBuild =
    !terminal && (canOperate || (canTrigger && Boolean(build.service_id)));

  const streamLabelKey =
    streamMode === 'live'
      ? 'builds.stream.live'
      : streamMode === 'polling'
        ? 'builds.stream.polling'
        : streamMode === 'done'
          ? 'builds.stream.done'
          : 'builds.stream.reconnecting';

  return (
    <PageContainer>
      <div className='space-y-6'>
        <div className='flex flex-wrap items-start justify-between gap-4'>
          <div className='space-y-1.5'>
            <Link
              href='/dashboard/builds'
              className='text-muted-foreground hover:text-foreground inline-flex items-center text-xs'
            >
              <IconArrowLeft className='mr-1 h-3.5 w-3.5' />
              {t('builds.backToList')}
            </Link>
            <div className='flex flex-wrap items-center gap-3'>
              <h1 className='font-mono text-2xl font-semibold tracking-tight'>
                {build.build_number != null ? `#${build.build_number}` : `Q-${build.queue_id ?? build.id.slice(0, 6)}`}{' '}
                <span className='font-sans'>{build.job_name}</span>
              </h1>
              <div aria-live='polite' className='flex items-center gap-2'>
                <BuildStatusBadge status={build.status} />
                <Badge variant='secondary' className='font-mono text-[11px]'>
                  {t(streamLabelKey)}
                </Badge>
              </div>
            </div>
            <p className='text-muted-foreground font-mono text-xs'>
              {[
                build.service_name,
                build.branch,
                build.commit_sha ? build.commit_sha.slice(0, 7) : null,
                elapsedMs != null ? `${formatDurationMs(elapsedMs)} ${t('builds.elapsed')}` : null,
                progressPct != null ? `${progressPct}%` : null
              ]
                .filter(Boolean)
                .join(' · ')}
            </p>
          </div>

          <Button
            type='button'
            variant='destructive'
            disabled={!canStopThisBuild}
            onClick={() => setStopOpen(true)}
          >
            <IconPlayerStop className='mr-1.5 h-4 w-4' />
            {t('builds.stop.button')}
          </Button>
        </div>

        {progressPct != null && !terminal && (
          <div className='bg-muted h-2 w-full overflow-hidden rounded-full'>
            <div
              className='h-full bg-sky-500 transition-all duration-500'
              style={{ width: `${progressPct}%` }}
            />
          </div>
        )}

        {isStale && (
          <div
            role='alert'
            className='flex items-center gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3.5 py-2.5 text-sm text-amber-200'
          >
            <IconAlertTriangle className='h-4 w-4 shrink-0 text-amber-400' />
            <span>{t('builds.staleWarning')}</span>
          </div>
        )}

        {/* 1. Summary */}
        <Card>
          <CardHeader className='pb-3'>
            <CardTitle className='text-base'>{t('builds.summary.title')}</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className='grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4'>
              <div>
                <dt className='text-muted-foreground text-xs'>{t('builds.col.service')}</dt>
                <dd className='font-medium'>{build.service_name || '-'}</dd>
              </div>
              <div>
                <dt className='text-muted-foreground text-xs'>{t('builds.col.triggeredBy')}</dt>
                <dd className='font-mono text-xs'>{build.triggered_by_email || '-'}</dd>
              </div>
              <div>
                <dt className='text-muted-foreground text-xs'>{t('builds.summary.queueWait')}</dt>
                <dd className='font-mono text-xs'>{formatDurationMs(build.queue_duration_ms)}</dd>
              </div>
              <div>
                <dt className='text-muted-foreground text-xs'>{t('builds.summary.duration')}</dt>
                <dd className='font-mono text-xs'>
                  {formatDurationMs(terminal ? build.duration_ms : elapsedMs)}
                </dd>
              </div>
              <div>
                <dt className='text-muted-foreground text-xs'>{t('builds.summary.estimated')}</dt>
                <dd className='font-mono text-xs'>{formatDurationMs(build.estimated_duration_ms)}</dd>
              </div>
              <div>
                <dt className='text-muted-foreground text-xs'>{t('builds.summary.startedAt')}</dt>
                <dd className='text-xs'>
                  {build.started_at ? new Date(build.started_at).toLocaleString() : '-'}
                </dd>
              </div>
              <div>
                <dt className='text-muted-foreground text-xs'>{t('builds.summary.queueReason')}</dt>
                <dd className='text-xs'>{build.queue_reason || '-'}</dd>
              </div>
              <div>
                <dt className='text-muted-foreground text-xs'>{t('builds.summary.error')}</dt>
                <dd className='text-xs text-rose-300'>{build.last_error_sanitized || '-'}</dd>
              </div>
            </dl>
          </CardContent>
        </Card>

        {/* 2. Stages */}
        <Card>
          <CardHeader className='pb-3'>
            <CardTitle className='text-base'>{t('builds.stages.title')}</CardTitle>
          </CardHeader>
          <CardContent>
            <StageTimeline
              stages={build.stages ?? []}
              wfapiAvailable={build.wfapi_available}
              buildStatus={build.status}
            />
          </CardContent>
        </Card>

        {/* 3. Console */}
        <Card>
          <CardHeader className='pb-3'>
            <CardTitle className='text-base'>{t('builds.console.title')}</CardTitle>
          </CardHeader>
          <CardContent>
            <ConsoleViewer
              buildId={build.id}
              chunks={chunks}
              truncated={build.log_truncated}
              isRunning={!terminal}
            />
          </CardContent>
        </Card>

        {/* 4. Artifacts */}
        <Card>
          <CardHeader className='pb-3'>
            <CardTitle className='text-base'>
              {t('builds.artifacts.title')} ({build.artifacts?.length ?? 0})
            </CardTitle>
          </CardHeader>
          <CardContent>
            {!build.artifacts || build.artifacts.length === 0 ? (
              <p className='text-muted-foreground text-sm'>{t('builds.artifacts.empty')}</p>
            ) : (
              <div className='overflow-x-auto'>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>{t('builds.artifacts.name')}</TableHead>
                      <TableHead>{t('builds.artifacts.path')}</TableHead>
                      <TableHead>{t('builds.artifacts.size')}</TableHead>
                      <TableHead className='text-right'>{t('builds.artifacts.download')}</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {build.artifacts.map((art) => (
                      <TableRow key={art.id}>
                        <TableCell className='font-mono text-xs font-medium'>{art.file_name}</TableCell>
                        <TableCell className='text-muted-foreground font-mono text-xs'>
                          {art.relative_path}
                        </TableCell>
                        <TableCell className='font-mono text-xs'>
                          {formatBytes(art.size_bytes)}
                        </TableCell>
                        <TableCell className='text-right'>
                          <a
                            href={`${API_BASE}/api/v1/ci/builds/${encodeURIComponent(build.id)}/artifacts/${encodeURIComponent(art.id)}`}
                            download={art.file_name}
                            className={buttonVariants({ variant: 'outline', size: 'sm' })}
                          >
                            <IconDownload className='mr-1 h-3.5 w-3.5' />
                            {t('builds.artifacts.download')}
                          </a>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>

        {/* 5. Linked Scan Runs & 6. Audit Trail */}
        <div className='grid gap-6 lg:grid-cols-2'>
          <Card>
            <CardHeader className='pb-3'>
              <CardTitle className='text-base'>{t('builds.scanRuns.title')}</CardTitle>
            </CardHeader>
            <CardContent>
              {!build.linked_scan_runs || build.linked_scan_runs.length === 0 ? (
                <p className='text-muted-foreground text-sm'>{t('builds.scanRuns.empty')}</p>
              ) : (
                <ul className='space-y-2'>
                  {build.linked_scan_runs.map((run) => (
                    <li
                      key={run.id}
                      className='flex items-center justify-between rounded-lg border px-3 py-2 text-xs'
                    >
                      <div className='font-mono'>
                        <span className='font-semibold'>{run.scanner_name}</span> · #{run.external_run_id} ·{' '}
                        {run.findings_count} findings
                      </div>
                      <Link
                        href='/dashboard/scan-runs'
                        className='text-sky-400 underline-offset-4 hover:underline'
                      >
                        {t('builds.scanRuns.open')}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className='pb-3'>
              <CardTitle className='text-base'>{t('builds.audit.title')}</CardTitle>
            </CardHeader>
            <CardContent>
              {!build.audit_events || build.audit_events.length === 0 ? (
                <p className='text-muted-foreground text-sm'>{t('builds.audit.empty')}</p>
              ) : (
                <ul className='space-y-2 text-xs'>
                  {build.audit_events.map((evt) => (
                    <li key={evt.id} className='flex items-center justify-between rounded-lg border px-3 py-2'>
                      <div>
                        <span className='font-mono font-semibold'>{evt.action}</span>
                        {evt.actor_email ? ` · ${evt.actor_email}` : ''}
                      </div>
                      <span className='text-muted-foreground'>
                        {evt.created_at ? new Date(evt.created_at).toLocaleString() : '-'}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      <StopBuildDialog
        open={stopOpen}
        onOpenChange={setStopOpen}
        buildId={build.id}
        buildStatus={build.status}
        onStopped={() => void reload()}
      />
    </PageContainer>
  );
}
