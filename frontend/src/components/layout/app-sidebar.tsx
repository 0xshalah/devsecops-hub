'use client';
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger
} from '@/components/ui/dropdown-menu';
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarMenuSub,
  SidebarMenuSubButton,
  SidebarMenuSubItem,
  SidebarRail,
  useSidebar
} from '@/components/ui/sidebar';
import { useState } from 'react';
import { toast } from 'sonner';
import { useTheme } from 'next-themes';
import { useKBar } from 'kbar';
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
import { Badge } from '@/components/ui/badge';
import { Skeleton } from '@/components/ui/skeleton';
import { navGroups } from '@/config/nav-config';
import { useFilteredNavGroups } from '@/hooks/use-nav';
import { apiFetch, AuthMeResponse, invalidateApiCache, logoutClient } from '@/lib/auth-client';
import { usePermissions } from '@/lib/permissions';
import { cn } from '@/lib/utils';
import type { NavItem } from '@/types';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { Icons } from '../icons';
import { useI18n } from '@/components/i18n/locale-provider';
import type { DictKey } from '@/lib/i18n/config';
import { OrgSwitcher } from '../org-switcher';

// Nav styling lives here so ui/sidebar.tsx stays identical to upstream.
// Active = soft pill + medium weight + primary-coloured icon; hover is a lighter pill.
const itemClass =
  'text-sidebar-foreground/80 hover:bg-sidebar-accent/60 hover:text-sidebar-foreground data-active:bg-sidebar-accent data-active:font-medium data-active:text-sidebar-accent-foreground data-active:hover:bg-sidebar-accent [&>svg]:text-sidebar-foreground/60 data-active:[&>svg:first-child]:text-sidebar-primary';
// A parent whose child is the current page gets weight + icon colour, but not the pill:
// only the actual page is highlighted, so there's one pill per screen.
const branchActiveClass =
  'font-medium text-sidebar-foreground [&>svg:first-child]:text-sidebar-primary';
const subItemClass =
  'text-sidebar-foreground/80 hover:bg-sidebar-accent/60 hover:text-sidebar-foreground data-active:bg-sidebar-accent data-active:font-medium data-active:text-sidebar-accent-foreground data-active:hover:bg-sidebar-accent';
// 4px horizontal padding on the icon rail lets 32px buttons fit the 2.375rem rail
const railPadding = 'group-data-[collapsible=icon]:px-1';

export default function AppSidebar() {
  const pathname = usePathname();
  const filteredGroups = useFilteredNavGroups(navGroups);
  const { t } = useI18n();

  return (
    <Sidebar collapsible='icon' variant='inset'>
      <SidebarHeader className={railPadding}>
        <OrgSwitcher />
      </SidebarHeader>
      <SidebarContent className='overflow-x-hidden'>
        {filteredGroups.map((group) => (
          <SidebarGroup key={group.label || 'ungrouped'} className={railPadding}>
            {group.label && (
              // The rail hides labels by pulling them up over the previous group's last item
              // (-mt-8 + opacity-0); without pointer-events-none they swallow its clicks
              <SidebarGroupLabel className='group-data-[collapsible=icon]:pointer-events-none'>
                {group.labelKey ? t(group.labelKey as DictKey) : group.label}
              </SidebarGroupLabel>
            )}
            <SidebarMenu className='gap-0.5'>
              {group.items.map((item) => (
                <NavMainItem key={item.url} item={item} pathname={pathname} />
              ))}
            </SidebarMenu>
          </SidebarGroup>
        ))}
      </SidebarContent>
      <SidebarFooter className={railPadding}>
        <NavUser />
      </SidebarFooter>
      <SidebarRail className='hover:after:bg-transparent' />
    </Sidebar>
  );
}

function isActivePath(pathname: string, url: string) {
  return pathname === url || (url !== '/' && url !== '#' && pathname.startsWith(`${url}/`));
}

