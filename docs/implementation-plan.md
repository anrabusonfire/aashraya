# Aashraya (आश्रय) — Frontend & Backend Implementation Plan

**Handoff specification for the development agent**  
**Scope:** Complete working web application, database, authentication, scheme catalogue, discovery, recommendations, details, bookmarks, profile, bilingual UI, source provenance and expiry tracking.  
**Deferred:** Website monitoring, scraping, OCR, document preprocessing, fine-tuned model inference, automated extraction and automated reconciliation.  
**Design reference:** `Aashraya_Redesigned.html` (provided separately). Use it for the visual language and interaction patterns, NOT as the production application's codebase or factual scheme database.

---

## 1. Mission and non-negotiable product requirements

Aashraya is a Nepali government welfare scheme discovery platform. It gathers welfare information in one place and makes it easy to discover, search, understand and access benefits from federal, provincial and local authorities. It is an independent discovery service, not an official application or adjudication system.

The core user journey is:

1. Create an account and complete a profile.
2. Arrive at **Discover & Explore**.
3. See a **Recommended for you** section above the full scheme catalogue. Recommendations are based on one or more matches: geographical coverage, occupation, target group and explicit age constraints.
4. Search and filter the catalogue.
5. Click a scheme card. A compact quick-preview panel opens smoothly on the right without leaving the catalogue.
6. Choose **Open details** or **View at source**.
7. View all known extracted information, source links and the scheme's current timing status on the details page.
8. Bookmark or unbookmark any scheme. Return to it from **Saved Schemes**.
9. Edit personal information in **My Profile**. Recommendations are recalculated from the latest saved profile.
10. Switch the complete interface and scheme information between English and Nepali using the persistent top-right language toggle.

### Explicitly out of scope

- No eligibility assessment, eligibility score, “you qualify” label, automatic rejection, application processing or benefit approval.
- No notifications, chat assistant, application tracker, document uploads by citizens, in-app payments, or commercial features.
- No automatic ingestion from official websites in this implementation phase.
- No fine-tuning, model serving, model dependency, OCR, Celery, Redis or scraper scheduler required to build or run the current app.
- Do not infer new obligations, dates, amounts, eligibility or official sources.
- Do not use synthetic training examples as if they were genuine, active government schemes.

### Definition of success

A fresh developer can launch the system, seed explicitly labelled demo records, sign up, browse, search, filter, receive relevance-based recommendations, preview any scheme, open the correct detail page, inspect its source availability, save and remove bookmarks, edit a profile, switch languages and see timing states change correctly. All citizen-facing data comes through a real backend backed by PostgreSQL. Nothing depends on the scraper or model being available.

---

## 2. Proposed stack and architectural decisions

The following stack is a deliberate implementation default. If the team already has an established repository or framework, retain it where practical and translate this plan without changing contracts.

| Layer | Technology |
| --- | --- |
| Frontend | React + TypeScript + Vite |
| Routing | React Router |
| Server state | TanStack Query (or equivalent query cache with invalidation) |
| Styling | CSS variables, component CSS or Tailwind; use the supplied reference as visual direction |
| Forms | React Hook Form + runtime schema validation, e.g. Zod |
| Backend | Python, Django, Django REST Framework |
| Database | PostgreSQL |
| Auth | Django authentication, same-origin secure session cookies + CSRF for mutations |
| API contract | Versioned REST JSON, OpenAPI specification |
| Testing | pytest + pytest-django; frontend unit/component tests; Playwright E2E |
| Local infrastructure | Docker Compose, PostgreSQL, Django, Vite |
| Production deployment | Single-origin HTTPS reverse proxy serving React bundle and routing /api/ to Django |
| File storage | Private filesystem in development; object storage adapter later, when originals are archived |
| i18n | Central English/Nepali UI resources, language-independent domain codes, localized API payloads |

Use maintained compatible releases and commit lockfiles. Do not pick versions blindly. Check installed/runtime compatibility before choosing and pin actual dependencies.

### Architecture

```mermaid
flowchart LR
    Browser[React web client] -->|HTTPS REST| API[Django REST API]
    API --> Auth[Accounts and profiles]
    API --> Catalog[Catalogue and search]
    API --> Recs[Recommendation service]
    API --> Saved[Bookmarks]
    API --> Admin[Management and review]
    Auth --> DB[(PostgreSQL)]
    Catalog --> DB
    Recs --> DB
    Saved --> DB
    Admin --> DB
    Seed[Demo fixture importer] --> Publish[Validation and publication service]
    Admin --> Publish
    Publish --> DB
    Future[Future scraper and model] -. validated envelope .-> Publish
```

The frontend must communicate only with the API; it must not read JSONL files directly as the live catalogue. The ingestion pipeline is a separate producer. It will eventually submit structured extraction candidates to the publication service. The public catalogue consumes only approved, normalized scheme revisions.

### Project layout

```text
aashraya/
  README.md
  .env.example
  .gitignore
  docker-compose.yml
  docs/
    implementation-plan.md
    api-contract.md
    openapi.yaml
    data-dictionary.md
    Aashraya_Redesigned.html
    schemas/
      Aashraya_English_Schema.json
      Aashraya_Nepali_Schema.json
  frontend/
    package.json
    src/
      app/                 # router, providers, query client
      components/          # buttons, form fields, badges, cards, drawer
      layouts/             # app shell, auth shell
      pages/
        auth/
        onboarding/
        discover/
        scheme-details/
        saved/
        profile/
      features/
        auth/
        schemes/
        bookmarks/
        recommendations/
        profile/
        geography/
      api/                 # typed API client, auth/CSRF, errors
      i18n/                # en.json and ne.json + language context
      styles/              # tokens, globals, responsive utilities
      types/               # generated or maintained API/domain types
      tests/
  backend/
    manage.py
    requirements/          # base/dev/prod pinned requirements or pyproject + lock
    config/
      settings/
      urls.py
    apps/
      accounts/
      taxonomy/
      geography/
      authorities/
      schemes/
      sources/
      bookmarks/
      recommendations/
      ingestion/           # validation/import boundary only; no scraping/model
    fixtures/
      taxonomy/
      geography/
      demo/
    tests/
  infra/
    Dockerfile.backend
    Dockerfile.frontend
    nginx.conf
  .github/workflows/ci.yml
```

Do not create empty complexity just to satisfy the tree. Group closely related routes/services into existing Django apps if a simpler structure is appropriate.

---

## 3. UI design and interaction specifications

### 3.1 Design principles

Use the supplied redesigned HTML as the reference. Aashraya should feel like a calm, credible civic service, not a dashboard full of charts or AI decorations. Use a compact header, clean scheme cards, one accent colour, readable text and substantial whitespace.

- Background: warm off-white `#F8F7F4`; surfaces white `#FFFFFF`.
- Text: `#252622`; muted: `#626661`; border: `#DEDED8`.
- Primary accent: muted maroon `#822F3C`; subtle accent background `#F8EDEF`.
- Positive / recommended context: restrained green `#37624A`; reserve red/amber for real timing or error states.
- Border radii: approximately 6–8 px; avoid pill-shaped cards, large gradient backgrounds and excessive shadows.
- Type: clean sans-serif, e.g. system stack / Inter-compatible; Nepali uses Noto Sans Devanagari or equivalent. Ensure correct Unicode shaping and sufficient line height in Nepali.
- Standard desktop max content width ~1360 px, 32–42 px horizontal padding, 72 px header; mobile 16–20 px side padding.
- Keep font sizes readable (typical body 14–16 px). Use heading hierarchy, not decorative badges.
- Use icons sparingly for recognizable functions (search, bookmark, location, close, external link). Every icon button has an accessible name.
- Do not translate known source evidence. Do not insert “verified” or “official” badges unless verified by the actual source records.
- No hardcoded scheme counts, eligibility statistics, fake identity chips, or placeholder amounts disguised as facts.

### 3.2 Routes and layout

| Route | Access | Purpose |
| --- | --- | --- |
| `/login` | Public | Sign in |
| `/signup` | Public | Create account |
| `/onboarding` | Authenticated | Complete initial profile |
| `/discover` | Authenticated | Default logged-in destination |
| `/schemes/:id` | Authenticated | Full scheme details by permanent UUID or stable slug |
| `/saved` | Authenticated | Bookmarked schemes |
| `/profile` | Authenticated | View/edit profile, language, account settings |

