# How to Run MediExplain AI

This guide runs the full app locally: **FastAPI backend** on `http://localhost:8000` and the **React frontend** on `http://localhost:5173`.

> MediExplain AI is an educational tool, not a diagnostic system. The demo credentials and sample reports are for development only.

---

## 1. Prerequisites

| Requirement | Version | Needed for |
|---|---|---|
| Python | 3.10+ | Backend |
| Node.js + npm | Node 18+ | Frontend |
| Docker Desktop | any recent | PostgreSQL + Qdrant |
| Tesseract OCR | any recent | Scanned PDFs / JPG / PNG uploads (optional) |
| Ollama **or** an OpenRouter key | — | Real AI explanations and chat (optional) |

Without an AI provider the app still works: explanations and chat fall back to safe, deterministic templates.

Check what you have:

```powershell
python --version
node --version
npm --version
tesseract --version
ollama --version
```

---

## 2. Database setup (PostgreSQL)

Start Docker Desktop, then from the repository root:

```powershell
docker compose up -d postgres qdrant
docker compose ps
```

PostgreSQL 16 listens on `localhost:5432` with the development credentials from
`.env.example` (`mediexplain` / `mediexplain`). The API applies Alembic migrations
automatically on startup, so the schema is created on first run.

Useful commands:

```powershell
docker compose logs -f postgres     # database logs
docker compose stop postgres        # stop, keep data
docker compose down                 # stop and remove containers (data volume kept)
cd backend
.\.venv\Scripts\Activate.ps1
alembic upgrade head                # apply migrations manually
alembic current                     # show the applied revision
```

---

## 3. Backend setup

Open PowerShell at the repository root (`F:\MediExplain`):

```powershell
cd backend

# Create and activate a virtual environment (skip if backend\.venv already exists)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Create the local config file
Copy-Item ..\.env.example .env

# Start the API with auto-reload
uvicorn app.main:app --reload --port 8000
```

The server is ready when you see `MediExplain AI started | AI provider=... | OCR=...`.

Verify it:

- Health check: <http://localhost:8000/api/health>
- Interactive API docs: <http://localhost:8000/docs>

On first start the backend applies any pending migrations and creates the `data/uploads` / `data/processed` folders. If PostgreSQL is not reachable, startup fails with a clear connection error — start the container first.

### macOS / Linux equivalents

```bash
docker compose up -d postgres qdrant
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env
uvicorn app.main:app --reload --port 8000
```

---

## 4. Frontend setup

Open a **second** terminal at the repository root:

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Open <http://localhost:5173>.

`frontend/.env` should contain:

```dotenv
VITE_API_BASE_URL=http://localhost:8000
```

If the backend runs elsewhere, change that URL and restart `npm run dev`. The backend already allows CORS from `http://localhost:5173` and `http://127.0.0.1:5173` (see `FRONTEND_ORIGINS` in `backend/.env`).

---

## 5. First run

1. Go to <http://localhost:5173>.
2. Click **Register** and create an account (or use the demo account below).
3. Upload `samples/sample_cbc_report.pdf` or `samples/sample_lipid_report.pdf`.
4. Open the report to see extracted values, reference ranges, LOW/HIGH flags, and stored explanations.
5. Choose **English / हिन्दी / Hinglish** and generate explanations.
6. Ask the report chatbot questions such as *"Which results are out of range?"*
7. Open **Medicines**, search a medicine (for example `metformin`), and click **Explain with AI**.
8. Open **Delivery**, add medicines to the basket, choose a simulated pharmacy with a 60-minute ETA, and place a demo order. Stock is reserved; cancel the order from **My orders** to release it.
9. Open **Doctors**, allow location or pick a demo Bhopal area, then filter simulated specialists by specialty and compare distance and consultation fee.
10. Open the API docs and call `GET /api/v1/delivery/pharmacies`, `GET /api/v1/delivery/catalog`, `GET /api/v1/delivery/availability/1` and `GET /api/v1/doctors` with a bearer token to explore the simulated data.

### Demo account (optional)

From the repository root, with the backend dependencies installed:

```powershell
backend\.venv\Scripts\python.exe scripts\seed_demo.py
```

