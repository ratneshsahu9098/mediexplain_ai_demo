# API Reference

Base URL: `http://localhost:8000`

Report, medicine, RAG and delivery endpoints require:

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
{ "id": 1, "name": "Demo User", "email": "demo@example.com", "role": "customer", "phone": "", "created_at": "2026-11-02T10:00:00Z" }
```

### `POST /api/auth/login`

```json
{ "email": "demo@example.com", "password": "demo12345" }
```

```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "user": {
    "id": 1,
    "name": "Demo User",
    "email": "demo@example.com",
    "role": "customer",
    "phone": "",
    "created_at": "2026-11-02T10:00:00Z"
  }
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

## RAG chatbot (Phase 6)

The retrieval layer keeps two Qdrant collections:

| Collection | Scope | Filter |
|------------|-------|--------|
| `medical_reports` | Private, one point set per indexed report | Always `kind=report` **and** `user_id`; optionally `report_id` |
| `verified_medicines` | Shared medicine catalogue | `kind=medicine`; optionally `medicine_id` |

Embeddings are generated locally with
`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (384 dimensions).
The first request loads the model and may take a minute; after that, indexing and
retrieval are fast. If Qdrant or the model is unavailable the endpoints return
`503`.

### `POST /api/v1/rag/index-report/{id}`

Indexes the extracted results of one **owned** report. Each result becomes a
chunk carrying the value, unit, the report's own reference range, status, page
and `user_id`. Indexing is idempotent: unchanged content is skipped.

```json
{
  "id": 1,
  "kind": "report",
  "collection": "medical_reports",
  "chunks": 9,
  "skipped": false,
  "message": "Report indexed."
}
```

`?force=true` re-embeds even when the content hash matches.
`400` if the report is not completed or has no results; `404` if it is not yours.

### `POST /api/v1/rag/index-medicine/{id}`

Splits the stored medicine reference into overview, uses, precautions, side
effects, prescription-reading and label-excerpt chunks. Curated entries may be
indexed even before label verification; the payload then records
`verified: false` and the prompt labels it "curated summary, not
label-confirmed".

```json
{
  "id": 7,
  "kind": "medicine",
  "collection": "verified_medicines",
  "chunks": 5,
  "skipped": false,
  "message": "Medicine indexed."
}
```

### `POST /api/v1/rag/chat`

Retrieves the most similar chunks from the selected source(s), then asks the
configured LLM to answer **only** from that evidence. Every answer carries the
references (`R1`, `R2` for reports; `M1`, `M2` for medicines) and the UI shows
the matching passages.

Request:

```json
{
  "message": "What was my hemoglobin result?",
  "language": "en",
  "report_id": 1,
  "medicine_id": null,
  "history": [
    { "role": "user", "content": "Which results are out of range?" },
    { "role": "assistant", "content": "Hemoglobin is below the printed range..." }
  ]
}
```

At least one of `report_id` or `medicine_id` is required (`422` otherwise).
`history` is optional, limited to 10 turns, and is used only as conversational
context — never as evidence. Languages: `en`, `hi`, `hinglish`.

```json
{
  "language": "en",
  "answer": "Your hemoglobin result was 11.2 g/dL [R1], below the report's reference range of 13.0 - 17.0 g/dL [R1]...",
  "provider": "ollama",
  "model": "qwen3:8b",
  "sources": [
    {
      "ref": "R1",
      "kind": "report",
      "title": "Hemoglobin",
      "snippet": "Result: Hemoglobin\nValue: 11.2 g/dL\nReference range: 13.0 - 17.0 g/dL\nStatus: LOW\nPage: 1",
      "page": 1,
      "score": 0.8031,
      "report_id": 1,
      "medicine_id": null,
      "url": ""
    }
  ],
  "used_report_id": 1,
  "used_medicine_id": null,
  "disclaimer": "Retrieval-augmented educational information, not verified medical advice..."
}
```

- `provider` is `template` when the deterministic evidence fallback answered,
  otherwise the provider name (`ollama`, `openrouter`, ...).
- `model` is the concrete model label or `template`.
- `sources[].score` is the cosine similarity of the retrieved chunk.
- Report sources include the original `page`; medicine sources may include a
  `url` to the stored reference.
- If nothing passes `RAG_MIN_SCORE`, the answer says that no matching reference
  was found instead of guessing.

The endpoint is stateless: the client sends the recent turns it wants the model
to see. Report-scoped persistent history remains available through
`/api/reports/{id}/chat`.

Safety is enforced before retrieval: questions asking for a dose, a diagnosis, a
treatment choice, or "which medicine should I take" are refused with a localised
template answer (`provider: "template"`, empty `sources`). Explaining what a
medicine is used for remains allowed.

### Privacy guarantees

- Report indexing first loads the report with `WHERE id = ? AND user_id = ?`;
  another user's id returns `404` before any embedding happens.
- Retrieval for reports always includes `user_id` in the Qdrant filter, so
  cross-user leakage is not possible even if an id is guessed.
- Report text is embedded and stored locally; only the configured LLM provider
  sees the retrieved passages, and hosted providers stay behind
  `ALLOW_EXTERNAL_AI`.

## Quick Medicine Delivery (Phases 7A-7C)

All delivery endpoints require `Authorization: Bearer <token>`. Every pharmacy,
stock level, price and delivery estimate in this prototype is **simulated
demonstration data**, and the API says so explicitly.

### `GET /api/v1/delivery/pharmacies`

Lists participating pharmacies. Inactive rows are hidden by default; pass
`?active_only=false` to include them.

```json
{
  "pharmacies": [
    {
      "id": 1,
      "code": "sim-mp-nagar",
      "name": "Simulated Pharmacy - MP Nagar",
      "phone": "+91-90000-01001",
      "address": "Demo Plot 1, Simulated Zone, MP Nagar",
      "landmark": "Opposite the demo bus stop",
      "city": "Bhopal",
      "pincode": "462033",
      "latitude": 23.2335,
      "longitude": 77.4345,
      "is_active": true,
      "is_simulated": true,
      "avg_prep_minutes": 12,
      "service_radius_km": 5.0,
      "opening_hours": "08:00-23:00"
    }
  ],
  "count": 3,
  "simulated": true,
  "simulated_data_disclaimer": "All pharmacies, stock levels, prices and delivery estimates shown here are simulated demonstration data...",
  "delivery_target_minutes": 60
}
```

### `GET /api/v1/delivery/pharmacies/{id}`

Returns one pharmacy. `404` when the id does not exist.

### `GET /api/v1/pharmacy/profile`

Requires a `pharmacy`-role account linked to a pharmacy. Returns the staff user
and their pharmacy. A customer, rider or admin account receives `403`.

```json
{
  "user": {
    "id": 8,
    "name": "Simulated Pharmacist - MP Nagar",
    "email": "pharmacy.mp.nagar@demo.mediexplain.app",
    "role": "pharmacy",
    "phone": "+91-90000-02001",
    "pharmacy_id": 1
  },
  "pharmacy": { "id": 1, "code": "sim-mp-nagar", "...": "..." },
  "simulated": true,
  "simulated_data_disclaimer": "All pharmacies, stock levels, prices and delivery estimates shown here are simulated demonstration data..."
}
```

### `GET /api/v1/delivery/catalog`

Searches the shared medicine catalogue. `search` matches generic names, slugs,
brand aliases, strengths and formulations. `limit` is 1-100 (default 30).

```json
{
  "query": "para",
  "count": 1,
  "results": [
    {
      "id": 1,
      "slug": "paracetamol",
      "generic_name": "Paracetamol (Acetaminophen)",
      "brand_names": ["Crocin", "Dolo 650", "Calpol", "Tylenol"],
      "strengths": ["500 mg", "650 mg"],
      "forms": ["Tablet", "Syrup"],
      "verified": false,
      "in_stock_pharmacies": 3,
      "lowest_price": 22.5,
      "prescription_required": false
    }
  ],
  "simulated": true,
  "simulated_data_disclaimer": "All pharmacies, stock levels, prices and delivery estimates shown here are simulated demonstration data..."
}
```

`GET /api/v1/delivery/catalog/{medicine_id}` returns one catalogue card and
`404` for an unknown id.

### `GET /api/v1/delivery/availability/{medicine_id}`

Compares every sellable SKU at active pharmacies with stock available. Optional
query parameters:

| Parameter | Meaning |
|-----------|---------|
| `postal_code` | Exact pharmacy pincode filter |
| `latitude`, `longitude` | Supply both to include straight-line distance and ETA |

Inactive pharmacies, unavailable rows and zero-available stock are excluded. One
offer is returned per SKU, so a pharmacy may appear more than once when it stocks
multiple strengths. Offers are sorted by price, then distance.

```json
{
  "medicine": { "id": 1, "slug": "paracetamol", "...": "..." },
  "offers": [
    {
      "pharmacy_id": 1,
      "pharmacy_code": "sim-mp-nagar",
      "pharmacy_name": "Simulated Pharmacy - MP Nagar",
      "pincode": "462033",
      "inventory_id": 1,
      "medicine_id": 1,
      "sku": "SIM-PARA-500-TAB",
      "brand": "DemoCare Paracetamol",
      "strength": "500 mg",
      "formulation": "Tablet",
      "stock_quantity": 60,
      "reserved_quantity": 0,
      "available_quantity": 60,
      "price": 22.5,
      "prescription_required": false,
      "is_simulated": true,
      "distance_km": 2.1,
      "estimated_minutes": 20,
      "can_meet_delivery_target": true,
      "within_service_radius": true
    }
  ],
  "count": 4,
  "postal_code": null,
  "delivery_target_minutes": 60,
  "simulated": true,
  "simulated_data_disclaimer": "All pharmacies, stock levels, prices and delivery estimates shown here are simulated demonstration data..."
}
```

### `GET /api/v1/delivery/pharmacies/{id}/inventory`

Lists every inventory row for one pharmacy, including unavailable SKUs. Returns
`404` for an unknown pharmacy. This read endpoint is available to any
authenticated account.

### `PUT /api/v1/delivery/pharmacies/{id}/inventory/{medicine_id}`

Updates stock and price for one SKU. Requires a `pharmacy`-role account linked to
that pharmacy, or an `admin` account. Pharmacy staff updating another pharmacy
receive `403`; customers and riders receive `403`.

```json
{
  "stock_quantity": 75,
  "price": 22.5,
  "sku": "SIM-PARA-500-TAB",
  "is_available": true
}
```

`sku` is optional. It selects a specific strength/formulation when a pharmacy
stocks several SKUs for the same medicine; without it, the oldest matching row
is updated. If no row exists, the supplied identity fields (or catalogue
defaults) create a simulated SKU. Stock below `reserved_quantity` returns `409`.
This endpoint is a local prototype and has no audit trail yet.

### `POST /api/v1/delivery/matching`

Finds pharmacies that can supply **every** requested catalogue medicine.

```json
{
  "medicine_ids": [1, 6],
  "postal_code": "462016",
  "latitude": 23.2156,
  "longitude": 77.4264
}
```

`latitude` and `longitude` must be supplied together. Results contain one
cheapest in-stock SKU per requested medicine, a simulated total, straight-line
distance, ETA and `can_meet_delivery_target`. Results are sorted by distance,
then ETA and total price. Unknown medicine ids return `404`.

```json
{
  "requested_medicine_ids": [1, 6],
  "results": [
    {
      "pharmacy_id": 2,
      "pharmacy_code": "sim-arera-colony",
      "pharmacy_name": "Simulated Pharmacy - Arera Colony",
      "items": [
        { "medicine_id": 1, "inventory_id": 6, "sku": "SIM-AR-PARA-500-TAB", "price": 24.0, "...": "..." },
        { "medicine_id": 6, "inventory_id": 9, "sku": "SIM-AR-CET-10-TAB", "price": 19.0, "...": "..." }
      ],
      "total_price": 43.0,
      "distance_km": 0.0,
      "estimated_minutes": 18,
      "can_meet_delivery_target": true,
      "within_service_radius": true,
      "is_simulated": true
    }
  ],
  "count": 3,
  "delivery_target_minutes": 60,
  "delivery_fee": 25.0,
  "simulated": true,
  "simulated_data_disclaimer": "All pharmacies, stock levels, prices and delivery estimates shown here are simulated demonstration data..."
}
```

See [`DELIVERY.md`](DELIVERY.md) for the schema, roles, demo accounts, simulated
seed set, catalogue/inventory endpoints and order state machine. Prescription
upload, pharmacist review and rider tracking endpoints arrive in phases 7C+ and
7D–7E.

## Demo checkout and order history (Phase 7C)

Checkout reserves pharmacy stock in the same transaction that creates the order.
Cancelling releases it. All fees, stock and ETAs are simulated; no card credential
is collected or stored.

### `GET /api/v1/delivery/addresses`

Returns the current customer's saved demo addresses, default first.

```json
[
  {
    "id": 1,
    "user_id": 4,
    "label": "Home",
    "recipient_name": "Demo Customer",
    "phone": "+91-90000-03001",
    "address_line": "Demo House 1, Simulated Street",
    "landmark": "Near the demo park",
    "city": "Bhopal",
    "pincode": "462033",
    "latitude": 23.2335,
    "longitude": 77.4345,
    "is_default": true,
    "created_at": "2026-11-23T10:00:00Z"
  }
]
```

### `POST /api/v1/delivery/addresses`

Body: `label`, `recipient_name`, `phone`, `address_line`, optional `landmark`,
`city`, required 6–10 digit `pincode`, optional `latitude`/`longitude` (together)
and `is_default`. Returns `201` with the saved address.

### `POST /api/v1/delivery/orders`

Provide either a saved `address_id` **or** an inline `address` object, never both.
Each item references an inventory row returned by availability or matching.

```json
{
  "pharmacy_id": 2,
  "items": [
    { "inventory_id": 6, "quantity": 2 }
  ],
  "address": {
    "label": "Home",
    "recipient_name": "Demo Customer",
    "phone": "+91-90000-03001",
    "address_line": "Demo House 1, Simulated Street",
    "landmark": "Near the demo park",
    "city": "Bhopal",
    "pincode": "462033",
    "latitude": 23.2335,
    "longitude": 77.4345,
    "is_default": true
  },
  "notes": "Leave at reception"
}
```

Returns `201` with the order:

```json
{
  "id": 7,
  "reference": "MED-1A2B3C4D5E6F",
  "status": "PENDING",
  "prescription_required": false,
  "subtotal": 48.0,
  "delivery_fee": 25.0,
  "total": 73.0,
  "estimated_minutes": 18,
  "can_meet_delivery_target": true,
  "payment_status": "PENDING",
  "items": [
    {
      "inventory_id": 6,
      "medicine_name": "Paracetamol (Acetaminophen)",
      "brand": "Crocin",
      "strength": "500 mg",
      "quantity": 2,
      "unit_price": 24.0,
      "line_total": 48.0
    }
  ],
  "pharmacy": { "id": 2, "name": "Simulated Pharmacy - Arera Colony" },
  "address": { "pincode": "462033" },
  "status_history": [
    { "old_status": "", "new_status": "PENDING", "note": "Demo order created." }
  ],
  "tracking_events": [],
  "simulated": true,
  "simulated_data_disclaimer": "All pharmacies, stock levels, prices and delivery estimates shown here are simulated demonstration data..."
}
```

Errors:

| Status | Reason |
|--------|--------|
| `404` | Unknown/inactive pharmacy, unknown address, or another account's address |
| `409` | Inventory not sold by that pharmacy, unavailable SKU, or insufficient stock |
| `422` | Empty basket, quantity outside 1–20, both address forms, or invalid coordinates |

If any item requires a prescription, the order starts as `PRESCRIPTION_REVIEW`
instead of `PENDING`. Prescription upload and pharmacist approval are not part of
this demo.

### `GET /api/v1/delivery/orders`

Returns `{ "orders": [...], "count": n, "simulated": true, ... }`, newest first.
Each order includes its items, pharmacy, address, payment status, status history
and tracking events. Only the owning account can see an order.

### `GET /api/v1/delivery/orders/{id}`

Returns one owned order in the same shape as the list item. Another account gets
`404`.

### `POST /api/v1/delivery/orders/{id}/cancel`

Cancels a `PENDING`, `PRESCRIPTION_REVIEW` or `PHARMACY_ACCEPTED` demo order,
releases every reserved unit and marks the demo payment `CANCELLED`. Later states
return `409`.

## Specialist doctors (simulated)

Every doctor, clinic, phone number, fee and availability window is invented
demonstration data. The directory does not book appointments or provide medical
advice. See [`DOCTORS.md`](DOCTORS.md).

All doctor endpoints require a bearer token.

### `GET /api/v1/doctors`

| Query | Notes |
|-------|-------|
| `search` | Name, specialty, clinic, qualification or area |
| `specialty` | Exact, case-insensitive specialty |
| `postal_code` | Pincode filter |
| `latitude`, `longitude` | Must be supplied together |
| `sort` | `distance` (default), `fee`, `experience`, `name` |
| `limit` | 1–100, default 30 |

When coordinates are supplied, each result includes `distance_km` and
`estimated_travel_minutes`, and results default to nearest first.

```json
{
  "query": "",
  "latitude": 23.2156,
  "longitude": 77.4264,
  "sort": "distance",
  "doctors": [
    {
      "id": 2,
      "name": "Dr. Ishita Rao",
      "specialty": "Cardiologist",
      "sub_specialty": "Preventive Cardiology",
      "qualifications": "MBBS, DM (Cardiology)",
      "clinic_name": "Simulated City Heart Centre",
      "address": "Demo Suite 4, Simulated Health Street, Arera Colony",
      "landmark": "Near the simulated community hall",
      "city": "Bhopal",
      "pincode": "462016",
      "phone": "+91-90000-02002",
      "latitude": 23.2156,
      "longitude": 77.4264,
      "experience_years": 12,
      "consultation_fee": 600.0,
      "languages": ["English", "Hindi", "Marathi"],
      "availability": "Mon-Fri, 09:00-17:00",
      "is_active": true,
      "is_simulated": true,
      "distance_km": 0.0,
      "estimated_travel_minutes": 2
    }
  ],
  "count": 1,
  "specialties": ["Cardiologist", "Dermatologist", "..."],
  "simulated": true,
  "simulated_data_disclaimer": "All doctors, clinics, phone numbers, consultation fees and availability windows shown here are simulated demonstration data..."
}
```

Supplying only one of `latitude`/`longitude` returns `422`. An invalid `sort`
value also returns `422`.

### `GET /api/v1/doctors/specialties`

Returns `{ "specialties": [{ "specialty": "Cardiologist", "doctor_count": 2 }, ...], "count": n, ... }`.

### `GET /api/v1/doctors/{id}`

Returns one simulated specialist without distance fields. Unknown ids return
`404`.

## Error format

```json
{ "detail": "Human-readable message" }
```

`401` missing/invalid token · `404` not found or not owned · `413` too large · `415` unsupported type · `422` validation/processing failure.
