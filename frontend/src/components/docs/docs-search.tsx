'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { IconFileText, IconSearch, IconX } from '@tabler/icons-react';
import { useI18n } from '@/components/i18n/locale-provider';
import type { DocGroup, DocPageData } from '@/lib/docs-content';
import type { DictKey } from '@/lib/i18n/config';
import { cn } from '@/lib/utils';

const GROUP_KEYS: Record<DocGroup, DictKey> = {
  core: 'docs.nav.group.core',
  platform: 'docs.nav.group.platform',
  operations: 'docs.nav.group.operations',
  capstone: 'docs.nav.group.capstone'
};

interface SearchItem {
  id: string;
  slug: string;
  anchor?: string;
  group: DocGroup;
  title: string;
  subtitle: string;
  searchable: string;
}

function buildSearchIndex(pages: DocPageData[]): SearchItem[] {
  const items: SearchItem[] = [];
  for (const page of pages) {
    const codeLabels = page.subsections
      .flatMap((s) => s.blocks)
      .filter((b) => b.type === 'code')
      .map((b) => b.label)
      .join(' ');
    const headingText = page.subsections.map((s) => s.heading).join(' ');
    items.push({
      id: `page:${page.slug}`,
      slug: page.slug,
      group: page.group,
      title: page.title,
      subtitle: page.summary,
      searchable: `${page.title} ${page.shortTitle} ${page.summary} ${headingText} ${codeLabels}`.toLowerCase()
    });
    for (const sub of page.subsections) {
      const subCodeLabels = sub.blocks
        .filter((b) => b.type === 'code')
        .map((b) => b.label)
        .join(' ');
      items.push({
        id: `sub:${page.slug}#${sub.id}`,
        slug: page.slug,
        anchor: sub.id,
        group: page.group,
        title: `${page.shortTitle} / ${sub.heading}`,
        subtitle: subCodeLabels || page.summary,
        searchable: `${page.title} ${sub.heading} ${subCodeLabels}`.toLowerCase()
      });
    }
  }
  return items;
}

