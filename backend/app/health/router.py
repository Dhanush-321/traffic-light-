import logging

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from app.config import Settings
from app.db.repository import DatabaseRepository
from app.dependencies import get_app_settings, get_repository
from app.health.models import HealthResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse}},
)
def health_check(
    repository: DatabaseRepository = Depends(get_repository),
    settings: Settings = Depends(get_app_settings),
) -> HealthResponse | JSONResponse:
    try:
        repository.check_health()
    except Exception:
        logger.exception("Database health check failed")
        payload = HealthResponse(
            status="error",
            database="unreachable",
            mock_ai=settings.mock_ai,
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )
    return HealthResponse(status="ok", database="ok", mock_ai=settings.mock_ai)
