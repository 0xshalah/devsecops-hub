'use client';

import { useCallback, useEffect, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { IconEdit, IconPlayerPlay, IconPlus, IconTrash } from '@tabler/icons-react';
import { toast } from 'sonner';
import { AccessRestricted } from '@/components/access-restricted';
import { useI18n } from '@/components/i18n/locale-provider';
import PageContainer from '@/components/layout/page-container';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { apiFetch } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

type HealthStatus = 'healthy' | 'degraded' | 'auth_error' | 'unreachable' | 'unknown';

interface ConnectorCardItem {
  id: string;
  name: string;
  provider: string;
  baseUrl: string;
  healthStatus: HealthStatus;
  lastSyncedAt: string | null;
  lastWebhookAt: string | null;
  lastErrorSanitized: string | null;
  cooldownRemaining: number;
  jobName: string | null;
  environment: 'local' | 'vps' | 'cloud';
  priority: number;
  isDefault: boolean;
  timeoutSeconds: number;
}

function statusVariant(status: HealthStatus): 'default' | 'secondary' | 'destructive' | 'outline' {
  if (status === 'healthy') return 'default';
  if (status === 'degraded' || status === 'unknown') return 'secondary';
  return 'destructive';
}

const CONNECTOR_PAGE_SIZE = 9;

const ENV_LABEL = {
  local: 'flex.connectors.environment.local',
  vps: 'flex.connectors.environment.vps',
  cloud: 'flex.connectors.environment.cloud'
} as const;

function mapConnector(c: Record<string, unknown>): ConnectorCardItem {
  return {
    id: String(c.id),
    name: String(c.display_name ?? c.name ?? 'Connector'),
    provider: String(c.provider ?? 'github_actions'),
    baseUrl: String(c.base_url ?? ''),
    healthStatus: String(c.health_status ?? c.last_health_status ?? 'unknown') as HealthStatus,
    lastSyncedAt: c.last_sync_at ? String(c.last_sync_at).slice(0, 16).replace('T', ' ') : null,
    lastWebhookAt: c.last_webhook_at ? String(c.last_webhook_at).slice(0, 16).replace('T', ' ') : null,
    lastErrorSanitized: c.last_error_sanitized ? String(c.last_error_sanitized) : null,
    cooldownRemaining: 0,
    jobName: c.job_name ? String(c.job_name) : null,
    environment: (['local', 'vps', 'cloud'].includes(String(c.environment))
      ? String(c.environment)
      : 'cloud') as 'local' | 'vps' | 'cloud',
    priority: Number(c.priority ?? 100),
    isDefault: Boolean(c.is_default),
    timeoutSeconds: Number(c.timeout_seconds ?? 10)
  };
}

export default function ConnectorsPage() {
  const router = useRouter();
  const { t } = useI18n();
  const { can, loading: permLoading } = usePermissions();
  const canRead = can('connectors:read');
  const canOperate = can('connectors:operate');
  const canWrite = can('connectors:write');
  const [items, setItems] = useState<ConnectorCardItem[]>([]);
  const [search, setSearch] = useState('');
  const [providerFilter, setProviderFilter] = useState('');
  const [healthFilter, setHealthFilter] = useState('');
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [testingId, setTestingId] = useState<string | null>(null);
  const [syncingId, setSyncingId] = useState<string | null>(null);
  const [triggerTarget, setTriggerTarget] = useState<ConnectorCardItem | null>(null);
  const [triggerJob, setTriggerJob] = useState('');
  const [triggerStrategy, setTriggerStrategy] = useState<'explicit' | 'auto'>('explicit');
  const [triggerAttempts, setTriggerAttempts] = useState<
    Array<{ name: string; status: string; error?: string | null; queue_url?: string | null }>
  >([]);
  const [recentTriggers, setRecentTriggers] = useState<
    Array<{ id: string; status: string; job_name: string; created_at: string }>
  >([]);
  const [triggering, setTriggering] = useState(false);

  // Create / Edit Connector modal state
  const [openAdd, setOpenAdd] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [provider, setProvider] = useState<'github_actions' | 'jenkins' | 'gitlab'>('github_actions');
  const [displayName, setDisplayName] = useState('');
  const [baseUrl, setBaseUrl] = useState('https://api.github.com');
  const [ghAuthMode, setGhAuthMode] = useState<'github_app' | 'pat'>('github_app');
  const [ownerRepo, setOwnerRepo] = useState('');
  const [workflowId, setWorkflowId] = useState('security-scan.yml');
  const [appId, setAppId] = useState('');
  const [installationId, setInstallationId] = useState('');
  const [privateKeyPem, setPrivateKeyPem] = useState('');
  const [token, setToken] = useState('');
  const [jenkinsUser, setJenkinsUser] = useState('');
  const [jenkinsPreset, setJenkinsPreset] = useState<'local' | 'vps' | 'cloud' | 'custom'>('local');
  const [probeState, setProbeState] = useState<'idle' | 'ok' | 'error'>('idle');
  const [probeMessage, setProbeMessage] = useState('');
  const [jenkinsJobs, setJenkinsJobs] = useState<string[]>([]);
  const [probing, setProbing] = useState(false);
  const [jobName, setJobName] = useState('devsecops-hub-ci');
  const [environment, setEnvironment] = useState<'local' | 'vps' | 'cloud'>('cloud');
  const [priority, setPriority] = useState(100);
  const [isDefault, setIsDefault] = useState(false);
  const [timeoutSeconds, setTimeoutSeconds] = useState(10);
  const [saving, setSaving] = useState(false);

  // Delete confirmation
  const [deleteTarget, setDeleteTarget] = useState<ConnectorCardItem | null>(null);
  const [deleting, setDeleting] = useState(false);

  const loadConnectors = useCallback(
    async (next?: { page?: number; health?: string; provider?: string; q?: string }) => {
      const nextPage = next?.page ?? page;
      const health = next?.health ?? healthFilter;
      const provider = next?.provider ?? providerFilter;
      const query = next?.q ?? search;
      setLoading(true);
      const params = new URLSearchParams({
        page: String(nextPage),
        page_size: String(CONNECTOR_PAGE_SIZE)
      });
      if (health) params.set('health', health);
      if (provider) params.set('provider', provider);
      if (query.trim()) params.set('q', query.trim());
      const res = await apiFetch(`/api/v1/connectors?${params.toString()}`).catch(() => null);
      if (res?.ok) {
        const body = await res.json();
        setItems((Array.isArray(body.items) ? body.items : []).map(mapConnector));
        setTotal(Number(body.total ?? 0));
      }
      setLoading(false);
    },
    [healthFilter, page, providerFilter, search]
  );

  useEffect(() => {
    if (permLoading || !canRead) return;
    let active = true;
    void apiFetch(`/api/v1/connectors?page=1&page_size=${CONNECTOR_PAGE_SIZE}`)
      .then(async (res) => {
        if (!active) return;
        if (res.ok) {
          const body = await res.json();
          const mapped: ConnectorCardItem[] = (body.items ?? []).map(mapConnector);
          if (active) {
            setItems(mapped);
            setTotal(Number(body.total ?? 0));
          }
        }
        if (active) setLoading(false);
      })
      .catch(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [permLoading, canRead]);

  function applyFilters() {
    setPage(1);
    void loadConnectors({ page: 1 });
  }

  function changeHealthFilter(value: string) {
    setHealthFilter(value);
    setPage(1);
    void loadConnectors({ page: 1, health: value });
  }

  function changeProviderFilter(value: string) {
    setProviderFilter(value);
    setPage(1);
    void loadConnectors({ page: 1, provider: value });
  }

  function pageBy(delta: number) {
    const next = Math.max(page + delta, 1);
    setPage(next);
    void loadConnectors({ page: next });
  }

  useEffect(() => {
    const timer = setInterval(() => {
      setItems((prev) =>
        prev.map((c) => (c.cooldownRemaining > 0 ? { ...c, cooldownRemaining: c.cooldownRemaining - 1 } : c))
      );
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  const searchParams = useSearchParams();
  const newParam = searchParams.get('new');
  useEffect(() => {
    if (!permLoading && canWrite && newParam === 'jenkins') {
      openCreateModal('jenkins');
    }
  }, [permLoading, canWrite, newParam]);

  if (permLoading) {
    return <PageContainer><div className='p-6 text-sm text-muted-foreground'>{t('pagesD.connectors.loadingPermissions')}</div></PageContainer>;
  }
  if (!canRead) {
    return <AccessRestricted requiredPermission='connectors:read' />;
  }

  function openCreateModal(initialProvider: 'github_actions' | 'jenkins' = 'github_actions') {
    setEditingId(null);
    setProvider(initialProvider);
    setDisplayName('');
    setBaseUrl(initialProvider === 'jenkins' ? 'http://localhost:8080' : 'https://api.github.com');
    setGhAuthMode('github_app');
    setOwnerRepo('');
    setWorkflowId('security-scan.yml');
    setAppId('');
    setInstallationId('');
    setPrivateKeyPem('');
    setToken('');
    setJenkinsUser('');
    setJenkinsPreset(initialProvider === 'jenkins' ? 'local' : 'custom');
    setProbeState('idle');
    setProbeMessage('');
    setJenkinsJobs([]);
    setJobName('devsecops-hub-ci');
    setEnvironment(initialProvider === 'jenkins' ? 'local' : 'cloud');
    setPriority(100);
    setIsDefault(false);
    setTimeoutSeconds(10);
    setOpenAdd(true);
  }

  function openEditModal(item: ConnectorCardItem) {
    setEditingId(item.id);
    const prov = item.provider === 'jenkins' || item.provider === 'gitlab' ? item.provider : 'github_actions';
    setProvider(prov);
    setDisplayName(item.name);
    setBaseUrl(item.baseUrl);
    setToken('');
    setJenkinsUser('');
    setJenkinsPreset('custom');
    setProbeState('idle');
    setProbeMessage('');
    setJenkinsJobs([]);
    setPrivateKeyPem('');
    setAppId('');
    setInstallationId('');
    setJobName(item.jobName ?? 'devsecops-hub-ci');
    setEnvironment(item.environment);
    setPriority(item.priority);
    setIsDefault(item.isDefault);
    setTimeoutSeconds(item.timeoutSeconds);
    setOpenAdd(true);
  }

  function jenkinsSecret(): string {
    const username = jenkinsUser.trim();
    const apiToken = token.trim();
    if (!username) return apiToken;
    return `${username}:${apiToken}`;
  }

  function applyJenkinsPreset(preset: 'local' | 'vps' | 'cloud' | 'custom') {
    setJenkinsPreset(preset);
    setProbeState('idle');
    setProbeMessage('');
    setJenkinsJobs([]);
    if (preset === 'local') {
      setBaseUrl('http://localhost:8080');
      setEnvironment('local');
      setPriority(100);
      setTimeoutSeconds(10);
      setJobName('devsecops-hub-ci');
    } else if (preset === 'vps') {
      setBaseUrl('https://jenkins.example.com');
      setEnvironment('vps');
      setPriority(200);
      setTimeoutSeconds(15);
    } else if (preset === 'cloud') {
      setBaseUrl('https://jenkins.example.com');
      setEnvironment('cloud');
      setPriority(300);
      setTimeoutSeconds(30);
    }
  }

  async function probeConnector(includeJobs = false) {
    if (!baseUrl.trim()) {
      toast.error(t('pagesD.connectors.error.requiredNameUrl'));
      return;
    }
    if (provider === 'jenkins' && !editingId && (!token.trim() || !jenkinsUser.trim())) {
      toast.error(t('flex.connectors.probe.credentialsRequired'));
      return;
    }
    setProbing(true);
    setProbeState('idle');
    setProbeMessage('');
    const res = await apiFetch('/api/v1/connectors/probe', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        provider,
        base_url: baseUrl.trim(),
        api_token: provider === 'jenkins' ? jenkinsSecret() : token.trim(),
        connector_id: editingId || undefined,
        include_jobs: includeJobs,
        timeout_seconds: Math.min(Math.max(timeoutSeconds, 1), 30)
      })
    }).catch(() => null);
    setProbing(false);
    const data = res?.ok ? await res.json().catch(() => null) : null;
    if (!res?.ok || !data) {
      setProbeState('error');
      setProbeMessage(t('flex.connectors.probe.failed'));
      return;
    }
    if (data.health_status === 'healthy') {
      setProbeState('ok');
      setProbeMessage(
        data.jenkins_version
          ? t('flex.connectors.probe.okVersion', { version: data.jenkins_version })
          : t('flex.connectors.probe.ok')
      );
      setJenkinsJobs(Array.isArray(data.jobs) ? data.jobs : []);
      if (includeJobs && Array.isArray(data.jobs) && data.jobs.length === 0) {
        setProbeMessage(t('flex.connectors.probe.noJobs'));
      }
    } else {
      setProbeState('error');
      setProbeMessage(String(data.error ?? t('flex.connectors.probe.failed')));
    }
  }

  async function handleSaveConnector() {
    const secretToken =
      provider === 'jenkins'
        ? jenkinsSecret()
        : provider === 'github_actions' && ghAuthMode === 'github_app'
        ? appId.trim() || installationId.trim() || privateKeyPem.trim()
          ? JSON.stringify({ app_id: appId.trim(), installation_id: installationId.trim(), private_key_pem: privateKeyPem })
          : ''
        : token.trim();

    if (!displayName.trim() || !baseUrl.trim()) {
      toast.error(t('pagesD.connectors.error.requiredNameUrl'));
      return;
    }
    if (provider === 'jenkins') {
      const hasUser = Boolean(jenkinsUser.trim());
      const hasToken = Boolean(token.trim());
      if (!editingId && (!hasUser || !hasToken)) {
        toast.error(t('flex.connectors.probe.credentialsRequired'));
        return;
      }
      if (editingId && hasUser !== hasToken) {
        toast.error(t('flex.connectors.probe.credentialsPairRequired'));
        return;
      }
    }
    if (!editingId && !secretToken) {
      toast.error(t('pagesD.connectors.error.credentialsRequired'));
      return;
    }

    setSaving(true);
    const payload: Record<string, unknown> = {
      name: displayName.trim(),
      base_url: baseUrl.trim(),
      environment,
      priority,
      is_default: isDefault,
      timeout_seconds: timeoutSeconds
    };
    if (provider === 'jenkins') {
      payload.job_name = jobName.trim() || undefined;
    }
    if (!editingId) {
      payload.provider = provider;
      payload.api_token = secretToken;
    } else if (secretToken) {
      // Only overwrite the stored encrypted credential if the user provided a replacement.
      payload.api_token = secretToken;
    }

    const url = editingId ? `/api/v1/connectors/${editingId}` : '/api/v1/connectors';
    const method = editingId ? 'PATCH' : 'POST';
    const res = await apiFetch(url, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    }).catch(() => null);
    setSaving(false);
    if (!res?.ok) {
      const err = await res?.text().catch(() => '');
      toast.error(err || t('pagesD.connectors.error.save'));
      return;
    }
    toast.success(
      editingId ? t('pagesD.connectors.toast.updated') : t('pagesD.connectors.toast.created')
    );
    setOpenAdd(false);
    setEditingId(null);
    setToken('');
    setPrivateKeyPem('');
    void loadConnectors();
  }

  async function handleDeleteConnector() {
    if (!deleteTarget || !canWrite) return;
    setDeleting(true);
    const res = await apiFetch(`/api/v1/connectors/${deleteTarget.id}`, { method: 'DELETE' }).catch(() => null);
    setDeleting(false);
    setDeleteTarget(null);
    if (!res?.ok) {
      toast.error(t('pagesD.connectors.error.delete'));
      return;
    }
    toast.success(t('pagesD.connectors.toast.deleted'));
    void loadConnectors();
  }

  async function handleTestConnection(id: string) {
    setTestingId(id);
    const res = await apiFetch(`/api/v1/connectors/${id}/test`, { method: 'POST' }).catch(() => null);
    if (res?.ok) {
      const data = await res.json();
      setItems((prev) =>
        prev.map((c) =>
          c.id === id
            ? { ...c, healthStatus: data.health_status, lastErrorSanitized: data.last_error_sanitized }
            : c
        )
      );
    }
    setTestingId(null);
  }

  async function handleSyncNow(id: string) {
    setSyncingId(id);
    const res = await apiFetch(`/api/v1/connectors/${id}/sync`, { method: 'POST' }).catch(() => null);
    const retryAfter = Number(res?.headers.get('Retry-After') ?? 60);
    setItems((prev) =>
      prev.map((c) =>
        c.id === id
          ? {
              ...c,
              cooldownRemaining: Number.isFinite(retryAfter) && retryAfter > 0 ? retryAfter : 60,
              lastSyncedAt: res?.ok ? t('pagesD.connectors.queued') : c.lastSyncedAt
            }
          : c
      )
    );
    setSyncingId(null);
  }

  function openTriggerDialog(item: ConnectorCardItem) {
    setTriggerTarget(item);
    setTriggerJob(item.jobName ?? 'devsecops-hub-ci');
    setTriggerStrategy('explicit');
    setTriggerAttempts([]);
    void apiFetch('/api/v1/ci/triggers?limit=5')
      .then(async (res) => {
        if (!res.ok) return;
        const body = await res.json().catch(() => null);
        setRecentTriggers(Array.isArray(body?.items) ? body.items : []);
      })
      .catch(() => undefined);
  }

  async function handleTriggerBuild() {
    if (!triggerTarget) return;
    setTriggering(true);
    setTriggerAttempts([]);
    const res = await apiFetch('/api/v1/ci/trigger', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(
        triggerStrategy === 'auto'
          ? { job_name: triggerJob.trim() || undefined, strategy: 'auto' }
          : {
              connector_id: triggerTarget.id,
              job_name: triggerJob.trim() || undefined,
              strategy: 'explicit'
            }
      )
    }).catch(() => null);

    const data = res ? await res.json().catch(() => null) : null;
    const attempts = Array.isArray(data?.attempts) ? data.attempts : [];
    setTriggerAttempts(attempts);
    if (res?.ok) {
      const name = String(data?.connector_name ?? triggerTarget.name);
      toast.success(t('pagesD.connectors.trigger.queued', { job: String(data?.job_name ?? triggerJob) }), {
        description: name
      });
      if (typeof data?.build_id === 'string' && data.build_id) {
        setTriggerTarget(null);
        setTriggering(false);
        router.push(`/dashboard/builds/${data.build_id}`);
        return;
      }
    } else if (data?.status === 'unknown') {
      toast.error(t('flex.connectors.trigger.unknown'), {
        description: t('flex.connectors.trigger.retryHint')
      });
    } else {
      const firstError = attempts.find((a: { error?: string }) => a.error)?.error;
      toast.error(String(firstError ?? data?.error ?? t('pagesD.connectors.trigger.failed')));
    }
    setTriggering(false);
  }

  async function handleMakeDefault(id: string) {
    const res = await apiFetch(`/api/v1/connectors/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ is_default: true })
    }).catch(() => null);
    if (!res?.ok) {
      toast.error(t('pagesD.connectors.error.save'));
      return;
    }
    toast.success(t('flex.connectors.makeDefault'));
    void loadConnectors();
  }

  const shown = items;

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div>
            <h1 className='text-2xl font-semibold tracking-tight'>{t('pagesD.connectors.title')}</h1>
            <p className='text-muted-foreground text-sm'>
              {t('pagesD.connectors.subtitle')}
            </p>
          </div>
          {canWrite && (
            <Button onClick={() => openCreateModal()}>
              <IconPlus className='mr-1.5 h-4 w-4' />
              {t('pagesD.connectors.add')}
            </Button>
          )}
        </div>

        {loading ? (
          <p className='text-muted-foreground text-sm'>{t('pagesD.connectors.loading')}</p>
        ) : items.length === 0 ? (
          <Card>
            <CardHeader>
              <CardTitle className='text-base'>{t('pagesD.connectors.empty.title')}</CardTitle>
              <CardDescription>{t('pagesD.connectors.empty.description')}</CardDescription>
            </CardHeader>
          </Card>
        ) : (
          <div className='grid gap-4 md:grid-cols-2'>
            <div className='md:col-span-2 flex flex-wrap items-center gap-2'>
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') applyFilters();
                }}
                placeholder={t('flex.search.connectors')}
                className='max-w-sm'
              />
              <Button size='sm' variant='outline' onClick={applyFilters} disabled={loading}>
                {t('flex.connectors.apply')}
              </Button>
              <select
                aria-label={t('flex.connectors.provider')}
                value={providerFilter}
                onChange={(e) => changeProviderFilter(e.target.value)}
                className="border-input bg-background h-8 rounded-md border px-2 text-sm"
              >
                <option value=''>{t('flex.connectors.anyProvider')}</option>
                <option value='jenkins'>jenkins</option>
                <option value='github_actions'>github_actions</option>
                <option value='gitlab'>gitlab</option>
                <option value='sarif'>sarif</option>
                <option value='sonarqube'>sonarqube</option>
                <option value='snyk'>snyk</option>
                <option value='trivy'>trivy</option>
              </select>
              <select
                aria-label={t('flex.connectors.health')}
                value={healthFilter}
                onChange={(e) => changeHealthFilter(e.target.value)}
                className="border-input bg-background h-8 rounded-md border px-2 text-sm"
              >
                <option value=''>{t('flex.connectors.anyHealth')}</option>
                <option value='healthy'>healthy</option>
                <option value='degraded'>degraded</option>
                <option value='auth_error'>auth_error</option>
                <option value='unreachable'>unreachable</option>
                <option value='unknown'>unknown</option>
              </select>
              <span className='text-muted-foreground ml-auto text-xs tabular-nums'>
                {t('flex.connectors.pager.showing', { shown: items.length, total })}
              </span>
            </div>
            {shown.map((item) => (
              <Card key={item.id} className='flex flex-col justify-between'>
                <CardHeader className='flex flex-row items-start justify-between gap-2'>
                  <div>
                    <CardTitle className='flex items-center gap-2 text-base'>
                      {item.name}
                      <Badge variant='outline' className='font-mono text-[11px]'>{item.provider}</Badge>
                      <Badge variant='secondary'>{t(ENV_LABEL[item.environment])}</Badge>
                      {item.isDefault && <Badge>{t('flex.connectors.default')}</Badge>}
                    </CardTitle>
                    <CardDescription className='font-mono text-xs'>
                      {item.baseUrl} · P{item.priority} · {item.timeoutSeconds}s
                    </CardDescription>
                  </div>
                  <Badge variant={statusVariant(item.healthStatus)}>{item.healthStatus}</Badge>
                </CardHeader>

                <CardContent className='space-y-3 text-sm'>
                  <div className='grid grid-cols-2 gap-2 rounded-md border p-3 tabular-nums'>
                    <div>
                      <div className='text-muted-foreground text-xs'>{t('pagesD.connectors.lastSynced')}</div>
                      <div className='font-medium'>{item.lastSyncedAt ?? t('pagesD.connectors.never')}</div>
                    </div>
                    <div>
                      <div className='text-muted-foreground text-xs'>{t('pagesD.connectors.lastWebhook')}</div>
                      <div className='font-medium'>{item.lastWebhookAt ?? t('pagesD.connectors.never')}</div>
                    </div>
                  </div>

                  {item.lastErrorSanitized && (
                    <div className='border-destructive/40 bg-destructive/10 text-destructive rounded-md border px-3 py-2 text-xs'>
                      {item.lastErrorSanitized}
                    </div>
                  )}
                </CardContent>

                <CardFooter className='flex flex-wrap items-center justify-between gap-2'>
                  <div className='flex flex-wrap gap-2'>
                    {!canOperate ? (
                      <Badge variant='outline'>{t('pagesD.connectors.readOnly')}</Badge>
                    ) : (
                      <>
                        <Button variant='outline' size='sm' disabled={testingId === item.id} onClick={() => void handleTestConnection(item.id)}>
                          {testingId === item.id
                            ? t('pagesD.connectors.testing')
                            : t('pagesD.connectors.test')}
                        </Button>
                        {item.provider === 'jenkins' && can('connectors:operate') && (
                          <Button size='sm' disabled={triggering && triggerTarget?.id === item.id} onClick={() => openTriggerDialog(item)}>
                            <IconPlayerPlay className='mr-1.5 h-4 w-4' />
                            {t('pagesD.connectors.trigger.action')}
                          </Button>
                        )}
                        <Button size='sm' variant='outline' disabled={syncingId === item.id || item.cooldownRemaining > 0} onClick={() => void handleSyncNow(item.id)}>
                          {syncingId === item.id
                            ? t('pagesD.connectors.syncing')
                            : item.cooldownRemaining > 0
                              ? t('pagesD.connectors.syncNowCooldown', { seconds: item.cooldownRemaining })
                              : t('pagesD.connectors.syncNow')}
                        </Button>
                      </>
                    )}
                  </div>
                  {canWrite && (
                    <div className='flex items-center gap-1'>
                      {item.provider === 'jenkins' && !item.isDefault && (
                        <Button size='sm' variant='outline' onClick={() => void handleMakeDefault(item.id)}>
                          {t('flex.connectors.makeDefault')}
                        </Button>
                      )}
                      <Button size='icon' variant='ghost' aria-label={t('pagesD.connectors.editAria')} onClick={() => openEditModal(item)}>
                        <IconEdit className='h-4 w-4' />
                      </Button>
                      <Button size='icon' variant='ghost' aria-label={t('pagesD.connectors.deleteAria')} onClick={() => setDeleteTarget(item)}>
                        <IconTrash className='h-4 w-4 text-destructive' />
                      </Button>
                    </div>
                  )}
                </CardFooter>
              </Card>
            ))}
            <div className='md:col-span-2 flex items-center justify-between border-t pt-3'>
              <Button
                size='sm'
                variant='outline'
                disabled={page === 1 || loading}
                onClick={() => pageBy(-1)}
              >
                {t('flex.connectors.pager.prev')}
              </Button>
              <span className='font-mono text-xs text-muted-foreground tabular-nums'>
                {t('flex.connectors.pager.showing', { shown: items.length, total })}
              </span>
              <Button
                size='sm'
                variant='outline'
                disabled={page * CONNECTOR_PAGE_SIZE >= total || loading}
                onClick={() => pageBy(1)}
              >
                {t('flex.connectors.pager.next')}
              </Button>
            </div>
          </div>
        )}

        <Dialog open={openAdd} onOpenChange={setOpenAdd}>
          <DialogContent className='sm:max-w-lg'>
            <DialogHeader>
              <DialogTitle>
                {editingId ? t('pagesD.connectors.dialog.editTitle') : t('pagesD.connectors.dialog.addTitle')}
              </DialogTitle>
              <DialogDescription>
                {editingId
                  ? t('pagesD.connectors.dialog.editDescription')
                  : t('pagesD.connectors.dialog.addDescription')}
              </DialogDescription>
            </DialogHeader>
            <div className='space-y-3'>
              <div className='grid gap-3 sm:grid-cols-2'>
                <div className='space-y-1.5'>
                  <Label>{t('pagesD.connectors.dialog.provider')}</Label>
                  <select
                    disabled={Boolean(editingId)}
                    value={provider}
                    onChange={(e) => {
                      const p = e.target.value as 'github_actions' | 'jenkins' | 'gitlab';
                      setProvider(p);
                      setProbeState('idle');
                      setProbeMessage('');
                      setJenkinsJobs([]);
                      if (p === 'github_actions') {
                        setBaseUrl('https://api.github.com');
                        setJenkinsPreset('custom');
                      }
                      if (p === 'gitlab') {
                        setBaseUrl('https://gitlab.com');
                        setJenkinsPreset('custom');
                      }
                      if (p === 'jenkins') {
                        applyJenkinsPreset('local');
                      }
                    }}
                    className='bg-background h-9 w-full rounded-md border px-3 text-sm disabled:opacity-50'
                  >
                    <option value='github_actions'>GitHub Actions</option>
                    <option value='jenkins'>Jenkins</option>
                    <option value='gitlab'>GitLab CI</option>
                  </select>
                </div>
                <div className='space-y-1.5'>
                  <Label>{t('pagesD.connectors.dialog.displayName')}</Label>
                  <Input placeholder={t('pagesD.connectors.dialog.displayNamePlaceholder')} value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
                </div>
              </div>

              <div className='space-y-1.5'>
                <Label>{t('pagesD.connectors.dialog.baseUrl')}</Label>
                <Input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder='https://api.github.com' />
              </div>

              {provider === 'jenkins' && (
                <div className='space-y-3 rounded-md border p-3'>
                  <div className='space-y-1.5'>
                    <Label htmlFor='connector-preset'>{t('flex.connectors.preset.label')}</Label>
                    <select
                      id='connector-preset'
                      value={jenkinsPreset}
                      onChange={(e) =>
                        applyJenkinsPreset(e.target.value as 'local' | 'vps' | 'cloud' | 'custom')
                      }
                      className='bg-background h-9 w-full rounded-md border px-3 text-sm'
                    >
                      <option value='local'>{t('flex.connectors.preset.local')}</option>
                      <option value='vps'>{t('flex.connectors.preset.vps')}</option>
                      <option value='cloud'>{t('flex.connectors.preset.cloud')}</option>
                      <option value='custom'>{t('flex.connectors.preset.custom')}</option>
                    </select>
                    <p className='text-muted-foreground text-xs'>{t('flex.connectors.preset.hint')}</p>
                  </div>
                  <div className='space-y-1.5'>
                    <Label htmlFor='connector-jenkins-user'>{t('flex.connectors.username')}</Label>
                    <Input
                      id='connector-jenkins-user'
                      value={jenkinsUser}
                      onChange={(e) => setJenkinsUser(e.target.value)}
                      placeholder={editingId ? t('flex.connectors.usernameKeep') : 'admin'}
                      autoComplete='username'
                    />
                  </div>
                  <div className='space-y-1.5'>
                    <Label htmlFor='connector-job'>{t('pagesD.connectors.trigger.jobLabel')}</Label>
                    <Input
                      id='connector-job'
                      value={jobName}
                      onChange={(e) => setJobName(e.target.value)}
                      placeholder='devsecops-hub-ci'
                    />
                    <div className='flex flex-wrap items-center gap-2'>
                      <Button
                        type='button'
                        size='sm'
                        variant='outline'
                        disabled={probing || !canOperate}
                        onClick={() => void probeConnector(true)}
                      >
                        {probing ? t('flex.connectors.probe.running') : t('flex.connectors.browseJobs')}
                      </Button>
                      {jenkinsJobs.length > 0 && (
                        <select
                          aria-label={t('flex.connectors.jobs')}
                          value={jenkinsJobs.includes(jobName) ? jobName : ''}
                          onChange={(e) => e.target.value && setJobName(e.target.value)}
                          className='bg-background h-8 rounded-md border px-2 text-sm'
                        >
                          <option value=''>{t('flex.connectors.pickJob')}</option>
                          {jenkinsJobs.map((job) => (
                            <option key={job} value={job}>{job}</option>
                          ))}
                        </select>
                      )}
                    </div>
                  </div>
                  <div className='grid gap-3 sm:grid-cols-3'>
                    <div className='space-y-1.5'>
                      <Label htmlFor='connector-env'>{t('flex.connectors.environment')}</Label>
                      <select
                        id='connector-env'
                        value={environment}
                        onChange={(e) => setEnvironment(e.target.value as 'local' | 'vps' | 'cloud')}
                        className='bg-background h-9 w-full rounded-md border px-3 text-sm'
                      >
                        <option value='local'>{t('flex.connectors.environment.local')}</option>
                        <option value='vps'>{t('flex.connectors.environment.vps')}</option>
                        <option value='cloud'>{t('flex.connectors.environment.cloud')}</option>
                      </select>
                    </div>
                    <div className='space-y-1.5'>
                      <Label htmlFor='connector-priority'>{t('flex.connectors.priority')}</Label>
                      <Input
                        id='connector-priority'
                        type='number'
                        min={0}
                        max={10000}
                        value={priority}
                        onChange={(e) => setPriority(Number(e.target.value) || 0)}
                      />
                    </div>
                    <div className='space-y-1.5'>
                      <Label htmlFor='connector-timeout'>{t('flex.connectors.timeout')}</Label>
                      <Input
                        id='connector-timeout'
                        type='number'
                        min={1}
                        max={120}
                        value={timeoutSeconds}
                        onChange={(e) => setTimeoutSeconds(Number(e.target.value) || 10)}
                      />
                    </div>
                  </div>
                  <label className='flex items-center gap-2 text-sm'>
                    <input
                      type='checkbox'
                      checked={isDefault}
                      onChange={(e) => setIsDefault(e.target.checked)}
                    />
                    {t('flex.connectors.default')}
                  </label>
                </div>
              )}

              {!editingId && provider === 'github_actions' && (
                <>
                  <div className='grid gap-3 sm:grid-cols-2'>
                    <div className='space-y-1.5'>
                      <Label>{t('pagesD.connectors.dialog.repository')}</Label>
                      <Input placeholder='acme/payments-api' value={ownerRepo} onChange={(e) => setOwnerRepo(e.target.value)} />
                    </div>
                    <div className='space-y-1.5'>
                      <Label>{t('pagesD.connectors.dialog.workflow')}</Label>
                      <Input placeholder='security-scan.yml' value={workflowId} onChange={(e) => setWorkflowId(e.target.value)} />
                    </div>
                  </div>
                  <div className='flex gap-2'>
                    <Button type='button' size='sm' variant={ghAuthMode === 'github_app' ? 'default' : 'outline'} onClick={() => setGhAuthMode('github_app')}>GitHub App</Button>
                    <Button type='button' size='sm' variant={ghAuthMode === 'pat' ? 'default' : 'outline'} onClick={() => setGhAuthMode('pat')}>Fine-Grained PAT</Button>
                  </div>
                </>
              )}

              {!editingId && provider === 'github_actions' && ghAuthMode === 'github_app' ? (
                <div className='space-y-2.5'>
                  <div className='grid gap-3 sm:grid-cols-2'>
                    <div className='space-y-1.5'><Label>{t('pagesD.connectors.dialog.appId')}</Label><Input value={appId} onChange={(e) => setAppId(e.target.value)} placeholder='123456' /></div>
                    <div className='space-y-1.5'><Label>{t('pagesD.connectors.dialog.installationId')}</Label><Input value={installationId} onChange={(e) => setInstallationId(e.target.value)} placeholder='7890123' /></div>
                  </div>
                  <div className='space-y-1.5'>
                    <Label>{t('pagesD.connectors.dialog.privateKey')}</Label>
                    <Textarea rows={4} value={privateKeyPem} onChange={(e) => setPrivateKeyPem(e.target.value)} placeholder='-----BEGIN RSA PRIVATE KEY-----' className='font-mono text-xs' />
                  </div>
                </div>
              ) : (
                <div className='space-y-1.5'>
                  <Label>
                    {editingId
                      ? t('pagesD.connectors.dialog.rotateToken')
                      : provider === 'jenkins'
                        ? t('flex.connectors.apiToken')
                        : provider === 'github_actions'
                          ? t('pagesD.connectors.dialog.pat')
                          : t('pagesD.connectors.dialog.apiToken')}
                  </Label>
                  <Input
                    type='password'
                    value={token}
                    onChange={(e) => setToken(e.target.value)}
                    placeholder={
                      editingId
                        ? t('pagesD.connectors.dialog.tokenPlaceholderEdit')
                        : t('pagesD.connectors.dialog.tokenPlaceholderNew')
                    }
                  />
                  {provider === 'jenkins' && (
                    <p className='text-muted-foreground text-xs'>
                      {t('flex.connectors.credentialsHint')}
                    </p>
                  )}
                </div>
              )}
              {probeMessage && (
                <p
                  className={
                    probeState === 'ok'
                      ? 'text-sm text-emerald-600'
                      : 'text-sm text-destructive'
                  }
                >
                  {probeMessage}
                </p>
              )}
            </div>
            <DialogFooter className='flex-wrap gap-2 sm:justify-between'>
              <Button
                type='button'
                variant='outline'
                disabled={probing || !canOperate}
                onClick={() => void probeConnector(false)}
              >
                {probing ? t('flex.connectors.probe.running') : t('flex.connectors.testBeforeSave')}
              </Button>
              <div className='flex gap-2'>
                <Button variant='outline' onClick={() => setOpenAdd(false)}>{t('common.cancel')}</Button>
                <Button onClick={() => void handleSaveConnector()} disabled={saving}>
                  {saving
                    ? t('pagesD.connectors.dialog.saving')
                    : editingId
                      ? t('pagesD.connectors.dialog.saveChanges')
                      : t('pagesD.connectors.dialog.save')}
                </Button>
              </div>
            </DialogFooter>
          </DialogContent>
        </Dialog>

        <Dialog open={Boolean(deleteTarget)} onOpenChange={(o) => !o && setDeleteTarget(null)}>
          <DialogContent className='sm:max-w-md'>
            <DialogHeader>
              <DialogTitle>{t('pagesD.connectors.dialog.deleteTitle')}</DialogTitle>
              <DialogDescription>
                {t('pagesD.connectors.dialog.deleteDescription', { name: deleteTarget?.name ?? '' })}
              </DialogDescription>
            </DialogHeader>
            <DialogFooter>
              <Button variant='outline' onClick={() => setDeleteTarget(null)}>{t('common.cancel')}</Button>
              <Button variant='destructive' disabled={deleting} onClick={() => void handleDeleteConnector()}>
                {deleting ? t('pagesD.connectors.dialog.deleting') : t('pagesD.connectors.dialog.delete')}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>

      <Dialog open={triggerTarget !== null} onOpenChange={(open) => !open && setTriggerTarget(null)}>
        <DialogContent className='sm:max-w-md'>
          <DialogHeader>
            <DialogTitle>{t('pagesD.connectors.trigger.title')}</DialogTitle>
            <DialogDescription>{t('pagesD.connectors.trigger.description')}</DialogDescription>
          </DialogHeader>
          <div className='space-y-2'>
            <div className='space-y-1.5'>
              <Label htmlFor='trigger-strategy'>{t('flex.connectors.trigger.strategy')}</Label>
              <select
                id='trigger-strategy'
                value={triggerStrategy}
                onChange={(e) => setTriggerStrategy(e.target.value as 'explicit' | 'auto')}
                className='bg-background h-9 w-full rounded-md border px-3 text-sm'
              >
                <option value='explicit'>{t('flex.connectors.trigger.explicit')}</option>
                <option value='auto'>{t('flex.connectors.trigger.auto')}</option>
              </select>
            </div>
            {triggerStrategy === 'explicit' && (
              <>
                <Label htmlFor='trigger-job'>{t('pagesD.connectors.trigger.jobLabel')}</Label>
                <Input
                  id='trigger-job'
                  value={triggerJob}
                  onChange={(e) => setTriggerJob(e.target.value)}
                  placeholder='devsecops-hub-ci'
                  autoComplete='off'
                />
                <p className='text-muted-foreground text-xs'>{t('pagesD.connectors.trigger.jobHint')}</p>
              </>
            )}
            {triggerTarget && (
              <p className='text-muted-foreground font-mono text-xs break-all'>{triggerTarget.baseUrl}</p>
            )}
            {triggerAttempts.length > 0 && (
              <div className='space-y-1 rounded-md border p-2 text-xs'>
                <div className='text-muted-foreground'>{t('flex.connectors.trigger.attempts')}</div>
                {triggerAttempts.map((attempt, index) => (
                  <div key={`${attempt.name}-${index}`} className='flex items-start justify-between gap-2'>
                    <span className='font-mono'>{attempt.name}</span>
                    <span
                      className={
                        attempt.status === 'queued'
                          ? 'text-emerald-600'
                          : attempt.status === 'unknown'
                            ? 'text-amber-600'
                            : 'text-destructive'
                      }
                    >
                      {attempt.status === 'queued'
                        ? t('flex.connectors.trigger.attemptQueued')
                        : attempt.status === 'unknown'
                          ? t('flex.connectors.trigger.unknown')
                          : t('flex.connectors.trigger.attemptFailed')}
                    </span>
                  </div>
                ))}
                {triggerAttempts.some((attempt) => attempt.status === 'unknown') && (
                  <p className='text-amber-600'>{t('flex.connectors.trigger.retryHint')}</p>
                )}
              </div>
            )}
            {recentTriggers.length > 0 && (
              <div className='space-y-1 rounded-md border p-2 text-xs'>
                <div className='text-muted-foreground'>{t('flex.connectors.trigger.recent')}</div>
                {recentTriggers.map((row) => (
                  <div key={row.id} className='flex items-start justify-between gap-2'>
                    <span className='truncate font-mono'>{row.job_name}</span>
                    <span
                      className={
                        row.status === 'queued'
                          ? 'text-emerald-600'
                          : row.status === 'unknown'
                            ? 'text-amber-600'
                            : 'text-destructive'
                      }
                    >
                      {row.status}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
          <DialogFooter>
            <Button variant='outline' onClick={() => setTriggerTarget(null)}>
              {t('common.cancel')}
            </Button>
            <Button disabled={triggering || triggerJob.trim().length === 0} onClick={() => void handleTriggerBuild()}>
              {triggering ? t('pagesD.connectors.trigger.queueing') : t('pagesD.connectors.trigger.submit')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </PageContainer>
  );
}
