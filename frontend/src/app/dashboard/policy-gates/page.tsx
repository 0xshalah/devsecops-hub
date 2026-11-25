'use client';

import { useCallback, useEffect, useState } from 'react';
import {
  IconEdit,
  IconLock,
  IconPlus,
  IconShieldCheck,
  IconTrash
} from '@tabler/icons-react';
import { AccessRestricted } from '@/components/access-restricted';
import PageContainer from '@/components/layout/page-container';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { apiFetch } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

interface PolicyRuleConfig {
  epss_threshold?: number;
  block_on_kev?: boolean;
  block_on_secrets?: boolean;
  severity_threshold?: string;
  [key: string]: unknown;
}

interface PolicyGateItem {
  id: string;
  workspace_id: string;
  name: string;
  fail_closed: boolean;
  enabled: boolean;
  rules_json: PolicyRuleConfig;
}

export default function PolicyGatesPage() {
  const { can, loading: permLoading } = usePermissions();
  const canRead = can('policies:read');
  const canWrite = can('policies:write');

  const [items, setItems] = useState<PolicyGateItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Create / Edit modal state
  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [name, setName] = useState('');
  const [failClosed, setFailClosed] = useState(true);
  const [epssThreshold, setEpssThreshold] = useState('0.70');
  const [blockOnKev, setBlockOnKev] = useState(true);
  const [blockOnSecrets, setBlockOnSecrets] = useState(true);
  const [severityThreshold, setSeverityThreshold] = useState('critical');
  const [saving, setSaving] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const loadPolicies = useCallback(async () => {
    setLoading(true);
    setError(null);
    const res = await apiFetch('/api/v1/policies').catch(() => null);
    if (!res || !res.ok) {
      setError('Failed to load policy gates.');
      setLoading(false);
      return;
    }
    const data = await res.json();
    setItems(Array.isArray(data.items) ? data.items : []);
    setLoading(false);
  }, []);

  useEffect(() => {
    if (permLoading || !canRead) return;
    let active = true;
    void apiFetch('/api/v1/policies')
      .then(async (res) => {
        if (!active) return;
        if (!res.ok) {
          setError('Failed to load policy gates.');
          setLoading(false);
          return;
        }
        const data = await res.json();
        if (!active) return;
        setItems(Array.isArray(data.items) ? data.items : []);
        setLoading(false);
      })
      .catch(() => {
        if (!active) return;
        setError('Failed to load policy gates.');
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [permLoading, canRead]);

  if (permLoading) {
    return <PageContainer><div className='p-6 text-sm text-muted-foreground'>Loading permissions...</div></PageContainer>;
  }
  if (!canRead) {
    return <AccessRestricted requiredPermission='policies:read' />;
  }

  function openCreate() {
    setEditingId(null);
    setName('');
    setFailClosed(true);
    setEpssThreshold('0.70');
    setBlockOnKev(true);
    setBlockOnSecrets(true);
    setSeverityThreshold('critical');
    setFormOpen(true);
    setNotice(null);
  }

  function openEdit(pol: PolicyGateItem) {
    setEditingId(pol.id);
    setName(pol.name || '');
    setFailClosed(Boolean(pol.fail_closed));
    setEpssThreshold(String(pol.rules_json?.epss_threshold ?? 0.7));
    setBlockOnKev(pol.rules_json?.block_on_kev !== false);
    setBlockOnSecrets(pol.rules_json?.block_on_secrets !== false);
    setSeverityThreshold(String(pol.rules_json?.severity_threshold ?? 'critical'));
    setFormOpen(true);
    setNotice(null);
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!canWrite) return;
    setSaving(true);
    setError(null);
    const parsedEpss = Math.min(0.99, Math.max(0.05, parseFloat(epssThreshold) || 0.7));
    const payload = {
      name: name.trim(),
      fail_closed: failClosed,
      rules_json: {
        epss_threshold: Number(parsedEpss.toFixed(2)),
        block_on_kev: blockOnKev,
        block_on_secrets: blockOnSecrets,
        severity_threshold: severityThreshold
      }
    };

    const url = editingId ? `/api/v1/policies/${editingId}` : '/api/v1/policies';
    const method = editingId ? 'PATCH' : 'POST';
    const res = await apiFetch(url, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    }).catch(() => null);

    if (!res || !res.ok) {
      const body = res ? await res.json().catch(() => ({})) : {};
      setError(body.detail || 'Failed to save policy gate.');
      setSaving(false);
      return;
    }

    setSaving(false);
    setFormOpen(false);
    setNotice(editingId ? 'Policy gate updated.' : 'Policy gate created.');
    await loadPolicies();
  }

  async function handleToggle(pol: PolicyGateItem, field: 'enabled' | 'fail_closed') {
    if (!canWrite) return;
    const res = await apiFetch(`/api/v1/policies/${pol.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ [field]: !pol[field] })
    }).catch(() => null);
    if (res?.ok) {
      setNotice(`Policy "${pol.name}" updated.`);
      await loadPolicies();
    } else {
      setError('Failed to toggle policy setting.');
    }
  }

  async function handleDelete(id: string) {
    if (!canWrite) return;
    const res = await apiFetch(`/api/v1/policies/${id}`, { method: 'DELETE' }).catch(() => null);
    setConfirmDeleteId(null);
    if (res?.ok) {
      setNotice('Policy gate deleted.');
      await loadPolicies();
    } else {
      setError('Failed to delete policy gate.');
    }
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div>
            <div className='flex items-center gap-2'>
              <h1 className='text-2xl font-bold tracking-tight'>Policy Gates</h1>
              {!canWrite && (
                <Badge variant='secondary' className='gap-1'>
                  <IconLock className='h-3 w-3' />
                  Read-Only
                </Badge>
              )}
            </div>
            <p className='text-sm text-muted-foreground'>
              Fail-closed CI/CD release rules evaluated on every SARIF scan and supply-chain attestation.
            </p>
          </div>
          {canWrite && (
            <Button onClick={openCreate}>
              <IconPlus className='mr-2 h-4 w-4' />
              New Policy Gate
            </Button>
          )}
        </div>

        {error && (
          <div className='rounded-md border border-destructive/40 bg-destructive/10 px-4 py-2.5 text-sm text-destructive'>
            {error}
          </div>
        )}
        {notice && (
          <div className='rounded-md border border-emerald-500/35 bg-emerald-500/10 px-4 py-2.5 text-sm text-emerald-400'>
            {notice}
          </div>
        )}

        {formOpen && canWrite && (
          <Card className='border-primary/30'>
            <CardHeader>
              <CardTitle>{editingId ? 'Edit Policy Gate' : 'Create Policy Gate'}</CardTitle>
              <CardDescription>
                Configure fail-closed enforcement thresholds for your workspace pipelines.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleSave} className='space-y-4'>
                <div className='grid gap-4 md:grid-cols-2'>
                  <div className='space-y-1.5'>
                    <Label htmlFor='pol-name'>Gate Name</Label>
                    <Input
                      id='pol-name'
                      required
                      placeholder='Production Fail-Closed Gate'
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                    />
                  </div>
                  <div className='space-y-1.5'>
                    <Label htmlFor='pol-epss'>EPSS Risk Threshold (0.05 - 0.99)</Label>
                    <Input
                      id='pol-epss'
                      type='number'
                      step='0.05'
                      min='0.05'
                      max='0.99'
                      value={epssThreshold}
                      onChange={(e) => setEpssThreshold(e.target.value)}
                    />
                  </div>
                  <div className='space-y-1.5'>
                    <Label htmlFor='pol-sev'>Severity Threshold</Label>
                    <select
                      id='pol-sev'
                      value={severityThreshold}
                      onChange={(e) => setSeverityThreshold(e.target.value)}
                      className='flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm'
                    >
                      <option value='critical'>Critical only</option>
                      <option value='high'>High &amp; Critical</option>
                      <option value='medium'>Medium &amp; above</option>
                    </select>
                  </div>
                </div>

                <div className='grid gap-3 md:grid-cols-3'>
                  <div className='flex items-center justify-between rounded-lg border p-3 text-sm'>
                    <Label htmlFor='pol-fc'>Fail-Closed Mode</Label>
                    <Switch id='pol-fc' checked={failClosed} onCheckedChange={setFailClosed} />
                  </div>
                  <div className='flex items-center justify-between rounded-lg border p-3 text-sm'>
                    <Label htmlFor='pol-kev'>Block Active CISA KEV</Label>
                    <Switch id='pol-kev' checked={blockOnKev} onCheckedChange={setBlockOnKev} />
                  </div>
                  <div className='flex items-center justify-between rounded-lg border p-3 text-sm'>
                    <Label htmlFor='pol-sec'>Block Hardcoded Secrets</Label>
                    <Switch id='pol-sec' checked={blockOnSecrets} onCheckedChange={setBlockOnSecrets} />
                  </div>
                </div>

                <div className='flex justify-end gap-2'>
                  <Button type='button' variant='outline' onClick={() => setFormOpen(false)}>
                    Cancel
                  </Button>
                  <Button type='submit' disabled={saving}>
                    {saving ? 'Saving...' : editingId ? 'Save Changes' : 'Create Policy Gate'}
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        )}

        {loading ? (
          <div className='text-sm text-muted-foreground'>Loading policy gates...</div>
        ) : items.length === 0 ? (
          <Card>
            <CardContent className='flex flex-col items-center justify-center py-12 text-center'>
              <IconShieldCheck className='mb-3 h-10 w-10 text-muted-foreground/60' />
              <p className='text-sm font-medium'>No policy gates configured yet.</p>
              <p className='mt-1 text-xs text-muted-foreground'>
                Create a fail-closed policy gate to block KEV exploits, secrets, and high-EPSS risks.
              </p>
            </CardContent>
          </Card>
        ) : (
          <div className='grid gap-4 md:grid-cols-2'>
            {items.map((pol) => (
              <Card key={pol.id}>
                <CardHeader className='flex flex-row items-start justify-between gap-3 space-y-0'>
                  <div>
                    <CardTitle className='text-base'>{pol.name || 'Unnamed Gate'}</CardTitle>
                    <CardDescription className='mt-1 flex flex-wrap gap-1.5'>
                      <Badge variant={pol.enabled ? 'default' : 'secondary'}>
                        {pol.enabled ? 'Active' : 'Disabled'}
                      </Badge>
                      <Badge variant={pol.fail_closed ? 'destructive' : 'outline'}>
                        {pol.fail_closed ? 'Fail-Closed' : 'Warn-Only'}
                      </Badge>
                    </CardDescription>
                  </div>
                  {canWrite && (
                    <div className='flex items-center gap-1'>
                      <Button size='icon' variant='ghost' onClick={() => openEdit(pol)} aria-label='Edit policy'>
                        <IconEdit className='h-4 w-4' />
                      </Button>
                      {confirmDeleteId === pol.id ? (
                        <Button size='sm' variant='destructive' onClick={() => void handleDelete(pol.id)}>
                          Confirm
                        </Button>
                      ) : (
                        <Button
                          size='icon'
                          variant='ghost'
                          onClick={() => setConfirmDeleteId(pol.id)}
                          aria-label='Delete policy'
                        >
                          <IconTrash className='h-4 w-4 text-destructive' />
                        </Button>
                      )}
                    </div>
                  )}
                </CardHeader>
                <CardContent className='space-y-3 text-xs'>
                  <div className='grid grid-cols-2 gap-2 rounded-md border bg-muted/30 p-3 font-mono tabular-nums'>
                    <div>
                      <span className='text-muted-foreground'>EPSS Threshold:</span>{' '}
                      <span className='font-semibold'>
                        {Number(pol.rules_json?.epss_threshold ?? 0.7).toFixed(2)}
                      </span>
                    </div>
                    <div>
                      <span className='text-muted-foreground'>Severity:</span>{' '}
                      <span className='font-semibold uppercase'>
                        {String(pol.rules_json?.severity_threshold ?? 'critical')}
                      </span>
                    </div>
                    <div>
                      <span className='text-muted-foreground'>CISA KEV:</span>{' '}
                      <span className='font-semibold'>
                        {pol.rules_json?.block_on_kev === false ? 'ALLOW' : 'BLOCK'}
                      </span>
                    </div>
                    <div>
                      <span className='text-muted-foreground'>Secrets:</span>{' '}
                      <span className='font-semibold'>
                        {pol.rules_json?.block_on_secrets === false ? 'ALLOW' : 'BLOCK'}
                      </span>
                    </div>
                  </div>

                  {canWrite && (
                    <div className='flex flex-wrap items-center justify-between gap-2 border-t pt-3'>
                      <div className='flex items-center gap-2'>
                        <Switch
                          id={`pol-en-${pol.id}`}
                          checked={pol.enabled}
                          onCheckedChange={() => void handleToggle(pol, 'enabled')}
                        />
                        <Label htmlFor={`pol-en-${pol.id}`} className='text-xs'>Enabled</Label>
                      </div>
                      <div className='flex items-center gap-2'>
                        <Switch
                          id={`pol-fc-${pol.id}`}
                          checked={pol.fail_closed}
                          onCheckedChange={() => void handleToggle(pol, 'fail_closed')}
                        />
                        <Label htmlFor={`pol-fc-${pol.id}`} className='text-xs'>Fail-Closed</Label>
                      </div>
                    </div>
                  )}
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>
    </PageContainer>
  );
}
