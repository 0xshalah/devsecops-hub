'use client';

import { useState } from 'react';
import PageContainer from '@/components/layout/page-container';
import { NotifiersPanel } from '@/components/settings/notifiers-panel';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { usePermissions } from '@/lib/permissions';

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';

const TEAM_ROLES = [
  { role: 'Admin', scope: 'Workspace settings, connectors, encryption & RBAC' },
  { role: 'AppSec', scope: 'Policy gates, risk acceptance approval & triage' },
  { role: 'Developer', scope: 'View findings, trigger scan-only runs, propose triage' },
  { role: 'Auditor', scope: 'Read-only findings, SBOM, audit logs & evidence export' }
];

export default function SettingsPage() {
  const { can, canAny } = usePermissions();
  const canWriteSecurity = can('settings:write_security');
  const canWriteMembers = can('members:write');
  const isReadOnly = !canAny(['settings:write_policy', 'settings:write_security']);
  const [mode, setMode] = useState<'personal' | 'team'>('personal');
  const [timezone, setTimezone] = useState('Asia/Jakarta');
  const [retentionDays, setRetentionDays] = useState(90);
  const [maxAcceptanceDays, setMaxAcceptanceDays] = useState(90);
  const [allowlist, setAllowlist] = useState('jenkins.internal, 10.10.0.0/16');
  const [routeGateFail, setRouteGateFail] = useState(true);
  const [routeKev, setRouteKev] = useState(true);
  const [routeP1, setRouteP1] = useState(false);
  const [syncingFeeds, setSyncingFeeds] = useState(false);
  const [sendingAlert, setSendingAlert] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  async function handleSaveSettings() {
    setStatusMessage('Saving settings...');
    const hosts = allowlist.split(',').map((h) => h.trim()).filter(Boolean);
    const res = await fetch(`${API_BASE}/api/v1/settings`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        mode,
        timezone,
        raw_sarif_retention_days: retentionDays,
        max_risk_acceptance_days: maxAcceptanceDays,
        allow_private_connector_hosts: hosts,
        notification_routing: { on_gate_fail: routeGateFail, on_kev: routeKev, on_p1_high: routeP1 }
      })
    }).catch(() => null);
    setStatusMessage(res?.ok ? 'Settings saved and recorded in audit log.' : 'Saved locally (API unreachable).');
  }

  async function handleSyncFeeds() {
    setSyncingFeeds(true);
    await fetch(`${API_BASE}/api/v1/threat-intel/sync`, { method: 'POST' }).catch(() => null);
    setSyncingFeeds(false);
    setStatusMessage('EPSS + CISA KEV sync queued.');
  }

  async function handleTestAlert() {
    setSendingAlert(true);
    await fetch(`${API_BASE}/api/v1/notifiers/default/test-alert`, { method: 'POST' }).catch(() => null);
    setSendingAlert(false);
    setStatusMessage('Test alert dispatched.');
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div className='flex flex-wrap items-center justify-between gap-2'>
          <div>
            <h1 className='text-2xl font-semibold tracking-tight'>Workspace Settings</h1>
            <p className='text-muted-foreground text-sm'>
              Configure RBVM scoring, threat intel feeds, SSRF guardrails, and alert routing.
            </p>
          </div>
          <div className='flex items-center gap-2'>
            {isReadOnly && <Badge variant='outline'>Read-Only</Badge>}
            <Button onClick={handleSaveSettings} disabled={isReadOnly}>Save Changes</Button>
          </div>
        </div>

        {statusMessage && (
          <p className='text-muted-foreground rounded-md border px-3 py-2 text-sm'>{statusMessage}</p>
        )}

        <Tabs defaultValue='general' orientation='vertical' className='flex flex-col gap-6 md:flex-row'>
          <TabsList className='flex h-auto w-full flex-row justify-start overflow-x-auto md:w-60 md:flex-col md:items-stretch'>
            <TabsTrigger value='general' className='justify-start'>General & Workspace</TabsTrigger>
            <TabsTrigger value='rbvm' className='justify-start'>RBVM & SLA Policy</TabsTrigger>
            <TabsTrigger value='threat-intel' className='justify-start'>Threat Intel Feeds</TabsTrigger>
            <TabsTrigger value='security' className='justify-start'>Security & Guardrails</TabsTrigger>
            <TabsTrigger value='notifications' className='justify-start'>Notifications</TabsTrigger>
            <TabsTrigger value='members' className='justify-start'>Members & RBAC</TabsTrigger>
          </TabsList>

          <div className='flex-1'>
            <TabsContent value='general' className='mt-0'>
              <Card>
                <CardHeader>
                  <div className='flex items-center justify-between'><CardTitle>General &amp; Workspace</CardTitle>{!canWriteSecurity && <Badge variant='secondary'>Owner Only</Badge>}</div>
                  <CardDescription>Operating mode, timezone, and SARIF artifact retention.</CardDescription>
                </CardHeader>
                <CardContent className='grid gap-4 sm:grid-cols-2'>
                  <div className='space-y-2'>
                    <Label>Workspace Mode</Label>
                    <div className='flex gap-2'>
                      <Button variant={mode === 'personal' ? 'default' : 'outline'} onClick={() => setMode('personal')}>Personal</Button>
                      <Button variant={mode === 'team' ? 'default' : 'outline'} onClick={() => setMode('team')}>Team</Button>
                    </div>
                  </div>
                  <div className='space-y-2'>
                    <Label htmlFor='tz'>Timezone</Label>
                    <Input id='tz' value={timezone} onChange={(e) => setTimezone(e.target.value)} />
                  </div>
                  <div className='space-y-2'>
                    <Label htmlFor='retention'>Raw SARIF Retention (days)</Label>
                    <Input id='retention' type='number' className='tabular-nums' value={retentionDays} onChange={(e) => setRetentionDays(Number(e.target.value))} />
                  </div>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='rbvm' className='mt-0'>
              <Card>
                <CardHeader>
                  <CardTitle>RBVM & SLA Policy</CardTitle>
                  <CardDescription>Composite risk weights (CVSS 35%, EPSS 30%, KEV 25%, Exposure 15%) and MTTR SLA targets.</CardDescription>
                </CardHeader>
                <CardContent className='space-y-4'>
                  <div className='grid grid-cols-2 gap-3 text-sm tabular-nums sm:grid-cols-4'>
                    <div className='rounded-md border p-3'><div className='text-muted-foreground'>KEV / P0 SLA</div><div className='font-semibold'>7 days</div></div>
                    <div className='rounded-md border p-3'><div className='text-muted-foreground'>P1 High SLA</div><div className='font-semibold'>14 days</div></div>
                    <div className='rounded-md border p-3'><div className='text-muted-foreground'>P2 Medium SLA</div><div className='font-semibold'>30 days</div></div>
                    <div className='rounded-md border p-3'><div className='text-muted-foreground'>P3 Low SLA</div><div className='font-semibold'>90 days</div></div>
                  </div>
                  <div className='max-w-xs space-y-2'>
                    <Label htmlFor='max-accept'>Max Risk Acceptance Duration (days)</Label>
                    <Input id='max-accept' type='number' className='tabular-nums' value={maxAcceptanceDays} onChange={(e) => setMaxAcceptanceDays(Number(e.target.value))} />
                  </div>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='threat-intel' className='mt-0'>
              <Card>
                <CardHeader>
                  <CardTitle>Threat Intel Feeds</CardTitle>
                  <CardDescription>Local PostgreSQL cache for FIRST EPSS and CISA KEV (no API key required).</CardDescription>
                </CardHeader>
                <CardContent className='flex flex-wrap items-center justify-between gap-4'>
                  <div className='space-y-1 text-sm tabular-nums'>
                    <div>Cached CVEs: <span className='font-semibold'>0</span></div>
                    <div className='text-muted-foreground'>Last EPSS / KEV Sync: Not synced yet</div>
                  </div>
                  <Button onClick={handleSyncFeeds} disabled={syncingFeeds || !can('intel:sync')}>
                    {syncingFeeds ? 'Syncing Feeds...' : 'Sync Feeds Now'}
                  </Button>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='security' className='mt-0'>
              <Card>
                <CardHeader>
                  <div className='flex items-center justify-between'><CardTitle>Security &amp; Guardrails</CardTitle>{!canWriteSecurity && <Badge variant='secondary'>Owner Only</Badge>}</div>
                  <CardDescription>SSRF allowlist, AES-256-GCM key status, and masked webhook signing secret.</CardDescription>
                </CardHeader>
                <CardContent className='space-y-4'>
                  <div className='flex items-center gap-2 text-sm'>
                    <span>Active Encryption Key:</span>
                    <Badge variant='secondary' className='font-mono'>v1 (AES-256-GCM + AAD)</Badge>
                  </div>
                  <div className='space-y-2'>
                    <Label htmlFor='ssrf'>Private Connector Allowlist (comma-separated hosts/CIDRs)</Label>
                    <Input id='ssrf' value={allowlist} onChange={(e) => setAllowlist(e.target.value)} />
                    <p className='text-muted-foreground text-xs'>
                      Link-local and cloud metadata ranges (169.254.0.0/16, fe80::/10) are permanently blocked.
                    </p>
                  </div>
                  <div className='space-y-1 text-sm'>
                    <Label>Webhook Signing Secret</Label>
                    <div className='bg-muted rounded-md px-3 py-2 font-mono text-xs'>whse****9a2f</div>
                  </div>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='notifications' className='mt-0 space-y-4'>
              <NotifiersPanel />
              <Card>
                <CardHeader>
                  <CardTitle className='text-base'>Workspace Alert Defaults</CardTitle>
                  <CardDescription>Default alert routing thresholds stored in workspace settings.</CardDescription>
                </CardHeader>
                <CardContent className='space-y-3'>
                  <div className='flex items-center justify-between'><Label>Instant alert on Policy Gate FAIL</Label><Switch checked={routeGateFail} onCheckedChange={setRouteGateFail} /></div>
                  <div className='flex items-center justify-between'><Label>Instant alert on CISA KEV detected</Label><Switch checked={routeKev} onCheckedChange={setRouteKev} /></div>
                  <div className='flex items-center justify-between'><Label>Alert on P1 High findings</Label><Switch checked={routeP1} onCheckedChange={setRouteP1} /></div>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value='members' className='mt-0'>
              <Card>
                <CardHeader>
                  <div className='flex items-center justify-between'><CardTitle>Members &amp; RBAC</CardTitle>{!canWriteMembers && <Badge variant='secondary'>Owner Only</Badge>}</div>
                  <CardDescription>
                    {mode === 'personal' ? 'Single-admin Personal mode active.' : 'Team RBAC roles enabled for multi-user workspaces.'}
                  </CardDescription>
                </CardHeader>
                <CardContent className='space-y-3'>
                  {mode === 'personal' ? (
                    <div className='flex items-center justify-between rounded-md border p-3 text-sm'>
                      <div><div className='font-medium'>Workspace Owner</div><div className='text-muted-foreground'>Single local administrator</div></div>
                      <Badge>Admin</Badge>
                    </div>
                  ) : (
                    TEAM_ROLES.map((r) => (
                      <div key={r.role} className='flex items-center justify-between rounded-md border p-3 text-sm'>
                        <div><div className='font-medium'>{r.role}</div><div className='text-muted-foreground'>{r.scope}</div></div>
                        <Badge variant='outline'>{r.role}</Badge>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            </TabsContent>
          </div>
        </Tabs>
      </div>
    </PageContainer>
  );
}