function NavMainItem({ item, pathname }: { item: NavItem; pathname: string }) {
  const { state, isMobile, setOpenMobile } = useSidebar();
  const Icon = item.icon ? Icons[item.icon] : Icons.logo;
  const children = item.items ?? [];
  const { t } = useI18n();
  const label = item.titleKey ? t(item.titleKey as DictKey) : item.title;
  const closeMobile = () => setOpenMobile(false);

  const tourKey = `nav-${item.url.split('/').pop() || 'item'}`;

  if (children.length === 0) {
    const active = isActivePath(pathname, item.url);
    return (
      <SidebarMenuItem data-tour={tourKey}>
        <SidebarMenuButton
          render={
            <Link
              href={item.url}
              aria-label={label}
              aria-current={active ? 'page' : undefined}
            />
          }
          tooltip={label}
          isActive={active}
          className={itemClass}
          onClick={closeMobile}
        >
          <Icon />
          <span>{label}</span>
        </SidebarMenuButton>
      </SidebarMenuItem>
    );
  }

  const hasActiveChild = children.some((child) => isActivePath(pathname, child.url));

  // The icon rail hides sub-items, so a group opens its links in a menu to the right instead
  if (state === 'collapsed' && !isMobile) {
    return (
      <SidebarMenuItem>
        <DropdownMenu>
          <DropdownMenuTrigger
            render={
              <SidebarMenuButton
                tooltip={label}
                isActive={hasActiveChild}
                className={cn(
                  itemClass,
                  'data-popup-open:bg-sidebar-accent data-popup-open:text-sidebar-accent-foreground'
                )}
              />
            }
          >
            <Icon />
            <span>{label}</span>
          </DropdownMenuTrigger>
          {/* sideOffset 16 clears the rail's own padding so the menu doesn't touch the panel */}
          <DropdownMenuContent
            side='right'
            align='start'
            sideOffset={16}
            className='w-auto min-w-56 p-0 shadow-lg'
          >
            <DropdownMenuGroup className='border-b px-2.5 py-2'>
              <DropdownMenuLabel className='text-foreground flex items-center gap-2 p-0 text-sm'>
                <Icon className='text-muted-foreground size-4' />
                {label}
                <span className='text-muted-foreground ml-auto text-xs font-normal tabular-nums'>
                  {children.length}
                </span>
              </DropdownMenuLabel>
            </DropdownMenuGroup>
            <DropdownMenuGroup className='max-h-96 overflow-y-auto p-1'>
              {children.map((child) => {
                const ChildIcon = child.icon ? Icons[child.icon] : null;
                const active = isActivePath(pathname, child.url);
                return (
                  <DropdownMenuItem
                    key={child.url}
                    render={
                      <Link
                        href={child.url}
                        aria-label={child.titleKey ? t(child.titleKey as DictKey) : child.title}
                        aria-current={active ? 'page' : undefined}
                      />
                    }
                    className={cn(
                      '[&_svg]:text-muted-foreground',
                      active && 'bg-accent text-accent-foreground font-medium'
                    )}
                  >
                    {ChildIcon && <ChildIcon />}
                    {child.titleKey ? t(child.titleKey as DictKey) : child.title}
                  </DropdownMenuItem>
                );
              })}
            </DropdownMenuGroup>
          </DropdownMenuContent>
        </DropdownMenu>
      </SidebarMenuItem>
    );
  }

  const branchActive = hasActiveChild && !isActivePath(pathname, item.url);

  return (
    <Collapsible defaultOpen={item.isActive || hasActiveChild} render={<SidebarMenuItem data-tour={tourKey} />}>
      <CollapsibleTrigger
        render={
          <SidebarMenuButton
            tooltip={label}
            isActive={isActivePath(pathname, item.url)}
            className={cn('group/collapsible', itemClass, branchActive && branchActiveClass)}
          />
        }
      >
        {item.icon && <Icon />}
        <span>{label}</span>
        <Icons.chevronRight className='ml-auto transition-transform duration-200 group-data-panel-open/collapsible:rotate-90' />
      </CollapsibleTrigger>
      <CollapsibleContent>
        <SidebarMenuSub className='gap-0.5 py-1'>
          {children.map((child) => {
            const active = isActivePath(pathname, child.url);
            return (
              <SidebarMenuSubItem key={child.titleKey ? t(child.titleKey as DictKey) : child.title}>
                <SidebarMenuSubButton
                  render={
                    <Link
                      href={child.url}
                      aria-label={child.titleKey ? t(child.titleKey as DictKey) : child.title}
                      aria-current={active ? 'page' : undefined}
                    />
                  }
                  isActive={active}
                  className={subItemClass}
                  onClick={closeMobile}
                >
                  <span>{child.titleKey ? t(child.titleKey as DictKey) : child.title}</span>
                </SidebarMenuSubButton>
              </SidebarMenuSubItem>
            );
          })}
        </SidebarMenuSub>
      </CollapsibleContent>
    </Collapsible>
  );
}

