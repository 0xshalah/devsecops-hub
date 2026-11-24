'use client';

import { useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { type AuthActionResult, signUpAction } from '@/app/actions/auth';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

const ALLOW_SELF_SIGNUP = process.env.NEXT_PUBLIC_ALLOW_SELF_SIGNUP === 'true';

export default function RegisterPage() {
  const router = useRouter();
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pendingVerification, setPendingVerification] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);

    const result = await signUpAction({
      name: fullName.trim(),
      email: email.trim(),
      password
    }).catch((): AuthActionResult => ({
      ok: false,
      error: 'Unable to reach InsForge authentication service.'
    }));

    if (!result.ok) {
      setError(result.error ?? 'Registration failed.');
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
    <main className='bg-background flex min-h-screen items-center justify-center p-4'>
      <Card className='w-full max-w-md'>
        <CardHeader>
          <CardTitle>Create Account</CardTitle>
          <CardDescription>Self-registration availability is controlled by workspace policy.</CardDescription>
        </CardHeader>
        <CardContent className='space-y-4'>
          {!ALLOW_SELF_SIGNUP ? (
            <div className='space-y-3 text-sm'>
              <p className='text-muted-foreground'>
                This DevSecOps Hub instance is currently <strong>invite-only</strong>. Ask your workspace Owner to invite you or sign in with an existing account.
              </p>
              <Button className='w-full' render={<Link href='/login' />}>
                Back to Sign In
              </Button>
            </div>
          ) : pendingVerification ? (
            <div className='space-y-3 text-sm'>
              <p className='text-muted-foreground'>
                Account created. Check your inbox to verify your email address before signing in.
              </p>
              <Button className='w-full' render={<Link href='/login' />}>
                Go to Sign In
              </Button>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className='space-y-4'>
              <div className='space-y-1.5'>
                <Label htmlFor='reg-name'>Full Name</Label>
                <Input id='reg-name' required value={fullName} onChange={(e) => setFullName(e.target.value)} />
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='reg-email'>Email</Label>
                <Input id='reg-email' type='email' required value={email} onChange={(e) => setEmail(e.target.value)} />
              </div>
              <div className='space-y-1.5'>
                <Label htmlFor='reg-pw'>Password (min. 12 characters)</Label>
                <Input id='reg-pw' type='password' required minLength={12} value={password} onChange={(e) => setPassword(e.target.value)} />
              </div>
              {error && <p className='text-destructive text-xs'>{error}</p>}
              <Button type='submit' className='w-full' disabled={submitting}>
                {submitting ? 'Creating Account...' : 'Create Account'}
              </Button>
            </form>
          )}
        </CardContent>
      </Card>
    </main>
  );
}
