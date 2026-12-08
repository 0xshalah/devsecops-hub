'use client';

import { useRef, useState } from 'react';
import Link from 'next/link';
import {
  IconArrowLeft,
  IconArrowRight,
  IconBook,
  IconCheck,
  IconCopy,
  IconExternalLink,
  IconHash,
  IconMenu2,
  IconShieldLock,
  IconTerminal2
} from '@tabler/icons-react';
import { useI18n } from '@/components/i18n/locale-provider';
import { LocaleToggle } from '@/components/i18n/locale-toggle';
import { ConnectCodingAgentCard } from '@/components/mcp/connect-coding-agent-card';
import { DocsMarkdownBlocks } from '@/components/docs/docs-markdown';
import { DocsMobileDrawer } from '@/components/docs/docs-mobile-drawer';
import { DocsSearch } from '@/components/docs/docs-search';
import { DocsToc } from '@/components/docs/docs-toc';
import {
  buildDocPageMarkdown,
  getDocsPages,
  groupDocsPages,
  type DocGroup,
  type DocPageData,
  type DocStatus
} from '@/lib/docs-content';
import type { DictKey } from '@/lib/i18n/config';
import { cn } from '@/lib/utils';

const GROUP_KEYS: Record<DocGroup, DictKey> = {
  core: 'docs.nav.group.core',
  platform: 'docs.nav.group.platform',
  operations: 'docs.nav.group.operations',
  capstone: 'docs.nav.group.capstone'
};

const STATUS_KEYS: Record<DocStatus, DictKey> = {
  implemented: 'docs.status.implemented',
  local: 'docs.status.local',
  partial: 'docs.status.partial',
  blocked: 'docs.status.blocked'
};

const STATUS_BADGE_CLASSES: Record<DocStatus, string> = {
  implemented: 'border-emerald-400/30 bg-emerald-400/10 text-emerald-200',
  local: 'border-sky-400/30 bg-sky-400/10 text-sky-200',
  partial: 'border-amber-400/30 bg-amber-400/10 text-amber-200',
  blocked: 'border-rose-400/30 bg-rose-400/10 text-rose-200'
};

