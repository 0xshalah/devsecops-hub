import { cookies } from 'next/headers';
import { LocaleProvider } from '@/components/i18n/locale-provider';
import { LOCALE_COOKIE, normalizeLocale } from '@/lib/i18n/config';
import { RegisterView } from './register-view';

export default async function RegisterPage() {
  const cookieStore = await cookies();
  const locale = normalizeLocale(cookieStore.get(LOCALE_COOKIE)?.value);

  return (
    <LocaleProvider initialLocale={locale}>
      <RegisterView />
    </LocaleProvider>
  );
}
