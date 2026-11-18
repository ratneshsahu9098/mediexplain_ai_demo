# MediExplain AI — Frontend

React + Vite client for MediExplain AI. Implements the full journey: landing →
register/login → dashboard → upload → report analysis → AI explanations and
RAG report chat → medicine search, photo scan, catalogue-grounded explanations
and RAG medicine chat.

## Setup

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

- Dev URL: <http://localhost:5173>
- API base URL: `VITE_API_BASE_URL` (default `http://localhost:8000`)
- Production build: `npm run build` → `dist/`

The backend must be running and its `FRONTEND_ORIGINS` must include the frontend origin.

## Implemented pages

| Route | Screen | Notes |
|-------|--------|-------|
| `/` | Landing | Product overview, workflow, safety and CTA |
| `/login` | Login | JWT session stored in localStorage |
| `/register` | Register | Creates account then signs in |
| `/app` | Dashboard | Totals, latest analysis, recent reports, empty state |
| `/app/upload` | Upload | Drag & drop, validation, image preview, progress |
| `/app/reports/:id` | Report analysis | Results table, flags, critical alert, explanations, RAG chat |
| `/app/medicines` | Medicine intelligence | Search, photo scan, sources, AI explanation, RAG chat |
| `*` | Not found | — |

## Structure

```text
frontend/
├── src/
│   ├── components/          # Brand, badges, disclaimer, dropzone pieces, text renderer
│   ├── context/AuthContext  # Session bootstrap, login/register/logout
│   ├── layouts/AppLayout    # Sidebar shell + mobile navigation
│   ├── pages/               # Landing, auth, dashboard, upload, report
│   ├── services/api.js      # Fetch wrapper, typed errors, XHR upload progress
│   ├── utils/format.js      # Dates, numbers, file sizes, status counts
│   ├── App.jsx
│   └── main.jsx
├── .env.example
├── index.html
├── package.json
├── postcss.config.js
├── tailwind.config.js
└── vite.config.js
```

## Behaviour and safety

- Status is always shown with a **text label and icon**, never colour alone.
- Uploads are validated client-side (type, size) and again on the server (signature, size).
- Critical-value results show an urgent banner and never an AI reassurance.
- AI explanations are labelled with their source (`Offline template` or `AI · provider`).
- The original extracted value, unit and report range stay visible above the explanation.
- Medicine explanations show their source references and never a dose or schedule.
- RAG chat auto-indexes the selected report or medicine before asking, shows every
  retrieved passage with its `[R1]`/`[M1]` reference, page and match score, and
  labels "Evidence only · AI offline" when the deterministic fallback answered.
- The report can be deleted from the UI, including its stored file.

## Next frontend work (Phase 7B+)

- Quick Medicine Delivery store: medicine search, product detail, cart and address selection.
- Checkout with prescription upload and order tracking timeline.
- Pharmacy dashboard (incoming orders, stock, prescription review).
- Rider dashboard (pickup/delivery status) and admin delivery view.
- Cross-report comparison and laboratory trend charts.
- Medicine history and a health summary dashboard.
- PDF export and sharing.
- Hindi UI copy (explanations and chat already support Hindi/Hinglish).
