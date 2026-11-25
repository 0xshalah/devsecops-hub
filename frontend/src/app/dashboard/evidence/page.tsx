'use client';

import { useCallback, useEffect, useState } from 'react';
import {
  IconCheck,
  IconCopy,
  IconDownload,
  IconFileDescription,
  IconShieldCheck
} from '@tabler/icons-react';
import { AccessRestricted } from '@/components/access-restricted';
import PageContainer from '@/components/layout/page-container';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { apiFetch } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

interface ServiceOption {
  id: string;
  name: string;
}

interface ExportAuditRow {
  id: string;
  actor_email?: string | null;
  actor_id?: string | null;
  action: string;
  metadata_json?: Record<string, unknown>;
  metadata?: Record<string, unknown>;
  created_at: string;
}

export default function EvidenceReportsPage() {
  const { can, loading: permLoading } = usePermissions();
  const canExport = can('evidence:export');
  const canReadAudit = can('audit:read');

  const [format, setFormat] = useState<'pdf' | 'markdown'>('pdf');
  const [windowRange, setWindowRange] = useState<'7d' | '30d' | '90d'>('30d');
  const [serviceId, setServiceId] = useState<string>('');
  const [services, setServices] = useState<ServiceOption[]>([]);
  const [recentExports, setRecentExports] = useState<ExportAuditRow[]>([]);

  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastSha256, setLastSha256] = useState<string | null>(null);
  const [lastFilename, setLastFilename] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const loadContext = useCallback(async () => {
    const svcRes = await apiFetch('/api/v1/services').catch(() => null);
    if (svcRes?.ok) {
      const d = await svcRes.json();
      setServices(Array.isArray(d.items) ? d.items : []);
    }
    if (canReadAudit) {
      const audRes = await apiFetch('/api/v1/audit-logs?limit=100').catch(() => null);
      if (audRes?.ok) {
        const d = await audRes.json();
        const rows: ExportAuditRow[] = Array.isArray(d.items) ? d.items : [];
        setRecentExports(rows.filter((r) => r.action === 'evidence_exported'));
      }
    }
  }, [canReadAudit]);

  useEffect(() => {
    if (permLoading || !canExport) return;
    let active = true;
    void apiFetch('/api/v1/services')
      .then(async (svcRes) => {
        if (!active || !svcRes.ok) return;
        const d = await svcRes.json();
        if (active) setServices(Array.isArray(d.items) ? d.items : []);
      })
      .catch(() => null);
    if (canReadAudit) {
      void apiFetch('/api/v1/audit-logs?limit=100')
        .then(async (audRes) => {
          if (!active || !audRes.ok) return;
          const d = await audRes.json();
          const rows: ExportAuditRow[] = Array.isArray(d.items) ? d.items : [];
          if (active) setRecentExports(rows.filter((r) => r.action === 'evidence_exported'));
        })
        .catch(() => null);
    }
    return () => {
      active = false;
    };
  }, [permLoading, canExport, canReadAudit]);

  if (permLoading) {
    return <PageContainer><div className='p-6 text-sm text-muted-foreground'>Loading permissions...</div></PageContainer>;
  }
  if (!canExport) {
    return <AccessRestricted requiredPermission='evidence:export' />;
  }

  async function handleExport(e: React.FormEvent) {
    e.preventDefault();
    setExporting(true);
    setError(null);
    setCopied(false);

    const res = await apiFetch('/api/v1/evidence/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        format,
        window: windowRange,
        service_id: serviceId || null
      })
    }).catch(() => null);

    if (!res || !res.ok) {
      const body = res ? await res.json().catch(() => ({})) : {};
      setError(body.detail || 'Failed to generate evidence package.');
      setExporting(false);
      return;
    }

    const sha = res.headers.get('x-evidence-sha256');
    const disp = res.headers.get('content-disposition') || '';
    const fnMatch = disp.match(/filename="?([^";]+)"?/i);
    const filename = fnMatch ? fnMatch[1] : `devsecops-evidence-${windowRange}.${format === 'pdf' ? 'pdf' : 'md'}`;

    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);

    setLastSha256(sha);
    setLastFilename(filename);
    setExporting(false);
    void loadContext();
  }

  async function copySha() {
    if (!lastSha256) return;
    await navigator.clipboard.writeText(lastSha256).catch(() => null);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <PageContainer>
      <div className='flex flex-1 flex-col space-y-6'>
        <div>
          <h1 className='text-2xl font-bold tracking-tight'>Audit Evidence Reports</h1>
          <p className='text-sm text-muted-foreground'>
            Generate SHA-256 verified Markdown or PDF compliance packages for auditors and leadership.
          </p>
        </div>

        <div className='grid gap-6 lg:grid-cols-12'>
          <Card className='lg:col-span-7'>
            <CardHeader>
              <CardTitle>Generate Evidence Package</CardTitle>
              <CardDescription>
                Select output format, reporting window, and optional service scope.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleExport} className='space-y-4'>
                <div className='grid gap-4 sm:grid-cols-3'>
                  <div className='space-y-1.5'>
                    <Label htmlFor='ev-format'>Format</Label>
                    <select
                      id='ev-format'
                      value={format}
                      onChange={(e) => setFormat(e.target.value as 'pdf' | 'markdown')}
                      className='flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm'
                    >
                      <option value='pdf'>PDF Report (.pdf)</option>
                      <option value='markdown'>Markdown (.md)</option>
                    </select>
                  </div>
                  <div className='space-y-1.5'>
                    <Label htmlFor='ev-window'>Window</Label>
                    <select
                      id='ev-window'
                      value={windowRange}
                      onChange={(e) => setWindowRange(e.target.value as '7d' | '30d' | '90d')}
                      className='flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm'
                    >
                      <option value='7d'>Last 7 days</option>
                      <option value='30d'>Last 30 days</option>
                      <option value='90d'>Last 90 days</option>
                    </select>
                  </div>
                  <div className='space-y-1.5'>
                    <Label htmlFor='ev-service'>Service Scope</Label>
                    <select
                      id='ev-service'
                      value={serviceId}
                      onChange={(e) => setServiceId(e.target.value)}
                      className='flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm'
                    >
                      <option value=''>All Services</option>
                      {services.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {error && (
                  <div className='rounded-md border border-destructive/40 bg-destructive/10 px-3.5 py-2 text-xs text-destructive'>
                    {error}
                  </div>
                )}

                <Button type='submit' disabled={exporting} className='w-full sm:w-auto'>
                  <IconDownload className='mr-2 h-4 w-4' />
                  {exporting ? 'Generating Package...' : `Download ${format.toUpperCase()} Evidence`}
                </Button>

                {lastSha256 && (
                  <div className='rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-xs'>
                    <div className='flex items-center justify-between gap-2'>
                      <span className='font-medium text-emerald-400'>
                        Export complete: {lastFilename}
                      </span>
                      <Button type='button' variant='outline' size='sm' onClick={() => void copySha()}>
                        {copied ? <IconCheck className='mr-1 h-3.5 w-3.5' /> : <IconCopy className='mr-1 h-3.5 w-3.5' />}
                        {copied ? 'Copied' : 'Copy SHA-256'}
                      </Button>
                    </div>
                    <div className='mt-2 break-all font-mono text-[11px] text-muted-foreground'>
                      X-Evidence-SHA256: <span className='text-foreground'>{lastSha256}</span>
                    </div>
                  </div>
                )}
              </form>
            </CardContent>
          </Card>

          <Card className='lg:col-span-5'>
            <CardHeader>
              <CardTitle className='flex items-center gap-2 text-base'>
                <IconShieldCheck className='h-4 w-4 text-emerald-400' />
                Included in Every Package
              </CardTitle>
            </CardHeader>
            <CardContent className='space-y-2.5 text-xs text-muted-foreground'>
              <div className='rounded-md border bg-muted/30 p-2.5'>
                <span className='font-medium text-foreground'>1. Executive Posture &amp; Remediation Speed</span>
                <p className='mt-0.5'>Open findings, KEV count, SLA overdue metrics, and Gate Pass Rate.</p>
              </div>
              <div className='rounded-md border bg-muted/30 p-2.5'>
                <span className='font-medium text-foreground'>2. OWASP / CWE Findings &amp; Risk Acceptances</span>
                <p className='mt-0.5'>Prioritized risk list with approved exceptions and expiration dates.</p>
              </div>
              <div className='rounded-md border bg-muted/30 p-2.5'>
                <span className='font-medium text-foreground'>3. Supply Chain SBOM &amp; Cosign Digests</span>
                <p className='mt-0.5'>Pinned sha256 image digests, CycloneDX/SPDX counts, and Sigstore verification.</p>
              </div>
              <div className='rounded-md border bg-muted/30 p-2.5'>
                <span className='font-medium text-foreground'>4. Immutable Audit Trail &amp; Checksum</span>
                <p className='mt-0.5'>Export event logged in audit_logs with cryptographic SHA-256 header.</p>
              </div>
            </CardContent>
          </Card>
        </div>

        <Card>
          <CardHeader>
            <CardTitle className='flex items-center gap-2 text-base'>
              <IconFileDescription className='h-4 w-4' />
              Recent Evidence Exports
            </CardTitle>
            <CardDescription>Audit log history of generated compliance packages.</CardDescription>
          </CardHeader>
          <CardContent>
            {recentExports.length === 0 ? (
              <div className='py-6 text-center text-xs text-muted-foreground'>
                No evidence exports recorded in recent audit logs yet.
              </div>
            ) : (
              <div className='divide-y text-xs'>
                {recentExports.map((row) => {
                  const meta = row.metadata_json ?? row.metadata ?? {};
                  return (
                    <div key={row.id} className='flex flex-wrap items-center justify-between gap-3 py-2.5'>
                      <div className='flex flex-wrap items-center gap-2'>
                        <Badge variant='outline' className='font-mono uppercase'>
                          {String(meta.format ?? 'report')}
                        </Badge>
                        <span className='font-medium'>{row.actor_email || row.actor_id || 'user'}</span>
                        {meta.window ? (
                          <span className='text-muted-foreground'>window: {String(meta.window)}</span>
                        ) : null}
                      </div>
                      <span className='font-mono text-[11px] text-muted-foreground tabular-nums'>
                        {row.created_at ? new Date(row.created_at).toLocaleString() : '-'}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </PageContainer>
  );
}
