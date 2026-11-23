# Architecture

## 1. Layers

| Layer | Technology | Responsibility |
|-------|------------|----------------|
| Frontend | React + Vite | UI, upload, dashboards, chat |
| API | FastAPI | Auth, validation, authorization, orchestration |
| Processing | PyMuPDF, pdfplumber, Tesseract | Text, tables, OCR |
| Analysis | Python (deterministic) | Value/range comparison, flags |
| Medicines | Python + seed JSON + openFDA/RxNorm | Reference lookup, OCR matching, verification |
| Retrieval | Sentence Transformers + Qdrant | Chunking, embeddings, user-scoped similarity search |
| Delivery | FastAPI module + PostgreSQL | Pharmacies, inventory, demo checkout, orders, state machine |
| Doctors | FastAPI module + PostgreSQL | Simulated specialist directory with distance sorting |
| AI | Ollama + Qwen / OpenRouter / hosted LLM | Explanations, chat, grounded generation |
| Storage | PostgreSQL + Qdrant | Metadata, reports, knowledge vectors |

## 2. Upload → analysis flow

```mermaid
sequenceDiagram
    actor U as User
    participant F as React client
    participant A as FastAPI
    participant P as Document processor
    participant E as Extraction/Analysis
    participant D as Database
    participant L as LLM provider

    U->>F: Select PDF/JPG/PNG
    F->>A: POST /api/reports/upload (JWT)
    A->>A: Validate extension, signature, size
    A->>A: Hash file (duplicate check per user)
    A->>D: Create report (status=processing)
    A->>P: Process file
    P->>P: Text? PyMuPDF + pdfplumber : OCR
    P->>E: Normalized lines
    E->>E: Parse + classify each result
    E->>D: Persist test results
    A->>D: status=completed
    A->>F: Report + results
    U->>F: Request explanations
    F->>A: POST /api/reports/{id}/explain
    A->>L: Safety-constrained prompt (report context)
    L->>A: Explanation text
    A->>D: Persist explanations
    A->>F: Explanations + disclaimer
```

## 3. AI provider abstraction

```text
ExplanationService / ChatService
            │
            ▼
       LLMProvider (ABC)
       ├── OllamaProvider       → POST /api/generate
       ├── OpenRouterProvider   → OpenRouter /chat/completions
       └── CloudProvider        → OpenAI-compatible /chat/completions
```

Selection is configuration-only (`AI_PROVIDER`). Local Ollama is always allowed; hosted providers are ignored unless `ALLOW_EXTERNAL_AI=true`, so report or medicine text does not leave the machine without explicit consent. Reasoning models (Qwen 3 and similar) run with thinking disabled and any leaked think block is stripped. If the configured provider fails, the service returns deterministic template explanations and marks the response `source: "template"` — the app never fabricates a value.

## 4. Database schema (MVP)

```mermaid
erDiagram
    USERS ||--o{ REPORTS : owns
    REPORTS ||--o{ TEST_RESULTS : contains
    TEST_RESULTS ||--o{ EXPLANATIONS : has

    USERS {
        int id PK
        string name
        string email UK
        string password_hash
        datetime created_at
    }
    REPORTS {
        int id PK
        int user_id FK
        string original_filename
        string stored_path
        string mime_type
        int file_size
        string file_hash
        string report_type
        string status
        string extraction_method
        int page_count
        string error_message
        datetime created_at
    }
    TEST_RESULTS {
        int id PK
        int report_id FK
        string test_name
        string raw_name
        float value
        string value_text
        string unit
        float range_low
        float range_high
        string range_text
        string range_unit
        string status
        bool unit_converted
        bool critical_flag
        float confidence
        int source_page
        string notes
    }
    EXPLANATIONS {
        int id PK
        int result_id FK
        string language
        string text
        string model
        string source
        datetime created_at
    }
    CHAT_MESSAGES {
        int id PK
        int report_id FK
        int user_id FK
        string role
        string content
        string language
        string model
        string source
        json cited_result_ids
        datetime created_at
    }
    MEDICINES ||--o{ MEDICINE_ALIASES : has
    MEDICINES {
        int id PK
        string slug UK
        string generic_name
        json strengths
        json forms
        text uses
        text precautions
        text side_effects
        text prescription_notes
        string source_name
        string source_url
        bool verified
        string region
        string external_source
        string external_url
        text external_summary
        datetime external_fetched_at
    }
    MEDICINE_ALIASES {
        int id PK
        int medicine_id FK
        string alias
        string alias_key
        string kind
    }
```

Design decisions:

- Original file is stored separately from extracted results.
- The laboratory's units and ranges are preserved; no global default range is applied.
- Extraction confidence and validation status are stored per result.
- `source_page` supports traceability to the original document.
- LLM output is stored in `explanations`, never overwriting `test_results`.
- Chat transcripts are stored per report; the assistant may only use that report's
  extracted results, and diagnosis/prescription requests are refused before the
  model is called.
