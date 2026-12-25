# Scraper implementation verification

No automated tests were written or run, following the user's explicit instruction. The supplied plan's automated test and 20-page OCR evaluation requirements therefore remain unfulfilled. This report describes bounded real operations and manual inspection, not regression or production certification.

## Actual ingestion

The native development PostgreSQL database received 24 real notice identities: the first two listing pages from Kapilvastu and Banganga, 12 each. Actual content IDs are recorded in [source_registry.md](source_registry.md). One representative notice from each source was fetched with its original PDF and extracted into the existing document/version tables. No schemes were generated or published.

| Source | Content ID | Latest status | Text characters | OCR blocks | Versions |
|---|---|---|---:|---:|---:|
| Kapilvastu | 85 | needs_review | 1,124 | 14 | 3 |
| Banganga | 114 | needs_review | 2,483 | 40 | 2 |

The text counts include title and explicitly marked generated asset/page boundaries. Both records have `model_approved=false`. Original HTML/PDF hashes, official URLs, text hashes, exact version UUIDs and asset counts are in [scraper-verification.json](scraper-verification.json). Original files and full extracted text remain in the private archive/database, not the public frontend.

Repeat fetches left Kapilvastu's version count at 2 → 2 and Banganga's at 1 → 1. The subsequent increases to 3 and 2 were deliberate archived reprocessing revisions, preserving the earlier failed OCR attempts. They were not additional versions caused by unchanged source content. This demonstrates repeat-fetch idempotency for these two notices only; changed-file and concurrent-worker cases were not exercised.

## Manual OCR inspection

Both first-page PDFs were rendered locally and visually compared with extracted text. Kapilvastu's original is sideways. Tesseract orientation detection could not resolve it; the bounded quarter-turn fallback recovered readable text and added `ROTATION_CANDIDATE_REVIEW`. Rotation candidate coordinates are in the rotated image frame, with the angle recorded in block provenance.

The Banganga subject concerning permanent teacher transfer is readable. The source deadline interval `२०८३।०९।०८` through `२०८३।०९।२२` appears in OCR with added spaces but preserved date digits. Its `१५`-day clause is preserved. However, the header year was misrecognized as Latin `2023`, and the first checklist numeral was misread. Kapilvastu's `२१ (एक्काइस)` application interval is readable, while the publication date and some crop names are damaged. These are material reasons to retain mandatory review; the engine does not silently correct or infer them.

This is a two-page qualitative spot inspection. No character error rate, statistically meaningful accuracy, calibrated confidence threshold, 20-page hand transcription set or comprehensive numeral/date preservation claim is available. Scanned tables, complex DOCX layouts and mixed-region ordering still require staff review.

## Operational observations and remaining limits

- Django migrations were applied to the existing local PostgreSQL database. Django system checks reported no issues.
- Actual listing/detail/PDF retrieval used bounded, rate-limited requests through the engine. Both portal robots files returned 404 at inspection time. Source policy details are recorded separately.
- Parser startup initially failed on Windows because the subprocess audit event omitted its executable field. The runner now validates the configured command line for that Windows event. Earlier failed versions/attempts are retained for inspection.
- All sources are disabled after the bounded work. The global engine switch defaults to off; no scheduler or indefinite crawler was left running. The remaining discovered notices have queued jobs but were not downloaded in this bounded review.
- The other seven seeded portals remain unverified and disabled. Template resemblance is not verification.
- Docker was unavailable here, so container build, volume permissions, network isolation and continuous service operation have not been exercised. Native local extraction carries an explicit isolation review flag.
- No automated regression, performance, malformed-file, SSRF, crash recovery, competing worker or source-layout-drift suites were run. Relevant protections are implemented but those acceptance scenarios remain unverified.
- Feeds/XML, spreadsheet extraction and legacy DOC conversion are explicitly unsupported. Browser rendering is not enabled.

See the [runbook](scraper_runbook.md) for activation, staff review, retries, immutable reprocessing, private backup and deployment instructions.
