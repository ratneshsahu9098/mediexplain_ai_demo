# MediExplain AI — Backend

FastAPI backend for report upload, document processing, structured extraction, rule-based analysis, and AI explanations.

## Requirements

- Python **3.10+**
- Tesseract OCR (optional, needed for scanned reports)
  - Windows: install from <https://github.com/UB-Mannheim/tesseract/wiki>
  - Set `TESSERACT_CMD` in `.env` if it is not on `PATH`
- Qdrant (needed for the Phase 6 RAG chatbot)
- Ollama + a Qwen model (optional, needed for LLM explanations and answers; RAG
  falls back to retrieved evidence when the model is offline)

## Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item ..\.env.example .env
uvicorn app.main:app --reload --port 8000
```

- Swagger UI: <http://localhost:8000/docs>
- Health: <http://localhost:8000/api/health>

PostgreSQL and Qdrant are required for real use. Start them from the repository root before the API:

```powershell
docker compose up -d postgres qdrant
```

The API applies Alembic migrations automatically on startup (`AUTO_MIGRATE=true`).
The `data/` directories are created automatically on first start.

The first RAG request downloads
`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (~470 MB) into the
Hugging Face cache; later runs load it from disk. Without internet access the
first download fails and RAG endpoints return `503`.

For a quick SQLite fallback without Docker, set
`DATABASE_URL=sqlite:///./mediexplain.db`; the schema is then created from the
models. SQLite is also what the test suite uses.

### Database migrations

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
alembic upgrade head          # apply pending migrations
alembic revision --autogenerate -m "describe change"
```

Model changes must be captured in a migration before they are used against
PostgreSQL.

## Configuration

All settings come from environment variables / `.env` (see `../.env.example`).

| Variable | Default | Description |
|----------|---------|-------------|
| `SECRET_KEY` | dev value | JWT signing key — **change in production** |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` | Token lifetime |
| `DATABASE_URL` | `postgresql+psycopg://mediexplain:mediexplain@localhost:5432/mediexplain` | SQLAlchemy URL (SQLite fallback supported) |
| `AUTO_MIGRATE` | `true` | Run `alembic upgrade head` on startup |
| `UPLOAD_DIR` | `../data/uploads` | Private upload storage |
| `PRESCRIPTION_DIR` | `../data/prescriptions` | Private prescription storage (never public) |
| `MAX_UPLOAD_MB` | `15` | Max upload size |
| `MAX_PDF_PAGES` | `25` | Max pages processed |
| `TESSERACT_CMD` | auto | Path to `tesseract.exe` |
| `AI_PROVIDER` | `ollama` | `ollama`, `openrouter`, `cloud` or `none` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama endpoint |
| `OLLAMA_MODEL` | `qwen3:8b` | Local model (thinking is disabled for reasoning models) |
| `ALLOW_EXTERNAL_AI` | `false` | Consent gate: hosted providers stay off until this is `true` |
| `OPENROUTER_API_KEY` | empty | OpenRouter key; required when `AI_PROVIDER=openrouter` |
| `OPENROUTER_MODEL` | `openrouter/auto` | Any OpenRouter model slug |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | OpenRouter-compatible base URL |
| `OPENROUTER_SITE_URL` | empty | Optional attribution header |
| `CLOUD_LLM_API_KEY` | empty | Other hosted provider key (optional) |
| `CLOUD_LLM_MODEL` | empty | Other hosted model name |
| `MEDICINE_AUTOLOAD_SEED` | `true` | Seed the medicine table when it is empty |
| `MEDICINE_LOOKUP_TIMEOUT_SECONDS` | `6` | openFDA / RxNorm request timeout |
| `OPENFDA_API_KEY` | empty | Optional; raises the openFDA rate limit |
| `OPENFDA_BASE_URL` | `https://api.fda.gov/drug/label.json` | Drug label endpoint |
| `RXNORM_BASE_URL` | `https://rxnav.nlm.nih.gov/REST/drugs.json` | RxNorm name lookup |
| `DELIVERY_AUTOLOAD_SEED` | `true` | Load simulated Bhopal pharmacies on startup |
| `DELIVERY_SEED_DEMO_ACCOUNTS` | `true` | Create published demo pharmacy/rider/admin accounts |
| `DELIVERY_TARGET_MINUTES` | `60` | Service goal shown in the UI (not a guarantee) |
| `DELIVERY_MAX_RADIUS_KM` | `5.0` | Prototype pharmacy matching radius |
| `DELIVERY_DEFAULT_PREP_MINUTES` | `15` | Fallback preparation estimate |
| `DELIVERY_DEFAULT_DELIVERY_FEE` | `25.0` | Demo delivery fee |
| `DOCTOR_AUTOLOAD_SEED` | `true` | Load the simulated specialist doctor directory on startup |
| `QDRANT_URL` | `http://localhost:6333` | Qdrant REST endpoint |
| `QDRANT_API_KEY` | empty | Qdrant API key (not needed locally) |
| `RAG_ENABLED` | `true` | Enable RAG endpoints and retrieval |
| `RAG_EMBEDDING_MODEL` | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | Multilingual 384-d model |
| `RAG_EMBEDDING_DEVICE` | `cpu` | `cpu` or `cuda` |
| `RAG_REPORTS_COLLECTION` | `medical_reports` | Private per-user report vectors |
| `RAG_MEDICINES_COLLECTION` | `verified_medicines` | Shared medicine reference vectors |
| `RAG_TOP_K` | `6` | Retrieved chunks per query |
| `RAG_MIN_SCORE` | `0.12` | Minimum cosine similarity |
| `RAG_INDEX_BATCH_SIZE` | `32` | Embedding batch size |

