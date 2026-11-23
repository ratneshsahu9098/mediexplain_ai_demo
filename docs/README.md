# Documentation Index

| Document | Contents |
|----------|----------|
| [`../README.md`](../README.md) | Project overview, features, quick start |
| [`../backend/README.md`](../backend/README.md) | Backend setup, pipeline, API reference |
| [`../frontend/README.md`](../frontend/README.md) | Frontend plan and design system |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | System layers, data flow, database schema |
| [`DELIVERY.md`](DELIVERY.md) | Quick Medicine Delivery: schema, roles, seed data, state machine, demo checkout |
| [`DOCTORS.md`](DOCTORS.md) | Simulated nearest-specialist doctor directory and distance rules |
| [`SAFETY.md`](SAFETY.md) | Medical safety, privacy and security requirements |
| [`ROADMAP.md`](ROADMAP.md) | Phases, 10-week schedule, task tracker |
| [`API.md`](API.md) | Endpoint reference with request/response examples |

## Academic deliverables (to prepare)

1. Project synopsis — abstract, objectives, scope
2. SRS — functional and non-functional requirements
3. Architecture + data-flow diagrams (DFD level 0/1/2)
4. UML — use case, activity, sequence
5. ER diagram
6. Testing report — test cases and measured accuracy
7. Project report and viva PPT
8. User manual — install and use

## Evaluation metrics to record

| Metric | Target | Measured |
|--------|--------|----------|
| Digital PDF test-name extraction | ≥ 95% | _pending_ |
| Numerical value extraction | ≥ 98% | _pending_ |
| Range classification on validated cases | 100% | _pending_ |
| OCR character error rate (scanned) | report separately | _pending_ |
| Ordinary API response | < 2 s | _pending_ |
| AI explanation generation | < 30 s | _pending_ |
| RAG retrieval recall@6 (labelled questions) | ≥ 90% | _pending_ |
| RAG citation accuracy (cited chunk supports the claim) | ≥ 95% | _pending_ |
| Cross-user retrieval leakage | 0 incidents | **0 in automated tests** |
| First RAG response after model cache warm | < 10 s | 4.4–12.5 s observed (EN/HI/Hinglish, Qwen 3 8B) |

Targets are engineering goals, not claimed results. Always report digital-PDF and scanned-OCR performance separately.