Anonymous visits to protected routes redirect to login and preserve a safe relative return path. A newly registered user is routed through onboarding before discover. A profile may be completed even if optional sensitive fields are omitted. Provide a logout action. Login errors must not reveal whether an email address is registered.

**Global shell:** brand at upper left, navigation “Discover & Explore”, “Saved Schemes”, “My Profile”, English/नेपाली toggle on upper right, and optional profile avatar/menu. Saved count reflects the backend, not a hardcoded number. Keep navigation usable on phones (compact top header and a responsive nav row). No notification icon.

### 3.3 Signup and onboarding

**Credentials:** full name, email, password, confirm password. Validate required fields and password policy on server; client validation is supplementary. Never store plaintext passwords.

**Profile details:** collect these with grouped form sections; support a skip/not specified choice where appropriate.

- Personal: date of birth or birth year (prefer date of birth for accurate age; avoid requiring exact DOB where the user prefers not to disclose it), gender, family status.
- Address: province, district, municipality/rural municipality, ward. Cascading selects from backend geography reference data. Selecting a new province resets district/local level/ward; selecting a district resets local level/ward. Require province and district for meaningful location recommendations; local level and ward may be optional.
- Occupation: one or more fixed vocabulary paths; choosing Student allows school, technical/vocational or higher education and applicable sublevel.
- Target groups: use the established hierarchical taxonomy. Gender, family, employment status, age-based group, social community, disability, maternal status, health condition and disaster-affected status, as applicable. Offer multi-select paths where relevant, but avoid redundant parent/child selections within a branch.
- Sensitive choices (caste/community, disability, health, maternal and family details) must be optional and consent-based. Explain that they are used only to personalize recommendations. Never require uploaded identity documents.
- User enters DOB only once; calculate current age server-side in Nepal time. If age is unknown, no age-based numeric match point. Age-based target groups selected by user or derived from an explicitly documented UI age-band convention are classification only, never legal definitions. Do not demand granular health diagnoses for this MVP.
- Persist onboarding completion in the profile (separate from data completeness) so incomplete optional information does not create a redirect loop.

### 3.4 Discover & Explore

Layout:
1. Heading and short description of what the user can do.
2. Search field and prominent filter controls in a compact horizontal row on desktop; stacked on mobile.
3. Recommended for you section at top. Use a concise recommendation reason where supported and an explanatory note: “Based on your profile, not an eligibility decision.”
4. All schemes section below, with pagination or Load more.
5. Right hand quick preview is initially closed; do not open an arbitrary scheme automatically.

Recommended and catalogue sections are both derived from API results. The catalogue includes all matching published schemes, including a scheme that may also appear in recommended. To reduce repetition, cap the initial recommendation section (e.g. 3–6 cards) and offer “View all recommended.” This count is a display choice, not an eligibility count.

**Scheme card:** display the localized scheme name, relevant category, issuing authority, short description, amount or non-cash benefit text, geographical/government scope, known deadline/expiry status if useful, and bookmark button. Show “Not stated” only for meaningful unknown facts; do not put NPR 0 for null values. Avoid confusing cash, loans, insurance limits, vouchers or percentages. Preserve benefit qualifiers such as “up to,” “per household,” or “monthly.” The source URL must never be invented.

**Recommendation logic:** implement in backend per section 7, not client-side or model inference.

### Search and filters

- Search titles, summaries, issuing authority, benefit text and document reference identifiers in either script. Search must work regardless of selected UI language.
- Category, government level, target group, occupation, benefit type, geographical coverage, and timing status.
- Provide all fixed category options from vocabulary; do not limit to the handful of categories in the design sample.
- Hide advanced filters behind one “Filters” control where it improves layout.
- Support “Recommended only” and “Include closed/expired” controls.
- Filters use stable codes/IDs rather than translated strings. Use OR within a multi-select dimension and AND across dimensions. For example, education OR health AND federal AND Bagmati coverage.
- Distinguish government level (issuing authority) from geographical scope (where available).
- Preserve query, filters and pagination in the URL. Debounce text search approximately 250–350 ms; cancel or ignore stale responses. Clear filters in one action.
- When filtered or searching, show results count from API and avoid duplicating a redundant recommendation section. The optional recommended-only filter uses the same ranking predicate.
- Use loading skeletons, empty states with “Clear filters”, recoverable errors with retry, and no pager when unnecessary.

### 3.5 Quick-preview panel

- Clicking a card sets selected scheme ID and fetches its preview/detail payload; a right-side panel slides in (150–220 ms), preserving filters and scroll position.
- Desktop: panel ~350–400 px, sticky within viewport, catalogue reflows to fewer columns. Avoid full-page navigation. Do not squeeze cards below readable width.
- Tablet/mobile: modal sheet or full-width panel; provide overlay, focus management, Escape/close and scroll handling.
- Preview shows scheme title, categories, issuer, concise description, benefit, known deadline/stated scope, required documents excerpt, and two primary actions:
  - **Open details** → exact scheme route.
  - **View at source** → open actual original source URL in new tab, with `noopener noreferrer`.
- If no verified specific URL is available, show “Original source unavailable” and any known document title/reference. The source button must not open an invented URL, placeholder href, unrelated issuer homepage or another scheme's source.
- A bookmark click must not activate the parent card. Updating a bookmark changes every visible representation of that scheme. Close clears selection, not search filters.
- When the selected scheme is no longer in current filter results, close preview or visibly identify it as outside the current results.

### 3.6 Scheme detail page

Use structured content rather than panels inside panels. Show fields when supported and group clearly:

- Header: localized title, category, target groups, issuing authority, government level and availability status.
- Description / purpose.
- Benefit: amount, type (cash/non-cash/loan), frequency, recipient unit, exact caveats, and number of intended beneficiaries if explicitly known.
- Age range if stated, occupations, target groups.
- Eligibility conditions as descriptive text, including any priority or reservations; exclusions as stated. **No comparison with user profile and no qualifying score.**
- Geographical coverage with every applicable scope.
- Required documents, including conditional requirements.
- Application procedure with ordered steps as supplied; link source-provided URLs using safe rendering.
- Notice issue date, opening date, application deadline, scheme start/expiry date if available. Distinguish application closure and scheme expiration.
- Issuing institution(s), official notice/provision links and source excerpts. Original-language evidence stays unchanged in both views.
- Optional amendment history from versions/source records, with current version clearly identified.
- Persistent bookmark button and View at source. Provide a back link that restores prior list/filter context.

Use null/empty values gracefully; do not display fake or auto-filled facts. On mobile the source and save actions remain accessible. An archived or closed scheme detail remains accessible if published, with its label; no application call-to-action implying availability.

### 3.7 Saved Schemes

Fetch user's saved schemes from backend, newest save first by default. Reuse catalogue cards and preview interaction. Removing a bookmark is reversible by saving again. Preserve closed/expired bookmarks with status displayed (do not silently delete them). Empty state offers Browse schemes. Bookmarks persist across refresh, devices and logins; use database, not localStorage.

### 3.8 My Profile

Display persisted values. Edit in grouped form sections matching onboarding, with cascading geography and hierarchical options. Save changes via backend, show clear success/error feedback, and invalidate recommendation query/cache after success. Cancel restores saved profile. Detect unsaved changes before leaving when reasonable. Include language preference and logout; support deleting the account/profile and bookmarks through authenticated confirmation.

### 3.9 Bilingual content

All navigation, labels, controls, validation messages, loading/empty/error states and taxonomy labels are localized using an EN/NE resource dictionary. Use `en` and `ne` language codes throughout; set document `lang`. Numbers may be displayed in local digits, while their API JSON type remains number. Dates show original calendar/wording and optional normalized date with calendar explicitly labelled. Persist language preference on account; local browser language preference can initialize before login, but never persist sensitive user profile/bookmark data locally as the production source of truth.

Use stable internal codes in both languages. The language toggle must not restart onboarding, lose filters, change scheme ID or lose saved states. When a translation is genuinely missing, show original available language with a clearly marked fallback; do not invent a translation. Production publication should require both translations where feasible.

