from fastapi import APIRouter, Depends, File, Form, UploadFile, status

from app.config import Settings
from app.db.repository import DatabaseRepository
from app.db.storage import ImageStorage
from app.dependencies import (
    get_app_settings,
    get_repository,
    get_storage,
    get_triage_client,
)
from app.reports.models import ReportCreateResponse
from app.reports.service import create_report
from app.triage.client import TriageClient

router = APIRouter(tags=["reports"])


@router.post(
    "/reports",
    response_model=ReportCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def post_report(
    image: UploadFile = File(...),
    latitude: float = Form(...),
    longitude: float = Form(...),
    description: str | None = Form(default=None),
    repository: DatabaseRepository = Depends(get_repository),
    storage: ImageStorage = Depends(get_storage),
    triage_client: TriageClient = Depends(get_triage_client),
    settings: Settings = Depends(get_app_settings),
) -> ReportCreateResponse:
    return await create_report(
        image=image,
        latitude=latitude,
        longitude=longitude,
        description=description,
        repository=repository,
        storage=storage,
        triage_client=triage_client,
        settings=settings,
    )
