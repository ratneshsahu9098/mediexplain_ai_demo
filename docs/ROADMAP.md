# Roadmap and Task Tracker

## Phases

### Phase 1 — Basic working prototype (complete)

- [x] FastAPI project, config, database models
- [x] Register / login / JWT / bcrypt
- [x] PDF upload with validation and duplicate detection
- [x] PyMuPDF text extraction + pdfplumber tables
- [x] Tesseract OCR fallback for scans/images
- [x] Structured extraction of test / value / unit / range
- [x] Rule-based LOW / HIGH / NORMAL / UNKNOWN classification
- [x] Deterministic + LLM explanation service
- [x] Backend test suite (109 tests passing)
- [x] React frontend (landing, auth, dashboard, upload, report)
- [x] AI explanation UI with language selection

**Goal achieved:** upload a CBC PDF → extracted values → ranges → flags → explanation,
all through the web UI.

### Phase 2 — Intelligent application (complete)

- [x] Hindi / Hinglish explanation output
- [x] Report-grounded chatbot endpoint + UI
- [ ] Report history filters and reopen
- [ ] Better scanned-report accuracy (deskew, crop, preprocessing)
- [ ] Frontend charts and trends

### Phase 3 — Advanced major project (planned)

- [ ] Medical knowledge base (MedlinePlus / NIH / NHS / WHO)
- [x] Embeddings + Qdrant retrieval (delivered in Phase 6)
- [x] RAG answers with source citations (delivered in Phase 6)
- [ ] Multi-report comparison
- [ ] PDF export with disclaimer
- [ ] Local/cloud AI switching in UI

### Phase 4 — Medicine intelligence engine

- [x] Curated medicine reference dataset (22 medicines, India-relevant brands)
- [x] Rule-based brand/generic search with confidence scoring
- [x] Medicine packaging photo upload + OCR identification
- [x] Strength detection from photo text (same/adjacent line fallback)
- [x] Uses, precautions, side effects, prescription-reading notes
- [x] Source attribution + "Curated summary" vs "Verified label" state
- [x] Optional openFDA + RxNorm verification with DB caching
- [x] CSV catalogue importer for professionally verified entries
- [x] Hard no-dosing constraint (no dosage field, label dosing never imported)

### Phase 5 — AI explanation engine (complete)

- [x] Local Ollama provider (`qwen3:8b`) with thinking disabled for reasoning models
- [x] Hosted OpenAI-compatible provider behind the `ALLOW_EXTERNAL_AI` consent gate
- [x] Report explanation in English, Hindi and Hinglish, persisted per result
- [x] Catalogue-grounded medicine explanation with source references
- [x] Report-grounded contextual chatbot with safety refusals
- [x] Template fallback for every AI path when the model is unavailable
- [x] Frontend language selector + "Explain with AI" for medicines
- [x] No-dosing enforcement in prompts, templates and tests

### Phase 6 — RAG-based healthcare chatbot (complete)

- [x] Document chunking for report results and medicine reference sections
- [x] Multilingual Sentence Transformers embeddings (384-d, Hindi/English/Hinglish)
- [x] Qdrant `medical_reports` and `verified_medicines` collections
- [x] Idempotent indexing with deterministic point ids and content hashes
- [x] User-scoped retrieval filter + ownership check before indexing/searching
- [x] Retrieval-augmented answers with `[R1]` / `[M1]` citations and page numbers
- [x] Report chat and medicine chat panels that auto-index the selected source
- [x] Safety refusals before retrieval; evidence-only fallback when the LLM is offline
- [x] Clear `503` when Qdrant or the embedding model is unavailable
- [x] Backend RAG tests (chunking, privacy, safety, citations, fallback)

**Live verification (Phase 6 checklist 9/9):** PostgreSQL and Qdrant start, the
backend starts, the embedding model downloads (384-d), the synthetic CBC report is
indexed (9 chunks), English/Hindi/Hinglish answers cite the correct hemoglobin
value and page, the medicine RAG answer cites its catalogue source, and a second
user receives `404` for the first user's report.

### Phase 7 — Health records & analytics dashboard (next)

- [ ] Medical report history with filters
- [ ] Compare reports across dates
- [ ] Laboratory trend charts
- [ ] Medicine history
- [ ] Health information summary
- [ ] Downloadable report summaries

## 10-week schedule

| Week | Focus | Milestone |
|------|-------|-----------|
| 1 | Requirements, architecture, synthetic reports | Plan complete |
| 2 | Frontend setup, landing, auth, dashboard | Frontend prototype |
| 3 | FastAPI, DB, auth, upload API | Working upload backend |
| 4 | PDF extraction, OCR, tables, cleaning | Extracted report text |
| 5 | Extraction + analysis engine | Structured medical data |
| 6 | Ollama + Qwen explanations | AI explanations |
| 7 | RAG knowledge base + citations | Working chatbot |
| 8 | History, comparison, charts, export | Complete dashboard |
| 9 | Accuracy, security, authorization testing | Tested application |
| 10 | Deployment, docs, PPT, demo | Final submission |

## Checklist

### Planning
- [x] Finalise requirements
- [x] Architecture and data-flow docs
- [x] Synthetic sample reports for CBC and lipid (more categories to add)

### Backend
- [x] FastAPI scaffolding
- [x] Database models
- [x] PostgreSQL + Alembic migrations
- [x] Authentication
- [x] Report upload API

### Processing
- [x] PDF text extraction
- [x] OCR fallback
- [x] Structured test extraction
- [x] Reference-range validation
- [x] Manual correction of extracted values (re-analysis + stale-explanation cleanup)

### AI
- [x] Ollama/Qwen provider + fallback
- [x] Explanation generation
- [x] RAG knowledge base (Qdrant, two collections, user-scoped retrieval)
- [x] Report chatbot (grounded, safety refusals, offline fallback)
- [x] Retrieval-augmented report + medicine chat with citations

### Medicines
- [x] Seed dataset auto-load on startup
- [x] Search / browse / scan / verify endpoints
- [x] Medicine UI (search, photo scan, detail, verify)
- [x] CSV catalogue importer (source required, dosing refused)
- [ ] Expand the curated dataset beyond 22 medicines

### Advanced
- [ ] History + comparison UI
- [ ] Analytics + PDF export

### Testing
- [x] Extraction and analysis unit tests
- [x] End-to-end API flow test
- [x] RAG tests: chunking, user filter, safety refusal, citations, fallback, 503
- [ ] Measured accuracy on verified dataset
- [ ] Privacy and authorization review

### Submission
- [ ] Documentation and PPT
- [ ] Deployment + demo script
