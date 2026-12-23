from fastapi import Depends

from app.config import Settings, get_settings
from app.db.repository import DatabaseRepository, PostgresRepository
from app.db.storage import ImageStorage, SupabaseStorage


def get_app_settings() -> Settings:
    return get_settings()


def get_repository(
    settings: Settings = Depends(get_app_settings),
) -> DatabaseRepository:
    return PostgresRepository(
        database_url=settings.database_url,
        connect_timeout=settings.db_connect_timeout_seconds,
    )


def get_storage(
    settings: Settings = Depends(get_app_settings),
) -> ImageStorage:
    return SupabaseStorage(
        supabase_url=settings.supabase_url,
        service_key=settings.supabase_service_key,
        bucket=settings.reports_bucket,
        timeout_seconds=settings.storage_timeout_seconds,
    )
