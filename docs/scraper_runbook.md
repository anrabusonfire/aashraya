# Aashraya document ingestion runbook

Current prototype behavior: [Automatic one-time ingestion](one-time-ingestion.md). New websites are ingested on addition/startup; periodic polling and revisits are disabled.


Current normal setup: [URL-only automatic website enrollment](automatic-website-setup.md). The PowerShell launcher/runserver and Docker Compose now start scraper services alongside the app. The manual commands below remain available for advanced operations.

The scraper collects documents, not schemes. Document collection does not infer schemes itself; a separate local Qwen worker now produces validated bilingual scheme drafts. See [Qwen workflow](qwen-scheme-extraction.md). Publication still requires admin review. Existing citizen APIs remain independent of worker availability.

## Install and initialize

From the project root, with the existing PostgreSQL `DATABASE_URL`, `DJANGO_DEBUG` and deployment secrets configured:

```sh
pip install -r backend/requirements.txt
python backend/manage.py migrate
python backend/manage.py seed_scraper_sources --dry-run
python backend/manage.py seed_scraper_sources --apply
python backend/manage.py inspect_source --key kapilvastu --listing news_notice --max-pages 2
```

Inspection archives responses and observations but does not activate a source or publish any scheme. Source seeding defaults to dry run and preserves previously configured source settings. Review sources in staff admin as described in [source_registry.md](source_registry.md).

## Running continuously in Docker

Set `SCRAPER_ENABLED=true`, a real contact in `SCRAPER_USER_AGENT`, and enable only reviewed sources in staff admin. Existing application setup and migrations must be complete first.

```sh
docker compose build
docker compose exec backend python backend/manage.py migrate
docker compose exec backend python backend/manage.py seed_scraper_sources --apply
docker compose up -d scraper-scheduler scraper-fetch-worker scraper-extract-worker scraper-offline-parser
```

There are no public worker ports. Scheduler only inserts PostgreSQL jobs. Fetch workers use verified TLS, exact source/asset scopes, public-only DNS address checks, pinned connection IPs with hostname verification, redirect revalidation and shared per-host concurrency leases. Default host spacing is three seconds. Robots limits can slow it further. Requests have deadlines and byte ceilings; HTTP compression is refused to avoid uncontrolled expansion. Automatic retries are bounded, support Retry-After, and open a source circuit breaker after repeated failures.

Extraction workers retain database access but send archived content hashes over a private file IPC volume. The separate parser container has `network_mode: none`, no database credentials, a read-only archive/root filesystem, capped CPU/memory/process counts and private temporary storage. Individual parser subprocesses have deadlines and Linux resource limits; Python networking and shell execution are blocked. Tesseract runs only as the explicitly allowed subprocess.

The Dockerfile installs Tesseract plus Nepali, English and orientation data. `pdfplumber` supplies native text/tables and PDFium supplies rendering; no PyMuPDF/AGPL dependency is introduced. Tesseract is Apache-2.0, pdfplumber is MIT, python-docx is MIT, pypdfium2 uses Apache-2.0/BSD-3-Clause licensing with PDFium third-party notices. Review bundled dependency licenses for your deployment. No GPU/model service is used.

## Native Windows development

The project-local Tesseract installation is in `.local/tesseract` and includes `nep`, `eng`, `osd`. Set these variables in a regular PowerShell terminal along with the existing app environment:

```powershell
$env:DJANGO_DEBUG='true'
$env:DEMO_MODE='true'
$env:DATABASE_URL='postgresql://aashraya:local_dev_password@127.0.0.1:55432/aashraya'
$env:SCRAPER_ENABLED='true'
$env:SCRAPER_PARSER_MODE='local'
$env:TESSERACT_CMD="$PWD\.local\tesseract\tesseract.exe"
$env:TESSDATA_PREFIX="$PWD\.local\tesseract\tessdata"
```

Native local mode uses a sanitized subprocess environment, parser deadline and Python socket/shell audit controls. It **does not provide the OS network isolation/resource confinement of the Docker parser**, so local outputs carry `LOCAL_PARSER_ISOLATION_REVIEW` and are held for review. Production refuses local mode. Do not use it for untrusted bulk processing. The default mode is isolated IPC, not local mode.

Use separate terminals for these processes:

```sh
python backend/manage.py scraper_intake
python backend/manage.py scraper_worker --queue fetch
python backend/manage.py scraper_worker --queue extract
```

For bounded/manual work, use `--once` or `--limit N`. `--limit` exits if the queue currently has no runnable job. Queue priority means live discovery precedes background archive work.

## Operational commands

```sh
python backend/manage.py scrape_source --key kapilvastu --mode initial --max-pages 2
python backend/manage.py scrape_source --key banganga --mode initial --max-pages 10
python backend/manage.py inspect_document --id DOCUMENT_UUID
python backend/manage.py inspect_document --id DOCUMENT_UUID --text --actor active-staff@example.org
python backend/manage.py retry_scrape_jobs --source kapilvastu --limit 10
python backend/manage.py retry_scrape_jobs --source kapilvastu --limit 10 --apply
```

