import { redirect } from 'next/navigation';
import { hasInsforgeSessionCookie } from '@/lib/insforge-server';

export default async function Dashboard() {
  const hasSession = await hasInsforgeSessionCookie();
  if (!hasSession) {
    redirect('/login');
  }
  redirect('/dashboard/overview');
}
