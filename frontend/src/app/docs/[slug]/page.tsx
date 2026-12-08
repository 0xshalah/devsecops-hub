import { notFound } from 'next/navigation';
import type { Metadata } from 'next';
import { DocsShell } from '@/components/docs/docs-shell';
import { getDocManifestSlugs, getDocPage } from '@/lib/docs-content';

export const dynamic = 'force-static';

const DEFAULT_ORIGIN = process.env.NEXT_PUBLIC_APP_URL || 'https://devsecops-hub-beta.vercel.app';

export function generateStaticParams() {
  return getDocManifestSlugs().map((slug) => ({ slug }));
}

export async function generateMetadata({
  params
}: {
  params: Promise<{ slug: string }>;
}): Promise<Metadata> {
  const { slug } = await params;
  const match = getDocPage(slug, 'en', DEFAULT_ORIGIN);
  if (!match) {
    return { title: 'Documentation | DevSecOps Hub' };
  }
  return {
    title: `${match.title} | DevSecOps Hub Docs`,
    description: match.summary
  };
}

export default async function DocsSectionPage({
  params
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  const matched = getDocPage(slug, 'en', DEFAULT_ORIGIN);
  if (!matched) {
    notFound();
  }
  return <DocsShell activeSlug={matched.slug} origin={DEFAULT_ORIGIN} isAuthenticated={false} />;
}
