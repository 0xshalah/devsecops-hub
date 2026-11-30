'use client';

import { IconLanguage } from '@tabler/icons-react';
import { useI18n } from '@/components/i18n/locale-provider';
import { cn } from '@/lib/utils';

type LocaleToggleProps = {
  variant?: 'header' | 'landing';
  className?: string;
};

export function LocaleToggle({ variant = 'header', className }: LocaleToggleProps) {
  const { locale, toggleLocale, t } = useI18n();
  const nextLocale = locale === 'id' ? 'en' : 'id';
  const label = locale.toUpperCase();
  const ariaLabel = nextLocale === 'id' ? t('common.language.switchToId') : t('common.language.switchToEn');

  if (variant === 'landing') {
    return (
      <button
        type='button'
        onClick={toggleLocale}
        aria-label={ariaLabel}
        title={ariaLabel}
        data-testid='locale-toggle'
        className={cn(
          'inline-flex h-11 cursor-pointer items-center gap-1.5 rounded-xl border border-white/[0.1] bg-white/[0.03] px-3 text-zinc-300 transition-colors hover:border-white/[0.2] hover:text-zinc-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80',
          className
        )}
      >
        <IconLanguage className='h-4 w-4' aria-hidden='true' />
        <span className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] font-medium tracking-[0.12em]'>
          {label}
        </span>
      </button>
    );
  }

  return (
    <button
      type='button'
      onClick={toggleLocale}
      aria-label={ariaLabel}
      title={ariaLabel}
      data-testid='locale-toggle'
      className={cn(
        'hover:bg-accent hover:text-accent-foreground focus-visible:ring-ring inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-md px-2 text-xs font-medium transition-colors focus-visible:ring-2 focus-visible:outline-none',
        className
      )}
    >
      <IconLanguage className='size-4' aria-hidden='true' />
      <span className='tabular-nums'>{label}</span>
    </button>
  );
}
