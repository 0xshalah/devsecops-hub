import { Suspense } from 'react';
import { cookies } from 'next/headers';
import { LocaleProvider } from '@/components/i18n/locale-provider';
import { LOCALE_COOKIE, normalizeLocale } from '@/lib/i18n/config';
import { getServerT } from '@/lib/i18n/server';
import { LoginView } from './login-view';

export default async function LoginPage() {
  const [cookieStore, t] = await Promise.all([cookies(), getServerT()]);
  const locale = normalizeLocale(cookieStore.get(LOCALE_COOKIE)?.value);

  return (
    <LocaleProvider initialLocale={locale}>
      <Suspense
        fallback={
          <div className='flex min-h-screen items-center justify-center bg-[#07090D] font-mono text-xs text-zinc-400'>
            {t('auth.loading')}
          </div>
        }
      >
        <LoginView />
      </Suspense>
    </LocaleProvider>
  );
}
