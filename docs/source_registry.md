# Scraper source registry

Current prototype behavior: [Automatic one-time ingestion](one-time-ingestion.md). New websites are ingested on addition/startup; periodic polling and revisits are disabled.


Current workflow: [URL-only automatic setup](automatic-website-setup.md). The historical inspection notes below remain useful, but website enrollment now discovers and verifies configuration automatically. A bounded Banganga automatic enrollment has enabled its verified notice section; other historical disabled entries are not automatically opted in.

Live developer inspection: 25 December 2026. Contact supplied by the operator: `creationdistrict25@gmail.com`. Requests identify `AashrayaBot/0.1 (+mailto:creationdistrict25@gmail.com)`; TLS verification stays enabled. No authentication, challenge evasion or browser fallback is used.

| Key | Official listing | Implementation/verification |
| --- | --- | --- |
| kapilvastu | https://kapilvastumun.gov.np/category/news-notice/ | HTTP/robots inspected; card adapter, pages 1/2/3 and detail inspected; scoped real fixtures retained |
| banganga | https://bangangamun.gov.np/category/news-notice/ | HTTP/robots inspected; table adapter, pages 1/2/3 and real PDF action inspected |
| krishnanagar | https://krishnanagarmun.gov.np/category/news-notice/ | Seeded disabled, needs verification; no local operational claim |
| maharajgunj | https://maharajgunjmun.gov.np/category/news-notice/ | Seeded disabled, needs verification |
| shivaraj | https://shivarajmun.gov.np/category/news-notice/ | Seeded disabled, needs verification |
| bijaynagar | https://bijaynagarmun.gov.np/category/news-notice/ | Seeded disabled, needs verification |
| mayadevi | https://mayadevimunkapilvastu.gov.np/category/news-notice/ | Seeded disabled, no adapter assumed |
| shuddhodhan | https://shuddhodhanmunkapilvastu.gov.np/category/news-notice/ | Seeded disabled, no adapter assumed |
| yasodhara | https://yasodharamun.gov.np/category/news-notice/ | Seeded disabled, no adapter assumed |

## Verified markup

- Kapilvastu: `.category-1-grid` → `.grid__card`; title `.card__title a`; date `.post__date`; next `.pagination .next__pagination`. Page 1: content IDs 85,84,83,82,81,80. Page 2: 79,77,73,43,42,5. Page 3 was also retrieved for structural inspection.
- Banganga: `.org-table-wrapper table.table` → `tbody tr`; title `td:nth-child(2)`; raw date `td:nth-child(3)`. `.info__link` identifies the actual detail page; the PDF anchor is separately retained as an attachment hint. Page 1: 114,113,112,110,107,106. Page 2: 105,104,103,102,95,94. Page 3 was also retrieved.
- Detail content: `.detail__page-inner > .detail__page-inner-image`; heading `h1.news__title`; date `.detail__page-inner .meta.date`. Audio widgets, font controls and related-news cards are excluded.
- Kapilvastu content 85 exposes its PDF as a literal `var pdf = 'https://…';` associated with `#flipbookContainer`, rather than an ordinary download anchor. The adapter extracts only that verified literal pattern, never executes JavaScript.
- PDF scope observed on official pages: exact host `lgwebprimarycdn.gov.np`, path prefix `/media/pdf_upload/`. Static CDN logos, Riri audio hosts and general CDN paths are not approved.
- Both portal robots URLs returned HTTP 404 during this inspection. The runtime fetcher follows robots exclusion when a file is present, treats an absent robots file as no advertised exclusion, and fails closed on blocked/uncertain robot responses. No explicit crawl prohibition was found in the inspected public pages; operators must review new terms before ongoing deployment. A missing robots file is not a claim of government endorsement or a republication license.

All source seeds are disabled. Two sources were temporarily approved for a bounded developer ingestion; scheduling remains opt-in. The other seven are not silently enabled based on template resemblance. Selector configuration is validated CSS data, not executable scripts. Sanitized fixture excerpts contain only the relevant listing/detail markup and actual URL relationships; they omit site chrome and retain at most two sample rows per listing.

## Adding or approving a source

Use staff admin → Scraper → Source configs. Inspect listing pages, pagination, a real detail and all supported file actions, robots/terms and exact asset host/path scopes. Set selectors, adapter, policy notes, verification timestamp and `status=verified`; only then set enabled. Keep source approval separate from model-input approval. Never infer scheme geography or eligibility from the publisher address.

No source is automatically activated by rerunning the seed command. New adapter fixtures and human OCR review are still required before expanding supported layouts.
