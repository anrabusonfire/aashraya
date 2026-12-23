# Aashraya · आश्रय

Repository history: [module credits and reconstructed import timeline](CONTRIBUTORS.md).

Local scheme extraction: [Qwen3.5 setup and workflow](docs/qwen-scheme-extraction.md). Usable extracted text now flows through local Qwen into validated bilingual scheme drafts with original evidence; publication stays in the admin editor.

Current prototype behavior: [Automatic one-time ingestion](docs/one-time-ingestion.md). New websites are ingested on addition/startup; periodic polling and revisits are disabled.


An English/Nepali welfare discovery app built from the supplied implementation plan and visual reference. React + TypeScript + Vite, TanStack Query, React Hook Form/Zod, Django REST Framework and PostgreSQL. All catalogue, profile, recommendations and bookmarks come from the API.

The app includes signup/login/logout, onboarding, profile editing/deletion, cascading reference fields, bilingual search and filters, recommendations, an accessible quick preview, full source/details pages, persistent bookmarks and read-time timing states. It does not decide eligibility or accept benefit applications.

## Quick start: Docker (Windows or Linux)

Install Docker Desktop with Compose, then run from this directory:

```sh
cp .env.example .env
docker compose up --build -d
docker compose exec backend python backend/manage.py seed_taxonomy
docker compose exec backend python backend/manage.py seed_geography
```

On PowerShell, replace the first command with `Copy-Item .env.example .env`. Open **http://localhost:8080** and create your own account. There is no shared demo password. The fixture review account is inactive and has an unusable password. Data survives container restarts. `docker compose down` stops the app and preserves its data volumes.

The app uses real source records only. Synthetic schemes, documents, authorities and the fixture account have been removed. Address selectors now use the pinned [community geography dataset](backend/fixtures/geography/SOURCE.md): 7 provinces, 77 districts, 753 local levels and 6,743 ward numbers. Only reviewed published records appear publicly; model suggestions remain drafts.

## Already prepared on this Windows workspace

Dependencies and portable PostgreSQL are available in ignored `.venv/`, `frontend/node_modules/` and `.local/`. No Windows service was installed. The local database uses port **55432**. Use three terminals:

For a convenient restart, run `powershell -ExecutionPolicy Bypass -File .\start-local.ps1` from this directory. It starts missing local services in hidden windows, leaves already-running ports alone, and writes logs to `.local/`. The equivalent foreground commands are below.

```powershell
# Terminal 1: database (omit if already running)
& .\.local\postgres\pgsql\bin\postgres.exe -D .local/pgdata -p 55432 -h 127.0.0.1 -c shared_buffers=32MB -c max_connections=40

# Terminal 2: API
$env:DJANGO_DEBUG='true'
$env:DEMO_MODE='false'
$env:DATABASE_URL='postgresql://aashraya:local_dev_password@127.0.0.1:55432/aashraya'
.\.venv\Scripts\python.exe backend/manage.py runserver 127.0.0.1:8000

# Terminal 3: frontend
cd frontend
npm run dev -- --port 5173 --strictPort
```

Open **http://127.0.0.1:5173**. Stop foreground processes with Ctrl+C. The local password is development-only; never reuse it in deployment. Sandbox-local networking may require running these commands in a regular terminal.

## Fresh native development setup

Requires Python 3.14, Node 24 and PostgreSQL 18 (or a compatible supported PostgreSQL). The pinned Django 5.2 release supports Python 3.14. The browser uses relative `/api/v1/` requests; Vite proxies them to port 8000.

```sh
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
```

Create a database and owner through your PostgreSQL tools. Set the following environment variables in your terminal (PowerShell uses `$env:NAME='value'`; Bash uses `export NAME='value'`). Django does not implicitly load `.env` for native commands; Compose does.

```dotenv
DJANGO_DEBUG=true
DEMO_MODE=false
DATABASE_URL=postgresql://aashraya:local_dev_password@127.0.0.1:5432/aashraya
```