## Processing pipeline

```text
services/document_processor.py   orchestration + persisted artifacts
├── pdf_extractor.py             PyMuPDF text, page images, pdfplumber tables
├── ocr_engine.py                Tesseract fallback with availability detection
├── table_extractor.py           pdfplumber table rows → normalized lines
├── data_normalizer.py           text cleanup, unit + number normalization
├── test_parser.py               line parser → structured test results
├── medical_analyzer.py          range comparison, unit conversion, flags
├── explanation_service.py       LLM explanations + deterministic fallback
├── rag_service.py               chunking, embeddings, Qdrant indexing/retrieval
├── rag_chat.py                  RAG safety, cited generation, evidence fallback
└── ai/
    ├── llm_provider.py          provider interface + factory
    ├── ollama_provider.py       local Ollama client
    ├── openrouter_provider.py   OpenRouter client
    ├── cloud_provider.py        OpenAI-compatible cloud client
    └── prompts.py               safety-constrained prompt templates
```

### Extraction strategy

1. Open the PDF with PyMuPDF. If a page contains selectable text, use it.
2. Enrich with `pdfplumber` table rows (fixed-width tabular reports).
3. For image-only pages (or JPG/PNG uploads), render at ~300 DPI and run Tesseract.
4. Normalize whitespace, unicode units, thousands separators, decimal commas.
5. Parse each line into `{name, value, unit, range, flag, confidence}`.
6. Never invent a reference range. If the report does not show one, the result is `UNKNOWN`.

### Analysis rules

| Condition | Status |
|-----------|--------|
| Value below report's lower bound | `LOW` |
| Value inside report's interval | `NORMAL` |
| Value above report's upper bound | `HIGH` |
| No reference range in report | `UNKNOWN` |
| No numeric value (qualitative result) | `NOT_APPLICABLE` / `NEEDS_REVIEW` |
| Unparseable numeric value | `NEEDS_REVIEW` |

Unit conversion is applied only when the value unit and reference-range unit differ and a known conversion exists; the conversion is recorded on the result. Critical-value flags are configurable in `services/critical_values.py` and are **placeholder thresholds requiring clinical validation**.

## API

