'use client';

import { Button } from '@/components/ui/button';
import { useI18n } from '@/components/i18n/locale-provider';
import { Icons } from '@/components/icons';

export default function CtaGithub() {
  const { t } = useI18n();
  return (
    <Button
      variant='ghost'
      size='icon'
      className='group hidden sm:flex'
      nativeButton={false}
      aria-label={t('shell.viewOnGithub')}
      render={
        <a
          aria-label={t('shell.viewOnGithub')}
          href='https://github.com/Kiranism/next-shadcn-dashboard-starter'
          rel='noopener noreferrer'
          target='_blank'
          className='text-muted-foreground hover:text-foreground transition-colors duration-300'
        />
      }
    >
      <Icons.github className='transition-transform duration-300 group-hover:animate-bounce' />
    </Button>
  );
}
