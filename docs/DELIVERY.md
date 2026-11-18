# Quick Medicine Delivery

An integrated MediExplain AI module for a **simulated** Bhopal medicine-delivery
prototype. It shares authentication and the medicine catalogue with report
analysis, but its tables, services and dashboards are kept separate so the AI /
RAG code is never mixed with ordering logic.

> **Simulated data warning.** Every pharmacy, address, stock level, price and
> delivery estimate in this module is invented demonstration data. The seed
> records are explicitly named "Simulated ..." and carry `is_simulated=true`.
> They must never be presented as real businesses or live availability. The
> 60-minute target is a **service goal, not a guarantee**.

## Phase status

| Phase | Scope | Status |
|-------|-------|--------|
| 7A | Models, migration, roles, simulated seed data, pharmacy listing | ✅ Complete |
| 7B | Medicine catalogue search, inventory and availability | ⏳ Next |
| 7C | Cart, addresses, prescription upload, checkout, order creation | ⏳ Planned |
| 7D | Pharmacy dashboard, accept/reject and pharmacist review | ⏳ Planned |
| 7E | Rider dashboard, assignment and delivery tracking | ⏳ Planned |
| 7F | Notifications, analytics and end-to-end tests | ⏳ Planned |

## Phase 7A tables

| Table | Purpose |
|-------|---------|
| `delivery_addresses` | Saved customer addresses (Bhopal prototype coordinates) |
| `pharmacies` | Participating pharmacies, marked `is_simulated` |
| `pharmacy_inventory` | Sellable SKU at one pharmacy (brand, strength, formulation), stock, reserved stock and price |
| `prescriptions` | Private prescription upload metadata and review status |
| `orders` | Order header, status, totals, chosen pharmacy and prescription |
| `order_items` | Medicine snapshots, quantity and unit price |
| `pharmacist_reviews` | Auditable pharmacist approve/reject decisions |
| `delivery_assignments` | Prototype rider assignment and pickup/delivery timestamps |
| `delivery_tracking` | Customer-visible status/location events |
| `payments` | Demo payment records; **no card credentials are stored** |
| `order_status_history` | Every status change with actor, role and note |

`users` gains three delivery fields:

- `role` — `customer` (default), `pharmacy`, `rider` or `admin`.
- `phone` — contact number for delivery flows.
- `pharmacy_id` — links a pharmacy staff account to exactly one pharmacy.

`pharmacy_inventory.medicine_id` references the existing shared `medicines`
catalogue row. The inventory row adds the pharmacy-specific brand, strength,
formulation, price and prescription policy; the catalogue is not duplicated.

### Stock reservation fields

`stock_quantity` is the physical count and `reserved_quantity` is stock already
promised to orders. Available stock is the difference. Check constraints reject
negative values and `reserved_quantity > stock_quantity`. Phase 7C must reserve
stock inside the same database transaction that confirms an order, so two
customers cannot buy the same final unit.

## Order state machine

Statuses are portable strings in both SQLite (tests) and PostgreSQL (runtime).
Only `app/modules/delivery/status_machine.py` may change an order status, and
every change writes an `order_status_history` row.

```
PENDING -> PRESCRIPTION_REVIEW -> PHARMACY_ACCEPTED -> PREPARING
        -> READY_FOR_PICKUP -> PICKED_UP -> OUT_FOR_DELIVERY -> DELIVERED
```

| Transition | Allowed roles |
|------------|---------------|
| `PENDING → PRESCRIPTION_REVIEW` | customer, pharmacy, admin |
| `PENDING → PHARMACY_ACCEPTED` | pharmacy, admin |
| `PENDING / PRESCRIPTION_REVIEW / PHARMACY_ACCEPTED → CANCELLED` | customer, admin |
| `PRESCRIPTION_REVIEW → PHARMACY_ACCEPTED` | pharmacy, admin |
| `PHARMACY_ACCEPTED → PREPARING` | pharmacy, admin |
| `PREPARING → READY_FOR_PICKUP` | pharmacy, admin |
| `READY_FOR_PICKUP → PICKED_UP` | rider, admin |
| `PICKED_UP → OUT_FOR_DELIVERY` | rider, admin |
| `OUT_FOR_DELIVERY → DELIVERED` | rider, admin |
| `REJECTED / CANCELLED / DELIVERED → REFUND_PENDING` | admin |

`REJECTED`, `CANCELLED`, `DELIVERED` and `REFUND_PENDING` are terminal in the
prototype. A customer can never approve their own prescription, accept an order,
change stock or set a delivery status.

