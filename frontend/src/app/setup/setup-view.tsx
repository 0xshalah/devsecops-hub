'use client';

import { useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { LocaleToggle } from '@/components/i18n/locale-toggle';
import { useI18n } from '@/components/i18n/locale-provider';
import { AuthShell } from '@/components/landing/auth-shell';
import { SpecularButton } from '@/components/landing/glass-primitives';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { API_BASE } from '@/lib/auth-client';
import type { DictKey } from '@/lib/i18n/config';
import { cn } from '@/lib/utils';

const DEPLOYMENT_MODES = ['personal', 'team'] as const;

const MODE_LABEL_KEYS: Record<(typeof DEPLOYMENT_MODES)[number], DictKey> = {
  personal: 'auth.setup.mode.personal',
  team: 'auth.setup.mode.team'
};

export function SetupView() {
  const router = useRouter();
  const { t } = useI18n();
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [workspaceName, setWorkspaceName] = useState('Primary SecOps');
  const [mode, setMode] = useState<'personal' | 'team'>('personal');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.SyntheticEvent<HTMLFormElement>) {
    e.preventDefault();
    if (password.length < 12) {
      setError(t('auth.setup.error.passwordLength'));
      return;
    }
    setSubmitting(true);
    setError(null);
    const res = await fetch(`${API_BASE}/api/v1/auth/setup`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        workspace_name: workspaceName.trim(),
        mode
      })
    }).catch(() => null);

    if (!res) {
      setError(t('auth.setup.error.unreachable'));
      setSubmitting(false);
      return;
    }
    if (!res.ok) {
      const body = await res.json().catch(() => ({ detail: t('auth.setup.error.failed') }));
      setError(body.detail ?? t('auth.setup.error.failed'));
      setSubmitting(false);
      return;
    }
    router.replace('/dashboard/overview');
  }

  return (
    <AuthShell
      eyebrow={t('auth.setup.eyebrow')}
      title={t('auth.setup.title')}
      description={t('auth.setup.description')}
      maxWidthClassName='max-w-lg'
      tone={error ? 'rose' : 'neutral'}
      headerActions={<LocaleToggle variant='landing' className='h-9' />}
      footer={
        <p className='text-center text-xs text-zinc-400'>
          {t('auth.setup.initialized')}{' '}
          <Link
            href='/login'
            className='rounded text-amber-200 underline decoration-amber-300/40 underline-offset-4 transition-colors hover:text-amber-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
          >
            {t('auth.setup.signInLink')}
          </Link>
        </p>
      }
    >
      <form onSubmit={handleSubmit} className='space-y-4'>
        <div className='space-y-1.5'>
          <Label
            htmlFor='setup-name'
            className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-wider text-zinc-300 uppercase'
          >
            {t('auth.setup.nameLabel')}
          </Label>
          <Input
            id='setup-name'
            autoComplete='name'
            placeholder='Alex Rivera'
            required
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className='min-h-[44px] border-white/[0.12] bg-black/45 text-zinc-100 placeholder:text-zinc-500 focus-visible:border-amber-300/60 focus-visible:ring-amber-300/40'
          />
        </div>

        <div className='space-y-1.5'>
          <Label
            htmlFor='setup-email'
            className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-wider text-zinc-300 uppercase'
          >
            {t('auth.setup.emailLabel')}
          </Label>
          <Input
            id='setup-email'
            type='email'
            autoComplete='email'
            placeholder={t('auth.setup.emailPlaceholder')}
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className='min-h-[44px] border-white/[0.12] bg-black/45 text-zinc-100 placeholder:text-zinc-500 focus-visible:border-amber-300/60 focus-visible:ring-amber-300/40'
          />
        </div>

        <div className='space-y-1.5'>
          <Label
            htmlFor='setup-pw'
            className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-wider text-zinc-300 uppercase'
          >
            {t('auth.setup.passwordLabel')}
          </Label>
          <Input
            id='setup-pw'
            type='password'
            autoComplete='new-password'
            placeholder={t('auth.setup.passwordPlaceholder')}
            required
            minLength={12}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className='min-h-[44px] border-white/[0.12] bg-black/45 text-zinc-100 placeholder:text-zinc-500 focus-visible:border-amber-300/60 focus-visible:ring-amber-300/40'
          />
        </div>

        <div className='space-y-1.5'>
          <Label
            htmlFor='setup-ws'
            className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-wider text-zinc-300 uppercase'
          >
            {t('auth.setup.workspaceLabel')}
          </Label>
          <Input
            id='setup-ws'
            required
            value={workspaceName}
            onChange={(e) => setWorkspaceName(e.target.value)}
            className='min-h-[44px] border-white/[0.12] bg-black/45 text-zinc-100 placeholder:text-zinc-500 focus-visible:border-amber-300/60 focus-visible:ring-amber-300/40'
          />
        </div>

        <div className='space-y-1.5'>
          <span className='block font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-wider text-zinc-300 uppercase'>
            {t('auth.setup.modeLabel')}
          </span>
          <div className='grid grid-cols-2 gap-2'>
            {DEPLOYMENT_MODES.map((m) => (
              <button
                key={m}
                type='button'
                aria-pressed={mode === m}
                onClick={() => setMode(m)}
                className={cn(
                  'min-h-[44px] cursor-pointer rounded-xl border px-4 text-xs font-medium capitalize transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80',
                  mode === m
                    ? 'border-amber-300/45 bg-amber-300/[0.14] text-amber-100'
                    : 'border-white/[0.1] bg-black/35 text-zinc-300 hover:border-white/[0.2]'
                )}
              >
                {t(MODE_LABEL_KEYS[m])}
              </button>
            ))}
          </div>
        </div>

        {error && (
          <div
            role='alert'
            className='rounded-xl border border-rose-500/35 bg-rose-500/[0.08] px-3.5 py-2.5 text-xs text-rose-200'
          >
            {error}
          </div>
        )}

        <div className='pt-1'>
          <SpecularButton
            asButton
            type='submit'
            disabled={submitting}
            className='w-full text-sm'
          >
            {submitting ? t('auth.setup.submitting') : t('auth.setup.submit')}
          </SpecularButton>
        </div>
      </form>
    </AuthShell>
  );
}
