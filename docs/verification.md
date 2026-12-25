# Local verification

Verified on Windows with Python 3.14.3, Node 24.13.1 and portable PostgreSQL 18.7.

- **28 backend tests passed** against PostgreSQL, including clean migrations, exact bilingual vocabulary, signup/session/CSRF, private profile validation, sensitive consent, account deletion, search/filtering, recommendation changes and hierarchy, Nepal cutoff/age boundaries, bookmarks, publication rollback/revisions, unsafe URL rejection and OpenAPI payload validation.
- **3 frontend unit tests passed** for source URL handling and translation resources.
- **1 complete Playwright journey passed** against actual Vite + Django + PostgreSQL, including signup, onboarding, search, preview, save/remove, refresh/login persistence, bilingual source evidence, language persistence, profile updates, account deletion, mobile focus/Escape and five viewport widths (360, 390, 768, 1024, 1440).
- TypeScript and Vite **production build passed**. Upstream Zod PURE-comment warnings are informational and do not prevent the build.
- `manage.py check` passed; `makemigrations --check --dry-run` reported no changes.
- Schema file SHA-256 hashes match the originals in Downloads exactly.
- Portable PostgreSQL ZIP SHA-256 matched the publisher's checksum before extraction.
- Desktop and fully loaded Nepali mobile screenshots were inspected; exported as `discover-desktop.png` and `discover-mobile-nepali.png`.
- The restart script passed PowerShell syntax parsing.

Docker and GitHub Actions definitions are included but were not executed locally because Docker is absent. No public deployment or real government-content verification was performed. The pilot geography/data and public-launch prerequisites are described in the README.
