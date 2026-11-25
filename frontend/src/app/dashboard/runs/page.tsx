import { redirect } from 'next/navigation';

export default function LegacyRunsRedirectPage() {
  redirect('/dashboard/scan-runs');
}
