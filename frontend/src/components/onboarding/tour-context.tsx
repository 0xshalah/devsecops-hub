'use client';

import { createContext, useCallback, useContext, useMemo, useState, useSyncExternalStore } from 'react';
import { useRouter } from 'next/navigation';
import { useOptionalI18n } from '@/components/i18n/locale-provider';
import { usePermissions } from '@/lib/permissions';
import type { WorkspaceRole } from '@/lib/auth-client';
import type { DictKey, Translator } from '@/lib/i18n/config';

export interface TourStep {
  id: string;
  target: string;
  route: string;
  title: string;
  description: string;
}

/** Step data stays at module level; only the copy is resolved through the translator. */
interface TourStepCopy {
  id: string;
  target: string;
  route: string;
  titleKey: DictKey;
  descriptionKey: DictKey;
}

const OWNER_APPSEC_STEPS: TourStepCopy[] = [
  {
    id: 'workspace-switcher',
    target: 'workspace-switcher',
    route: '/dashboard/overview',
    titleKey: 'shell.tour.owner.workspace.title',
    descriptionKey: 'shell.tour.owner.workspace.desc'
  },
  {
    id: 'overview-kpi',
    target: 'overview-kpi',
    route: '/dashboard/overview',
    titleKey: 'shell.tour.owner.posture.title',
    descriptionKey: 'shell.tour.owner.posture.desc'
  },
  {
    id: 'nav-services',
    target: 'nav-services',
    route: '/dashboard/services',
    titleKey: 'shell.tour.owner.services.title',
    descriptionKey: 'shell.tour.owner.services.desc'
  },
  {
    id: 'nav-scan-runs',
    target: 'nav-scan-runs',
    route: '/dashboard/scan-runs',
    titleKey: 'shell.tour.owner.scanRuns.title',
    descriptionKey: 'shell.tour.owner.scanRuns.desc'
  },
  {
    id: 'nav-policy-gates',
    target: 'nav-policy-gates',
    route: '/dashboard/policy-gates',
    titleKey: 'shell.tour.owner.gates.title',
    descriptionKey: 'shell.tour.owner.gates.desc'
  },
  {
    id: 'notification-bell',
    target: 'notification-bell',
    route: '/dashboard/mcp-tokens',
    titleKey: 'shell.tour.owner.alerts.title',
    descriptionKey: 'shell.tour.owner.alerts.desc'
  }
];

const DEVELOPER_STEPS: TourStepCopy[] = [
  {
    id: 'overview-kpi',
    target: 'overview-kpi',
    route: '/dashboard/overview',
    titleKey: 'shell.tour.dev.posture.title',
    descriptionKey: 'shell.tour.dev.posture.desc'
  },
  {
    id: 'nav-findings',
    target: 'nav-findings',
    route: '/dashboard/findings',
    titleKey: 'shell.tour.dev.findings.title',
    descriptionKey: 'shell.tour.dev.findings.desc'
  },
  {
    id: 'nav-scan-runs',
    target: 'nav-scan-runs',
    route: '/dashboard/scan-runs',
    titleKey: 'shell.tour.dev.scanRuns.title',
    descriptionKey: 'shell.tour.dev.scanRuns.desc'
  },
  {
    id: 'notification-bell',
    target: 'notification-bell',
    route: '/dashboard/overview',
    titleKey: 'shell.tour.dev.alerts.title',
    descriptionKey: 'shell.tour.dev.alerts.desc'
  }
];

const AUDITOR_STEPS: TourStepCopy[] = [
  {
    id: 'overview-kpi',
    target: 'overview-kpi',
    route: '/dashboard/overview',
    titleKey: 'shell.tour.auditor.posture.title',
    descriptionKey: 'shell.tour.auditor.posture.desc'
  },
  {
    id: 'nav-evidence',
    target: 'nav-evidence',
    route: '/dashboard/evidence',
    titleKey: 'shell.tour.auditor.evidence.title',
    descriptionKey: 'shell.tour.auditor.evidence.desc'
  },
  {
    id: 'nav-audit-logs',
    target: 'nav-audit-logs',
    route: '/dashboard/audit-logs',
    titleKey: 'shell.tour.auditor.audit.title',
    descriptionKey: 'shell.tour.auditor.audit.desc'
  },
  {
    id: 'nav-supply-chain',
    target: 'nav-supply-chain',
    route: '/dashboard/supply-chain',
    titleKey: 'shell.tour.auditor.supplyChain.title',
    descriptionKey: 'shell.tour.auditor.supplyChain.desc'
  }
];

