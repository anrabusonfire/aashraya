# URL-only website setup

Current prototype behavior: [Automatic one-time ingestion](one-time-ingestion.md). New websites are ingested on addition/startup; periodic polling and revisits are disabled.


## Normal administration

Start the application using `start-local.ps1`, open `/admin/`, choose **Manage websites → Add website**, enter a homepage or publication-section URL and click **Add Website**. There is only one input on the add form.

The website is saved immediately and a durable background setup job is queued. The next screen refreshes its progress without discarding edits. It shows the detected sections and sample counts; Inspection details contains the checks, sample text previews, attachment hashes and failure reasons. Original sample responses are in the private archive/observations. No schemes are generated or published.

Setup states:

| State | Meaning / action |
|---|---|
| Queued / Discovering / Verifying | Background work is in progress. |
| Active | The discovered, verified sections are enabled for their one-time initial crawl and extraction. |
| Needs policy | Technical detection passed, but access permissions need clarification. Read the reported issue, confirm actual permission under Access clarification, record the basis and save. Setup runs again. |
| Needs help | Detection, pagination or sample extraction could not pass. Inspect the report, retry after a temporary issue, or use Advanced settings for manual repair. |
| Blocked | Access/robots exclusion or URL safety checks prevent collection. Do not bypass an access challenge or robots exclusion. |
| Paused / Disabled | An administrator has stopped crawling/setup. |

At startup, unprocessed website entries are picked up automatically. Explicit disabled/blocked sources and verified sources that were paused remain paused. Use **Retry automatic discovery and verification** to retry a failed setup.

## Discovery and technical checks

- Defaults: generated name and unique crawler identifier, three-second request spacing; no periodic polling. Robots crawl delays can increase spacing.
- Same-origin English/Nepali navigation and publication links identify notices, laws, acts, regulations, directives, circulars, downloads and publications. A bounded sitemap fallback is available. This is structural section discovery, not welfare-keyword filtering of individual notices.
- MoFAGA card/table patterns are tried first. CMS signals identify WordPress, Drupal or Joomla where present; repeated DOM rows/cards, headings, dates and links provide a generic adapter for other HTML layouts. CMS identity is best effort; technical parsing determines acceptance.
- Each discovered section keeps its own adapter/selectors, so legal pages and notice tables can coexist on one website. The engine checks two detail samples where available, listing/detail title correspondence, actual next-page behavior and sample text extraction.
- Plain webpage text is supported without a document attachment. Native PDFs, scanned PDFs/images and DOCX use the existing extraction pipeline. A successful OCR extraction is still unreviewed text; automatic enrollment does not certify dates, amounts or legal wording.
- External document locations are inferred only from actual links/embeds. TLS, public DNS address checks, pinned requests, robots and content signatures are checked before a narrow directory is stored. Arbitrary external navigation and CDN root scopes are not approved. New external document directories encountered later on an active automatically enrolled source use the same validation.
- Default setup budget: 28 top-level inspection requests, six verified sections, two detail samples per section, at most two optional AI calls over a setup job's retries. Robots requests/redirect hops are additional and independently bounded by the shared fetcher. Results explicitly record bounded/partial discovery; the engine does not claim it found every page on the domain.

## Access decisions

Every request obeys the runtime robots rules. When a robots file is available and permits inspection, readable linked terms are inspected for conflicting automated-access restrictions. The engine can approve access automatically when those checks have no unresolved issue. In this prototype, absent robots or unreadable terms alone do not require a manual note. Explicit access restrictions remain reported; production defaults retain stricter review. A prior automatic assessment is not treated as an administrator permission override on subsequent runs.

An administrator's explicit access confirmation is audited with actor/time/notes. It does not bypass robots exclusions, authentication or challenges. These are access checks, not legal certification, a republication license or permission to publish personal information. Text/model review and scheme publication remain separate.

## Optional AI fallback

DOM detection works without an AI subscription or API key. When it fails, the engine can ask a globally configured chat-completions-compatible selector service. Configure these **once for the deployment**, not per website:

```dotenv
SCRAPER_AI_ENDPOINT=https://your-provider.example/v1/chat/completions
SCRAPER_AI_MODEL=your-selector-model
SCRAPER_AI_API_KEY=your-provider-key
SCRAPER_AI_ENABLED=true
```

A local endpoint on loopback can use HTTP; other endpoints require HTTPS. No provider credentials are bundled and no paid calls were made during development. If no endpoint/model is configured, unfamiliar layouts that cannot be inferred are reported as needing help. API failures do not enable a source.

The fallback receives bounded DOM structure with visible text replaced by structural placeholders, link paths without hosts/queries, and no forms/scripts/event handlers. It returns only whitelisted, length-limited CSS selector strings. Suggestions must work on the actual pages and pass the same sample checks. A model cannot authorize access, add hosting domains, execute code or publish schemes. The total allowance is two calls per setup attempt record, including retries.

## Automatic services

On Windows, `start-local.ps1` applies migrations, configures the bundled Tesseract paths and starts the backend. The actual serving process starts one supervised website-intake worker, fetch worker, extraction worker and parser. A workspace lock prevents duplicate local supervisors; failed children restart with backoff. Logs are `.local/scraper-*.log`, with a runtime heartbeat in `.local/scraper-services.json`. Stopping the backend stops its managed children; durable jobs survive restart.

Native `python backend/manage.py runserver` also uses this supervisor by default. Set `SCRAPER_ENABLED=false` for a global pause or `SCRAPER_AUTOSTART=false` when running independently managed workers. Native parser IPC has no database secrets but does not provide the OS isolation of the networkless Docker parser; its extracted text retains the local-isolation review flag.

`docker compose up --build -d` now starts the four scraper containers without a profile flag. Database workers wait for backend migrations/health. The parser retains `network_mode: none`, a read-only filesystem/archive, no database secrets and resource limits. Production WSGI imports do not launch worker children inside web workers; Compose manages them separately. Existing `.env` files explicitly containing `SCRAPER_ENABLED=false` must be changed to true to enable collection.

Restart an already-running backend once after installing this update. The startup script does not kill an unknown process already using port 8000.

## Observed operation and limits

The local database migration is applied. One bounded real Banganga enrollment discovered its notice section from the homepage, selected `mofaga_table`, found six first-page notices, checked the actual next page and extracted two sample PDFs. It used seven top-level requests, one section and no AI calls; one PDF needed OCR. Access used the prior recorded administrator review because robots returned 404. That historical enrollment enabled the source and queued an initial scan; the current one-time ingestion flow replaces its former scheduling behavior. Sanitized metadata: [automatic-enrollment-verification.json](automatic-enrollment-verification.json).

No automated tests were written or run. Django/system configuration, Python/PowerShell syntax and Compose YAML are checked. Docker execution, optional AI-provider calls, broad cross-CMS coverage and production supervisor failover remain unexercised. JavaScript-only content, authenticated portals, CAPTCHA/challenge handling, legacy DOC and spreadsheets can require intervention. Bounded technical sampling is not a guarantee of complete discovery or factual OCR accuracy.
