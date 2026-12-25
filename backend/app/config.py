from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings loaded from the project root .env file."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Supabase & auth secrets (loaded from .env)
    supabase_url: str = ""
    supabase_service_key: str = ""
    database_url: str = ""
    staff_key: str = ""

    # Gemini AI triage settings (loaded from .env)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_models: str = "gemini-3.8-flash,gemini-3.1-flash-lite"
    mock_ai: bool = False
    ai_confidence_threshold: float = 0.6
    ai_timeout_seconds: float = 30.0

    # Duplicate detection thresholds (demo values kept in one place)
    duplicate_radius_meters: float = 50.0
    duplicate_window_hours: int = 24

    # Feeder assignment & outage clustering thresholds (demo values kept in one place)
    feeder_match_radius_meters: float = 50.0
    cluster_min_lamps: int = 3
    cluster_window_minutes: int = 30

    # Storage & validation limits (demo values kept in one place)
    reports_bucket: str = "reports"
    max_upload_bytes: int = 5 * 1024 * 1024  # 5 MB
    allowed_image_types: tuple[str, ...] = ("image/jpeg", "image/png")
    max_description_length: int = 1000
    storage_timeout_seconds: float = 15.0
    signed_url_expires_seconds: int = 3600  # 1 hour
    db_connect_timeout_seconds: int = 10
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    @property
    def gemini_models(self) -> list[str]:
        """Ordered, deduplicated list of Gemini models (primary followed by fallbacks)."""
        raw_items = [self.gemini_model, *self.gemini_fallback_models.split(",")]
        seen: set[str] = set()
        models: list[str] = []
        for item in raw_items:
            name = item.strip()
            if name and name not in seen:
                seen.add(name)
                models.append(name)
        return models


@lru_cache
def get_settings() -> Settings:
    return Settings()
