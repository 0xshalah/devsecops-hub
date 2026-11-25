'use client';
import { navGroups } from '@/config/nav-config';
import { type Action, KBarAnimator, KBarPortal, KBarPositioner, KBarProvider, KBarSearch } from 'kbar';
import { Kbd } from '@/components/ui/kbd';
import { useRouter } from 'next/navigation';
import { useMemo } from 'react';
import RenderResults from './render-result';
import useThemeSwitching from './use-theme-switching';
import { toast } from 'sonner';
import { downloadEvidenceReport } from '@/components/evidence-export-menu';
import { useFilteredNavGroups } from '@/hooks/use-nav';
import { logoutClient } from '@/lib/auth-client';
import { buildMasterPrompt } from '@/lib/docs-content';
import { useGuidedTour } from '@/components/onboarding/tour-context';
import { usePermissions } from '@/lib/permissions';

export default function KBar({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const filteredGroups = useFilteredNavGroups(navGroups);
  const { can, me } = usePermissions();
  const { startTour } = useGuidedTour();

  // These action are for the navigation
  const actions = useMemo(() => {
    // Define navigateTo inside the useMemo callback to avoid dependency array issues
    const navigateTo = (url: string) => {
      router.push(url);
    };

    const allItems = filteredGroups.flatMap((group) => group.items);

    const navActions: Action[] = allItems.flatMap((navItem) => {
      // Only include base action if the navItem has a real URL and is not just a container
      const baseAction =
        navItem.url !== '#'
          ? {
              id: `${navItem.title.toLowerCase()}Action`,
              name: navItem.title,
              shortcut: navItem.shortcut,
              keywords: navItem.title.toLowerCase(),
              section: 'Navigation',
              subtitle: `Go to ${navItem.title}`,
              perform: () => navigateTo(navItem.url)
            }
          : null;

      // Map child items into actions
      const childActions =
        navItem.items?.map((childItem) => ({
          id: `${childItem.title.toLowerCase()}Action`,
          name: childItem.title,
          shortcut: childItem.shortcut,
          keywords: childItem.title.toLowerCase(),
          section: navItem.title,
          subtitle: `Go to ${childItem.title}`,
          perform: () => navigateTo(childItem.url)
        })) ?? [];

      return baseAction ? [baseAction, ...childActions] : childActions;
    });

    const extraActions: Action[] = [
      ...(can('sbom:read')
        ? [
            {
              id: 'searchCveSbomAction',
              name: 'Search CVE across SBOMs',
              shortcut: ['s', 'c'],
              keywords: 'cve sbom package purl cyclonedx spdx supply chain',
              section: 'Supply Chain',
              subtitle: 'Search packages and CVEs across all microservice SBOMs',
              perform: () => navigateTo('/dashboard/supply-chain?tab=search')
            }
          ]
        : []),
      ...(can('evidence:export')
        ? [
            {
              id: 'exportEvidencePdfAction',
              name: 'Export Evidence PDF',
              shortcut: ['e', 'p'],
              keywords: 'evidence report audit export pdf compliance',
              section: 'Supply Chain',
              subtitle: 'Download 30d audit-ready security evidence report (.pdf)',
              perform: () => {
                void downloadEvidenceReport('pdf', { windowKey: '30d' });
              }
            },
            {
              id: 'exportEvidenceMdAction',
              name: 'Export Evidence Markdown',
              shortcut: ['e', 'm'],
              keywords: 'evidence report audit export markdown md compliance',
              section: 'Supply Chain',
              subtitle: 'Download 30d audit-ready security evidence report (.md)',
              perform: () => {
                void downloadEvidenceReport('markdown', { windowKey: '30d' });
              }
            }
          ]
        : []),
      {
        id: 'startGuidedTourAction',
        name: 'Start Guided Tour',
        shortcut: ['g', 't'],
        keywords: 'tour onboarding walkthrough guide help',
        section: 'Documentation & AI',
        subtitle: 'Launch the interactive role-aware spotlight tour',
        perform: () => startTour()
      },
      {
        id: 'openDocsAction',
        name: 'Open Documentation (/docs)',
        shortcut: ['d', 'o'],
        keywords: 'docs documentation api mcp sarif sbom cosign guide llms skill',
        section: 'Documentation & AI',
        subtitle: 'Open DevSecOps Hub documentation and /skill.md agent playbook',
        perform: () => navigateTo('/docs')
      },
      {
        id: 'copyCodingAgentPromptAction',
        name: 'Copy Coding Agent Prompt',
        shortcut: ['c', 'a'],
        keywords: 'mcp cursor claude codex windsurf cline opencode agent prompt skill',
        section: 'Documentation & AI',
        subtitle: 'Copy Master Prompt to connect Claude Code, Cursor, or Codex via MCP',
        perform: () => {
          const origin =
            typeof window !== 'undefined'
              ? window.location.origin
              : 'https://devsecops-hub-beta.vercel.app';
          const prompt = buildMasterPrompt({
            origin,
            workspaceSlug: me?.active_workspace?.slug ?? null
          });
          void navigator.clipboard.writeText(prompt);
          toast.success('Copied Coding Agent Master Prompt');
        }
      },
      {
        id: 'profileSecurityAction',
        name: 'Profile & Security',
        shortcut: ['p', 's'],
        keywords: 'profile security password account',
        section: 'Account',
        subtitle: 'Manage account profile and password',
        perform: () => navigateTo('/dashboard/profile')
      },
      {
        id: 'activeSessionsAction',
        name: 'Active Sessions',
        shortcut: ['a', 's'],
        keywords: 'sessions devices revoke logout',
        section: 'Account',
        subtitle: 'Inspect and revoke active device sessions',
        perform: () => navigateTo('/dashboard/profile?tab=sessions')
      },
      {
        id: 'logoutAction',
        name: 'Log out',
        shortcut: ['l', 'o'],
        keywords: 'logout signout exit',
        section: 'Account',
        subtitle: 'Sign out of DevSecOps Hub',
        perform: () => {
          void logoutClient();
        }
      }
    ];

    return [...navActions, ...extraActions];
  }, [router, filteredGroups, can, me?.active_workspace?.slug, startTour]);

  return (
    <KBarProvider actions={actions}>
      <KBarComponent>{children}</KBarComponent>
    </KBarProvider>
  );
}
const KBarComponent = ({ children }: { children: React.ReactNode }) => {
  useThemeSwitching();

  return (
    <>
      <KBarPortal>
        <KBarPositioner className='bg-black/10 supports-backdrop-filter:backdrop-blur-xs fixed inset-0 z-99999 flex items-start! justify-center p-4! pt-[14vh]!'>
          <KBarAnimator className='bg-popover text-popover-foreground ring-foreground/10 relative mx-auto w-full max-w-[600px] overflow-hidden rounded-xl shadow-lg ring-1'>
            <div className='bg-popover sticky top-0 z-10 border-b'>
              <KBarSearch className='placeholder:text-muted-foreground h-12 w-full border-none bg-transparent px-4 text-base outline-hidden focus:ring-0 focus:outline-hidden md:text-sm' />
            </div>
            <div className='h-[400px]'>
              <RenderResults />
            </div>
            <div className='text-muted-foreground bg-muted/50 flex h-10 items-center gap-4 border-t px-3 text-xs'>
              <span className='flex items-center gap-1'>
                <Kbd>↑</Kbd>
                <Kbd>↓</Kbd> navigate
              </span>
              <span className='flex items-center gap-1'>
                <Kbd>↵</Kbd> open
              </span>
              <span className='flex items-center gap-1'>
                <Kbd>esc</Kbd> close
              </span>
            </div>
          </KBarAnimator>
        </KBarPositioner>
      </KBarPortal>
      {children}
    </>
  );
};
