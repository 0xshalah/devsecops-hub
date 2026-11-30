import { cookies } from 'next/headers';
import { LocaleProvider } from '@/components/i18n/locale-provider';
import { LOCALE_COOKIE, normalizeLocale } from '@/lib/i18n/config';
import { SetupView } from './setup-view';

export default async function SetupPage() {
  const cookieStore = await cookies();
  const locale = normalizeLocale(cookieStore.get(LOCALE_COOKIE)?.value);

  return (
    <LocaleProvider initialLocale={locale}>
      <SetupView />
    </LocaleProvider>
  );
}
