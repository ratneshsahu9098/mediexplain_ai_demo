"""Database engine, session factory, declarative base and migrations."""

from __future__ import annotations

import logging
from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _is_sqlite(url: str) -> bool:
    return url.startswith("sqlite")


connect_args: dict = {}
if _is_sqlite(settings.database_url):
    connect_args["check_same_thread"] = False

engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def run_migrations() -> None:
    """Apply every pending Alembic migration to the configured database."""
    from alembic import command
    from alembic.config import Config

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    # ConfigParser treats '%' as interpolation; escape it for URL-encoded passwords.
    config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))
    command.upgrade(config, "head")


def init_db() -> None:
    """Prepare the schema.

    SQLite (development fallback and the test suite) is created directly from
    the models. PostgreSQL is always managed by Alembic so schema changes are
    versioned and reproducible.
    """
    from app import models  # noqa: F401  (register metadata)

    if _is_sqlite(settings.database_url):
        Base.metadata.create_all(bind=engine)
        return

    if settings.auto_migrate:
        logger.info("Applying Alembic migrations")
        run_migrations()
    else:
        logger.warning(
            "AUTO_MIGRATE is disabled; run 'alembic upgrade head' before starting the API."
        )
