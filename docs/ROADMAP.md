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
- [ ] Embeddings + Qdrant retrieval
- [ ] RAG answers with source citations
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

### Phase 6 — RAG-based healthcare chatbot (next)

- [ ] Document chunking and sentence-transformer embeddings
- [ ] Qdrant collection and semantic search
- [ ] Retrieval-augmented answers with citations
- [ ] Report and medicine knowledge retrieval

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
- [ ] RAG knowledge base
- [x] Report chatbot (grounded, safety refusals, offline fallback)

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
- [ ] Measured accuracy on verified dataset
- [ ] Privacy and authorization review

### Submission
- [ ] Documentation and PPT
- [ ] Deployment + demo script