function NavUser() {
  const router = useRouter();
  const { setTheme } = useTheme();
  const { query: kbarQuery } = useKBar();
  const { isMobile, state } = useSidebar();
  const { t } = useI18n();
  const railMenu = state === 'collapsed' && !isMobile;
  const { me: ctxMe, loading: permLoading, refreshPermissions } = usePermissions();
  const [switchedMe, setSwitchedMe] = useState<AuthMeResponse | null>(null);
  const me = switchedMe ?? ctxMe;

  async function handleSwitchWorkspace(workspaceId: string, workspaceName: string) {
    const res = await apiFetch('/api/v1/auth/switch-workspace', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ workspace_id: workspaceId })
    }).catch(() => null);
    if (res?.ok) {
      invalidateApiCache();
      setSwitchedMe(await res.json());
      await refreshPermissions();
      toast.success(t('navUser.switchedTo', { name: workspaceName }));
      router.refresh();
    }
  }

  if (permLoading || !me) {
    return (
      <SidebarMenu>
        <SidebarMenuItem>
          <SidebarMenuButton size='lg' disabled className='pointer-events-none'>
            <Skeleton className='size-8 shrink-0 rounded-lg' />
            <div className='grid flex-1 gap-1.5 text-left'>
              <Skeleton className='h-3 w-24' />
              <Skeleton className='h-2.5 w-14' />
            </div>
          </SidebarMenuButton>
        </SidebarMenuItem>
      </SidebarMenu>
    );
  }

  const initials = (me.user.full_name || me.user.email || 'U')
    .split(' ')
    .map((p) => p[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <DropdownMenu>
          <DropdownMenuTrigger
            render={
              <SidebarMenuButton
                size='lg'
                tooltip={`${me.user.full_name} (${me.role})`}
                className='data-popup-open:bg-sidebar-accent data-popup-open:text-sidebar-accent-foreground'
              />
            }
          >
            <Avatar className='size-8 rounded-lg'>
              {me.user.avatar_url && <AvatarImage src={me.user.avatar_url} alt={me.user.full_name} />}
              <AvatarFallback className='rounded-lg text-xs'>{initials}</AvatarFallback>
            </Avatar>
            <div className='grid flex-1 text-left text-xs leading-tight'>
              <span className='truncate font-medium'>{me.user.full_name}</span>
              <span className='text-muted-foreground truncate capitalize'>{me.role}</span>
            </div>
            <Icons.chevronsUpDown className='text-muted-foreground ml-auto size-4' />
          </DropdownMenuTrigger>
          <DropdownMenuContent
            className={isMobile ? 'w-(--anchor-width) min-w-60' : 'w-64'}
            side={isMobile ? 'top' : 'right'}
            align={isMobile ? 'start' : 'end'}
            sideOffset={isMobile ? 4 : railMenu ? 16 : 8}
            alignOffset={isMobile ? 0 : -8}
          >
            <DropdownMenuGroup>
              <DropdownMenuLabel className='text-foreground px-2 py-1.5 font-normal'>
                <div className='flex items-center justify-between gap-2'>
                  <div className='min-w-0'>
                    <div className='truncate text-sm font-medium'>{me.user.full_name}</div>
                    <div className='text-muted-foreground truncate text-xs'>{me.user.email}</div>
                  </div>
                  <Badge variant='secondary' className='capitalize'>{me.role}</Badge>
                </div>
              </DropdownMenuLabel>
            </DropdownMenuGroup>
            <DropdownMenuSeparator />
            <DropdownMenuGroup>
              <DropdownMenuLabel className='text-muted-foreground text-[11px]'>{t('navUser.workspace')}</DropdownMenuLabel>
              {me.workspaces.map((ws) => (
                <DropdownMenuItem key={ws.id} onClick={() => void handleSwitchWorkspace(ws.id, ws.name)}>
                  <span className='truncate'>{ws.name}</span>
                  {ws.id === me.active_workspace.id && <Badge variant='outline' className='ml-auto text-[10px]'>{t('navUser.active')}</Badge>}
                </DropdownMenuItem>
              ))}
            </DropdownMenuGroup>
            <DropdownMenuSeparator />
            <DropdownMenuGroup>
              <DropdownMenuItem onClick={() => router.push('/dashboard/profile')}>
                <Icons.account />
                {t('navUser.profileSecurity')}
              </DropdownMenuItem>
              <DropdownMenuItem onClick={() => router.push('/dashboard/profile?tab=sessions')}>
                <Icons.laptop />
                {t('navUser.activeSessions')}
              </DropdownMenuItem>
              <DropdownMenuItem onClick={() => kbarQuery.toggle()}>
                <Icons.code />
                {t('navUser.commandPalette')}
              </DropdownMenuItem>
            </DropdownMenuGroup>
            <DropdownMenuSeparator />
            <DropdownMenuGroup>
              <DropdownMenuLabel className='text-muted-foreground text-[11px]'>{t('navUser.theme')}</DropdownMenuLabel>
              <DropdownMenuItem onClick={() => setTheme('light')}>{t('navUser.light')}</DropdownMenuItem>
              <DropdownMenuItem onClick={() => setTheme('dark')}>{t('navUser.dark')}</DropdownMenuItem>
              <DropdownMenuItem onClick={() => setTheme('system')}>{t('navUser.system')}</DropdownMenuItem>
            </DropdownMenuGroup>
            <DropdownMenuSeparator />
            <DropdownMenuGroup>
              <DropdownMenuItem className='text-destructive focus:text-destructive' onClick={() => logoutClient()}>
                <Icons.logout aria-hidden />
                {t('navUser.logout')}
              </DropdownMenuItem>
            </DropdownMenuGroup>
          </DropdownMenuContent>
        </DropdownMenu>
      </SidebarMenuItem>
    </SidebarMenu>
  );
}
