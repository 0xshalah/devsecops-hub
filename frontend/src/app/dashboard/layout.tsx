import KBar from '@/components/kbar';
import { DisplayPreferencesMount } from '@/components/display-preferences-mount';
import { LocaleProvider } from '@/components/i18n/locale-provider';
import { PermissionsProvider } from '@/lib/permissions';
import { RealtimeProvider } from '@/components/realtime/realtime-provider';
import AppSidebar from '@/components/layout/app-sidebar';
import Header from '@/components/layout/header';
import { InfoSidebar } from '@/components/layout/info-sidebar';
import { GuidedTourOverlay } from '@/components/onboarding/guided-tour';
import { GuidedTourProvider } from '@/components/onboarding/tour-context';
import { InfobarProvider } from '@/components/ui/infobar';
import { SidebarInset, SidebarProvider } from '@/components/ui/sidebar';
import { hasInsforgeSessionCookie } from '@/lib/insforge-server';
import { getLocale, getServerT } from '@/lib/i18n/server';
import type { Metadata } from 'next';
import type { CSSProperties } from 'react';
import { cookies } from 'next/headers';
import { redirect } from 'next/navigation';

export const metadata: Metadata = {
  title: 'DevSecOps Hub',
  description: 'Risk-Based Vulnerability Management & Security Control Plane',
  robots: {
    index: false,
    follow: false
  }
};

export default async function DashboardLayout({ children }: { children: React.ReactNode }) {
  const hasSession = await hasInsforgeSessionCookie();
  if (!hasSession) {
    redirect('/login');
  }

  const [cookieStore, locale, t] = await Promise.all([cookies(), getLocale(), getServerT()]);
  const defaultOpen = cookieStore.get('sidebar_state')?.value === 'true';
  return (
    <LocaleProvider initialLocale={locale}>
      <DisplayPreferencesMount />
      <PermissionsProvider>
        <RealtimeProvider>
          <GuidedTourProvider>
          <KBar>
            <SidebarProvider
              defaultOpen={defaultOpen}
              className='h-dvh'
              style={{ '--sidebar-width-icon': '2.375rem' } as CSSProperties}
            >
              <a
                href='#main-content'
                className='bg-background ring-ring sr-only rounded-md px-3 py-2 text-sm font-medium shadow focus:not-sr-only focus:absolute focus:top-2 focus:start-2 focus:z-50 focus:ring-2'
              >
                {t('layout.skipToContent')}
              </a>
              <AppSidebar />
              <SidebarInset
                id='main-content'
                tabIndex={-1}
                className='md:ring-foreground/10 min-h-0 min-w-0 overflow-hidden outline-none md:ring-1'
              >
                <Header />
                <InfobarProvider defaultOpen={false} className='min-h-0'>
                  <div
                    data-slot='page-scroller'
                    className='flex min-h-0 min-w-0 flex-1 flex-col overflow-x-hidden overflow-y-auto'
                  >
                    {children}
                  </div>
                  <InfoSidebar side='right' />
                </InfobarProvider>
              </SidebarInset>
            </SidebarProvider>
            <GuidedTourOverlay />
          </KBar>
        </GuidedTourProvider>
        </RealtimeProvider>
      </PermissionsProvider>
    </LocaleProvider>
  );
}
