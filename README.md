# MediExplain AI

**An Intelligent Medical Report Analysis, Explanation and Health Information Assistant**

MediExplain AI is a full-stack AI application that helps people understand their laboratory reports. It extracts test names, values, units and reference ranges from PDF/image reports, flags values outside the **report's own** reference interval, and explains the findings in plain language (English / Hindi / Hinglish) with an AI assistant grounded in trusted medical references.

> **Medical disclaimer:** MediExplain AI is an educational, informational tool. It is **not** a diagnostic system, does not provide medical advice, and must not replace a qualified healthcare professional. Out-of-range values are **not** a diagnosis. Always discuss results with your doctor.

---

## Table of contents

- [Problem](#problem)
- [Core workflow](#core-workflow)
- [Feature status](#feature-status)
- [Architecture](#architecture)
- [Technology stack](#technology-stack)
- [Repository structure](#repository-structure)
- [Quick start](#quick-start)
- [API overview](#api-overview)
- [Safety and privacy](#safety-and-privacy)
- [Roadmap](#roadmap)
- [Documentation](#documentation)

---

## Problem

Laboratory reports contain technical names, numbers, units and reference ranges that most patients cannot interpret. Reading a value without understanding context can cause unnecessary anxiety or false reassurance. MediExplain AI closes that gap by turning a report into a structured, explainable summary — while keeping the original laboratory values and ranges intact.

## Core workflow

```text
Upload report (PDF / JPG / PNG)
        │
        ▼
Document processing  ── selectable text? ──► PyMuPDF + pdfplumber
        │                                    (scanned → page images → Tesseract OCR)
        ▼
Normalize text → extract test / value / unit / reference range
        │
        ▼
Deterministic analysis engine (LOW / HIGH / NORMAL / UNKNOWN)
        │
        ▼
AI explanation engine (local Ollama + Qwen, OpenRouter or hosted LLM)
        │
        ▼
Dashboard · history · comparison · PDF export
        │
        ▼
Report-grounded chatbot with RAG retrieval + source citations
```

## Feature status

| # | Module | Status |
|---|--------|--------|
| 1 | Authentication (JWT, bcrypt) | ✅ Implemented |
| 2 | User dashboard | ✅ Implemented |
| 3 | Report upload (PDF/JPG/PNG) | ✅ Implemented |
| 4 | OCR engine (text + table + OCR fallback) | ✅ Implemented |
| 5 | Structured data extraction | ✅ Implemented (rule-based v1) |
| 6 | Analysis engine (range flags, units, critical flags) | ✅ Implemented |
| 7 | AI explanation engine (Ollama/Qwen + offline fallback) | ✅ Implemented |
| 8 | AI chatbot (report-grounded, safety refusals, offline fallback) | ✅ Implemented |
| 9 | Medical knowledge base (RAG + Qdrant + citations) | ✅ Implemented |
| 10 | Report history | ✅ Implemented |
| 11 | Report comparison | ⏳ Planned |
| 12 | Manual correction of extracted values | ✅ Implemented |
| 13 | Medicine intelligence (search, photo scan, label verify) | ✅ Implemented |
| 14 | CSV catalogue import (source required, no dosing) | ✅ Implemented |
| 15 | Medicine AI explanation (catalogue-grounded, EN/HI/Hinglish) | ✅ Implemented |
| 16 | RAG medicine chat (retrieved reference + citations) | ✅ Implemented |
| 17 | Export & sharing (PDF) | ⏳ Planned |

Legend: ✅ working code + tests · 🚧 under construction · ⏳ planned.

**Try it now:** run both apps, create an account and upload `samples/sample_cbc_report.pdf`.

## Architecture

```mermaid
flowchart LR
    UI[React + Vite] -->|REST / JWT| API[FastAPI]
    API --> AUTH[Auth service]
    API --> DOC[Document processor]
    DOC --> PDF[PyMuPDF / pdfplumber]
    DOC --> OCR[Tesseract fallback]
    DOC --> EXT[Data extraction]
    EXT --> ANA[Rule-based analyzer]
    ANA --> DB[(PostgreSQL)]
    ANA --> EXP[Explanation service]
    EXP --> LLM{AI provider}
    LLM --> OLL[Ollama + Qwen]
    LLM --> OR[OpenRouter]
    LLM --> CLOUD[Cloud LLM API]
    API --> RAG[RAG service]
    RAG --> EMB[Sentence Transformers]
    RAG --> VEC[(Qdrant)]
    RAG --> LLM
    API --> MED[Medicine engine]
    MED --> SEED[(Curated seed set)]
    MED --> FDA[openFDA + RxNorm]
```

Seven layers: **frontend → API → processing → analysis → retrieval → AI → storage**. The AI provider is pluggable, so the app works with a local model or a hosted API without changing business logic. Retrieval keeps report data in a private per-user collection and medicine references in a shared curated collection.

## Technology stack

| Category | Technology |
|----------|------------|
| Frontend | React + Vite, Tailwind CSS, Recharts, Lucide |
| Backend | Python 3.10+, FastAPI, SQLAlchemy |
| Database | PostgreSQL (Alembic migrations); SQLite fallback for tests |
| PDF extraction | PyMuPDF, pdfplumber |
| OCR | Tesseract (`pytesseract`) |
| AI inference | Ollama + Qwen (local), OpenRouter or other hosted LLM |
| Medicine data | Curated seed set + openFDA drug labels + RxNorm |
| Embeddings / RAG | Sentence Transformers (`paraphrase-multilingual-MiniLM-L12-v2`, 384-d), Qdrant |
| Auth | JWT + bcrypt |
| Deployment | Docker / Docker Compose |

## Repository structure

```text
MediExplain/
├── backend/                  # FastAPI service + processing pipeline
│   ├── app/                  # API layer (routes, models, schemas, core)
│   ├── services/             # Document → analysis → explanation pipeline
│   ├── services/medicines/   # Medicine search, seeding + label verification
│   ├── data/medicines/       # Curated medicine reference set (seed.json)
│   ├── migrations/           # Alembic database migrations
│   ├── tests/                # Pytest suite
│   └── README.md
├── frontend/                 # React + Vite client (in progress)
├── data/                     # Runtime data (git-ignored)
│   ├── uploads/              # Private uploaded reports
│   └── processed/            # Optional processed artifacts
├── docker-compose.yml        # PostgreSQL + Qdrant (report and medicine vectors)
├── samples/                  # Synthetic reports for demos and tests
├── scripts/                  # Sample-report generator
├── docs/                     # Architecture, API, safety notes
├── .env.example
└── README.md
```

## Quick start

### 1. Database and vector store

Docker Desktop must be running. From the repository root:

```powershell
docker compose up -d postgres qdrant
```

This starts PostgreSQL 16 on `localhost:5432` and Qdrant on `localhost:6333`
(dashboard: <http://localhost:6333/dashboard>) with the development credentials
from `.env.example`. The API applies Alembic migrations automatically on
startup, or you can run them manually with `alembic upgrade head`.

The first RAG request downloads the embedding model
`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (~470 MB) into the
Hugging Face cache; after that, embeddings run locally. Without internet access
the first download fails and RAG endpoints return `503` while the rest of the app
keeps working.

### 2. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item ..\.env.example .env
uvicorn app.main:app --reload --port 8000
```

Open API docs: <http://localhost:8000/docs>

Run tests (they use an isolated SQLite database and need no Docker):

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pytest -q
```

### 3. AI provider (optional)

Explanations fall back to safe, deterministic templates when no model is available. To enable local AI:

```powershell
ollama serve
ollama pull qwen3:8b
```

Set `AI_PROVIDER=ollama` and `OLLAMA_MODEL=qwen3:8b` in `backend/.env`. Reasoning models such as Qwen 3 emit a hidden "thinking" block; the client disables it and strips any leftover tags, so only the final answer is stored. If the model is unavailable, the API degrades gracefully to template explanations.

Hosted providers are **off by default**. Set `ALLOW_EXTERNAL_AI=true` only after the app has explicit user consent for sending report and medicine text off the machine.

To use a hosted model through **OpenRouter** instead:

```dotenv
AI_PROVIDER=openrouter
OPENROUTER_API_KEY=sk-or-v1-...
OPENROUTER_MODEL=openrouter/auto
```

Create a key at <https://openrouter.ai/keys>, then restart the backend. Any
OpenRouter model slug can be used via `OPENROUTER_MODEL`. The key is read
server-side only and is never exposed to the frontend; failed requests fall back
to template explanations.

### 4. Frontend

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Open <http://localhost:5173>. The client expects the API at `http://localhost:8000`
(change `VITE_API_BASE_URL` if needed).

### 5. Synthetic sample reports

```powershell
backend\.venv\Scripts\python.exe scripts\generate_sample_reports.py
```

This creates `samples/sample_cbc_report.pdf` and `samples/sample_lipid_report.pdf`.
All values are fabricated — see [`samples/README.md`](samples/README.md).

### 6. Demo account (optional)

Seed a ready-to-use login with both sample reports already uploaded and analyzed:

```powershell
backend\.venv\Scripts\python.exe scripts\seed_demo.py
```

| Email | Password |
|-------|----------|
| `demo@mediexplain.app` | `DemoPass123` |

The script is safe to re-run: it resets the demo password and skips reports that
are already attached. These are **development-only** credentials — change or
remove them before any public deployment.

## API overview

| Method | Endpoint | Purpose |
|--------|----------|---------|
| `GET` | `/api/health` | Health check |
| `POST` | `/api/auth/register` | Create account |
| `POST` | `/api/auth/login` | Obtain JWT |
| `GET` | `/api/auth/me` | Current user |
| `POST` | `/api/reports/upload` | Upload + process a report |
| `GET` | `/api/reports` | List current user's reports |
| `GET` | `/api/reports/{id}` | Report details + results |
| `GET` | `/api/reports/{id}/results` | Extracted results |
| `POST` | `/api/reports/{id}/analyze` | Re-run deterministic analysis |
| `POST` | `/api/reports/{id}/explain` | Generate AI explanations |
| `PATCH` | `/api/reports/{id}/results/{result_id}` | Correct an extracted value |
| `POST` | `/api/reports/{id}/chat` | Ask a report-grounded question |
| `GET` | `/api/reports/{id}/chat` | Stored conversation |
| `DELETE` | `/api/reports/{id}/chat` | Clear stored conversation |
| `DELETE` | `/api/reports/{id}` | Delete report and stored file |
| `GET` | `/api/medicines` | Browse the medicine reference set |
| `GET` | `/api/medicines/search?q=` | Rank branded/generic matches |
| `POST` | `/api/medicines/scan` | Read a packaging photo (OCR) |
| `GET` | `/api/medicines/{id}` | Uses, precautions, side effects, sources |
| `POST` | `/api/medicines/{id}/verify` | Verify against openFDA + RxNorm |
| `POST` | `/api/medicines/{id}/explain` | Catalogue-grounded AI explanation |
| `POST` | `/api/v1/rag/index-report/{id}` | Index one owned report into Qdrant |
| `POST` | `/api/v1/rag/index-medicine/{id}` | Index one medicine reference |
| `POST` | `/api/v1/rag/chat` | Retrieval-augmented chat with cited sources |

All `/api/reports*`, `/api/medicines*` and `/api/v1/rag*` endpoints require `Authorization: Bearer <token>` and enforce per-user ownership where applicable.

## Safety and privacy

- Passwords are hashed with **bcrypt**; API access uses **JWT**.
- Every report query is scoped to the authenticated user.
- Uploads are validated by extension **and** file signature, size-limited, and stored outside any public web root.
- The deterministic analysis layer, not the LLM, decides LOW/HIGH/NORMAL. The LLM only explains.
- The LLM is instructed to never invent values, never diagnose, never prescribe, and to surface uncertainty.
- Medicine explanations are grounded only in the stored catalogue row; there is no dosing field and the prompt forbids a dose, frequency or schedule.
- RAG retrieval applies a `user_id` filter to every report search, and ownership is re-checked in the backend before indexing or answering. Report vectors live in a separate `medical_reports` collection from the shared `verified_medicines` collection.
- RAG answers may only cite retrieved evidence, must mark curated vs label-verified medicine text, and refuse dosing, diagnosis and treatment requests before retrieval.
- Hosted LLM providers stay disabled (`ALLOW_EXTERNAL_AI=false`) until explicit consent exists for sending health text off the machine.
- Original laboratory values, units and reference ranges are preserved verbatim.
- A critical-value flag uses a configurable threshold table that **must be clinically validated** before any real deployment.

For an India deployment, review the DPDP framework and applicable medical-device software regulations. A college prototype is not cleared for clinical use.

## Roadmap

**Phase 1 — MVP (complete):** upload PDF → extract CBC values → reference ranges → HIGH/LOW flags → simple explanations.

**Phase 2 — Intelligent app (complete):** OCR for scans, report chat, manual correction, history, EN/HI/Hinglish output.

**Phase 4 — Medicine intelligence (complete):** curated + openFDA/RxNorm medicine catalogue, photo scan, catalogue-grounded explanations.

**Phase 5 — AI explanation engine (complete):** local/hosted provider abstraction, persisted explanations, safety refusals, deterministic fallback.

**Phase 6 — RAG chatbot (complete):** two Qdrant collections (`medical_reports`, `verified_medicines`), multilingual sentence-transformer embeddings, user-scoped retrieval, cited answers and source panels in report and medicine chat.

**Phase 7 — Health records & analytics dashboard (next):** report history, cross-date comparison, laboratory trend charts, medicine history and downloadable summaries.

See [`docs/ROADMAP.md`](docs/ROADMAP.md) for the 10-week plan and task tracker.

## Documentation

- [`backend/README.md`](backend/README.md) — backend setup, pipeline, endpoints, tests
- [`frontend/README.md`](frontend/README.md) — frontend setup (in progress)
- [`docs/README.md`](docs/README.md) — documentation index
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — system and data-flow design
- [`docs/SAFETY.md`](docs/SAFETY.md) — medical safety and privacy requirements
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — milestones and checklist

---

Built as a B.Tech CSE (AI & ML) major project.