| Email | Password |
|---|---|
| `demo@mediexplain.app` | `DemoPass123` |

The script is safe to re-run: it resets the demo password and skips reports that are already uploaded. These credentials are **development-only**.

### Demo delivery accounts (optional)

The API seeds clearly labelled **simulated** Bhopal pharmacies and delivery roles on startup (`DELIVERY_AUTOLOAD_SEED=true`). To load or refresh them manually:

```powershell
backend\.venv\Scripts\python.exe scripts\seed_delivery.py --replace
```

| Role | Email | Password |
|---|---|---|
| pharmacy | `pharmacy.mp.nagar@demo.mediexplain.app` | `DemoPharmacy123` |
| rider | `rider.demo@demo.mediexplain.app` | `DemoRider123` |
| admin | `admin.demo@demo.mediexplain.app` | `DemoAdmin123` |

These are **local demonstration accounts only**; set `DELIVERY_SEED_DEMO_ACCOUNTS=false` outside a demo. Every seeded pharmacy, stock level, price and ETA is fabricated data, not a real business. See [`docs/DELIVERY.md`](docs/DELIVERY.md) for all accounts and the 7A–7C API.

### Demo specialist directory (optional)

The API seeds 14 clearly labelled **simulated** Bhopal specialists on startup
(`DOCTOR_AUTOLOAD_SEED=true`). To load or refresh them manually:

```powershell
backend\.venv\Scripts\python.exe scripts\seed_doctors.py --replace
```

The directory supports search, specialty filters and nearest-first distance. It
cannot book appointments and must never be used to contact a real doctor. See
[`docs/DOCTORS.md`](docs/DOCTORS.md).

---

## 6. Optional: enable AI

Edit `backend/.env`, then restart the backend.

### Option A — Local Ollama (default)

```powershell
ollama serve
ollama pull qwen3:8b
```

```dotenv
AI_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen3:8b
```

Qwen 3 is a reasoning model. The client turns its hidden thinking off automatically, so answers arrive faster and only the final text is shown.

### Option B — OpenRouter

Create a key at <https://openrouter.ai/keys>.

```dotenv
AI_PROVIDER=openrouter
OPENROUTER_API_KEY=sk-or-v1-...
OPENROUTER_MODEL=openrouter/auto
ALLOW_EXTERNAL_AI=true
```

`ALLOW_EXTERNAL_AI` is deliberately `false` by default: with it off, a hosted provider is ignored and the app uses templates, because report and medicine text would otherwise leave your machine.

### Option C — Template-only (no AI)

```dotenv
AI_PROVIDER=none
```

This is also what the test suite uses. Responses then report `provider: "template"`.

Confirm the active provider:

```powershell
curl.exe -s http://localhost:8000/api/health
```

---

## 7. Optional: OCR for scanned reports and photos

Text-based PDFs work without OCR. For scans, JPG or PNG uploads, install Tesseract and point the backend at it:

1. Windows installer: <https://github.com/UB-Mannheim/tesseract/wiki>
2. Set the path in `backend/.env` if `tesseract` is not on `PATH`:

```dotenv
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
```

3. Restart the backend and check `"ocr_available": true` in `/api/health`.

The OCR pipeline handles EXIF rotation, transparent PNGs, and tries 0°/90°/180°/270° when confidence is low — so a sideways phone photo can still work.

The same Tesseract install powers the medicine packaging scanner (`/app/medicines`). Without it, report OCR and photo scans are unavailable but name search still works.

---

## 8. Run the tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

Expected: **172 passed**. Tests use an isolated temporary **SQLite** database, a mocked/disabled AI provider, and need neither Docker, PostgreSQL, Ollama nor Tesseract.

Build the frontend for a production check:

```powershell
cd frontend
npm run build
```

Preview the build with `npm run preview`.

---

## 9. Regenerate sample reports (optional)

All sample values are fabricated.

```powershell
backend\.venv\Scripts\python.exe scripts\generate_sample_reports.py
```

This rewrites `samples/sample_cbc_report.pdf` and `samples/sample_lipid_report.pdf`.

---

## 10. Common problems

