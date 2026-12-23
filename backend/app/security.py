import secrets

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader

from app.config import Settings
from app.dependencies import get_app_settings

staff_key_header = APIKeyHeader(name="X-Staff-Key", auto_error=False)


def require_staff_key(
    x_staff_key: str | None = Security(staff_key_header),
    settings: Settings = Depends(get_app_settings),
) -> None:
    """Protect staff endpoints using the X-Staff-Key header."""
    if not settings.staff_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Staff authentication is not configured.",
        )
    if not x_staff_key or not secrets.compare_digest(x_staff_key, settings.staff_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing staff key.",
        )
