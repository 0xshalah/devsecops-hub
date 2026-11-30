'use client';

import { useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { type AuthActionResult, signUpAction } from '@/app/actions/auth';
import { LocaleToggle } from '@/components/i18n/locale-toggle';
import { useI18n } from '@/components/i18n/locale-provider';
import { AuthShell } from '@/components/landing/auth-shell';
import { SpecularButton } from '@/components/landing/glass-primitives';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

const ALLOW_SELF_SIGNUP = process.env.NEXT_PUBLIC_ALLOW_SELF_SIGNUP === 'true';

export function RegisterView() {
  const router = useRouter();
  const { t } = useI18n();
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pendingVerification, setPendingVerification] = useState(false);

  async function handleSubmit(e: React.SyntheticEvent<HTMLFormElement>) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);

    const result = await signUpAction({
      name: fullName.trim(),
      email: email.trim(),
      password
    }).catch((): AuthActionResult => ({
      ok: false,
      error: t('auth.register.error.unreachable')
    }));

    if (!result.ok) {
      setError(result.error ?? t('auth.register.error.failed'));
      setSubmitting(false);
      return;
    }

    if (result.requireEmailVerification) {
      setPendingVerification(true);
      setSubmitting(false);
      return;
    }

    router.replace('/dashboard/overview');
    router.refresh();
  }

  return (
    <AuthShell
      eyebrow={t('auth.register.eyebrow')}
      title={t('auth.register.title')}
      description={t('auth.register.description')}
      tone={error ? 'rose' : pendingVerification ? 'emerald' : 'neutral'}
      headerActions={<LocaleToggle variant='landing' className='h-9' />}
      footer={
        <p className='text-center text-xs text-zinc-400'>
          {t('auth.register.haveAccount')}{' '}
          <Link
            href='/login'
            className='rounded text-amber-200 underline decoration-amber-300/40 underline-offset-4 transition-colors hover:text-amber-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
          >
            {t('auth.register.signInLink')}
          </Link>
        </p>
      }
    >
      {!ALLOW_SELF_SIGNUP ? (
        <div className='space-y-5'>
          <div className='rounded-xl border border-amber-300/25 bg-amber-300/[0.06] p-4 text-xs leading-relaxed text-zinc-200'>
            {t('auth.register.inviteOnly.before')}{' '}
            <strong className='font-semibold text-amber-200'>
              {t('auth.register.inviteOnly.strong')}
            </strong>
            {t('auth.register.inviteOnly.after')}
          </div>
          <SpecularButton href='/login' className='w-full text-sm'>
            {t('auth.register.backToSignIn')}
          </SpecularButton>
        </div>
      ) : pendingVerification ? (
        <div className='space-y-5'>
          <div className='rounded-xl border border-emerald-500/30 bg-emerald-500/[0.08] p-4 text-xs leading-relaxed text-emerald-100'>
            {t('auth.register.pending')}
          </div>
          <SpecularButton href='/login' className='w-full text-sm'>
            {t('auth.register.goToSignIn')}
          </SpecularButton>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className='space-y-4'>
          <div className='space-y-1.5'>
            <Label
              htmlFor='reg-name'
              className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-wider text-zinc-300 uppercase'
            >
              {t('auth.register.nameLabel')}
            </Label>
            <Input
              id='reg-name'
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
              htmlFor='reg-email'
              className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-wider text-zinc-300 uppercase'
            >
              {t('auth.register.emailLabel')}
            </Label>
            <Input
              id='reg-email'
              type='email'
              autoComplete='email'
              placeholder={t('auth.register.emailPlaceholder')}
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className='min-h-[44px] border-white/[0.12] bg-black/45 text-zinc-100 placeholder:text-zinc-500 focus-visible:border-amber-300/60 focus-visible:ring-amber-300/40'
            />
          </div>
          <div className='space-y-1.5'>
            <Label
              htmlFor='reg-pw'
              className='font-[family-name:var(--font-jetbrains-mono)] text-[11px] tracking-wider text-zinc-300 uppercase'
            >
              {t('auth.register.passwordLabel')}
            </Label>
            <Input
              id='reg-pw'
              type='password'
              autoComplete='new-password'
              placeholder={t('auth.register.passwordPlaceholder')}
              required
              minLength={12}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className='min-h-[44px] border-white/[0.12] bg-black/45 text-zinc-100 placeholder:text-zinc-500 focus-visible:border-amber-300/60 focus-visible:ring-amber-300/40'
            />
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
              {submitting ? t('auth.register.submitting') : t('auth.register.submit')}
            </SpecularButton>
          </div>
        </form>
      )}
    </AuthShell>
  );
}
