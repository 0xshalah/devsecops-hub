# Accessibility review

This is the operator checklist for WCAG 2.2 AA. It is not a claim that the app passes; the last
automated run still needs to be recorded with a date and commit.

## Automated pass

```bash
# Once per release, with a real logged-in session.
npx @axe-core/cli http://127.0.0.1:3000/dashboard/overview --exit
npx @axe-core/cli http://127.0.0.1:3000/dashboard/findings --exit
npx @axe-core/cli http://127.0.0.1:3000/status --exit
```

Record the axe version, URL, date, and SHA. A zero-violation run on one page does not cover the app.

## Keyboard pass

- Tab from the skip link to the sidebar, header, filters, table, and pagination.
- Enter/Space activate every button; Escape closes dialogs and menus.
- Focus is visible at every step; no focus trap outside an open dialog.
- The table sort and filter controls are reachable without a pointer.
- The legal-hold form and release action are reachable on `/dashboard/platform`.

## Screen reader pass

- Page heading announces the page name.
- Form inputs have labels; errors are announced near the field.
- Loading and empty states are text, not color only.
- Status changes use a live region where the app already has one.

## Responsive pass

- 360px, 768px, and 1280px widths: no horizontal scroll on dashboard, findings, settings, and
  status.
- Touch targets are at least 24x24 CSS px (44px preferred).
- The platform table scrolls inside its card, not the whole page.

## Known gaps

- No axe CI stage yet.
- No automated screenshot or RTL test.
- No manual screen-reader transcript in the repo.
- Some legacy UI components are excluded from the lint gate (`frontend/src/components/ui/**`).
