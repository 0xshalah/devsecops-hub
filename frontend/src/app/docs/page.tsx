import type { Metadata } from 'next';
import { DocsShell } from '@/components/docs/docs-shell';

export const metadata: Metadata = {
  title: 'Documentation | DevSecOps Hub',
  description:
    'Agent-native documentation for DevSecOps Hub: MCP server integration, fail-closed CI policy gates, SARIF 2.1.0, CycloneDX/SPDX SBOM, Cosign v3, and RBAC.'
};

export default function DocsIndexPage() {
  const defaultOrigin = process.env.NEXT_PUBLIC_APP_URL || 'https://devsecops-hub-beta.vercel.app';
  return <DocsShell activeSlug='introduction' origin={defaultOrigin} isAuthenticated={false} />;
}
