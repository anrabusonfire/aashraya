# Aashraya — Scraper Engine and Document Ingestion Implementation Plan

**For the coding agent.** Read Aashraya_Implementation_Plan.md and inspect the existing repository, Django models and migrations before implementation. This document extends that architecture; it does not replace the backend or redesign its scheme schema.

## 1. Objective and scope

Build a continuously operating document ingestion system for official Nepal government portals. It must discover notices and provisions, retrieve their actual text and attachments, extract readable Nepali/English text, and persist it in the existing PostgreSQL database along with official source provenance. It must support newly published notices, historical backfill, amendments and replacement documents.

The scraper is NOT the welfare-scheme AI model. It must collect all in-scope notices, including documents with no schemes. Do not classify on title keywords, infer eligibility, extract the 21 scheme fields, translate text, fabricate scheme JSON, run the fine-tuned model, or publish scheme records. The model will consume completed document versions later. The citizen frontend keeps reading only reviewed, approved schemes.

**Definition of done:** on a verified official source, discover notices on multiple listing pages, retrieve detail pages and attachments, extract text (including a scanned Nepali notice), store actual text and exact official URLs in PostgreSQL, and show results in an internal inspection view. A second unchanged crawl must not duplicate documents or versions; a changed attachment at the same URL must create a traceable new version. The scheduler continues without the frontend or AI service. Every discovered item has an observable processing outcome.

## 2. Initial sources and observed website patterns

Inspection of publicly rendered pages establishes the following patterns. It does not establish actual CSS selectors, file endpoints, robots permissions or OCR results. The coding agent must verify those from real HTTP/DOM fixtures.

| Stable source key | Listing seed | Observed layout |
|---|---|---|
| kapilvastu | https://kapilvastumun.gov.np/category/news-notice/ | Notice cards with linked titles, Nepali dates, pagination |
| banganga | https://bangangamun.gov.np/category/news-notice/ | Table with title, publication date/time, file type and action columns, pagination |
| krishnanagar | https://krishnanagarmun.gov.np/category/news-notice/ | Linked cards, Nepali dates, mixed kinds of notices |
| maharajgunj | https://maharajgunjmun.gov.np/category/news-notice/ | Linked cards, application notices and pagination |
| shivaraj | https://shivarajmun.gov.np/category/news-notice/ | Linked cards, mixed procurement and other notices |
| bijaynagar | https://bijaynagarmun.gov.np/category/news-notice/ | Linked cards, English interface dates and Nepali titles; repeated titles occur |
| mayadevi | https://mayadevimunkapilvastu.gov.np/category/news-notice/ | Supplied but inaccessible during web inspection; verify locally |
| shuddhodhan | https://shuddhodhanmunkapilvastu.gov.np/category/news-notice/ | Supplied but inaccessible during web inspection; verify locally |
| yasodhara | https://yasodharamun.gov.np/category/news-notice/ | Supplied but inaccessible during web inspection; verify locally |

Actual representative navigation observed:

- Kapilvastu detail: https://kapilvastumun.gov.np/content/85/notification-regarding-call-for-applications-for-national/
- Maharajgunj detail: https://maharajgunjmun.gov.np/content/36/boring-install/
- Bijaynagar detail: https://bijaynagarmun.gov.np/content/50/notice-regarding/
- Pagination: https://kapilvastumun.gov.np/category/news-notice/?page=2 and https://bangangamun.gov.np/category/news-notice/?page=2

Several accessible portals appear to share a similar MoFAGA template. Build a shared adapter for verified card layouts and a separate table-layout adapter for Banganga rather than nine duplicated scripts. Notice detail URLs shown above use a numeric content ID and slug; IDs are host-specific. Never assume every government portal uses this URL structure or the same CMS.

A rendered detail page may expose barely more than a title. Inspect its DOM for actual notice images, download buttons and embedded files. Do not declare success merely because a detail page returned 200 or a title was found; no specific attachment endpoint has been confirmed by this planning inspection.

### Mandatory onboarding checklist for each source

1. Inspect actual listing URL, robots.txt, terms, redirects, status, encoding and page structure. Confirm collection is permitted.
2. Identify scoped main listing container, row/card structure, title/date/action selectors, actual next links and explicit empty state. Verify page 2 and a representative older page.
3. Inspect 1–3 detail pages, including actual body, attachment download anchors, lazy images, iframe/object/embed and file action attributes. Confirm public endpoints rather than guessing them.
4. Record any required CDN host and narrow allowed path prefix from observed official pages. Do not blindly permit an entire CDN.
5. Capture sanitized realistic HTML fixtures (remove unnecessary personal data), document verified selectors, adapter version, date, supported formats and known limitations in docs/source_registry.md.
6. Register unverified sources as disabled/needs_verification. Retry from the developer's network if needed; do not substitute guessed domain or bypass access restrictions.
7. Test new adapter against fixtures before enabling periodic jobs.

In future, expand to approved federal, provincial and local sites. News/notice lists alone do not cover all provisions: also register verified Act, Rules, Procedure, Guidelines, Gazette, budget/annual programme and programme-detail categories where appropriate. A source can have many listings. No uncontrolled crawl across the entire internet.

## 3. System architecture

```mermaid
flowchart TD
 A[Source registry] --> B[Scheduler]
 B --> C[Durable crawl jobs]
 C --> D[Safe HTTP fetcher]
 D --> E[Listing adapters and pagination]
 E --> F[Discovered document identity]
 F --> G[Detail and attachment resolution]
 G --> H[Private archive and content manifest]
 H --> I[Format detection]
 I --> J[HTML or XML]
 I --> K[PDF native text plus OCR]
 I --> L[Word and images]
 J --> M[Ordered text blocks and tables]
 K --> M
 L --> M
 M --> N[Conservative cleaning and quality checks]
 N --> O[(PostgreSQL document versions)]
 O --> P[Staff inspection and retry]
 O -. ready document input .-> Q[Future fine-tuned welfare model]
 Q -. reviewed scheme publication .-> R[Existing catalogue]
```

