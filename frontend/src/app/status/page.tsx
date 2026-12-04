import { getLocale, getServerT } from '@/lib/i18n/server';
import type { Metadata } from 'next';

export const dynamic = 'force-dynamic';

export const metadata: Metadata = {
  title: 'Service status',
  description: 'Live health of the DevSecOps Hub control plane.',
  robots: { index: false, follow: false }
};

type StatusPayload = {
  status: 'ok' | 'degraded';
  service: string;
  version: string;
  uptime_seconds: number;
  maintenance: boolean;
  components: { database: 'up' | 'down' };
  checked_at: string;
};

async function loadStatus(locale: string): Promise<StatusPayload | null> {
  const base = process.env.FASTAPI_BACKEND_URL || 'http://127.0.0.1:8000';
  try {
    const response = await fetch(`${base}/api/v1/status`, {
      cache: 'no-store',
      signal: AbortSignal.timeout(4000)
    });
    if (!response.ok) return null;
    const payload = (await response.json()) as Omit<StatusPayload, 'checked_at'>;
    return {
      ...payload,
      checked_at: new Date().toLocaleString(locale === 'id' ? 'id-ID' : 'en-US')
    };
  } catch {
    return null;
  }
}

export default async function StatusPage() {
  const [locale, t] = await Promise.all([getLocale(), getServerT()]);
  const status = await loadStatus(locale);
  const healthy = status?.status === 'ok';

  const uptime = status?.uptime_seconds ?? 0;
  const uptimeKey =
    uptime < 60 ? 'flex.status.seconds' : uptime < 3600 ? 'flex.status.minutes' : 'flex.status.hours';
  const uptimeCount =
    uptime < 60 ? Math.round(uptime) : uptime < 3600 ? Math.round(uptime / 60) : Math.round(uptime / 3600);

  return (
    <main className='bg-background text-foreground flex min-h-dvh items-center justify-center px-4 py-10'>
      <section className='border-border bg-card w-full max-w-xl rounded-2xl border p-6 shadow-sm sm:p-8'>
        <div className='flex items-start justify-between gap-4'>
          <div>
            <p className='text-muted-foreground text-xs font-medium uppercase tracking-wider'>
              DevSecOps Hub
            </p>
            <h1 className='mt-2 text-2xl font-semibold tracking-tight'>{t('flex.status.title')}</h1>
            <p className='text-muted-foreground mt-2 text-sm'>{t('flex.status.subtitle')}</p>
          </div>
          <span
            className={`inline-flex items-center gap-2 rounded-full px-3 py-1 text-sm font-medium ${
              healthy
                ? 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-400'
                : 'bg-red-500/10 text-red-700 dark:text-red-400'
            }`}
          >
            <span className={`h-2 w-2 rounded-full ${healthy ? 'bg-emerald-500' : 'bg-red-500'}`} />
            {!status
              ? t('flex.status.error')
              : healthy
                ? t('flex.status.ok')
                : t('flex.status.degraded')}
          </span>
        </div>

        {status ? (
          <>
            <dl className='mt-8 grid grid-cols-1 gap-3 sm:grid-cols-2'>
              <div className='border-border rounded-xl border p-4'>
                <dt className='text-muted-foreground text-xs uppercase tracking-wide'>
                  {t('flex.status.database')}
                </dt>
                <dd className='mt-1 text-sm font-medium'>
                  {status.components.database === 'up'
                    ? t('flex.status.databaseUp')
                    : t('flex.status.databaseDown')}
                </dd>
              </div>
              <div className='border-border rounded-xl border p-4'>
                <dt className='text-muted-foreground text-xs uppercase tracking-wide'>
                  {t('flex.status.maintenance')}
                </dt>
                <dd className='mt-1 text-sm font-medium'>
                  {status.maintenance
                    ? t('flex.status.maintenanceOn')
                    : t('flex.status.maintenanceOff')}
                </dd>
              </div>
              <div className='border-border rounded-xl border p-4'>
                <dt className='text-muted-foreground text-xs uppercase tracking-wide'>
                  {t('flex.status.uptime')}
                </dt>
                <dd className='mt-1 text-sm font-medium'>
                  {t(uptimeKey, { count: uptimeCount })}
                </dd>
              </div>
              <div className='border-border rounded-xl border p-4'>
                <dt className='text-muted-foreground text-xs uppercase tracking-wide'>
                  {t('flex.status.version')}
                </dt>
                <dd className='mt-1 text-sm font-medium'>{status.version}</dd>
              </div>
            </dl>
            <p className='text-muted-foreground mt-6 text-xs'>
              {t('flex.status.updated')} {status.checked_at}
            </p>
          </>
        ) : (
          <p className='text-muted-foreground mt-8 text-sm'>{t('flex.status.error')}</p>
        )}
      </section>
    </main>
  );
}