---

## 4. Database architecture

Use one PostgreSQL database with normalized shared facts and separate localized content records. The earlier two-language extraction output remains supported; do not create two physical databases.

Use UUID primary keys on mutable domain records (users, schemes, revisions, sources); integer IDs or stable codes for reference dictionaries. Define FK constraints, deletion rules, unique constraints and indexes in Django migrations. All regular timestamps are UTC timezone-aware; display and date-only comparisons use Asia/Kathmandu.

### 4.1 Core tables to build now

The previous production design included 29 tables. Build the 25 user/catalogue/classification/geography/source tables now. Automated scraping and model job tables are deferred; the same source and publication interfaces permit their addition later. Use Django's built-in authentication/session and migration tables as framework-managed infrastructure, not extra product features.

#### Accounts, profiles and bookmarks

| Table | Columns / important constraints |
| --- | --- |
| `users` | id UUID PK, email unique and case-insensitive normalized, full_name, password_hash via Django auth, preferred_language en/ne, is_active, created_at, updated_at. Implement custom User before first migration; Django permissions/groups handle staff/reviewer/admin. |
| `user_profiles` | user_id PK/FK, date_of_birth DATE nullable, birth_year optional nullable (exclusive alternative; year-only is imprecise), province_id FK nullable, district_id FK nullable, local_level_id FK nullable, ward_id FK nullable, onboarding_completed_at nullable, created_at/updated_at. Validate geography hierarchy. |
| `user_target_groups` | user_id FK, target_group_id FK, unique pair. Do not store duplicate ancestor and descendant selections if descendant covers same information. |
| `user_occupations` | user_id FK, occupation_id FK, unique pair. Student specializations use the occupation taxonomy. |
| `saved_schemes` | user_id FK, scheme_id FK, saved_at TIMESTAMPTZ, unique pair. Delete when user deleted; preserve stable scheme relation across revisions. |

For estimated birth year, do not infer exact minimum/maximum age match when current age could fall on either side of a stated boundary; either skip numeric-age match or require both possible ages satisfy bounds. Use the date of birth for exact match calculation. Profile values must be fetched only for the authenticated owner.

#### Scheme identity, versions and translation

| Table | Columns / important constraints |
| --- | --- |
| `schemes` | id UUID PK, slug unique, publication_status draft/published/archived (archived = withdrawn from catalogue, not synonymous with expired), is_demo boolean, created_at, updated_at. Stable identity across verified amendments; bookmark uses this ID. |
| `scheme_versions` | id UUID PK, scheme_id FK, version_number positive int, is_current bool, min_age/max_age nullable int, amount_type nullable enum, amount_value nullable numeric, currency nullable ISO code if known, benefit_frequency nullable enum, frequency nullable int (beneficiary count), issuing_authority_id FK nullable, issue_date DATE nullable, application_open_date DATE nullable, application_deadline DATE nullable, scheme_start_date DATE nullable, scheme_expiry_date DATE nullable, optional explicit cutoff timestamps, deadline_type enum fixed/relative/rolling/multiple/unspecified, administrative_status enum normal/suspended/cancelled/superseded, created_at. Unique (scheme_id, version_number); partial unique current version per scheme. |
| `scheme_translations` | scheme_version_id FK, language_code en/ne, scheme_name text, description text nullable, benefit text nullable, eligibility/exclusion/required_documents/procedure typed JSONB arrays of strings with default [], issue_body_display nullable original localized issuer label, issue_date_original text nullable, opening_date_original text nullable, deadline_original text nullable, start_date_original text nullable, expiry_date_original text nullable, optional structured date note, created_at/updated_at. Unique (version_id, language). |

Only an approved current version may be served to ordinary users. Publishing a new version changes current-version pointer atomically; do not overwrite old approved data. Enforce minimum_age <= maximum_age when both known, nonnegative ages, amount and beneficiary count; allow 0 when explicitly stated; no_amount requires null amount_value. Null amount is not free. Store numeric monetary values with decimal precision; serialize API amounts consistently as JSON decimal strings if necessary (explicitly document), not binary floating point, while original model contract still uses JSON numbers.

**Multiple application deadlines:** keep the exact text in translations, retain associations to programme tiers/locations in eligibility/procedure/benefit and set deadline_type=multiple when different deadlines cannot safely be represented by one scalar. Do not mark an entire scheme closed based on the earliest deadline unless the source establishes that all opportunities close then. If necessary add a dedicated scheme_application_windows table in a later iteration (one per tier) without changing model schema. For MVP leave scalar deadline null when ambiguous and indicate “Multiple deadlines — see details.”

#### Classification

| Table | Columns / important constraints |
| --- | --- |
| `categories` | id, code unique, name_en/name_ne (display label), enum_token_ne (exact model token) |
| `scheme_categories` | scheme_version_id FK, category_id FK, unique pair |
| `target_groups` | id, parent_id nullable self-FK, code, full_path unique, full_path_ne unique, name_en/name_ne, order_index |
| `scheme_target_groups` | scheme_version_id FK, target_group_id FK, unique pair |
| `occupations` | id, parent_id nullable self-FK, code, full_path unique, full_path_ne unique, name_en/name_ne, order_index |
| `scheme_occupations` | scheme_version_id FK, occupation_id FK, unique pair |

The model's fixed EN/NE enum tokens are a separate concern from user-facing display labels. Preserve exact enum spellings (including `vaccinization` and `dead_line`) when handling the original extraction output. The UI can show natural labels with underscores removed or human translations, but never rewrite canonical keys/tokens in data contracts. Restrict taxonomy editing to controlled fixture migrations.

#### Geography

| Table | Columns / important constraints |
| --- | --- |
| `provinces` | id, code unique, name_en, name_ne |
| `districts` | id, province_id FK, official/reference code unique if available, name_en/name_ne, unique normalized name within province |
| `local_levels` | id, district_id FK, authoritative code unique where available, name_en/name_ne, type enum |
| `wards` | id, local_level_id FK, ward_number positive, unique (local_level_id, ward_number) |
| `scheme_geography` | id, scheme_version_id FK, scope_level enum, province_id/district_id/local_level_id/ward_id nullable FKs; one row per supported area. Validate mutually consistent ancestors and scope. |

Seed geographical reference data from a vetted official/authoritative dataset supplied by the team. Do not fabricate the administrative hierarchy or ward counts. For a prototype, a limited explicitly labelled fixture may support a pilot area; production must support all verified Nepal locations. A document may omit ancestors; store unresolved extraction geography in candidate payload and review instead of guessing. Nationwide has no area IDs; province/district/local/ward scopes require the appropriate IDs and valid ancestors. No geography record = coverage unknown, not nationwide. Local-level types: metropolitan_city, sub_metropolitan_city, municipality, rural_municipality.

#### Authorities and provenance

| Table | Columns / important constraints |
| --- | --- |
| `issuing_authorities` | id UUID, parent_authority_id nullable, name_en/name_ne, government_level federal/provincial/local/unknown, authority_type, optional province_id/district_id/local_level_id, website_url nullable, is_active |
| `source_websites` | id UUID, authority_id optional FK, website_name, base_url, notice_listing_url nullable, is_active, scrape_interval_minutes nullable, last_checked_at/last_successful_scrape_at nullable. Only metadata now; don't schedule scraping. |
| `source_documents` | id UUID, source_website_id nullable FK, document_title, source_page_url nullable, direct_document_url nullable, official_reference nullable, document_type, file_type nullable, publication_date nullable, publication_date_raw nullable, first_discovered_at, last_seen_at nullable, source_status available/unavailable/removed/unknown, is_demo |
| `document_versions` | id UUID, document_id FK, version_number, content_hash nullable SHA-256, archive_storage_key nullable, raw_extracted_text nullable, cleaned_text nullable, extraction_method nullable, language_detected nullable, fetched_at nullable, created_at |
| `scheme_sources` | id UUID, scheme_version_id FK, document_version_id FK, relationship_type original_announcement/legal_provision/supporting_document/amendment/deadline_extension/cancellation, is_primary_source, page_number nullable, section_reference nullable. Unique associations; at most one primary source per version. |
| `scheme_evidence` | id UUID, scheme_source_id FK, field_name nullable, evidence_text exact original excerpt, page_number nullable, character_start/end nullable. If offsets are provided they refer to stored input text and must be checked. |

