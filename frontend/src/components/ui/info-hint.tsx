'use client';

import { IconInfoCircle } from '@tabler/icons-react';

export function InfoHint({ text, label = 'More information' }: { text: string; label?: string }) {
  return (
    <span className='group/hint relative inline-flex items-center align-middle'>
      <button
        type='button'
        aria-label={label}
        onClick={(e) => e.stopPropagation()}
        className='text-muted-foreground hover:text-foreground focus-visible:ring-ring inline-flex cursor-help items-center rounded-full p-0.5 focus-visible:ring-2 focus-visible:outline-none'
      >
        <IconInfoCircle className='h-3.5 w-3.5' />
      </button>
      <span
        role='tooltip'
        className='bg-popover text-popover-foreground border-border pointer-events-none invisible absolute bottom-full left-1/2 z-50 mb-1.5 w-60 -translate-x-1/2 rounded-lg border px-2.5 py-1.5 text-[11px] leading-relaxed font-normal normal-case shadow-md opacity-0 transition-opacity group-hover/hint:visible group-hover/hint:opacity-100 group-focus-within/hint:visible group-focus-within/hint:opacity-100'
      >
        {text}
      </span>
    </span>
  );
}
