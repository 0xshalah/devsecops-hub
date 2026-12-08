import { notFound } from 'next/navigation';
import type { Metadata } from 'next';
import { LocaleProvider } from '@/components/i18n/locale-provider';
import { DocsShell } from '@/components/docs/docs-shell';
import { getDocPage } from '@/lib/docs-content';
import { normalizeLocale } from '@/lib/i18n/config';
import { getLocale, getServerT } from '@/lib/i18n/server';
import { hasInsforgeSessionCookie } from '@/lib/insforge-server';

const DEFAULT_ORIGIN = process.env.NEXT_PUBLIC_APP_URL || 'https://devsecops-hub-beta.vercel.app';

export async function generateMetadata({
  params,
  searchParams
}: {
  params: Promise<{ slug: string }>;
  searchParams: Promise<{ lang?: string }>;
}): Promise<Metadata> {
  const [{ slug }, sp, cookieLocale, t] = await Promise.all([
    params,
    searchParams,
    getLocale(),
    getServerT()
  ]);
  const locale = sp.lang === 'en' || sp.lang === 'id' ? normalizeLocale(sp.lang) : cookieLocale;
  const match = getDocPage(slug, locale, DEFAULT_ORIGIN);
  if (!match) {
    return { title: t('docs.meta.title') };
  }
  const baseUrl = DEFAULT_ORIGIN.replace(/\/$/, '');
  return {
    title: `${match.title} | ${t('docs.meta.pageTitleSuffix')}`,
    description: match.summary,
    alternates: {
      canonical: `${baseUrl}/docs/${match.slug}`,
      languages: {
        en: `${baseUrl}/docs/${match.slug}?lang=en`,
        id: `${baseUrl}/docs/${match.slug}?lang=id`,
        'x-default': `${baseUrl}/docs/${match.slug}`
      }
    }
  };
}

export default async function DocsSectionPage({
  params,
  searchParams
}: {
  params: Promise<{ slug: string }>;
  searchParams: Promise<{ lang?: string }>;
}) {
  const [{ slug }, sp, cookieLocale, hasSession] = await Promise.all([
    params,
    searchParams,
    getLocale(),
    hasInsforgeSessionCookie()
  ]);
  const locale = sp.lang === 'en' || sp.lang === 'id' ? normalizeLocale(sp.lang) : cookieLocale;
  const matched = getDocPage(slug, locale, DEFAULT_ORIGIN);
  if (!matched) {
    notFound();
  }
  return (
    <LocaleProvider initialLocale={locale}>
      <DocsShell activeSlug={matched.slug} origin={DEFAULT_ORIGIN} isAuthenticated={hasSession} />
    </LocaleProvider>
  );
}
