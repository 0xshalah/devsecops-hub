'use client';

import Link from 'next/link';
import { IconBook, IconHelpCircle, IconSparkles, IconTerminal2 } from '@tabler/icons-react';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger
} from '@/components/ui/dropdown-menu';
import { LocaleToggle } from '@/components/i18n/locale-toggle';
import { useI18n } from '@/components/i18n/locale-provider';
import { useGuidedTour } from '@/components/onboarding/tour-context';
import { Breadcrumbs } from '../breadcrumbs';
import SearchInput from '../search-input';
import { ThemeModeToggle } from '../themes/theme-mode-toggle';
import { Separator } from '../ui/separator';
import { ConnectionStatusChip } from '../realtime/connection-status-chip';
import { NotificationBell } from './notification-bell';
import { SidebarToggle } from './sidebar-toggle';

export default function Header() {
  const { t } = useI18n();
  const { startTour } = useGuidedTour();

  return (
    <header className='flex h-14 shrink-0 items-center gap-3 border-b px-3 md:px-4'>
      <div className='flex min-w-0 flex-1 items-center'>
        <SidebarToggle />
        <Separator
          orientation='vertical'
          className='mr-3 ml-1.5 data-vertical:h-4 data-vertical:self-center'
        />
        <Breadcrumbs />
      </div>

      <div className='flex shrink-0 items-center gap-1'>
        <ConnectionStatusChip />
        <SearchInput />
        <LocaleToggle />
        <DropdownMenu>
          <DropdownMenuTrigger
            render={
              <Button
                variant='ghost'
                size='icon'
                aria-label={t('header.help')}
                className='text-muted-foreground hover:text-foreground'
              />
            }
          >
            <IconHelpCircle className='h-4 w-4' />
          </DropdownMenuTrigger>
          <DropdownMenuContent align='end' className='w-56' sideOffset={8}>
            <DropdownMenuGroup>
              <DropdownMenuLabel>{t('header.helpOnboarding')}</DropdownMenuLabel>
              <DropdownMenuItem onClick={startTour} className='gap-2'>
                <IconSparkles className='h-4 w-4 text-amber-500' />
                <span>{t('header.startTour')}</span>
              </DropdownMenuItem>
            </DropdownMenuGroup>
            <DropdownMenuSeparator />
            <DropdownMenuGroup>
              <DropdownMenuItem
                render={<Link href='/docs' aria-label={t('common.documentation')} />}
                className='gap-2'
              >
                <IconBook className='h-4 w-4' />
                <span>{t('common.documentation')}</span>
              </DropdownMenuItem>
              <DropdownMenuItem
                render={
                  <Link
                    href='/skill.md'
                    target='_blank'
                    rel='noopener noreferrer'
                    aria-label={t('header.agentPlaybook')}
                  />
                }
                className='gap-2'
              >
                <IconTerminal2 className='h-4 w-4' />
                <span>{t('header.agentPlaybook')}</span>
              </DropdownMenuItem>
            </DropdownMenuGroup>
          </DropdownMenuContent>
        </DropdownMenu>
        <ThemeModeToggle />
        <NotificationBell />
      </div>
    </header>
  );
}
