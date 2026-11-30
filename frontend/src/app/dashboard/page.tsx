import { cookies } from 'next/headers';
import { redirect } from 'next/navigation';
import { isLandingPage, landingPathFor } from '@/lib/display-preferences';
import { hasInsforgeSessionCookie } from '@/lib/insforge-server';

export default async function Dashboard() {
  const hasSession = await hasInsforgeSessionCookie();
  if (!hasSession) {
    redirect('/login');
  }
  const cookieStore = await cookies();
  const requested = cookieStore.get('dsh_landing')?.value;
  redirect(landingPathFor(isLandingPage(requested) ? requested : 'overview'));
}
