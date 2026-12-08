'use client';

import { useEffect, useState } from 'react';
import { useI18n } from '@/components/i18n/locale-provider';
import type { DocSubsection } from '@/lib/docs-content';
import { cn } from '@/lib/utils';

export function DocsToc({ subsections }: { subsections: DocSubsection[] }) {
  const { t } = useI18n();
  const [observedId, setObservedId] = useState<string>('');
  const validObserved = subsections.some((s) => s.id === observedId) ? observedId : '';
  const activeId = validObserved || subsections[0]?.id || '';

  useEffect(() => {
    if (subsections.length === 0) return;
    const ids = subsections.map((s) => s.id);
    const elements = ids
      .map((id) => document.getElementById(id))
      .filter((el): el is HTMLElement => el !== null);
    if (elements.length === 0) return;

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((entry) => entry.isIntersecting)
          .toSorted((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (visible[0]?.target.id) {
          setObservedId(visible[0].target.id);
        }
      },
      { rootMargin: '-96px 0px -65% 0px', threshold: 0.1 }
    );

    for (const el of elements) observer.observe(el);
    return () => observer.disconnect();
  }, [subsections]);

  return (
    <aside aria-label={t('docs.toc.aria')} className='hidden xl:block'>
      <div className='sticky top-22 space-y-3 border-l border-white/[0.07] pl-4'>
        <div className='font-mono text-[10px] font-medium tracking-[0.16em] text-zinc-500 uppercase'>
          {t('docs.toc.title')}
        </div>
        <ul className='space-y-2 text-xs'>
          {subsections.map((sub) => {
            const isActive = sub.id === activeId;
            return (
              <li key={sub.id}>
                <a
                  href={`#${sub.id}`}
                  aria-current={isActive ? 'location' : undefined}
                  className={cn(
                    'block rounded py-0.5 transition-colors focus-visible:ring-2 focus-visible:ring-amber-300/80 focus-visible:outline-none',
                    isActive
                      ? 'font-medium text-amber-200'
                      : 'text-zinc-400 hover:text-amber-100'
                  )}
                >
                  {sub.heading}
                </a>
              </li>
            );
          })}
        </ul>
      </div>
    </aside>
  );
}
