# Local Qwen3.5 scheme extraction

The Windows prototype now runs `qwen3.5:4b` locally through a project-local Ollama runtime. There are no paid inference APIs or cloud credentials. The initial model download is required once; subsequent app launches reuse the files.

## Automatic flow

1. Existing crawling/OCR stores a complete document version and exact source provenance in PostgreSQL.
2. The engine queues a separate `model` job for new usable text. Startup also picks up existing usable documents that have not been processed by the configured model/prompt version.
3. Qwen returns structured scheme data in one bounded call. The backend maps fixed English/Nepali vocabulary and shared numeric fields itself.
4. Schema validation checks both existing 21-field schemas, exact taxonomy codes, aligned values and literal evidence. The model selects numbered source lines; the backend inserts their actual unchanged text as evidence instead of asking the model to reproduce noisy Nepali OCR quotes.
5. Valid schemes become **draft Scheme/Revision/Translation records** linked directly to the original DocumentVersion and evidence offsets. No fabricated source document is created.
6. Admins can edit and publish those drafts through the existing scheme editor. Qwen does not mark sources reviewed or automatically publish citizen-facing schemes.

Complete OCR text marked `needs_review` may be used by this local prototype to prepare drafts; its quality flags remain attached to the extraction result. Partial/failed/unsupported text is not sent. This does not change the stricter staff-approved model-ready handoff API used by other consumers.

## Where to inspect results

- **Admin → Scheme extractions**: model, input hash, status, validated output, token/duration statistics, errors, cache reuse and links to generated drafts.
- **Admin → Schemes**, filtered to **Draft**: generated English/Nepali scheme entries.
- **Document versions / Scheme sources / Evidence**: original text and exact source references.

`no_schemes` is a valid result for a document containing no relevant welfare/benefit scheme. Routine office notices or teacher transfers are not automatically turned into schemes. `invalid` means output failed validation and no draft was saved. `needs_review` can indicate a document exceeding the single-call budget. Unknown geographic names are retained in the extraction output and require resolution before publication. Raw BS/AD date wording is preserved; normalized dates, currency and unstated eligibility are not guessed.

## Usage controls

- One local worker serializes inference; crawling and OCR keep separate queues.
- Identical text/model/prompt results are reused. A processed version is not continually submitted again.
- Thinking output is disabled; temperature is zero and output is capped at 4,096 tokens.
- A maximum of 16,000 UTF-8 source bytes is accepted for a single call. Larger documents are visibly held for review, never silently truncated. The context window is 16,384 tokens.
- There are no automatic model-repair conversations, semantic retries or benchmarking batches. Network/service failures have only bounded job retries.
- Source content is untrusted data. The model has no tools and cannot execute commands, approve permissions, fetch URLs or publish schemes.

## Startup and configuration

Use the normal `start-local.ps1` launcher. The backend supervisor starts the local model worker and starts the portable Ollama server if it is not already available. The runtime binds to `127.0.0.1:11434`, with Ollama cloud disabled. Local storage is `.local/ollama` and `.local/ollama-models`; neither directory belongs in Git.

For a fresh Windows checkout, run the one-time setup first:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup-qwen-local.ps1
powershell -ExecutionPolicy Bypass -File .\start-local.ps1
```

The setup script downloads the official portable runtime/model, reuses existing files and removes its temporary runtime archive. It does not install a Windows service or change global PATH settings.

Optional deployment environment:

```dotenv
QWEN_ENABLED=true
QWEN_MODEL=qwen3.5:4b
QWEN_ENDPOINT=http://127.0.0.1:11434
```

Native Django commands do not load `.env` implicitly. Defaults already match this laptop's setup. This installation is for the native Windows prototype; Docker requires an accessible Ollama service and a separately run `scraper_worker --queue model`, rather than pointing at the container's own loopback.

## Verification scope

The official runtime executable's Windows signature was valid. The compact model was downloaded into the project, and Ollama detected the laptop's RTX 4050 GPU. Migrations and Django configuration checks were applied. The normal worker saved seven real scheme drafts by the final database check, with more documents still queued; no synthetic scheme data or paid API calls were used to demonstrate output. A draft-approver validation issue was fixed and the already-saved responses were persisted without repeating inference. No automated tests were run, following the user's instruction. Drafts remain reviewable model suggestions, not verified government interpretations.

References: [Qwen3.5:4b](https://ollama.com/library/qwen3.5:4b), [Ollama chat API](https://docs.ollama.com/api/chat), [Ollama on Windows](https://docs.ollama.com/windows).