Source documents may be attached manually before scraping exists. Source website can be null when an approved notice is uploaded manually and issuer/source page is known separately. Production publish requires at least one reviewed primary document with specific official source URL or permitted verifiable archived original; no fake sources. Unavailable links are shown as unavailable. An original URL is source provenance, not necessarily an application URL. A scheme can have multiple sources; a source can describe multiple schemes. Use source relation for primary link, list additional sources on details.

### 4.2 Deferred integration tables

Add migrations when the scraper/model implementation is ready, not as dependencies for the current frontend/backend:

- `scrape_runs`: website ID, start/end, status, found/new/updated counts, error.
- `extraction_jobs`: document version, model/framework identifier, model version, schema version, job status, raw_model_output JSONB, validation_errors, timestamps, error.
- `extraction_candidates`: job ID and record index, extracted_data JSONB, validation status, review status, matched_scheme_id, published_version_id, created_at.
- `review_logs`: candidate ID, reviewer ID, action, before/after JSONB, notes, reviewed_at.

The ingest/publish service has no dependency on these tables. It accepts a validated canonical DTO now from manual/admin/demo flows, and later from reviewed candidates. If manual review trail is needed now, use Django admin audit logs and immutable revisions; add dedicated logs in later release.

### 4.3 Database constraints, indexes and transaction requirements

- All FK mappings must exist; no dangling categories, unknown enum values, inconsistent geography or orphaned source links.
- Django migrations are the schema authority; do not create tables using undocumented SQL at runtime.
- Use unique constraints for case-insensitive email, taxonomy full path, slug, each mapping pair, scheme version number, translation language pair, bookmark pair, and current revision per scheme. Ensure zero or one current revision for drafts; exactly one for any published scheme via publication service.
- Use `transaction.atomic` and row locks for concurrent publication, update current flag only after all inserts succeed. Readers must not see a partial revision.
- Add indexes on scheme publication/demo status, current revision, issue/deadline/expiry dates, translation language + version, reverse mapping indexes by category/target/occupation/geography, source URL, document ID/hash, and saved user/scheme + saved_at.
- Use PostgreSQL search support (normalized text and pg_trgm where available) for bilingual search. Prototype can use parameterized ILIKE queries; no additional search service required.
- For catalogue endpoints, prefetch all relevant associations and annotations; avoid N+1 queries and duplicate rows from joins; apply stable ordering and indexed pagination.
- Delete user profile and bookmarks on account deletion; do not delete public scheme/source records created independently of that user. Restrict destructive edits to staff. Keep approved versions and source snapshots immutable; corrections create new versions.

---

## 5. Source-of-truth extraction contract

The team already defined the original bilingual JSON schemas:

- `Aashraya_English_Schema.json`
- `Aashraya_Nepali_Schema.json`

Copy these exact files into docs/schemas and load them for import validation. The original dataset uses a JSONL wrapper `{"text": "...", "output": {"english": [...], "nepali": [...]}}`. Inference returns the inner `{"english": [...], "nepali": [...]}` object. Every corresponding language record represents the same scheme.

### Original 21 keys (do not change)

```json
{
  "is_scheme": false,
  "scheme_name": null,
  "category": [],
  "target_group": [],
  "occupation": [],
  "min_age": null,
  "max_age": null,
  "amount": {"type": null, "value": null},
  "benefit": null,
  "benefit_frequency": null,
  "required_documents": [],
  "frequency": null,
  "eligibility": [],
  "exclusion": [],
  "geography": [],
  "issue_body": null,
  "issue_date": null,
  "dead_line": null,
  "description": null,
  "procedure": [],
  "evidence": []
}
```

All keys (including nested keys) remain in English in both versions. Fixed vocabulary values and free text translate; structured numbers and booleans remain JSON numbers and booleans; evidence is copied verbatim in original document language. The two arrays must have equal lengths and matching scheme order. Non-scheme records are never published.

### Field-to-database mapping

| Original key | Mapping |
| --- | --- |
| is_scheme | Import gate only; false means no publishable scheme |
| scheme_name | scheme_translations.scheme_name |
| category | map EN stable codes and NE equivalents to scheme_categories |
| target_group | resolve exact dot paths to scheme_target_groups |
| occupation | resolve exact dot paths to scheme_occupations |
| min_age / max_age | scheme_versions.min_age / max_age |
| amount.type / amount.value | scheme_versions.amount_type / amount_value; no currency guessed |
| benefit | scheme_translations.benefit |
| benefit_frequency | scheme_versions.benefit_frequency |
| required_documents | scheme_translations.required_documents array |
| frequency | scheme_versions.frequency (recipient count, NOT periodicity) |
| eligibility / exclusion | localized text arrays; not used for automatic eligibility calculation |
| geography | verified hierarchy -> scheme_geography |
| issue_body | resolve issuer authority; preserve localized raw label if ambiguous |
| issue_date | preserve original wording; normalized date if verified |
| dead_line | preserve original wording; normalized application deadline/window only when supported |
| description | scheme_translations.description |
| procedure | scheme_translations.procedure |
| evidence | scheme_evidence linked to document version, same source text in both languages |

### Additional application fields vs model output

The user wants expiry and source information. These are already represented in the database; the original 21-field model does not provide them as explicit fields. **Do not silently modify the original model schema or mix incompatible training outputs.** In this phase:

- Manual publisher/admin can set verified `application_open_date`, `scheme_start_date`, `scheme_expiry_date` and administrative status from source text if present. Leave null otherwise.
- Source page URL, direct document URL, discovery/fetch time, hash, reference ID are metadata supplied by the manual entry/import process now, and scraper later. Never ask the model to hallucinate source URLs.
- Preserve original dates and source text. Future extraction schema v2 can add start/open/expiry fields; use explicit schema-version adapter and re-annotate/retrain as needed.
- Normalized DB fields and frontend API are intentionally richer than original extraction JSON. Do not return DB rows as training records.

### Vocabulary reference (canonical EN codes)

Seed fixed options from the two saved schema files, whose English and Nepali enum values are authoritative. Do not add categories or occupation options without a deliberate taxonomy migration.

**Categories (24):**
```text
education
health
agriculture
livestock
fisheries
employment
skill_development
entrepreneurship
social_security
loan
transportation
accessibility
women_empowerment
vaccinization
disaster_relief
rehabilitation
environment
technology
research_innovation
sports
arts_culture
community_development
urban_development
others
```

**Target groups (74 including parent nodes):**
```text
disability
  physical_disability
    mobility_impairment
    limb_loss
    paralysis
    short_stature
  visual_impairment
    blind
    low_vision
    total_absence_of_sight
  hearing_impairment
    deaf
    hard_of_hearing
  deaf_blindness
  speech_language_disability
  psychosocial_disability
  autism
  multiple_disabilities
  others
age_based
  child
  adolescent
  adult
  senior_citizen
gender
  male
  female
  others
social_community
  dalit
  indigenous_janajati
  madhesi
  tharu
  muslim
  khas_arya
  thakuri
  sanyasi_dashnami
  others
employment_status
  unemployed
  employed
  self_employed
  daily_wage_worker
  seasonal_worker
  contract_worker
  retired
  others
family_status
  married
  unmarried
  single_woman
  widow
  widower
  divorced
  single_parent
  orphan
  abandoned_child
  others
maternal_status
  pregnant_women
  abortion_seeker
  lactating_mothers
  postpartum_women
  women_of_reproductive_age
  infertility_affected
  others
health_condition
disaster_affected
  earthquake_affected
  flood_affected
  landslide_affected
  fire_affected
  epidemic_affected
others
```

**Occupations (25 including parent nodes):**
```text
student
  school_education
  technical_vocational_education
  higher_education
    undergraduate
    postgraduate
    masters
    mphil
    doctoral
    postdoctoral
    research_scholar
agriculture
teacher
healthcare
engineer
business
skilled_trades_crafts
labour
finance
public_service
law_justice
tourism
transport_logistics
arts_media_culture
sports
```
Do not add occupation.others unless the team explicitly revises the finalized vocabulary. If occupation is not represented, the model leaves it unclassified; profile can omit it. In normalized records store full paths such as `student.higher_education.undergraduate`.

