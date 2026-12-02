'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import { IconDownload, IconTrash, IconUpload, IconUserPlus } from '@tabler/icons-react';
import { toast } from 'sonner';
import { AccessRestricted } from '@/components/access-restricted';
import { useI18n } from '@/components/i18n/locale-provider';
import PageContainer from '@/components/layout/page-container';
import { NotifiersPanel } from '@/components/settings/notifiers-panel';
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
import { Switch } from '@/components/ui/switch';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { AutomationSettings } from '@/features/settings/automation-settings';
import { apiFetch, type WorkspaceRole } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

interface MemberItem {
  id: string;
  user_id: string;
  workspace_id: string;
  role: WorkspaceRole;
  created_at?: string | null;
}

export default function SettingsPage() {
  const { t } = useI18n();
  const { can, canAny, loading: permLoading } = usePermissions();
  const canReadSettings = can('settings:read');
  const canWritePolicy = can('settings:write_policy');
  const canWriteSecurity = can('settings:write_security');
  const canReadMembers = can('members:read');
  const canWriteMembers = can('members:write');
  const isReadOnly = !canAny(['settings:write_policy', 'settings:write_security']);

  const [mode, setMode] = useState<'personal' | 'team'>('personal');
  const [timezone, setTimezone] = useState('Asia/Jakarta');
  const [retentionDays, setRetentionDays] = useState(90);
  const [maxAcceptanceDays, setMaxAcceptanceDays] = useState(90);
  const [blockOnKev, setBlockOnKev] = useState(true);
  const [blockOnCriticalCount, setBlockOnCriticalCount] = useState(1);
  const [allowlist, setAllowlist] = useState('');
  const [routeGateFail, setRouteGateFail] = useState(true);
  const [routeKev, setRouteKev] = useState(true);
  const [routeP1, setRouteP1] = useState(false);
  const [slaTargets, setSlaTargets] = useState<Record<string, number>>({
    kev: 7,
    P0_CRITICAL: 7,
    P1_HIGH: 14,
    P2_MEDIUM: 30,
    P3_LOW: 90
  });
  const [riskWeights, setRiskWeights] = useState<Record<string, number>>({
    cvss: 0.35,
    epss: 0.3,
    kev: 0.25,
    exposure: 0.15
  });
  const [encryptionKeyVersion, setEncryptionKeyVersion] = useState<string>('-');
  const [webhookSecretMasked, setWebhookSecretMasked] = useState<string>('');
  const [cachedCves, setCachedCves] = useState(0);
  const [lastThreatSyncAt, setLastThreatSyncAt] = useState<string | null>(null);
  const [syncingFeeds, setSyncingFeeds] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  // Retention cleanup dialog
  const [retentionDialogOpen, setRetentionDialogOpen] = useState(false);
  const [runningRetention, setRunningRetention] = useState(false);

  // Members & RBAC state
  const [members, setMembers] = useState<MemberItem[]>([]);
  const [membersLoading, setMembersLoading] = useState(false);
  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteRole, setInviteRole] = useState<WorkspaceRole>('developer');
  const [inviting, setInviting] = useState(false);
  const [confirmRemoveId, setConfirmRemoveId] = useState<string | null>(null);
  const [configBusy, setConfigBusy] = useState(false);

  const ownerCount = useMemo(
    () => members.filter((m) => m.role === 'owner').length,
    [members]
  );

  const loadSettings = useCallback(async () => {
    const res = await apiFetch('/api/v1/settings').catch(() => null);
    if (!res?.ok) return;
    const d = await res.json();
    if (d.mode === 'personal' || d.mode === 'team') setMode(d.mode);
    if (d.timezone) setTimezone(String(d.timezone));
    if (typeof d.raw_sarif_retention_days === 'number') setRetentionDays(d.raw_sarif_retention_days);
    if (typeof d.max_risk_acceptance_days === 'number') setMaxAcceptanceDays(d.max_risk_acceptance_days);
    if (typeof d.block_on_kev === 'boolean') setBlockOnKev(d.block_on_kev);
    if (typeof d.block_on_critical_count === 'number') setBlockOnCriticalCount(d.block_on_critical_count);
    if (Array.isArray(d.allow_private_connector_hosts)) {
      setAllowlist(d.allow_private_connector_hosts.join(', '));
    }
    if (d.notification_routing) {
      setRouteGateFail(Boolean(d.notification_routing.on_gate_fail));
      setRouteKev(Boolean(d.notification_routing.on_kev));
      setRouteP1(Boolean(d.notification_routing.on_p1_high));
    }
    if (d.sla_targets_days && typeof d.sla_targets_days === 'object') {
      setSlaTargets((prev) => ({ ...prev, ...d.sla_targets_days }));
    }
    if (d.composite_risk_weights && typeof d.composite_risk_weights === 'object') {
      setRiskWeights((prev) => ({ ...prev, ...d.composite_risk_weights }));
    }
    if (d.encryption_key_version) {
      setEncryptionKeyVersion(String(d.encryption_key_version));
    }
    if (typeof d.webhook_signing_secret_masked === 'string') {
      setWebhookSecretMasked(d.webhook_signing_secret_masked);
    }
    if (d.threat_intel_cache && typeof d.threat_intel_cache === 'object') {
      setCachedCves(Number(d.threat_intel_cache.cve_count ?? 0));
      setLastThreatSyncAt(d.threat_intel_cache.last_synced_at ? String(d.threat_intel_cache.last_synced_at) : null);
    }
  }, []);

  const loadMembers = useCallback(async () => {
    if (!canReadMembers) return;
    setMembersLoading(true);
    const res = await apiFetch('/api/v1/members').catch(() => null);
    if (res?.ok) {
      const d = await res.json();
      setMembers(Array.isArray(d.items) ? d.items : []);
    }
    setMembersLoading(false);
  }, [canReadMembers]);

  useEffect(() => {
    if (permLoading || !canReadSettings) return;
    let active = true;
    void apiFetch('/api/v1/settings')
      .then(async (res) => {
        if (!active || !res.ok) return;
        const d = await res.json();
        if (!active) return;
        if (d.mode === 'personal' || d.mode === 'team') setMode(d.mode);
        if (d.timezone) setTimezone(String(d.timezone));
        if (typeof d.raw_sarif_retention_days === 'number') setRetentionDays(d.raw_sarif_retention_days);
        if (typeof d.max_risk_acceptance_days === 'number') setMaxAcceptanceDays(d.max_risk_acceptance_days);
    if (typeof d.block_on_kev === 'boolean') setBlockOnKev(d.block_on_kev);
    if (typeof d.block_on_critical_count === 'number') setBlockOnCriticalCount(d.block_on_critical_count);
        if (Array.isArray(d.allow_private_connector_hosts)) {
          setAllowlist(d.allow_private_connector_hosts.join(', '));
        }
        if (d.notification_routing) {
          setRouteGateFail(Boolean(d.notification_routing.on_gate_fail));
          setRouteKev(Boolean(d.notification_routing.on_kev));
          setRouteP1(Boolean(d.notification_routing.on_p1_high));
        }
        if (d.sla_targets_days && typeof d.sla_targets_days === 'object') {
          setSlaTargets((prev) => ({ ...prev, ...d.sla_targets_days }));
        }
        if (d.composite_risk_weights && typeof d.composite_risk_weights === 'object') {
          setRiskWeights((prev) => ({ ...prev, ...d.composite_risk_weights }));
        }
        if (d.encryption_key_version) {
          setEncryptionKeyVersion(String(d.encryption_key_version));
        }
        if (typeof d.webhook_signing_secret_masked === 'string') {
          setWebhookSecretMasked(d.webhook_signing_secret_masked);
        }
        if (d.threat_intel_cache && typeof d.threat_intel_cache === 'object') {
          setCachedCves(Number(d.threat_intel_cache.cve_count ?? 0));
          setLastThreatSyncAt(d.threat_intel_cache.last_synced_at ? String(d.threat_intel_cache.last_synced_at) : null);
        }
      })
      .catch(() => null);
    if (canReadMembers) {
      void apiFetch('/api/v1/members')
        .then(async (res) => {
          if (!active || !res.ok) return;
          const d = await res.json();
          if (active) setMembers(Array.isArray(d.items) ? d.items : []);
        })
        .catch(() => null);
    }
    return () => {
      active = false;
    };
  }, [permLoading, canReadSettings, canReadMembers]);

  if (permLoading) {
    return <PageContainer><div className='p-6 text-sm text-muted-foreground'>{t('pagesD.settings.loadingPermissions')}</div></PageContainer>;
  }
  if (!canReadSettings) {
    return <AccessRestricted requiredPermission='settings:read' />;
  }

  async function handleSaveSettings() {
    setStatusMessage(t('pagesD.settings.status.saving'));
    const hosts = allowlist.split(',').map((h) => h.trim()).filter(Boolean);
    const payload: Record<string, unknown> = {};
    if (canWritePolicy) {
      payload.sla_targets_days = {
        kev: Math.max(1, Number(slaTargets.kev) || 7),
        P0_CRITICAL: Math.max(1, Number(slaTargets.P0_CRITICAL) || 7),
        P1_HIGH: Math.max(1, Number(slaTargets.P1_HIGH) || 14),
        P2_MEDIUM: Math.max(1, Number(slaTargets.P2_MEDIUM) || 30),
        P3_LOW: Math.max(1, Number(slaTargets.P3_LOW) || 90)
      };
      payload.max_risk_acceptance_days = Math.max(1, Number(maxAcceptanceDays) || 90);
      payload.block_on_kev = blockOnKev;
      payload.block_on_critical_count = Math.max(0, Number(blockOnCriticalCount) || 0);
      payload.notification_routing = { on_gate_fail: routeGateFail, on_kev: routeKev, on_p1_high: routeP1 };
    }
    if (canWriteSecurity) {
      payload.mode = mode;
      payload.timezone = timezone.trim() || 'Asia/Jakarta';
      payload.raw_sarif_retention_days = Math.max(7, Number(retentionDays) || 90);
      payload.allow_private_connector_hosts = hosts;
    }
    const res = await apiFetch('/api/v1/settings', {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    }).catch(() => null);
    if (res?.ok) {
      setStatusMessage(t('pagesD.settings.status.saved'));
      toast.success(t('pagesD.settings.toast.saved'));
    } else {
      const err = res ? await res.json().catch(() => ({})) : {};
      setStatusMessage(err.detail || t('pagesD.settings.error.save'));
      toast.error(err.detail || t('pagesD.settings.error.save'));
    }
  }

  async function handleRestoreDefaults() {
    const sections: string[] = [];
    if (canWritePolicy) sections.push('sla', 'risk_weights');
    if (canWriteSecurity) sections.push('retention');
    if (sections.length === 0) return;
    const res = await apiFetch('/api/v1/settings/defaults', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sections })
    }).catch(() => null);
    if (res?.ok) {
      setStatusMessage(t('pagesD.settings.status.defaultsRestored'));
      toast.success(t('pagesD.settings.toast.defaultsRestored'));
      await loadSettings();
    } else {
      toast.error(t('pagesD.settings.error.restoreDefaults'));
    }
  }

  async function handleSyncFeeds() {
    setSyncingFeeds(true);
    const res = await apiFetch('/api/v1/threat-intel/sync', { method: 'POST' }).catch(() => null);
    setSyncingFeeds(false);
    if (res?.ok) {
      toast.success(t('pagesD.settings.toast.syncDone'));
      setStatusMessage(t('pagesD.settings.status.syncDone'));
      void loadSettings();
    } else {
      toast.error(t('pagesD.settings.error.sync'));
    }
  }

  async function handleRunRetentionCleanup() {
    if (!canWriteSecurity) return;
    setRunningRetention(true);
    const res = await apiFetch('/api/v1/settings/retention/run', { method: 'POST' }).catch(() => null);
    setRunningRetention(false);
    setRetentionDialogOpen(false);
    if (res?.ok) {
      const d = await res.json().catch(() => ({}));
      const pruned = Number(d.pruned_count ?? 0);
      toast.success(t('pagesD.settings.toast.retentionDone', { count: pruned }));
      setStatusMessage(t('pagesD.settings.status.retentionPruned', { count: pruned }));
    } else {
      const err = res ? await res.json().catch(() => ({})) : {};
      toast.error(err.detail || t('pagesD.settings.error.retention'));
    }
  }

  async function handleInviteMember(e: React.SyntheticEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!canWriteMembers || !inviteEmail.trim()) return;
    setInviting(true);
    const res = await apiFetch('/api/v1/members', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: inviteEmail.trim().toLowerCase(), role: inviteRole })
    }).catch(() => null);
    setInviting(false);
    if (!res?.ok) {
      const err = res ? await res.json().catch(() => ({})) : {};
      toast.error(err.detail || t('pagesD.settings.error.memberAdd'));
      return;
    }
    toast.success(t('pagesD.settings.toast.memberAdded'));
    setInviteEmail('');
    setInviteRole('developer');
    setInviteOpen(false);
    void loadMembers();
  }

  async function handleExportConfig() {
    setConfigBusy(true);
    const res = await apiFetch('/api/v1/config/export').catch(() => null);
    setConfigBusy(false);
    if (!res?.ok) {
      toast.error(t('flex.config.exportFailed'));
      return;
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `devsecops-hub-config-${new Date().toISOString().slice(0, 10)}.json`;
    link.click();
    URL.revokeObjectURL(url);
  }

  async function handleImportConfig(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    let parsed: unknown;
    try {
      parsed = JSON.parse(await file.text());
    } catch {
      toast.error(t('flex.config.invalidJson'));
      return;
    }
    setConfigBusy(true);
    const res = await apiFetch('/api/v1/config/import', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(parsed)
    }).catch(() => null);
    setConfigBusy(false);
    if (!res?.ok) {
      toast.error(t('flex.config.importFailed'));
      return;
    }
    const body = await res.json();
    toast.success(
      t('flex.config.imported', {
        policies: body.imported?.policies ?? 0,
        connectors: body.imported?.connectors ?? 0
      })
    );
    window.location.reload();
  }

  async function handleRoleChange(member: MemberItem, nextRole: WorkspaceRole) {
    if (!canWriteMembers) return;
    const res = await apiFetch(`/api/v1/members/${member.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ role: nextRole })
    }).catch(() => null);
    if (!res?.ok) {
      const err = res ? await res.json().catch(() => ({})) : {};
      toast.error(err.detail || t('pagesD.settings.error.memberRole'));
      return;
    }
    toast.success(t('pagesD.settings.toast.memberRoleUpdated'));
    void loadMembers();
  }

  async function handleRemoveMember(memberId: string) {
    if (!canWriteMembers) return;
    const res = await apiFetch(`/api/v1/members/${memberId}`, { method: 'DELETE' }).catch(() => null);
    setConfirmRemoveId(null);
    if (!res?.ok) {
      const err = res ? await res.json().catch(() => ({})) : {};
      toast.error(err.detail || t('pagesD.settings.error.memberRemove'));
      return;
    }
    toast.success(t('pagesD.settings.toast.memberRemoved'));
    void loadMembers();
  }

  const slaTiers = [
    { key: 'P0_CRITICAL', label: t('pagesD.settings.rbvm.sla.kev') },
    { key: 'P1_HIGH', label: t('pagesD.settings.rbvm.sla.p1') },
    { key: 'P2_MEDIUM', label: t('pagesD.settings.rbvm.sla.p2') },
    { key: 'P3_LOW', label: t('pagesD.settings.rbvm.sla.p3') }
  ] as const;

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-2'>
          <div>
            <h1 className='text-2xl font-semibold tracking-tight'>{t('pagesD.settings.title')}</h1>
            <p className='text-muted-foreground text-sm'>
              {t('pagesD.settings.subtitle')}
            </p>
          </div>
          <div className='flex items-center gap-2'>
            {isReadOnly && <Badge variant='outline'>{t('pagesD.settings.readOnly')}</Badge>}
            <Button variant='outline' onClick={() => void handleRestoreDefaults()} disabled={isReadOnly}>
              {t('pagesD.settings.restoreDefaults')}
            </Button>
            <Button onClick={() => void handleSaveSettings()} disabled={isReadOnly}>{t('pagesD.settings.saveChanges')}</Button>
          </div>
        </div>

        {statusMessage && (
          <p className='text-muted-foreground rounded-md border px-3 py-2 text-sm'>{statusMessage}</p>
        )}

        <Tabs defaultValue='general' orientation='vertical' className='flex flex-col gap-6 md:flex-row'>
          <TabsList className='flex h-auto w-full flex-row justify-start overflow-x-auto md:w-60 md:flex-col md:items-stretch'>
            <TabsTrigger value='general' className='justify-start'>{t('pagesD.settings.tab.general')}</TabsTrigger>
            <TabsTrigger value='rbvm' className='justify-start'>{t('pagesD.settings.tab.rbvm')}</TabsTrigger>
            <TabsTrigger value='threat-intel' className='justify-start'>{t('pagesD.settings.tab.threatIntel')}</TabsTrigger>
            <TabsTrigger value='security' className='justify-start'>{t('pagesD.settings.tab.security')}</TabsTrigger>
            <TabsTrigger value='notifications' className='justify-start'>{t('pagesD.settings.tab.notifications')}</TabsTrigger>
            <TabsTrigger value='members' className='justify-start'>{t('pagesD.settings.tab.members')}</TabsTrigger>
            <TabsTrigger value='automation' className='justify-start'>{t('flex.automation.tab')}</TabsTrigger>
          </TabsList>

          <div className='flex-1'>
            <TabsContent value='general' className='mt-0'>
              <Card>
                <CardHeader>
                  <div className='flex items-center justify-between'>
                    <CardTitle>{t('pagesD.settings.tab.general')}</CardTitle>
                    {!canWriteSecurity && <Badge variant='secondary'>{t('pagesD.settings.general.ownerOnly')}</Badge>}
                  </div>
                  <CardDescription>{t('pagesD.settings.general.description')}</CardDescription>
                </CardHeader>
                <CardContent className='grid gap-4 sm:grid-cols-2'>
                  <div className='space-y-2'>
                    <Label>{t('pagesD.settings.general.mode')}</Label>
                    <div className='flex gap-2'>
                      <Button
                        variant={mode === 'personal' ? 'default' : 'outline'}
                        disabled={!canWriteSecurity}
                        onClick={() => setMode('personal')}
                      >
                        {t('pagesD.settings.general.mode.personal')}
                      </Button>
                      <Button
                        variant={mode === 'team' ? 'default' : 'outline'}
                        disabled={!canWriteSecurity}
                        onClick={() => setMode('team')}
                      >
                        {t('pagesD.settings.general.mode.team')}
                      </Button>
                    </div>
                  </div>
                  <div className='space-y-2'>
                    <Label htmlFor='tz'>{t('pagesD.settings.general.timezone')}</Label>
                    <Input id='tz' disabled={!canWriteSecurity} value={timezone} onChange={(e) => setTimezone(e.target.value)} />
                  </div>
                  <div className='space-y-2'>
                    <Label htmlFor='retention'>{t('pagesD.settings.general.retention')}</Label>
                    <Input
                      id='retention'
                      type='number'
                      disabled={!canWriteSecurity}
                      className='tabular-nums'
                      value={retentionDays}
                      onChange={(e) => setRetentionDays(Number(e.target.value))}
                    />
                  </div>
                </CardContent>
              </Card>
              <Card className='mt-4'>
                <CardHeader>
                  <CardTitle className='text-base'>{t('flex.config.title')}</CardTitle>
                  <CardDescription>{t('flex.config.description')}</CardDescription>
                </CardHeader>
                <CardContent className='flex flex-wrap items-center gap-2'>
                  <Button
                    size='sm'
                    variant='outline'
                    disabled={configBusy}
                    onClick={() => void handleExportConfig()}
                  >
                    <IconDownload className='mr-1.5 h-4 w-4' />
                    {t('flex.config.export')}
                  </Button>
                  <label className='inline-flex cursor-pointer items-center gap-1.5 rounded-md border px-3 py-1.5 text-sm'>
                    <IconUpload className='h-4 w-4' />
                    <span>{t('flex.config.import')}</span>
                    <input
                      type='file'
                      accept='application/json,.json'
                      className='sr-only'
                      disabled={configBusy || !canWriteSecurity}
                      onChange={(e) => void handleImportConfig(e)}
                    />
                  </label>
                  <p className='text-muted-foreground text-xs'>{t('flex.config.hint')}</p>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='rbvm' className='mt-0'>
              <Card>
                <CardHeader>
                  <CardTitle>{t('pagesD.settings.tab.rbvm')}</CardTitle>
                  <CardDescription>
                    {t('pagesD.settings.rbvm.description', {
                      cvss: Math.round((riskWeights.cvss ?? 0.35) * 100),
                      epss: Math.round((riskWeights.epss ?? 0.3) * 100),
                      kev: Math.round((riskWeights.kev ?? 0.25) * 100),
                      exposure: Math.round((riskWeights.exposure ?? 0.15) * 100)
                    })}
                  </CardDescription>
                </CardHeader>
                <CardContent className='space-y-4'>
                  <div className='grid grid-cols-2 gap-3 text-sm tabular-nums sm:grid-cols-4'>
                    {slaTiers.map((tier) => (
                      <div key={tier.key} className='space-y-1.5 rounded-md border p-3'>
                        <Label htmlFor={`sla-${tier.key}`} className='text-xs text-muted-foreground'>
                          {tier.label}
                        </Label>
                        <Input
                          id={`sla-${tier.key}`}
                          type='number'
                          min={1}
                          disabled={!canWritePolicy}
                          className='h-8 tabular-nums'
                          value={slaTargets[tier.key] ?? 7}
                          onChange={(e) => {
                            const val = Math.max(1, Number(e.target.value) || 1);
                            setSlaTargets((prev) => ({
                              ...prev,
                              [tier.key]: val,
                              ...(tier.key === 'P0_CRITICAL' ? { kev: val } : {})
                            }));
                          }}
                        />
                      </div>
                    ))}
                  </div>
                  <div className='max-w-xs space-y-2'>
                    <Label htmlFor='max-accept'>{t('pagesD.settings.rbvm.maxAcceptance')}</Label>
                    <Input
                      id='max-accept'
                      type='number'
                      min={1}
                      disabled={!canWritePolicy}
                      className='tabular-nums'
                      value={maxAcceptanceDays}
                      onChange={(e) => setMaxAcceptanceDays(Number(e.target.value))}
                    />
                  </div>
                  <div className='max-w-xs space-y-2'>
                    <Label htmlFor='block-on-kev'>{t('flex.settings.blockOnKev')}</Label>
                    <input
                      id='block-on-kev'
                      type='checkbox'
                      className='size-4'
                      disabled={!canWritePolicy}
                      checked={blockOnKev}
                      onChange={(e) => setBlockOnKev(e.target.checked)}
                    />
                    <p className='text-muted-foreground text-xs'>{t('flex.settings.blockOnKevHelp')}</p>
                  </div>
                  <div className='max-w-xs space-y-2'>
                    <Label htmlFor='block-critical'>{t('flex.settings.blockOnCriticalCount')}</Label>
                    <Input
                      id='block-critical'
                      type='number'
                      min={0}
                      disabled={!canWritePolicy}
                      className='tabular-nums'
                      value={blockOnCriticalCount}
                      onChange={(e) => setBlockOnCriticalCount(Number(e.target.value))}
                    />
                    <p className='text-muted-foreground text-xs'>{t('flex.settings.blockOnCriticalCountHelp')}</p>
                  </div>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='threat-intel' className='mt-0'>
              <Card>
                <CardHeader>
                  <CardTitle>{t('pagesD.settings.tab.threatIntel')}</CardTitle>
                  <CardDescription>{t('pagesD.settings.threat.description')}</CardDescription>
                </CardHeader>
                <CardContent className='flex flex-wrap items-center justify-between gap-4'>
                  <div className='space-y-1 text-sm tabular-nums'>
                    <div>{t('pagesD.settings.threat.cached')} <span className='font-semibold'>{cachedCves}</span></div>
                    <div className='text-muted-foreground text-xs'>
                      {t('pagesD.settings.threat.lastSync')}{' '}
                      <span className='font-mono'>
                        {lastThreatSyncAt ? new Date(lastThreatSyncAt).toLocaleString() : t('pagesD.settings.threat.never')}
                      </span>
                    </div>
                  </div>
                  <Button onClick={() => void handleSyncFeeds()} disabled={syncingFeeds || !can('intel:sync')}>
                    {syncingFeeds ? t('pagesD.settings.threat.syncing') : t('pagesD.settings.threat.sync')}
                  </Button>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='security' className='mt-0 space-y-4'>
              <Card>
                <CardHeader>
                  <div className='flex items-center justify-between'>
                    <CardTitle>{t('pagesD.settings.tab.security')}</CardTitle>
                    {!canWriteSecurity && <Badge variant='secondary'>{t('pagesD.settings.general.ownerOnly')}</Badge>}
                  </div>
                  <CardDescription>{t('pagesD.settings.security.description')}</CardDescription>
                </CardHeader>
                <CardContent className='space-y-4'>
                  <div className='flex flex-wrap items-center gap-2 text-sm'>
                    <span>{t('pagesD.settings.security.activeKey')}</span>
                    <Badge variant='secondary' className='font-mono'>{encryptionKeyVersion} (AES-256-GCM + AAD)</Badge>
                  </div>
                  <div className='space-y-1 text-sm'>
                    <div className='text-xs font-medium text-muted-foreground'>{t('pagesD.settings.security.webhookSecret')}</div>
                    <div className='bg-muted rounded-md px-3 py-2 font-mono text-xs'>
                      {webhookSecretMasked || t('pagesD.settings.security.webhookNotConfigured')}
                    </div>
                  </div>
                  <div className='space-y-2'>
                    <Label htmlFor='ssrf'>{t('pagesD.settings.security.allowlist')}</Label>
                    <Input id='ssrf' disabled={!canWriteSecurity} value={allowlist} onChange={(e) => setAllowlist(e.target.value)} />
                    <p className='text-muted-foreground text-xs'>
                      {t('pagesD.settings.security.allowlistHint')}
                    </p>
                  </div>
                </CardContent>
              </Card>

              {canWriteSecurity && (
                <Card className='border-amber-500/25'>
                  <CardHeader>
                    <CardTitle className='text-base'>{t('pagesD.settings.security.cleanup.title')}</CardTitle>
                    <CardDescription>
                      {t('pagesD.settings.security.cleanup.description', { days: retentionDays })}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className='flex flex-wrap items-center justify-between gap-3'>
                    <p className='text-xs text-muted-foreground'>
                      {t('pagesD.settings.security.cleanup.hint')}
                    </p>
                    <Button variant='outline' onClick={() => setRetentionDialogOpen(true)}>
                      {t('pagesD.settings.security.cleanup.action')}
                    </Button>
                  </CardContent>
                </Card>
              )}
            </TabsContent>

            <TabsContent value='notifications' className='mt-0 space-y-4'>
              <NotifiersPanel />
              <Card>
                <CardHeader>
                  <CardTitle className='text-base'>{t('pagesD.settings.notifications.alertTitle')}</CardTitle>
                  <CardDescription>{t('pagesD.settings.notifications.alertDescription')}</CardDescription>
                </CardHeader>
                <CardContent className='space-y-3'>
                  <div className='flex items-center justify-between'><Label>{t('pagesD.settings.notifications.gateFail')}</Label><Switch disabled={isReadOnly} checked={routeGateFail} onCheckedChange={setRouteGateFail} /></div>
                  <div className='flex items-center justify-between'><Label>{t('pagesD.settings.notifications.kev')}</Label><Switch disabled={isReadOnly} checked={routeKev} onCheckedChange={setRouteKev} /></div>
                  <div className='flex items-center justify-between'><Label>{t('pagesD.settings.notifications.p1')}</Label><Switch disabled={isReadOnly} checked={routeP1} onCheckedChange={setRouteP1} /></div>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='members' className='mt-0'>
              <Card>
                <CardHeader className='flex flex-row flex-wrap items-center justify-between gap-3'>
                  <div>
                    <div className='flex items-center gap-2'>
                      <CardTitle>{t('pagesD.settings.tab.members')}</CardTitle>
                      {!canWriteMembers && <Badge variant='secondary'>{t('pagesD.settings.members.readOnly')}</Badge>}
                    </div>
                    <CardDescription>
                      {t('pagesD.settings.members.description')}
                    </CardDescription>
                  </div>
                  {canWriteMembers && (
                    <Button size='sm' onClick={() => setInviteOpen(true)}>
                      <IconUserPlus className='mr-1.5 h-4 w-4' />
                      {t('pagesD.settings.members.invite')}
                    </Button>
                  )}
                </CardHeader>
                <CardContent className='space-y-3'>
                  {membersLoading ? (
                    <div className='text-xs text-muted-foreground'>{t('pagesD.settings.members.loading')}</div>
                  ) : members.length === 0 ? (
                    <div className='text-xs text-muted-foreground'>{t('pagesD.settings.members.empty')}</div>
                  ) : (
                    members.map((m) => {
                      const isLastOwner = m.role === 'owner' && ownerCount <= 1;
                      return (
                        <div
                          key={m.id}
                          className='flex flex-wrap items-center justify-between gap-3 rounded-md border p-3 text-sm'
                        >
                          <div className='min-w-0'>
                            <div className='truncate font-mono text-xs font-medium'>{m.user_id}</div>
                            <div className='text-muted-foreground text-[11px]'>
                              {t('pagesD.settings.members.added', {
                                date: m.created_at ? new Date(m.created_at).toLocaleDateString() : '-'
                              })}
                            </div>
                          </div>
                          <div className='flex items-center gap-2'>
                            {canWriteMembers ? (
                              <>
                                <select
                                  aria-label={t('pagesD.settings.members.roleAria', { userId: m.user_id })}
                                  title={isLastOwner ? t('pagesD.settings.members.lastOwner') : t('pagesD.settings.members.changeRole')}
                                  disabled={isLastOwner}
                                  value={m.role}
                                  onChange={(e) => void handleRoleChange(m, e.target.value as WorkspaceRole)}
                                  className='bg-background h-8 rounded-md border px-2 text-xs capitalize disabled:opacity-50'
                                >
                                  <option value='owner'>Owner</option>
                                  <option value='appsec'>AppSec</option>
                                  <option value='developer'>Developer</option>
                                  <option value='auditor'>Auditor</option>
                                </select>
                                {confirmRemoveId === m.id ? (
                                  <Button
                                    size='sm'
                                    variant='destructive'
                                    disabled={isLastOwner}
                                    onClick={() => void handleRemoveMember(m.id)}
                                  >
                                    {t('pagesD.settings.members.confirm')}
                                  </Button>
                                ) : (
                                  <Button
                                    size='icon'
                                    variant='ghost'
                                    disabled={isLastOwner}
                                    title={isLastOwner ? t('pagesD.settings.members.lastOwner') : t('pagesD.settings.members.remove')}
                                    aria-label={t('pagesD.settings.members.remove')}
                                    onClick={() => setConfirmRemoveId(m.id)}
                                  >
                                    <IconTrash className='h-4 w-4 text-destructive' />
                                  </Button>
                                )}
                              </>
                            ) : (
                              <Badge variant='outline' className='capitalize'>{m.role}</Badge>
                            )}
                          </div>
                        </div>
                      );
                    })
                  )}
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='automation' className='mt-0'>
              <AutomationSettings />
            </TabsContent>
          </div>
        </Tabs>

        {/* Invite Member Dialog */}
        <Dialog open={inviteOpen} onOpenChange={setInviteOpen}>
          <DialogContent className='sm:max-w-md'>
            <DialogHeader>
              <DialogTitle>{t('pagesD.settings.members.inviteTitle')}</DialogTitle>
              <DialogDescription>
                {t('pagesD.settings.members.inviteDescription')}
              </DialogDescription>
            </DialogHeader>
            <form onSubmit={handleInviteMember} className='space-y-4'>
              <div className='space-y-1.5'>
                <Label htmlFor='inv-email'>{t('flex.members.email')}</Label>
                <Input
                  id='inv-email'
                  required
                  type='email'
                  placeholder='teammate@company.com'
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                />
                <p className='text-muted-foreground text-xs'>{t('flex.members.emailHint')}</p>
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='inv-role'>{t('pagesD.settings.members.role')}</Label>
                <select
                  id='inv-role'
                  value={inviteRole}
                  onChange={(e) => setInviteRole(e.target.value as WorkspaceRole)}
                  className='bg-background h-9 w-full rounded-md border px-3 text-sm'
                >
                  <option value='owner'>Owner</option>
                  <option value='appsec'>AppSec</option>
                  <option value='developer'>Developer</option>
                  <option value='auditor'>Auditor</option>
                </select>
              </div>
              <DialogFooter>
                <Button type='button' variant='outline' onClick={() => setInviteOpen(false)}>{t('common.cancel')}</Button>
                <Button type='submit' disabled={inviting}>{inviting ? t('pagesD.settings.members.adding') : t('pagesD.settings.members.add')}</Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>

        {/* Retention Cleanup Confirm Dialog */}
        <Dialog open={retentionDialogOpen} onOpenChange={setRetentionDialogOpen}>
          <DialogContent className='sm:max-w-md'>
            <DialogHeader>
              <DialogTitle>{t('pagesD.settings.security.cleanup.dialogTitle')}</DialogTitle>
              <DialogDescription>
                {t('pagesD.settings.security.cleanup.dialogDescription', { days: retentionDays })}
              </DialogDescription>
            </DialogHeader>
            <DialogFooter>
              <Button type='button' variant='outline' onClick={() => setRetentionDialogOpen(false)}>{t('common.cancel')}</Button>
              <Button onClick={() => void handleRunRetentionCleanup()} disabled={runningRetention}>
                {runningRetention ? t('pagesD.settings.security.cleanup.running') : t('pagesD.settings.security.cleanup.runNow')}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>
    </PageContainer>
  );
}
