from fastapi import APIRouter, Depends, Response, status

from app.config import Settings
from app.db.repository import DatabaseRepository
from app.dependencies import get_app_settings, get_repository
from app.security import require_staff_key
from app.telemetry.models import TelemetryEventRequest, TelemetryResponse
from app.telemetry.service import ingest_telemetry

router = APIRouter(tags=["telemetry"])


@router.post(
    "/telemetry",
    response_model=TelemetryResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_staff_key)],
)
def post_telemetry(
    payload: TelemetryEventRequest,
    response: Response,
    repository: DatabaseRepository = Depends(get_repository),
    settings: Settings = Depends(get_app_settings),
) -> TelemetryResponse:
    status_code, body = ingest_telemetry(
        payload=payload,
        repository=repository,
        settings=settings,
    )
    response.status_code = status_code
    return body
