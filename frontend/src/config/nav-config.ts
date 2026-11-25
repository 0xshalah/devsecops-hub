import { NavGroup } from '@/types';

/**
 * DevSecOps Hub navigation configuration (drives both collapsible sidebar and Ctrl+K KBar).
 */
export const navGroups: NavGroup[] = [
  {
    label: 'Security Posture',
    items: [
      {
        title: 'Overview KPI',
        requiredPermission: 'metrics:read',
        url: '/dashboard/overview',
        icon: 'dashboard',
        isActive: false,
        shortcut: ['g', 'o'],
        items: []
      },
      {
        title: 'Services',
        requiredPermission: 'metrics:read',
        url: '/dashboard/services',
        icon: 'workspace',
        isActive: false,
        shortcut: ['g', 's'],
        items: []
      },
      {
        title: 'Scan Runs',
        requiredPermission: 'scans:read',
        url: '/dashboard/scan-runs',
        icon: 'kanban',
        isActive: false,
        shortcut: ['g', 'r'],
        items: []
      },
      {
        title: 'Findings',
        requiredPermission: 'findings:read',
        url: '/dashboard/findings',
        icon: 'pro',
        isActive: false,
        shortcut: ['g', 'f'],
        items: [
          {
            title: 'All Findings',
            url: '/dashboard/findings',
            icon: 'pro'
          },
          {
            title: 'Open KEV Findings',
            url: '/dashboard/findings?status=open&kev_only=true',
            icon: 'pro',
            shortcut: ['f', 'k']
          },
          {
            title: 'SLA Overdue Findings',
            url: '/dashboard/findings?status=open&sla_overdue=true',
            icon: 'pro',
            shortcut: ['f', 's']
          },
          {
            title: 'Old Backlog (90+ days)',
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
    items: [
      {
        title: 'Supply Chain',
        requiredPermission: 'sbom:read',
        url: '/dashboard/supply-chain',
        icon: 'product',
        isActive: false,
        shortcut: ['g', 'b'],
        items: []
      },
      {
        title: 'Policy Gates',
        requiredPermission: 'policies:read',
        url: '/dashboard/policy-gates',
        icon: 'forms',
        isActive: false,
        shortcut: ['g', 'p'],
        items: []
      },
      {
        title: 'Evidence Reports',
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
    items: [
      {
        title: 'CI Connectors',
        requiredPermission: 'connectors:read',
        url: '/dashboard/connectors',
        icon: 'code',
        isActive: false,
        shortcut: ['g', 'c'],
        items: []
      },
      {
        title: 'MCP & API Tokens',
        requiredPermission: 'connectors:write',
        url: '/dashboard/mcp-tokens',
        icon: 'sparkles',
        isActive: false,
        shortcut: ['g', 'm'],
        items: []
      },
      {
        title: 'Audit Logs',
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
    items: [
      {
        title: 'Workspaces',
        url: '/dashboard/workspaces',
        icon: 'teams',
        isActive: false,
        items: []
      },
      {
        title: 'Profile',
        url: '/dashboard/profile',
        icon: 'profile',
        isActive: false,
        items: []
      },
      {
        title: 'Settings',
        requiredPermission: 'settings:read',
        url: '/dashboard/settings',
        icon: 'settings',
        isActive: false,
        shortcut: ['s', 't'],
        items: []
      },
      {
        title: 'Documentation',
        url: '/docs',
        icon: 'bookOpen',
        isActive: false,
        shortcut: ['g', 'd'],
        items: []
      }
    ]
  }
];