Retries default to dry run and preserve dead jobs. Workers claim with `select_for_update(skip_locked=True)`, commit before I/O and heartbeat their leases every 30 seconds. A stale lease cannot complete a job or commit document state. An expired job is reclaimed on the next worker claim; retry exhaustion goes to dead-letter status. Job keys prevent concurrent duplicates. The scheduler tolerates restart and persists independent live/backfill/reconciliation progress.

The initial crawl follows actual pagination through immediate durable batches, then stops. There are no timed incremental/backfill/reconciliation visits. Startup recovers new website additions and unfinished initial ingestion. See [one-time ingestion](one-time-ingestion.md).

## Inspection, quality and model handoff

Open `/admin/` with a staff account. Source configs, listings, crawl runs, jobs, documents, immutable versions, archived blobs, assets, ordered blocks and extraction attempts are registered. Filter jobs by source/status/error; dead jobs expose bounded error codes instead of full document text. Original blob downloads require staff and `scraper.view_blob`, use attachment disposition and are not served as public HTML.

Document versions retain original extracted text, cleaned model-input text, source bundle hash, exact UTF-8 text hash, source URLs, raw date wording, attachment hashes and block/page/source-offset mapping. Generated boundary markers are identified separately in `manifest.text_map`. A model evidence quote must match exact `cleaned_text` and map back to non-generated spans.

Native pages, native tables, scanned pages and large image regions are extracted in order with explicit coordinates. OCR captures word/line confidence but is always flagged for review. Confidence is not a probability of factual correctness. Empty/title-only notices, missing parts, failed pages, unsupported formats and privacy risks never silently become complete input. Sensitive identity/contact patterns flag privacy review; heuristics are conservative and cannot prove a document contains no personal data.

Only staff-approved `ready` non-demo versions are returned by `scraper.handoff.get_ready_document(id)` or `iter_ready_documents(cursor, limit)`. Every new version defaults to unapproved. Staff must inspect OCR, reading order, dates/numerals and privacy before using the admin approval action. Scraped data is never automatically published to the citizen catalogue. Scheme expiry is never inferred from crawl errors.

Reprocessing uses the admin action to create `reason=extraction_revision` from archived originals, preserving the old exact model input. A substantive body/file/order change produces `reason=source_changed`. Identical content does not create an additional version. Different notices with identical files retain separate identities while sharing archive bytes. A title is never a deduplication key.

## Limits and honest boundaries

- No browser fallback, credentialed collection, CAPTCHA handling, arbitrary URL fetch endpoint or portal-wide link crawl.
- XML/feed adapters, CSV/XLSX and legacy DOC conversion are not enabled; unsupported files receive explicit errors. DOCX complex layout is flagged rather than claimed faithful. Macro-bearing archives are refused.
- Scanned tables and multi-column/overlapping image-region reading order need manual review. No perfect OCR or live coverage claim is made.
- Maximum 5 MiB HTML, 40 MiB file, 32 attachments per notice, 200 pages and 25 MP rendering/image. Large input is flagged, not truncated and labelled complete. Parser wall timeout is 15 minutes.
- One document-fetch job resolves its attachments sequentially, then queues a separate CPU extraction job. This is intentionally simpler than eight queues while maintaining durable stage outcomes and separate fetch/CPU processes.
- Source status/approval is stored in a one-to-one `scraper.SourceConfig` alongside the existing `core.SourceWebsite`; existing document/version/source relations are reused. No second document database or alternate scheme schema exists.
- No automatic permanent removal is inferred from pagination or one failed URL. Availability observations persist; confirmed withdrawal/removal requires staff review. Last-known-good approved versions remain intact.
- The global switch defaults to on. Seeded sources remain disabled until reviewed or enrolled; URL-only enrollment activates only passed sections.

## Recovery, privacy and retention

Disable the affected source immediately on layout drift, robots/policy changes or repeated failures. Check source failure counters, pause timestamps, job error codes, oldest queued/running jobs, last listing success and disk usage. In particular review `LISTING_LAYOUT_DRIFT`, `PAGINATION_LOOP`, `OCR_LANG_MISSING`, `UNSAFE_URL`, `PARSER_UNAVAILABLE`, `PAGE_LIMIT`, `PRIVACY_REVIEW_REQUIRED`, 429 and source pauses. No external alert service is enabled.

Back up PostgreSQL and the private archive together. Restore to a private environment, verify blob SHA-256 integrity, apply migrations, then re-enable sources deliberately. Pending leases recover via the queue reaper. IPC requests/results are transient and may be regenerated. Do not delete original blobs referenced by scheme evidence; no automatic garbage collector or destructive retention job is installed. Define retention, access review and a takedown process before deployment. Public notices may contain personal data: do not republish raw OCR, create citizen-level records from beneficiary lists or use unreviewed text as model input.

## Verification status

No automated tests were run, preserving the user's existing instruction. Real HTTP inspection, database migrations and bounded manual ingestion are documented in `scraper-verification.md`. Docker was not executed because Docker is absent on the development machine. A manually transcribed multi-page OCR evaluation set and formal accuracy thresholds remain release prerequisites; no character-error-rate result is invented.