Use separate processes for scheduling, HTTP fetch and CPU extraction. OCR failure or a slow PDF must not stall polling or the existing web API. Share the project's existing Django ORM and PostgreSQL database; no second production database.

| Component | Recommended implementation |
|---|---|
| Language/backend | Existing Python/Django version and Django migrations |
| Database | Existing PostgreSQL |
| HTTP | httpx or consistent existing HTTP library; conditional requests, streaming, deadlines |
| HTML/XML | BeautifulSoup + lxml with safe XML settings; feedparser for approved RSS/Atom |
| Browser fallback | Optional Playwright Chromium for permitted JS-rendered public pages |
| PDF | PyMuPDF for text/layout/rendering; pdfplumber for native tables |
| DOCX | python-docx; headless LibreOffice for legacy DOC or rendering fallback |
| OCR | Tesseract, pytesseract, Nepali + English language packs; Pillow, optional OpenCV |
| Tables/spreadsheets | DOM parser, pdfplumber; optional pandas/openpyxl for approved table files |
| Job queue | PostgreSQL table with short transaction claims and leases; reuse Celery/Redis if already present |
| Raw files | Private persistent disk volume locally, storage abstraction for object storage |
| Testing/inspection | pytest, Django test integration, PostgreSQL, Django admin and structured logs |

Use a pinned dependency lockfile and check licenses for intended commercial deployment (particularly PyMuPDF licensing; choose compliant alternative if necessary). Do not add an AI/model/GPU dependency. Use existing Celery infrastructure if one exists, rather than maintaining two queues. Exact commands in this plan are proposed interfaces to implement and document, not existing commands.

## 4. Suggested repository layout

Adapt to the actual project. Keep reusable services separate from Django web views.

```text
backend/
  apps/ingestion/             # extend existing ingestion module
    models.py
    admin.py
    migrations/
    adapters/
      base.py
      mofaga_cards.py
      mofaga_table.py
      generic_html.py
      feeds.py
    services/
      registry.py
      discovery.py
      fetcher.py
      ssrf_guard.py
      attachments.py
      archive.py
      versioning.py
      jobs.py
      scheduling.py
      normalization.py
      text_assembly.py
      quality.py
    extractors/
      base.py
      sniff.py
      html.py
      pdf.py
      word.py
      image.py
      tables.py
      ocr.py
    management/commands/
      seed_scraper_sources.py
      inspect_source.py
      scrape_source.py
      scraper_scheduler.py
      scraper_worker.py
      retry_scrape_jobs.py
      inspect_document.py
    tests/fixtures/
  config/scraper_sources.yaml
  docs/source_registry.md
  docs/scraper_runbook.md
  Dockerfile.scraper
  compose.yaml               # extend existing deployment
```

Adapters interpret layouts, fetcher owns transport, extractors operate on validated archived bytes, persistence service handles database identity/version transactions, and scheduler only queues work. No adapter directly writes scheme records or performs OCR.

## 5. Source registry and adapter contracts

Reuse source_websites and authorities. Add source_listings for multiple independently monitored categories per website. Stable source_key identifies an official host; stable listing key identifies a category. Upsert config idempotently; map authority via existing reference data. Publisher geography does not establish scheme eligibility geography.

Example configuration (selectors and asset allowlists intentionally pending verification):

```yaml
defaults:
  poll_interval_seconds: 1800
  incremental_min_pages: 2
  incremental_max_pages: 10
  backfill_max_pages_per_run: 10
  request_delay_seconds: 3
  max_concurrent_requests_per_host: 1
sources:
  - key: kapilvastu
    name: Kapilvastu Municipality
    base_url: https://kapilvastumun.gov.np/
    authority_key: null
    adapter: mofaga_cards
    status: needs_verification
    allowed_hosts: [kapilvastumun.gov.np]
    allowed_asset_hosts: []
    listings:
      - key: news_notice
        url: https://kapilvastumun.gov.np/category/news-notice/
        kind: notice
  - key: banganga
    name: Banganga Municipality
    base_url: https://bangangamun.gov.np/
    adapter: mofaga_table
    status: needs_verification
    allowed_hosts: [bangangamun.gov.np]
    allowed_asset_hosts: []
    listings:
      - key: news_notice
        url: https://bangangamun.gov.np/category/news-notice/
        kind: notice
```

Seed all nine from section 2. Configure the four other observed card sources with shared adapter after verification, final three with no assumed adapter. Staff can update intervals/limits, activate or disable sources, select known adapters and approve hosts. Selector overrides are validated data, not executable scripts.

Typed service contracts (illustrative Python):

```python
@dataclass(frozen=True)
class DiscoveredItem:
    listing_id: UUID
    listing_url: str
    detail_url: str | None
    direct_url: str | None
    external_id: str | None
    title: str | None
    publication_date_raw: str | None
    position: int
    attachment_hints: tuple[str, ...]

@dataclass(frozen=True)
class ListingResult:
    items: tuple[DiscoveredItem, ...]
    next_page_urls: tuple[str, ...]
    content_signature: str
    explicit_empty_state: bool
    warnings: tuple[str, ...]

@dataclass(frozen=True)
class AttachmentRef:
    url: str
    label: str | None
    order: int
    relation: str  # primary_document, annex, inline_image, supporting_file
    tag: str

@dataclass(frozen=True)
class DetailResult:
    canonical_url: str
    title: str | None
    published_raw: str | None
    modified_raw: str | None
    body_blocks: tuple["ContentBlock", ...]
    attachments: tuple[AttachmentRef, ...]
    warnings: tuple[str, ...]

class SiteAdapter(Protocol):
    def parse_listing(self, response, config) -> ListingResult: ...
    def parse_detail(self, response, config) -> DetailResult: ...
```

Adapter selection must be explicit. Generic adapter fallback still requires a verified scoped container; never use full body.get_text() and every link indiscriminately.

## 6. Discovery, pagination and monitoring

### Listing parser

