'use client';

import { createContext, useCallback, useContext, useMemo, useState, useSyncExternalStore } from 'react';
import { useRouter } from 'next/navigation';
import { usePermissions } from '@/lib/permissions';
import type { WorkspaceRole } from '@/lib/auth-client';

export interface TourStep {
  id: string;
  target: string;
  route: string;
  title: string;
  description: string;
}

const OWNER_APPSEC_STEPS: TourStep[] = [
  {
    id: 'workspace-switcher',
    target: 'workspace-switcher',
    route: '/dashboard/overview',
    title: 'Workspaces & Tenant Isolation',
    description:
      'Switch between isolated environments or create a new workspace anytime. Each workspace maintains separate services, policies, and audit trails.'
  },
  {
    id: 'overview-kpi',
    target: 'overview-kpi',
    route: '/dashboard/overview',
    title: 'Prioritized Security Posture',
    description:
      'Monitor actively exploited risks (KEV), critical fix speed, release gate pass rates, and overdue backlog in one executive view.'
  },
  {
    id: 'nav-services',
    target: 'nav-services',
    route: '/dashboard/services',
    title: 'Services & Exposure Tiers',
    description:
      'Register microservices and set exposure tiers (internet-facing vs internal) so risk scoring weights real-world blast radius accurately.'
  },
  {
    id: 'nav-scan-runs',
    target: 'nav-scan-runs',
    route: '/dashboard/scan-runs',
    title: 'Scan Runs & SARIF Upload',
    description:
      'Inspect automated CI security runs or upload a SARIF 2.1.0 report directly to evaluate findings against your workspace policy.'
  },
  {
    id: 'nav-policy-gates',
    target: 'nav-policy-gates',
    route: '/dashboard/policy-gates',
    title: 'Fail-Closed Policy Gates',
    description:
      'Define release rules that block deployments automatically when actively exploited CVEs, secret leaks, or high-EPSS issues are detected.'
  },
  {
    id: 'notification-bell',
    target: 'notification-bell',
    route: '/dashboard/mcp-tokens',
    title: 'AI Coding Agents & Real-Time Alerts',
    description:
      'Issue scoped MCP tokens for Cursor, Claude Code, or Codex and stay informed with real-time security alerts in your topbar.'
  }
];

const DEVELOPER_STEPS: TourStep[] = [
  {
    id: 'overview-kpi',
    target: 'overview-kpi',
    route: '/dashboard/overview',
    title: 'Prioritized Security Posture',
    description:
      'Focus on high-impact vulnerabilities first rather than noisy scanner counts.'
  },
  {
    id: 'nav-findings',
    target: 'nav-findings',
    route: '/dashboard/findings',
    title: 'Triage & Fix Findings',
    description:
      'Inspect code locations, remediation hints, and move issues to In Progress or Resolved as you ship fixes.'
  },
  {
    id: 'nav-scan-runs',
    target: 'nav-scan-runs',
    route: '/dashboard/scan-runs',
    title: 'Scan Runs & Manual Upload',
    description:
      'Verify pipeline gate verdicts or upload a local SARIF report before opening a pull request.'
  },
  {
    id: 'notification-bell',
    target: 'notification-bell',
    route: '/dashboard/overview',
    title: 'Real-Time Alerts & Docs',
    description:
      'Receive instant alerts when a release gate blocks your branch, and open Documentation anytime from the ? menu.'
  }
];

const AUDITOR_STEPS: TourStep[] = [
  {
    id: 'overview-kpi',
    target: 'overview-kpi',
    route: '/dashboard/overview',
    title: 'Executive Security Posture',
    description:
      'Review remediation velocity, active exceptions, and release gate compliance across the workspace.'
  },
  {
    id: 'nav-evidence',
    target: 'nav-evidence',
    route: '/dashboard/evidence',
    title: 'Export Compliance Reports',
    description:
      'Generate SHA-256 verified Markdown or PDF audit packages covering posture, exceptions, and supply-chain proofs.'
  },
  {
    id: 'nav-audit-logs',
    target: 'nav-audit-logs',
    route: '/dashboard/audit-logs',
    title: 'Immutable Audit Trail',
    description:
      'Inspect append-only records of every triage decision, policy change, and risk acceptance approval.'
  },
  {
    id: 'nav-supply-chain',
    target: 'nav-supply-chain',
    route: '/dashboard/supply-chain',
    title: 'SBOM & Cosign Verification',
    description:
      'Verify CycloneDX/SPDX software bills of materials and cryptographic container image signatures.'
  }
];

function getStepsForRole(role: WorkspaceRole | undefined): TourStep[] {
  if (role === 'developer') return DEVELOPER_STEPS;
  if (role === 'auditor') return AUDITOR_STEPS;
  return OWNER_APPSEC_STEPS;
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
  steps: OWNER_APPSEC_STEPS,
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
  const storageKey = getTourStorageKey(me?.user?.id, me?.active_workspace?.id);
  const steps = useMemo(() => getStepsForRole(me?.role), [me?.role]);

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
