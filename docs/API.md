# API Reference

Base URL: `http://localhost:8000`

All report endpoints require:

```http
Authorization: Bearer <access_token>
```

## Health

### `GET /api/health`

```json
{ "status": "ok", "app": "MediExplain AI", "version": "0.1.0", "ai_provider": "ollama:qwen3:8b", "ocr_available": true }
```

## Auth

### `POST /api/auth/register`

```json
{ "name": "Demo User", "email": "demo@example.com", "password": "demo12345" }
```

`201 Created`

```json
{ "id": 1, "name": "Demo User", "email": "demo@example.com", "created_at": "2026-11-02T10:00:00Z" }
```

### `POST /api/auth/login`

```json
{ "email": "demo@example.com", "password": "demo12345" }
```

```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "user": { "id": 1, "name": "Demo User", "email": "demo@example.com" }
}
```

### `GET /api/auth/me`

Returns the current user.

## Reports

### `POST /api/reports/upload`

`multipart/form-data`, field `file` (`.pdf`, `.jpg`, `.jpeg`, `.png`, max 15 MB).

`201 Created`

```json
{
  "id": 1,
  "original_filename": "sample_cbc_report.pdf",
  "report_type": "CBC",
  "status": "completed",
  "extraction_method": "text",
  "page_count": 1,
  "created_at": "2026-11-02T10:05:00Z",
  "results": [
    {
      "id": 1,
      "test_name": "Hemoglobin",
      "value": 11.2,
      "value_text": "11.2",
      "unit": "g/dL",
      "range_low": 13.0,
      "range_high": 17.0,
      "range_text": "13 - 17",
      "status": "LOW",
      "critical_flag": false,
      "confidence": 0.95,
      "source_page": 1
    }
  ],
  "disclaimer": "Informational only — not a diagnosis..."
}
```

Duplicate (same user, same bytes): `409 Conflict` with `{ "detail": { "message": "...", "report_id": 1 } }`.

### `GET /api/reports`

```json
{ "total": 2, "items": [ { "id": 2, "original_filename": "...", "status": "completed", "abnormal_count": 1, "result_count": 12, "created_at": "..." } ] }
```

### `GET /api/reports/{id}`

Full report with results and any stored explanations.

### `GET /api/reports/{id}/results`

```json
{
  "report_id": 1,
  "results": [ { "test_name": "Hemoglobin", "status": "LOW", "value": 11.2, "unit": "g/dL", "range_low": 13, "range_high": 17 } ]
}
```

### `POST /api/reports/{id}/analyze`

Re-runs the deterministic analyzer against the stored extraction and returns the updated results. Idempotent.

### `PATCH /api/reports/{id}/results/{result_id}`

Manual correction of one extracted result. Only the fields you send are changed;
send `null` to clear a numeric field.

```json
{ "value": 14.2, "range_low": 13, "range_high": 17 }
```

Accepted fields: `test_name`, `value`, `unit`, `range_low`, `range_high`,
`range_unit`, `range_text`, `value_text`.

After saving:

- the deterministic analyzer reclassifies the result (`status`, `critical_flag`,
  `notes`) and `value_text`/`range_text` are regenerated unless supplied;
- the row is marked `manually_corrected: true` with a `corrected_at` timestamp;
- explanations generated from the old values are deleted, so stale text is never
  shown beside a new number.

`422` for an empty body or an inverted interval (`range_low > range_high`);
`404` if the report or result does not belong to you.

### `POST /api/reports/{id}/explain?language=en`

Languages: `en`, `hi`, `hinglish`.

```json
{
  "report_id": 1,
  "language": "en",
  "provider": "template",
  "explanations": [
    {
      "result_id": 1,
      "test_name": "Hemoglobin",
      "text": "Hemoglobin is the protein in red blood cells that carries oxygen...",
      "model": "template",
      "source": "template"
    }
  ],
  "disclaimer": "AI-generated educational content, not medical advice."
}
```

### `POST /api/reports/{id}/chat`

Report-grounded conversation. The assistant may only discuss the results extracted
from this report. Questions asking for a diagnosis, medicine or treatment are
refused deterministically before any model is called. A stored conversation is
returned by `GET` and can be cleared with `DELETE`.

Request:

```json
{ "message": "Which results are out of range?", "language": "en" }
```

Languages: `en`, `hi`, `hinglish`.

```json
{
  "report_id": 1,
  "language": "en",
  "provider": "template",
  "reply": {
    "id": 2,
    "role": "assistant",
    "content": "**Report summary** ...",
    "language": "en",
    "model": "template",
    "source": "template",
    "cited_result_ids": [1, 4],
    "created_at": "2026-11-02T10:06:00Z"
  },
  "disclaimer": "AI-generated conversation about this report only..."
}
```

- `provider` is `template` when the offline fallback answered, otherwise the
  configured provider label (for example `ollama:qwen3:8b`).
- `cited_result_ids` lists the extracted results used to ground the reply.

### `GET /api/reports/{id}/chat`

```json
{ "report_id": 1, "messages": [ { "role": "user", "content": "..." }, { "role": "assistant", "content": "..." } ], "disclaimer": "..." }
```

### `DELETE /api/reports/{id}/chat`

`204 No Content`. Clears the stored conversation for this report.

### `DELETE /api/reports/{id}`

`204 No Content`. Deletes the database record and the stored file.

## Medicines (Phase 4)

