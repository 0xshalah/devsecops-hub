'use client';

import { Suspense, useState } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { signInAction } from '@/app/actions/auth';
import { sanitizeNextPath } from '@/lib/auth-client';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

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

    const result = await signInAction({ email: email.trim(), password }).catch(() => ({
      ok: false,
      error: 'Unable to reach InsForge authentication service.'
    }));

    if (!result.ok) {
      setError(result.error ?? 'Invalid email or password.');
      setSubmitting(false);
      return;
    }

    router.replace(sanitizeNextPath(searchParams.get('next')));
    router.refresh();
  }

  return (
    <main className='bg-background flex min-h-screen items-center justify-center p-4'>
      <Card className='w-full max-w-md'>
        <CardHeader>
          <CardTitle>Sign in to DevSecOps Hub</CardTitle>
          <CardDescription>Access your RBVM posture, policy gates, and security findings.</CardDescription>
        </CardHeader>
        <CardContent className='space-y-4'>
          <form onSubmit={handleSubmit} className='space-y-4'>
            <div className='space-y-1.5'>
              <Label htmlFor='login-email'>Email</Label>
              <Input id='login-email' type='email' required value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div className='space-y-1.5'>
              <Label htmlFor='login-pw'>Password</Label>
              <Input id='login-pw' type='password' required value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            {error && <p className='text-destructive text-xs'>{error}</p>}
            <Button type='submit' className='w-full' disabled={submitting}>
              {submitting ? 'Signing in...' : 'Sign In'}
            </Button>
          </form>
          <div className='border-t pt-4'>
            <Button type='button' variant='outline' className='w-full' disabled>
              Continue with GitHub / OIDC SSO (Coming Soon)
            </Button>
          </div>
          <p className='text-muted-foreground text-center text-xs'>
            Need an account? <Link href='/register' className='underline'>Check registration status</Link>
          </p>
        </CardContent>
      </Card>
    </main>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<div className='p-6 text-sm'>Loading...</div>}>
      <LoginForm />
    </Suspense>
  );
}
