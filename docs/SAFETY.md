# Safety and Privacy

## Medical safety

1. MediExplain AI is **informational and educational**, not a diagnostic system.
2. It never recommends or prescribes medicines, dosages or treatments. The medicine
   engine only explains a medicine the user names or photographs; it does not
   suggest what to take.
3. Every flagged value shows the **original laboratory reference range**.
4. An out-of-range result is explicitly distinguished from a disease diagnosis.
5. Critical-value flags use a configurable rule table and escalate to clear urgent-care guidance — never to AI reassurance.
6. The deterministic analyzer decides LOW/HIGH/NORMAL. The LLM may only explain, never re-classify or invent values.
7. If a reference range is missing, status is `UNKNOWN` — the system does not substitute a generic range.
8. If a numeric value cannot be parsed reliably, status is `NEEDS_REVIEW` instead of guessing.
9. AI explanations carry a visible "AI-generated, unverified" label.
10. Users are encouraged to consult a qualified healthcare professional.

### Critical-value thresholds

`backend/services/critical_values.py` contains **placeholder thresholds** (e.g. haemoglobin, platelets, glucose, potassium). These are engineering placeholders for demonstration and **must be reviewed and validated by a clinician** before any real-world use. Do not present them as clinically approved.

### LLM guardrails

The system prompt (`backend/services/ai/prompts.py`) enforces:

- Use only supplied report data and retrieved references.
- Never invent missing test values.
- Never diagnose or prescribe.
- State uncertainty; decline when information is insufficient.
- Cite retrieved sources when RAG is enabled.
- Answer in the user's selected language.

The service validates that no numeric value from the report is altered in the returned text where it can be checked; the canonical values shown in the UI always come from the database, not the LLM.

### Medicine intelligence guardrails

- The medicine engine **never provides dosing**. No dosage field exists in the API
  or database, and openFDA's `dosage_and_administration` section is never imported.