- Scope to actual listing region, not site nav, ticker, footer or recommendations. Extract each notice's URL, title, date string, content ID (where verified), row position and attachment hints.
- Card sites: known /content/ numeric-ID pattern is a candidate only within relevant container. Deduplicate duplicate ticker/body links.
- Table sites: inspect each row and action element, not just linked titles. A direct download may be the actual notice with no dedicated detail page. Preserve listing context plus file URL and row ID where available.
- Follow actual next or numeric pagination links as observed; store visited normalized listing URLs and item-set signatures to detect loops. Stop at explicit end, budget or repeated page. Do not guess infinite pagination.
- Nepali page numbers may be displayed in Devanagari while target query is ASCII; use actual link.
- Distinguish valid empty state from unexpected zero items. A 200 with no expected selector or sudden zero is layout drift or failure, not success. Do not incorrectly advance checkpoint.
- Keep all in-scope notices, including administrative and non-welfare documents. Do not filter solely by keywords, date or title. Duplicate titles are not duplicate identity.
- For dynamic rendering first check authorized public data/feed; only use Playwright when needed and permitted. Enforce same outbound controls for every request, strict time budget, no login/forms/challenge evasion.

### Backfill and incremental algorithms

**Initial backfill:** fetch page 1 through 10 per run (configurable), durably upsert discovered items and enqueue document jobs. Persist continuation after discovery is committed. Continue older pages on subsequent runs until explicit archive end or staff-defined limit. New-publication checks remain high priority while backfill continues.

**Incremental monitoring:** poll first two pages every 30 minutes by default. If new identities appear or known overlap boundary is not reached, expand up to 10 pages. Stop after at least two pages and two consecutive pages with known identities/unchanged signatures only when known overlap exists. If maximum is reached without overlap, queue continuation/reconciliation instead of claiming full coverage. Do not rely on a global latest timestamp; notices can be backdated or reordered.

**Reconciliation:** daily revisit recent details (e.g. last 30 days / max 100 items in rolling batches), weekly sample older notices and rescan archive in chunks. Recheck attachments even if listing/detail did not change. Use ETag/Last-Modified where reliable and periodically perform allowed unconditional checks because servers may reuse validators or file URL. 304 on detail does not prove attachments unchanged.

**Scheduler:** persist per-listing next_poll_at, last attempt, last success, backoff and progress; run tick once per minute with jitter to spread requests. Due checks are durable, with one active run per listing/mode. Restart resumes.

Detection is near-real-time polling, not instant; 30-minute configured interval is a starting target subject to policy, backlog, site errors or publishing delay. Record measured lag when publication timestamp is confidently parsed.

### Identity and URL canonicalization

Resolve relative URL against final response URL. Normalize host case/default port/fragment. Preserve significant query values (content ID, pagination, language, file parameters); remove only verified tracking parameters. Respect same-scope validated canonical links; never trust arbitrary canonical tags.

Preferred identity:
1. Source-scoped verified external content ID.
2. Canonical detail URL.
3. Direct-file notice: stable item ID or normalized asset URL including significant query.
4. If no stable identity, deterministic source-scoped composite of stable URLs/row locator, flag ambiguity for review. Title alone never sufficient.

Maintain aliases for changed slugs and redirects. A source-scoped ID is unique only inside that source. Identical file bytes across two notices/sites may share storage but preserve every distinct source record. Near-duplicate text is advisory, never automatic merging/deletion.

## 7. Fetching, safety, attachment discovery and archive

### HTTP transport

- Descriptive user agent with real project contact; respect robots.txt, website terms, crawl limits and permission. Cache and refresh robots. If blocked/uncertain, surface to staff.
- Verified TLS by default. No disabled cert validation or automatic downgrade. Explicit reviewed exception if only insecure HTTP is available, with warning.
- Shared per-host limiter for all HTTP workers/browser/redirects, including CDN: default one concurrent request and 3 seconds between requests, slower if required; total HTTP concurrency start 4. Use shared rate state or one central fetcher.
- Connect timeout 10s, read 30s, overall 90s starting defaults. Stream downloads; limit size before and during read.
- Retry transient connection errors/408/429/5xx using exponential backoff + jitter, honor Retry-After seconds/date; example delays 30s, 2m, 10m, 30m, max five attempts. Circuit-break repeatedly failing source.
- Block/authorization/robots denial, unsafe URLs and unsupported formats need review rather than aggressive retry. 404/410 schedule later availability confirmation. 200 may be error or challenge; validate expected content.
- Store request/final URLs, redirect chain, status, MIME, bytes, timestamps, ETag, Last-Modified, response hash, duration/error. For 304 reference previous fetched body. No rotating IPs, stealth or CAPTCHA bypass.

### SSRF and untrusted documents (mandatory)

- Only HTTP(S), approved source host and explicitly verified asset host/path scope; reject userinfo, arbitrary ports, unsupported schemes and out-of-scope targets. Resolve all DNS addresses; reject internal/private/loopback/link-local/reserved/multicast, IPv4-mapped IPv6 and cloud metadata addresses. Validate every redirect; max five hops. Enforce egress policy or safe connection pinning to prevent DNS-rebinding while preserving TLS hostname verification.
- Browser fallback requests/subresources subject to the same allowed scope and network protections; no access to internal services. No cookies/credentials forwarded across hosts. Staff-only source onboarding/manual fetch; no arbitrary public URL endpoint.
- Initial ceilings HTML 5 MiB, file 40 MiB, PDF 200 pages, render 25 MP/page; configurable controlled overrides. Protect against ZIP/OOXML expansion, decompression bombs, excessive dimensions, malformed PDFs, XML external entities and directory traversal. Never execute macros or embedded scripts, or follow all URLs inside extracted documents.
- Untrusted parsing/OCR/LibreOffice in bounded, non-root isolated processing environment with no network, read-only source bytes, private temp directory, CPU/memory/time limits. No public raw HTML rendering or arbitrary iframe/SVG. Escaped inspection view and authorized downloads.
- Official pages may expose lists of applicants, identity numbers, addresses and disability/health information. Do not create citizen-level records. Limit raw text/assets to authorized staff/services, protect backups, redact logs, configure retention/takedown policy, flag sensitive content and hold for review before model handoff. Public source availability is not blanket permission to republish personal data.

