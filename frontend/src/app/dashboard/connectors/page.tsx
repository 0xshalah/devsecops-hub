'use client';

import { useCallback, useEffect, useState } from 'react';
import { IconEdit, IconPlus, IconTrash } from '@tabler/icons-react';
import { toast } from 'sonner';
import { AccessRestricted } from '@/components/access-restricted';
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
}

function statusVariant(status: HealthStatus): 'default' | 'secondary' | 'destructive' | 'outline' {
  if (status === 'healthy') return 'default';
  if (status === 'degraded' || status === 'unknown') return 'secondary';
  return 'destructive';
}

export default function ConnectorsPage() {
  const { can, loading: permLoading } = usePermissions();
  const canRead = can('connectors:read');
  const canOperate = can('connectors:operate');
  const canWrite = can('connectors:write');
  const [items, setItems] = useState<ConnectorCardItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [testingId, setTestingId] = useState<string | null>(null);
  const [syncingId, setSyncingId] = useState<string | null>(null);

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
  const [saving, setSaving] = useState(false);

  // Delete confirmation
  const [deleteTarget, setDeleteTarget] = useState<ConnectorCardItem | null>(null);
  const [deleting, setDeleting] = useState(false);

  const loadConnectors = useCallback(async () => {
    setLoading(true);
    const res = await apiFetch('/api/v1/connectors').catch(() => null);
    if (res?.ok) {
      const body = await res.json();
      const mapped: ConnectorCardItem[] = (body.items ?? []).map((c: Record<string, unknown>) => ({
        id: String(c.id),
        name: String(c.display_name ?? c.name ?? 'Connector'),
        provider: String(c.provider ?? 'github_actions'),
        baseUrl: String(c.base_url ?? ''),
        healthStatus: String(c.last_health_status ?? 'unknown') as HealthStatus,
        lastSyncedAt: c.last_sync_at ? String(c.last_sync_at).slice(0, 16).replace('T', ' ') : null,
        lastWebhookAt: c.last_webhook_at ? String(c.last_webhook_at).slice(0, 16).replace('T', ' ') : null,
        lastErrorSanitized: c.last_error_sanitized ? String(c.last_error_sanitized) : null,
        cooldownRemaining: 0
      }));
      setItems(mapped);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    if (permLoading || !canRead) return;
    let active = true;
    void apiFetch('/api/v1/connectors')
      .then(async (res) => {
        if (!active) return;
        if (res.ok) {
          const body = await res.json();
          const mapped: ConnectorCardItem[] = (body.items ?? []).map((c: Record<string, unknown>) => ({
            id: String(c.id),
            name: String(c.display_name ?? c.name ?? 'Connector'),
            provider: String(c.provider ?? 'github_actions'),
            baseUrl: String(c.base_url ?? ''),
            healthStatus: String(c.last_health_status ?? 'unknown') as HealthStatus,
            lastSyncedAt: c.last_sync_at ? String(c.last_sync_at).slice(0, 16).replace('T', ' ') : null,
            lastWebhookAt: c.last_webhook_at ? String(c.last_webhook_at).slice(0, 16).replace('T', ' ') : null,
            lastErrorSanitized: c.last_error_sanitized ? String(c.last_error_sanitized) : null,
            cooldownRemaining: 0
          }));
          if (active) setItems(mapped);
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

  useEffect(() => {
    const timer = setInterval(() => {
      setItems((prev) =>
        prev.map((c) => (c.cooldownRemaining > 0 ? { ...c, cooldownRemaining: c.cooldownRemaining - 1 } : c))
      );
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  if (permLoading) {
    return <PageContainer><div className='p-6 text-sm text-muted-foreground'>Loading permissions...</div></PageContainer>;
  }
  if (!canRead) {
    return <AccessRestricted requiredPermission='connectors:read' />;
  }

  function openCreateModal() {
    setEditingId(null);
    setProvider('github_actions');
    setDisplayName('');
    setBaseUrl('https://api.github.com');
    setGhAuthMode('github_app');
    setOwnerRepo('');
    setWorkflowId('security-scan.yml');
    setAppId('');
    setInstallationId('');
    setPrivateKeyPem('');
    setToken('');
    setOpenAdd(true);
  }

  function openEditModal(item: ConnectorCardItem) {
    setEditingId(item.id);
    const prov = item.provider === 'jenkins' || item.provider === 'gitlab' ? item.provider : 'github_actions';
    setProvider(prov);
    setDisplayName(item.name);
    setBaseUrl(item.baseUrl);
    setToken('');
    setPrivateKeyPem('');
    setAppId('');
    setInstallationId('');
    setOpenAdd(true);
  }

  async function handleSaveConnector() {
    const [owner = '', repo = ''] = ownerRepo.split('/').map((s) => s.trim());
    const secretToken =
      provider === 'github_actions' && ghAuthMode === 'github_app'
        ? appId.trim() || installationId.trim() || privateKeyPem.trim()
          ? JSON.stringify({ app_id: appId.trim(), installation_id: installationId.trim(), private_key_pem: privateKeyPem })
          : ''
        : token.trim();

    if (!displayName.trim() || !baseUrl.trim()) {
      toast.error('Fill in display name and base URL.');
      return;
    }
    if (!editingId && !secretToken) {
      toast.error('Credentials are required when creating a connector.');
      return;
    }

    setSaving(true);
    const payload: Record<string, unknown> = {
      display_name: displayName.trim(),
      base_url: baseUrl.trim()
    };
    if (!editingId) {
      payload.provider = provider;
      payload.token = secretToken;
      payload.config =
        provider === 'github_actions'
          ? { owner, repo, workflow_id: workflowId.trim(), auth_mode: ghAuthMode }
          : {};
    } else if (secretToken) {
      // Only overwrite stored encrypted credential if user provided a replacement
      payload.token = secretToken;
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
      toast.error(err || 'Failed to save connector');
      return;
    }
    toast.success(editingId ? 'Connector updated.' : 'Connector created and encrypted with AES-256-GCM');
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
      toast.error('Failed to delete connector.');
      return;
    }
    toast.success('Connector deleted.');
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
              lastSyncedAt: res?.ok ? 'Just now (queued)' : c.lastSyncedAt
            }
          : c
      )
    );
    setSyncingId(null);
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div>
            <h1 className='text-2xl font-semibold tracking-tight'>CI &amp; SCM Connectors</h1>
            <p className='text-muted-foreground text-sm'>
              Validate connector health or pull read-only metadata. To trigger a CI build or security scan, use Run Scan from Services or Scan Runs.
            </p>
          </div>
          {canWrite && (
            <Button onClick={openCreateModal}>
              <IconPlus className='mr-1.5 h-4 w-4' />
              Add Connector
            </Button>
          )}
        </div>

        {loading ? (
          <p className='text-muted-foreground text-sm'>Loading connectors...</p>
        ) : items.length === 0 ? (
          <Card>
            <CardHeader>
              <CardTitle className='text-base'>No CI Connectors Yet</CardTitle>
              <CardDescription>Connect GitHub Actions, Jenkins, or GitLab CI to sync scan runs and receive signed webhooks.</CardDescription>
            </CardHeader>
          </Card>
        ) : (
          <div className='grid gap-4 md:grid-cols-2'>
            {items.map((item) => (
              <Card key={item.id} className='flex flex-col justify-between'>
                <CardHeader className='flex flex-row items-start justify-between gap-2'>
                  <div>
                    <CardTitle className='flex items-center gap-2 text-base'>
                      {item.name}
                      <Badge variant='outline' className='font-mono text-[11px]'>{item.provider}</Badge>
                    </CardTitle>
                    <CardDescription className='font-mono text-xs'>{item.baseUrl}</CardDescription>
                  </div>
                  <Badge variant={statusVariant(item.healthStatus)}>{item.healthStatus}</Badge>
                </CardHeader>

                <CardContent className='space-y-3 text-sm'>
                  <div className='grid grid-cols-2 gap-2 rounded-md border p-3 tabular-nums'>
                    <div>
                      <div className='text-muted-foreground text-xs'>Last Synced</div>
                      <div className='font-medium'>{item.lastSyncedAt ?? 'Never'}</div>
                    </div>
                    <div>
                      <div className='text-muted-foreground text-xs'>Last Webhook</div>
                      <div className='font-medium'>{item.lastWebhookAt ?? 'Never'}</div>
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
                      <Badge variant='outline'>Read-Only</Badge>
                    ) : (
                      <>
                        <Button variant='outline' size='sm' disabled={testingId === item.id} onClick={() => void handleTestConnection(item.id)}>
                          {testingId === item.id ? 'Testing...' : 'Test Connection'}
                        </Button>
                        <Button size='sm' disabled={syncingId === item.id || item.cooldownRemaining > 0} onClick={() => void handleSyncNow(item.id)}>
                          {syncingId === item.id ? 'Syncing...' : item.cooldownRemaining > 0 ? `Sync Now (${item.cooldownRemaining}s)` : 'Sync Now'}
                        </Button>
                      </>
                    )}
                  </div>
                  {canWrite && (
                    <div className='flex items-center gap-1'>
                      <Button size='icon' variant='ghost' aria-label='Edit connector' onClick={() => openEditModal(item)}>
                        <IconEdit className='h-4 w-4' />
                      </Button>
                      <Button size='icon' variant='ghost' aria-label='Delete connector' onClick={() => setDeleteTarget(item)}>
                        <IconTrash className='h-4 w-4 text-destructive' />
                      </Button>
                    </div>
                  )}
                </CardFooter>
              </Card>
            ))}
          </div>
        )}

        <Dialog open={openAdd} onOpenChange={setOpenAdd}>
          <DialogContent className='sm:max-w-lg'>
            <DialogHeader>
              <DialogTitle>{editingId ? 'Edit CI Connector' : 'Add CI Connector'}</DialogTitle>
              <DialogDescription>
                {editingId
                  ? 'Update connector metadata. Leave credentials blank to keep the existing encrypted secret.'
                  : 'Credentials are encrypted at rest with AES-256-GCM + tenant AAD and protected by the SSRF guard.'}
              </DialogDescription>
            </DialogHeader>
            <div className='space-y-3'>
              <div className='grid gap-3 sm:grid-cols-2'>
                <div className='space-y-1.5'>
                  <Label>Provider</Label>
                  <select
                    disabled={Boolean(editingId)}
                    value={provider}
                    onChange={(e) => {
                      const p = e.target.value as 'github_actions' | 'jenkins' | 'gitlab';
                      setProvider(p);
                      if (p === 'github_actions') setBaseUrl('https://api.github.com');
                      if (p === 'gitlab') setBaseUrl('https://gitlab.com');
                    }}
                    className='bg-background h-9 w-full rounded-md border px-3 text-sm disabled:opacity-50'
                  >
                    <option value='github_actions'>GitHub Actions</option>
                    <option value='jenkins'>Jenkins</option>
                    <option value='gitlab'>GitLab CI</option>
                  </select>
                </div>
                <div className='space-y-1.5'>
                  <Label>Display Name</Label>
                  <Input placeholder='e.g. Payments GitHub Actions' value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
                </div>
              </div>

              <div className='space-y-1.5'>
                <Label>Base URL</Label>
                <Input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder='https://api.github.com' />
              </div>

              {!editingId && provider === 'github_actions' && (
                <>
                  <div className='grid gap-3 sm:grid-cols-2'>
                    <div className='space-y-1.5'>
                      <Label>Repository (owner/repo)</Label>
                      <Input placeholder='acme/payments-api' value={ownerRepo} onChange={(e) => setOwnerRepo(e.target.value)} />
                    </div>
                    <div className='space-y-1.5'>
                      <Label>Workflow ID / File</Label>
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
                    <div className='space-y-1.5'><Label>App ID</Label><Input value={appId} onChange={(e) => setAppId(e.target.value)} placeholder='123456' /></div>
                    <div className='space-y-1.5'><Label>Installation ID</Label><Input value={installationId} onChange={(e) => setInstallationId(e.target.value)} placeholder='7890123' /></div>
                  </div>
                  <div className='space-y-1.5'>
                    <Label>Private Key PEM</Label>
                    <Textarea rows={4} value={privateKeyPem} onChange={(e) => setPrivateKeyPem(e.target.value)} placeholder='-----BEGIN RSA PRIVATE KEY-----' className='font-mono text-xs' />
                  </div>
                </div>
              ) : (
                <div className='space-y-1.5'>
                  <Label>
                    {editingId ? 'Rotate API Token (optional -- leave blank to keep existing)' : provider === 'github_actions' ? 'Fine-Grained PAT' : 'API Token'}
                  </Label>
                  <Input type='password' value={token} onChange={(e) => setToken(e.target.value)} placeholder={editingId ? 'Leave blank to preserve current secret' : 'github_pat_... / token'} />
                </div>
              )}
            </div>
            <DialogFooter>
              <Button variant='outline' onClick={() => setOpenAdd(false)}>Cancel</Button>
              <Button onClick={() => void handleSaveConnector()} disabled={saving}>{saving ? 'Saving...' : editingId ? 'Save Changes' : 'Save Connector'}</Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>

        <Dialog open={Boolean(deleteTarget)} onOpenChange={(o) => !o && setDeleteTarget(null)}>
          <DialogContent className='sm:max-w-md'>
            <DialogHeader>
              <DialogTitle>Delete Connector?</DialogTitle>
              <DialogDescription>
                Permanently remove &quot;{deleteTarget?.name}&quot; and its encrypted credentials from this workspace. Existing scan run history will remain intact.
              </DialogDescription>
            </DialogHeader>
            <DialogFooter>
              <Button variant='outline' onClick={() => setDeleteTarget(null)}>Cancel</Button>
              <Button variant='destructive' disabled={deleting} onClick={() => void handleDeleteConnector()}>
                {deleting ? 'Deleting...' : 'Delete Connector'}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>
    </PageContainer>
  );
}
