'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import { IconTrash, IconUserPlus } from '@tabler/icons-react';
import { toast } from 'sonner';
import { AccessRestricted } from '@/components/access-restricted';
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
  const [inviteUserId, setInviteUserId] = useState('');
  const [inviteRole, setInviteRole] = useState<WorkspaceRole>('developer');
  const [inviting, setInviting] = useState(false);
  const [confirmRemoveId, setConfirmRemoveId] = useState<string | null>(null);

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
    return <PageContainer><div className='p-6 text-sm text-muted-foreground'>Loading permissions...</div></PageContainer>;
  }
  if (!canReadSettings) {
    return <AccessRestricted requiredPermission='settings:read' />;
  }

  async function handleSaveSettings() {
    setStatusMessage('Saving settings...');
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
      setStatusMessage('Settings saved and recorded in audit log.');
      toast.success('Workspace settings saved.');
    } else {
      const err = res ? await res.json().catch(() => ({})) : {};
      setStatusMessage(err.detail || 'Failed to save settings.');
      toast.error(err.detail || 'Failed to save settings.');
    }
  }

  async function handleSyncFeeds() {
    setSyncingFeeds(true);
    const res = await apiFetch('/api/v1/threat-intel/sync', { method: 'POST' }).catch(() => null);
    setSyncingFeeds(false);
    if (res?.ok) {
      toast.success('EPSS + CISA KEV sync completed.');
      setStatusMessage('EPSS + CISA KEV sync completed.');
      void loadSettings();
    } else {
      toast.error('Failed to sync threat intel feeds.');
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
      toast.success(`Retention cleanup complete: ${pruned} expired SARIF archive(s) pruned.`);
      setStatusMessage(`Retention cleanup pruned ${pruned} expired SARIF archive(s).`);
    } else {
      const err = res ? await res.json().catch(() => ({})) : {};
      toast.error(err.detail || 'Retention cleanup failed.');
    }
  }

  async function handleInviteMember(e: React.FormEvent) {
    e.preventDefault();
    if (!canWriteMembers || !inviteUserId.trim()) return;
    setInviting(true);
    const res = await apiFetch('/api/v1/members', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_id: inviteUserId.trim(), role: inviteRole })
    }).catch(() => null);
    setInviting(false);
    if (!res?.ok) {
      const err = res ? await res.json().catch(() => ({})) : {};
      toast.error(err.detail || 'Failed to add member.');
      return;
    }
    toast.success('Workspace member added.');
    setInviteUserId('');
    setInviteRole('developer');
    setInviteOpen(false);
    void loadMembers();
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
      toast.error(err.detail || 'Failed to update member role.');
      return;
    }
    toast.success('Member role updated.');
    void loadMembers();
  }

  async function handleRemoveMember(memberId: string) {
    if (!canWriteMembers) return;
    const res = await apiFetch(`/api/v1/members/${memberId}`, { method: 'DELETE' }).catch(() => null);
    setConfirmRemoveId(null);
    if (!res?.ok) {
      const err = res ? await res.json().catch(() => ({})) : {};
      toast.error(err.detail || 'Failed to remove member.');
      return;
    }
    toast.success('Member removed from workspace.');
    void loadMembers();
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-2'>
          <div>
            <h1 className='text-2xl font-semibold tracking-tight'>Workspace Settings</h1>
            <p className='text-muted-foreground text-sm'>
              Configure RBVM scoring, threat intel feeds, SSRF guardrails, retention, and workspace RBAC.
            </p>
          </div>
          <div className='flex items-center gap-2'>
            {isReadOnly && <Badge variant='outline'>Read-Only</Badge>}
            <Button onClick={() => void handleSaveSettings()} disabled={isReadOnly}>Save Changes</Button>
          </div>
        </div>

        {statusMessage && (
          <p className='text-muted-foreground rounded-md border px-3 py-2 text-sm'>{statusMessage}</p>
        )}

        <Tabs defaultValue='general' orientation='vertical' className='flex flex-col gap-6 md:flex-row'>
          <TabsList className='flex h-auto w-full flex-row justify-start overflow-x-auto md:w-60 md:flex-col md:items-stretch'>
            <TabsTrigger value='general' className='justify-start'>General &amp; Workspace</TabsTrigger>
            <TabsTrigger value='rbvm' className='justify-start'>RBVM &amp; SLA Policy</TabsTrigger>
            <TabsTrigger value='threat-intel' className='justify-start'>Threat Intel Feeds</TabsTrigger>
            <TabsTrigger value='security' className='justify-start'>Security &amp; Guardrails</TabsTrigger>
            <TabsTrigger value='notifications' className='justify-start'>Notifications</TabsTrigger>
            <TabsTrigger value='members' className='justify-start'>Members &amp; RBAC</TabsTrigger>
          </TabsList>

          <div className='flex-1'>
            <TabsContent value='general' className='mt-0'>
              <Card>
                <CardHeader>
                  <div className='flex items-center justify-between'>
                    <CardTitle>General &amp; Workspace</CardTitle>
                    {!canWriteSecurity && <Badge variant='secondary'>Owner Only</Badge>}
                  </div>
                  <CardDescription>Operating mode, timezone, and SARIF artifact retention.</CardDescription>
                </CardHeader>
                <CardContent className='grid gap-4 sm:grid-cols-2'>
                  <div className='space-y-2'>
                    <Label>Workspace Mode</Label>
                    <div className='flex gap-2'>
                      <Button
                        variant={mode === 'personal' ? 'default' : 'outline'}
                        disabled={!canWriteSecurity}
                        onClick={() => setMode('personal')}
                      >
                        Personal
                      </Button>
                      <Button
                        variant={mode === 'team' ? 'default' : 'outline'}
                        disabled={!canWriteSecurity}
                        onClick={() => setMode('team')}
                      >
                        Team
                      </Button>
                    </div>
                  </div>
                  <div className='space-y-2'>
                    <Label htmlFor='tz'>Timezone</Label>
                    <Input id='tz' disabled={!canWriteSecurity} value={timezone} onChange={(e) => setTimezone(e.target.value)} />
                  </div>
                  <div className='space-y-2'>
                    <Label htmlFor='retention'>Raw SARIF Retention (days)</Label>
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
            </TabsContent>

            <TabsContent value='rbvm' className='mt-0'>
              <Card>
                <CardHeader>
                  <CardTitle>RBVM &amp; SLA Policy</CardTitle>
                  <CardDescription>
                    Composite risk weights (CVSS {Math.round((riskWeights.cvss ?? 0.35) * 100)}%, EPSS {Math.round((riskWeights.epss ?? 0.3) * 100)}%, KEV {Math.round((riskWeights.kev ?? 0.25) * 100)}%, Exposure {Math.round((riskWeights.exposure ?? 0.15) * 100)}%) and editable MTTR SLA targets.
                  </CardDescription>
                </CardHeader>
                <CardContent className='space-y-4'>
                  <div className='grid grid-cols-2 gap-3 text-sm tabular-nums sm:grid-cols-4'>
                    {([
                      { key: 'P0_CRITICAL', label: 'KEV / P0 SLA (days)' },
                      { key: 'P1_HIGH', label: 'P1 High SLA (days)' },
                      { key: 'P2_MEDIUM', label: 'P2 Medium SLA (days)' },
                      { key: 'P3_LOW', label: 'P3 Low SLA (days)' }
                    ] as const).map((tier) => (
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
                    <Label htmlFor='max-accept'>Max Risk Acceptance Duration (days)</Label>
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
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='threat-intel' className='mt-0'>
              <Card>
                <CardHeader>
                  <CardTitle>Threat Intel Feeds</CardTitle>
                  <CardDescription>Managed threat-intelligence cache for FIRST EPSS and CISA KEV (no API key required).</CardDescription>
                </CardHeader>
                <CardContent className='flex flex-wrap items-center justify-between gap-4'>
                  <div className='space-y-1 text-sm tabular-nums'>
                    <div>Cached CVEs: <span className='font-semibold'>{cachedCves}</span></div>
                    <div className='text-muted-foreground text-xs'>
                      Last EPSS / KEV Sync:{' '}
                      <span className='font-mono'>
                        {lastThreatSyncAt ? new Date(lastThreatSyncAt).toLocaleString() : 'Not synced yet'}
                      </span>
                    </div>
                  </div>
                  <Button onClick={() => void handleSyncFeeds()} disabled={syncingFeeds || !can('intel:sync')}>
                    {syncingFeeds ? 'Syncing Feeds...' : 'Sync Feeds Now'}
                  </Button>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='security' className='mt-0 space-y-4'>
              <Card>
                <CardHeader>
                  <div className='flex items-center justify-between'>
                    <CardTitle>Security &amp; Guardrails</CardTitle>
                    {!canWriteSecurity && <Badge variant='secondary'>Owner Only</Badge>}
                  </div>
                  <CardDescription>SSRF allowlist, AES-256-GCM key status, and masked webhook signing secret.</CardDescription>
                </CardHeader>
                <CardContent className='space-y-4'>
                  <div className='flex flex-wrap items-center gap-2 text-sm'>
                    <span>Active Encryption Key:</span>
                    <Badge variant='secondary' className='font-mono'>{encryptionKeyVersion} (AES-256-GCM + AAD)</Badge>
                  </div>
                  <div className='space-y-1 text-sm'>
                    <div className='text-xs font-medium text-muted-foreground'>Webhook Signing Secret (Masked)</div>
                    <div className='bg-muted rounded-md px-3 py-2 font-mono text-xs'>
                      {webhookSecretMasked || 'Not configured (using default environment HMAC key)'}
                    </div>
                  </div>
                  <div className='space-y-2'>
                    <Label htmlFor='ssrf'>Private Connector Allowlist (comma-separated hosts/CIDRs)</Label>
                    <Input id='ssrf' disabled={!canWriteSecurity} value={allowlist} onChange={(e) => setAllowlist(e.target.value)} />
                    <p className='text-muted-foreground text-xs'>
                      Link-local and cloud metadata ranges are permanently blocked.
                    </p>
                  </div>
                </CardContent>
              </Card>

              {canWriteSecurity && (
                <Card className='border-amber-500/25'>
                  <CardHeader>
                    <CardTitle className='text-base'>SARIF Archive Retention Cleanup</CardTitle>
                    <CardDescription>
                      Prune expired compressed .sarif.gz files older than {retentionDays} days from private storage.
                    </CardDescription>
                  </CardHeader>
                  <CardContent className='flex flex-wrap items-center justify-between gap-3'>
                    <p className='text-xs text-muted-foreground'>
                      Findings, audit logs, and remediation speed history remain completely intact.
                    </p>
                    <Button variant='outline' onClick={() => setRetentionDialogOpen(true)}>
                      Run Retention Cleanup
                    </Button>
                  </CardContent>
                </Card>
              )}
            </TabsContent>

            <TabsContent value='notifications' className='mt-0 space-y-4'>
              <NotifiersPanel />
              <Card>
                <CardHeader>
                  <CardTitle className='text-base'>Workspace Alert Defaults</CardTitle>
                  <CardDescription>Default alert routing thresholds stored in workspace settings.</CardDescription>
                </CardHeader>
                <CardContent className='space-y-3'>
                  <div className='flex items-center justify-between'><Label>Instant alert on Policy Gate FAIL</Label><Switch disabled={isReadOnly} checked={routeGateFail} onCheckedChange={setRouteGateFail} /></div>
                  <div className='flex items-center justify-between'><Label>Instant alert on CISA KEV detected</Label><Switch disabled={isReadOnly} checked={routeKev} onCheckedChange={setRouteKev} /></div>
                  <div className='flex items-center justify-between'><Label>Alert on P1 High findings</Label><Switch disabled={isReadOnly} checked={routeP1} onCheckedChange={setRouteP1} /></div>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='members' className='mt-0'>
              <Card>
                <CardHeader className='flex flex-row flex-wrap items-center justify-between gap-3'>
                  <div>
                    <div className='flex items-center gap-2'>
                      <CardTitle>Members &amp; RBAC</CardTitle>
                      {!canWriteMembers && <Badge variant='secondary'>Read-Only</Badge>}
                    </div>
                    <CardDescription>
                      Manage workspace memberships with Segregation of Duties and Last-Owner protection.
                    </CardDescription>
                  </div>
                  {canWriteMembers && (
                    <Button size='sm' onClick={() => setInviteOpen(true)}>
                      <IconUserPlus className='mr-1.5 h-4 w-4' />
                      Invite Member
                    </Button>
                  )}
                </CardHeader>
                <CardContent className='space-y-3'>
                  {membersLoading ? (
                    <div className='text-xs text-muted-foreground'>Loading members...</div>
                  ) : members.length === 0 ? (
                    <div className='text-xs text-muted-foreground'>No members found for this workspace.</div>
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
                              Added {m.created_at ? new Date(m.created_at).toLocaleDateString() : '-'}
                            </div>
                          </div>
                          <div className='flex items-center gap-2'>
                            {canWriteMembers ? (
                              <>
                                <select
                                  aria-label={`Role for ${m.user_id}`}
                                  title={isLastOwner ? 'Workspace must retain at least one active Owner' : 'Change member role'}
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
                                    Confirm
                                  </Button>
                                ) : (
                                  <Button
                                    size='icon'
                                    variant='ghost'
                                    disabled={isLastOwner}
                                    title={isLastOwner ? 'Workspace must retain at least one active Owner' : 'Remove member'}
                                    aria-label='Remove member'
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
          </div>
        </Tabs>

        {/* Invite Member Dialog */}
        <Dialog open={inviteOpen} onOpenChange={setInviteOpen}>
          <DialogContent className='sm:max-w-md'>
            <DialogHeader>
              <DialogTitle>Invite Workspace Member</DialogTitle>
              <DialogDescription>
                Grant a registered user UUID access to this workspace with a specific RBAC role.
              </DialogDescription>
            </DialogHeader>
            <form onSubmit={handleInviteMember} className='space-y-4'>
              <div className='space-y-1.5'>
                <Label htmlFor='inv-uid'>User UUID</Label>
                <Input
                  id='inv-uid'
                  required
                  placeholder='00000000-0000-0000-0000-000000000000'
                  value={inviteUserId}
                  onChange={(e) => setInviteUserId(e.target.value)}
                  className='font-mono text-xs'
                />
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='inv-role'>Role</Label>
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
                <Button type='button' variant='outline' onClick={() => setInviteOpen(false)}>Cancel</Button>
                <Button type='submit' disabled={inviting}>{inviting ? 'Adding...' : 'Add Member'}</Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>

        {/* Retention Cleanup Confirm Dialog */}
        <Dialog open={retentionDialogOpen} onOpenChange={setRetentionDialogOpen}>
          <DialogContent className='sm:max-w-md'>
            <DialogHeader>
              <DialogTitle>Run SARIF Retention Cleanup?</DialogTitle>
              <DialogDescription>
                Only expired compressed .sarif.gz archives older than {retentionDays} days will be permanently deleted from private storage. All findings, audit logs, and MTTR history remain intact.
              </DialogDescription>
            </DialogHeader>
            <DialogFooter>
              <Button type='button' variant='outline' onClick={() => setRetentionDialogOpen(false)}>Cancel</Button>
              <Button onClick={() => void handleRunRetentionCleanup()} disabled={runningRetention}>
                {runningRetention ? 'Pruning...' : 'Run Cleanup Now'}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>
    </PageContainer>
  );
}
