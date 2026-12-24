# Data dictionary

`backend/core/models.py` and the committed Django migration are schema authorities. PostgreSQL JSON fields retain typed text arrays; shared facts and identities are normalized.

| Entity | Purpose and constraints |
| --- | --- |
| User | UUID, case-insensitive unique email, Django password hashing, staff permissions, language |
| Profile | Owner one-to-one, optional exclusive DOB/birth year, geography FKs, explicit completion timestamp and sensitive consent |
| Term | Exact paired schema codes, `kind` category/target/occupation, parent FK, unique kind+path |
| Profile mappings | Unique Django M2M owner/term pairs; serializer validates kind and removes redundant branches by rejecting parent+child combinations |
| Province/District/LocalLevel/Ward | Parent FKs, unique reference codes, unique positive ward number within a local level |
| Authority | UUID, bilingual labels, government level independent of geographical coverage |
| Scheme | Permanent UUID/slug, publication state, demo flag; bookmark identity |
| Revision | UUID, version number, partial unique current revision, age bounds, decimal amount, beneficiary count, verified dates/exact cutoffs, deadline kind and admin state |
| Translation | Unique revision+language, localized names/free text, original raw dates; text lists stay arrays |
| Revision mappings | Unique category/occupation/target M2M pairs; capped relevance prevents duplicate inflation |
| Coverage | One scope per row, explicit consistent ancestor FKs; no row means unknown |
| SourceWebsite | Metadata only; no fetch/scheduler |
| SourceDocument | UUID, exact source URLs, title/reference/type/status/review flag, demo flag |
| DocumentVersion | UUID, immutable input text and SHA-256 content identity, unique document+version |
| SchemeSource | Revision↔document-version relation, one primary source maximum, relation kind |
| Evidence | Literal original text excerpts and checked character offsets in stored input |
| Bookmark | Unique owner+scheme, saved timestamp; cascade on account deletion |

The taxonomy consolidation deliberately replaces three structurally identical tables, without changing fixed vocabularies or extraction fields. Framework auth/session/admin tables are managed by Django. Taxonomies, approved revisions and source snapshots are read-only in the staff admin; corrections use the atomic publication service. Direct DB access remains an operational privilege.

Timing priority: explicit administrative state → verified expiry → future start/open → passed application deadline → verified active/rolling → unknown. Date-only cutoffs are inclusive through the day in Asia/Kathmandu. Issue dates and unreachable URLs do not establish expiry. Unknown DOB gives no numeric-age signal; year-only birth input is stored but numeric matching is conservatively skipped.

Raw geography/date/issuer ambiguities stay unresolved at ingestion; no inference fills null facts. Full national reference data and reviewed original scheme sources are external data dependencies, not fabricated seed content.
