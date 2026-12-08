import Link from 'next/link';
import { IconArrowLeft, IconBook, IconShieldLock } from '@tabler/icons-react';
import { getServerT } from '@/lib/i18n/server';

export default async function DocsNotFoundPage() {
  const t = await getServerT();

  return (
    <div className='flex min-h-screen flex-col items-center justify-center bg-[#07090D] px-4 text-center text-zinc-100'>
      <div className='max-w-md space-y-5 rounded-2xl border border-white/[0.08] bg-[#0B0E14] p-8 shadow-2xl'>
        <div className='mx-auto flex h-12 w-12 items-center justify-center rounded-xl border border-amber-300/30 bg-amber-300/10 text-amber-200'>
          <IconShieldLock className='h-6 w-6' aria-hidden='true' />
        </div>
        <div className='space-y-2'>
          <p className='font-mono text-xs tracking-[0.18em] text-amber-200/80 uppercase'>
            {t('docs.notFound.eyebrow')}
          </p>
          <h1 className='text-2xl font-semibold tracking-tight text-zinc-50'>
            {t('docs.notFound.title')}
          </h1>
          <p className='text-sm leading-relaxed text-zinc-400'>
            {t('docs.notFound.description')}
          </p>
        </div>
        <Link
          href='/docs'
          className='inline-flex items-center gap-2 rounded-lg border border-amber-300/35 bg-amber-300/10 px-4 py-2 text-xs font-medium text-amber-100 transition-colors hover:bg-amber-300/20 focus-visible:ring-2 focus-visible:ring-amber-300/80 focus-visible:outline-none'
        >
          <IconArrowLeft className='h-3.5 w-3.5' aria-hidden='true' />
          <IconBook className='h-3.5 w-3.5' aria-hidden='true' />
          <span>{t('docs.notFound.backHome')}</span>
        </Link>
      </div>
    </div>
  );
}