function getStepsForRole(role: WorkspaceRole | undefined, t: Translator): TourStep[] {
  const copy =
    role === 'developer' ? DEVELOPER_STEPS : role === 'auditor' ? AUDITOR_STEPS : OWNER_APPSEC_STEPS;
  return copy.map((step) => ({
    id: step.id,
    target: step.target,
    route: step.route,
    title: t(step.titleKey),
    description: t(step.descriptionKey)
  }));
}

function getTourStorageKey(userId?: string | null, workspaceId?: string | null): string {
  return `dsh_tour_completed:${userId || 'anon'}:${workspaceId || 'ws'}`;
}

const emptySubscribe = () => () => {};

interface GuidedTourContextValue {
  active: boolean;
  stepIndex: number;
  steps: TourStep[];
  currentStep: TourStep | null;
  tourDismissedOrCompleted: boolean;
  startTour: () => void;
  nextStep: () => void;
  prevStep: () => void;
  skipTour: () => void;
  completeTour: () => void;
}

const GuidedTourContext = createContext<GuidedTourContextValue>({
  active: false,
  stepIndex: 0,
  steps: [],
  currentStep: null,
  tourDismissedOrCompleted: true,
  startTour: () => {},
  nextStep: () => {},
  prevStep: () => {},
  skipTour: () => {},
  completeTour: () => {}
});

export function GuidedTourProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { me } = usePermissions();
  const { t } = useOptionalI18n();
  const storageKey = getTourStorageKey(me?.user?.id, me?.active_workspace?.id);
  const steps = useMemo(() => getStepsForRole(me?.role, t), [me?.role, t]);

  const storedDone = useSyncExternalStore(
    emptySubscribe,
    () => {
      try {
        return typeof window !== 'undefined' && window.localStorage.getItem(storageKey) === '1';
      } catch {
        return true;
      }
    },
    () => true
  );

  const [active, setActive] = useState(false);
  const [stepIndex, setStepIndex] = useState(0);
  const [localDone, setLocalDone] = useState(false);

  const persistDone = useCallback(() => {
    setLocalDone(true);
    try {
      window.localStorage.setItem(storageKey, '1');
    } catch {
      // Ignore storage errors
    }
  }, [storageKey]);

  const startTour = useCallback(() => {
    setStepIndex(0);
    setActive(true);
    const firstRoute = steps[0]?.route;
    if (firstRoute) {
      router.push(firstRoute);
    }
  }, [router, steps]);

  const completeTour = useCallback(() => {
    setActive(false);
    persistDone();
  }, [persistDone]);

  const skipTour = useCallback(() => {
    setActive(false);
    persistDone();
  }, [persistDone]);

  const nextStep = useCallback(() => {
    const nextIdx = stepIndex + 1;
    if (nextIdx >= steps.length) {
      completeTour();
      return;
    }
    const targetRoute = steps[nextIdx]?.route;
    setStepIndex(nextIdx);
    if (targetRoute) {
      router.push(targetRoute);
    }
  }, [stepIndex, steps, completeTour, router]);

  const prevStep = useCallback(() => {
    const prevIdx = Math.max(0, stepIndex - 1);
    const targetRoute = steps[prevIdx]?.route;
    setStepIndex(prevIdx);
    if (targetRoute) {
      router.push(targetRoute);
    }
  }, [stepIndex, steps, router]);

  const value = useMemo<GuidedTourContextValue>(
    () => ({
      active,
      stepIndex,
      steps,
      currentStep: active ? (steps[stepIndex] ?? null) : null,
      tourDismissedOrCompleted: storedDone || localDone,
      startTour,
      nextStep,
      prevStep,
      skipTour,
      completeTour
    }),
    [active, stepIndex, steps, storedDone, localDone, startTour, nextStep, prevStep, skipTour, completeTour]
  );

  return <GuidedTourContext.Provider value={value}>{children}</GuidedTourContext.Provider>;
}

export function useGuidedTour() {
  return useContext(GuidedTourContext);
}
