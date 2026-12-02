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
import { useI18n } from '@/components/i18n/locale-provider';
import type { DictKey } from '@/lib/i18n/config';

export default function KBar({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const filteredGroups = useFilteredNavGroups(navGroups);
  const { can, me } = usePermissions();
  const { startTour } = useGuidedTour();
  const { t } = useI18n();

  // These action are for the navigation
  const actions = useMemo(() => {
    const navLabel = (item: { title: string; titleKey?: string }) =>
      item.titleKey ? t(item.titleKey as DictKey) : item.title;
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
              name: navLabel(navItem),
              shortcut: navItem.shortcut,
              keywords: navItem.title.toLowerCase(),
              section: t('kbar.section.navigation'),
              subtitle: t('kbar.goTo', { name: navLabel(navItem) }),
              perform: () => navigateTo(navItem.url)
            }
          : null;

      // Map child items into actions
      const childActions =
        navItem.items?.map((childItem) => ({
          id: `${childItem.title.toLowerCase()}Action`,
          name: navLabel(childItem),
          shortcut: childItem.shortcut,
          keywords: childItem.title.toLowerCase(),
          section: navLabel(navItem),
          subtitle: t('kbar.goTo', { name: navLabel(childItem) }),
          perform: () => navigateTo(childItem.url)
        })) ?? [];

      return baseAction ? [baseAction, ...childActions] : childActions;
    });

    const extraActions: Action[] = [
      ...(can('metrics:read')
        ? [
            {
              id: 'createServiceAction',
              name: t('kbar.createService.name'),
              keywords: 'new add service create register repository',
              section: t('kbar.section.navigation'),
              subtitle: t('kbar.createService.subtitle'),
              perform: () => navigateTo('/dashboard/services?new=1')
            }
          ]
        : []),
      ...(can('connectors:write')
        ? [
            {
              id: 'connectJenkinsAction',
              name: t('kbar.connectJenkins.name'),
              keywords: 'new add connector jenkins ci integration preset',
              section: t('kbar.section.navigation'),
              subtitle: t('kbar.connectJenkins.subtitle'),
              perform: () => navigateTo('/dashboard/connectors?new=jenkins')
            }
          ]
        : []),
      ...(can('policies:write')
        ? [
            {
              id: 'createPolicyAction',
              name: t('kbar.createPolicy.name'),
              keywords: 'new add policy gate template create',
              section: t('kbar.section.navigation'),
              subtitle: t('kbar.createPolicy.subtitle'),
              perform: () => navigateTo('/dashboard/policy-gates?new=1')
            }
          ]
        : []),
      ...(can('sbom:read')
        ? [
            {
              id: 'searchCveSbomAction',
              name: t('kbar.cve.name'),
              shortcut: ['s', 'c'],
              keywords: 'cve sbom package purl cyclonedx spdx supply chain',
              section: t('kbar.section.supplyChain'),
              subtitle: t('kbar.cve.subtitle'),
              perform: () => navigateTo('/dashboard/supply-chain?tab=search')
            }
          ]
        : []),
      ...(can('evidence:export')
        ? [
            {
              id: 'exportEvidencePdfAction',
              name: t('kbar.exportPdf.name'),
              shortcut: ['e', 'p'],
              keywords: 'evidence report audit export pdf compliance',
              section: t('kbar.section.supplyChain'),
              subtitle: t('kbar.exportPdf.subtitle'),
              perform: () => {
                void downloadEvidenceReport('pdf', { windowKey: '30d', t });
              }
            },
            {
              id: 'exportEvidenceMdAction',
              name: t('kbar.exportMd.name'),
              shortcut: ['e', 'm'],
              keywords: 'evidence report audit export markdown md compliance',
              section: t('kbar.section.supplyChain'),
              subtitle: t('kbar.exportMd.subtitle'),
              perform: () => {
                void downloadEvidenceReport('markdown', { windowKey: '30d', t });
              }
            }
          ]
        : []),
      {
        id: 'startGuidedTourAction',
        name: t('kbar.tour.name'),
        shortcut: ['g', 't'],
        keywords: 'tour onboarding walkthrough guide help',
        section: t('kbar.section.docs'),
        subtitle: t('kbar.tour.subtitle'),
        perform: () => startTour()
      },
      {
        id: 'openDocsAction',
        name: t('kbar.docs.name'),
        shortcut: ['d', 'o'],
        keywords: 'docs documentation api mcp sarif sbom cosign guide llms skill',
        section: t('kbar.section.docs'),
        subtitle: t('kbar.docs.subtitle'),
        perform: () => navigateTo('/docs')
      },
      {
        id: 'copyCodingAgentPromptAction',
        name: t('kbar.copyPrompt.name'),
        shortcut: ['c', 'a'],
        keywords: 'mcp cursor claude codex windsurf cline opencode agent prompt skill',
        section: t('kbar.section.docs'),
        subtitle: t('kbar.copyPrompt.subtitle'),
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
          toast.success(t('kbar.copyPrompt.toast'));
        }
      },
      {
        id: 'profileSecurityAction',
        name: t('kbar.profile.name'),
        shortcut: ['p', 's'],
        keywords: 'profile security password account',
        section: t('kbar.section.account'),
        subtitle: t('kbar.profile.subtitle'),
        perform: () => navigateTo('/dashboard/profile')
      },
      {
        id: 'activeSessionsAction',
        name: t('kbar.sessions.name'),
        shortcut: ['a', 's'],
        keywords: 'sessions devices revoke logout',
        section: t('kbar.section.account'),
        subtitle: t('kbar.sessions.subtitle'),
        perform: () => navigateTo('/dashboard/profile?tab=sessions')
      },
      {
        id: 'logoutAction',
        name: t('kbar.logout.name'),
        shortcut: ['l', 'o'],
        keywords: 'logout signout exit',
        section: t('kbar.section.account'),
        subtitle: t('kbar.logout.subtitle'),
        perform: () => {
          void logoutClient();
        }
      }
    ];

    return [...navActions, ...extraActions];
  }, [router, filteredGroups, can, me?.active_workspace?.slug, startTour, t]);

  return (
    <KBarProvider actions={actions}>
      <KBarComponent>{children}</KBarComponent>
    </KBarProvider>
  );
}
const KBarComponent = ({ children }: { children: React.ReactNode }) => {
  const { t } = useI18n();
  useThemeSwitching();

  return (
    <>
      <KBarPortal>
        <KBarPositioner className='bg-black/10 supports-backdrop-filter:backdrop-blur-xs fixed inset-0 z-99999 flex items-start! justify-center p-4! pt-[14vh]!'>
          <KBarAnimator className='bg-popover text-popover-foreground ring-foreground/10 relative mx-auto w-full max-w-[600px] overflow-hidden rounded-xl shadow-lg ring-1'>
            <div className='bg-popover sticky top-0 z-10 border-b'>
              <KBarSearch placeholder={t('common.search')} className='placeholder:text-muted-foreground h-12 w-full border-none bg-transparent px-4 text-base outline-hidden focus:ring-0 focus:outline-hidden md:text-sm' />
            </div>
            <div className='h-[400px]'>
              <RenderResults />
            </div>
            <div className='text-muted-foreground bg-muted/50 flex h-10 items-center gap-4 border-t px-3 text-xs'>
              <span className='flex items-center gap-1'>
                <Kbd>↑</Kbd>
                <Kbd>↓</Kbd> {t('kbar.footer.navigate')}
              </span>
              <span className='flex items-center gap-1'>
                <Kbd>↵</Kbd> {t('kbar.footer.open')}
              </span>
              <span className='flex items-center gap-1'>
                <Kbd>esc</Kbd> {t('kbar.footer.close')}
              </span>
            </div>
          </KBarAnimator>
        </KBarPositioner>
      </KBarPortal>
      {children}
    </>
  );
};