| Method | Endpoint | Notes |
|--------|----------|-------|
| `GET` | `/api/health` | Public |
| `POST` | `/api/auth/register` | JSON `{name, email, password}` |
| `POST` | `/api/auth/login` | JSON `{email, password}` → JWT |
| `GET` | `/api/auth/me` | Bearer token |
| `POST` | `/api/reports/upload` | `multipart/form-data` field `file` |
| `GET` | `/api/reports` | List own reports |
| `GET` | `/api/reports/{id}` | Own report + results |
| `GET` | `/api/reports/{id}/results` | Own results |
| `POST` | `/api/reports/{id}/analyze` | Re-run analysis |
| `POST` | `/api/reports/{id}/explain` | Generate explanations (`?language=en`) |
| `GET` | `/api/reports/{id}/chat` | Report-grounded chat history |
| `POST` | `/api/reports/{id}/chat` | Ask a question about this report |
| `DELETE` | `/api/reports/{id}/chat` | Clear the conversation |
| `PATCH` | `/api/reports/{id}/results/{result_id}` | Correct an extracted value |
| `DELETE` | `/api/reports/{id}` | Delete report + file |
| `GET` | `/api/medicines` | Browse medicine reference set |
| `GET` | `/api/medicines/search` | `?q=` brand/generic search |
| `POST` | `/api/medicines/scan` | `multipart/form-data` photo of packaging |
| `GET` | `/api/medicines/{id}` | Uses, precautions, side effects, sources |
| `POST` | `/api/medicines/{id}/verify` | Verify against openFDA + RxNorm |
| `POST` | `/api/medicines/{id}/explain` | Catalogue-grounded explanation (`?language=en`) |
| `POST` | `/api/v1/rag/index-report/{id}` | Index one owned report into Qdrant |
| `POST` | `/api/v1/rag/index-medicine/{id}` | Index one medicine reference |
| `POST` | `/api/v1/rag/chat` | RAG answer with `sources[]` and citations |
| `GET` | `/api/v1/delivery/pharmacies` | List simulated pharmacies (`?active_only=false` for all) |
| `GET` | `/api/v1/delivery/pharmacies/{id}` | One simulated pharmacy |
| `GET` | `/api/v1/delivery/catalog` | Search catalogue with simulated stock summaries |
| `GET` | `/api/v1/delivery/catalog/{id}` | One catalogue medicine with stock summary |
| `GET` | `/api/v1/delivery/availability/{id}` | Stock, price, distance and ETA by pharmacy |
| `GET` | `/api/v1/delivery/pharmacies/{id}/inventory` | Pharmacy inventory rows |
| `PUT` | `/api/v1/delivery/pharmacies/{id}/inventory/{medicine_id}` | Update own stock/price (pharmacy/admin) |
| `POST` | `/api/v1/delivery/matching` | Pharmacies matching every requested medicine |
| `GET` | `/api/v1/delivery/addresses` | List your saved demo addresses |
| `POST` | `/api/v1/delivery/addresses` | Save one demo delivery address |
| `POST` | `/api/v1/delivery/orders` | Place a demo order and reserve stock |
| `GET` | `/api/v1/delivery/orders` | List your demo orders |
| `GET` | `/api/v1/delivery/orders/{id}` | One owned order with status history |
| `POST` | `/api/v1/delivery/orders/{id}/cancel` | Cancel an order and release stock |
| `GET` | `/api/v1/doctors` | Simulated specialists, nearest first when located |
| `GET` | `/api/v1/doctors/specialties` | Specialties with doctor counts |
| `GET` | `/api/v1/doctors/{id}` | One simulated specialist |
| `GET` | `/api/v1/pharmacy/profile` | Linked pharmacy profile (pharmacy role only) |

### Example: register, upload and explain

```powershell
$email = "demo@example.com"
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/auth/register `
  -ContentType 'application/json' `
  -Body (@{ name = 'Demo User'; email = $email; password = 'demo12345' } | ConvertTo-Json)

$token = (Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/auth/login `
  -ContentType 'application/json' `
  -Body (@{ email = $email; password = 'demo12345' } | ConvertTo-Json)).access_token

# curl.exe is used because Windows PowerShell 5.1 has no -Form parameter.
$upload = curl.exe -s -X POST http://localhost:8000/api/reports/upload `
  -H "Authorization: Bearer $token" `
  -F "file=@..\samples\sample_cbc_report.pdf;type=application/pdf" | ConvertFrom-Json

curl.exe -s -X POST "http://localhost:8000/api/reports/$($upload.id)/explain?language=en" `
  -H "Authorization: Bearer $token"
