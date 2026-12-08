# Documentation Keyboard & Interactive Browser Transcript

Executed against real production Next.js build (`bunx next start -p 3015`) driven by headless Google Chrome over Chrome DevTools Protocol (CDP).

- 1. Ctrl+K on `/docs/introduction` (EN): search dialog opened = `True`
- 2. Typed `capstone`: count = `7 results`, top result = `Capstone Automated DevSecOps CI/CD PipelineCapstoneVerified Jenkinsfile security` (`interaction-search-open.png`, 242320 bytes)
- 3. Pressed `Enter`: navigated to `/docs/capstone-pipeline` (`interaction-search-selected.png`, 181340 bytes)
- 4. Clicked language toggle: path preserved = `/docs/capstone-pipeline`, `<html lang>` = `id`, H1 = `Pipeline CI/CD DevSecOps Otomatis (Capstone)` (`interaction-language-toggled-id.png`, 178838 bytes)
- 5. Clicked Copy page (ID): button feedback = `Tersalin!` (`interaction-copy-page-feedback.png`, 178493 bytes)
- 6. Opened mobile drawer (360px): open=`True`, aria-expanded=`true`, bodyOverflow=`hidden`, focused=`Tutup menu dokumentasi` (`interaction-mobile-drawer-open.png`, 45396 bytes)
- 7. Pressed `Escape`: drawer open=`False`, aria-expanded=`false`, focus returned to trigger=`True` (`interaction-mobile-drawer-closed.png`, 79006 bytes)
- 8. Visited `/docs/nonexistent-slug-verify-404`: HTTP=`404`, H1=`Halaman dokumentasi tidak ditemukan`, back-to-docs link=`True` (`interaction-docs-404.png`, 27556 bytes)

Total assertions failed: **0**
