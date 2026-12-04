'use client';

import { useCallback, useEffect, useState } from 'react';
import { useI18n } from '@/components/i18n/locale-provider';
import { apiFetch } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

type Entitlements = {
  plan: string;
  limits: {
    max_services: number;
    max_findings: number;
    max_storage_bytes: number;
    retention_days: number;
  };
  usage: {
    services: number;
    findings: number;
    scan_runs: number;
    storage_bytes: number;
  };
};

type LegalHold = {
  id: string;
  resource_type: string;
  resource_id: string | null;
  reason: string;
  created_at: string | null;
  released_at: string | null;
};

const HOLD_TYPES = ['finding', 'scan_run', 'sbom', 'evidence', 'service', 'workspace'] as const;

export default function PlatformPage() {
  const { t } = useI18n();
  const { can, loading: permLoading } = usePermissions();
  const [ent, setEnt] = useState<Entitlements | null>(null);
  const [holds, setHolds] = useState<LegalHold[]>([]);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [holdType, setHoldType] = useState<(typeof HOLD_TYPES)[number]>('finding');
  const [holdId, setHoldId] = useState('');
  const [holdReason, setHoldReason] = useState('');

  const load = useCallback(async () => {
    try {
      const entRes = await apiFetch('/api/v1/platform/entitlements');
      if (entRes.ok) setEnt((await entRes.json()) as Entitlements);
      if (can('audit:read')) {
        const holdsRes = await apiFetch('/api/v1/platform/legal-holds');
        if (holdsRes.ok) setHolds(((await holdsRes.json()) as { items: LegalHold[] }).items);
      }
    } catch {
      setError(t('flex.platform.loadFailed'));
    } finally {
      setLoading(false);
    }
  }, [can, t]);

  useEffect(() => {
    if (permLoading) return;
    let active = true;
    async function loadInitial() {
      try {
        const entRes = await apiFetch('/api/v1/platform/entitlements');
        if (active && entRes.ok) setEnt((await entRes.json()) as Entitlements);
        if (active && can('audit:read')) {
          const holdsRes = await apiFetch('/api/v1/platform/legal-holds');
          if (active && holdsRes.ok) {
            setHolds(((await holdsRes.json()) as { items: LegalHold[] }).items);
          }
        }
      } catch {
        if (active) setError(t('flex.platform.loadFailed'));
      } finally {
        if (active) setLoading(false);
      }
    }
    void loadInitial();
    return () => {
      active = false;
    };
  }, [can, permLoading, t]);

  async function createHold(event: { preventDefault: () => void }) {
    event.preventDefault();
    setMessage(null);
    setError(null);
    const res = await apiFetch('/api/v1/platform/legal-holds', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        resource_type: holdType,
        resource_id: holdType === 'workspace' ? null : holdId.trim(),
        reason: holdReason.trim()
      })
    });
    if (!res.ok) {
      setError(t('flex.platform.holdFailed'));
      return;
    }
    setMessage(t('flex.platform.holdCreated'));
    setHoldId('');
    setHoldReason('');
    await load();
  }

  async function releaseHold(id: string) {
    setMessage(null);
    setError(null);
    const res = await apiFetch(`/api/v1/platform/legal-holds/${id}/release`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reason: t('flex.platform.releaseReason') })
    });
    if (!res.ok) {
      setError(t('flex.platform.releaseFailed'));
      return;
    }
    setMessage(t('flex.platform.released'));
    await load();
  }

  if (permLoading || loading) {
    return <p className='text-muted-foreground p-6 text-sm'>{t('flex.platform.loading')}</p>;
  }

  const gb = (bytes: number) => `${(bytes / 1024 ** 3).toFixed(2)} GB`;

  return (
    <div className='flex flex-col gap-6 p-4 sm:p-6'>
      <header>
        <h1 className='text-2xl font-semibold tracking-tight'>{t('flex.platform.title')}</h1>
        <p className='text-muted-foreground mt-1 text-sm'>{t('flex.platform.description')}</p>
      </header>

      {message ? <p className='text-sm text-emerald-600 dark:text-emerald-400'>{message}</p> : null}
      {error ? <p className='text-sm text-red-600 dark:text-red-400'>{error}</p> : null}

      {ent ? (
        <section className='grid gap-4 sm:grid-cols-2 xl:grid-cols-4'>
          <div className='border-border bg-card rounded-xl border p-4'>
            <p className='text-muted-foreground text-xs uppercase tracking-wide'>
              {t('flex.platform.plan')}
            </p>
            <p className='mt-2 text-xl font-semibold capitalize'>{ent.plan}</p>
          </div>
          <div className='border-border bg-card rounded-xl border p-4'>
            <p className='text-muted-foreground text-xs uppercase tracking-wide'>
              {t('flex.platform.services')}
            </p>
            <p className='mt-2 text-xl font-semibold'>
              {ent.usage.services} / {ent.limits.max_services}
            </p>
          </div>
          <div className='border-border bg-card rounded-xl border p-4'>
            <p className='text-muted-foreground text-xs uppercase tracking-wide'>
              {t('flex.platform.findings')}
            </p>
            <p className='mt-2 text-xl font-semibold'>
              {ent.usage.findings} / {ent.limits.max_findings}
            </p>
          </div>
          <div className='border-border bg-card rounded-xl border p-4'>
            <p className='text-muted-foreground text-xs uppercase tracking-wide'>
              {t('flex.platform.storage')}
            </p>
            <p className='mt-2 text-xl font-semibold'>
              {gb(ent.usage.storage_bytes)} / {gb(ent.limits.max_storage_bytes)}
            </p>
          </div>
        </section>
      ) : null}

      <section className='border-border bg-card rounded-xl border p-4 sm:p-5'>
        <div className='flex flex-wrap items-start justify-between gap-3'>
          <div>
            <h2 className='text-lg font-medium'>{t('flex.platform.holds')}</h2>
            <p className='text-muted-foreground mt-1 text-sm'>{t('flex.platform.holdsHelp')}</p>
          </div>
          <span className='bg-muted text-muted-foreground rounded-full px-3 py-1 text-xs'>
            {t('flex.platform.retention', { days: ent?.limits.retention_days ?? 0 })}
          </span>
        </div>

        {can('audit:read') ? (
          holds.length === 0 ? (
            <p className='text-muted-foreground mt-4 text-sm'>{t('flex.platform.noHolds')}</p>
          ) : (
            <div className='mt-4 overflow-x-auto'>
              <table className='w-full text-sm'>
                <thead className='text-muted-foreground text-left text-xs uppercase'>
                  <tr>
                    <th className='py-2 pe-4'>{t('flex.platform.type')}</th>
                    <th className='py-2 pe-4'>{t('flex.platform.resource')}</th>
                    <th className='py-2 pe-4'>{t('flex.platform.reason')}</th>
                    <th className='py-2 pe-4'>{t('flex.platform.created')}</th>
                    <th className='py-2'>{t('flex.platform.action')}</th>
                  </tr>
                </thead>
                <tbody>
                  {holds.map((hold) => (
                    <tr key={hold.id} className='border-border border-t'>
                      <td className='py-2 pe-4 font-medium'>{hold.resource_type}</td>
                      <td className='text-muted-foreground py-2 pe-4 font-mono text-xs'>
                        {hold.resource_id ?? t('flex.platform.wholeWorkspace')}
                      </td>
                      <td className='py-2 pe-4'>{hold.reason}</td>
                      <td className='text-muted-foreground py-2 pe-4 text-xs'>
                        {hold.created_at ? hold.created_at.slice(0, 10) : '-'}
                      </td>
                      <td className='py-2'>
                        {can('records:purge') ? (
                          <button
                            type='button'
                            onClick={() => void releaseHold(hold.id)}
                            className='border-border rounded-md border px-2 py-1 text-xs hover:bg-muted'
                          >
                            {t('flex.platform.release')}
                          </button>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        ) : null}

        {can('records:purge') ? (
          <form onSubmit={createHold} className='border-border mt-5 grid gap-3 border-t pt-4 sm:grid-cols-[10rem_1fr_1.5fr_auto]'>
            <label className='text-sm'>
              <span className='text-muted-foreground mb-1 block text-xs'>{t('flex.platform.type')}</span>
              <select
                value={holdType}
                onChange={(event) => setHoldType(event.target.value as (typeof HOLD_TYPES)[number])}
                className='border-border bg-background w-full rounded-md border px-2 py-1.5'
              >
                {HOLD_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {type}
                  </option>
                ))}
              </select>
            </label>
            <label className='text-sm'>
              <span className='text-muted-foreground mb-1 block text-xs'>{t('flex.platform.resource')}</span>
              <input
                value={holdId}
                onChange={(event) => setHoldId(event.target.value)}
                disabled={holdType === 'workspace'}
                placeholder={holdType === 'workspace' ? t('flex.platform.wholeWorkspace') : 'uuid'}
                className='border-border bg-background w-full rounded-md border px-2 py-1.5 disabled:opacity-50'
              />
            </label>
            <label className='text-sm'>
              <span className='text-muted-foreground mb-1 block text-xs'>{t('flex.platform.reason')}</span>
              <input
                value={holdReason}
                onChange={(event) => setHoldReason(event.target.value)}
                required
                minLength={3}
                maxLength={500}
                className='border-border bg-background w-full rounded-md border px-2 py-1.5'
              />
            </label>
            <button
              type='submit'
              className='bg-primary text-primary-foreground self-end rounded-md px-3 py-1.5 text-sm font-medium'
            >
              {t('flex.platform.addHold')}
            </button>
          </form>
        ) : null}
      </section>
    </div>
  );
}
