'use client';

import Link from 'next/link';
import { IconArrowLeft, IconShieldLock } from '@tabler/icons-react';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { useOptionalI18n } from '@/components/i18n/locale-provider';

export function AccessRestricted({
  title,
  description,
  requiredPermission
}: {
  title?: string;
  description?: string;
  requiredPermission?: string;
}) {
  const { t } = useOptionalI18n();
  const heading = title ?? t('gate.title');
  const body = description ?? t('gate.description');
  return (
    <div className='flex flex-1 items-center justify-center p-6'>
      <Card className='w-full max-w-md border-amber-500/25'>
        <CardHeader>
          <div className='mb-2 flex h-10 w-10 items-center justify-center rounded-lg border border-amber-500/30 bg-amber-500/10 text-amber-400'>
            <IconShieldLock className='h-5 w-5' />
          </div>
          <CardTitle>{heading}</CardTitle>
          <CardDescription>{body}</CardDescription>
        </CardHeader>
        <CardContent className='space-y-4'>
          {requiredPermission && (
            <div className='rounded-md border bg-muted/40 px-3 py-2 font-mono text-xs text-muted-foreground'>
              {t('gate.requiredPermission')}: <span className='text-foreground'>{requiredPermission}</span>
            </div>
          )}
          <Button className='w-full' render={<Link href='/dashboard/overview' aria-label={t('gate.back')} />}>
            <IconArrowLeft className='mr-2 h-4 w-4' />
            {t('gate.back')}
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}