**Amount types:** beneficiary_amount, no_amount, loan.  
**Benefit frequencies:** one_time, daily, weekly, fortnightly, monthly, quarterly, half_yearly, annually, others.  
**Geography scopes:** nationwide, province_level, district_level, local_level, ward_level.  
**Provinces:** koshi, madhesh, bagmati, gandaki, lumbini, karnali, sudurpashchim.  
**Local-level types:** metropolitan_city, sub_metropolitan_city, municipality, rural_municipality.

The two schema JSON files provide the exact Nepali tokens paired in the same enumeration order. Use those to seed and validate vocabulary, rather than translating identifiers independently.

---

## 6. Timing, expiry and source rules

### Timing semantics

Distinguish the publication date, scheme start date, application opening date, application deadline and scheme expiry date. An application deadline passing is not proof the underlying scheme has expired.

Calculate status on read with a backend domain function or database view (do not require nightly jobs). A recommended priority for user-facing state:

1. cancelled, suspended or superseded if explicitly established by the current approved record;
2. expired if an explicit verified scheme expiry cutoff has passed;
3. upcoming if scheme or application opening cutoff is in future;
4. application_closed if an unambiguous final application cutoff has passed;
5. active/open when a verified open period or explicitly rolling access establishes it;
6. unknown when insufficient time information is available.

Compare dates using Nepal local time, with date-only deadlines inclusive through the stated day. Exact clock times use timezone-aware timestamps. Office-hours language does not authorize guessing a closing hour: retain wording and treat the date-level state conservatively. If normalization is not reliable, date remains null and original wording remains visible. A past issue date by itself says nothing about validity. A budget year or camp date is not automatically an expiry date. Conflicting dates require review.

Preserve raw strings containing B.S., A.D., Nepal Sambat or relative periods. Convert only in a validated normalization/manual review step; persist the Gregorian date in DATE columns and the original string in translation records. Do not calculate relative deadlines by blindly adding days without verifying issue date and counting convention. Do not presume the time interval is recurring merely because the scheme was announced annually.

Default catalogue excludes application_closed, expired, cancelled, suspended and superseded states (unless filter asks for them); keep unknown visible as “status not confirmed.” Exclude these closed/unavailable states from recommendations as well. Upcoming schemes may be discoverable but should not be labelled open; include them in recommendations only if labelled upcoming (optional policy). Expired schemes remain accessible through detail and saved pages. Revisions which extend a deadline recalculate status immediately.

### Original source

Return a specific original URL, preferably the government notice detail page or exact direct document, when available. In the detail screen show source title, document type, issuing authority, publication date (raw display), reference and relation (original, extension, etc.). Where original source text is publicly verifiable, show excerpts linked to its source. Never reconstruct a notice from the summary or treat generated text as original.

Validate any URL as an absolute HTTP(S) URL; prohibit javascript/data/file scheme links and do not follow source URLs server-side from ordinary client requests. The future scraper must separately enforce SSRF protections and allowed domains. Use external links rather than arbitrary embedding. The production admin should verify domain and actual content before publication; a URL alone does not prove authenticity. If an official source becomes unavailable, keep evidence and source metadata and clearly label link status. Do not mark scheme expired merely because a source URL is inaccessible.

---

## 7. Recommendation service (not eligibility matching)

Use a deterministic, testable backend function. A scheme belongs in the recommended section if **at least one** explicitly applicable dimension matches. Do not evaluate free-text eligibility or exclusions, use an LLM, or decide if the citizen qualifies. Do not hardcode recommendation counts or “matched” flags.

For ranking only, use these proposed weights:

| Signal | Suggested points |
| --- | ---: |
| Exact ward coverage | 4 |
| Exact local-level coverage | 3 |
| District coverage | 2 |
| Province coverage | 1 |
| Explicit nationwide coverage | 0.5 |
| Occupation path match | 3 |
| Target group path match | 3 |
| Explicit numeric age range match | 1 |

Cap geographical points at its best matching scope; do not reward multiple overlapping geography entries. Cap other dimensions once; a person with multiple matching tags should not disproportionately inflate score. Scores are internal ranking values, not eligibility percentages. If an explicit nationwide classification exists it matches every user with a Nepal profile at low weight; unknown coverage never matches. Those without location data can still be recommended through other dimensions.

**Hierarchy logic:** for a user with the exact path `disability.visual_impairment.blind`, a scheme targeting `disability` or `disability.visual_impairment` is relevant. Determine the match if scheme path equals a user path or is that user path's ancestor; compare whole dot-separated segments, not raw prefix strings. If a profile has only a general parent (e.g. disability), do not infer the specific child (blind). Apply same logic to occupation. A general “others” tag by itself should not be a positive match: it doesn't establish meaningful correspondence. For numerical age, only score if there is at least one explicit min/max and the known completed age meets every stated scalar bound. No assumed age limits from legal categories.

**Algorithm:**

```python
def rank_scheme(profile, scheme, now):
    if not scheme.published or scheme.status(now) in UNAVAILABLE_STATES:
        return None
    signals = {}
    geo_score = best_verified_scope_match(profile, scheme.geography)
    if geo_score > 0:
        signals["geography"] = geo_score
    if hierarchy_matches(profile.occupation_paths, scheme.occupation_paths):
        signals["occupation"] = 3
    if hierarchy_matches(profile.target_paths, scheme.target_paths):
        signals["target_group"] = 3
    if explicit_age_match(profile, scheme.min_age, scheme.max_age, now):
        signals["age"] = 1
    return {"score": sum(signals.values()), "reasons": list(signals)} if signals else None
```

A geographical mismatch does NOT disqualify a scheme if another dimension matches. Do not hide it from catalogue. A scheme can be interesting to a citizen even if they do not satisfy all rules. Show actual geographical scope and eligibility plainly. Sensitive attributes must not appear as exposed reasons on a shared/public page; use generic reason codes and localized “Based on your profile.” Do not return other users' matching signals.

Sort recommendation score descending, then known issue date descending (null last), then stable scheme UUID. Keep score internal or in an internal service DTO only; public API returns reason codes and an optional `is_recommended` boolean. If profile is incomplete and no signals exist, show a friendly prompt to update profile rather than guaranteeing results. For filters, compute recommendations within filtered dataset when requested. Use efficient SQL joins/EXISTS for larger catalogues; for early MVP a bounded service calculation on published records is acceptable with documented scale limitations and proper pagination. Do not paginate the candidate pool before ranking if this makes global recommendation ordering incorrect.

---

## 8. REST API contract

### 8.1 General conventions

- Base: `/api/v1/`. Prefer explicit trailing slash consistency.
- JSON UTF-8. Use UUIDs for scheme/user identity and stable codes/IDs for categories, target groups, occupations, geography. All user-specific endpoints derive user ID from session.
- Locale: `?lang=en|ne` for catalogues/reference labels; default to signed-in preference then English. Locale affects display strings, not internal codes or numeric types. Reject/normalize unsupported locale predictably.
- Pagination: `page=1&page_size=20`, max page_size=50 (detail unpaginated). Response `{"count": 0, "page": 1, "page_size": 20, "next": null, "previous": null, "results": []}`. Stable ordering. Frontend can use Load more or page controls.
- Standard errors: HTTP status plus `{"code":"validation_error","message":"...", "fields":{"field":["..."]}}`; codes should be stable and UI messages localizable. 400 invalid fields/filters, 401 unauthenticated for JSON APIs (document default DRF auth behavior and normalize if needed), 403 forbidden/CSRF, 404 missing/hidden, 409 revision conflict if relevant, 429 rate limit, 500 generic.
- Never return password hashes, server file paths, private storage keys, raw internal logs, all users' profiles or raw AI output to citizen APIs.
- Use consistent nulls and arrays; never represent absent financial amount as zero.
- Publish OpenAPI with real request/response serializer shapes; frontend types generated from contract or maintained and tested against it.

### 8.2 Authentication and user/profile endpoints

