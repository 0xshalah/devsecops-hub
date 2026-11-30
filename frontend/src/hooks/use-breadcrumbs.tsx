'use client';

import { usePathname } from 'next/navigation';
import { useMemo } from 'react';
import { useI18n } from '@/components/i18n/locale-provider';
import type { DictKey } from '@/lib/i18n/config';

// Route segment -> i18n key. Unknown segments fall back to a capitalized slug.
const segmentKeys: Record<string, DictKey> = {
  dashboard: 'breadcrumb.dashboard',
  overview: 'breadcrumb.overview',
  services: 'breadcrumb.services',
  'scan-runs': 'breadcrumb.scanRuns',
  runs: 'breadcrumb.runs',
  findings: 'breadcrumb.findings',
  'supply-chain': 'breadcrumb.supplyChain',
  'policy-gates': 'breadcrumb.policyGates',
  evidence: 'breadcrumb.evidence',
  connectors: 'breadcrumb.connectors',
  'mcp-tokens': 'breadcrumb.mcpTokens',
  'audit-logs': 'breadcrumb.auditLogs',
  workspaces: 'breadcrumb.workspaces',
  profile: 'breadcrumb.profile',
  settings: 'breadcrumb.settings',
  docs: 'breadcrumb.docs',
  login: 'breadcrumb.login',
  register: 'breadcrumb.register',
  setup: 'breadcrumb.setup'
};

export function useBreadcrumbs() {
  const pathname = usePathname();
  const { t } = useI18n();

  const breadcrumbs = useMemo(() => {
    const segments = pathname.split('/').filter(Boolean);
    return segments.map((segment, index) => {
      const path = `/${segments.slice(0, index + 1).join('/')}`;
      const key = segmentKeys[segment];
      return {
        title: key ? t(key) : segment.charAt(0).toUpperCase() + segment.slice(1),
        link: path
      };
    });
  }, [pathname, t]);

  return breadcrumbs;
}