### Attachment discovery

Inspect links and assets inside actual notice body or verified action row: href, src, srcset, data-src, iframe, object, embed, download action markup and permitted public viewer endpoints. Verify actual content instead of extension. Resolve relatives, approve observed CDN hosts. Exclude logos, nav images, icons, audio UI, unrelated gallery and navigation. Keep meaningful notice images, charts, annexes, application forms and tables. Prefer full-quality linked scan over thumbnail. If both body text and attachment exist, combine in original logical order; exact duplication may be removed from cleaned text while raw remains preserved.

Collect all ordered parts. Record each asset URL, parent document, type, label, order, status and relation. Missing part does not block every other part, but marks document incomplete/partial. A title-only page with unresolved document attachment must not be ready. Never invent download URLs.

### Original byte archive

Store exact raw HTML and original file bytes in private persistent disk/object storage through put_stream/open_read/exists interfaces. Stream into temporary file, SHA-256, atomic move or put, verify bytes/size. Content-addressed blob storage avoids duplicate bytes; do not overwrite historical originals. PostgreSQL stores actual extracted text, blob metadata, storage key and source URLs, not massive binary files.

Archive path example: /data/scraper/blobs/sha256/ab/<hash> . Keep raw HTML even if boilerplate ignored for content versioning. Orphan files after rollback are garbage-collected only after grace period and reference check. Backup DB and archive together. Retention should honor data minimization and preserve reviewed scheme evidence subject to authorized policy.

## 8. Extracting text from every supported document type

### Routing by actual content

Inspect MIME header, Content-Disposition filename, signature/magic bytes, archive container structure and actual response. URL extension alone is insufficient (PDF URL can return HTML error). Verify parsability. Encrypted PDF, password-protected archives, unsupported and malformed files get explicit status rather than being silently skipped.

| Format | First procedure | Fallback / detail |
|---|---|---|
| HTML | Parse actual article region, meaningful paragraphs/headings/lists/tables/links | JS rendering only if necessary and permitted; preserve document attachments |
| XML/RSS/Atom | Safe parser, item links, IDs, date and inline body | follow official detail links for complete text; no external entities |
| Text PDF | PyMuPDF text blocks/words and geometry | pdfplumber for appropriate native tables; detect broken mapping |
| Scanned PDF | Render affected pages then OCR | page-by-page, not blind whole-file OCR |
| Mixed PDF | Native regions + OCR for image/text regions on same page | merge reading order and avoid duplicate text layers |
| DOCX | python-docx document order, paragraphs/tables | safe LibreOffice PDF conversion for unsupported layout; embedded images |
| Legacy DOC | headless LibreOffice conversion in sandbox | python-docx cannot read .doc; flag conversion failure |
| Image PNG/JPG/TIFF/WebP | Decode safely, OCR meaningful notice images | orientation/deskew, multi-frame TIFF, image limits |
| HTML/PDF tables | preserve headers and row/column associations | scanned-table cell OCR, flag uncertain grid |
| CSV/XLSX | optional approved files; sheet/row names and values | no formula execution; bounds on decompression/cells |
| Other | record unsupported, optionally archive within policy | add extractor later |

### HTML extraction

Use source-specific main-body selectors verified in fixtures. Preserve paragraphs, headings, numbered legal clauses, list nesting, meaningful link labels and literal URLs, meaningful tables and caption context. Exclude nav, scripts/styles, audio-player elements, cookie banners, unrelated headers/footers and ticker from assembled document. Do not lose actual official letterhead, dates, signing authority or conditional clauses in the content itself. Parse merged table cells and header associations; pandas alone may lose context. Detail text plus scanned annex must be both extracted. Do not fetch links embedded in legal text except explicitly verified attachment links.

### PDF algorithm: page-level and region-aware

1. Open validated local bytes, check page count and encryption, cap resource use. Work page-by-page so a 100-page guideline is not loaded as 100 high-resolution images at once.
2. Extract native text/words/blocks and bounding boxes. Assess meaningful Unicode letters and numbers, replacement characters, repetition, text length and page geometry. A native page number over a full-page scan is not a useful text layer. A valid brief clause may have few characters. No universal minimum-length threshold is sufficient.
3. Locate image regions and full-page scans. Render full page if native text absent or unusable; if a good native layer covers only part, OCR image regions likely to contain text rather than every decorative photo. A good existing searchable scan text layer must not be duplicated.
4. Start rendering ~300 DPI, limit pixels per image. Correct orientation and skew when necessary; use grayscale, contrast or adaptive thresholding only after evaluating effect on Devanagari strokes. Preserve original untouched.
5. Run Tesseract nep+eng, capture words, bounding boxes and confidences. Choose PSM appropriate to layout (e.g. 6 uniform block, 3 general automatic segmentation) after fixture tests. If a legacy font such as Preeti has unusable Unicode mapping, try visual OCR or verified font mapping while retaining original, and flag uncertainty.
6. Native tables: detect table bounds with pdfplumber/PyMuPDF and serialize headers/rows/cells. Scanned tables: OCR cell regions when grid/layout confidence supports it. If structure uncertain, preserve reliable text order with warning; never invent columns or values.
7. Merge native/OCR/table blocks by page and geometry. Remove overlapping duplicate text only after text/position check. Replace duplicate table-region text in assembled output with structured table once; raw blocks retained. Keep legal numbering and reading order for multi-column text. Flag uncertain order.
8. Store each page result, warning, method, OCR language, engine/settings version, confidence, page size and offsets. Missing/failing page yields partial document.
9. For large documents, use page batches and continuation; do not truncate text and mark complete. Oversized/encrypted/malformed records are visible to staff.

### Devanagari OCR

Install Tesseract plus Nepali and English traineddata. Example Debian/Ubuntu system packages (confirm availability in chosen base image):

```bash
apt-get update
apt-get install -y tesseract-ocr tesseract-ocr-nep tesseract-ocr-eng libreoffice-writer
tesseract --list-langs
```