All medicine endpoints require `Authorization: Bearer <token>`. Reference data
comes from a curated local seed set (`backend/data/medicines/seed.json`, loaded
automatically on first start), can be extended from a CSV of professionally
verified entries (`scripts/import_medicines.py`), and can be verified against
openFDA + RxNorm on demand. **No endpoint returns or accepts dosing
instructions**; `prescription_notes` only explains how to *read* the
prescription on the packet.

### `GET /api/medicines`

Browse the reference set (default 50, `limit` 1–100).

```json
{
  "query": "",
  "total": 22,
  "results": [
    {
      "id": 1,
      "slug": "paracetamol",
      "generic_name": "Paracetamol (Acetaminophen)",
      "brand_names": ["Crocin", "Dolo 650", "Calpol", "Tylenol"],
      "strengths": ["500 mg", "650 mg"],
      "forms": ["Tablet", "Syrup"],
      "verified": false,
      "source_name": "MediExplain curated summary",
      "region": "IN",
      "confidence": 1.0,
      "match_type": "browse",
      "matched_text": "Paracetamol (Acetaminophen)"
    }
  ],
  "disclaimer": "Educational medicine information only..."
}
```

### `GET /api/medicines/search?q=crocin&limit=10`

Deterministic, rule-based ranking — no LLM. Match order is exact → prefix →
contains → guarded fuzzy (aliases shorter than 5 compact characters are never
fuzzy-matched), so the same query always returns the same result.

```json
{
  "query": "crocin",
  "total": 1,
  "results": [
    { "id": 1, "generic_name": "Paracetamol (Acetaminophen)", "confidence": 0.99, "match_type": "exact", "matched_text": "Crocin" }
  ],
  "disclaimer": "..."
}
```

`match_type` is one of `exact`, `prefix`, `contains`, `fuzzy`, `browse`.

### `POST /api/medicines/scan`

`multipart/form-data` with `file` = JPG or PNG photograph of the packaging.
The image is OCR'd in memory and never stored.

```json
{
  "ocr_text": "GLYCOMET 500\nMetformin Hydrochloride\nTablets 500 mg",
  "ocr_confidence": 95.4,
  "candidates": [
    {
      "id": 4,
      "generic_name": "Metformin",
      "confidence": 0.99,
      "matched_text": "GLYCOMET 500",
      "detected_strength": "500 mg"
    }
  ],
  "warning": null,
  "disclaimer": "..."
}
```

`detected_strength` is read from the same line, an adjacent line, or the only
strength visible in the photo. A `warning` is set when nothing matched or the
top confidence is below `0.7`. `415` for a PDF, `422` for an unreadable image,
`503` when Tesseract is not installed.

### `GET /api/medicines/{id}`

Educational detail plus source attribution:

```json
{
  "generic_name": "Metformin",
  "uses": "Lowers blood sugar in type 2 diabetes...",
  "precautions": "...",
  "side_effects": "...",
  "prescription_notes": "Take with or just after meals as prescribed...",
  "aliases": [{ "alias": "Glycomet", "kind": "brand" }],
  "source_name": "MediExplain curated summary",
  "source_url": "",
  "external_source": null,
  "external_url": null,
  "external": null,
  "disclaimer": "..."
}
```

`verified: false` means the text is a curated educational summary, not confirmed
against a live drug label.

### `POST /api/medicines/{id}/verify?force=false`

Fetches the openFDA drug label and RxNorm names, caches the result in the
database, and returns the detail payload with:

- `verified: true`, `external_source`, `external_url` (DailyMed link),
  `external_fetched_at`;
- `external` — `indications`, `warnings`, `adverse_reactions`,
  `related_names`, `label_id`, `effective_time`;
- `verification` — `{"status": "verified" | "cached" | "unavailable", "message": "..."}`.

`dosage_and_administration` is deliberately never imported. Repeat calls return
`status: "cached"`; pass `force=true` to re-fetch. When the network is
unavailable the endpoint still returns `200` with `status: "unavailable"` and
the curated summary intact.

| `POST` | `/api/medicines/{id}/explain` | Catalogue-grounded AI explanation (`?language=en`) |

### `POST /api/medicines/{id}/explain?language=en`

Languages: `en`, `hi`, `hinglish`.

The model receives only the stored catalogue row (uses, precautions, side
effects, prescription-reading notes, source and verification state). There is
no dosing field, and the prompt forbids a dose, frequency or schedule. When no
provider is reachable the response falls back to a deterministic template.

```json
{
  "medicine": { "id": 4, "slug": "metformin", "generic_name": "Metformin" },
  "explanation": {
    "medicine_id": 4,
    "generic_name": "Metformin",
    "language": "en",
    "text": "**What is this medicine used for?**\n...",
    "model": "qwen3:8b",
    "source": "ollama",
    "sources": [
      {
        "name": "MediExplain curated summary",
        "url": "",
        "kind": "curated"
      }
    ],
    "disclaimer": "Educational information, not a prescription..."
  }
}
```

`source` is `template` when the offline fallback answered, otherwise the
provider name. `model` is the concrete model label or `template`. Each source
has `kind: "curated" | "label"`; label sources appear only after
`POST /api/medicines/{id}/verify` has cached an openFDA record.

## Error format

```json
{ "detail": "Human-readable message" }
```

`401` missing/invalid token · `404` not found or not owned · `413` too large · `415` unsupported type · `422` validation/processing failure.
