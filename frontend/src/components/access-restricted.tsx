'use client';

import Link from 'next/link';
import { IconArrowLeft, IconShieldLock } from '@tabler/icons-react';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';

export function AccessRestricted({
  title = 'Access Restricted',
  description = 'Your current workspace role does not include the permission required to view this page.',
  requiredPermission
}: {
  title?: string;
  description?: string;
  requiredPermission?: string;
}) {
  return (
    <div className='flex flex-1 items-center justify-center p-6'>
      <Card className='w-full max-w-md border-amber-500/25'>
        <CardHeader>
          <div className='mb-2 flex h-10 w-10 items-center justify-center rounded-lg border border-amber-500/30 bg-amber-500/10 text-amber-400'>
            <IconShieldLock className='h-5 w-5' />
          </div>
          <CardTitle>{title}</CardTitle>
          <CardDescription>{description}</CardDescription>
        </CardHeader>
        <CardContent className='space-y-4'>
          {requiredPermission && (
            <div className='rounded-md border bg-muted/40 px-3 py-2 font-mono text-xs text-muted-foreground'>
              Required permission: <span className='text-foreground'>{requiredPermission}</span>
            </div>
          )}
          <Button className='w-full' render={<Link href='/dashboard/overview' aria-label='Return to Overview' />}>
            <IconArrowLeft className='mr-2 h-4 w-4' />
            Return to Overview
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}
