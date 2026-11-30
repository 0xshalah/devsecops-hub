'use client';

import { useState } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { IconBrandGithub, IconKey } from '@tabler/icons-react';
import { signInAction } from '@/app/actions/auth';
import { LocaleToggle } from '@/components/i18n/locale-toggle';
import { useI18n } from '@/components/i18n/locale-provider';
import { AuthShell } from '@/components/landing/auth-shell';
import { SpecularButton } from '@/components/landing/glass-primitives';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { sanitizeNextPath } from '@/lib/auth-client';
import type { DictKey } from '@/lib/i18n/config';

const ENABLE_GITHUB_SSO = process.env.NEXT_PUBLIC_ENABLE_GITHUB_SSO === 'true';
const OIDC_PROVIDER_ID = (process.env.NEXT_PUBLIC_OIDC_PROVIDER_ID ?? '').trim();

const OAUTH_ERROR_KEYS: Record<string, DictKey> = {
  oauth_failed: 'auth.login.error.oauthFailed',
  oauth_state_invalid: 'auth.login.error.oauthStateInvalid',
  invite_required: 'auth.login.error.inviteRequired',
  sso_disabled: 'auth.login.error.ssoDisabled'
};

export function LoginView() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { t } = useI18n();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const safeNext = sanitizeNextPath(searchParams.get('next'), '/dashboard/overview');
  const queryErrorCode = searchParams.get('error') ?? '';
  const queryError = queryErrorCode
    ? t(OAUTH_ERROR_KEYS[queryErrorCode] ?? 'auth.login.error.oauthFailed')
    : null;
  const activeError = error ?? queryError;

  async function handleSubmit(e: React.SyntheticEvent<HTMLFormElement>) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);

    const result = await signInAction({ email: email.trim(), password }).catch(
      () => ({
        ok: false,
        error: t('auth.login.error.unreachable')
      })
    );

    if (!result.ok) {
      setError(result.error ?? t('auth.login.error.invalidCredentials'));
      setSubmitting(false);
      return;
    }

    router.replace(safeNext);
    router.refresh();
  }

  const hasAnySso = ENABLE_GITHUB_SSO || Boolean(OIDC_PROVIDER_ID);

  return (
    <AuthShell
      eyebrow={t('auth.login.eyebrow')}
      title={t('auth.login.title')}
      description={t('auth.login.description')}
      tone={activeError ? 'rose' : 'neutral'}
      headerActions={<LocaleToggle variant='landing' className='h-9' />}
      footer={
        <div className='space-y-3'>
          {hasAnySso ? (
            <div className='space-y-2.5'>
              {ENABLE_GITHUB_SSO && (
                <a
                  href={`/api/auth/oauth?provider=github&next=${encodeURIComponent(safeNext)}`}
                  className='flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl border border-white/[0.12] bg-white/[0.04] px-4 text-xs font-medium text-zinc-100 transition-colors hover:border-amber-300/45 hover:bg-white/[0.08] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                >
                  <IconBrandGithub className='h-4 w-4 text-zinc-200' />
                  <span>{t('auth.login.sso.github')}</span>
                </a>
              )}
              {OIDC_PROVIDER_ID && (
                <a
                  href={`/api/auth/oauth?provider=${encodeURIComponent(OIDC_PROVIDER_ID)}&next=${encodeURIComponent(safeNext)}`}
                  className='flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl border border-white/[0.12] bg-white/[0.04] px-4 text-xs font-medium text-zinc-100 transition-colors hover:border-amber-300/45 hover:bg-white/[0.08] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
                >
                  <IconKey className='h-4 w-4 text-amber-200' />
                  <span>{t('auth.login.sso.oidc')}</span>
                </a>
              )}
            </div>
          ) : (
            <div className='rounded-xl border border-white/[0.07] bg-white/[0.02] px-3.5 py-2.5 text-center font-[family-name:var(--font-jetbrains-mono)] text-[10px] text-zinc-400'>
              {t('auth.login.sso.hint')}
            </div>
          )}
          <p className='text-center text-xs text-zinc-400'>
            {t('auth.login.needAccount')}{' '}
            <Link
              href='/register'
              className='rounded text-amber-200 underline decoration-amber-300/40 underline-offset-4 transition-colors hover:text-amber-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
            >
              {t('auth.login.checkStatus')}
            </Link>
          </p>
        </div>
      }
    >
      <form onSubmit={handleSubmit} className='space-y-4'>
        <div className='space-y-1.5'>
          <Label
            htmlFor='login-email'
            className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-wider text-zinc-300 uppercase'
          >
            {t('auth.login.emailLabel')}
          </Label>
          <Input
            id='login-email'
            type='email'
            autoComplete='email'
            placeholder={t('auth.login.emailPlaceholder')}
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className='min-h-[44px] border-white/[0.12] bg-black/45 text-zinc-100 placeholder:text-zinc-500 focus-visible:border-amber-300/60 focus-visible:ring-amber-300/40'
          />
        </div>
        <div className='space-y-1.5'>
          <Label
            htmlFor='login-pw'
            className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-wider text-zinc-300 uppercase'
          >
            {t('auth.login.passwordLabel')}
          </Label>
          <Input
            id='login-pw'
            type='password'
            autoComplete='current-password'
            placeholder={t('auth.login.passwordPlaceholder')}
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className='min-h-[44px] border-white/[0.12] bg-black/45 text-zinc-100 placeholder:text-zinc-500 focus-visible:border-amber-300/60 focus-visible:ring-amber-300/40'
          />
        </div>
        {activeError && (
          <div
            role='alert'
            className='rounded-xl border border-rose-500/35 bg-rose-500/[0.08] px-3.5 py-2.5 text-xs text-rose-200'
          >
            {activeError}
          </div>
        )}
        <div className='pt-1'>
          <SpecularButton
            asButton
            type='submit'
            disabled={submitting}
            className='w-full text-sm'
          >
            {submitting ? t('auth.login.submitting') : t('auth.login.submit')}
          </SpecularButton>
        </div>
      </form>
    </AuthShell>
  );
}