- Every report query is scoped by `user_id`.
- Medicine reference data is global (not per user). `medicines` holds the curated
  summary plus the cached external verification; `medicine_aliases` stores every
  brand/generic name with a normalised `alias_key` so matching is deterministic and
  indexed.
- `verified` distinguishes a curated educational summary from text confirmed
  against an openFDA label. The external summary is cached as JSON with the
  DailyMed source URL and a fetch timestamp.
- No dosing column exists anywhere in the medicine schema, and the openFDA
  `dosage_and_administration` section is never imported.
- Catalogue entries arrive from one of two paths: the bundled seed JSON (demo
  data) or the CSV importer, which requires a source per row, requires a URL for
  `verified=true`, and rejects any row that contains a dosing instruction.
- Medicine AI explanations are generated on demand and are not persisted: the
  response carries the model label, source references and disclaimer, and the
  stored catalogue row remains the source of truth.
- Report chat is report-scoped. Medicine-grounded chat uses the stateless RAG
  endpoint rather than mixing medicine history into report transcripts.

## 4b. RAG retrieval design (Phase 6)

```mermaid
flowchart LR
    Q[User question] --> S{Safety check}
    S -->|dose / diagnosis / treatment| R[Refusal template]
    S -->|allowed| I[Index selected source if needed]
    I --> E[Embed query<br/>multilingual MiniLM]
    E --> V[(Qdrant)]
    V -->|medical_reports<br/>filter: user_id + report_id| C[Top-k chunks]
    V -->|verified_medicines<br/>filter: medicine_id| C
    C --> P[Prompt: evidence only<br/>cite R1 / M1]
    P --> L[Ollama / hosted provider]
    L --> A[Answer + source list]
    C -->|provider offline| F[Deterministic evidence fallback]
    F --> A
```

Two collections keep private and shared knowledge apart:

- `medical_reports` — one point per extracted result plus one report summary.
  Payload includes `user_id`, `report_id`, `result_id`, `test_name`, `page`,
  value and reference range. **Every** retrieval filter includes `user_id`, and
  the route loads the report with `id + user_id` before indexing, so ownership is
  enforced twice.
- `verified_medicines` — shared chunks for overview, uses, precautions, side
  effects, prescription-reading notes and any cached openFDA excerpt. Payload
  records `verified`, `source_name` and URLs so the answer can distinguish a
  curated summary from label-confirmed text.

Design choices:

- Chunks are small and self-contained so a citation can point to one result and
  one page. Long text is split on line/sentence boundaries with overlap.
- Point ids are deterministic UUIDv5 values, and the content hash of every chunk
  set is stored in the payload. Re-indexing unchanged content is a cheap no-op.
- The embedding model (`paraphrase-multilingual-MiniLM-L12-v2`, 384-d) is loaded
  lazily on the first RAG request, so startup and non-RAG tests stay fast.
- Retrieval scores are cosine similarities; chunks below `RAG_MIN_SCORE` are
  discarded. If none remain, the assistant says it found no matching reference.
- Generation is stateless: the client may send the last 10 turns as context, but
  evidence still comes only from the retrieved chunks.
- When the provider is unreachable, the answer is assembled from the retrieved
  chunks themselves (`provider=template`), so the feature degrades to citations
  instead of failing.
- Qdrant or model unavailability returns HTTP 503 with a message telling the
  operator to start Qdrant. The rest of the application keeps working.

## 4c. Delivery foundation (Phases 7A-7C)

The delivery module is intentionally separate from report analysis and RAG. It
shares `users` for authentication and `medicines` for the catalogue, but owns its
pharmacy, prescription, order and audit tables.

```mermaid
erDiagram
    USERS ||--o{ DELIVERY_ADDRESSES : saves
    USERS ||--o{ PRESCRIPTIONS : uploads
    USERS ||--o{ ORDERS : places
    USERS ||--o{ PHARMACIST_REVIEWS : reviews
    USERS ||--o{ DELIVERY_ASSIGNMENTS : rides

    PHARMACIES ||--o{ PHARMACY_INVENTORY : stocks
    PHARMACIES ||--o{ ORDERS : fulfils
    MEDICINES ||--o{ PHARMACY_INVENTORY : sellable_as
    PRESCRIPTIONS ||--o{ ORDERS : supports

    ORDERS ||--o{ ORDER_ITEMS : contains
    ORDERS ||--o{ PHARMACIST_REVIEWS : audited_by
    ORDERS ||--o{ DELIVERY_TRACKING : tracks
    ORDERS ||--o{ PAYMENTS : paid_by
    ORDERS ||--o{ ORDER_STATUS_HISTORY : changes
    ORDERS ||--o| DELIVERY_ASSIGNMENTS : assigned_to
```

- **Simulation is a database fact.** `pharmacies.is_simulated` and
  `pharmacy_inventory.is_simulated` are returned by the API alongside a
  disclaimer, so seed data cannot silently look like a real business.
- **The catalogue is not duplicated.** `pharmacy_inventory` stores the sellable
  SKU (brand, strength, formulation, price, prescription flag) and references
  `medicines.id` for the shared educational reference text.
