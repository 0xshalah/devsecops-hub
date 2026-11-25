'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { apiFetch, invalidateApiCache } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';

const TIMEZONES = [
  'UTC',
  'Asia/Jakarta',
  'Asia/Singapore',
  'America/New_York',
  'Europe/London'
];

function slugifyPreview(raw: string): string {
  return raw
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 48);
}

export function CreateWorkspaceDialog({
  open,
  onOpenChange,
  onCreated
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCreated?: () => void;
}) {
  const router = useRouter();
  const { refreshPermissions } = usePermissions();
  const [name, setName] = useState('');
  const [customSlug, setCustomSlug] = useState('');
  const [timezone, setTimezone] = useState('Asia/Jakarta');
  const [submitting, setSubmitting] = useState(false);

  const effectiveSlug = slugifyPreview(customSlug || name) || 'my-workspace';

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const cleanName = name.trim();
    if (cleanName.length < 2) {
      toast.error('Workspace name must be at least 2 characters.');
      return;
    }
    setSubmitting(true);
    const res = await apiFetch('/api/v1/workspaces', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: cleanName,
        slug: effectiveSlug,
        timezone,
        mode: 'team',
        switch_active: true
      })
    }).catch(() => null);
    setSubmitting(false);

    if (!res?.ok) {
      const err = res ? await res.json().catch(() => ({})) : {};
      toast.error(err.detail || 'Could not create workspace');
      return;
    }

    const created = (await res.json()) as { id: string; name: string };
    invalidateApiCache();
    await refreshPermissions();
    setName('');
    setCustomSlug('');
    onOpenChange(false);
    onCreated?.();
    toast.success(`Switched to ${created.name}`);
    router.refresh();
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className='sm:max-w-md'>
        <DialogHeader>
          <DialogTitle>Create Workspace</DialogTitle>
          <DialogDescription>
            Set up an isolated workspace with its own services, release policies, and team permissions.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={(e) => void handleSubmit(e)} className='space-y-4'>
          <div className='space-y-1.5'>
            <Label htmlFor='new-ws-name'>Workspace Name</Label>
            <Input
              id='new-ws-name'
              placeholder='e.g. Payments Platform'
              value={name}
              onChange={(e) => setName(e.target.value)}
              minLength={2}
              maxLength={80}
              required
            />
          </div>
          <div className='space-y-1.5'>
            <Label htmlFor='new-ws-slug'>Workspace Identifier (Slug)</Label>
            <Input
              id='new-ws-slug'
              placeholder={effectiveSlug}
              value={customSlug}
              onChange={(e) => setCustomSlug(e.target.value)}
              maxLength={64}
              className='font-mono text-xs'
            />
            <p className='text-muted-foreground font-mono text-[11px]'>
              Preview: {effectiveSlug}
            </p>
          </div>
          <div className='space-y-1.5'>
            <Label htmlFor='new-ws-tz'>Default Timezone</Label>
            <select
              id='new-ws-tz'
              value={timezone}
              onChange={(e) => setTimezone(e.target.value)}
              className='bg-background border-input h-9 w-full rounded-md border px-3 text-sm'
            >
              {TIMEZONES.map((tz) => (
                <option key={tz} value={tz}>
                  {tz}
                </option>
              ))}
            </select>
          </div>
          <DialogFooter>
            <Button type='button' variant='outline' onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type='submit' disabled={submitting}>
              {submitting ? 'Creating...' : 'Create Workspace'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
