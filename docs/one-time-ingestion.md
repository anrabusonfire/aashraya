# Prototype: automatic one-time ingestion

The current engine does not poll websites on a schedule, revisit old notices daily/weekly or wait for a later backfill window. Historical polling fields remain in the database for possible future use, but the runtime ignores them and the admin hides them.

## What happens automatically

1. Backend startup starts the intake and fetch/extraction services. Before starting network workers, native startup checks the website table for unprocessed additions and unfinished work.
2. Adding a URL in admin immediately queues its discovery job in the same database transaction as the website. It starts in the background once saved; the HTTP form does not wait for crawling/OCR.
3. Discovery identifies publication sections and their structure, checks real sample pages/files and stores the configuration. The prototype accepts a missing robots file without requiring an administrator note; explicit access restrictions and technical failures remain visible.
4. A successful setup immediately queues the initial crawl. Notices are identified, downloaded, archived and extracted into `SourceDocument`, `DocumentVersion`, assets and blocks in PostgreSQL.
5. Pagination continues through immediate follow-up batches belonging to that initial crawl. Documents from the current pages receive priority over later page batches. Existing text is not periodically fetched again.
6. Once the initial work finishes, the engine records completion and does not schedule another crawl. New websites are handled independently. Explicit administrator retries remain available.

The intake process checks the **local database inbox**, not remote websites, once per second so it also notices entries inserted outside the admin UI. This is not a website polling schedule. Completed entries have a persistent initial-ingestion marker, so restarting the server does not enqueue their crawl again. In-progress durable jobs resume after restart, with lease recovery for interrupted workers.

Unprocessed legacy website entries are picked up at startup. Explicitly disabled/blocked sources and existing verified sources that an administrator paused are not automatically re-enabled. Failed/permission-blocked setups do not enter an endless automatic retry loop; inspect their report and request a retry after correction.

## Progress and stored text

The website page updates discovery and initial-ingestion progress. Its report records queued/running/completed state, remaining jobs, document count and incomplete extractions. A source configuration being active does not certify every document's text. OCR output still carries review flags.

Inspect actual stored content in **Core → Document versions**, with originals and extraction blocks under Scraper. Completion with errors means some initial jobs/documents need attention; it is not labelled fully successful. Schemes are not automatically published from these documents.

Request spacing, Retry-After and bounded recovery retries remain. Those protect ongoing work and are different from scheduling repeated crawls of an already processed website.

## Previous Banganga observation, explained

The earlier phrase “a bounded Banganga enrollment passed with seven requests and two sample documents extracted” described a real invocation of the developed engine. The developer manually started that job; the engine performed discovery, selector selection, pagination checking, downloads and native/OCR extraction itself. No text was manually transcribed or substituted.

That particular run was intentionally limited to one verified section and two sample documents. Its seven counted inspection requests corresponded to the homepage, listing, next listing page, two detail pages and two PDFs; the request counter does not include any extra robots/redirect requests. It was not an automated test suite, a full-website crawl or proof of perfect OCR accuracy. It reused the source's previously recorded access review under the stricter policy behavior then in place.

The current initial-ingestion flow is separate from those sample checks: after discovery succeeds, it queues the actual notice crawl and writes extracted document versions to PostgreSQL automatically.

## Update notes

Restart the backend once after updating. `start-local.ps1` applies migrations and uses the automatic service supervisor. Docker's historically named `scraper-scheduler` container now runs `scraper_intake`; it does not schedule periodic website visits. The old `scraper_scheduler` command is only a compatibility alias for intake.

Migration `scraper.0003_disable_periodic_jobs` cancels pending old interval/recheck jobs without deleting their history. Existing extraction results and document versions remain intact. No automated tests or additional live website crawls were run for this behavior change; configuration, syntax and migration consistency were checked.
