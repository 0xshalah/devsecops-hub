---
title: Accessibility & Keyboard Navigation
shortTitle: Accessibility
summary: WCAG 2.2 AA review checklist, keyboard navigation standards, responsive 360px guarantees, and documented Wave 4 boundaries.
status: partial
owner: Frontend Experience Team
audience: Frontend engineers, QA reviewers, accessibility auditors
lastVerifiedCommit: 877996c
---

## Purpose and Audience {#purpose}

This document defines the keyboard, focus-management, screen-reader, and responsive verification standards for DevSecOps Hub, with full enforcement applied across the public `/docs` shell and operator checklists for dashboard routes.

> [!WARNING]
> **Status transparency (`partial`)**: The `/docs` shell implements skip-to-content navigation, visible focus rings, `aria-current`, `aria-expanded`, mobile drawer focus trapping, Escape dismissal, and zero horizontal scroll at `360px` (verified by real browser checks). Full automated `@axe-core/cli` CI gating across authenticated dashboard routes and manual screen-reader transcripts remain open Wave 4 items (`docs/runbooks/accessibility.md`).

## Prerequisites {#prerequisites}

- A running frontend instance (`http://127.0.0.1:3000` or staging `http://127.0.0.1:3010`).
- Node 22+ to invoke `npx @axe-core/cli` during release accessibility reviews.

## Verification Checklist and Commands {#a11y-checks}

| Dimension | Standard | Current Status |
| --- | --- | --- |
| Skip link & heading hierarchy | Single `h1`, ordered `h2`/`h3`, skip-to-content link | Implemented on `/docs` and dashboard shell |
| Keyboard & focus management | Tab order, visible `:focus-visible` rings, modal/drawer focus trap, Escape returns focus to trigger | Implemented and transcript-verified on `/docs` |
| Responsive layout | Zero horizontal page scroll at `360px`, `768px`, `1280px`; tables scroll inside own container | Verified on `/docs` at `360px`, `768px`, `1280px` |
| Bilingual `<html lang>` | Accurate `lang="en"` or `lang="id"` matching `dsh_locale` cookie | Implemented across `/docs` and landing/dashboard |
| Automated axe CI gate | `npx @axe-core/cli` on authenticated routes | Planned (Wave 4; run manually per release today) |

```bash title="Run release accessibility check with axe-core CLI"
npx @axe-core/cli http://127.0.0.1:3010/docs --exit
npx @axe-core/cli http://127.0.0.1:3010/status --exit
```

## Expected Output {#expected-output}

- Keyboard-only users can open search (`Ctrl+K` or `/`), jump to any of the 28 docs pages, toggle language (`EN`/`ID`), copy page Markdown, and open/close the mobile drawer with Escape while focus returns cleanly to the menu trigger.
- At `360px` viewport width, `document.documentElement.scrollWidth <= window.innerWidth` holds across tested docs pages.

## Failure Modes and Recovery {#failure-modes}

| Issue | Likely Cause | Fix |
| --- | --- | --- |
| Horizontal scrollbar appears at `360px` | Wide table or unwrapped URL/code block outside scroll wrapper | Wrap tables in `overflow-x-auto` and add `min-w-0` + `break-words` to flex/grid children. |
| Focus lost after closing mobile drawer or search modal | Trigger element ref not restored on Escape/close | Store trigger ref and call `triggerRef.current?.focus()` on close. |
| Incorrect screen-reader language pronunciation | Hardcoded `<html lang="en">` when `dsh_locale=id` | Read `dsh_locale` server-side and synchronize `document.documentElement.lang`. |

## Security, Tenant Notes, and Related Links {#security-and-links}

- Never bypass authentication cookies when testing `/dashboard/*` with external accessibility scanners; run `@axe-core/cli` strictly against local/staging test workspaces.
- Related guides: [Introduction](/docs/introduction) and [Quickstart](/docs/quickstart).
- Source verification: `docs/runbooks/accessibility.md`.
