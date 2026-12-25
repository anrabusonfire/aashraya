# Developer handoff

Read `backend/core/ingestion.py` for the versioned boundary. The exact 21-key English/Nepali schemas are preserved in `docs/schemas/`. The fixture path uses the same validator and publication service as reviewed real candidates.

1. A trusted producer supplies `schema_version: welfare-extraction-v1`, a stable `idempotency_key`, `source`, `document_text`, paired `output.english`/`output.nepali` arrays and optional model metadata. The app makes no external fetches.
2. `validate_extraction_output` checks exact schemas, order/count alignment, shared numbers, fixed vocabulary correspondence, structured geography codes/ward numbers and verbatim evidence. False records return no publishable candidates. Semantic alignment of translated free text still requires human review.
3. `normalize_candidate` retains raw pairs/source metadata, validates HTTP(S) URLs, resolves explicit nationwide coverage or calls a trusted geography resolver. Unresolved raw values are retained on `Draft.unresolved`; publication is blocked. Calendar conversions and conflicting deadlines require review; they are never guessed.
4. A reviewer sets verified normalized facts on `Draft.facts` (authority, date fields, administrative status, currency only if established), resolves `Draft.geography`, marks `approved=True` and supplies a reviewed specific primary source URL. Production rejects missing reviewed primary URLs. Originals are exact text snapshots, not reconstructed summaries.
5. `publish_scheme` checks staff status and demo restrictions, locks an existing scheme identity if supplied, writes a new revision/translations/mappings/sources/evidence, and switches current flags atomically. Failure rolls back all writes. Pass `existing_scheme_id` only after reconciling authority, reference, coverage and programme cycle. Never merge by title alone.

`import_candidates --file ...` defaults to validation only. `--apply --approve --actor ...` is an explicit staff review action. It rejects already-published content hashes, instead of silently duplicating or deciding that a document is an amendment. Future candidate/review/idempotency tables and worker scheduling remain deferred; persist producer keys and unresolved envelopes when adding that pipeline. Batch CLI publication is wrapped in one transaction. There is no LLM, scraping or OCR stub to replace.

## Vetted geography import

The pilot contains only two districts and no fabricated municipality/ward counts. Supply a reviewed source with the following shape (values below illustrate the format, not additional geography):

```json
{
  "reviewed": true,
  "source": "reviewed dataset reference and revision",
  "districts": [{"code":"dataset-district-code","province":"bagmati","name_en":"Reviewed district","name_ne":"समीक्षा गरिएको जिल्ला"}],
  "local_levels": [{"code":"dataset-local-code","district":"dataset-district-code","name_en":"Reviewed local level","name_ne":"समीक्षा गरिएको पालिका","type":"municipality"}],
  "wards": [{"local_level":"dataset-local-code","ward_number":1}]
}
```

Run `python backend/manage.py import_geography --file vetted.json`. Imports are transactional and keyed by source codes. Do not mix pilot aliases and real dataset IDs without an explicit migration/reconciliation. Parent chains are validated on profile and coverage writes. Publishing a province/district/local/ward scope requires exactly its known ancestor chain.

## Deliberate decisions and remaining launch work

- Consolidated taxonomy table and reference endpoint reduce duplicate code while preserving exact schema tokens.
- Profile selections are optional apart from province/district for initial completion. Sensitive branches require consent; revoking consent in UI clears those selections. Gender/family attributes use taxonomy mappings.
- Proposed recommendation weights are implemented exactly, capped per dimension; numerical birth-year matching is skipped conservatively. Unknown coverage has no location signal; mismatched location does not override an occupation match.
- Source originals remain their original language, even in the other UI language. No invented URL or nominal amount is seeded.
- Scheme lists compute timing/relevance over prefetched candidates in Python for the MVP. Move candidate filtering/ranking into PostgreSQL when real data volume warrants it.
- Same-origin cookies/CSRF work through Vite or Nginx. HTTPS, email/password reset, shared rate limiting, vetted nationwide content/geography, backups/restore and a published privacy policy are prerequisites for public use.
- Docker files/CI are provided; Docker could not be run on this machine because it is absent. Native tests used real portable PostgreSQL. No deployment has occurred.
