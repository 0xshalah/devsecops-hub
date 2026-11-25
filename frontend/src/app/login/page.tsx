'use client';

import { Suspense, useState } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { signInAction } from '@/app/actions/auth';
import { AuthShell } from '@/components/landing/auth-shell';
import { SpecularButton } from '@/components/landing/glass-primitives';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { sanitizeNextPath } from '@/lib/auth-client';

function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);

    const result = await signInAction({ email: email.trim(), password }).catch(
      () => ({
        ok: false,
        error: 'Unable to reach authentication service.'
      })
    );

    if (!result.ok) {
      setError(result.error ?? 'Invalid email or password.');
      setSubmitting(false);
      return;
    }

    router.replace(sanitizeNextPath(searchParams.get('next')));
    router.refresh();
  }

  return (
    <AuthShell
      eyebrow='ACCESS CONTROL'
      title='Sign in to DevSecOps Hub'
      description='Access your RBVM posture, fail-closed policy gates, SBOM supply-chain inventory, and audit logs.'
      tone={error ? 'rose' : 'neutral'}
      footer={
        <div className='space-y-3'>
          <button
            type='button'
            disabled
            className='flex min-h-[44px] w-full cursor-not-allowed items-center justify-center rounded-xl border border-white/[0.08] bg-white/[0.02] px-4 text-xs font-medium text-zinc-500'
          >
            Continue with GitHub / OIDC SSO (Coming Soon)
          </button>
          <p className='text-center text-xs text-zinc-400'>
            Need an account?{' '}
            <Link
              href='/register'
              className='rounded text-amber-200 underline decoration-amber-300/40 underline-offset-4 transition-colors hover:text-amber-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300/80'
            >
              Check registration status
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
            Email
          </Label>
          <Input
            id='login-email'
            type='email'
            autoComplete='email'
            placeholder='secops@company.com'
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
            Password
          </Label>
          <Input
            id='login-pw'
            type='password'
            autoComplete='current-password'
            placeholder='Enter your password'
            required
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
            {submitting ? 'Signing in...' : 'Sign In'}
          </SpecularButton>
        </div>
      </form>
    </AuthShell>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className='flex min-h-screen items-center justify-center bg-[#07090D] font-mono text-xs text-zinc-400'>
          Loading authentication surface...
        </div>
      }
    >
      <LoginForm />
    </Suspense>
  );
}
