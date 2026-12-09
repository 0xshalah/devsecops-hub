'use client';

import {
  IconAlertTriangle,
  IconCheck,
  IconCircleDashed,
  IconLoader2,
  IconPlayerSkipForward,
  IconX
} from '@tabler/icons-react';
import { useI18n } from '@/components/i18n/locale-provider';
import {
  BuildStatusBadge,
  type CIBuildStage,
  formatDurationMs
} from '@/components/builds/build-types';
import { cn } from '@/lib/utils';

interface StageTimelineProps {
  stages: CIBuildStage[];
  wfapiAvailable?: boolean | null;
  buildStatus: string;
}

function StageIcon({ status }: { status: string }) {
  const norm = status.toLowerCase();
  if (norm === 'success') return <IconCheck className='h-4 w-4 text-emerald-400' />;
  if (norm === 'failure') return <IconX className='h-4 w-4 text-rose-400' />;
  if (norm === 'running') return <IconLoader2 className='h-4 w-4 animate-spin text-sky-400' />;
  if (norm === 'skipped') return <IconPlayerSkipForward className='h-4 w-4 text-zinc-400' />;
  if (norm === 'unstable' || norm === 'aborted') {
    return <IconAlertTriangle className='h-4 w-4 text-amber-400' />;
  }
  return <IconCircleDashed className='h-4 w-4 text-zinc-500' />;
}

export function StageTimeline({ stages, wfapiAvailable, buildStatus }: StageTimelineProps) {
  const { t } = useI18n();

  if (wfapiAvailable === false) {
    return (
      <div
        role='status'
        className='flex items-start gap-2.5 rounded-lg border border-amber-500/35 bg-amber-500/10 p-3.5 text-sm text-amber-200'
      >
        <IconAlertTriangle className='mt-0.5 h-4 w-4 shrink-0 text-amber-400' />
        <span>{t('builds.stages.unavailable')}</span>
      </div>
    );
  }

  if (!stages || stages.length === 0) {
    return (
      <p className='text-muted-foreground text-sm'>
        {buildStatus === 'queued' || buildStatus === 'running'
          ? t('builds.stages.waiting')
          : t('builds.stages.unavailable')}
      </p>
    );
  }

  return (
    <ol className='space-y-2' aria-label={t('builds.stages.title')}>
      {stages.map((stage) => {
        const isCurrent = stage.status.toLowerCase() === 'running';
        const isSkipped = stage.status.toLowerCase() === 'skipped';
        const isNested = Boolean(stage.parent_name);
        return (
          <li
            key={`${stage.id}-${stage.order}`}
            className={cn(
              'rounded-lg border px-3.5 py-2.5 transition-colors',
              isNested && 'ml-6 border-dashed',
              isCurrent
                ? 'border-sky-500/50 bg-sky-500/10'
                : isSkipped
                  ? 'border-border/50 bg-muted/20 opacity-75'
                  : 'border-border bg-card/60'
            )}
          >
            <div className='flex flex-wrap items-center justify-between gap-2'>
              <div className='flex min-w-0 items-center gap-2.5'>
                <StageIcon status={stage.status} />
                <div className='min-w-0'>
                  <p className='truncate text-sm font-medium'>
                    {stage.parent_name ? `${stage.parent_name} / ${stage.name}` : stage.name}
                  </p>
                </div>
              </div>
              <div className='flex items-center gap-2.5'>
                <span className='text-muted-foreground font-mono text-xs'>
                  {formatDurationMs(stage.duration_ms)}
                </span>
                <BuildStatusBadge status={stage.status} />
              </div>
            </div>
            {stage.error_message && (
              <p className='mt-2 rounded border border-rose-500/30 bg-rose-500/10 px-2.5 py-1.5 font-mono text-xs text-rose-200'>
                {stage.error_message}
              </p>
            )}
          </li>
        );
      })}
    </ol>
  );
}
