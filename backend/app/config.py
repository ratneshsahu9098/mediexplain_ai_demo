"""Application configuration loaded from environment variables / .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "MediExplain AI"
    environment: str = "development"
    debug: bool = True

    secret_key: str = "dev-only-secret-change-me"
    access_token_expire_minutes: int = 1440

    # PostgreSQL is the project database. For a quick SQLite fallback use:
    #   DATABASE_URL=sqlite:///./mediexplain.db
    database_url: str = (
        "postgresql+psycopg://mediexplain:mediexplain@localhost:5432/mediexplain"
    )
    # Apply Alembic migrations automatically on startup (non-SQLite only).
    auto_migrate: bool = True

    upload_dir: str = "../data/uploads"
    processed_dir: str = "../data/processed"
    prescription_dir: str = "../data/prescriptions"
    max_upload_mb: int = 15
    max_pdf_pages: int = 25
    allowed_extensions: str = ".pdf,.jpg,.jpeg,.png"

    tesseract_cmd: str = ""
    ocr_dpi: int = 300

    ai_provider: str = "ollama"  # ollama | openrouter | cloud | none
    ai_timeout_seconds: int = 120
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:8b"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_api_key: str = ""
    openrouter_model: str = "openrouter/auto"
    openrouter_site_url: str = ""
    cloud_llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    cloud_llm_api_key: str = ""
    cloud_llm_model: str = "gemini-2.0-flash"

    # Qdrant vector database for retrieval-augmented answers (Phase 6).
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""
    rag_enabled: bool = True
    rag_embedding_model: str = (
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    )
    rag_embedding_device: str = "cpu"
    rag_reports_collection: str = "medical_reports"
    rag_medicines_collection: str = "verified_medicines"
    rag_top_k: int = 6
    rag_min_score: float = 0.12
    rag_index_batch_size: int = 32

    # --- Medicine intelligence engine (Phase 4) ---
    medicine_autoload_seed: bool = True
    medicine_lookup_timeout_seconds: int = 6
    openfda_api_key: str = ""
    openfda_base_url: str = "https://api.fda.gov/drug/label.json"
    rxnorm_base_url: str = "https://rxnav.nlm.nih.gov/REST/drugs.json"

    # --- Quick Medicine Delivery (Phase 7) ---
    # Load the simulated Bhopal pharmacy set and demo staff accounts on startup.
    delivery_autoload_seed: bool = True
    # Demo staff accounts have published passwords; disable in any real deployment.
    delivery_seed_demo_accounts: bool = True
    delivery_target_minutes: int = 60
    delivery_max_radius_km: float = 5.0
    delivery_default_prep_minutes: int = 15
    delivery_default_delivery_fee: float = 25.0

    # --- Specialist doctor directory ---
    # Load the simulated Bhopal specialist directory on startup.
    doctor_autoload_seed: bool = True

    # Sending report or medicine text to a hosted model leaves the machine, so it
    # stays off until the operator opts in. Local Ollama is always allowed.
    allow_external_ai: bool = False

    frontend_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def allowed_extension_set(self) -> set[str]:
        return {
            ext.strip().lower()
            for ext in self.allowed_extensions.split(",")
            if ext.strip()
        }

    @property
    def upload_path(self) -> Path:
        return self._resolve(self.upload_dir)

    @property
    def processed_path(self) -> Path:
        return self._resolve(self.processed_dir)

    @property
    def prescription_path(self) -> Path:
        return self._resolve(self.prescription_dir)

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.frontend_origins.split(",") if o.strip()]

    @staticmethod
    def _resolve(value: str) -> Path:
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = (BACKEND_DIR / path).resolve()
        return path

    def ensure_directories(self) -> None:
        self.upload_path.mkdir(parents=True, exist_ok=True)
        self.processed_path.mkdir(parents=True, exist_ok=True)
        self.prescription_path.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
