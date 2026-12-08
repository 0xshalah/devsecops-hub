'use client';

import { Fragment, useState } from 'react';
import Link from 'next/link';
import { IconAlertTriangle, IconCheck, IconCopy, IconInfoCircle } from '@tabler/icons-react';
import type { DocBlock, DocCalloutKind } from '@/lib/docs/types';
import { cn } from '@/lib/utils';

const INLINE_TOKEN_RE = /(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\))/g;

export function InlineMarkdown({ text }: { text: string }) {
  const parts = text.split(INLINE_TOKEN_RE);
  return (
    <>
      {parts.map((part, idx) => {
        if (!part) return null;
        if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
          return (
            <code
              key={idx}
              className='rounded bg-white/[0.06] px-1.5 py-0.5 font-mono text-[12px] break-all text-amber-200/95'
            >
              {part.slice(1, -1)}
            </code>
          );
        }
        if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
          return (
            <strong key={idx} className='font-semibold text-zinc-100'>
              {part.slice(2, -2)}
            </strong>
          );
        }
        const linkMatch = part.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
        if (linkMatch) {
          const [, label, href] = linkMatch;
          const isExternal = href.startsWith('http://') || href.startsWith('https://');
          if (isExternal) {
            return (
              <a
                key={idx}
                href={href}
                target='_blank'
                rel='noopener noreferrer'
                className='text-amber-200 underline underline-offset-4 hover:text-amber-100'
              >
                {label}
              </a>
            );
          }
          return (
            <Link
              key={idx}
              href={href}
              className='text-amber-200 underline underline-offset-4 hover:text-amber-100'
            >
              {label}
            </Link>
          );
        }
        return <Fragment key={idx}>{part}</Fragment>;
      })}
    </>
  );
}

function CodeBlockCard({
  label,
  code,
  copyLabel,
  copiedLabel
}: {
  label: string;
  code: string;
  copyLabel: string;
  copiedLabel: string;
}) {
  const [copied, setCopied] = useState(false);

  function handleCopy() {
    void navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  return (
    <div className='my-4 max-w-full overflow-hidden rounded-xl border border-white/[0.08] bg-[#0B0E14]'>
      <div className='flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.07] bg-white/[0.02] px-3.5 py-2'>
        <span className='min-w-0 font-mono text-[11px] break-words text-zinc-400'>{label}</span>
        <button
          type='button'
          onClick={handleCopy}
          className='inline-flex shrink-0 cursor-pointer items-center gap-1 rounded-md border border-white/[0.09] bg-white/[0.03] px-2 py-1 font-mono text-[11px] text-zinc-300 transition-colors hover:border-amber-300/40 hover:text-amber-200 focus-visible:ring-2 focus-visible:ring-amber-300/80 focus-visible:outline-none'
        >
          {copied ? (
            <>
              <IconCheck className='h-3 w-3 text-emerald-400' aria-hidden='true' />
              <span>{copiedLabel}</span>
            </>
          ) : (
            <>
              <IconCopy className='h-3 w-3' aria-hidden='true' />
              <span>{copyLabel}</span>
            </>
          )}
        </button>
      </div>
      <pre className='overflow-x-auto p-4 font-mono text-xs leading-relaxed text-zinc-200'>
        <code>{code}</code>
      </pre>
    </div>
  );
}

function calloutClasses(kind: DocCalloutKind): string {
  if (kind === 'caution') return 'border-rose-400/30 bg-rose-400/[0.06] text-rose-100';
  if (kind === 'warning') return 'border-amber-400/30 bg-amber-400/[0.06] text-amber-100';
  if (kind === 'important') return 'border-sky-400/30 bg-sky-400/[0.06] text-sky-100';
  return 'border-white/[0.12] bg-white/[0.03] text-zinc-200';
}

export function DocsMarkdownBlocks({
  subsectionId,
  blocks,
  copyLabel = 'Copy',
  copiedLabel = 'Copied!'
}: {
  subsectionId: string;
  blocks: DocBlock[];
  copyLabel?: string;
  copiedLabel?: string;
}) {
  return (
    <>
      {blocks.map((block, bIdx) => {
        const key = `${subsectionId}-b-${bIdx}`;
        switch (block.type) {
          case 'subheading':
            return (
              <h3 key={key} className='pt-2 text-base font-semibold tracking-tight text-zinc-100'>
                <InlineMarkdown text={block.text} />
              </h3>
            );
          case 'paragraph':
            return (
              <p key={key} className='text-sm leading-relaxed break-words text-zinc-300'>
                <InlineMarkdown text={block.text} />
              </p>
            );
          case 'list': {
            const ListTag = block.ordered ? 'ol' : 'ul';
            return (
              <ListTag
                key={key}
                className={cn(
                  'space-y-2 pl-5 text-sm leading-relaxed break-words text-zinc-300',
                  block.ordered ? 'list-decimal' : 'list-disc'
                )}
              >
                {block.items.map((item, iIdx) => (
                  <li key={`${key}-i-${iIdx}`}>
                    <InlineMarkdown text={item} />
                  </li>
                ))}
              </ListTag>
            );
          }
          case 'callout':
            return (
              <div
                key={key}
                className={cn(
                  'flex items-start gap-2.5 rounded-xl border px-4 py-3 text-xs leading-relaxed break-words',
                  calloutClasses(block.kind)
                )}
              >
                {block.kind === 'warning' || block.kind === 'caution' ? (
                  <IconAlertTriangle className='mt-0.5 h-4 w-4 shrink-0' aria-hidden='true' />
                ) : (
                  <IconInfoCircle className='mt-0.5 h-4 w-4 shrink-0' aria-hidden='true' />
                )}
                <div className='min-w-0'>
                  <InlineMarkdown text={block.text} />
                </div>
              </div>
            );
          case 'table':
            return (
              <div
                key={key}
                className='max-w-full overflow-x-auto rounded-xl border border-white/[0.08] bg-[#0B0E14]'
              >
                <table className='w-full min-w-[520px] text-left text-xs'>
                  <thead className='border-b border-white/[0.08] bg-white/[0.03] font-mono text-[11px] text-zinc-300 uppercase'>
                    <tr>
                      {block.headers.map((h, hIdx) => (
                        <th key={`${key}-h-${hIdx}`} className='px-3.5 py-2.5 font-medium'>
                          <InlineMarkdown text={h} />
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className='divide-y divide-white/[0.06] text-zinc-300'>
                    {block.rows.map((row, rIdx) => (
                      <tr key={`${key}-r-${rIdx}`} className='hover:bg-white/[0.02]'>
                        {row.map((cell, cIdx) => (
                          <td
                            key={`${key}-r-${rIdx}-c-${cIdx}`}
                            className={cn(
                              'px-3.5 py-2.5 align-top leading-relaxed',
                              cIdx === 0 && 'font-medium text-amber-200/90'
                            )}
                          >
                            <InlineMarkdown text={cell} />
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          case 'code':
            return (
              <CodeBlockCard
                key={key}
                label={block.label}
                code={block.code}
                copyLabel={copyLabel}
                copiedLabel={copiedLabel}
              />
            );
        }
      })}
    </>
  );
}
