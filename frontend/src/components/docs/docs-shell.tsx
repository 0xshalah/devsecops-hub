'use client';

import { useState } from 'react';
import Link from 'next/link';
import {
  IconArrowLeft,
  IconArrowRight,
  IconBook,
  IconCheck,
  IconCopy,
  IconExternalLink,
  IconMenu2,
  IconShieldLock,
  IconTerminal2,
  IconX
} from '@tabler/icons-react';
import { ConnectCodingAgentCard } from '@/components/mcp/connect-coding-agent-card';
import {
  buildDocPageMarkdown,
  getDocsSections,
  type DocCodeBlock,
  type DocSection
} from '@/lib/docs-content';
import { cn } from '@/lib/utils';

function CodeBlockCard({ block }: { block: DocCodeBlock }) {
  const [copied, setCopied] = useState(false);

  function handleCopy() {
    void navigator.clipboard.writeText(block.code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  return (
    <div className='my-4 overflow-hidden rounded-xl border border-white/[0.08] bg-[#0B0E14]'>
      <div className='flex items-center justify-between gap-2 border-b border-white/[0.07] bg-white/[0.02] px-3.5 py-2'>
        <span className='font-mono text-[11px] text-zinc-400'>{block.label}</span>
        <button
          type='button'
          onClick={handleCopy}
          className='inline-flex cursor-pointer items-center gap-1 rounded-md border border-white/[0.09] bg-white/[0.03] px-2 py-1 font-mono text-[11px] text-zinc-300 transition-colors hover:border-amber-300/40 hover:text-amber-200'
        >
          {copied ? (
            <>
              <IconCheck className='h-3 w-3 text-emerald-400' />
              <span>Copied!</span>
            </>
          ) : (
            <>
              <IconCopy className='h-3 w-3' />
              <span>Copy</span>
            </>
          )}
        </button>
      </div>
      <pre className='overflow-x-auto p-4 font-mono text-xs leading-relaxed text-zinc-200'>
        <code>{block.code}</code>
      </pre>
    </div>
  );
}

export function DocsShell({
  activeSlug,
  origin,
  isAuthenticated
}: {
  activeSlug: string;
  origin: string;
  isAuthenticated: boolean;
}) {
  const sections = getDocsSections(origin);
  const activeIndex = Math.max(
    0,
    sections.findIndex((s) => s.slug === activeSlug)
  );
  const activeSection: DocSection = sections[activeIndex] ?? sections[0];
  const prevSection = activeIndex > 0 ? sections[activeIndex - 1] : null;
  const nextSection = activeIndex < sections.length - 1 ? sections[activeIndex + 1] : null;

  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [pageCopied, setPageCopied] = useState(false);

  const groupOrder = [
    'Getting Started',
    'Connect Coding Agent (MCP)',
    'CI/CD Security Gate',
    'SBOM & Cosign',
    'RBAC & Evidence'
  ];
  const groupedNav = groupOrder
    .map((group) => ({
      group,
      items: sections.filter((s) => s.group === group)
    }))
    .filter((g) => g.items.length > 0);

  function handleCopyPage() {
    const md = buildDocPageMarkdown(activeSection, origin);
    void navigator.clipboard.writeText(md);
    setPageCopied(true);
    setTimeout(() => setPageCopied(false), 2000);
  }

  const sidebarContent = (
    <div className='space-y-6'>
      {groupedNav.map((grp) => (
        <div key={grp.group} className='space-y-1.5'>
          <div className='px-2.5 font-mono text-[10px] font-medium tracking-[0.16em] text-zinc-500 uppercase'>
            {grp.group}
          </div>
          <ul className='space-y-0.5'>
            {grp.items.map((item) => {
              const active = item.slug === activeSection.slug;
              return (
                <li key={item.slug}>
                  <Link
                    href={`/docs/${item.slug}`}
                    onClick={() => setMobileNavOpen(false)}
                    aria-current={active ? 'page' : undefined}
                    className={cn(
                      'flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium transition-colors',
                      active
                        ? 'border border-amber-300/25 bg-amber-300/10 text-amber-100'
                        : 'text-zinc-400 hover:bg-white/[0.04] hover:text-zinc-100'
                    )}
                  >
                    <span>{item.shortTitle}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}

      <div className='border-t border-white/[0.07] pt-5'>
        <div className='px-2.5 font-mono text-[10px] font-medium tracking-[0.16em] text-zinc-500 uppercase'>
          Agent Endpoints
        </div>
        <ul className='mt-2 space-y-1'>
          <li>
            <Link
              href='/skill.md'
              target='_blank'
              rel='noopener noreferrer'
              className='flex items-center justify-between rounded-lg px-2.5 py-2 font-mono text-xs text-zinc-300 transition-colors hover:bg-white/[0.04] hover:text-amber-200'
            >
              <span>/skill.md</span>
              <IconExternalLink className='h-3.5 w-3.5 text-zinc-500' />
            </Link>
          </li>
          <li>
            <Link
              href='/llms.txt'
              target='_blank'
              rel='noopener noreferrer'
              className='flex items-center justify-between rounded-lg px-2.5 py-2 font-mono text-xs text-zinc-300 transition-colors hover:bg-white/[0.04] hover:text-amber-200'
            >
              <span>/llms.txt</span>
              <IconExternalLink className='h-3.5 w-3.5 text-zinc-500' />
            </Link>
          </li>
        </ul>
      </div>
    </div>
  );

  return (
    <div className='min-h-screen bg-[#07090D] text-zinc-100 selection:bg-amber-200/20 selection:text-amber-100'>
      {/* Sticky Docs Header */}
      <header className='sticky top-0 z-40 border-b border-white/[0.07] bg-[#07090D]/85 backdrop-blur-xl'>
        <div className='mx-auto flex h-15 max-w-7xl items-center justify-between gap-3 px-4 sm:px-6'>
          <div className='flex items-center gap-3'>
            <button
              type='button'
              aria-label={mobileNavOpen ? 'Close documentation menu' : 'Open documentation menu'}
              aria-expanded={mobileNavOpen}
              onClick={() => setMobileNavOpen((v) => !v)}
              className='inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded-lg border border-white/[0.1] bg-white/[0.03] text-zinc-200 lg:hidden'
            >
              {mobileNavOpen ? <IconX className='h-4 w-4' /> : <IconMenu2 className='h-4 w-4' />}
            </button>
            <Link href='/' className='flex items-center gap-2.5'>
              <span className='flex h-8 w-8 items-center justify-center rounded-lg border border-amber-300/30 bg-amber-300/10 text-amber-200'>
                <IconShieldLock className='h-4 w-4' />
              </span>
              <span className='text-sm font-semibold tracking-tight text-zinc-50'>
                DevSecOps Hub
              </span>
            </Link>
            <span className='hidden text-zinc-600 sm:inline'>/</span>
            <Link
              href='/docs'
              className='hidden items-center gap-1.5 font-mono text-xs text-zinc-400 hover:text-zinc-100 sm:inline-flex'
            >
              <IconBook className='h-3.5 w-3.5 text-amber-200/80' />
              <span>Docs</span>
            </Link>
          </div>

          <div className='flex items-center gap-2'>
            <button
              type='button'
              onClick={handleCopyPage}
              className='inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-white/[0.1] bg-white/[0.03] px-3 py-1.5 font-mono text-xs text-zinc-200 transition-colors hover:border-amber-300/40 hover:text-amber-100'
            >
              {pageCopied ? (
                <>
                  <IconCheck className='h-3.5 w-3.5 text-emerald-400' />
                  <span>Copied!</span>
                </>
              ) : (
                <>
                  <IconCopy className='h-3.5 w-3.5' />
                  <span>Copy page</span>
                </>
              )}
            </button>
            <Link
              href={isAuthenticated ? '/dashboard/overview' : '/login'}
              className='inline-flex items-center gap-1.5 rounded-lg border border-amber-300/30 bg-amber-300/10 px-3 py-1.5 text-xs font-medium text-amber-100 transition-colors hover:bg-amber-300/20'
            >
              <span>{isAuthenticated ? 'Dashboard' : 'Sign In'}</span>
              <IconArrowRight className='h-3.5 w-3.5' />
            </Link>
          </div>
        </div>

        {/* Mobile Drawer */}
        {mobileNavOpen && (
          <div className='border-t border-white/[0.07] bg-[#07090D] px-4 py-5 lg:hidden'>
            {sidebarContent}
          </div>
        )}
      </header>

      {/* 3-Column Documentation Layout */}
      <div className='mx-auto grid max-w-7xl grid-cols-1 gap-8 px-4 py-8 sm:px-6 lg:grid-cols-[240px_minmax(0,1fr)] xl:grid-cols-[240px_minmax(0,1fr)_210px]'>
        {/* Left Navigation Sidebar */}
        <aside aria-label='Documentation navigation' className='hidden lg:block'>
          <div className='sticky top-22'>{sidebarContent}</div>
        </aside>

        {/* Center Content */}
        <main className='min-w-0 space-y-8 pb-16'>
          {/* Thin Agent-Native Banner */}
          <div className='flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-300/20 bg-amber-300/[0.05] px-4 py-2.5 text-xs text-zinc-200'>
            <div className='flex items-center gap-2'>
              <IconTerminal2 className='h-4 w-4 shrink-0 text-amber-200' />
              <span>
                Building with an AI coding agent? Point your agent to{' '}
                <Link
                  href='/skill.md'
                  target='_blank'
                  rel='noopener noreferrer'
                  className='font-mono text-amber-200 underline underline-offset-4 hover:text-amber-100'
                >
                  /skill.md
                </Link>{' '}
                or browse{' '}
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

          {/* Section Header */}
          <div className='space-y-2 border-b border-white/[0.07] pb-6'>
            <div className='font-mono text-[11px] tracking-[0.18em] text-amber-200/80 uppercase'>
              {activeSection.group}
            </div>
            <h1 className='text-2xl font-semibold tracking-tight text-zinc-50 sm:text-3xl'>
              {activeSection.title}
            </h1>
            <p className='max-w-3xl text-sm leading-relaxed text-zinc-300'>
              {activeSection.summary}
            </p>
          </div>

          {/* Embedded Interactive Coding Agent Card */}
          {activeSection.showAgentCard && (
            <ConnectCodingAgentCard origin={origin} variant='obsidian' />
          )}

          {/* Subsections */}
          <div className='space-y-10'>
            {activeSection.subsections.map((sub) => (
              <section key={sub.id} id={sub.id} className='scroll-mt-24 space-y-4'>
                <h2 className='text-lg font-semibold tracking-tight text-zinc-50 sm:text-xl'>
                  {sub.heading}
                </h2>

                {sub.paragraphs?.map((p) => (
                  <p key={p} className='text-sm leading-relaxed text-zinc-300'>
                    {p}
                  </p>
                ))}

                {sub.bullets && (
                  <ul className='space-y-2 pl-5 text-sm leading-relaxed text-zinc-300 list-disc'>
                    {sub.bullets.map((b) => (
                      <li key={b}>{b}</li>
                    ))}
                  </ul>
                )}

                {sub.table && (
                  <div className='overflow-x-auto rounded-xl border border-white/[0.08] bg-[#0B0E14]'>
                    <table className='w-full text-left text-xs'>
                      <thead className='border-b border-white/[0.08] bg-white/[0.03] font-mono text-[11px] text-zinc-300 uppercase'>
                        <tr>
                          {sub.table.headers.map((h) => (
                            <th key={h} className='px-3.5 py-2.5 font-medium'>
                              {h}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className='divide-y divide-white/[0.06] text-zinc-300'>
                        {sub.table.rows.map((row, idx) => (
                          <tr key={`${sub.id}-row-${idx}`} className='hover:bg-white/[0.02]'>
                            {row.map((cell, cIdx) => (
                              <td
                                key={`${sub.id}-${idx}-${cIdx}`}
                                className={cn(
                                  'px-3.5 py-2.5 align-top leading-relaxed',
                                  cIdx === 0 && 'font-mono text-amber-200/90'
                                )}
                              >
                                {cell}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {sub.codeBlocks?.map((block) => (
                  <CodeBlockCard key={block.label} block={block} />
                ))}
              </section>
            ))}
          </div>

          {/* Prev / Next Navigation */}
          <div className='grid gap-3 border-t border-white/[0.07] pt-6 sm:grid-cols-2'>
            {prevSection ? (
              <Link
                href={`/docs/${prevSection.slug}`}
                className='group flex items-center gap-3 rounded-xl border border-white/[0.08] bg-white/[0.02] p-4 transition-colors hover:border-amber-300/35'
              >
                <IconArrowLeft className='h-4 w-4 text-zinc-400 group-hover:text-amber-200' />
                <div className='min-w-0'>
                  <div className='font-mono text-[10px] text-zinc-500 uppercase'>Previous</div>
                  <div className='truncate text-sm font-medium text-zinc-100'>
                    {prevSection.shortTitle}
                  </div>
                </div>
              </Link>
            ) : (
              <div />
            )}
            {nextSection && (
              <Link
                href={`/docs/${nextSection.slug}`}
                className='group flex items-center justify-end gap-3 rounded-xl border border-white/[0.08] bg-white/[0.02] p-4 text-right transition-colors hover:border-amber-300/35'
              >
                <div className='min-w-0'>
                  <div className='font-mono text-[10px] text-zinc-500 uppercase'>Next</div>
                  <div className='truncate text-sm font-medium text-zinc-100'>
                    {nextSection.shortTitle}
                  </div>
                </div>
                <IconArrowRight className='h-4 w-4 text-zinc-400 group-hover:text-amber-200' />
              </Link>
            )}
          </div>
        </main>

        {/* Right Panel: On this page TOC */}
        <aside aria-label='On this page' className='hidden xl:block'>
          <div className='sticky top-22 space-y-3 border-l border-white/[0.07] pl-4'>
            <div className='font-mono text-[10px] font-medium tracking-[0.16em] text-zinc-500 uppercase'>
              On this page
            </div>
            <ul className='space-y-2 text-xs'>
              {activeSection.subsections.map((sub) => (
                <li key={sub.id}>
                  <a
                    href={`#${sub.id}`}
                    className='block text-zinc-400 transition-colors hover:text-amber-200'
                  >
                    {sub.heading}
                  </a>
                </li>
              ))}
            </ul>
          </div>
        </aside>
      </div>
    </div>
  );
}
