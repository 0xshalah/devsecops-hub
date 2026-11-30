'use client';

import type React from 'react';
import Link from 'next/link';
import { IconArrowLeft, IconShieldLock } from '@tabler/icons-react';
import { useOptionalI18n } from '@/components/i18n/locale-provider';
import {
  DotGridBackground,
  ObsidianGrainOverlay,
  RadarBackground
} from './backgrounds-and-motion';
import { GlassSurface } from './glass-primitives';
import { cn } from '@/lib/utils';

interface AuthShellProps {
  eyebrow: string;
  title: string;
  description: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
  headerActions?: React.ReactNode;
  maxWidthClassName?: string;
  tone?: 'neutral' | 'emerald' | 'rose';
}

export function AuthShell({
  eyebrow,
  title,
  description,
  children,
  footer,
  headerActions,
  maxWidthClassName = 'max-w-md',
  tone = 'neutral'
}: AuthShellProps) {
  const { t } = useOptionalI18n();

  return (
    <div className='relative flex min-h-screen flex-col overflow-x-clip bg-[#07090D] text-zinc-100 selection:bg-amber-200/20 selection:text-amber-100'>
      <ObsidianGrainOverlay />
      <RadarBackground subtle />
      <DotGridBackground className='opacity-[0.14]' />

      {/* Minimal Editorial Header */}
      <header className='relative z-20 mx-auto flex w-full max-w-6xl items-center justify-between gap-3 px-4 py-5 sm:px-6'>
        <Link
          href='/'
          className='inline-flex min-h-[44px] items-center gap-2.5 rounded-lg px-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
        >
          <span className='flex h-8 w-8 items-center justify-center rounded-lg border border-amber-300/30 bg-amber-300/10 text-amber-200'>
            <IconShieldLock className='h-4 w-4' />
          </span>
          <span className='font-[family-name:var(--font-outfit)] text-sm font-semibold tracking-tight text-zinc-50'>
            DevSecOps Hub
          </span>
        </Link>

        <div className='flex items-center gap-2'>
          {headerActions}
          <Link
            href='/'
            aria-label={t('auth.shell.backHome')}
            className='inline-flex min-h-[44px] items-center gap-1.5 rounded-lg px-3 text-xs font-medium text-zinc-300 transition-colors hover:text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
          >
            <IconArrowLeft className='h-3.5 w-3.5' />
            <span className='hidden sm:inline'>{t('auth.shell.backHome')}</span>
          </Link>
        </div>
      </header>

      {/* Centered Liquid Glass Surface */}
      <main className='relative z-20 flex flex-1 items-center justify-center px-4 py-10 sm:px-6'>
        <div className={cn('w-full', maxWidthClassName)}>
          <GlassSurface
            borderRadius={24}
            intensity={7}
            tone={tone}
            className='p-6 sm:p-8'
          >
            <div className='inline-flex items-center gap-2.5 font-[family-name:var(--font-jetbrains-mono)] text-[10px] tracking-[0.2em] text-amber-200/90 uppercase'>
              <span className='h-px w-5 bg-amber-300/60' />
              <span>{eyebrow}</span>
            </div>

            <h1 className='mt-3.5 font-[family-name:var(--font-outfit)] text-2xl font-semibold tracking-[-0.03em] text-zinc-50 sm:text-[1.75rem]'>
              {title}
            </h1>
            <p className='mt-2 text-xs leading-relaxed text-zinc-300 sm:text-sm'>
              {description}
            </p>

            <div className='mt-6'>{children}</div>

            {footer && (
              <div className='mt-6 border-t border-white/[0.07] pt-5'>
                {footer}
              </div>
            )}
          </GlassSurface>
        </div>
      </main>

      {/* Minimal Security Footer */}
      <footer className='relative z-20 mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-2 px-4 py-5 font-[family-name:var(--font-jetbrains-mono)] text-[10px] text-zinc-500 sm:px-6'>
        <span>{t('auth.shell.footer.controlPlane')}</span>
        <span>{t('auth.shell.footer.session')}</span>
      </footer>
    </div>
  );
}