```

A `.env` with `AI_PROVIDER=ollama` but no running Ollama returns template
explanations (`provider: "template"`) instead of failing.

### Using OpenRouter

1. Create a key at <https://openrouter.ai/keys>.
2. Set these values in `backend/.env`:

   ```dotenv
   AI_PROVIDER=openrouter
   OPENROUTER_API_KEY=sk-or-v1-...
   OPENROUTER_MODEL=openrouter/auto
   ```

3. Restart the API. `GET /api/health` should report `"ai_provider": "openrouter:openrouter/auto"`.

Any OpenRouter model slug works, for example
`openrouter/auto`, `meta-llama/llama-3.1-8b-instruct`, or a `:free` variant such
as `nvidia/nemotron-3-ultra-550b-a55b:free`.
Free variants are rate-limited by OpenRouter. The key stays server-side and is
never exposed to the frontend; if a request fails, explanations fall back to
templates and the response is marked `source: "template"`.

### Demo data

From the repository root:

```powershell
backend\.venv\Scripts\python.exe scripts\seed_demo.py
```

This creates `demo@mediexplain.app` / `DemoPass123` with both synthetic sample
reports attached. Re-running the script resets the demo password and skips
duplicate uploads. Never use these credentials in a public deployment.

## Adding professionally verified medicines (CSV)

The bundled seed set is educational demo content. To add your own verified
entries, start from the template:

```powershell
backend\.venv\Scripts\python.exe scripts\import_medicines.py --show-template
```

Copy `backend/data/medicines/catalogue_template.csv`, fill in one row per
medicine, then validate and import:

```powershell
backend\.venv\Scripts\python.exe scripts\import_medicines.py --file my_catalogue.csv --dry-run
backend\.venv\Scripts\python.exe scripts\import_medicines.py --file my_catalogue.csv
```

Columns: `slug,generic_name,brand_names,strengths,forms,uses,precautions,side_effects,prescription_notes,source_name,source_url,region,verified`.
`brand_names`, `strengths` and `forms` are pipe-separated (`A|B|C`).

The importer enforces the project's safety rules:

- `source_name` is required on every row; `verified=true` additionally requires
  `source_url`, so nothing can be marked label-verified without a citation.
- A `dosage`/`dose` column is rejected outright.
- Any row whose uses/precautions/side effects/prescription notes contain a dosing
  instruction (e.g. "Take 100 mg twice daily") is rejected.
- Importing the same `slug` again updates that medicine in place (no duplicates),
  which also refreshes its aliases.

## Tests

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pytest -q
```

The suite covers:

- Number/unit/range parsing (`tests/test_parser.py`)
- LOW/HIGH/NORMAL/UNKNOWN classification and unit conversion (`tests/test_analyzer.py`)
- Auth + upload → analyze → explain flow with an in-memory DB and a synthetic PDF (`tests/test_api_flow.py`)
- Medicine matching, OCR scanning and label verification parsing (`tests/test_medicine_search.py`)
- Medicine API auth, search, detail, browse, verify/cache and photo scan (`tests/test_medicines_api.py`)
- CSV catalogue import: validation, source requirements, dosing refusal, upsert (`tests/test_medicine_import.py`)
- Medicine explanations: template fallback, catalogue grounding, languages, no dosing (`tests/test_medicine_explain.py`)
- Ollama client: `think=false` for reasoning models, think-block stripping, failure handling (`tests/test_ollama_provider.py`)
- Hosted-provider consent gate (`tests/test_providers.py`)
- RAG chunking, user-filter privacy, safety refusal, citations and fallback (`tests/test_rag.py`)
- Delivery seed idempotency, model relationships, role enforcement and state transitions (`tests/test_delivery_foundation.py`)
- Delivery catalogue search, availability, role-scoped inventory updates and matching (`tests/test_delivery_catalog.py`)
- Demo checkout: addresses, owner scoping, stock reservation/release, prescription review and validation (`tests/test_delivery_checkout.py`)
- Doctor seed idempotency, specialty/search/postal filters, distance sorting and detail (`tests/test_doctors.py`)

The full suite is **172 tests**. AI calls are mocked/disabled in tests, so no
Ollama or Qdrant instance is required, and the OCR tests skip automatically when
Tesseract is not installed.

## Delivery demo checkout (Phase 7C) and doctor directory

The delivery module lives in `app/modules/delivery/` (models, schemas, service,
catalogue service, routers, matching and `status_machine.py`) with the pharmacy
role gate in `app/modules/pharmacy/`. Its tables are imported from
`app/models/__init__.py` so Alembic autogenerate and the SQLite test schema see
them.

`users` adds `role` (`customer`, `pharmacy`, `rider`, `admin`), `phone` and a
nullable `pharmacy_id` for pharmacy staff. `pharmacy_inventory` references the
shared `medicines` catalogue and adds the sellable SKU, stock, reserved stock,
price and a per-SKU `prescription_required` flag. Orders can only change status
through `status_machine.apply_transition()`, which validates the transition and
the actor's role and writes `order_status_history`; delivery statuses also append
a `delivery_tracking` event.

