'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { toast } from 'sonner';
import { Icons } from '@/components/icons';
import { CreateWorkspaceDialog } from '@/components/workspaces/create-workspace-dialog';
import { apiFetch, invalidateApiCache } from '@/lib/auth-client';
import { useI18n } from '@/components/i18n/locale-provider';
import { usePermissions } from '@/lib/permissions';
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
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar
} from '@/components/ui/sidebar';

export function OrgSwitcher() {
  const { isMobile, state } = useSidebar();
  const railMenu = state === 'collapsed' && !isMobile;
  const router = useRouter();
  const { me, loading, refreshPermissions } = usePermissions();
  const { t } = useI18n();
  const [createOpen, setCreateOpen] = useState(false);

  const activeWorkspace = me?.active_workspace;
  const workspaces = me?.workspaces ?? [];

  async function handleWorkspaceSwitch(workspaceId: string, workspaceName: string) {
    if (activeWorkspace?.id === workspaceId) return;
    const res = await apiFetch('/api/v1/auth/switch-workspace', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ workspace_id: workspaceId })
    }).catch(() => null);
    if (res?.ok) {
      invalidateApiCache();
      await refreshPermissions();
      toast.success(t('navUser.switchedTo', { name: workspaceName }));
      router.refresh();
    } else {
      toast.error(t('navUser.switchFailed'));
    }
  }

  return (
    <>
      <SidebarMenu>
        <SidebarMenuItem>
          <DropdownMenu>
            <DropdownMenuTrigger
              render={
                <SidebarMenuButton
                  size='lg'
                  data-tour='workspace-switcher'
                  disabled={loading && !activeWorkspace}
                  className='data-popup-open:bg-sidebar-accent data-popup-open:text-sidebar-accent-foreground'
                />
              }
            >
              <div className='bg-sidebar-primary text-sidebar-primary-foreground flex aspect-square size-8 shrink-0 items-center justify-center overflow-hidden rounded-lg'>
                <Icons.galleryVerticalEnd className='size-4' />
              </div>
              <div
                className={`grid flex-1 text-left text-sm leading-tight transition-all duration-200 ease-in-out ${
                  state === 'collapsed'
                    ? 'invisible max-w-0 overflow-hidden opacity-0'
                    : 'visible max-w-full opacity-100'
                }`}
              >
                <span className='truncate font-medium' title={activeWorkspace?.name ?? 'DevSecOps Hub'}>
                  {activeWorkspace?.name ?? 'DevSecOps Hub'}
                </span>
                <span className='text-muted-foreground truncate text-xs capitalize'>
                  {activeWorkspace?.role ?? 'workspace'}
                </span>
              </div>
              <Icons.chevronsUpDown
                className={`text-muted-foreground ml-auto transition-all duration-200 ease-in-out ${
                  state === 'collapsed'
                    ? 'invisible max-w-0 overflow-hidden opacity-0'
                    : 'visible max-w-full opacity-100'
                }`}
              />
            </DropdownMenuTrigger>
            <DropdownMenuContent
              className='w-72 max-w-[calc(100vw-2rem)]'
              align='start'
              side={isMobile ? 'bottom' : 'right'}
              sideOffset={isMobile ? 4 : railMenu ? 16 : 8}
            >
              <DropdownMenuGroup>
                <DropdownMenuLabel>{t('org.workspaces')}</DropdownMenuLabel>
                {workspaces.map((ws) => {
                  const isActive = ws.id === activeWorkspace?.id;
                  return (
                    <DropdownMenuItem
                      key={ws.id}
                      onClick={() => void handleWorkspaceSwitch(ws.id, ws.name)}
                      className='items-start gap-2 p-1.5'
                    >
                      <div className='flex size-7 shrink-0 items-center justify-center overflow-hidden rounded-md border'>
                        <Icons.galleryVerticalEnd className='size-3.5 shrink-0' />
                      </div>
                      <div className='grid min-w-0 flex-1 leading-tight'>
                        <span className='text-pretty wrap-break-word'>{ws.name}</span>
                        <span className='text-muted-foreground text-xs capitalize'>{ws.role}</span>
                      </div>
                      {isActive && <Icons.check className='mt-1.5 ml-auto size-4' />}
                    </DropdownMenuItem>
                  );
                })}
              </DropdownMenuGroup>
              <DropdownMenuSeparator />
              <DropdownMenuGroup>
                <DropdownMenuItem onClick={() => setCreateOpen(true)} className='gap-2 p-2 font-medium'>
                  <Icons.add className='size-4' />
                  <span>{t('org.create')}</span>
                </DropdownMenuItem>
              </DropdownMenuGroup>
            </DropdownMenuContent>
          </DropdownMenu>
        </SidebarMenuItem>
      </SidebarMenu>
      <CreateWorkspaceDialog open={createOpen} onOpenChange={setCreateOpen} />
    </>
  );
}
