'use client';

import { useState, useSyncExternalStore } from 'react';
import Link from 'next/link';
import { IconCheck, IconCopy, IconExternalLink, IconTerminal2, IconX } from '@tabler/icons-react';
import { Button } from '@/components/ui/button';
import {
  buildMasterPrompt,
  buildMcpHttpConfig,
  buildMcpStdioConfig
} from '@/lib/docs-content';
import { cn } from '@/lib/utils';
import { useOptionalI18n } from '@/components/i18n/locale-provider';

const CODING_CLIENTS = [
  'Claude Code',
  'Cursor',
  'Codex',
  'Windsurf',
  'Cline',
  'OpenCode'
] as const;

type CardTab = 'prompt' | 'http' | 'stdio';

const emptySubscribe = () => () => {};
function useClientOrigin(fallbackOrigin: string): string {
  return useSyncExternalStore(
    emptySubscribe,
    () => (typeof window !== 'undefined' ? window.location.origin : fallbackOrigin),
    () => fallbackOrigin
  );
}

export interface ConnectCodingAgentCardProps {
  origin?: string;
  workspaceSlug?: string | null;
  tokenPrefix?: string | null;
  oneTimeToken?: string | null;
  dismissible?: boolean;
  onDismiss?: () => void;
  variant?: 'dashboard' | 'obsidian';
  className?: string;
}