```sh
python backend/manage.py migrate
python backend/manage.py seed_taxonomy
python backend/manage.py seed_geography
python backend/manage.py runserver 127.0.0.1:8000
# In a separate terminal:
cd frontend
npm ci
npm run dev
```

Seed commands are idempotent. Demo dates are anchored to the date on first seed; tests use explicit clocks for date boundaries. Restarting does not shift deadlines or rewrite approved records. Health: `/api/v1/health/` checks a live database connection.

## Verification

Run backend tests with the environment variables above and an isolated database owner permitted to create a **test database**. Never target a production database. pytest-django creates and removes `test_aashraya` automatically.

```sh
python backend/manage.py check
python backend/manage.py makemigrations --check --dry-run
pytest -q
cd frontend
npm test
npm run build
# API + Vite must already be running with a seeded demo database:
npx playwright install chromium
npm run e2e
```

The E2E test creates and deletes its own citizen account. It tests auth guards, signup, onboarding, save/refresh/login persistence, bilingual content/evidence, search and back navigation, profile updates, account deletion, mobile focus trap/Escape, and horizontal overflow at 360, 390, 768, 1024 and 1440 pixels. It uses the real API and PostgreSQL. Set `CHROMIUM_PATH` only to reuse an existing local Chromium executable; CI installs the browser normally. CI also starts PostgreSQL, validates migrations, runs backend/frontend tests, builds the client and runs E2E.

## Data, publication and future ingestion

The original schema files are copied byte-for-byte into [docs/schemas](docs/schemas). They determine all 24 category, 74 target and 25 occupation tokens, including parent paths. No additional occupation vocabulary is invented. Display labels are separate from exact extraction tokens.

The normalized Django model groups the three taxonomies into one table with a `kind` discriminator. Explicit foreign keys, M2M mapping tables and constraints preserve ownership and relationships. Approved schemes use stable UUID identities and immutable revisions; publishing a revision switches the current pointer within one transaction under a row lock. Bookmarks retain the stable identity.

For staff review, create an account with `python backend/manage.py createsuperuser`. The admin now provides website and scheme management; historical revisions and source records remain read-only. See [Admin guide](docs/admin-guide.md) for login and editing. The reviewed CLI/service also remains available:

```sh
python backend/manage.py import_candidates --file reviewed-envelope.json
# After reviewing evidence, exact source links, dates and geography:
python backend/manage.py import_candidates --file reviewed-envelope.json --apply --approve --actor reviewer@example.org
```

Import defaults to dry run. The versioned producer envelope follows the original plan. `validate_extraction_output`, `normalize_candidate`, `publish_scheme` and `import_demo_fixture` are in `backend/core/ingestion.py`. Validation checks both exact JSON schemas, aligned arrays, numeric/enum consistency and literal source evidence. Unresolved geography remains in the draft and blocks publication. Staff supplies reviewed normalized date/geography facts to the publication service; no calendar conversion or omitted facts are guessed. CLI supports nationwide/resolved-free records; unresolved candidates require a resolver and review before applying.

Repeated already-published document content is rejected for reconciliation. A future queue must persist producer keys/candidates and resolve amendments to the existing scheme ID. The importer never deduplicates by title and never fetches external URLs. The document scraper now uses separate durable workers; it has no model dependency or paid API call. See the scraper runbook below.

To replace pilot reference data, run `import_geography --file vetted.json`. File format and review limitations are in [docs/developer-handoff.md](docs/developer-handoff.md).

## Deployment boundaries

Docker configuration is included but was not executable in this workspace because Docker is not installed. Native PostgreSQL, API, frontend build and browser flows are the validation path used here. This is a functional local MVP, not a public deployment.

Before public launch: import reviewed nationwide geography and real scheme content, turn `DEMO_MODE=false`, set `DJANGO_DEBUG=false`, use a new strong secret/database password, set exact hosts/origins, terminate HTTPS at Nginx (and forward the trusted protocol), configure email/password reset, deploy an appropriate shared rate limiter, create a privacy/retention policy, and verify private backups and restore. Production settings refuse demo mode or the built-in development secret. The backend and database have no public Compose ports; the sample web port binds to loopback only. Configure TLS before exposing the site. Local in-process auth throttling is not a distributed production limiter.

