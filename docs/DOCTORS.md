# Nearest Specialist Doctor Directory

A simulated specialist directory that helps a user find the **nearest** doctor for
a specialty in Bhopal. It shares authentication with the rest of MediExplain AI and
lives alongside the delivery module, but it does not diagnose, prescribe, book an
appointment or contact a real clinic.

> **Simulated data warning.** Every doctor, clinic, phone number, consultation fee
> and availability window in this directory is invented demonstration data. Rows
> carry `is_simulated=true` and every API response includes a disclaimer. Do not
> call, visit or book based on this directory. For real care, contact a verified
> hospital or clinic.

## What it does

- Search by doctor name, specialty, sub-specialty, qualification, clinic or area.
- Filter by specialty and postal code.
- Sort by nearest distance, lowest demo consultation fee, experience or name.
- Show a straight-line distance and a prototype travel-time estimate.
- Work without browser location by using eight simulated Bhopal area points.

## What it does not do

- No appointment booking or slot reservation.
- No real doctor verification, licensure or contact workflow.
- No medical advice, diagnosis or treatment recommendation.
- No road-route distance or live traffic.

## Data model

`doctors` is a standalone table created by migration `c4b8f1a2d9e3`.

| Column | Notes |
|--------|-------|
| `code` | Stable unique seed key (for example `sim-dr-cardio-mpnagar`) |
| `name`, `specialty`, `sub_specialty`, `qualifications` | Display fields |
| `clinic_name`, `address`, `landmark`, `city`, `pincode` | Simulated clinic location |
| `phone` | Simulated contact string; never a real number |
| `latitude`, `longitude` | Demo coordinates in Bhopal |
| `experience_years`, `consultation_fee` | Demo values |
| `languages` | JSON list such as `["English", "Hindi"]` |
| `availability` | Free-text demo window such as `Mon-Sat, 10:00-18:00` |
| `is_active` | Inactive rows are hidden from the directory |
| `is_simulated` | Always true for the seed set |

## Seed data

`backend/data/doctors/seed.json` contains 14 simulated specialists across 12
specialties:

| Specialty | Doctors |
|-----------|---------|
| Cardiologist | 2 |
| Paediatrician | 2 |
| Dermatologist, Orthopaedic Surgeon, Gynaecologist, Neurologist, ENT Specialist, Ophthalmologist, General Physician, Endocrinologist, Gastroenterologist, Psychiatrist | 1 each |

The loader is idempotent: doctors match by `code`. It runs automatically on API
startup when `DOCTOR_AUTOLOAD_SEED=true`, and can be run manually:

```powershell
backend\.venv\Scripts\python.exe scripts\seed_doctors.py
backend\.venv\Scripts\python.exe scripts\seed_doctors.py --replace
```

`--replace` refreshes existing rows from the seed file; it never duplicates them.

## Endpoints

All endpoints require `Authorization: Bearer <token>`.

| Method | Endpoint | Purpose |
|--------|----------|---------|
| `GET` | `/api/v1/doctors` | List active simulated specialists |
| `GET` | `/api/v1/doctors/specialties` | Specialties with doctor counts |
| `GET` | `/api/v1/doctors/{id}` | One simulated specialist |

### `GET /api/v1/doctors`

| Query parameter | Notes |
|-----------------|-------|
| `search` | Name, specialty, clinic, qualification or area |
| `specialty` | Case-insensitive exact specialty match |
| `postal_code` | Six-to-ten digit pincode filter |
| `latitude`, `longitude` | Must be supplied together |
| `sort` | `distance` (default), `fee`, `experience`, `name` |
| `limit` | 1–100, default 30 |

When coordinates are supplied, each doctor includes `distance_km` and
`estimated_travel_minutes`, and the default sort is nearest first. Without
coordinates, distance fields are `null` and results are grouped by specialty.

The response also includes `specialties` (the full active list), `simulated: true`
and `simulated_data_disclaimer`.

## Distance and travel estimate

- Distance uses the Haversine great-circle formula from
  `app/utils/geo.py`, rounded to two decimals.
- Travel time is `max(round(distance_km × 3), 2)` minutes.
- Both are prototype approximations, not road routes or live traffic.

## UI

`frontend/src/pages/Doctors.jsx` provides:

- a shared location bar with browser geolocation and an eight-area Bhopal fallback;
- search, specialty and sort controls;
- doctor cards with clinic address, distance, travel estimate, demo fee,
  experience, languages and availability;
- a persistent simulated-data warning and a non-clickable phone display to avoid
  accidental real-world calls.
