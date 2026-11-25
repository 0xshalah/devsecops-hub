'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import {
  IconArrowUpRight,
  IconEdit,
  IconPlayerPlay,
  IconPlus,
  IconServer
} from '@tabler/icons-react';
import { toast } from 'sonner';
import { AccessRestricted } from '@/components/access-restricted';
import PageContainer from '@/components/layout/page-container';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { useScanRunsRealtime } from '@/hooks/use-scan-runs-realtime';
import { apiFetch } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

type ExposureTier = 'internet_facing_prod' | 'internal_prod' | 'staging' | 'dev';

interface ServiceItem {
  id: string;
  name: string;
  slug: string;
  exposure_tier: ExposureTier;
  repo_url?: string | null;
  default_branch: string;
  owner_team?: string | null;
  open_findings_count: number;
  open_kev_count: number;
  last_scan_verdict?: string | null;
  last_scan_at?: string | null;
}

const EXPOSURE_LABELS: Record<ExposureTier, string> = {
  internet_facing_prod: 'Internet-Facing Prod',
  internal_prod: 'Internal Prod',
  staging: 'Staging',
  dev: 'Development'
};

export default function ServicesPage() {
  const { me, can, loading: permLoading } = usePermissions();
  const canRead = can('metrics:read');
  const canWrite = can('policies:write');
  const canTrigger = can('scans:trigger');
  const workspaceId = me?.active_workspace?.id ?? null;
  const inFlightRef = useRef(false);
  const debounceTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const [items, setItems] = useState<ServiceItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Add / Edit service modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<ServiceItem | null>(null);
  const [name, setName] = useState('');
  const [exposureTier, setExposureTier] = useState<ExposureTier>('internal_prod');
  const [repoUrl, setRepoUrl] = useState('');
  const [defaultBranch, setDefaultBranch] = useState('main');
  const [saving, setSaving] = useState(false);

  // Quick Run Scan modal
  const [scanTarget, setScanTarget] = useState<ServiceItem | null>(null);
  const [scanBranch, setScanBranch] = useState('main');
  const [triggering, setTriggering] = useState(false);

  const loadServicesSilent = useCallback(async () => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    try {
      const res = await apiFetch('/api/v1/services').catch(() => null);
      if (res?.ok) {
        const d = await res.json();
        setItems(Array.isArray(d.items) ? d.items : []);
      }
    } finally {
      inFlightRef.current = false;
    }
  }, []);

  const loadServices = useCallback(async () => {
    setLoading(true);
    setError(null);
    const res = await apiFetch('/api/v1/services').catch(() => null);
    if (!res?.ok) {
      setError('Failed to load workspace services.');
      setLoading(false);
      return;
    }
    const d = await res.json();
    setItems(Array.isArray(d.items) ? d.items : []);
    setLoading(false);
  }, []);

  useEffect(() => {
    if (permLoading || !canRead) return;
    let active = true;
    void apiFetch('/api/v1/services')
      .then(async (res) => {
        if (!active) return;
        if (!res.ok) {
          setError('Failed to load workspace services.');
          setLoading(false);
          return;
        }
        const d = await res.json();
        if (!active) return;
        setItems(Array.isArray(d.items) ? d.items : []);
        setLoading(false);
      })
      .catch(() => {
        if (!active) return;
        setError('Failed to load workspace services.');
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [permLoading, canRead]);

  useEffect(() => {
    return () => {
      if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    };
  }, []);

  const handleRealtimeEvent = useCallback(() => {
    if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    debounceTimerRef.current = setTimeout(() => {
      void loadServicesSilent();
    }, 1000);
  }, [loadServicesSilent]);

  const { status: rtStatus, reconnect } = useScanRunsRealtime({
    workspaceId: canRead ? workspaceId : null,
    onEvent: handleRealtimeEvent
  });

  if (permLoading) {
    return <PageContainer><div className='p-6 text-sm text-muted-foreground'>Loading permissions...</div></PageContainer>;
  }
  if (!canRead) {
    return <AccessRestricted requiredPermission='metrics:read' />;
  }

  function openAdd() {
    setEditing(null);
    setName('');
    setExposureTier('internal_prod');
    setRepoUrl('');
    setDefaultBranch('main');
    setModalOpen(true);
  }

  function openEdit(svc: ServiceItem) {
    setEditing(svc);
    setName(svc.name);
    setExposureTier(svc.exposure_tier || 'internal_prod');
    setRepoUrl(svc.repo_url || '');
    setDefaultBranch(svc.default_branch || 'main');
    setModalOpen(true);
  }

  async function handleSaveService(e: React.FormEvent) {
    e.preventDefault();
    if (!canWrite) return;
    setSaving(true);
    const url = editing ? `/api/v1/services/${editing.id}` : '/api/v1/services';
    const method = editing ? 'PATCH' : 'POST';
    const res = await apiFetch(url, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: name.trim(),
        exposure_tier: exposureTier,
        repo_url: repoUrl.trim() || null,
        default_branch: defaultBranch.trim() || 'main'
      })
    }).catch(() => null);
    setSaving(false);
    if (!res?.ok) {
      const body = res ? await res.json().catch(() => ({})) : {};
      toast.error(body.detail || 'Failed to save service.');
      return;
    }
    toast.success(editing ? 'Service updated.' : 'Service created.');
    setModalOpen(false);
    void loadServices();
  }

  async function handleQuickScan(e: React.FormEvent) {
    e.preventDefault();
    if (!scanTarget || !canTrigger) return;
    setTriggering(true);
    const res = await apiFetch('/api/v1/scan-runs/trigger', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        service_id: scanTarget.id,
        branch: scanBranch.trim() || scanTarget.default_branch || 'main'
      })
    }).catch(() => null);
    setTriggering(false);
    if (!res?.ok) {
      const body = res ? await res.json().catch(() => ({})) : {};
      toast.error(body.detail || 'Failed to queue scan.');
      return;
    }
    toast.success(`Scan queued for ${scanTarget.name} (${scanBranch}).`);
    setScanTarget(null);
    void loadServices();
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div>
            <h1 className='text-2xl font-bold tracking-tight'>Services</h1>
            <p className='text-sm text-muted-foreground'>
              Tracked microservices, RBVM exposure tiers, open KEV backlog, and on-demand scan triggers.
            </p>
          </div>
          <div className='flex flex-wrap items-center gap-2'>
            <Badge
              variant='outline'
              className={
                rtStatus === 'live'
                  ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
                  : 'border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-400'
              }
            >
              <span
                className={`mr-1.5 inline-block size-2 rounded-full ${
                  rtStatus === 'live' ? 'bg-emerald-500' : 'bg-amber-500'
                }`}
              />
              {rtStatus === 'live' ? 'Live' : 'Reconnecting'}
            </Badge>
            {rtStatus !== 'live' && (
              <Button size='sm' variant='outline' onClick={reconnect}>
                Reconnect
              </Button>
            )}
            {canWrite && (
              <Button onClick={openAdd}>
                <IconPlus className='mr-1.5 h-4 w-4' />
                Add Service
              </Button>
            )}
          </div>
        </div>

        {error && (
          <div className='rounded-md border border-destructive/40 bg-destructive/10 px-4 py-2.5 text-sm text-destructive'>
            {error}
          </div>
        )}

        {loading ? (
          <div className='text-sm text-muted-foreground'>Loading services...</div>
        ) : items.length === 0 ? (
          <Card>
            <CardContent className='flex flex-col items-center justify-center py-12 text-center'>
              <IconServer className='mb-3 h-10 w-10 text-muted-foreground/60' />
              <p className='text-sm font-medium'>No services registered yet.</p>
              <p className='mt-1 text-xs text-muted-foreground'>
                Add a microservice or ingest a SARIF scan to populate your workspace inventory.
              </p>
            </CardContent>
          </Card>
        ) : (
          <div className='grid gap-4 md:grid-cols-2 lg:grid-cols-3'>
            {items.map((svc) => (
              <Card key={svc.id} className='flex flex-col justify-between'>
                <CardHeader className='space-y-1.5'>
                  <div className='flex items-start justify-between gap-2'>
                    <div className='min-w-0'>
                      <CardTitle className='truncate text-base'>{svc.name}</CardTitle>
                      <CardDescription className='truncate font-mono text-xs'>{svc.slug}</CardDescription>
                    </div>
                    {canWrite && (
                      <Button size='icon' variant='ghost' aria-label='Edit service' onClick={() => openEdit(svc)}>
                        <IconEdit className='h-4 w-4' />
                      </Button>
                    )}
                  </div>
                  <div className='flex flex-wrap gap-1.5 pt-1'>
                    <Badge variant={svc.exposure_tier === 'internet_facing_prod' ? 'destructive' : 'secondary'}>
                      {EXPOSURE_LABELS[svc.exposure_tier] ?? svc.exposure_tier}
                    </Badge>
                    <Badge
                      variant={
                        svc.last_scan_verdict === 'FAIL'
                          ? 'destructive'
                          : svc.last_scan_verdict === 'PASS'
                            ? 'default'
                            : 'outline'
                      }
                    >
                      Gate: {svc.last_scan_verdict ?? 'No runs'}
                    </Badge>
                  </div>
                </CardHeader>
                <CardContent className='space-y-4'>
                  <div className='grid grid-cols-2 gap-2 rounded-md border bg-muted/30 p-3 text-xs tabular-nums'>
                    <div>
                      <div className='text-muted-foreground'>Open Findings</div>
                      <div className='text-lg font-semibold'>{svc.open_findings_count}</div>
                    </div>
                    <div>
                      <div className='text-muted-foreground'>Open KEV</div>
                      <div className={`text-lg font-semibold ${svc.open_kev_count > 0 ? 'text-destructive' : ''}`}>
                        {svc.open_kev_count}
                      </div>
                    </div>
                  </div>

                  <div className='flex flex-wrap items-center justify-between gap-2'>
                    <Button
                      size='sm'
                      variant='outline'
                      render={<Link href={`/dashboard/findings?service_id=${encodeURIComponent(svc.id)}`} aria-label={`View findings for ${svc.name}`} />}
                    >
                      Findings
                      <IconArrowUpRight className='ml-1 h-3.5 w-3.5' />
                    </Button>
                    {canTrigger && (
                      <Button
                        size='sm'
                        onClick={() => {
                          setScanTarget(svc);
                          setScanBranch(svc.default_branch || 'main');
                        }}
                      >
                        <IconPlayerPlay className='mr-1.5 h-3.5 w-3.5' />
                        Run Scan
                      </Button>
                    )}
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}

        {/* Add / Edit Service Modal */}
        <Dialog open={modalOpen} onOpenChange={setModalOpen}>
          <DialogContent className='sm:max-w-md'>
            <DialogHeader>
              <DialogTitle>{editing ? 'Edit Service' : 'Add Service'}</DialogTitle>
              <DialogDescription>
                Exposure tier directly weights composite RBVM priority scores for this service.
              </DialogDescription>
            </DialogHeader>
            <form onSubmit={handleSaveService} className='space-y-4'>
              <div className='space-y-1.5'>
                <Label htmlFor='svc-name'>Service Name</Label>
                <Input id='svc-name' required placeholder='payments-api' value={name} onChange={(e) => setName(e.target.value)} />
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='svc-tier'>Exposure Tier</Label>
                <select
                  id='svc-tier'
                  value={exposureTier}
                  onChange={(e) => setExposureTier(e.target.value as ExposureTier)}
                  className='bg-background h-9 w-full rounded-md border px-3 text-sm'
                >
                  <option value='internet_facing_prod'>Internet-Facing Production</option>
                  <option value='internal_prod'>Internal Production</option>
                  <option value='staging'>Staging</option>
                  <option value='dev'>Development</option>
                </select>
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='svc-repo'>Repository URL (optional)</Label>
                <Input id='svc-repo' placeholder='https://github.com/org/payments-api' value={repoUrl} onChange={(e) => setRepoUrl(e.target.value)} />
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='svc-branch'>Default Branch</Label>
                <Input id='svc-branch' required value={defaultBranch} onChange={(e) => setDefaultBranch(e.target.value)} />
              </div>
              <DialogFooter>
                <Button type='button' variant='outline' onClick={() => setModalOpen(false)}>Cancel</Button>
                <Button type='submit' disabled={saving}>{saving ? 'Saving...' : editing ? 'Save Changes' : 'Create Service'}</Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>

        {/* Quick Run Scan Modal */}
        <Dialog open={Boolean(scanTarget)} onOpenChange={(o) => !o && setScanTarget(null)}>
          <DialogContent className='sm:max-w-md'>
            <DialogHeader>
              <DialogTitle>Run Scan: {scanTarget?.name}</DialogTitle>
              <DialogDescription>
                Trigger a scan-only pipeline run for this service without deploying.
              </DialogDescription>
            </DialogHeader>
            <form onSubmit={handleQuickScan} className='space-y-4'>
              <div className='space-y-1.5'>
                <Label htmlFor='quick-branch'>Branch / Git Ref</Label>
                <Input id='quick-branch' required value={scanBranch} onChange={(e) => setScanBranch(e.target.value)} />
              </div>
              <DialogFooter>
                <Button type='button' variant='outline' onClick={() => setScanTarget(null)}>Cancel</Button>
                <Button type='submit' disabled={triggering}>{triggering ? 'Queueing...' : 'Trigger Scan'}</Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      </div>
    </PageContainer>
  );
}