No database backups, public deployment, paid services, production monitoring or model inference were activated. Bounded development scraping and OCR are documented below. Exact-time deadlines and expiry are supported in the service/API; raw date wording is always retained. Catalogue filtering currently calculates timing and relevance in Python over candidate revisions; larger real catalogues should move these predicates/ranking into indexed PostgreSQL queries.

API: [OpenAPI](docs/openapi.yaml) · [Contract notes](docs/api-contract.md) · [Data dictionary](docs/data-dictionary.md) · [Developer handoff](docs/developer-handoff.md).

## Geography and profile form update

Run `python backend/manage.py seed_geography` to import or refresh the bundled reference snapshot. Existing pilot district IDs are preserved. Occupation and optional group selectors now support search, group filters, selected chips and removal. Sensitive selections still require consent. No automated tests were run for this update, as requested. The data source is community maintained and has not been independently government certified.

## Required BS birth date

Install the updated pinned Python requirements and restart the API. Profiles now require a Bikram Sambat birth date entered as YYYY-MM-DD, accept Nepali digits, and convert server-side with `nepali-datetime`. AD remains the internal date for accurate age calculations. The birth-year input is removed; legacy database values are cleared on the next profile save rather than used to guess a birth date. Checklist group headings stay in the dropdown, while only terminal choices appear as checkboxes. No automated tests were run for this update.

The BS birth-date input is now a calendar dialog: choose a year and month, then click a day. Gender is shown under Personal information and removed from the group picker. No automated tests were run for this follow-up.

## Discovery and scheme page styling

Discovery now has a category rail, removable URL-backed filters, latest/relevance sorting, card/list layouts and selected-preview highlighting. Scheme details include section navigation, copy-link feedback and a more legible benefit/source layout. The styling uses existing tokens and CSS only, with responsive and reduced-motion rules. No dependencies or backend changes were needed; no automated tests were run for this update.

## Document scraper engine

The scraper archives official notices and attachments, extracts native text and Nepali/English OCR, and stores immutable versions with source provenance in PostgreSQL. It includes durable fetch/extraction workers, scheduling, staff inspection and an internal reviewed-text handoff. It does not publish schemes.

The bot identifies itself with creationdistrict25@gmail.com. Crawling services now start with the app. New URL-only enrollments activate after checks pass; historical disabled seeds remain disabled until automatic setup is requested. The bounded developer ingestion collected 24 identities and extracted two real PDFs; both require staff review. No automated tests were run.

Setup and all operational commands: [Scraper runbook](docs/scraper_runbook.md). Source scopes and verification: [Source registry](docs/source_registry.md). Actual results and remaining limits: [Verification report](docs/scraper-verification.md).

## Admin website and scheme management

Open /admin/ with a staff account. Websites now have one setup form covering their existing database registry, scraper settings and main listing. Schemes can be added and edited bilingually; every save creates a new revision. Deletion removes active entries while preserving history and evidence.

See [Admin guide](docs/admin-guide.md) for account creation, URLs and workflow. Apply migrations and restart the backend after updating. No automated tests were run for this change.

## Automatic website enrollment

Admin → Manage websites → Add website now asks for one URL and an Add Website click. Background discovery configures notice/legal/publication sections, selectors, attachment locations and defaults, checks real samples and activates passed sources. Exceptions show a progress/report page with access clarification or advanced repair controls. See [Automatic setup guide](docs/automatic-website-setup.md).

start-local.ps1 and the local backend serving process now start the website-intake worker, fetch worker, extraction worker and parser automatically. Docker Compose starts the separate scraper services by default. Restart the backend once after updating. The optional AI fallback needs a globally configured endpoint/model; no paid calls or automated tests were run.

## Real data only

Demo mode is disabled. Migration core.0005 removes previously seeded synthetic records and their references. The homepage reads published records from the database and shows an empty state when none are published, without simulated scheme cards or citizens. Real scraped documents and Qwen drafts are retained.
