'use client';

import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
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
import { useI18n } from '@/components/i18n/locale-provider';
import { logoutClient } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';
import { useRouter } from 'next/navigation';

export function UserNav() {
  const { t } = useI18n();
  const { me } = usePermissions();
  const router = useRouter();

  if (!me?.user) {
    return null;
  }

  const initials = (me.user.full_name || me.user.email || 'U')
    .split(' ')
    .map((p) => p[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={<Button variant='ghost' className='relative h-8 w-8 rounded-full' />}
      >
        <Avatar className='h-8 w-8 rounded-full'>
          {me.user.avatar_url && <AvatarImage src={me.user.avatar_url} alt={me.user.full_name} />}
          <AvatarFallback className='text-xs'>{initials}</AvatarFallback>
        </Avatar>
      </DropdownMenuTrigger>
      <DropdownMenuContent className='w-56' align='end' sideOffset={10}>
        <DropdownMenuGroup>
          <DropdownMenuLabel className='font-normal'>
            <div className='flex flex-col space-y-1'>
              <p className='text-sm leading-none font-medium'>{me.user.full_name}</p>
              <p className='text-muted-foreground text-xs leading-none'>{me.user.email}</p>
            </div>
          </DropdownMenuLabel>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuItem onClick={() => router.push('/dashboard/profile')}>
            {t('navUser.profileSecurity')}
          </DropdownMenuItem>
          <DropdownMenuItem onClick={() => router.push('/dashboard/workspaces')}>
            {t('nav.workspaces')}
          </DropdownMenuItem>
          <DropdownMenuItem onClick={() => router.push('/dashboard/settings')}>
            {t('nav.settings')}
          </DropdownMenuItem>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuItem
            className='text-destructive focus:text-destructive'
            onClick={() => logoutClient()}
          >
            {t('navUser.logout')}
          </DropdownMenuItem>
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
