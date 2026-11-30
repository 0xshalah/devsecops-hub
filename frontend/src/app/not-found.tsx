import Link from 'next/link';
import { IconArrowRight, IconHome } from '@tabler/icons-react';
import { AuthShell } from '@/components/landing/auth-shell';
import { SpecularButton } from '@/components/landing/glass-primitives';
import { getServerT } from '@/lib/i18n/server';

export default async function NotFound() {
  const t = await getServerT();
  return (
    <AuthShell
      eyebrow={t('misc.notFound.eyebrow')}
      title={t('misc.notFound.title')}
      description={t('misc.notFound.description')}
      tone='rose'
      footer={
        <div className='flex items-center justify-between font-[family-name:var(--font-jetbrains-mono)] text-[11px] text-zinc-400'>
          <span>{t('misc.notFound.footer.routing')}</span>
          <Link
            href='/login'
            className='rounded text-amber-200 transition-colors hover:text-amber-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
          >
            {t('misc.notFound.signIn')}
          </Link>
        </div>
      }
    >
      <div className='space-y-4'>
        <div className='rounded-xl border border-white/[0.08] bg-black/45 p-4 font-[family-name:var(--font-jetbrains-mono)] text-xs text-zinc-300'>
          <div className='text-[10px] tracking-[0.16em] text-zinc-500 uppercase'>
            {t('misc.notFound.statusCode')}
          </div>
          <div className='mt-1 font-[family-name:var(--font-outfit)] text-4xl font-semibold tracking-[-0.03em] text-zinc-100 tabular-nums'>
            404
          </div>
        </div>

        <div className='flex flex-col gap-2.5 sm:flex-row'>
          <SpecularButton href='/' className='flex-1 text-sm'>
            <IconHome className='h-4 w-4' />
            <span>{t('misc.notFound.returnHome')}</span>
          </SpecularButton>
          <Link
            href='/dashboard/overview'
            className='inline-flex min-h-[44px] flex-1 items-center justify-center gap-1.5 rounded-xl border border-white/[0.12] bg-white/[0.03] px-4 text-sm font-medium text-zinc-200 transition-colors hover:border-amber-300/40 hover:text-amber-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
          >
            <span>{t('misc.notFound.openConsole')}</span>
            <IconArrowRight className='h-4 w-4' />
          </Link>
        </div>
      </div>
    </AuthShell>
  );
}