- **Availability is derived, not stored.** Phase 7B joins the shared catalogue to
  inventory rows, excludes inactive pharmacies and unavailable/zero-available
  stock, and returns one offer per SKU. Matching selects the cheapest in-stock
  SKU per requested medicine and only keeps pharmacies that have all of them.
  Distance is straight-line Haversine and the ETA is an explicitly simulated
  estimate.
- **Stock has two numbers.** `stock_quantity` is physical stock and
  `reserved_quantity` is promised stock. Check constraints prevent negative counts
  or over-reservation. Phase 7C reserves inside the order-confirmation
  transaction with a `SELECT ... FOR UPDATE` lock on the inventory row, so two
  customers cannot claim the same final unit.
- **Checkout is atomic.** `order_service.create_order()` resolves the address,
  loads every chosen inventory row, computes subtotal + demo delivery fee, writes
  the order, items, demo payment and first status-history row, then commits. Any
  failure rolls the whole transaction back. Cancelling releases the reserved
  units and marks the demo payment `CANCELLED`.
- **Roles gate the dashboards.** `users.role` is `customer`, `pharmacy`, `rider`
  or `admin`; pharmacy staff also carry `users.pharmacy_id`. Route dependencies
  check the role before any service logic runs, and later phases also check that
  an order belongs to the caller's pharmacy or rider assignment.
- **Status is controlled.** `app/modules/delivery/status_machine.py` holds the
  only allowed transitions, the roles permitted to take them and
  `apply_transition()`, which writes `order_status_history` and a
  `delivery_tracking` event in the same transaction. No route assigns
  `order.status` directly.
- **Prescriptions stay private.** `prescriptions.file_path` points into
  `PRESCRIPTION_DIR`, is never serialised, and later download links will be
  authenticated and short-lived. Review decisions are recorded separately in
  `pharmacist_reviews`, never as an AI explanation.
- **Payment records are placeholders.** `payments` stores a demo method, amount
  and reference only. Card credentials are out of scope for the prototype.

Simulated seed data comes from `backend/data/delivery/seed.json` and is loaded by
an idempotent service (`services/delivery/seed.py`) on startup or via
`scripts/seed_delivery.py`. See [`DELIVERY.md`](DELIVERY.md) for the full table
list, role matrix and demo accounts.

## 4d. Specialist doctor directory

A standalone `doctors` table (migration `c4b8f1a2d9e3`) supports the nearest-first
specialist directory. It is intentionally separate from delivery and from the
medical record tables: no prescription, report or diagnosis data is linked to it.

```mermaid
erDiagram
    DOCTORS {
        int id PK
        string code UK
        string name
        string specialty
        string clinic_name
        float latitude
        float longitude
        int experience_years
        numeric consultation_fee
        json languages
        bool is_simulated
    }
```

- **All rows are simulated.** `doctors.is_simulated=true` is returned with every
  response alongside a disclaimer; the clinic names begin with "Simulated".
- **Distance is straight-line.** `app/utils/geo.py` provides the shared Haversine
  helper used by delivery matching and the doctor directory. Travel time is a
  prototype `max(round(km × 3), 2)` minutes, not a road route.
- **The server owns the ordering.** Filtering, search and distance/fee/experience
  sorting happen in `app/modules/doctors/service.py`; the frontend only sends
  query parameters.
- **No booking exists.** The directory never contacts a real clinic and provides
  no appointment slot, confirmation or medical advice path.

## 5. Error handling

| Failure | Behaviour |
|---------|-----------|
| Corrupt/unreadable PDF | Report `status=failed`, message stored, HTTP 422 |
| Tesseract not installed | Text extraction still works; scanned uploads fail with a clear message |
| Ollama offline | Template explanations/chat, `source=template`, HTTP 200 |
| Hosted provider configured without consent | Treated as offline: templates, `source=template` |
| Duplicate file (same user) | HTTP 409 with existing report id |
| Unauthorized report access | HTTP 404 (does not leak existence) |
| openFDA/RxNorm unreachable | Curated summary returned, `verification.status=unavailable`, HTTP 200 |
| Unreadable medicine photo | HTTP 422 with a "take a sharper photo" message |
| Tesseract missing for medicine photo | HTTP 503 with a "type the name instead" message |
| Qdrant unreachable or embedding model unavailable | HTTP 503 with a "start Qdrant" message; other features unaffected |
| No chunk passes the similarity threshold | HTTP 200, explicit "no matching reference" answer |
| RAG model unreachable | Evidence-only fallback answer, `provider=template` |

## 6. Deployment

Development: React dev server + uvicorn + PostgreSQL (Docker) + Qdrant (Docker) + local Ollama.
Qdrant runs alongside PostgreSQL from the default Compose file:
`docker compose up -d postgres qdrant`.

Production-style: static frontend host, containerised API, PostgreSQL, private object storage, hosted or dedicated-GPU inference. Never expose a development Ollama endpoint publicly.
