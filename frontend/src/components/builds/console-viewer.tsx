'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import {
  IconAlertTriangle,
  IconArrowDown,
  IconCopy,
  IconDownload,
  IconSearch
} from '@tabler/icons-react';
import { toast } from 'sonner';
import { useI18n } from '@/components/i18n/locale-provider';
import { Button, buttonVariants } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { API_BASE } from '@/lib/auth-client';
import type { CIBuildLogChunk } from '@/components/builds/build-types';

interface ConsoleViewerProps {
  buildId: string;
  chunks: CIBuildLogChunk[];
  truncated: boolean;
  isRunning: boolean;
}

export function ConsoleViewer({ buildId, chunks, truncated, isRunning }: ConsoleViewerProps) {
  const { t } = useI18n();
  const [follow, setFollow] = useState(true);
  const [query, setQuery] = useState('');
  const scrollRef = useRef<HTMLPreElement | null>(null);

  const fullText = useMemo(() => chunks.map((c) => c.text).join(''), [chunks]);

  const visibleText = useMemo(() => {
    const trimmed = query.trim().toLowerCase();
    if (!trimmed) return fullText;
    return fullText
      .split('\n')
      .filter((line) => line.toLowerCase().includes(trimmed))
      .join('\n');
  }, [fullText, query]);

  useEffect(() => {
    const el = scrollRef.current;
    if (!follow || !el) return;
    el.scrollTop = el.scrollHeight;
  }, [chunks.length, follow]);

  function handleScroll() {
    const el = scrollRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    if (distanceFromBottom > 40 && follow) {
      setFollow(false);
    } else if (distanceFromBottom <= 16 && !follow && isRunning) {
      setFollow(true);
    }
  }

  function jumpToBottom() {
    if (!scrollRef.current) return;
    scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    setFollow(true);
  }

  async function handleCopy() {
    if (!visibleText) return;
    try {
      await navigator.clipboard.writeText(visibleText);
      toast.success(t('builds.console.copied'));
    } catch {
      toast.error(t('builds.loadError'));
    }
  }

  const downloadHref = `${API_BASE}/api/v1/ci/builds/${encodeURIComponent(buildId)}/log?download=1`;

  return (
    <div className='space-y-3'>
      <div className='flex flex-wrap items-center gap-2'>
        <div className='relative min-w-[200px] flex-1'>
          <IconSearch className='text-muted-foreground pointer-events-none absolute top-1/2 left-2.5 h-4 w-4 -translate-y-1/2' />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t('builds.console.search')}
            aria-label={t('builds.console.search')}
            className='h-9 pl-8 font-mono text-xs'
          />
        </div>
        <Button
          type='button'
          size='sm'
          variant={follow ? 'default' : 'outline'}
          onClick={() => {
            const next = !follow;
            setFollow(next);
            if (next) jumpToBottom();
          }}
        >
          {t('builds.console.follow')}
        </Button>
        <Button type='button' size='sm' variant='outline' onClick={jumpToBottom}>
          <IconArrowDown className='mr-1 h-3.5 w-3.5' />
          {t('builds.console.jumpBottom')}
        </Button>
        <Button type='button' size='sm' variant='outline' onClick={handleCopy} disabled={!visibleText}>
          <IconCopy className='mr-1 h-3.5 w-3.5' />
          {t('builds.console.copy')}
        </Button>
        <a
          href={downloadHref}
          download
          className={buttonVariants({ variant: 'outline', size: 'sm' })}
        >
          <IconDownload className='mr-1 h-3.5 w-3.5' />
          {t('builds.console.download')}
        </a>
      </div>

      {truncated && (
        <div
          role='status'
          className='flex items-center gap-2 rounded-lg border border-amber-500/35 bg-amber-500/10 px-3 py-2 text-xs text-amber-200'
        >
          <IconAlertTriangle className='h-4 w-4 shrink-0 text-amber-400' />
          <span>{t('builds.console.truncated')}</span>
        </div>
      )}

      <pre
        ref={scrollRef}
        role='tabpanel'
        tabIndex={0}
        onScroll={handleScroll}
        aria-label={t('builds.console.title')}
        className='max-h-[480px] min-h-[240px] overflow-auto rounded-lg border border-zinc-800 bg-zinc-950 p-4 font-mono text-xs leading-relaxed whitespace-pre-wrap text-zinc-100 focus-visible:ring-2 focus-visible:ring-sky-500 focus-visible:outline-none'
      >
        {visibleText || t('builds.console.empty')}
      </pre>
    </div>
  );
}