| Symptom | Fix |
|---|---|
| `Activate.ps1 ... cannot be loaded` | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then reactivate. |
| `docker` cannot connect to the daemon | Start Docker Desktop and wait for "Engine running", then retry. |
| `Connection refused` / `could not connect to server: localhost:5432` | Run `docker compose up -d postgres qdrant`, check `docker compose ps`, and confirm `DATABASE_URL` in `backend/.env`. |
| `relation "users" does not exist` | Migrations did not run. From `backend/`, run `alembic upgrade head` (or set `AUTO_MIGRATE=true`). |
| `alembic` command not found | Activate the venv, or use `python -m alembic ...`. |
| `Could not reach the server at http://localhost:8000` | Start the backend and confirm `/api/health` returns `status: ok`. |
| Browser blocks requests / CORS error | Add your frontend origin to `FRONTEND_ORIGINS` in `backend/.env` and restart. |
| Port 8000 or 5173 already in use | Stop the other process, or run `uvicorn ... --port 8001` and set `VITE_API_BASE_URL` accordingly. |
| `409 This exact file has already been uploaded` | Delete the existing report in the dashboard, or upload a different file. |
| `413` on upload | Files are limited to 15 MB (`MAX_UPLOAD_MB`). |
| `415` / unsupported type | Only `.pdf`, `.jpg`, `.jpeg` and `.png` are accepted. |
| Scanned report extracts nothing | Check `ocr_available` and `TESSERACT_CMD`; use a sharper, upright, well-lit image. |
| Explanations show `Offline template` | No AI provider is reachable. Start Ollama or set a valid OpenRouter key, then restart. |
| RAG chat returns `503` / "retrieval service is not available" | Start Qdrant (`docker compose up -d qdrant`) and confirm <http://127.0.0.1:6333/healthz> passes. |
| First RAG request hangs or fails | The embedding model (~470 MB) is downloading. Check internet access, then retry; later requests use the local cache. |
| RAG says "no matching reference" | The question did not match any stored chunk. Name a specific test, medicine or side effect. |
| Demo login fails | Re-run `scripts/seed_demo.py` from the repository root. |

---

## 11. Useful URLs

| URL | Purpose |
|---|---|
| <http://localhost:5173> | App (frontend) |
| <http://127.0.0.1:6333/dashboard> | Qdrant collections and points |
| <http://localhost:8000> | API root |
| <http://localhost:8000/docs> | Swagger UI |
| <http://localhost:8000/api/health> | Health + AI/OCR status |
| <http://localhost:5173/app/medicines> | Medicine search + photo scan |
| <http://localhost:5173/app/delivery> | Simulated 60-minute medicine delivery and demo orders |
| <http://localhost:5173/app/doctors> | Nearest simulated specialist directory |

---

## 12. Where things live

```text
backend/app/        API layer: routes, models, schemas, auth, config
backend/services/   extraction → analysis → explanation → chat pipeline
backend/services/medicines/  search, seeding, openFDA/RxNorm verification
backend/services/medicines/importer.py  CSV catalogue import (validated)
backend/data/medicines/seed.json  curated medicine reference set
backend/data/medicines/catalogue_template.csv  header for verified imports
backend/data/delivery/  simulated Bhopal pharmacies + inventory
backend/data/doctors/   simulated specialist directory
backend/migrations/ Alembic schema migrations
backend/tests/      pytest suite
frontend/src/       React pages, components, API client
frontend/src/hooks/ browser/demo location selection for distance features
docker-compose.yml  PostgreSQL 16 + Qdrant vector database
data/uploads/       private uploaded reports (git-ignored)
samples/            synthetic reports for demos and tests
scripts/            sample generator + demo/pharmacy/doctor seeds
docs/               architecture, API, safety, roadmap
```

For deeper details see [`README.md`](README.md), [`backend/README.md`](backend/README.md), [`docs/API.md`](docs/API.md) and [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## Before sharing or deploying

- Change `SECRET_KEY` and remove the demo account.
- Do not commit `.env`, database dumps/volumes, or real patient documents.
- Review `docs/SAFETY.md`; critical-value thresholds are placeholders awaiting clinical validation.
- A local prototype is **not** cleared for clinical use.
