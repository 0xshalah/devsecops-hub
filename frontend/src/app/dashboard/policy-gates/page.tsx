'use client';

import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import {
  IconEdit,
  IconLock,
  IconPlus,
  IconShieldCheck,
  IconTrash
} from '@tabler/icons-react';
import { AccessRestricted } from '@/components/access-restricted';
import { useOptionalI18n } from '@/components/i18n/locale-provider';
import { toast } from 'sonner';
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
  const { t } = useOptionalI18n();
  const { can, loading: permLoading } = usePermissions();
  const canRead = can('policies:read');
  const canWrite = can('policies:write');

  const [items, setItems] = useState<PolicyGateItem[]>([]);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [decisionFilter, setDecisionFilter] = useState('');
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [bulkBusy, setBulkBusy] = useState(false);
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
  const [templateId, setTemplateId] = useState('kev-block');
  const [saving, setSaving] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [selectedViewId, setSelectedViewId] = useState('');
  const [views, setViews] = useState<Array<{ id: string; name: string; query: Record<string, string> }>>([]);
  const [viewName, setViewName] = useState('');
  const [viewBusy, setViewBusy] = useState(false);

  const loadPolicies = useCallback(
    async (next?: { decision?: string; enabled?: string; q?: string }) => {
      const decision = next?.decision ?? decisionFilter;
      const status = next?.enabled ?? statusFilter;
      const query = next?.q ?? search;
      setLoading(true);
      setError(null);
      const params = new URLSearchParams();
      if (decision) params.set('decision', decision);
      if (status === 'active') params.set('enabled', 'true');
      if (status === 'disabled') params.set('enabled', 'false');
      if (query.trim()) params.set('q', query.trim());
      const qs = params.toString();
      const res = await apiFetch(`/api/v1/policies${qs ? `?${qs}` : ''}`).catch(() => null);
      if (!res || !res.ok) {
        setError(t('pagesC.policyGates.error.load'));
        setLoading(false);
        return;
      }
      const data = await res.json();
      setItems(Array.isArray(data.items) ? data.items : []);
      setLoading(false);
    },
    [decisionFilter, search, statusFilter, t]
  );

  useEffect(() => {
    if (permLoading || !canRead) return;
    let active = true;
    void apiFetch('/api/v1/policies')
      .then(async (res) => {
        if (!active) return;
        if (!res.ok) {
          setError(t('pagesC.policyGates.error.load'));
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
        setError(t('pagesC.policyGates.error.load'));
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [permLoading, canRead, t]);

  function applyFilters() {
    void loadPolicies();
  }

  function changeStatusFilter(value: string) {
    setStatusFilter(value);
    void loadPolicies({ enabled: value });
  }

  function changeDecisionFilter(value: string) {
    setDecisionFilter(value);
    void loadPolicies({ decision: value });
  }

  useEffect(() => {
    if (permLoading || !canRead) return;
    let active = true;
    void apiFetch('/api/v1/views?scope=policies')
      .then(async (res) => {
        if (!active || !res.ok) return;
        const body = await res.json();
        if (active) setViews(Array.isArray(body.items) ? body.items : []);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [permLoading, canRead]);

  const searchParams = useSearchParams();
  const newParam = searchParams.get('new');
  useEffect(() => {
    if (!permLoading && canWrite && newParam === '1') {
      openCreate();
    }
  }, [permLoading, canWrite, newParam]);

  if (permLoading) {
    return <PageContainer><div className='p-6 text-sm text-muted-foreground'>{t('pagesC.common.loadingPermissions')}</div></PageContainer>;
  }
  if (!canRead) {
    return <AccessRestricted requiredPermission='policies:read' />;
  }

  function applyTemplate(id: string) {
    setTemplateId(id);
    if (id === 'kev-block') {
      setFailClosed(true);
      setEpssThreshold('0.70');
      setBlockOnKev(true);
      setBlockOnSecrets(true);
      setSeverityThreshold('critical');
    } else if (id === 'asvs-baseline') {
      setFailClosed(true);
      setEpssThreshold('0.50');
      setBlockOnKev(true);
      setBlockOnSecrets(true);
      setSeverityThreshold('high');
    } else if (id === 'warn-only') {
      setFailClosed(false);
      setEpssThreshold('0.80');
      setBlockOnKev(false);
      setBlockOnSecrets(true);
      setSeverityThreshold('high');
    }
  }

  function openCreate() {
    setEditingId(null);
    setName('');
    applyTemplate('kev-block');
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

  async function handleSave(e: React.SyntheticEvent<HTMLFormElement>) {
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
      setError(body.detail || t('pagesC.policyGates.error.save'));
      setSaving(false);
      return;
    }

    setSaving(false);
    setFormOpen(false);
    setNotice(
      editingId ? t('pagesC.policyGates.notice.updated') : t('pagesC.policyGates.notice.created')
    );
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
      setNotice(t('pagesC.policyGates.notice.toggled', { name: pol.name }));
      await loadPolicies();
    } else {
      setError(t('pagesC.policyGates.error.toggle'));
    }
  }

  async function handleDelete(id: string) {
    if (!canWrite) return;
    const res = await apiFetch(`/api/v1/policies/${id}`, { method: 'DELETE' }).catch(() => null);
    setConfirmDeleteId(null);
    if (res?.ok) {
      setNotice(t('pagesC.policyGates.notice.deleted'));
      await loadPolicies();
    } else {
      setError(t('pagesC.policyGates.error.delete'));
    }
  }

  async function bulkSetEnabled(enabled: boolean) {
    if (selectedIds.length === 0) return;
    setBulkBusy(true);
    const res = await apiFetch('/api/v1/policies/bulk-enable', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ids: selectedIds, enabled })
    }).catch(() => null);
    if (res?.ok) {
      const data = await res.json();
      toast.success(t('flex.bulk.policies', { count: data.updated_count ?? selectedIds.length }));
      setSelectedIds([]);
      void loadPolicies();
    }
    setBulkBusy(false);
  }

  async function savePolicyView() {
    if (!viewName.trim()) return;
    setViewBusy(true);
    const res = await apiFetch('/api/v1/views', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: viewName.trim(),
        scope: 'policies',
        query: { q: search, status: statusFilter, decision: decisionFilter }
      })
    }).catch(() => null);
    setViewBusy(false);
    if (!res?.ok) {
      const body = res ? await res.json().catch(() => ({})) : {};
      toast.error(String(body.detail ?? t('flex.policies.views.saveFailed')));
      return;
    }
    const created = await res.json();
    setViews((prev) => [...prev, created]);
    setViewName('');
    toast.success(t('flex.policies.views.saved'));
  }

  function applyPolicyView(id: string) {
    setSelectedViewId(id);
    const view = views.find((item) => item.id === id);
    if (!view) return;
    const q = String(view.query.q ?? '');
    const status = String(view.query.status ?? '');
    const decision = String(view.query.decision ?? '');
    setSearch(q);
    setStatusFilter(status);
    setDecisionFilter(decision);
    void loadPolicies({ q, enabled: status, decision });
  }

  async function deletePolicyView(id: string) {
    const res = await apiFetch(`/api/v1/views/${id}`, { method: 'DELETE' }).catch(() => null);
    if (!res?.ok) {
      toast.error(t('flex.policies.views.deleteFailed'));
      return;
    }
    setViews((prev) => prev.filter((item) => item.id !== id));
    if (selectedViewId === id) setSelectedViewId('');
  }

  const shown = items;

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <div>
            <div className='flex items-center gap-2'>
              <h1 className='text-2xl font-bold tracking-tight'>{t('pagesC.policyGates.title')}</h1>
              {!canWrite && (
                <Badge variant='secondary' className='gap-1'>
                  <IconLock className='h-3 w-3' />
                  {t('pagesC.policyGates.readOnly')}
                </Badge>
              )}
            </div>
            <p className='text-sm text-muted-foreground'>{t('pagesC.policyGates.description')}</p>
          </div>
          {canWrite && (
            <Button onClick={openCreate}>
              <IconPlus className='mr-2 h-4 w-4' />
              {t('pagesC.policyGates.actions.create')}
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

        <div className='flex flex-wrap items-center gap-2'>
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') applyFilters();
            }}
            placeholder={t('flex.search.policies')}
            className='max-w-sm'
          />
          <Button size='sm' variant='outline' onClick={applyFilters} disabled={loading}>
            {t('flex.policies.apply')}
          </Button>
          <select
            aria-label={t('pagesC.policyGates.card.active')}
            value={statusFilter}
            onChange={(e) => changeStatusFilter(e.target.value)}
            className="border-input bg-background h-8 rounded-md border px-2 text-sm"
          >
            <option value=''>all</option>
            <option value='active'>{t('pagesC.policyGates.card.active')}</option>
            <option value='disabled'>{t('pagesC.policyGates.card.disabled')}</option>
          </select>
          <select
            aria-label={t('flex.policies.decision')}
            value={decisionFilter}
            onChange={(e) => changeDecisionFilter(e.target.value)}
            className="border-input bg-background h-8 rounded-md border px-2 text-sm"
          >
            <option value=''>{t('flex.policies.anyDecision')}</option>
            <option value='block'>{t('flex.policies.block')}</option>
            <option value='allow'>{t('flex.policies.allow')}</option>
          </select>
          {views.length > 0 && (
            <select
              aria-label={t('flex.policies.views.label')}
              value={selectedViewId}
              onChange={(e) => e.target.value && applyPolicyView(e.target.value)}
              className="border-input bg-background h-8 rounded-md border px-2 text-sm"
            >
              <option value=''>{t('flex.policies.views.label')}</option>
              {views.map((view) => (
                <option key={view.id} value={view.id}>{view.name}</option>
              ))}
            </select>
          )}
          {canWrite && (
            <div className='flex items-center gap-1'>
              <Input
                value={viewName}
                onChange={(e) => setViewName(e.target.value)}
                placeholder={t('flex.policies.views.namePlaceholder')}
                className='h-8 w-40 text-xs'
              />
              <Button
                size='sm'
                variant='outline'
                disabled={viewBusy || !viewName.trim()}
                onClick={() => void savePolicyView()}
              >
                {t('flex.policies.views.save')}
              </Button>
              {views.length > 0 && (
                <Button
                  size='sm'
                  variant='ghost'
                  aria-label={t('flex.policies.views.delete')}
                  disabled={!selectedViewId}
                  onClick={() => void deletePolicyView(selectedViewId)}
                >
                  <IconTrash className='h-3.5 w-3.5' />
                </Button>
              )}
            </div>
          )}
          {selectedIds.length > 0 && canWrite && (
            <div className='ml-auto flex items-center gap-2'>
              <span className='text-xs text-muted-foreground tabular-nums'>
                {t('flex.bulk.selected', { count: selectedIds.length })}
              </span>
              <Button size='sm' variant='outline' disabled={bulkBusy} onClick={() => void bulkSetEnabled(true)}>
                {t('flex.bulk.enable')}
              </Button>
              <Button size='sm' variant='outline' disabled={bulkBusy} onClick={() => void bulkSetEnabled(false)}>
                {t('flex.bulk.disable')}
              </Button>
            </div>
          )}
        </div>

        {formOpen && canWrite && (
          <Card className='border-primary/30'>
            <CardHeader>
              <CardTitle>
                {editingId
                  ? t('pagesC.policyGates.form.titleEdit')
                  : t('pagesC.policyGates.form.titleCreate')}
              </CardTitle>
              <CardDescription>{t('pagesC.policyGates.form.description')}</CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleSave} className='space-y-4'>
                {!editingId && (
                  <div className='space-y-1.5'>
                    <Label htmlFor='pol-template'>{t('flex.policyTemplates.label')}</Label>
                    <select
                      id='pol-template'
                      value={templateId}
                      onChange={(e) => applyTemplate(e.target.value)}
                      className='flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm'
                    >
                      <option value='kev-block'>{t('flex.policyTemplates.kevBlock')}</option>
                      <option value='asvs-baseline'>{t('flex.policyTemplates.asvs')}</option>
                      <option value='warn-only'>{t('flex.policyTemplates.warnOnly')}</option>
                    </select>
                    <p className='text-muted-foreground text-xs'>{t('flex.policyTemplates.hint')}</p>
                  </div>
                )}
                <div className='grid gap-4 md:grid-cols-2'>
                  <div className='space-y-1.5'>
                    <Label htmlFor='pol-name'>{t('pagesC.policyGates.form.name')}</Label>
                    <Input
                      id='pol-name'
                      required
                      placeholder={t('pagesC.policyGates.form.namePlaceholder')}
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                    />
                  </div>
                  <div className='space-y-1.5'>
                    <Label htmlFor='pol-epss'>{t('pagesC.policyGates.form.epssThreshold')}</Label>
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
                    <Label htmlFor='pol-sev'>
                      {t('pagesC.policyGates.form.severityThreshold')}
                    </Label>
                    <select
                      id='pol-sev'
                      value={severityThreshold}
                      onChange={(e) => setSeverityThreshold(e.target.value)}
                      className='flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm'
                    >
                      <option value='critical'>
                        {t('pagesC.policyGates.form.severityCritical')}
                      </option>
                      <option value='high'>{t('pagesC.policyGates.form.severityHigh')}</option>
                      <option value='medium'>
                        {t('pagesC.policyGates.form.severityMedium')}
                      </option>
                    </select>
                  </div>
                </div>

                <div className='grid gap-3 md:grid-cols-3'>
                  <div className='flex items-center justify-between rounded-lg border p-3 text-sm'>
                    <Label htmlFor='pol-fc'>{t('pagesC.policyGates.form.failClosed')}</Label>
                    <Switch id='pol-fc' checked={failClosed} onCheckedChange={setFailClosed} />
                  </div>
                  <div className='flex items-center justify-between rounded-lg border p-3 text-sm'>
                    <Label htmlFor='pol-kev'>{t('pagesC.policyGates.form.blockKev')}</Label>
                    <Switch id='pol-kev' checked={blockOnKev} onCheckedChange={setBlockOnKev} />
                  </div>
                  <div className='flex items-center justify-between rounded-lg border p-3 text-sm'>
                    <Label htmlFor='pol-sec'>{t('pagesC.policyGates.form.blockSecrets')}</Label>
                    <Switch id='pol-sec' checked={blockOnSecrets} onCheckedChange={setBlockOnSecrets} />
                  </div>
                </div>

                <div className='flex justify-end gap-2'>
                  <Button type='button' variant='outline' onClick={() => setFormOpen(false)}>
                    {t('common.cancel')}
                  </Button>
                  <Button type='submit' disabled={saving}>
                    {saving
                      ? t('pagesC.policyGates.form.saving')
                      : editingId
                        ? t('pagesC.policyGates.form.saveChanges')
                        : t('pagesC.policyGates.form.submitCreate')}
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        )}

        {loading ? (
          <div className='text-sm text-muted-foreground'>{t('pagesC.policyGates.loading')}</div>
        ) : items.length === 0 ? (
          <Card>
            <CardContent className='flex flex-col items-center justify-center py-12 text-center'>
              <IconShieldCheck className='mb-3 h-10 w-10 text-muted-foreground/60' />
              <p className='text-sm font-medium'>{t('pagesC.policyGates.empty.title')}</p>
              <p className='mt-1 text-xs text-muted-foreground'>
                {t('pagesC.policyGates.empty.body')}
              </p>
            </CardContent>
          </Card>
        ) : (
          <div className='grid gap-4 md:grid-cols-2'>
            {shown.map((pol) => (
              <Card key={pol.id}>
                <CardHeader className='flex flex-row items-start justify-between gap-3 space-y-0'>
                  <div className='flex items-start gap-2'>
                    <input
                      type='checkbox'
                      className='mt-1 size-3.5'
                      aria-label={pol.name ?? pol.id}
                      checked={selectedIds.includes(pol.id)}
                      onChange={() =>
                        setSelectedIds((prev) =>
                          prev.includes(pol.id) ? prev.filter((x) => x !== pol.id) : [...prev, pol.id]
                        )
                      }
                    />
                    <div>
                    <CardTitle className='text-base'>
                      {pol.name || t('pagesC.policyGates.card.unnamed')}
                    </CardTitle>
                    <CardDescription className='mt-1 flex flex-wrap gap-1.5'>
                      <Badge variant={pol.enabled ? 'default' : 'secondary'}>
                        {pol.enabled
                          ? t('pagesC.policyGates.card.active')
                          : t('pagesC.policyGates.card.disabled')}
                      </Badge>
                      <Badge variant={pol.fail_closed ? 'destructive' : 'outline'}>
                        {pol.fail_closed
                          ? t('pagesC.policyGates.card.failClosed')
                          : t('pagesC.policyGates.card.warnOnly')}
                      </Badge>
                    </CardDescription>
                    </div>
                  </div>
                  {canWrite && (
                    <div className='flex items-center gap-1'>
                      <Button size='icon' variant='ghost' onClick={() => openEdit(pol)} aria-label={t('pagesC.policyGates.card.editAria')}>
                        <IconEdit className='h-4 w-4' />
                      </Button>
                      {confirmDeleteId === pol.id ? (
                        <Button size='sm' variant='destructive' onClick={() => void handleDelete(pol.id)}>
                          {t('pagesC.policyGates.card.confirmDelete')}
                        </Button>
                      ) : (
                        <Button
                          size='icon'
                          variant='ghost'
                          onClick={() => setConfirmDeleteId(pol.id)}
                          aria-label={t('pagesC.policyGates.card.deleteAria')}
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
                      <span className='text-muted-foreground'>
                        {t('pagesC.policyGates.card.epssThreshold')}
                      </span>{' '}
                      <span className='font-semibold'>
                        {Number(pol.rules_json?.epss_threshold ?? 0.7).toFixed(2)}
                      </span>
                    </div>
                    <div>
                      <span className='text-muted-foreground'>
                        {t('pagesC.policyGates.card.severity')}
                      </span>{' '}
                      <span className='font-semibold uppercase'>
                        {String(pol.rules_json?.severity_threshold ?? 'critical')}
                      </span>
                    </div>
                    <div>
                      <span className='text-muted-foreground'>
                        {t('pagesC.policyGates.card.kev')}
                      </span>{' '}
                      <span className='font-semibold'>
                        {pol.rules_json?.block_on_kev === false ? 'ALLOW' : 'BLOCK'}
                      </span>
                    </div>
                    <div>
                      <span className='text-muted-foreground'>
                        {t('pagesC.policyGates.card.secrets')}
                      </span>{' '}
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
                        <Label htmlFor={`pol-en-${pol.id}`} className='text-xs'>
                          {t('pagesC.policyGates.card.enabled')}
                        </Label>
                      </div>
                      <div className='flex items-center gap-2'>
                        <Switch
                          id={`pol-fc-${pol.id}`}
                          checked={pol.fail_closed}
                          onCheckedChange={() => void handleToggle(pol, 'fail_closed')}
                        />
                        <Label htmlFor={`pol-fc-${pol.id}`} className='text-xs'>
                          {t('pagesC.policyGates.card.failClosed')}
                        </Label>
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
