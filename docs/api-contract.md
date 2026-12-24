# API contract notes

The committed [openapi.yaml](openapi.yaml) defines actual JSON shapes and endpoints, including the consolidated `/reference/` endpoint accepted by the plan. Regenerate it with `python docs/build_contract.py`. TypeScript DTOs in `frontend/src/types.ts` maintain the same contract. Backend contract tests validate live response payloads against these schemas.

Base path: `/api/v1/`. Browser session authentication, HttpOnly session cookie, SameSite=Lax. Before **every mutation**, including signup and login, fetch `/auth/csrf/` and send the returned token in `X-CSRFToken`. Login rotates the CSRF/session tokens. No bearer tokens or profile/bookmark data in localStorage; only a language preference is stored there.

- Authentication: `/auth/signup/`, `/auth/login/`, `/auth/logout/`, `/auth/me/`.
- Owner data: GET/PATCH `/profile/`, POST `/profile/complete/`, PATCH `/profile/preferences/`, DELETE `/account/` with password + `confirmation: "DELETE"`.
- Reference dictionaries: GET `/reference/?lang=en|ne`, including parent paths, province IDs and parent IDs for cascading fields.
- Discovery: GET `/schemes/`, `/schemes/recommended/`, `/schemes/{uuid}/`. Detail payload is reused for preview; no separate preview endpoint.
- Bookmarks: GET `/saved/`, idempotent PUT/DELETE `/bookmarks/{uuid}/`.
- Health: GET `/health/`, public database check.

Lists return `{count,page,page_size,results}`. Default page size 12; maximum 100. Recommended initial view requests 3. Saved order is newest save first; catalogue order is issue date descending/null last then stable scheme UUID. `sort=relevance` ranks by capped internal signals; no score is exposed to citizens.

`q` searches titles, summaries, benefits, issuer labels and source references in both scripts, independent of UI language. Category, target group, occupation, authority government level, benefit type, scope and status accept comma-separated stable codes. OR within one dimension, AND across dimensions. IDs are validated against reference tables. Location filtering includes covering ancestors/nationwide and schemes explicitly within the selected region. Unknown coverage is not nationwide. Unknown query fields/codes, invalid pagination and inconsistent region combinations return validation errors.

`include_unavailable=true` allows closed/expired/admin-unavailable states. An explicit `status` filter also includes that state. Defaults exclude unavailable states. Saved/detail access retains published expired records. `recommended_only=true` uses the same backend OR predicate as recommendations. Explicit nationwide coverage is a low-weight location match; profile edits invalidate recommendations in the client.

`lang` defaults to the account preference. Taxonomy identifiers, scheme UUIDs and evidence never change between language views. Normalized dates are Gregorian ISO strings; original date text is separate. Monetary values are exact **decimal strings**, nullable, with independently nullable currency; zero is never substituted for missing data. `frequency` means intended beneficiaries, not payment period.

Unauthenticated access returns 403 under session authentication. Errors are DRF detail/field maps or validation arrays; the client displays localized error messages. Invalid credentials have the same response regardless of registration. Sensitive action endpoints use a development auth throttle (20/hour per key); a distributed limiter and password reset/email flow are public-launch prerequisites.

Producer publication is a staff-only Python/CLI boundary, not a public API. See the developer handoff. Deferred notifications, application submission, uploads, eligibility decisions and model calls have no API routes.

Profile birth dates: clients submit `date_of_birth_bs` in Bikram Sambat YYYY-MM-DD (Nepali digits and slash separators also accepted). The API converts to Gregorian `date_of_birth` for storage/age calculations and returns both representations. Gregorian DOB is read-only. `birth_year` is no longer accepted. DOB is required for saving a profile and completing onboarding; older accounts without DOB must complete onboarding again.

The profile UI now displays gender separately under Personal information, backed by the existing gender taxonomy mapping to preserve saved selections. The BS DOB calendar uses authenticated `GET /reference/birth-calendar/?year=2080&month=1`: returns the month length, Sunday-first weekday offset, selectable days, minimum supported year and Nepal-local current BS date. Omit year/month for the current month. Future days and months are unavailable.