Worker startup health check must assert nep and eng installed. Install compatible Devanagari fonts for rendering Word/PDF. Use pytesseract image_to_data to capture token confidences and boxes; confidence is a diagnostic, not calibrated factual probability. Try alternate preprocessing only when quality low; preserve original and review suspicious outputs. OCR may misread matras, zeroes, numerals, negations, monetary amounts, dates, handwriting or faded scans. Never promise perfect recognition. Benchmark on manually transcribed printed Nepali/mixed-language pages including low quality and tables.

### Word files and ancillary table data

Iterate DOCX paragraphs and tables in document order, including nested tables and relevant headers/footers. Preserve hyperlinks and numbering. Embedded image relationships must resolve locally; OCR meaningful document images near anchor. Text boxes/floating objects/footnotes may need PDF rendering fallback; record conversion and review flags. Legacy OLE DOC requires conversion; no macros or external content fetching. Converted PDF is derived, not official original.

For HTML/PDF tables preserve row identity, all actual cell values, header units and merged cells where reliable. Store structured cells as metadata and deterministic text representation. Use pipes or explicit header:value lines; escape delimiters. For CSV/XLSX only explicitly configured source attachments, preserve sheet names and row headers, bound sizes and never evaluate macros/formulas. Formula-only value unknown should remain flagged.

## 9. Preprocessing and readiness

### Ordered extractor output

Each extractor produces ordered content blocks with provenance rather than just a string. Suggested DTO:

```json
{
  "asset_id": "<uuid>",
  "page_number": 1,
  "block_index": 4,
  "kind": "paragraph",
  "method": "ocr",
  "text": "निवेदन पेश गर्ने अन्तिम मिति ...",
  "bbox": [35.0, 110.0, 480.0, 152.0],
  "coordinate_space": "pdf_points",
  "ocr_confidence": 81.2,
  "warnings": []
}
```

Page number and bbox may be null for HTML; use DOM locator/block order. Image coordinates use explicit pixel space. Tables contain cells, headers and optional span metadata. Preserve raw blocks, cleaned variant and source mapping.

### Store both text variants in DB

- raw_extracted_text: relevant extracted words/blocks in order with page/attachment boundaries, original spelling/numerals/dates preserved. Separate raw HTML/original files remain archived.
- cleaned_text: deterministic model-ready text, conservative cleaning: Unicode NFC, normalized line endings, remove NUL/BOM/control noise where safe, obvious broken whitespace and verified site boilerplate; preserve meaningful line breaks, headings, legal clauses, dates/calendars, currency, units, negations, numeric formats, URLs, punctuation and Nepali matras/meaningful joiners. Do not translate, summarize, silently fix OCR numbers or spellings, invent missing data, convert dates in text, or remove the actual notice letterhead.

Suggested assembly:

```text
[NOTICE PAGE]
<actual observed heading>
<meaningful body text>

[ATTACHMENT 1: official filename]
[PAGE 1]
<actual extracted text>

[PAGE 2]
<actual extracted text>

[ATTACHMENT 2: annex filename]
...
```

Generated markers are engine metadata, not source evidence. Keep mappings from exact assembled text character offsets to asset/page/block; generated separator spans separately marked. Never inject inferred issuer/date. Use actual body/title, metadata separately. Remove only demonstrably duplicate whole blocks, never legitimate repeated legal provisions. Future model evidence is matched against exact document_text passed to it and linked back to original asset/page.

### Quality checks and readiness states

Evaluate completeness of all relevant parts, actual meaningful text, expected content, script/encoding, OCR confidences, reading order and table uncertainty. Thresholds configured/calibrated on fixture evaluations; do not use confidence alone to assert facts. A valid short notice can pass; body equal only to heading or unresolved attachment cannot.

- pending / processing: durable workflow in progress.
- ready: all required parts retrieved/extracted, substantive text, no known missing material, checks passed.
- needs_review: usable content but OCR/font/order/table/privacy concerns.
- partial: one or more required parts/pages missing or failed.
- failed: no usable content after attempts.
- unsupported: detected unsupported/encrypted format.

Separate readiness from source availability. Future model consumes only approved ready versions by default; reviewed partial material explicitly marked incomplete must not be presented as complete. Do not use classification or scheme relevance as extraction quality criteria.

## 10. PostgreSQL schema and migration plan

Inspect actual migrations first. The previous Aashraya implementation plan already specified source_websites, source_documents, document_versions, scheme_sources and scheme_evidence. Reuse them. If repository names/types differ, adapt by explicit migrations and document mapping. No second scheme database, no duplicate source tables.

### Existing tables to extend

| Table | Fields / changes |
|---|---|
| authorities | Existing institution/geography reference. Publisher not inferred scheme issuer. |
| source_websites | Existing id, authority_id, website_name, base_url, notice_listing_url, is_active, interval, last checked/success. Add stable unique source_key, adapter/config/version, verification and health state, approved hosts/policy. |
| source_documents | Existing UUID, website FK, document_title, source_page_url, direct_document_url, official_reference, document_type, file_type, publication date/raw, first discovered/last seen, source_status, is_demo. Add source-scoped external_identity, original/canonical URL, last_fetch_at, latest version/last ready version pointer where useful. Preserve manual entries with nullable website. |
| document_versions | Existing UUID, document_id, version_number, content_hash, archive_storage_key, raw_extracted_text, cleaned_text, extraction_method, language_detected, fetched_at, created_at. Add status, source bundle manifest/hash algorithm version, text_sha256, extractor/version/config hash, reason, quality flags/warnings, completed_at, mapping. Ready revisions immutable. |
| scheme_sources and scheme_evidence | Already reference exact document version; keep unchanged. Scraper does not create scheme rows or publish anything. |

The actual extracted text must be persisted in document_versions.raw_extracted_text and document_versions.cleaned_text. Not merely files on disk, model JSON, titles or links.

### Additional ingestion tables