export function DocsSearch({ pages }: { pages: DocPageData[] }) {
  const { t } = useI18n();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [activeIdx, setActiveIdx] = useState(0);

  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const dialogRef = useRef<HTMLDivElement | null>(null);

  const index = useMemo(() => buildSearchIndex(pages), [pages]);

  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) {
      return index.filter((item) => !item.anchor).slice(0, 12);
    }
    const tokens = q.split(/\s+/).filter(Boolean);
    return index
      .filter((item) => tokens.every((tok) => item.searchable.includes(tok)))
      .slice(0, 18);
  }, [index, query]);

  const clampedIdx = results.length === 0 ? 0 : Math.min(activeIdx, results.length - 1);

  function closeModal() {
    setOpen(false);
    setQuery('');
    setActiveIdx(0);
    requestAnimationFrame(() => triggerRef.current?.focus());
  }

  function selectResult(item: SearchItem) {
    const href = item.anchor ? `/docs/${item.slug}#${item.anchor}` : `/docs/${item.slug}`;
    setOpen(false);
    setQuery('');
    setActiveIdx(0);
    router.push(href);
  }

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setOpen((prev) => !prev);
        return;
      }
      if (
        !open &&
        e.key === '/' &&
        !(e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement)
      ) {
        e.preventDefault();
        setOpen(true);
      }
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    requestAnimationFrame(() => inputRef.current?.focus());

    function onDialogKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault();
        setOpen(false);
        setQuery('');
        setActiveIdx(0);
        requestAnimationFrame(() => triggerRef.current?.focus());
        return;
      }
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        if (results.length > 0) setActiveIdx((prev) => (prev + 1) % results.length);
        return;
      }
      if (e.key === 'ArrowUp') {
        e.preventDefault();
        if (results.length > 0) setActiveIdx((prev) => (prev - 1 + results.length) % results.length);
        return;
      }
      if (e.key === 'Enter' && results[clampedIdx]) {
        e.preventDefault();
        const chosen = results[clampedIdx];
        const href = chosen.anchor ? `/docs/${chosen.slug}#${chosen.anchor}` : `/docs/${chosen.slug}`;
        setOpen(false);
        setQuery('');
        setActiveIdx(0);
        router.push(href);
        return;
      }
      if (e.key === 'Tab' && dialogRef.current) {
        const focusables = dialogRef.current.querySelectorAll<HTMLElement>(
          'input, button, a[href], [tabindex]:not([tabindex="-1"])'
        );
        if (focusables.length === 0) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    }

    window.addEventListener('keydown', onDialogKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener('keydown', onDialogKeyDown);
    };
  }, [open, results, clampedIdx, router]);

  const countLabel =
    results.length === 1
      ? t('docs.search.singleResult')
      : t('docs.search.resultsCount', { count: results.length });

  return (
    <>
      <button
        ref={triggerRef}
        type='button'
        onClick={() => setOpen(true)}
        aria-label={t('docs.search.buttonAria')}
        aria-haspopup='dialog'
        aria-expanded={open}
        data-testid='docs-search-trigger'
        className='inline-flex h-8 cursor-pointer items-center gap-2 rounded-lg border border-white/[0.1] bg-white/[0.03] px-2.5 text-xs text-zinc-400 transition-colors hover:border-amber-300/40 hover:text-zinc-100 focus-visible:ring-2 focus-visible:ring-amber-300/80 focus-visible:outline-none sm:w-48 sm:justify-between md:w-56'
      >
        <span className='flex items-center gap-1.5 truncate'>
          <IconSearch className='h-3.5 w-3.5 shrink-0' aria-hidden='true' />
          <span className='hidden truncate sm:inline'>{t('docs.search.button')}</span>
        </span>
        <kbd className='hidden rounded border border-white/[0.12] bg-white/[0.04] px-1.5 py-0.5 font-mono text-[10px] text-zinc-400 sm:inline'>
          Ctrl K
        </kbd>
      </button>

      {open && (
        <div className='fixed inset-0 z-50 flex items-start justify-center px-3 pt-16 sm:pt-24'>
          <button
            type='button'
            tabIndex={-1}
            aria-label={t('docs.search.close')}
            onClick={closeModal}
            className='fixed inset-0 bg-black/70 backdrop-blur-sm'
          />
          <div
            ref={dialogRef}
            role='dialog'
            aria-modal='true'
            aria-label={t('docs.search.dialogLabel')}
            data-testid='docs-search-dialog'
            className='relative z-10 w-full max-w-xl overflow-hidden rounded-2xl border border-white/[0.12] bg-[#0B0E14] shadow-2xl'
          >
            <div className='flex items-center gap-2 border-b border-white/[0.08] px-3.5 py-3'>
              <IconSearch className='h-4 w-4 shrink-0 text-amber-200' aria-hidden='true' />
              <input
                ref={inputRef}
                type='text'
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setActiveIdx(0);
                }}
                placeholder={t('docs.search.placeholder')}
                aria-label={t('docs.search.placeholder')}
                data-testid='docs-search-input'
                className='min-w-0 flex-1 bg-transparent text-sm text-zinc-100 placeholder:text-zinc-500 focus:outline-none'
              />
              <span
                data-testid='docs-search-count'
                className='shrink-0 font-mono text-[11px] text-zinc-400'
              >
                {countLabel}
              </span>
              <button
                type='button'
                onClick={closeModal}
                aria-label={t('docs.search.close')}
                className='inline-flex h-7 w-7 shrink-0 cursor-pointer items-center justify-center rounded-md text-zinc-400 hover:bg-white/[0.06] hover:text-zinc-100 focus-visible:ring-2 focus-visible:ring-amber-300/80 focus-visible:outline-none'
              >
                <IconX className='h-4 w-4' aria-hidden='true' />
              </button>
            </div>

            <div className='max-h-[60vh] overflow-y-auto p-2' role='listbox'>
              {results.length === 0 ? (
                <div
                  data-testid='docs-search-empty'
                  className='px-4 py-8 text-center text-sm text-zinc-400'
                >
                  {t('docs.search.empty')}
                </div>
              ) : (
                results.map((item, idx) => {
                  const active = idx === clampedIdx;
                  return (
                    <button
                      key={item.id}
                      type='button'
                      role='option'
                      aria-selected={active}
                      onMouseEnter={() => setActiveIdx(idx)}
                      onClick={() => selectResult(item)}
                      className={cn(
                        'flex w-full cursor-pointer items-start gap-2.5 rounded-xl px-3 py-2.5 text-left transition-colors focus-visible:ring-2 focus-visible:ring-amber-300/80 focus-visible:outline-none',
                        active ? 'bg-amber-300/12 text-amber-100' : 'text-zinc-200 hover:bg-white/[0.04]'
                      )}
                    >
                      <IconFileText
                        className='mt-0.5 h-4 w-4 shrink-0 text-amber-200/80'
                        aria-hidden='true'
                      />
                      <div className='min-w-0 flex-1'>
                        <div className='flex items-center gap-2'>
                          <span className='truncate text-xs font-semibold'>{item.title}</span>
                          <span className='shrink-0 rounded bg-white/[0.06] px-1.5 py-0.5 font-mono text-[10px] text-zinc-400 uppercase'>
                            {t(GROUP_KEYS[item.group])}
                          </span>
                        </div>
                        <p className='mt-0.5 line-clamp-1 text-xs text-zinc-400'>{item.subtitle}</p>
                      </div>
                    </button>
                  );
                })
              )}
            </div>

            <div className='border-t border-white/[0.07] bg-white/[0.02] px-3.5 py-2 font-mono text-[11px] text-zinc-500'>
              {t('docs.search.hint')}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
