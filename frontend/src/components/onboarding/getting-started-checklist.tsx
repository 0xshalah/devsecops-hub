'use client';

import { useEffect, useState, useSyncExternalStore } from 'react';
import Link from 'next/link';
import {
  IconCheck,
  IconChevronDown,
  IconChevronRight,
  IconCircle,
  IconRocket,
  IconSparkles
} from '@tabler/icons-react';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { useOptionalI18n } from '@/components/i18n/locale-provider';
import { apiFetch } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';
import { cn } from '@/lib/utils';
import { useGuidedTour } from './tour-context';

interface ActivationSignals {
  hasService: boolean;
  hasScanRun: boolean;
  hasPolicyGate: boolean;
  hasIntegration: boolean;
  hasTeamOrEvidence: boolean;
}

const emptySubscribe = () => () => {};

export function GettingStartedChecklist() {
  const { t } = useOptionalI18n();
  const { me, can } = usePermissions();
  const workspaceId = me?.active_workspace?.id ?? null;
  const { startTour, tourDismissedOrCompleted, skipTour } = useGuidedTour();
  const hiddenKey = `dsh_checklist_hidden:${workspaceId || 'ws'}`;

  const storedHidden = useSyncExternalStore(
    emptySubscribe,
    () => {
      try {
        return typeof window !== 'undefined' && window.localStorage.getItem(hiddenKey) === '1';
      } catch {
        return false;
      }
    },
    () => false
  );
  const [localHidden, setLocalHidden] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [signals, setSignals] = useState<ActivationSignals>({
    hasService: false,
    hasScanRun: false,
    hasPolicyGate: false,
    hasIntegration: false,
    hasTeamOrEvidence: false
  });

  useEffect(() => {
    if (!workspaceId) return;
    let cancelled = false;
    async function checkActivation() {
      const [svcRes, runRes, polRes, connRes, mcpRes, memRes] = await Promise.all([
        can('metrics:read') ? apiFetch('/api/v1/services').catch(() => null) : Promise.resolve(null),
        can('scans:read') ? apiFetch('/api/v1/scan-runs?limit=5').catch(() => null) : Promise.resolve(null),
        can('policies:read') ? apiFetch('/api/v1/policies').catch(() => null) : Promise.resolve(null),
        can('connectors:read') ? apiFetch('/api/v1/connectors').catch(() => null) : Promise.resolve(null),
        can('connectors:write') ? apiFetch('/api/v1/mcp-tokens').catch(() => null) : Promise.resolve(null),
        can('members:read') ? apiFetch('/api/v1/members').catch(() => null) : Promise.resolve(null)
      ]);
      if (cancelled) return;

      const svcItems = svcRes?.ok ? ((await svcRes.json()).items ?? []) : [];
      const runItems = runRes?.ok ? ((await runRes.json()).items ?? []) : [];
      const polItems = polRes?.ok ? ((await polRes.json()).items ?? []) : [];
      const connItems = connRes?.ok ? ((await connRes.json()).items ?? []) : [];
      const mcpItems = mcpRes?.ok ? ((await mcpRes.json()).items ?? []) : [];
      const memItems = memRes?.ok ? ((await memRes.json()).items ?? []) : [];

      if (!cancelled) {
        setSignals({
          hasService: svcItems.length > 0,
          hasScanRun: runItems.length > 0,
          hasPolicyGate: polItems.length > 0,
          hasIntegration: connItems.length > 0 || mcpItems.length > 0,
          hasTeamOrEvidence: memItems.length > 1
        });
      }
    }
    void checkActivation();
    return () => {
      cancelled = true;
    };
  }, [workspaceId, can]);

  if (storedHidden || localHidden) return null;

  const steps = [
    {
      id: 'register-service',
      title: t('shell.checklist.step.service.title'),
      description: t('shell.checklist.step.service.desc'),
      done: signals.hasService,
      href: '/dashboard/services',
      cta: t('shell.checklist.step.service.cta')
    },
    {
      id: 'first-scan',
      title: t('shell.checklist.step.scan.title'),
      description: t('shell.checklist.step.scan.desc'),
      done: signals.hasScanRun,
      href: '/dashboard/scan-runs',
      cta: t('shell.checklist.step.scan.cta')
    },
    {
      id: 'policy-gate',
      title: t('shell.checklist.step.gate.title'),
      description: t('shell.checklist.step.gate.desc'),
      done: signals.hasPolicyGate,
      href: '/dashboard/policy-gates',
      cta: t('shell.checklist.step.gate.cta')
    },
    {
      id: 'connect-ci-or-agent',
      title: t('shell.checklist.step.integration.title'),
      description: t('shell.checklist.step.integration.desc'),
      done: signals.hasIntegration,
      href: can('connectors:write') ? '/dashboard/mcp-tokens' : '/dashboard/connectors',
      cta: t('shell.checklist.step.integration.cta')
    },
    {
      id: 'team-or-evidence',
      title: t('shell.checklist.step.evidence.title'),
      description: t('shell.checklist.step.evidence.desc'),
      done: signals.hasTeamOrEvidence,
      href: can('evidence:export') ? '/dashboard/evidence' : '/dashboard/settings',
      cta: can('evidence:export')
        ? t('shell.checklist.step.evidence.cta.export')
        : t('shell.checklist.step.evidence.cta.team')
    }
  ];

  const completedCount = steps.filter((s) => s.done).length;
  const pct = Math.round((completedCount / steps.length) * 100);

  function handleHide() {
    setLocalHidden(true);
    try {
      window.localStorage.setItem(hiddenKey, '1');
    } catch {
      // Ignore storage errors
    }
  }

  return (
    <Card>
      <CardHeader className='pb-3'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div className='flex items-center gap-2.5'>
            <span className='bg-primary/10 text-primary flex h-8 w-8 items-center justify-center rounded-lg'>
              <IconRocket className='h-4 w-4' />
            </span>
            <div>
              <CardTitle className='text-base'>{t('shell.checklist.title')}</CardTitle>
              <CardDescription className='tabular-nums'>
                {t('shell.checklist.progress', {
                  completed: completedCount,
                  total: steps.length,
                  pct
                })}
              </CardDescription>
            </div>
          </div>
          <div className='flex items-center gap-2'>
            <Button
              type='button'
              size='sm'
              variant='outline'
              onClick={startTour}
              className='h-8 gap-1.5 text-xs'
            >
              <IconSparkles className='h-3.5 w-3.5 text-amber-500' />
              <span>{t('shell.checklist.takeTour')}</span>
            </Button>
            <Button
              type='button'
              size='sm'
              variant='ghost'
              onClick={() => setCollapsed((v) => !v)}
              aria-label={collapsed ? t('shell.checklist.expand') : t('shell.checklist.collapse')}
              className='h-8 px-2'
            >
              {collapsed ? <IconChevronRight className='h-4 w-4' /> : <IconChevronDown className='h-4 w-4' />}
            </Button>
            <Button
              type='button'
              size='sm'
              variant='ghost'
              onClick={handleHide}
              className='text-muted-foreground h-8 px-2 text-xs'
            >
              {t('shell.checklist.hide')}
            </Button>
          </div>
        </div>
        <div className='bg-muted mt-3 h-1.5 w-full overflow-hidden rounded-full'>
          <div
            className='bg-primary h-full rounded-full transition-all duration-300'
            style={{ width: `${pct}%` }}
          />
        </div>
      </CardHeader>

      {!collapsed && (
        <CardContent className='space-y-3 pt-1'>
          {!tourDismissedOrCompleted && (
            <div className='flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-500/25 bg-amber-500/[0.06] px-3.5 py-2.5 text-xs'>
              <span className='font-medium'>{t('shell.checklist.banner')}</span>
              <div className='flex items-center gap-2'>
                <Button type='button' size='sm' onClick={startTour} className='h-7 px-2.5 text-xs'>
                  {t('shell.checklist.startTour')}
                </Button>
                <Button
                  type='button'
                  size='sm'
                  variant='ghost'
                  onClick={skipTour}
                  className='h-7 px-2 text-xs'
                >
                  {t('shell.checklist.dismiss')}
                </Button>
              </div>
            </div>
          )}

          <div className='grid gap-2 sm:grid-cols-2 lg:grid-cols-5'>
            {steps.map((step) => (
              <Link
                key={step.id}
                href={step.href}
                className={cn(
                  'hover:border-primary/40 flex flex-col justify-between gap-2 rounded-lg border p-3 transition-colors',
                  step.done ? 'bg-muted/30 border-emerald-500/30' : 'bg-card'
                )}
              >
                <div className='space-y-1'>
                  <div className='flex items-center gap-2'>
                    {step.done ? (
                      <span className='flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-500'>
                        <IconCheck className='h-3.5 w-3.5' />
                      </span>
                    ) : (
                      <IconCircle className='text-muted-foreground h-5 w-5 shrink-0' />
                    )}
                    <span
                      className={cn(
                        'text-xs font-semibold leading-snug',
                        step.done && 'text-muted-foreground line-through'
                      )}
                    >
                      {step.title}
                    </span>
                  </div>
                  <p className='text-muted-foreground text-[11px] leading-relaxed'>
                    {step.description}
                  </p>
                </div>
                <span className='text-primary text-[11px] font-medium'>
                  {step.done ? t('shell.checklist.completed') : `${step.cta} ->`}
                </span>
              </Link>
            ))}
          </div>
        </CardContent>
      )}
    </Card>
  );
}