| Table | Required logical fields |
|---|---|
| source_listings | UUID, source_website_id, stable key, listing_url, kind, adapter/config, enabled, interval, next_poll_at, last_attempt_at, last_success_at, backfill_cursor/complete, signature/checkpoint, health, created/updated. |
| source_document_listings | document FK, listing FK, first/last seen, listing-title/date raw, last_position, discovered URL; unique pair. Many categories may refer to one notice. |
| source_url_aliases | website FK, document FK, normalized URL, first/last seen, reason; unique within source. |
| scrape_runs | UUID, website/listing FK, mode incremental/backfill/reconcile/manual, start/end, status, pages attempted/succeeded, found/new/updated/unchanged counts, error/warnings, checkpoint, correlation ID. |
| scrape_jobs | UUID, run FK optional, job_type, source/document/version/asset references, idempotency_key, status, priority, available_at, attempts/max_attempts, lease_token/until, heartbeat_at, error code/message, timestamps. |
| fetch_observations | UUID, run/job FK, request/final URL, redirect chain summary, fetch kind, HTTP status/result, MIME, length, ETag/Last-Modified, response hash, checked_at, duration, blob FK nullable. 304 links previous body. |
| archive_blobs | SHA-256 unique, storage_key, byte_size, detected media type, created_at, integrity state. |
| document_assets | UUID, document_version FK, blob FK nullable on failure, stable asset slot/order, relation, original/final URL, filename, MIME, label, status, observation FK, error. |
| document_blocks | UUID, asset FK, page_number nullable, sequence_index, block_kind, raw/cleaned text, extraction method, bbox/coordinate space, OCR confidence, tables/cells JSONB, source locator, cleaned text start/end nullable, warnings. |
| document_extraction_attempts | UUID, version FK, attempt number, extractor/config version, start/end, status/errors/stats, text hashes, derived asset refs. Preserve attempts on reprocessing. |

Use existing durable queue if available instead of duplicate scrape_jobs. Prior plan's model-side extraction_jobs, extraction_candidates and review_logs remain deferred unless already implemented. Staff actions audited.

### Constraints and indexes

- UUID PKs consistent with existing schema, FK integrity. UTC timezone-aware timestamps; display Asia/Kathmandu.
- Unique source_website + external_identity when non-null, confirmed URL alias uniqueness per source, source website + listing key, document + version_number, listing/document pair, blob hash, asset slot per version, block order per asset, stable idempotency job key. Prevent two active jobs for same logical task.
- Index enabled/next_poll_at, runnable jobs/status/available_at/priority, expired leases, website/document last_seen, document/version, status/created_at, publication date, content hash and URLs.
- Reference-safe retention: preserve reviewed version and asset evidence; no automatic cascade deletion of published evidence. Explicit audited retention/takedown decision.
- Unknown date remains null with exact publication_date_raw. Support Nepali month names and numerals, English/A.D. strings; parse only with verified calendar rules. Use a tested B.S. calendar conversion if needed for indexing; do not guess. Publication versus fetch/discovery dates distinct.
- Source availability available/unavailable/removed/unknown; errors distinguish blocked and temporary failures. Scheme expiry is separate and not determined by scraper.

### Content identity, change detection and idempotency

Distinguish:
1. Raw blob SHA-256 of exact original bytes per file/page response.
2. Bundle content hash of deterministic, versioned manifest containing meaningful notice title/body/date and ordered source attachments/content hashes. Exclude dynamic site chrome, analytics, timestamps of fetching and volatile signed URL tokens. Include actual meaningful edited body, added/removed/replaced file bytes and relevant order. Incomplete asset fetch is explicit unknown/missing, not confirmed publisher removal.
3. Text SHA-256 of exact UTF-8 cleaned_text (future model idempotency/evidence).

Manifest serialization deterministic and algorithm version stored. Preserve all original URLs in manifest, even when bytes shared; identity hash excludes volatile URL components only after verification. Use document_id plus bundle identity for deduplication within that notice, not across sites.

- Discovery upsert by locked/unique canonical identity; fetch outside DB lock.
- After manifest resolution allocate/resume staging document version transactionally with monotonically increasing number and reason initial/source_changed/extraction_revision/completed_partial. Reuse equivalent prior ready version if unchanged. Race protected by per-document lock and idempotency.
- Associate archived assets and block artifacts; stage pending/processing. Never let readers see ready status before all text and metadata committed.
- Finalize text, hash, warnings, mapping, status, pointer to latest ready in one transaction. Partial/failed observation does not replace last-known-good version.
- Same URL/bytes => observation updates only. Same title distinct identity => separate records. Same URL with changed substantive body/file => new version. Different official sites same bytes => shared blob, independent origin.
- Reprocessing with improved OCR is not evidence of government amendment. Preserve attempt; if corrected input approved, create immutable extraction_revision with same source bundle hash and new extractor/version/text hash, or reuse ready version if unchanged.
- Listing disappearance is not removal (pagination/backdating). Confirm via repeated detail checks or explicit publisher withdrawal, retain archived source history. Never mark related scheme expired because source is offline.

## 11. Durable scheduler and workers

Use PostgreSQL queue MVP unless existing Celery infrastructure serves the same purpose. Scheduler inserts unique due work transactionally. Workers claim eligible queued/retry jobs via short transaction (select_for_update(skip_locked=True)), set lease token/expiry, commit BEFORE network/CPU work. Heartbeat long jobs; reaper requeues expired leases with backoff; matching lease token required at completion so stale workers cannot finalize. Attempts bounded; errors and dead-letter jobs inspected/retried manually. Work is at least once, finalization idempotent. Do not hold database row lock during downloads/OCR.

Job types:
- scan_listing (pages, discovery, checkpoint)
- fetch_document (detail, attachment enumeration)
- fetch_asset (validated download and blob archival)
- assemble_version (manifest after asset outcomes)
- extract_asset (CPU worker; PDF pages batches if needed)
- finalize_version (text assembly, quality, DB commit)
- recheck_document (periodic details/attachments)
- review_reprocess (explicit staff re-extraction).

Queue downstream job in same transaction as upstream state or transactional outbox; periodic reconciler finds stuck states. Run discovery success separate from extraction completion. A successful listing scan does not mean all documents are ready. Bound HTTP request count/bytes, CPU and OCR concurrency (start 1–2 workers), timeouts and per-source jobs. Source failure must not stall others. Clean DB connections in persistent commands, gracefully stop and recover leases.

