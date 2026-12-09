# Phase R7 Real-Time Screenshots Verification

All 4 screenshots were captured via headless Chrome DevTools Protocol against `http://127.0.0.1:3000` with `NEXT_PUBLIC_INSFORGE_URL=""` and `NEXT_PUBLIC_INSFORGE_ANON_KEY=""`. Browser A and Browser B ran as separate Chrome OS processes with isolated `--user-data-dir` profiles (zero shared `BroadcastChannel` or browser storage), and neither browser ever opened Jenkins (`localhost:8080` / `8089`).

| File | Browser / Route | Size | Visual Verification Summary |
|---|---|---:|---|
| [`cross-browser-a.png`](./cross-browser-a.png) | Browser A `/dashboard/scan-runs` | 81,359 B | Displays truthful emerald `Live` badge, live-inserted row `payments-api · SEMGREP · main · aa11901 · FAIL · 1` (`Showing 1 of 1`) received in `420.3 ms` without refresh, unread bell badge `1`, and `Policy Gate Blocked: payments-api` toast. |
| [`cross-browser-b.png`](./cross-browser-b.png) | Browser B `/dashboard/scan-runs` | 81,261 B | Independent browser process showing the exact same live-inserted Scan Run row (`payments-api · SEMGREP · main · aa11901 · FAIL · 1`) received in `420.3 ms` without refresh and truthful `Live` state. |
| [`notification-cross-browser.png`](./notification-cross-browser.png) | Browser B `/dashboard/scan-runs` | 81,261 B | Proves cross-browser critical notification delivery without InsForge: displays the live `Policy Gate Blocked: payments-api` toast banner and unread count badge `1` on the header notification bell. |
| [`build-live.png`](./build-live.png) | Browser A `/dashboard/builds/<id>` | 96,074 B | Displays global header `Live · 0s ago` chip, `#1 devsecops-hub-ci`, pulsing `RUNNING` + `Live SSE` badges, active `Stop build`, `39s elapsed`, 4 real Jenkins `wfapi` stages (`Declarative: Checkout SCM`, `Checkout`, `Docker: info`, active `Backend: install`), and streaming console output without opening Jenkins. |