| Method + path | Permissions / behavior |
| --- | --- |
| GET /auth/csrf/ | Public; sets CSRF cookie/token for browser mutations |
| POST /auth/signup/ | Public + CSRF; create user securely; start session or route to login; return user and onboarding state |
| POST /auth/login/ | Public + CSRF; accept email/password; rotate session; return user and profile state |
| POST /auth/logout/ | Authenticated + CSRF; invalidate session |
| GET /auth/me/ | Current account, language, onboarding completion only |
| POST /auth/password-reset/request/ | Optional for local MVP; required before public account rollout; generic response, verified email flow |
| POST /auth/password-reset/confirm/ | Token-based secure reset; optional until email configured |
| GET /profile/ | Owner's entire profile and selected stable taxonomy paths |
| PATCH /profile/ | Owner profile updates; validate cascaded IDs and tags; atomic replacement of submitted mapping arrays |
| POST /profile/complete/ | Mark initial onboarding complete after required fields valid |
| PATCH /profile/preferences/ | Set preferred_language (en/ne) |
| DELETE /account/ | Authenticated + re-authentication/confirmation; remove account and associated private data |

Signup payload:
```json
{"full_name":"Demo Citizen","email":"demo@example.invalid","password":"<user-input>","password_confirm":"<user-input>"}
```

Example profile update (IDs are illustrative, not actual geography data):
```json
{
  "date_of_birth": "2005-04-17",
  "birth_year": null,
  "province_id": 3,
  "district_id": 42,
  "local_level_id": null,
  "ward_id": null,
  "target_groups": ["gender.female", "employment_status.unemployed"],
  "occupations": ["student.higher_education.undergraduate"]
}
```

Django validates the date, date/birth-year mutual exclusion, allowed hierarchy, scope ownership and each selected taxonomy token. Reject fields attempting to change user ID, role, permissions or staff status. Keep response to owner only. Gender/family/etc. exist as taxonomy mappings, not duplicate inconsistent standalone values.

### 8.3 Reference endpoints

| Method + path | Purpose |
| --- | --- |
| GET /reference/categories/?lang=en | Stable code, localized label, optional both labels |
| GET /reference/target-groups/?lang=en | Hierarchical nodes with id, code, full_path, parent_path, localized label |
| GET /reference/occupations/?lang=en | Same hierarchy model |
| GET /reference/provinces/?lang=en | Province codes/IDs and names |
| GET /reference/districts/?province_id=...&lang=en | Districts within selected province |
| GET /reference/local-levels/?district_id=...&lang=en | Local levels within district, type and code |
| GET /reference/wards/?local_level_id=...&lang=en | Wards within local level |
| GET /reference/benefit-types/?lang=en | Original amount types + display labels |
| GET /reference/statuses/?lang=en | UI labels for timing/admin states |

These may be cached on the client for a session; public reference data may be shared-cacheable. Do not hardcode option lists in the individual page components. A consolidated reference endpoint is acceptable if agreement is recorded in OpenAPI and both sides updated.

### 8.4 Scheme endpoints

| Method + path | Purpose |
| --- | --- |
| GET /schemes/ | Published catalogue cards + filters/search; current version only |
| GET /schemes/recommended/ | Ranked catalogue cards; current user's relevance reasons |
| GET /schemes/:id/ | Full localized detail with sources and actual status |
| GET /schemes/:id/preview/ | Optional compact response; alternatively reuse detail endpoint |
| GET /schemes/:id/sources/ | Optional if detail already includes sufficient provenance |

List query parameters:

```text
?q=scholarship
&category=education,social_security
&government_level=provincial
&target_group=age_based.adolescent
&occupation=student
&amount_type=beneficiary_amount
&geography_level=district_level
&province_id=3
&district_id=42
&local_level_id=...
&ward_id=...
&status=active,unknown
&include_unavailable=false
&recommended_only=false
&sort=latest
&page=1
&page_size=20
&lang=en
```

- Multiple values per field can be comma-separated; document one convention. Reject unknown enum codes, invalid geography IDs and contradictory filters.
- Selecting a specific location should match schemes covering it (nationwide + matching ancestors and matching specific area when known). A broad region filter may include schemes specifically offered in its descendants and broader schemes covering it; distinguish this catalogue filtering behavior from recommendation match, which must not infer an unknown ward.
- `geography_level` optionally narrows scope separately. Issuing government level is independent.
- Define default list ordering as known issue_date descending, null last, then scheme UUID ascending; `sort=relevance` only when search/recommendation ranking is available. Other sensible sort keys may be added. Avoid sorting by misleading nominal amounts across benefit types.
- Expired/closed/cancelled/suspended/superseded records available via explicit filter/include_unavailable, not default catalogue. A directly bookmarked expired scheme remains in saved endpoint.
- In production only is_demo=false published records are served. Demo mode is explicit and environment-controlled and must label demo data in UI/response.

**Example card DTO (illustrative sample, not a verified programme):**

```json
{
  "id": "c5000000-0000-4000-8000-000000000001",
  "version_id": "c5000000-0000-4000-8000-000000000002",
  "slug": "demo-student-support",
  "scheme_name": "Demo student support",
  "description": "Illustrative education support programme.",
  "categories": [{"code": "education", "label": "Education"}],
  "issue_body": "Demo authority",
  "government_level": "local",
  "scope_label": "One municipality (demo)",
  "benefit_summary": "NPR 2,500 per selected beneficiary, once",
  "amount": {"type": "beneficiary_amount", "value": "2500.00", "currency": "NPR"},
  "status": "unknown",
  "application_deadline": null,
  "application_deadline_display": null,
  "scheme_expiry_date": null,
  "scheme_expiry_display": null,
  "issue_date": null,
  "is_saved": false,
  "is_recommended": true,
  "recommendation_reasons": ["occupation"],
  "primary_source": null,
  "is_demo": true
}
```

API amount value is decimal string or null (uniformly). UI uses benefit_summary with qualifiers, not raw integer + guessed frequency. This API DTO is not the model output schema. On a detail response include the same card fields plus:

```text
target_groups: [{code, label}]
occupations: [{code, label}]
min_age, max_age: integer | null
benefit: string | null
benefit_frequency: {code, label} | null
frequency: integer | null
eligibility: string[]
exclusion: string[]
required_documents: string[]
procedure: string[]
geography: [{level, province_id, district_id, local_level_id, ward_id,
             province_name, district_name, local_level_name, local_level_type, ward_number}]
issue_date_display, opening_date_display, start_date_display: string | null
application_open_date, scheme_start_date: ISO DATE | null
application_deadline, scheme_expiry_date: ISO DATE | null
deadline_type: fixed | rolling | relative | multiple | unspecified
administrative_status: normal | suspended | cancelled | superseded
sources: [{document_id, title, reference, relationship_type, is_primary,
           source_page_url, direct_document_url, source_status,
           publication_date_display, document_type, page_number, section_reference,
           evidence: [{field_name, text, page_number}]}]
updated_at: ISO timestamp
```

Use a defined source DTO for primary_source instead of just URL so UI can display link status. For a no-source demo it is null. Real details include published source links; demo placeholder must not masquerade as an official link. Evidence never translated. All localized values come from appropriate translation row and taxonomy labels. One scheme UUID never changes on language switch.

### 8.5 Bookmarks endpoints

| Method + path | Behavior |
| --- | --- |
| GET /bookmarks/?lang=en&page=1 | Current user's saved scheme cards + saved_at, including expired/unavailable states where published |
| PUT /bookmarks/:scheme_id/ | Idempotently save, return saved state; unique DB constraint |
| DELETE /bookmarks/:scheme_id/ | Idempotently remove; return 204 |
| GET /bookmarks/count/ | Optional quick count; alternatively use list count |

The client can use optimistic mutation only with rollback on failure and query invalidation; simultaneous clicks must not cause duplicate saves. No reliance on localStorage for real bookmarks. A logged-out person must not be able to read or mutate another user's saves.

### 8.6 Admin/manual scheme operations

For this phase use Django Admin, extended with a safe manual editing/publish workflow, or a small authenticated staff-only interface if desired. Do not build a full admin dashboard unless needed. Admin actions:

