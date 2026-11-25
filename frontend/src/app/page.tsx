import { LandingPage } from '@/components/landing/landing-page';
import { hasInsforgeSessionCookie } from '@/lib/insforge-server';

export default async function Page() {
  const hasSession = await hasInsforgeSessionCookie();
  const allowSelfSignup = process.env.NEXT_PUBLIC_ALLOW_SELF_SIGNUP === 'true';
  return <LandingPage isAuthenticated={hasSession} allowSelfSignup={allowSelfSignup} />;
}
