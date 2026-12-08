import type { Metadata } from 'next';
import { LocaleProvider } from '@/components/i18n/locale-provider';
import { DocsShell } from '@/components/docs/docs-shell';
import { getDocPage } from '@/lib/docs-content';
import { normalizeLocale } from '@/lib/i18n/config';
import { getLocale, getServerT } from '@/lib/i18n/server';
import { hasInsforgeSessionCookie } from '@/lib/insforge-server';

const DEFAULT_ORIGIN = process.env.NEXT_PUBLIC_APP_URL || 'https://devsecops-hub-beta.vercel.app';

export async function generateMetadata({
  searchParams
}: {
  searchParams: Promise<{ lang?: string }>;
}): Promise<Metadata> {
  const [sp, cookieLocale, t] = await Promise.all([searchParams, getLocale(), getServerT()]);
  const locale = sp.lang === 'en' || sp.lang === 'id' ? normalizeLocale(sp.lang) : cookieLocale;
  const intro = getDocPage('introduction', locale, DEFAULT_ORIGIN);
  const title = intro ? `${intro.title} | ${t('docs.meta.pageTitleSuffix')}` : t('docs.meta.title');
  const description = intro?.summary ?? t('docs.meta.description');
  const baseUrl = DEFAULT_ORIGIN.replace(/\/$/, '');

  return {
    title,
    description,
    alternates: {
      canonical: `${baseUrl}/docs`,
      languages: {
        en: `${baseUrl}/docs?lang=en`,
        id: `${baseUrl}/docs?lang=id`,
        'x-default': `${baseUrl}/docs`
      }
    }
  };
}

export default async function DocsIndexPage({
  searchParams
}: {
  searchParams: Promise<{ lang?: string }>;
}) {
  const [sp, cookieLocale, hasSession] = await Promise.all([
    searchParams,
    getLocale(),
    hasInsforgeSessionCookie()
  ]);
  const locale = sp.lang === 'en' || sp.lang === 'id' ? normalizeLocale(sp.lang) : cookieLocale;
  return (
    <LocaleProvider initialLocale={locale}>
      <DocsShell activeSlug='introduction' origin={DEFAULT_ORIGIN} isAuthenticated={hasSession} />
    </LocaleProvider>
  );
}