export function ConnectCodingAgentCard({
  origin: originProp,
  workspaceSlug,
  tokenPrefix,
  oneTimeToken = null,
  dismissible = false,
  onDismiss,
  variant = 'dashboard',
  className
}: ConnectCodingAgentCardProps) {
  const { t } = useOptionalI18n();
  const detectedOrigin = useClientOrigin(originProp || 'https://devsecops-hub-beta.vercel.app');
  const activeOrigin = originProp || detectedOrigin;
  const [tab, setTab] = useState<CardTab>('prompt');
  const [copied, setCopied] = useState(false);

  const promptText = buildMasterPrompt({
    origin: activeOrigin,
    workspaceSlug,
    token: oneTimeToken
  });
  const httpJson = buildMcpHttpConfig({
    origin: activeOrigin,
    token: oneTimeToken
  });
  const stdioJson = buildMcpStdioConfig({
    origin: activeOrigin,
    token: oneTimeToken
  });

  const activeContent = tab === 'prompt' ? promptText : tab === 'http' ? httpJson : stdioJson;
  const copyLabel = tab === 'prompt' ? t('mcpCard.copyPrompt') : t('mcpCard.copyMcp');

  function handleCopy() {
    void navigator.clipboard.writeText(activeContent);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  const isObsidian = variant === 'obsidian';

  return (
    <section
      aria-label={t('mcpCard.aria')}
      className={cn(
        'relative overflow-hidden rounded-2xl border shadow-sm',
        isObsidian
          ? 'border-white/[0.09] bg-[#0B0E14]/90 text-zinc-100 backdrop-blur-xl'
          : 'bg-card text-card-foreground border-border',
        className
      )}
    >
      {/* Top Hairline Accent */}
      <div
        aria-hidden='true'
        className='pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-amber-300/45 to-transparent'
      />

      {/* Header */}
      <div
        className={cn(
          'flex flex-wrap items-start justify-between gap-3 border-b px-5 py-4',
          isObsidian ? 'border-white/[0.07]' : 'border-border/80'
        )}
      >
        <div className='flex items-start gap-3'>
          <span
            className={cn(
              'mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border',
              isObsidian
                ? 'border-amber-300/30 bg-amber-300/10 text-amber-200'
                : 'border-amber-500/30 bg-amber-500/10 text-amber-600 dark:text-amber-300'
            )}
          >
            <IconTerminal2 className='h-4 w-4' />
          </span>
          <div className='space-y-1.5'>
            <div className='flex flex-wrap items-center gap-2'>
              <h3 className='text-sm font-semibold tracking-tight sm:text-base'>
                {t('mcpCard.title')}
              </h3>
              {tokenPrefix && (
                <span
                  className={cn(
                    'rounded border px-1.5 py-0.5 font-mono text-[11px]',
                    isObsidian
                      ? 'border-white/10 bg-white/[0.04] text-zinc-300'
                      : 'border-border bg-muted text-muted-foreground'
                  )}
                >
                  {tokenPrefix}
                  {'\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022'}
                </span>
              )}
            </div>
            <div className='flex flex-wrap items-center gap-1.5'>
              {CODING_CLIENTS.map((client) => (
                <span
                  key={client}
                  className={cn(
                    'rounded-md border px-2 py-0.5 font-mono text-[10px] tracking-wide',
                    isObsidian
                      ? 'border-white/[0.08] bg-white/[0.03] text-zinc-300'
                      : 'border-border/80 bg-muted/60 text-muted-foreground'
                  )}
                >
                  {client}
                </span>
              ))}
            </div>
          </div>
        </div>

        <div className='flex items-center gap-2'>
          <Link
            href='/skill.md'
            target='_blank'
            rel='noopener noreferrer'
            className={cn(
              'inline-flex items-center gap-1 rounded-md border px-2.5 py-1 font-mono text-[11px] transition-colors',
              isObsidian
                ? 'border-white/[0.09] bg-white/[0.03] text-zinc-300 hover:border-amber-300/40 hover:text-amber-200'
                : 'border-border bg-muted/40 text-muted-foreground hover:text-foreground'
            )}
          >
            <span>/skill.md</span>
            <IconExternalLink className='h-3 w-3' />
          </Link>
          {dismissible && onDismiss && (
            <Button
              type='button'
              variant='ghost'
              size='icon'
              aria-label={t('mcpCard.dismiss')}
              onClick={onDismiss}
              className='h-7 w-7'
            >
              <IconX className='h-4 w-4' />
            </Button>
          )}
        </div>
      </div>

      {/* Compact Mode Tabs */}
      <div
        className={cn(
          'flex flex-wrap items-center gap-1 border-b px-5 py-2',
          isObsidian ? 'border-white/[0.06] bg-white/[0.015]' : 'border-border/60 bg-muted/25'
        )}
        role='tablist'
        aria-label={t('mcpCard.formatAria')}
      >
        {([
          { id: 'prompt', label: t('mcpCard.tab.prompt') },
          { id: 'http', label: t('mcpCard.tab.http') },
          { id: 'stdio', label: t('mcpCard.tab.stdio') }
        ] as const).map((item) => {
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              type='button'
              role='tab'
              aria-selected={active}
              onClick={() => {
                setTab(item.id);
                setCopied(false);
              }}
              className={cn(
                'cursor-pointer rounded-md px-2.5 py-1 font-mono text-xs transition-colors',
                active
                  ? isObsidian
                    ? 'bg-amber-300/15 text-amber-200 ring-1 ring-amber-300/30'
                    : 'bg-background text-foreground shadow-xs ring-1 ring-border'
                  : isObsidian
                    ? 'text-zinc-400 hover:text-zinc-200'
                    : 'text-muted-foreground hover:text-foreground'
              )}
            >
              {item.label}
            </button>
          );
        })}
      </div>

      {/* Terminal Preview Body */}
      <div className='p-5'>
        <pre
          className={cn(
            'max-h-64 overflow-x-auto rounded-xl border p-4 font-mono text-xs leading-relaxed whitespace-pre-wrap',
            isObsidian
              ? 'border-white/[0.07] bg-black/55 text-zinc-200'
              : 'border-border/80 bg-zinc-950 text-zinc-100'
          )}
        >
          {activeContent}
        </pre>
      </div>

      {/* Footer */}
      <div
        className={cn(
          'flex flex-wrap items-center justify-between gap-3 border-t px-5 py-3',
          isObsidian ? 'border-white/[0.07] bg-black/30' : 'border-border/70 bg-muted/20'
        )}
      >
        <span
          className={cn(
            'text-xs',
            isObsidian ? 'text-zinc-400' : 'text-muted-foreground'
          )}
        >
          {t('mcpCard.hint')}
        </span>
        <Button
          type='button'
          size='sm'
          variant={isObsidian ? 'secondary' : 'default'}
          onClick={handleCopy}
          className={cn(
            'h-8 gap-1.5 text-xs',
            isObsidian &&
              'border border-amber-300/35 bg-amber-300/15 text-amber-100 hover:bg-amber-300/25'
          )}
        >
          {copied ? (
            <>
              <IconCheck className='h-3.5 w-3.5 text-emerald-400' />
              <span>{t('mcpCard.copied')}</span>
            </>
          ) : (
            <>
              <IconCopy className='h-3.5 w-3.5' />
              <span>{copyLabel}</span>
            </>
          )}
        </Button>
      </div>
    </section>
  );
}