Error codes e.g. ROBOTS_DENIED, ACCESS_BLOCKED, UNSAFE_URL, HTTP_TIMEOUT, RATE_LIMITED, LISTING_LAYOUT_DRIFT, PAGINATION_LOOP, ATTACHMENT_NOT_FOUND, CONTENT_TYPE_MISMATCH, UNSUPPORTED_FORMAT, ENCRYPTED_PDF, OCR_LANG_MISSING, OCR_LOW_QUALITY, PAGE_LIMIT, TABLE_UNCERTAIN, PRIVACY_REVIEW_REQUIRED, STORAGE_FAILURE, DB_CONFLICT. Track retryable/permanent category and sanitized details.

## 12. Exact handoff boundary for future model

This engine's output is a source document version, not a scheme object. Implement internal ORM/query service get_ready_document(version_id) and iter_ready_documents(cursor, limit); optional staff-only JSONL input export. No public inference or raw document endpoint. Later authenticated model worker uses version ID + text hash + model/version/schema for idempotency. Do not truncate stored text to model context window; future model pipeline handles chunking/merging with page offsets.

Example proposed internal DTO:

```json
{
  "schema_version": "scraped-document-v1",
  "document_id": "<uuid>",
  "document_version_id": "<uuid>",
  "source": {
    "authority_id": null,
    "source_website_id": "<uuid>",
    "document_title": "<actual title>",
    "source_page_url": "<actual notice URL or listing context>",
    "direct_document_url": null,
    "publication_date_raw": null,
    "official_reference": null,
    "file_type": "mixed",
    "content_sha256": "<bundle SHA-256>",
    "fetched_at": "<UTC timestamp>",
    "archive_storage_key": null
  },
  "document_text": "<exact cleaned_text in database>",
  "text_sha256": "<SHA-256 of exact UTF-8 document_text>",
  "extraction_status": "ready",
  "extractor_version": "<identifier>",
  "language_detected": "ne+en",
  "quality_flags": [],
  "assets": [
    {
      "asset_id": "<uuid>",
      "source_url": "<actual file URL>",
      "sha256": "<original bytes SHA-256>",
      "page_count": 2
    }
  ]
}
```

This feeds prior architecture's welfare-extraction-v1 envelope, whose bilingual output arrays and finalized 21 keys remain unchanged. Model will use exact document_text and produce English/Nepali data later; use exact existing source document/version IDs rather than insert duplicate provenance. Source metadata comes from scraper, never model guesses. Future approved scheme_versions link through scheme_sources/document_version and scheme_evidence, enabling View at source. The original detail URL is preferred, with direct document/annex links where appropriate; source link is not automatically an application URL. If source inaccessible later, label it accordingly and retain approved archived evidence subject to retention.

## 13. Staff operations and quality dashboard

Use Django admin initially; no public frontend changes required.

- Sources: verification/policy, adapter, active status, last attempt/success, next scheduled, backfill cursor, errors, coverage counters. Staff can disable instantly, verify/activate after policy review, adjust limits, trigger controlled scan.
- Runs/jobs: page counters, discovered/new/updated/unchanged records, processing backlog, errors, retry/lease states.
- Documents: filters by source, type, date, status; title and exact source URLs, raw publication date, first/last seen, version history.
- Version details: raw text, cleaned text, original asset metadata, page/region warning, confidence, hash, old/new diff. Restricted archive access and escaped text. Do not publicly expose beneficiary lists or raw OCR.
- Controlled retry/re-extract from archived version; quality approval or restricted hold. No direct overwrite of immutable existing model-input history.
- Structured logs: run/job/source IDs, stage/error code, duration, status, bytes/pages/count; never full raw text, personal data or secret query tokens.
- Alert counters for repeated failure >=3, unexpected empty listings, stale last success beyond ~2 polling intervals with tolerance, oldest pending job, low storage, missing language pack, 429, OCR/unsupported backlog. Record coverage uncertainty.

## 14. Deployment and operational commands

Extend existing Docker Compose. Services: existing db and backend, scraper-scheduler, scraper-fetch-worker, scraper-extract-worker and optional egress-restricted Playwright process. Fetch worker network access only approved sites; parser subprocess/container no network. Bound CPU/memory for OCR so web API is responsive. Shared private archive volume; backup/restore DB and archive together, test blob hash integrity. Use actual project dependency pins, migrations before worker startup, restart health checks, graceful shutdown. No public worker ports.

Suggested env defaults:

```dotenv
SCRAPER_ENABLED=false
SCRAPER_USER_AGENT=AashrayaBot/0.1 (+configure-real-project-contact)
SCRAPER_POLL_SECONDS=1800
SCRAPER_REQUEST_DELAY_SECONDS=3
SCRAPER_HTTP_CONCURRENCY=4
SCRAPER_PER_HOST_CONCURRENCY=1
SCRAPER_CONNECT_TIMEOUT_SECONDS=10
SCRAPER_READ_TIMEOUT_SECONDS=30
SCRAPER_REQUEST_DEADLINE_SECONDS=90
SCRAPER_MAX_HTML_BYTES=5242880
SCRAPER_MAX_FILE_BYTES=41943040
SCRAPER_MAX_PDF_PAGES=200
SCRAPER_OCR_LANGS=nep+eng
SCRAPER_OCR_DPI=300
SCRAPER_OCR_WORKERS=1
SCRAPER_ARCHIVE_ROOT=/data/scraper
SCRAPER_BROWSER_FALLBACK=false
```

Agent must implement working equivalents of these commands, documenting syntax in README:

```bash
python manage.py migrate
python manage.py seed_scraper_sources --dry-run
python manage.py seed_scraper_sources --apply
python manage.py inspect_source --key kapilvastu --listing news_notice
python manage.py scrape_source --key kapilvastu --mode incremental --max-pages 2
python manage.py scrape_source --key kapilvastu --mode backfill --max-pages 10
python manage.py scraper_scheduler
python manage.py scraper_worker --queue fetch
python manage.py scraper_worker --queue extract
python manage.py inspect_document --id <document-uuid>
python manage.py retry_scrape_jobs --source kapilvastu --limit 10
```

