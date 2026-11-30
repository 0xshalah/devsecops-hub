import type { Metadata } from 'next';
import { cookies } from 'next/headers';
import { LocaleProvider } from '@/components/i18n/locale-provider';
import { LandingPage } from '@/components/landing/landing-page';
import { hasInsforgeSessionCookie } from '@/lib/insforge-server';
import { LOCALE_COOKIE, normalizeLocale } from '@/lib/i18n/config';
import { getServerT } from '@/lib/i18n/server';

export async function generateMetadata(): Promise<Metadata> {
  const t = await getServerT();
  return {
    title: { absolute: t('meta.landing.title') },
    description: t('meta.landing.description')
  };
}

export default async function Page() {
  const [hasSession, cookieStore] = await Promise.all([hasInsforgeSessionCookie(), cookies()]);
  const allowSelfSignup = process.env.NEXT_PUBLIC_ALLOW_SELF_SIGNUP === 'true';
  const locale = normalizeLocale(cookieStore.get(LOCALE_COOKIE)?.value);
  return (
    <LocaleProvider initialLocale={locale}>
      <LandingPage isAuthenticated={hasSession} allowSelfSignup={allowSelfSignup} />
    </LocaleProvider>
  );
}