- `prescription_notes` explain how to *read* a prescription (e.g. "take with meals
  as prescribed"), not how much to take. A test asserts no `N mg` instruction
  appears there.
- Every response carries a disclaimer that brand-name matching from a photo can be
  wrong and must be confirmed on the packet or with a pharmacist.
- Curated seed entries are labelled **Curated summary** (`verified: false`) until
  an explicit openFDA verification succeeds; the UI never presents unverified text
  as label-confirmed.
- The CSV catalogue importer refuses rows without a source, refuses
  `verified=true` without a URL, rejects any `dosage`/`dose` column, and rejects
  narrative fields that contain a dosing instruction.
- AI medicine explanations are grounded only in the stored row; the prompt bans
  doses, frequencies and schedules, and tests assert the generated text contains
  no `take N mg` phrase.
- Report and medicine explanations cite their source and mark a curated summary
  as not label-confirmed.

### RAG guardrails (Phase 6)

- **Retrieval cannot cross users.** Report chunks carry `user_id`; every report
  search filter includes it, and the route re-loads the report with
  `id + user_id` before indexing or answering. A guessed report id from another
  account returns `404` before any embedding or vector search happens.
- **Private and shared knowledge are physically separated** into
  `medical_reports` and `verified_medicines` collections.
- **Answers are evidence-bound.** The prompt contains only retrieved chunks and
  requires a citation (`[R1]`, `[M1]`) for factual claims. If nothing is
  retrieved above the similarity threshold, the answer says so instead of using
  model memory.
- **Safety runs before retrieval.** Requests for a dose, a diagnosis, a treatment
  choice or "which medicine should I take" are refused deterministically in all
  three languages, with no sources and no model call.
- **Medicine evidence is labelled.** Each chunk records `verified`; the prompt
  must distinguish "curated summary, not label-confirmed" from a verified
  drug-label record.
- **Offline behaviour is safe.** When the provider is unavailable, the fallback
  repeats retrieved text with its citations and adds a "not a diagnosis or
  medicine advice" note; it does not generate new clinical claims.
- **No silent guessing.** Qdrant/model failures return `503` rather than an
  ungrounded answer.
- Report text is embedded locally by Sentence Transformers. Only the retrieved
  passages are sent to the configured LLM, and hosted providers remain behind
  `ALLOW_EXTERNAL_AI`.

RAG improves grounding but **does not guarantee medical accuracy**. Retrieved
chunks can be incomplete or the model can misread them; the UI therefore shows
the exact passages and page numbers beside every answer.

### Medicine delivery guardrails (Phase 7A)

- **Simulated data is labelled everywhere.** Every seeded pharmacy and inventory
  row has `is_simulated=true`, names contain "Simulated", and the listing API
  returns a `simulated_data_disclaimer`. The 60-minute target is described as a
  service goal, never a guarantee.
- **Prescription medicines need a human pharmacist.** Inventory rows carry
  `prescription_required`; a qualified pharmacy-role reviewer must approve before
  dispensing. The decision is stored in `pharmacist_reviews` with reviewer,
  notes and timestamp, separately from any AI explanation.
- **The AI does not order, prescribe or substitute.** The delivery module does
  not call the LLM. Medicine selection is based on the shared catalogue, the
  chosen brand/strength/formulation is confirmed explicitly, and image
  recognition (later) must require the same confirmation.
- **Customers cannot grant themselves pharmacy powers.** Pharmacy, rider and
  admin routes use role dependencies. A customer can never approve a
  prescription, accept an order, change stock or set a delivery status.
- **Stock changes are transactional.** `stock_quantity` and
  `reserved_quantity` are constrained, and Phase 7C confirms orders and reserves
  stock in one transaction so a final unit cannot be sold twice.
- **Every order change is auditable.** `order_status_history` records old/new
  status, actor, role and note. Delivery events are appended to
  `delivery_tracking`; nothing overwrites history.
- **Prescriptions are private.** Files live under `PRESCRIPTION_DIR`, not a
  public static path. Owner-facing schemas never expose `file_path`, and download
  links will be authenticated and short-lived.
- **No card data.** `payments` holds only a demo provider, method, amount,
  status and reference. A compliant payment provider will own real credentials.
- **Real operations need real agreements.** The prototype must stay on simulated
  pharmacies until Indian drug-sale, prescription, pharmacist, privacy and
  delivery requirements are reviewed with qualified professionals.

## Privacy and security

### Implemented (MVP)

- bcrypt password hashing.
- JWT bearer authentication.
- Per-user authorization on every report route; cross-user access returns 404.
- Upload validation: extension allow-list, file-signature check, size limit, page limit.
- Filenames replaced with server-generated UUIDs; original name stored only as metadata.
- Uploads stored outside any static web root.
- Duplicate detection per user via SHA-256 hash.
- No report contents written to application logs.
- Hosted AI is off by default (`ALLOW_EXTERNAL_AI=false`); only local Ollama may
  receive extracted text until an explicit consent flow exists.
- Report vectors are stored in a separate collection and are always queried with
  the authenticated user's id; medicine vectors are shared and contain no user
  data.
- Configurable secrets via environment variables; `.env` is git-ignored.

### Required before any real deployment

- HTTPS everywhere; HSTS.
- Encryption at rest for uploads and database.
- Database backups with retention policy.
- Rate limiting and account lockout.
- Audit logging of access/export/delete actions.
- Data-deletion and retention controls exposed in the UI.
- Malware scanning of uploads.
- Secret management (vault/KMS) instead of `.env`.
- DPDP Act review (India) and applicable medical-software regulation.
- Formal clinical review of all reference material, thresholds and escalation text.

## Data minimisation

Collect only: name, email, password hash. Do not request age/sex unless required for range contextualisation, and never store identifiers that are not needed. Sample reports used in development must be synthetic or properly de-identified.
