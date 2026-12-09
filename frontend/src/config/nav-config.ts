import { NavGroup } from '@/types';

/**
 * DevSecOps Hub navigation configuration (drives both collapsible sidebar and Ctrl+K KBar).
 */
export const navGroups: NavGroup[] = [
  {
    label: 'Security Posture',
    labelKey: 'nav.group.securityPosture',
    items: [
      {
        title: 'Overview KPI',
        titleKey: 'nav.overview',
        requiredPermission: 'metrics:read',
        url: '/dashboard/overview',
        icon: 'dashboard',
        isActive: false,
        shortcut: ['g', 'o'],
        items: []
      },
      {
        title: 'Services',
        titleKey: 'nav.services',
        requiredPermission: 'metrics:read',
        url: '/dashboard/services',
        icon: 'workspace',
        isActive: false,
        shortcut: ['g', 's'],
        items: []
      },
      {
        title: 'CI Builds',
        titleKey: 'nav.builds',
        requiredPermission: 'scans:read',
        url: '/dashboard/builds',
        icon: 'kanban',
        isActive: false,
        shortcut: ['g', 'b'],
        items: []
      },
      {
        title: 'Scan Runs',
        titleKey: 'nav.scanRuns',
        requiredPermission: 'scans:read',
        url: '/dashboard/scan-runs',
        icon: 'kanban',
        isActive: false,
        shortcut: ['g', 'r'],
        items: []
      },
      {
        title: 'Findings',
        titleKey: 'nav.findings',
        requiredPermission: 'findings:read',
        url: '/dashboard/findings',
        icon: 'pro',
        isActive: false,
        shortcut: ['g', 'f'],
        items: [
          {
            title: 'All Findings',
            titleKey: 'nav.findings.all',
            url: '/dashboard/findings',
            icon: 'pro'
          },
          {
            title: 'Open KEV Findings',
            titleKey: 'nav.findings.kev',
            url: '/dashboard/findings?status=open&kev_only=true',
            icon: 'pro',
            shortcut: ['f', 'k']
          },
          {
            title: 'SLA Overdue Findings',
            titleKey: 'nav.findings.sla',
            url: '/dashboard/findings?status=open&sla_overdue=true',
            icon: 'pro',
            shortcut: ['f', 's']
          },
          {
            title: 'Old Backlog (90+ days)',
            titleKey: 'nav.findings.backlog',
            url: '/dashboard/findings?status=open&age_bucket=90_plus_d',
            icon: 'pro',
            shortcut: ['f', 'o']
          }
        ]
      }
    ]
  },
  {
    label: 'Governance & Supply Chain',
    labelKey: 'nav.group.governance',
    items: [
      {
        title: 'Supply Chain',
        titleKey: 'nav.supplyChain',
        requiredPermission: 'sbom:read',
        url: '/dashboard/supply-chain',
        icon: 'product',
        isActive: false,
        shortcut: ['g', 'b'],
        items: []
      },
      {
        title: 'Policy Gates',
        titleKey: 'nav.policyGates',
        requiredPermission: 'policies:read',
        url: '/dashboard/policy-gates',
        icon: 'forms',
        isActive: false,
        shortcut: ['g', 'p'],
        items: []
      },
      {
        title: 'Evidence Reports',
        titleKey: 'nav.evidence',
        requiredPermission: 'evidence:export',
        url: '/dashboard/evidence',
        icon: 'billing',
        isActive: false,
        shortcut: ['g', 'e'],
        items: []
      }
    ]
  },
  {
    label: 'Integrations & AI',
    labelKey: 'nav.group.integrations',
    items: [
      {
        title: 'CI Connectors',
        titleKey: 'nav.connectors',
        requiredPermission: 'connectors:read',
        url: '/dashboard/connectors',
        icon: 'code',
        isActive: false,
        shortcut: ['g', 'c'],
        items: []
      },
      {
        title: 'MCP & API Tokens',
        titleKey: 'nav.mcpTokens',
        requiredPermission: 'connectors:write',
        url: '/dashboard/mcp-tokens',
        icon: 'sparkles',
        isActive: false,
        shortcut: ['g', 'm'],
        items: []
      },
      {
        title: 'Audit Logs',
        titleKey: 'nav.auditLogs',
        requiredPermission: 'audit:read',
        url: '/dashboard/audit-logs',
        icon: 'notification',
        isActive: false,
        shortcut: ['g', 'a'],
        items: []
      }
    ]
  },
  {
    label: 'Workspace',
    labelKey: 'nav.group.workspace',
    items: [
      {
        title: 'Trash',
        titleKey: 'nav.trash',
        requiredPermission: 'records:delete',
        url: '/dashboard/trash',
        icon: 'trash',
        isActive: false,
        items: []
      },
      {
        title: 'Notifications',
        titleKey: 'nav.notifications',
        url: '/dashboard/notifications',
        icon: 'notification',
        isActive: false,
        items: []
      },
      {
        title: 'Workspaces',
        titleKey: 'nav.workspaces',
        url: '/dashboard/workspaces',
        icon: 'teams',
        isActive: false,
        items: []
      },
      {
        title: 'Profile',
        titleKey: 'nav.profile',
        url: '/dashboard/profile',
        icon: 'profile',
        isActive: false,
        items: []
      },
      {
        title: 'Platform Controls',
        titleKey: 'nav.platform',
        requiredPermission: 'settings:read',
        url: '/dashboard/platform',
        icon: 'settings',
        isActive: false,
        shortcut: ['g', 'p'],
        items: []
      },
      {
        title: 'Settings',
        titleKey: 'nav.settings',
        requiredPermission: 'settings:read',
        url: '/dashboard/settings',
        icon: 'settings',
        isActive: false,
        shortcut: ['s', 't'],
        items: []
      },
      {
        title: 'Documentation',
        titleKey: 'nav.documentation',
        url: '/docs',
        icon: 'bookOpen',
        isActive: false,
        shortcut: ['g', 'd'],
        items: []
      }
    ]
  }
];