## Roles and demo accounts

Demo accounts are created by the seed loader only when
`DELIVERY_SEED_DEMO_ACCOUNTS=true`. They are for **local demonstration only**;
disable them and use a real identity flow before any deployment.

| Role | Email | Password | Linked pharmacy |
|------|-------|----------|-----------------|
| pharmacy | `pharmacy.mp.nagar@demo.mediexplain.app` | `DemoPharmacy123` | `sim-mp-nagar` |
| pharmacy | `pharmacy.arera@demo.mediexplain.app` | `DemoPharmacy123` | `sim-arera-colony` |
| pharmacy | `pharmacy.kolar@demo.mediexplain.app` | `DemoPharmacy123` | `sim-kolar-road` |
| rider | `rider.demo@demo.mediexplain.app` | `DemoRider123` | — |
| rider | `rider.two@demo.mediexplain.app` | `DemoRider123` | — |
| admin | `admin.demo@demo.mediexplain.app` | `DemoAdmin123` | — |

Passwords are hashed with bcrypt when the account is created. Re-running the
seed never resets an existing password.

## Endpoints in Phase 7A

| Method | Endpoint | Access |
|--------|----------|--------|
| `GET` | `/api/v1/delivery/pharmacies` | Any authenticated account |
| `GET` | `/api/v1/delivery/pharmacies/{id}` | Any authenticated account |
| `GET` | `/api/v1/pharmacy/profile` | Linked `pharmacy` account only |

`GET /api/v1/delivery/pharmacies` hides inactive pharmacies by default; pass
`?active_only=false` for the admin-style view. The response always includes
`simulated: true` and a `simulated_data_disclaimer`.

`GET /api/v1/pharmacy/profile` is the small role gate introduced in 7A. Phase 7D
will reuse its dependency for the pharmacy order queue.

## Simulated seed data

`backend/data/delivery/seed.json` contains:

- 4 pharmacies (3 active, 1 inactive) in MP Nagar, Arera Colony, Kolar Road and a
  closed demo unit, all named "Simulated Pharmacy ...".
- 35 inventory rows across the existing catalogue medicines, including an
  out-of-stock item, low-stock items, OTC and prescription-required SKUs.
- The demo staff accounts listed above.

The loader is idempotent: pharmacies match by `code`, inventory by
`(pharmacy_id, sku)`, staff by email. It is invoked automatically on API startup
when `DELIVERY_AUTOLOAD_SEED=true` and can be run manually:

```powershell
backend\.venv\Scripts\python.exe scripts\seed_delivery.py
backend\.venv\Scripts\python.exe scripts\seed_delivery.py --replace
```

`--replace` refreshes pharmacy/inventory content but never resets a password.

## Configuration

| Variable | Default | Meaning |
|----------|---------|---------|
| `PRESCRIPTION_DIR` | `../data/prescriptions` | Private prescription storage (never public) |
| `DELIVERY_AUTOLOAD_SEED` | `true` | Load the simulated pharmacies on startup |
| `DELIVERY_SEED_DEMO_ACCOUNTS` | `true` | Create the published demo staff accounts |
| `DELIVERY_TARGET_MINUTES` | `60` | Service goal shown in the UI, not a guarantee |
| `DELIVERY_MAX_RADIUS_KM` | `5.0` | Prototype matching radius |
| `DELIVERY_DEFAULT_PREP_MINUTES` | `15` | Fallback preparation estimate |
| `DELIVERY_DEFAULT_DELIVERY_FEE` | `25.0` | Demo delivery fee |

## Safety and compliance guardrails

- Prescription-only SKUs carry `prescription_required=true`. A prescription must
  be reviewed by a pharmacy-role account before dispensing; the review is stored
  in `pharmacist_reviews` with the reviewer, decision, notes and timestamp.
- The AI is not used to diagnose, prescribe, substitute medicines or invent
  dosage instructions. The delivery module does not call the LLM at all in 7A.
- Image recognition (later) must require confirmation of the exact product and
  strength before adding to a cart.
- Prescriptions are stored under `PRESCRIPTION_DIR` with authenticated access and
  short-lived links; `file_path` is never returned by the owner-facing schema.
- Order and prescription decisions are auditable. `order_status_history` records
  the actor and role for every change.
- `payments` stores only a demo provider/method/reference. No card number, CVV or
  expiry is collected or stored.
- Real pharmacy names, licences, stock and operational integrations must replace
  the simulated seed only after the applicable Indian drug-sale, prescription,
  pharmacist, privacy and delivery requirements are reviewed with qualified
  professionals.
