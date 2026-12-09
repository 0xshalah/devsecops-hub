'use client';

import { useEffect, useState } from 'react';
import { useI18n } from '@/components/i18n/locale-provider';
import { useRealtime } from './realtime-provider';

function formatAgo(lastEventAt: number | null, nowMs: number): string {
  if (!lastEventAt) return '';
  const diffSec = Math.max(0, Math.floor((nowMs - lastEventAt) / 1000));
  if (diffSec < 60) return `${diffSec}s`;
  const mins = Math.floor(diffSec / 60);
  return `${mins}m`;
}

export function ConnectionStatusChip() {
  const { t } = useI18n();
  const { transport, lastEventAt, nextRetryInSec, reconnect } = useRealtime();
  const [nowMs, setNowMs] = useState<number>(() => Date.now());

  useEffect(() => {
    const timer = setInterval(() => setNowMs(Date.now()), 5000);
    return () => clearInterval(timer);
  }, []);

  const ago = formatAgo(lastEventAt, nowMs);

  let dotClass = 'bg-muted-foreground/60';
  let pillClass = 'border-border/70 bg-muted/40 text-muted-foreground';
  let label = t('realtime.connecting');

  if (transport === 'live') {
    dotClass = 'bg-emerald-500 animate-pulse';
    pillClass = 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300';
    label = ago ? t('realtime.liveUpdated', { ago }) : t('realtime.live');
  } else if (transport === 'polling') {
    dotClass = 'bg-amber-500';
    pillClass = 'border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300';
    label = t('realtime.pollingInterval');
  } else if (transport === 'offline') {
    dotClass = 'border border-red-500 bg-transparent';
    pillClass = 'border-red-500/30 bg-red-500/10 text-red-700 dark:text-red-300';
    label = nextRetryInSec
      ? t('realtime.offlineRetry', { seconds: String(nextRetryInSec) })
      : t('realtime.offline');
  } else if (transport === 'paused') {
    dotClass = 'bg-zinc-400';
    pillClass = 'border-border/70 bg-muted/40 text-muted-foreground';
    label = t('realtime.paused');
  }

  return (
    <button
      type='button'
      onClick={reconnect}
      aria-live='polite'
      aria-label={t('realtime.statusAria', { status: label })}
      title={t('realtime.reconnectHint')}
      data-realtime-transport={transport}
      className={`focus-visible:ring-ring inline-flex h-7 min-w-[108px] shrink-0 items-center justify-center gap-1.5 rounded-full border px-2.5 text-xs font-medium whitespace-nowrap transition-colors focus-visible:ring-2 focus-visible:outline-none ${pillClass}`}
    >
      <span className={`inline-block h-2 w-2 shrink-0 rounded-full ${dotClass}`} aria-hidden='true' />
      <span>{label}</span>
    </button>
  );
}

export function RealtimePageBadge({
  status
}: {
  status: 'live' | 'polling' | 'reconnecting' | 'offline' | 'paused' | 'disconnected';
}) {
  const { t } = useI18n();
  let cls = 'border-border/70 bg-muted/40 text-muted-foreground';
  let dot = 'bg-muted-foreground/60';
  let text = t('realtime.connecting');

  if (status === 'live') {
    cls = 'border-emerald-500/40 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400';
    dot = 'bg-emerald-500';
    text = t('realtime.live');
  } else if (status === 'polling') {
    cls = 'border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-400';
    dot = 'bg-amber-500';
    text = t('realtime.polling');
  } else if (status === 'offline' || status === 'disconnected') {
    cls = 'border-red-500/40 bg-red-500/10 text-red-600 dark:text-red-400';
    dot = 'border border-red-500 bg-transparent';
    text = t('realtime.offline');
  } else if (status === 'paused') {
    cls = 'border-border/70 bg-muted/40 text-muted-foreground';
    dot = 'bg-zinc-400';
    text = t('realtime.paused');
  }

  return (
    <span
      aria-live='polite'
      data-realtime-page-status={status}
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${cls}`}
    >
      <span className={`mr-1.5 inline-block size-2 rounded-full ${dot}`} aria-hidden='true' />
      {text}
    </span>
  );
}
