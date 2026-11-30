# i18n Spec: bilingual EN/ID for DevSecOps Hub frontend

Goal: the whole product (landing page + dashboard) can switch between English and Bahasa Indonesia.
The toggle already exists. Your job is only to route **user-visible copy** through the translator.

## Infrastructure (already built, do not modify)

| File | Purpose |
| --- | --- |
| `src/lib/i18n/config.ts` | `Locale`, `LOCALE_COOKIE`, `DictKey`, `Translator`, `format()` |
| `src/lib/i18n/dictionaries/en.ts` | aggregates all English slices (`core`, `landingExtras`, `auth`, `pagesA..D`) |
| `src/lib/i18n/dictionaries/id.ts` | aggregates Indonesian slices, `satisfies Record<keyof typeof en, string>` |
| `src/components/i18n/locale-provider.tsx` | `<LocaleProvider>`, `useI18n()` -> `{ locale, setLocale, toggleLocale, t }`, `useOptionalI18n()` |
| `src/components/i18n/locale-toggle.tsx` | the EN/ID toggle button |
| `src/lib/i18n/server.ts` | `getLocale()`, `getServerT()` for server components |

**Never edit** `config.ts`, `en.ts`, `id.ts`, `locale-provider.tsx`, `locale-toggle.tsx`, `server.ts`.
Only edit the slice pair you are assigned plus the component/page files you own.

## How to use it in a client component

```tsx
'use client';
import { useI18n } from '@/components/i18n/locale-provider';

export function MyCard() {
  const { t } = useI18n();
  return <h3>{t('pagesA.findings.title')}</h3>;
}
```

Rules:
- Call `useI18n()` inside the component function that renders the text. If a helper/non-component
  function needs copy, pass `t` in as an argument (do not call hooks there).
- Module-level constant arrays that contain copy become functions of `t` **inside** the component,
  or keep the data (values, ids, permissions) at module level and translate only the label at render time.
- Interpolation: `t('dash.x.badge', { count: 12 })` with `{count}` in the dictionary string.
- Values coming from the database/API (service names, workspace names, user emails, scanner names,
  remediation text, CVE ids, URLs) are **not** translated.
- Classnames, data-* attributes, ids, hrefs, query params, event handlers, keys, icon names and
  test ids stay exactly as they are.

## Voice: Bahasa Indonesia (+62 Mode)

Casual senior-dev Indonesian, the way a competent dev explains things to a teammate. Not corporate,
not a brochure, not a translated manual.

Hard rules:
1. **No em dash (`—`, U+2014) anywhere in Indonesian strings.** Use a comma, a period, a colon, or `·`
   (U+00B7) as separator. En dash `-` in ranges is fine.
2. Keep technical terms in English: `policy gate`, `findings`, `triage`, `deploy`, `build`, `scan`,
   `runner`, `pipeline`, `workspace`, `token`, `endpoint`, `digest`, `attestation`, `SBOM`, `SARIF`,
   `Cosign`, `EPSS`, `CISA KEV`, `CVSS`, `MTTR`, `RBAC`, `Row-Level Security`, `webhook`, `secret`,
   role names (`Owner`, `AppSec`, `Developer`, `Auditor`), and anything that is a product/standard name.
3. Short sentences. Verb first for buttons (`Simpan`, `Gas`, `Cek`, `Buka`, `Salin`, `Cabut`).
4. Say `kamu` to the user, `kita` for the team. No `Anda`, no `Tentu saja`, no `Silakan`.
5. No filler like `Solusi terbaik`, `Inovatif`, `Seamless` when a plain word works.
6. Numbers, units, versions, and code stay untouched.
7. Don't over-slang. `Gas`, `beres`, `satset`, `nggak`, `udah` are fine once or twice per screen,
   not in every sentence.

Good: `Gate ini gagal tertutup. Kalau control plane nggak bisa dihubungi, deploy berhenti.`
Bad: `Gerbang Kebijakan ini akan menutup secara gagal — sehingga penerapan akan terhenti.`

## Key naming

Use the prefix of your slice, then the area, then the element:

```
pagesA.findings.title
pagesA.findings.filters.status
pagesA.overview.kpi.mttr.label
```

Keep keys stable and descriptive, not the English text. Identical strings in different contexts get
separate keys (allow different tone/space per screen).

## Slice files you own

| Slice | English file | Indonesian file |
| --- | --- | --- |
| landingExtras | `src/lib/i18n/dictionaries/slices/en.landingExtras.ts` | `.../id.landingExtras.ts` |
| auth | `.../en.auth.ts` | `.../id.auth.ts` |
| pagesA | `.../en.pagesA.ts` | `.../id.pagesA.ts` |
| pagesB | `.../en.pagesB.ts` | `.../id.pagesB.ts` |
| pagesC | `.../en.pagesC.ts` | `.../id.pagesC.ts` |
| pagesD | `.../en.pagesD.ts` | `.../id.pagesD.ts` |

English slice shape:

```ts
export const pagesAEn = {
  'pagesA.findings.title': 'Findings'
} as const;
```

Indonesian slice shape (must cover exactly the same keys):

```ts
import type { pagesAEn } from './en.pagesA';

export const pagesAId: Record<keyof typeof pagesAEn, string> = {
  'pagesA.findings.title': 'Findings'
};
```

`tsc` enforces completeness, so add the EN key first, then the ID value.

## Definition of done for a slice

1. No literal user-facing English left in the files you own: headings, labels, buttons, placeholders,
   empty states, toasts, dialogs, table columns, tooltips, aria-labels, `title=` values, helper text.
2. `bunx tsc --noEmit` in `frontend/` shows **no errors in the files you touched**
   (other people are editing other files at the same time: ignore their errors, report them).
3. No em dash in any Indonesian value: `grep -n "—" <your id slice>` returns nothing.
4. Report: files changed, number of keys added, and anything you deliberately left in English
   (e.g. code samples, API paths, standard names).
