'use client';

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { IconPlayerPlay, IconRefresh, IconSearch } from '@tabler/icons-react';
import { AccessRestricted } from '@/components/access-restricted';
import {
  BuildStatusBadge,
  type CIBuildItem,
  formatDurationMs
} from '@/components/builds/build-types';
import { TriggerBuildDialog } from '@/components/builds/trigger-build-dialog';
import { useI18n } from '@/components/i18n/locale-provider';
import PageContainer from '@/components/layout/page-container';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow
} from '@/components/ui/table';
import { useBuildRealtime } from '@/hooks/use-domain-realtime';
import { apiFetch, invalidateApiCache } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

interface ServiceChoice {
  id: string;
  name: string;
}

const PAGE_SIZE = 20;

export default function CIBuildsPage() {
  const { t } = useI18n();
  const { can, loading: permLoading } = usePermissions();
  const canRead = can('scans:read') || can('connectors:read');
  const canTrigger = can('scans:trigger') || can('connectors:operate');
  const canOperateConnectors = can('connectors:operate');

  const [items, setItems] = useState<CIBuildItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [services, setServices] = useState<ServiceChoice[]>([]);
  const [serviceId, setServiceId] = useState('');
  const [status, setStatus] = useState('');
  const [result, setResult] = useState('');
  const [branch, setBranch] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState<'newest' | 'oldest' | 'longest'>('newest');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [triggerOpen, setTriggerOpen] = useState(false);

  const loadBuilds = useCallback(async (showSpinner = false) => {
    if (showSpinner) {
      setLoading(true);
    }
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(PAGE_SIZE),
      sort
    });
    if (serviceId) params.set('service_id', serviceId);
    if (status) params.set('status', status);
    if (result) params.set('result', result);
    if (branch.trim()) params.set('branch', branch.trim());
    if (dateFrom) params.set('date_from', `${dateFrom}T00:00:00Z`);
    if (dateTo) params.set('date_to', `${dateTo}T23:59:59Z`);
    if (query.trim()) params.set('q', query.trim());

    try {
      invalidateApiCache();
      const res = await apiFetch(`/api/v1/ci/builds?${params.toString()}`, { cache: 'no-store' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = (await res.json()) as { items?: CIBuildItem[]; total?: number };
      setItems(data.items ?? []);
      setTotal(data.total ?? 0);
      setError(null);
    } catch {
      setError(t('builds.loadError'));
    } finally {
      setLoading(false);
    }
  }, [page, sort, serviceId, status, result, branch, dateFrom, dateTo, query, t]);

  useEffect(() => {
    if (!canRead) return;
    let active = true;
    const run = async () => {
      if (!active) return;
      await loadBuilds(false);
    };
    void run();
    return () => {
      active = false;
    };
  }, [canRead, loadBuilds]);

  useEffect(() => {
    if (!canRead) return;
    void apiFetch('/api/v1/services')
      .then((res) => (res.ok ? res.json() : null))
      .then((data: { items?: ServiceChoice[] } | ServiceChoice[] | null) => {
        if (Array.isArray(data)) setServices(data);
        else if (data?.items) setServices(data.items);
      })
      .catch(() => null);
  }, [canRead]);

  useBuildRealtime(
    useCallback(() => {
      if (canRead) {
        void loadBuilds(false);
      }
    }, [canRead, loadBuilds])
  );

  // Auto-refresh list every 5s when any build is queued or running
  useEffect(() => {
    const hasActive = items.some((i) => i.status === 'queued' || i.status === 'running');
    if (!hasActive) return;
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') {
        void loadBuilds();
      }
    }, 5000);
    return () => clearInterval(timer);
  }, [items, loadBuilds]);

  if (!permLoading && !canRead) {
    return (
      <PageContainer>
        <AccessRestricted />
      </PageContainer>
    );
  }

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <PageContainer>
      <div className='space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-4'>
          <div>
            <h1 className='text-2xl font-semibold tracking-tight'>{t('builds.title')}</h1>
            <p className='text-muted-foreground text-sm'>{t('builds.subtitle')}</p>
          </div>
          <div className='flex items-center gap-2'>
            <Button type='button' variant='outline' size='sm' onClick={() => void loadBuilds(true)}>
              <IconRefresh className='mr-1.5 h-4 w-4' />
              Refresh
            </Button>
            {canTrigger && (
              <Button type='button' onClick={() => setTriggerOpen(true)}>
                <IconPlayerPlay className='mr-1.5 h-4 w-4' />
                {t('builds.trigger')}
              </Button>
            )}
          </div>
        </div>

        <Card>
          <CardHeader className='pb-3'>
            <div className='grid gap-2 md:grid-cols-4 lg:grid-cols-7'>
              <div className='relative lg:col-span-2'>
                <IconSearch className='text-muted-foreground pointer-events-none absolute top-1/2 left-2.5 h-4 w-4 -translate-y-1/2' />
                <Input
                  value={query}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    setPage(1);
                  }}
                  placeholder={t('builds.filter.search')}
                  aria-label={t('builds.filter.search')}
                  className='h-9 pl-8'
                />
              </div>
              <select
                aria-label={t('builds.col.service')}
                value={serviceId}
                onChange={(e) => {
                  setServiceId(e.target.value);
                  setPage(1);
                }}
                className='border-input bg-background h-9 rounded-md border px-2.5 text-sm'
              >
                <option value=''>{t('builds.filter.allServices')}</option>
                {services.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
              <select
                aria-label={t('builds.col.status')}
                value={status}
                onChange={(e) => {
                  setStatus(e.target.value);
                  setPage(1);
                }}
                className='border-input bg-background h-9 rounded-md border px-2.5 text-sm'
              >
                <option value=''>{t('builds.filter.allStatuses')}</option>
                {(['queued', 'running', 'success', 'failure', 'aborted', 'unstable', 'unknown'] as const).map(
                  (st) => (
                    <option key={st} value={st}>
                      {st.toUpperCase()}
                    </option>
                  )
                )}
              </select>
              <select
                aria-label={t('builds.col.result')}
                value={result}
                onChange={(e) => {
                  setResult(e.target.value);
                  setPage(1);
                }}
                className='border-input bg-background h-9 rounded-md border px-2.5 text-sm'
              >
                <option value=''>{t('builds.filter.allResults')}</option>
                {(['success', 'failure', 'aborted', 'unstable'] as const).map((r) => (
                  <option key={r} value={r}>
                    {r.toUpperCase()}
                  </option>
                ))}
              </select>
              <Input
                value={branch}
                onChange={(e) => {
                  setBranch(e.target.value);
                  setPage(1);
                }}
                placeholder={t('builds.filter.branch')}
                aria-label={t('builds.filter.branch')}
                className='h-9'
              />
              <select
                aria-label='Sort'
                value={sort}
                onChange={(e) => {
                  setSort(e.target.value as 'newest' | 'oldest' | 'longest');
                  setPage(1);
                }}
                className='border-input bg-background h-9 rounded-md border px-2.5 text-sm'
              >
                <option value='newest'>{t('builds.sort.newest')}</option>
                <option value='oldest'>{t('builds.sort.oldest')}</option>
                <option value='longest'>{t('builds.sort.longest')}</option>
              </select>
            </div>
            <div className='mt-2 flex flex-wrap items-center gap-2'>
              <Input
                type='date'
                value={dateFrom}
                onChange={(e) => {
                  setDateFrom(e.target.value);
                  setPage(1);
                }}
                aria-label='Date from'
                className='h-8 w-40 text-xs'
              />
              <Input
                type='date'
                value={dateTo}
                onChange={(e) => {
                  setDateTo(e.target.value);
                  setPage(1);
                }}
                aria-label='Date to'
                className='h-8 w-40 text-xs'
              />
            </div>
          </CardHeader>
          <CardContent>
            {error && (
              <div role='alert' className='mb-4 rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200'>
                {error}
              </div>
            )}
            {loading ? (
              <p className='text-muted-foreground py-8 text-center text-sm'>{t('builds.loading')}</p>
            ) : items.length === 0 ? (
              <div className='flex flex-col items-center justify-center gap-3 py-12 text-center'>
                <CardTitle className='text-base'>{t('builds.empty.title')}</CardTitle>
                <CardDescription className='max-w-md'>{t('builds.empty.description')}</CardDescription>
                {canTrigger && (
                  <Button type='button' onClick={() => setTriggerOpen(true)}>
                    <IconPlayerPlay className='mr-1.5 h-4 w-4' />
                    {t('builds.trigger')}
                  </Button>
                )}
              </div>
            ) : (
              <>
                <div className='overflow-x-auto'>
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>{t('builds.col.number')}</TableHead>
                        <TableHead>{t('builds.col.service')}</TableHead>
                        <TableHead>{t('builds.col.job')}</TableHead>
                        <TableHead>{t('builds.col.branchCommit')}</TableHead>
                        <TableHead>{t('builds.col.status')}</TableHead>
                        <TableHead>{t('builds.col.result')}</TableHead>
                        <TableHead>{t('builds.col.duration')}</TableHead>
                        <TableHead>{t('builds.col.started')}</TableHead>
                        <TableHead>{t('builds.col.triggeredBy')}</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {items.map((item) => (
                        <TableRow key={item.id} className='hover:bg-muted/40'>
                          <TableCell className='font-mono font-medium'>
                            <Link
                              href={`/dashboard/builds/${item.id}`}
                              className='text-sky-400 underline-offset-4 hover:underline'
                            >
                              {item.build_number != null ? `#${item.build_number}` : `Q-${item.queue_id ?? item.id.slice(0, 6)}`}
                            </Link>
                          </TableCell>
                          <TableCell>{item.service_name || '-'}</TableCell>
                          <TableCell className='font-mono text-xs'>
                            <Link href={`/dashboard/builds/${item.id}`} className='hover:underline'>
                              {item.job_name}
                            </Link>
                          </TableCell>
                          <TableCell className='font-mono text-xs'>
                            {item.branch || '-'}
                            {item.commit_sha ? ` · ${item.commit_sha.slice(0, 7)}` : ''}
                          </TableCell>
                          <TableCell>
                            <BuildStatusBadge status={item.status} />
                          </TableCell>
                          <TableCell className='font-mono text-xs uppercase'>
                            {item.result || '-'}
                          </TableCell>
                          <TableCell className='font-mono text-xs'>
                            {formatDurationMs(item.duration_ms)}
                          </TableCell>
                          <TableCell className='text-muted-foreground text-xs'>
                            {item.started_at
                              ? new Date(item.started_at).toLocaleString()
                              : item.created_at
                                ? new Date(item.created_at).toLocaleString()
                                : '-'}
                          </TableCell>
                          <TableCell className='text-muted-foreground text-xs'>
                            {item.triggered_by_email || '-'}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
                <div className='mt-4 flex items-center justify-between text-xs'>
                  <span className='text-muted-foreground'>
                    {t('builds.pagination.showing')
                      .replace('{page}', String(page))
                      .replace('{totalPages}', String(totalPages))
                      .replace('{total}', String(total))}
                  </span>
                  <div className='flex gap-2'>
                    <Button
                      type='button'
                      size='sm'
                      variant='outline'
                      disabled={page <= 1}
                      onClick={() => setPage((p) => Math.max(1, p - 1))}
                    >
                      {t('builds.pagination.prev')}
                    </Button>
                    <Button
                      type='button'
                      size='sm'
                      variant='outline'
                      disabled={page >= totalPages}
                      onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    >
                      {t('builds.pagination.next')}
                    </Button>
                  </div>
                </div>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      <TriggerBuildDialog
        open={triggerOpen}
        onOpenChange={setTriggerOpen}
        services={services}
        canOperateConnectors={canOperateConnectors}
      />
    </PageContainer>
  );
}