export function DocsShell({
  activeSlug,
  origin,
  isAuthenticated
}: {
  activeSlug: string;
  origin: string;
  isAuthenticated: boolean;
}) {
  const { locale, t } = useI18n();
  const pages = getDocsPages(locale, origin);
  const activeIndex = Math.max(
    0,
    pages.findIndex((p) => p.slug === activeSlug)
  );
  const activePage: DocPageData = pages[activeIndex] ?? pages[0];
  const prevPage = activeIndex > 0 ? pages[activeIndex - 1] : null;
  const nextPage = activeIndex < pages.length - 1 ? pages[activeIndex + 1] : null;

  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [pageCopied, setPageCopied] = useState(false);
  const menuTriggerRef = useRef<HTMLButtonElement | null>(null);

  function closeMobileNav() {
    setMobileNavOpen(false);
  }
  const groupedNav = groupDocsPages(pages);

  function handleCopyPage() {
    const md = buildDocPageMarkdown(activePage, origin);
    void navigator.clipboard.writeText(md);
    setPageCopied(true);
    setTimeout(() => setPageCopied(false), 2000);
  }

  const sidebarContent = (
    <nav aria-label={t('docs.nav.label')} className='space-y-6'>
      {groupedNav.map((grp) => (
        <div key={grp.group} className='space-y-1.5'>
          <div className='px-2.5 font-mono text-[10px] font-medium tracking-[0.16em] text-zinc-500 uppercase'>
            {t(GROUP_KEYS[grp.group])}
          </div>
          <ul className='space-y-0.5'>
            {grp.items.map((item) => {
              const active = item.slug === activePage.slug;
              return (
                <li key={item.slug}>
                  <Link
                    href={`/docs/${item.slug}`}
                    onClick={closeMobileNav}
                    aria-current={active ? 'page' : undefined}
                    className={cn(
                      'flex items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-xs font-medium transition-colors focus-visible:ring-2 focus-visible:ring-amber-300/80 focus-visible:outline-none',
                      active
                        ? 'border border-amber-300/25 bg-amber-300/10 text-amber-100'
                        : 'text-zinc-400 hover:bg-white/[0.04] hover:text-zinc-100'
                    )}
                  >
                    <span className='truncate'>{item.shortTitle}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}

      <div className='border-t border-white/[0.07] pt-5'>
        <div className='px-2.5 font-mono text-[10px] font-medium tracking-[0.16em] text-zinc-500 uppercase'>
          {t('docs.nav.agentEndpoints')}
        </div>
        <ul className='mt-2 space-y-1'>
          <li>
            <Link
              href='/skill.md'
              target='_blank'
              rel='noopener noreferrer'
              className='flex items-center justify-between rounded-lg px-2.5 py-2 font-mono text-xs text-zinc-300 transition-colors hover:bg-white/[0.04] hover:text-amber-200 focus-visible:ring-2 focus-visible:ring-amber-300/80 focus-visible:outline-none'
            >
              <span>/skill.md</span>
              <IconExternalLink className='h-3.5 w-3.5 text-zinc-500' aria-hidden='true' />
            </Link>
          </li>
          <li>
            <Link
              href='/llms.txt'
              target='_blank'
              rel='noopener noreferrer'
              className='flex items-center justify-between rounded-lg px-2.5 py-2 font-mono text-xs text-zinc-300 transition-colors hover:bg-white/[0.04] hover:text-amber-200 focus-visible:ring-2 focus-visible:ring-amber-300/80 focus-visible:outline-none'
            >
              <span>/llms.txt</span>
              <IconExternalLink className='h-3.5 w-3.5 text-zinc-500' aria-hidden='true' />
            </Link>
          </li>
        </ul>
      </div>
    </nav>
  );

  return (
    <div className='min-h-screen overflow-x-clip bg-[#07090D] text-zinc-100 selection:bg-amber-200/20 selection:text-amber-100'>
      <a
        href='#docs-main-content'
        className='sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-lg focus:border focus:border-amber-300/60 focus:bg-[#07090D] focus:px-3 focus:py-2 focus:text-xs focus:font-medium focus:text-amber-100 focus:outline-none'
      >
        {t('docs.skipToContent')}
      </a>

      <header className='sticky top-0 z-40 border-b border-white/[0.07] bg-[#07090D]/90 backdrop-blur-xl'>
        <div className='mx-auto flex h-15 max-w-7xl items-center justify-between gap-2 px-3 sm:gap-3 sm:px-6'>
          <div className='flex min-w-0 items-center gap-2 sm:gap-3'>
            <button
              ref={menuTriggerRef}
              type='button'
              aria-label={mobileNavOpen ? t('docs.nav.closeMenu') : t('docs.nav.openMenu')}
              aria-expanded={mobileNavOpen}
              data-testid='docs-mobile-menu-trigger'
              onClick={() => setMobileNavOpen((v) => !v)}
              className='inline-flex h-8 w-8 shrink-0 cursor-pointer items-center justify-center rounded-lg border border-white/[0.1] bg-white/[0.03] text-zinc-200 focus-visible:ring-2 focus-visible:ring-amber-300/80 focus-visible:outline-none lg:hidden'
            >
              <IconMenu2 className='h-4 w-4' aria-hidden='true' />
            </button>
            <Link
              href='/'
              className='flex min-w-0 items-center gap-2 rounded-lg focus-visible:ring-2 focus-visible:ring-amber-300/80 focus-visible:outline-none'
            >
              <span className='flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-amber-300/30 bg-amber-300/10 text-amber-200'>
                <IconShieldLock className='h-4 w-4' aria-hidden='true' />
              </span>
              <span className='hidden truncate text-sm font-semibold tracking-tight text-zinc-50 min-[420px]:inline'>
                DevSecOps Hub
              </span>
            </Link>
            <span className='hidden text-zinc-600 sm:inline'>/</span>
            <Link
              href='/docs'
              className='hidden items-center gap-1.5 rounded font-mono text-xs text-zinc-400 hover:text-zinc-100 focus-visible:ring-2 focus-visible:ring-amber-300/80 focus-visible:outline-none sm:inline-flex'
            >
              <IconBook className='h-3.5 w-3.5 text-amber-200/80' aria-hidden='true' />
              <span>{t('docs.brand.docs')}</span>
            </Link>
          </div>

          <div className='flex shrink-0 items-center gap-1.5 sm:gap-2'>
            <DocsSearch pages={pages} />
            <LocaleToggle
              variant='landing'
              className='h-8 min-w-[54px] justify-center rounded-lg px-2 text-xs'
            />
            <button
              type='button'
              onClick={handleCopyPage}
              aria-label={t('docs.header.copyPageAria')}
              data-testid='docs-copy-page'
              className='inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-lg border border-white/[0.1] bg-white/[0.03] px-2 font-mono text-xs text-zinc-200 transition-colors hover:border-amber-300/40 hover:text-amber-100 focus-visible:ring-2 focus-visible:ring-amber-300/80 focus-visible:outline-none sm:px-3'
            >
              {pageCopied ? (
                <>
                  <IconCheck className='h-3.5 w-3.5 text-emerald-400' aria-hidden='true' />
                  <span className='hidden md:inline'>{t('docs.header.copied')}</span>
                </>
              ) : (
                <>
                  <IconCopy className='h-3.5 w-3.5' aria-hidden='true' />
                  <span className='hidden md:inline'>{t('docs.header.copyPage')}</span>
                </>
              )}
            </button>
            <Link
              href={isAuthenticated ? '/dashboard/overview' : '/login'}
              className='inline-flex h-8 items-center gap-1 rounded-lg border border-amber-300/30 bg-amber-300/10 px-2.5 text-xs font-medium text-amber-100 transition-colors hover:bg-amber-300/20 focus-visible:ring-2 focus-visible:ring-amber-300/80 focus-visible:outline-none sm:gap-1.5 sm:px-3'
            >
              <span>{isAuthenticated ? t('docs.header.dashboard') : t('docs.header.signIn')}</span>
              <IconArrowRight className='h-3.5 w-3.5' aria-hidden='true' />
            </Link>
          </div>
        </div>
      </header>

      <DocsMobileDrawer open={mobileNavOpen} onClose={closeMobileNav} triggerRef={menuTriggerRef}>
        {sidebarContent}
      </DocsMobileDrawer>

      <div className='mx-auto grid max-w-7xl grid-cols-1 gap-8 px-4 py-8 sm:px-6 lg:grid-cols-[250px_minmax(0,1fr)] xl:grid-cols-[250px_minmax(0,1fr)_220px]'>
        <aside className='hidden lg:block'>
          <div className='sticky top-22 max-h-[calc(100vh-6rem)] overflow-y-auto pr-2'>
            {sidebarContent}
          </div>
        </aside>

        <main id='docs-main-content' tabIndex={-1} className='min-w-0 space-y-8 pb-16 outline-none'>
          <div className='flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-300/20 bg-amber-300/[0.05] px-4 py-2.5 text-xs text-zinc-200'>
            <div className='flex items-start gap-2 sm:items-center'>
              <IconTerminal2 className='mt-0.5 h-4 w-4 shrink-0 text-amber-200 sm:mt-0' aria-hidden='true' />
              <span className='break-words'>
                {t('docs.banner.agentPrefix')}{' '}
                <Link
                  href='/skill.md'
                  target='_blank'
                  rel='noopener noreferrer'
                  className='font-mono text-amber-200 underline underline-offset-4 hover:text-amber-100'
                >
                  /skill.md
                </Link>{' '}
                {t('docs.banner.agentOr')}{' '}
                <Link
                  href='/llms.txt'
                  target='_blank'
                  rel='noopener noreferrer'
                  className='font-mono text-amber-200 underline underline-offset-4 hover:text-amber-100'
                >
                  /llms.txt
                </Link>
                .
              </span>
            </div>
          </div>

          <div className='space-y-3 border-b border-white/[0.07] pb-6'>
            <div className='flex flex-wrap items-center gap-2'>
              <span className='font-mono text-[11px] tracking-[0.18em] text-amber-200/80 uppercase'>
                {t(GROUP_KEYS[activePage.group])}
              </span>
              <span
                data-testid='docs-status-badge'
                className={cn(
                  'rounded-full border px-2 py-0.5 font-mono text-[10px] uppercase',
                  STATUS_BADGE_CLASSES[activePage.status]
                )}
              >
                {t(STATUS_KEYS[activePage.status])}
              </span>
              <span
                data-testid='docs-verified-commit'
                className='font-mono text-[10px] text-zinc-400'
              >
                {t('docs.meta.verified')}: {activePage.lastVerifiedCommit}
              </span>
            </div>
            <h1 className='text-2xl font-semibold tracking-tight break-words text-zinc-50 sm:text-3xl'>
              {activePage.title}
            </h1>
            <p className='max-w-3xl text-sm leading-relaxed break-words text-zinc-300'>
              {activePage.summary}
            </p>
            <div className='flex flex-wrap gap-x-4 gap-y-1 font-mono text-[11px] text-zinc-400'>
              <span>
                {t('docs.meta.owner')}: {activePage.owner}
              </span>
              <span>
                {t('docs.meta.audience')}: {activePage.audience}
              </span>
            </div>
            {activePage.evidence.length > 0 && (
              <div className='flex flex-wrap items-center gap-1.5 pt-1 font-mono text-[11px] text-zinc-400'>
                <span>{t('docs.meta.evidence')}:</span>
                {activePage.evidence.map((ev) => (
                  <code
                    key={ev}
                    className='rounded bg-white/[0.05] px-1.5 py-0.5 text-[10px] break-all text-zinc-300'
                  >
                    {ev}
                  </code>
                ))}
              </div>
            )}
          </div>

          {activePage.showAgentCard && (
            <ConnectCodingAgentCard origin={origin} variant='obsidian' />
          )}

          <div className='space-y-10'>
            {activePage.subsections.map((sub) => (
              <section key={sub.id} id={sub.id} className='scroll-mt-24 space-y-4'>
                <h2 className='group flex items-center gap-2 text-lg font-semibold tracking-tight text-zinc-50 sm:text-xl'>
                  <span>{sub.heading}</span>
                  <a
                    href={`#${sub.id}`}
                    aria-label={`${t('docs.anchor.copyLink')}: ${sub.heading}`}
                    className='inline-flex items-center rounded p-1 text-zinc-500 opacity-60 transition-opacity hover:text-amber-200 focus-visible:opacity-100 focus-visible:ring-2 focus-visible:ring-amber-300/80 focus-visible:outline-none group-hover:opacity-100'
                  >
                    <IconHash className='h-4 w-4' aria-hidden='true' />
                  </a>
                </h2>
                <DocsMarkdownBlocks
                  subsectionId={sub.id}
                  blocks={sub.blocks}
                  copyLabel={t('docs.code.copy')}
                  copiedLabel={t('docs.code.copied')}
                />
              </section>
            ))}
          </div>

          <div className='grid gap-3 border-t border-white/[0.07] pt-6 sm:grid-cols-2'>
            {prevPage ? (
              <Link
                href={`/docs/${prevPage.slug}`}
                className='group flex items-center gap-3 rounded-xl border border-white/[0.08] bg-white/[0.02] p-4 transition-colors hover:border-amber-300/35 focus-visible:ring-2 focus-visible:ring-amber-300/80 focus-visible:outline-none'
              >
                <IconArrowLeft className='h-4 w-4 shrink-0 text-zinc-400 group-hover:text-amber-200' aria-hidden='true' />
                <div className='min-w-0'>
                  <div className='font-mono text-[10px] text-zinc-500 uppercase'>
                    {t('docs.pager.previous')}
                  </div>
                  <div className='truncate text-sm font-medium text-zinc-100'>
                    {prevPage.shortTitle}
                  </div>
                </div>
              </Link>
            ) : (
              <div />
            )}
            {nextPage && (
              <Link
                href={`/docs/${nextPage.slug}`}
                className='group flex items-center justify-end gap-3 rounded-xl border border-white/[0.08] bg-white/[0.02] p-4 text-right transition-colors hover:border-amber-300/35 focus-visible:ring-2 focus-visible:ring-amber-300/80 focus-visible:outline-none'
              >
                <div className='min-w-0'>
                  <div className='font-mono text-[10px] text-zinc-500 uppercase'>
                    {t('docs.pager.next')}
                  </div>
                  <div className='truncate text-sm font-medium text-zinc-100'>
                    {nextPage.shortTitle}
                  </div>
                </div>
                <IconArrowRight className='h-4 w-4 shrink-0 text-zinc-400 group-hover:text-amber-200' aria-hidden='true' />
              </Link>
            )}
          </div>
        </main>

        <DocsToc subsections={activePage.subsections} />
      </div>
    </div>
  );
}