Dry-run inspection not activate sources or alter live schemes. Use fresh local/dev DB for smoke testing where possible. No fake published data. Run verified live checks under policy and low limits; offline tests by default, not reliant on government uptime.

## 15. Tests and acceptance

### Unit and integration fixtures

- Shared card, table, English and Nepali date formats, ticker duplication, duplicate title distinct content IDs, missing dates, pagination/loop, legitimate empty and unexpected empty.
- Direct-file-only row, detail body with lazy/embedded image, HTML plus multiple PDF annexes, title-only missing attachment, redirects, verified same-scope asset, out-of-scope rejection, URL query identity.
- Native PDF, scanned Nepali PDF, mixed pages, mixed same-page regions, table with headers/merged cells, corrupted font, rotated scan, DOCX table + images, legacy DOC, encrypted PDF, malformed files, wrong MIME, large files.
- Exact legal clauses, numeric strings, units, negations, Nepali matras, date calendars, links and table context preserved. Test source offsets and text SHA-256.
- Retry/Retry-After, blocked robots, stale lease and concurrent claims, redirect SSRF/address protections, pixel/zip limits, parser isolation and privacy flags.
- Idempotency: unchanged URL/bytes, replaced attachment same URL, edited body, same title distinct notices, shared bytes across websites, stale versions, reprocessing, confirmed deletion vs pagination.
- Existing app regression tests continue to pass without scraper or model.

| Release acceptance scenario | Evidence required |
|---|---|
| First crawl | Known expected notice IDs and all asset links in DB, traceable origins. |
| Repeat unchanged | No additional identity/content version, updated observation timestamps. |
| New notice or backdated item | Detected with overlap/reconciliation, not timestamp-only. |
| File replacement | New version with both original byte hashes preserved. |
| Missing asset | Partial/failed and visible error; not silently ready. |
| Nepali scan | Extracted readable Nepali text, per-page metadata, compare manually transcribed sample. |
| Mixed document | Native + OCR ordered without duplication; missing parts flagged. |
| Template change | Unexpected zero alerts; checkpoint not falsely advanced. |
| Restart/crash | Resume pending jobs, recover expired lease; no duplicate version with two workers. |
| Model handoff | Return exact ready text, version ID, URLs and text SHA-256; no scheme generation. |
| Existing app | Catalogue/auth/bookmarks/source behavior unchanged. |

Create a small representative hand-transcribed evaluation set (~20 pages including scans, mixed fonts, tables, amounts and dates). Measure character error rate and critical numeral/date/negation preservation; record observed outcomes and calibrate readiness thresholds. Compare first two permitted live listing pages manually with discovery set. Do not overclaim OCR accuracy, source coverage or real-time SLA.

## 16. Seven-day implementation order

| Day | Work and outcome |
|---|---|
| 1 | Inspect repo, verify source sample/policy, registry/migrations, secure HTTP and fixtures. |
| 2 | Shared card/table adapters, pagination, identity, discovery, durable jobs, attachment routing. |
| 3 | Archive, type detection, HTML/native PDF, real provenance and text committed to DB. |
| 4 | Nepali OCR, mixed region/page PDF, image/DOCX/table support, sandbox legacy DOC fallback. |
| 5 | Periodic scheduler, retries/leases, backfill continuation, reconciliation, dedup and revisions. |
| 6 | Staff dashboard, quality checks, exact model input DTO, automated tests. |
| 7 | Verified low-rate live smoke checks, regression, performance/coverage report, demo/runbook. |

If time tight: prioritize one verified card portal + Banganga table with HTML, native PDF and scanned Nepali PDF end-to-end; then add verified sites through shared adapters. Mark advanced scanned-table/legacy DOC limitations clearly until tested. Better a handful of reliably supported sources than hundreds of silent failures.

## 17. Required final artifacts

- Implemented scraper source registry and verified adapters, all nine seed URLs recorded with truthful statuses.
- Migrations, durable scheduler and workers, HTTP/asset/archive modules, extractors and ready text storage.
- Actual database examples demonstrating official source page/direct URLs, document title, publication metadata, text, versions and file provenance.
- Quality dashboard and controlled retry/reprocess operations.
- Internal model-ready input service and tests independent of fine-tuned model.
- Automated tests with sanitized fixtures, measured live verification/limitations and OCR evaluation.
- Deployment instructions, environment example, README and runbook, recovery/backup and privacy policies.
- Demonstrate actual permitted notice discovery → file retrieval → OCR/native extraction → PostgreSQL text + source → idempotent repeat. Do not substitute synthetic schemes or claim all sites work without verification.

## 18. Reference and verification notes

The official listing URLs and concrete detail/pagination URLs in section 2 are the primary observed examples. Three supplied URLs could not be accessed by the planning web inspection. Actual CSS/DOM selectors, permissions, attachment endpoints, direct HTTP behavior, file parsing and OCR are not tested by this specification.

Official implementation references (verify against installed versions):
- Django row-lock API: https://docs.djangoproject.com/en/dev/ref/models/querysets/#select-for-update
- Tesseract installation: https://tesseract-ocr.github.io/tessdoc/Installation.html
- Tesseract language data: https://github.com/tesseract-ocr/tessdata
- PyMuPDF: https://pymupdf.readthedocs.io/
- pdfplumber: https://github.com/jsvine/pdfplumber
- python-docx: https://python-docx.readthedocs.io/
- Playwright Python: https://playwright.dev/python/
- Robots exclusion specification: https://www.rfc-editor.org/rfc/rfc9309

These are implementation references, not claims of completed implementation.

**Final instruction:** Build the real document ingestion engine with reusable adapters, verified source scopes, durable jobs, faithful extracted text and exact official-source provenance. Do not wait for the fine-tuned model or change the bilingual scheme schema. Preserve originals, uncertainties, immutable version history and model-ready text. Integrate with existing Django/PostgreSQL rather than inventing a parallel app. Test real permitted examples and report any source that cannot be supported honestly.
