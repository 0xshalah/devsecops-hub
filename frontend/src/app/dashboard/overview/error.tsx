'use client';

import { useOptionalI18n } from '@/components/i18n/locale-provider';
import { Icons } from '@/components/icons';
import { Button } from '@/components/ui/button';
import { StatsErrorAlert } from '@/features/overview/components/stats-error';
import { useRouter } from 'next/navigation';
import { useEffect, useTransition } from 'react';
import * as Sentry from '@sentry/nextjs';

export default function OverviewError({ error, reset }: { error: Error; reset: () => void }) {
  const router = useRouter();
  const { t } = useOptionalI18n();
  const [isPending, startTransition] = useTransition();

  useEffect(() => {
    Sentry.captureException(error);
  }, [error]);

  // Defer the refresh until the next render phase so React settles pending states first
  const retry = () => {
    startTransition(() => {
      router.refresh();
      reset();
    });
  };

  return (
    <StatsErrorAlert
      message={t('pagesA.overview.error.message', { message: error.message })}
      action={
        <>
          <Button variant='outline' size='sm' onClick={retry} disabled={isPending}>
            {isPending ? (
              <>
                <Icons.spinner className='mr-2 h-4 w-4 animate-spin' aria-hidden='true' />
                {t('pagesA.overview.error.retrying')}
              </>
            ) : (
              t('pagesA.overview.error.tryAgain')
            )}
          </Button>
          <span role='status' aria-live='polite' className='sr-only'>
            {isPending ? t('pagesA.overview.error.retryingAria') : ''}
          </span>
        </>
      }
    />
  );
}