`data/delivery/seed.json` holds 4 clearly simulated Bhopal pharmacies (3 active),
35 inventory rows and demo staff accounts. The loader
(`services/delivery/seed.py`) is idempotent and runs on startup, or manually:

```powershell
cd ..
backend\.venv\Scripts\python.exe scripts\seed_delivery.py --replace
```

Every pharmacy and inventory row carries `is_simulated=true`, and the API returns
a simulated-data disclaimer. Demo passwords are for local demonstration only;
set `DELIVERY_SEED_DEMO_ACCOUNTS=false` outside a demo. See
[`../docs/DELIVERY.md`](../docs/DELIVERY.md) for the tables, roles and demo logins.

Phase 7B adds catalogue search over the shared medicine table, per-pharmacy
availability with stock and price, straight-line distance and a simulated ETA,
all-medicine pharmacy matching, and role-scoped inventory updates. Pharmacy staff
can only update their linked pharmacy; administrators may update any pharmacy.

Phase 7C (`app/modules/delivery/order_service.py` and `checkout_router.py`) adds
saved addresses and a demo checkout. `create_order()` reserves every selected
inventory row in the same transaction that creates the order, writes the order
items, a `provider=demo` payment row and the first `order_status_history` entry,
then commits. An order starts `PENDING`, or `PRESCRIPTION_REVIEW` when any line
needs a prescription (this prototype does not upload a prescription). Cancelling
releases the reserved units, marks the demo payment `CANCELLED` and records the
transition through the state machine. Orders are owner-scoped: another account
gets `404`.

## Specialist doctor directory

`app/modules/doctors/` adds a standalone `doctors` table (migration
`c4b8f1a2d9e3`), filtering/search, straight-line distance and a prototype travel
estimate. `data/doctors/seed.json` holds 14 clearly simulated Bhopal specialists
across 12 specialties; `services/doctors/seed.py` loads them idempotently on
startup when `DOCTOR_AUTOLOAD_SEED=true`, or manually:

```powershell
cd ..
backend\.venv\Scripts\python.exe scripts\seed_doctors.py --replace
```

Every row carries `is_simulated=true` and every response includes a disclaimer.
The directory is informational only: it does not book appointments, contact real
clinics or give medical advice. See [`../docs/DOCTORS.md`](../docs/DOCTORS.md).

## RAG chatbot (Phase 6)

`services/rag_service.py` chunks extracted report results and medicine
reference sections, embeds them with a multilingual Sentence Transformers model,
and stores them in two Qdrant collections:

| Collection | Contents | Filter |
|------------|----------|--------|
| `medical_reports` | One chunk per result + a report summary | `user_id` always, plus `report_id` |
| `verified_medicines` | Overview, uses, precautions, side effects, prescription reading | `medicine_id` when scoped |

Indexing is idempotent: point ids are deterministic UUIDv5 values and a content
hash is stored in the payload, so re-indexing unchanged content does nothing.
Ownership is checked in the route (`id + user_id`) before any embedding, and the
`user_id` condition is repeated in every Qdrant report filter.

`services/rag_chat.py` performs a deterministic safety check *before* retrieval
(dose / diagnosis / treatment requests are refused in EN/HI/Hinglish), builds a
cited prompt from the retrieved chunks, and falls back to an evidence-only answer
when the LLM is offline. If Qdrant or the model is unavailable the endpoint
returns `503` with a clear start-up instruction instead of an ungrounded answer.

Run the dependency locally with `docker compose up -d qdrant` (REST `6333`,
dashboard at <http://localhost:6333/dashboard>). The first request downloads the
embedding model; it is cached for later runs.

## Adding a new laboratory test

1. Add aliases and the canonical name to `services/test_catalog.py`.
2. Add a unit conversion pair to `services/units.py` if needed.
3. Add critical thresholds (only with clinical review) to `services/critical_values.py`.
4. Add parser/analyzer test cases.

## Safety notes

- Uploaded files are stored under `UPLOAD_DIR`, never inside a static web directory.
- The LLM never changes extracted values; it receives them read-only as context.
- Explanations are explicitly labelled as AI-generated, unverified educational content.
- Medicine information never includes dosing advice: there is no dosage field, and
  openFDA's `dosage_and_administration` section is deliberately not imported.
- Medicine photos are OCR'd in memory and are never written to disk.