- Manage reference authorities/source records and import vetted geography.
- Create draft scheme or add a revision to existing identity.
- Enter or import verified facts, both translations, categories, occupation/target paths, scope, date normalization and direct source references.
- Preview as a citizen, detect missing/invalid fields, review conflicts and publish in one atomic operation.
- Explicitly mark cancellation, suspension, archive or amendment via a new revision or appropriate publication action; retain history.
- Never permit unrestricted ordinary-user scheme writes. Use Django permission checks, audit staff publications, and treat draft data as private.
- A management command can import validated demo fixtures. The same publisher service is called by manual and fixture workflows.

---

## 9. Authentication, security, accessibility and privacy

### Authentication/session model

Use a same-origin browser session. During development configure Vite proxy for `/api` to Django; in production serve both via one origin. Flutter/native clients or third-party apps are out of scope; if needed later design an explicit auth mechanism. Do not store bearer tokens, passwords or full profile in browser localStorage. Session cookie HttpOnly and Secure in production, with appropriate SameSite policy; CSRF remains enabled for login/signup/logout and all other mutations. The UI initializes CSRF before mutation and includes correct token header. Use HTTPS; do not disable certificate checks.

- CSRF endpoint returns or sets token for client; implement login CSRF explicitly because anonymous requests also need protection.
- Password hashing/validation through Django auth; secure password reset optional locally, required for public rollout.
- No open CORS wildcard or arbitrary allowed origins. Restrict allowed hosts/origins, validate redirects.
- Rate-limit auth endpoints and sensitive actions; use consistent errors to prevent enumeration; production rate limiter appropriate to deployment.
- Serve safe content security policy and security headers; render extracted textual information as plain text; never dangerously inject raw HTML from notices.
- Do not expose staff endpoints or bypass permissions in mock mode. Validate authorization on every request, not only route guards.
- Do not call or fetch external scheme URLs from the backend in a citizen request. Later ingestion service applies allow-list, DNS/IP checks, request limits and file-type validation.

### Data privacy

Collect only user attributes relevant to recommendations and account management. Sensitive group selections optional, explicit consent, ability to clear them. Minimize PII in logs, do not use citizen data as training data, do not expose profile details to public requests/analytics. Admin role access to private profiles should be limited to necessary support. Protect database credentials; encrypt transport; configure private backups, retention, account deletion and access policy before real deployment. No need for citizenship scans, bank details or medical records.

### Accessibility

Use semantic HTML and labelled inputs, sufficient colour contrast, keyboard navigation and visible focus rings. Quick preview must support Escape, a close button, focus restoration and screen-reader labels. If modal on mobile, trap focus while open; a desktop nonmodal inspector should not trap focus. Bookmark state uses aria-pressed; cards should have a clearly labelled title button/link and separate bookmark control rather than nested interactive controls. Announce errors, loading and save feedback using accessible live regions. Respect reduced motion; support zoom and both scripts without layout breakage.

---

## 10. Temporary development data and ingestion interface

### Seed data now

Frontend/backend development must proceed without scraper or model.

1. Seed all fixed taxonomy values by reading the supplied exact EN/NE schema enums. Zip corresponding options after checking equal ordering/counts; persist hierarchical paths with correct parents. Use idempotent data migration or management command. Do not hardcode translated codes from UI labels.
2. Import validated reference geography supplied by team. If source unavailable, use an explicitly limited pilot reference set and document omitted areas.
3. Create a minimum of 20–30 clearly marked synthetic demo schemes, spanning multiple categories, scopes, benefits, target groups, occupation levels, age bounds, ongoing/unknown/closed/upcoming/expired states, source unavailable and multi-source examples. Include both complete and partially known records, multiple categories, multiple geographies, noncash and loan examples.
4. Define dates relative to a fixed test clock or use explicit test fixtures to guarantee state assertions independent of when tests run.
5. Demo scheme names are prefixed/labelled as sample where needed. Use no invented government URLs; null sources or reserved example.invalid URL only in validation tests (not user-facing clickable official links). Demo mode never silently activates in public environment.
6. Use a fixture seed command e.g. `python manage.py seed_demo`, idempotent by deterministic demo IDs. Keep synthetic training JSONL separate: do not dump all 800 generated records into a real citizen catalogue. If reusing training examples for demo, flag is_demo and retain exact input/evidence but do not claim real policy.
7. Include test users with different profiles and no production passwords; use environment/dev-only setup. A clean database should be usable after migrations and seed commands.

### Future pipeline integration envelope v1

Define a Python DTO/Pydantic validator or DRF serializer for a producer envelope. The actual collector/extractor will submit data later (management command/file import or authenticated internal service endpoint — not a public API).

```json
{
  "schema_version": "welfare-extraction-v1",
  "idempotency_key": "producer-generated-stable-key",
  "source": {
    "authority_id": null,
    "source_website_id": null,
    "document_title": "<actual title>",
    "source_page_url": null,
    "direct_document_url": null,
    "official_reference": null,
    "publication_date_raw": null,
    "file_type": "pdf",
    "content_sha256": null,
    "fetched_at": null,
    "archive_storage_key": null
  },
  "document_text": "<actual input passed to model>",
  "output": {
    "english": [],
    "nepali": []
  },
  "model_metadata": {
    "name": null,
    "version": null,
    "run_id": null
  }
}
```

Empty arrays above indicate illustrative envelope shape only; actual model output must contain matching nonempty arrays under the original contract. An actual no-scheme result is one false record per language. The source fields must come from trusted producer/manual input and be validated; do not allow arbitrary public base URL fetch.

**Pipeline boundary functions to implement now:**
- `validate_extraction_output(output, document_text, schema_version)`: schema validation, matching arrays/order, matching shared numeric and enum facts, exact source evidence where present. Reject/flag discrepancies and not infer facts to force agreement.
- `normalize_candidate(record_pair, source_metadata, resolver)`: canonical code mapping, draft DTO, date/geography resolution; leave unresolved values unnormalized and retain raw data.
- `publish_scheme(validated_draft, actor, existing_scheme_id=None)`: permission check, review approval, transaction, relation inserts, stable scheme identity/revision, provenance; return published IDs.
- `import_demo_fixture(...)`: same validation + publication service in explicit demo context.

Implement the DTO, validator and publication method even when model not connected. Ingestion candidates can initially be created by manual staff UI or CLI importer (dry-run default, explicit apply). Once the pipeline is ready, add scrape_runs/extraction_jobs/extraction_candidates/review_logs and idempotent internal ingestion, then connect producer to same service. Automated publish is not required now.

Future ingestion must use content hash/revision identity to prevent reprocessing the same bytes; source URL changes and amendments require reconciliation. Different documents with same scheme names may be genuinely distinct (geography, authority, cycle); never deduplicate solely using title. Use official reference, issuer, coverage, programme cycle, document relation and human review for confident linking. One document can produce many separate scheme candidates. Candidate errors are isolated; no partial publish. The current frontend shouldn't need architecture changes when producer is added.

---

## 11. Implementation order and parallel work breakdown

### Milestone A — Foundation and agreed contracts
- Inspect existing repository/environment and reference HTML. Create repo layout, choose compatible dependency versions, lockfiles, .env.example, compose services.
- Agree OpenAPI and domain codes/DTOs first. Establish code style, CI, separate dev/test DB and secrets.
- Backend: custom Django user, migrations, PostgreSQL connection, session/CSRF auth, health check.
- Frontend: routes, app shell, typography/tokens, auth client, language dictionary, accessible shared components.
- Acceptance: frontend and backend start with documented commands; /health works; protected route behavior works.

### Milestone B — Data and auth/profile
- Implement taxonomy and geography models/seed commands, verified cascading geography endpoints.
- Implement signup/login/logout, owner profile read/update/complete, permissions, account language.
- Frontend signup, login, onboarding and profile forms wired to real API and validation.
- Acceptance: two users can independently sign up/save profile; language persists; geography cannot be inconsistent; optional sensitive fields can be omitted.

### Milestone C — Catalogue, sources, expiry and admin
- Implement schemes/version/translations and normalized mappings, source tables, publication service, timing domain function.
- Staff manual draft/approve workflow or management commands; demo fixtures import.
- Backend list/detail/filter/search/localization APIs.
- Frontend cards, search, filter controls, list loading/empty/error states, details and source display.
- Acceptance: correct schemes retrieved; no draft data leak; English/Nepali values correspond; source URL belongs to selected scheme; expiry behavior passes tests.

