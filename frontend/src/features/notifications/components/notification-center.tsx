'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { Icons } from '@/components/icons';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { ScrollArea } from '@/components/ui/scroll-area';
import { apiFetch } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

interface OverviewMetricsLite {
  summary?: {
    open_kev_count?: number;
    sla_overdue_count?: number;
  };
  recent_gate_runs?: Array<{
    id: string;
    service_name: string;
    branch: string;
    gate_decision: string;
    started_at: string | null;
  }>;
}

interface SecurityAlertItem {
  id: string;
  title: string;
  description: string;
  severity: 'critical' | 'high';
  href: string;
}

export function NotificationCenter() {
  const { me } = usePermissions();
  const activeWorkspaceId = me?.active_workspace?.id ?? null;
  const [alerts, setAlerts] = useState<SecurityAlertItem[]>([]);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    if (!activeWorkspaceId) return;
    let cancelled = false;
    async function loadAlerts() {
      try {
        const res = await apiFetch('/api/v1/metrics/overview?window=30d').catch(() => null);
        if (cancelled) return;
        if (!res || !res.ok) {
          setAlerts([]);
          setLoaded(true);
          return;
        }
        const data = (await res.json()) as OverviewMetricsLite;
        if (cancelled) return;

        const items: SecurityAlertItem[] = [];
        const openKev = Number(data.summary?.open_kev_count ?? 0);
        const slaOverdue = Number(data.summary?.sla_overdue_count ?? 0);
        const failedRuns = (data.recent_gate_runs ?? []).filter(
          (r) => String(r.gate_decision ?? '').toUpperCase() === 'FAIL'
        );

        if (openKev > 0) {
          items.push({
            id: 'open-kev',
            title: `${openKev} Open KEV ${openKev === 1 ? 'Finding' : 'Findings'}`,
            description: 'Actively exploited vulnerabilities require immediate remediation.',
            severity: 'critical',
            href: '/dashboard/findings'
          });
        }
        if (slaOverdue > 0) {
          items.push({
            id: 'sla-overdue',
            title: `${slaOverdue} SLA Overdue ${slaOverdue === 1 ? 'Finding' : 'Findings'}`,
            description: 'Open findings past their workspace remediation deadline.',
            severity: 'high',
            href: '/dashboard/findings'
          });
        }
        for (const run of failedRuns.slice(0, 3)) {
          items.push({
            id: `gate-${run.id}`,
            title: `Policy Gate Blocked: ${run.service_name}`,
            description: `Branch ${run.branch || 'main'} failed security gate enforcement.`,
            severity: 'critical',
            href: '/dashboard/policy-gates'
          });
        }

        setAlerts(items);
        setLoaded(true);
      } catch {
        if (!cancelled) {
          setAlerts([]);
          setLoaded(true);
        }
      }
    }
    void loadAlerts();
    return () => {
      cancelled = true;
    };
  }, [activeWorkspaceId]);

  const count = alerts.length;

  return (
    <Popover>
      <PopoverTrigger
        render={
          <Button
            variant='ghost'
            size='icon'
            className='text-muted-foreground hover:text-foreground relative'
            aria-label='Security alerts'
          />
        }
      >
        <Icons.notification />
        {count > 0 && (
          <span className='bg-destructive ring-background absolute -top-0.5 -right-0.5 flex h-4 min-w-4 items-center justify-center rounded-full px-1 text-[10px] font-semibold text-white tabular-nums ring-2'>
            {count > 9 ? '9+' : count}
          </span>
        )}
        <span className='sr-only'>Security alerts</span>
      </PopoverTrigger>
      <PopoverContent align='end' className='w-[calc(100vw-2rem)] p-0 sm:w-[360px]' sideOffset={8}>
        <div className='flex h-11 items-center justify-between border-b px-3'>
          <Link href='/dashboard/findings' className='group flex items-center gap-1'>
            <h4 className='text-sm font-semibold group-hover:underline'>Security Alerts</h4>
            <Icons.chevronRight className='text-muted-foreground h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5' />
          </Link>
          {count > 0 && (
            <span className='bg-muted text-muted-foreground rounded-full px-2 py-0.5 text-xs tabular-nums'>
              {count} active
            </span>
          )}
        </div>
        <ScrollArea className='max-h-[360px]'>
          {!loaded ? (
            <div className='text-muted-foreground py-10 text-center text-sm'>
              Checking workspace alerts...
            </div>
          ) : count === 0 ? (
            <div className='flex flex-col items-center justify-center gap-2 py-10'>
              <div className='bg-muted flex size-9 items-center justify-center rounded-full'>
                <Icons.notification className='text-muted-foreground size-4' />
              </div>
              <p className='text-muted-foreground text-sm'>No active alerts</p>
            </div>
          ) : (
            <div className='flex flex-col divide-y'>
              {alerts.map((alert) => (
                <Link
                  key={alert.id}
                  href={alert.href}
                  className='hover:bg-muted/50 flex flex-col gap-1 px-3 py-2.5 transition-colors'
                >
                  <div className='flex items-center justify-between gap-2'>
                    <span className='text-sm font-medium'>{alert.title}</span>
                    <Badge
                      variant={alert.severity === 'critical' ? 'destructive' : 'secondary'}
                      className='text-[10px] uppercase'
                    >
                      {alert.severity}
                    </Badge>
                  </div>
                  <p className='text-muted-foreground text-xs leading-relaxed'>
                    {alert.description}
                  </p>
                </Link>
              ))}
            </div>
          )}
        </ScrollArea>
      </PopoverContent>
    </Popover>
  );
}
