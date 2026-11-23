"""MediExplain AI FastAPI application."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.config import settings
from app.database import SessionLocal, init_db
from app.routes import api_router
from services import ocr_engine
from services.ai.llm_provider import get_provider

logging.basicConfig(
    level=logging.INFO if not settings.debug else logging.DEBUG,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

# Third-party libraries are extremely chatty at DEBUG level and drown out
# application logs (pdfminer dumps every PDF token).
for _noisy in ("pdfminer", "pdfplumber", "httpcore", "httpx", "urllib3", "asyncio"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_directories()
    init_db()
    if settings.medicine_autoload_seed:
        _seed_medicines()
    if settings.delivery_autoload_seed:
        _seed_delivery()
    if settings.doctor_autoload_seed:
        _seed_doctors()
    provider = get_provider()
    logging.getLogger(__name__).info(
        "MediExplain AI started | AI provider=%s | OCR=%s",
        provider.label() if provider else "template-only",
        "available" if ocr_engine.is_available() else "unavailable",
    )
    yield


def _seed_medicines() -> None:
    """Load the curated medicine reference set on first start."""
    from services.medicines.seed import ensure_seed_medicines

    db = SessionLocal()
    try:
        written = ensure_seed_medicines(db)
        if written:
            logging.getLogger(__name__).info("Seeded %s medicines", written)
    except Exception:  # noqa: BLE001 - never block startup on seed data
        logging.getLogger(__name__).exception("Could not seed medicines")
    finally:
        db.close()


def _seed_delivery() -> None:
    """Load the simulated Bhopal pharmacies and demo staff (idempotent)."""
    from services.delivery.seed import ensure_seed_delivery

    db = SessionLocal()
    try:
        result = ensure_seed_delivery(db)
        if result.total or result.skipped_inventory:
            logging.getLogger(__name__).info("Delivery seed: %s", result.summary())
    except Exception:  # noqa: BLE001 - never block startup on seed data
        logging.getLogger(__name__).exception("Could not seed delivery data")
    finally:
        db.close()


def _seed_doctors() -> None:
    """Load the simulated specialist directory (idempotent)."""
    from services.doctors.seed import ensure_seed_doctors

    db = SessionLocal()
    try:
        result = ensure_seed_doctors(db)
        if result.total:
            logging.getLogger(__name__).info("Doctor seed: %s", result.summary())
    except Exception:  # noqa: BLE001 - never block startup on seed data
        logging.getLogger(__name__).exception("Could not seed doctor data")
    finally:
        db.close()


app = FastAPI(
    title=settings.app_name,
    version=__version__,
    description=(
        "Educational medical report analysis. Not a diagnostic system and not a "
        "substitute for professional medical advice."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/", tags=["meta"])
def root() -> dict:
    return {
        "app": settings.app_name,
        "version": __version__,
        "docs": "/docs",
        "health": "/api/health",
        "disclaimer": "Informational only. Not a diagnosis and not medical advice.",
    }


@app.get("/api/health", tags=["meta"])
def health() -> dict:
    provider = get_provider()
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": __version__,
        "ai_provider": provider.label() if provider else "template",
        "ocr_available": ocr_engine.is_available(),
    }


@app.get("/health", include_in_schema=False)
def health_alias() -> dict:
    """Alias used by local process supervisors and deployment probes."""
    return health()
