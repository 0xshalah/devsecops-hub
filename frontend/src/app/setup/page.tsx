'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { API_BASE } from '@/lib/auth-client';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

export default function SetupPage() {
  const router = useRouter();
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [workspaceName, setWorkspaceName] = useState('Primary SecOps');
  const [mode, setMode] = useState<'personal' | 'team'>('personal');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (password.length < 12) {
      setError('Password must be at least 12 characters.');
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
      setError('Unable to reach backend API.');
      setSubmitting(false);
      return;
    }
    if (!res.ok) {
      const body = await res.json().catch(() => ({ detail: 'Setup failed' }));
      setError(body.detail ?? 'Setup failed');
      setSubmitting(false);
      return;
    }
    router.replace('/dashboard/overview');
  }

  return (
    <main className='bg-background flex min-h-screen items-center justify-center p-4'>
      <Card className='w-full max-w-md'>
        <CardHeader>
          <CardTitle>Initialize DevSecOps Hub</CardTitle>
          <CardDescription>Create the first Owner account and default workspace.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className='space-y-4'>
            <div className='space-y-1.5'>
              <Label htmlFor='setup-name'>Full Name</Label>
              <Input id='setup-name' required value={fullName} onChange={(e) => setFullName(e.target.value)} />
            </div>
            <div className='space-y-1.5'>
              <Label htmlFor='setup-email'>Email</Label>
              <Input id='setup-email' type='email' required value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div className='space-y-1.5'>
              <Label htmlFor='setup-pw'>Password (min. 12 characters)</Label>
              <Input id='setup-pw' type='password' required minLength={12} value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            <div className='space-y-1.5'>
              <Label htmlFor='setup-ws'>Workspace Name</Label>
              <Input id='setup-ws' required value={workspaceName} onChange={(e) => setWorkspaceName(e.target.value)} />
            </div>
            <div className='space-y-1.5'>
              <Label>Mode</Label>
              <div className='flex gap-2'>
                <Button type='button' size='sm' variant={mode === 'personal' ? 'default' : 'outline'} onClick={() => setMode('personal')}>Personal</Button>
                <Button type='button' size='sm' variant={mode === 'team' ? 'default' : 'outline'} onClick={() => setMode('team')}>Team</Button>
              </div>
            </div>
            {error && <p className='text-destructive text-xs'>{error}</p>}
            <Button type='submit' className='w-full' disabled={submitting}>
              {submitting ? 'Creating Owner Account...' : 'Complete Initial Setup'}
            </Button>
          </form>
        </CardContent>
      </Card>
    </main>
  );
}