### Milestone D — Recommendations, preview, bookmarks
- Backend relevance query/service, exact hierarchy tests, sorted recommendations, bookmark endpoints.
- Frontend recommended section, smooth quick preview, source action, detail navigation and bookmark sync, saved page, mobile responsive layout.
- Acceptance: profile edits change recommendations; partial OR match works; expired schemes aren't recommended but remain saved; no eligibility judgment; preview preserves filter/scroll.

### Milestone E — QA and ship
- Full E2E flow with synthetic data, responsive and keyboard testing, Nepal time/date fixtures, access control/security checks, source and publication tests.
- Production build and configuration, CI migrations/tests, README, OpenAPI, deployment notes and clearly labelled demo environment.
- Document deferred ingest connection and blockers.
- Acceptance: demonstrate on clean setup, no model/scraper dependencies, all routes and selected edge cases work.

### Parallel team split

| Workstream | Owner tasks | Shared dependency |
| --- | --- | --- |
| Frontend | shell, routes, bilingual UI, onboarding, cards, preview, details, saved/profile pages, client/validation/tests | API contract + mock server |
| Backend/catalogue | database, migrations, fixtures, admin, publication, dates/sources, list/detail/search | canonical schema and DTOs |
| Backend/account/recommendations | auth, profile, geography, taxonomy, scoring, bookmarks, permissions | shared models and OpenAPI |
| Integration/QA | CI, mock fixtures, parity tests, browser flows, deploy configuration/documentation | continuous integration |

Frontend may use temporary Mock Service Worker (MSW) fixtures against exactly the documented API while backend work is ongoing. Mock mode only in explicit dev/testing configuration; replace with actual endpoints before declaring implementation done. No separate UI-specific mock data model. Commit small verified changes and coordinate migrations; no one should need the model to start their assigned work.

---

## 12. Acceptance tests and quality gates

Implement automated tests wherever possible; also perform manual cross-language visual review.

| Scenario | Expected behavior |
| --- | --- |
| New account signs up | Secure account created, onboarding route, no access leak |
| Sign in/out | Valid session, invalid login generic error, CSRF protection; logout prevents protected access |
| Duplicate email case | Reject/handle consistently |
| Profile province change | Dependent district/local/ward reset; backend rejects inconsistent IDs |
| Sensitive group skipped | Onboarding can complete without forcing disclosure |
| Profile update | Saved across refresh/login, recommendation cache invalidated |
| Exact age boundary | Inclusive stated bounds; leap day/DOB and Nepal time tested; unknown age no points |
| Hierarchical target | Specific profile matches broader parent; general parent must not infer child |
| Geography nationwide | Low-weight positive relevance; unknown scope not match |
| Local area mismatch + occupation match | Still recommended under OR rule; actual location clearly displayed |
| No profile signal | Not recommended, remains discoverable |
| Multiple tags | No duplicated scheme results/overinflated score |
| Search English/Nepali | Relevant results in both scripts even when different UI locale |
| Combined filters | OR within dimension, AND across dimensions, stable page counts |
| Exact deadline today | Still not closed at date-only Nepal cutoff; exact time handled if stated |
| Deadline passed but expiry future | application_closed, not expired |
| Expiry passed | expired state, excluded from default list/recs, saved record remains |
| Unknown/ambiguous deadline | no inferred active or expired status; original string preserved |
| Explicit rolling scheme | active only if valid source supports rolling access; cancellation overrides |
| Extension/new version | current revision switches atomically, historical source retained, bookmarks stable |
| No amount/noncash/loan | correct display; null not converted into zero; repayable loan never portrayed as a grant |
| Multiple amounts | qualifiers remain in text, no incorrect single amount |
| Click quick preview | correct scheme opens; no page navigation until Open Details |
| Bookmark clicked inside card | only bookmark toggles; no preview action side effect |
| Bookmarks | idempotent write, stable across sessions; users cannot access another user's data |
| Open details | permanent correct scheme ID, all supported fields and source links |
| Missing source URL | no invented redirect; show unavailable |
| Multiple source links | display all with their relationships; current primary selected |
| Language toggle | UI, taxonomy and scheme translation switch, same stable IDs, evidence unchanged |
| Loading/errors/empty state | user can retry; no stale/race result or blank app |
| Draft or demo in production | hidden from ordinary production catalogue |
| Extraction input false record | no published scheme; malformed/unaligned bilingual output rejected |
| Duplicate producer input (future) | safe idempotent processing, no accidental duplicate publication |
| XSS/URL attacks | text rendered safely; dangerous URL schemes refused |
| Authz | direct unauthorized requests blocked regardless of client routing |
| Responsive | no unintended horizontal scroll at 360, 390, 768, 1024, 1440 px; preview mobile sheet works |
| Keyboard | tab navigation, focus, escape close, saved state announced, no nested interactive controls |
| Nepali content | correct shaping, wrapping, legibility, no clipping at zoom |

Backend unit/integration tests should run against PostgreSQL in CI (not just SQLite). Frontend tests should mock same OpenAPI shapes; Playwright E2E against actual server and demo database. Validate migrations from empty database and production build. Fix unintended clipping, inaccessible controls, broken page navigation or console errors before delivery.

---

## 13. Local development and deployment

Provide actual commands in project's README adjusted to chosen layout. Intended workflow:

```bash
# from repo root
cp .env.example .env
docker compose up -d db
# backend environment / dependencies (use actual documented tool)
python backend/manage.py migrate
python backend/manage.py seed_taxonomy
python backend/manage.py import_geography --file path/to/vetted_geography.json
python backend/manage.py seed_demo
python backend/manage.py runserver
# frontend terminal
cd frontend
npm ci
npm run dev
```

These command names are required deliverable interfaces, not existing code. If names differ, record actual commands and make reproducible. Compose may alternatively run all services with built images. Include a clear setup path for Windows and Linux via Docker to avoid environment-specific issues.

### Environment configuration (.env.example)

```dotenv
DJANGO_SECRET_KEY=change-me-for-local-development
DJANGO_DEBUG=true
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
DATABASE_URL=postgresql://aashraya:local_dev_password@db:5432/aashraya
APP_ORIGIN=http://localhost:5173
DEMO_MODE=true
TIME_ZONE=Asia/Kathmandu
```

Illustrative configuration only. Host `db` for Compose containers; if backend runs on host use mapped localhost connection. Never commit real secrets. Avoid shipping DEBUG=true, local passwords, public DB ports or demo mode in production. Use Vite relative API URL, same-origin production reverse proxy, health checks, static build, secure cookies, allowed hosts and CSRF trusted origins correctly configured. Set up backups and restore test, migrations before service startup, logs without sensitive information, least privilege database user, and error reporting. Public launch additionally needs verified geography, reviewed real content, password reset/email configuration, privacy policy and operational moderation.

### Required final artifacts

- Working source code for frontend and backend, not merely HTML prototype or static mock.
- Database schema/migrations and documented reference seed/import workflow.
- Seeded demo dataset clearly distinguishable from live records.
- Typed REST client and OpenAPI documentation, including auth/CSRF, profile, lookup, catalogue, detail, bookmarks, recommendations and publication boundary.
- Translation resources for both languages.
- Automated unit/integration and end-to-end tests, CI configuration.
- README containing exact installation/run/build/test/seed commands and known limitations.
- Brief developer handoff describing how future scraper and model will submit a validated source/extraction envelope and where unresolved dates/duplicates are reviewed.

### Final instruction to the implementing agent

Implement the real application first. Do not wait for the scraping or fine-tuning teams, and do not integrate a placeholder LLM call. Do not modify the agreed 21-field bilingual extraction format arbitrarily. Make the backend independent of its future data producer, preserve source provenance and date uncertainty, and use the existing prototype as visual reference rather than substituting its unverified sample content for real data. Where a detail is unresolved, choose a conservative well-documented default, expose it as configurable where needed, and report the decision. Verify working flows against PostgreSQL and actual API responses before completing the task.

