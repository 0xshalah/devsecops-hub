import { redirect } from 'next/navigation';
import { hasInsforgeSessionCookie } from '@/lib/insforge-server';
import WorkspacesView from './workspaces-view';

export const metadata = {
  title: 'Workspaces | DevSecOps Hub'
};

export default async function WorkspacesPage() {
  const hasSession = await hasInsforgeSessionCookie();
  if (!hasSession) {
    redirect('/login');
  }
  return <WorkspacesView />;
}
