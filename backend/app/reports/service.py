import logging
import math

from fastapi import HTTPException, UploadFile, status

from app.config import Settings
from app.db.repository import DatabaseError, DatabaseRepository
from app.db.storage import ImageStorage, StorageError
from app.reports.models import ReportCreateResponse
from app.triage.client import TriageClient
from app.triage.rules import decide_triage_outcome

logger = logging.getLogger(__name__)

JPEG_SIGNATURE = b"\xff\xd8\xff"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
READ_CHUNK_SIZE = 64 * 1024


def _validate_coordinates(latitude: float, longitude: float) -> None:
    if not (math.isfinite(latitude) and -90.0 <= latitude <= 90.0):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Latitude must be between -90 and 90.",
        )
    if not (math.isfinite(longitude) and -180.0 <= longitude <= 180.0):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Longitude must be between -180 and 180.",
        )


def _validate_description(description: str | None, max_length: int) -> str | None:
    if description is None:
        return None
    cleaned = description.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_length:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Description must be at most {max_length} characters.",
        )
    return cleaned


def _detect_image_extension(content_type: str, data: bytes) -> str | None:
    if content_type == "image/jpeg" and data.startswith(JPEG_SIGNATURE):
        return "jpg"
    if content_type == "image/png" and data.startswith(PNG_SIGNATURE):
        return "png"
    return None


async def _read_and_validate_image(
    image: UploadFile,
    settings: Settings,
) -> tuple[bytes, str, str]:
    content_type = (image.content_type or "").split(";")[0].strip().lower()
    if content_type not in settings.allowed_image_types:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only JPEG and PNG images are accepted.",
        )

    chunks: list[bytes] = []
    total_bytes = 0
    while True:
        chunk = await image.read(READ_CHUNK_SIZE)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > settings.max_upload_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Image exceeds the 5 MB size limit.",
            )
        chunks.append(chunk)

    data = b"".join(chunks)
    extension = _detect_image_extension(content_type, data)
    if extension is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="File content does not match a valid JPEG or PNG image.",
        )
    return data, content_type, extension


async def create_report(
    *,
    image: UploadFile,
    latitude: float,
    longitude: float,
    description: str | None,
    repository: DatabaseRepository,
    storage: ImageStorage,
    triage_client: TriageClient,
    settings: Settings,
) -> ReportCreateResponse:
    _validate_coordinates(latitude, longitude)
    cleaned_description = _validate_description(
        description,
        settings.max_description_length,
    )
    data, content_type, extension = await _read_and_validate_image(image, settings)

    try:
        image_path = storage.upload(
            data=data,
            content_type=content_type,
            extension=extension,
        )
    except StorageError:
        logger.exception("Image upload to Supabase Storage failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not store uploaded image.",
        )

    try:
        triage_outcome = triage_client.classify(
            image_bytes=data,
            content_type=content_type,
            description=cleaned_description,
        )
    except Exception:
        logger.exception("Unexpected AI triage failure; falling back to needs_review")
        triage_outcome = decide_triage_outcome(
            None,
            confidence_threshold=settings.ai_confidence_threshold,
            error_reason="triage_unexpected_error",
            is_mock=settings.mock_ai,
        )

    try:
        created = repository.create_ticket_and_report(
            image_path=image_path,
            latitude=latitude,
            longitude=longitude,
            description=cleaned_description,
            hazard_type=triage_outcome.hazard_type,
            status=triage_outcome.status,
            priority=triage_outcome.priority,
            source="citizen",
            ai_result=triage_outcome.ai_result,
            duplicate_radius_meters=settings.duplicate_radius_meters,
            duplicate_window_hours=settings.duplicate_window_hours,
            feeder_match_radius_meters=settings.feeder_match_radius_meters,
            cluster_min_lamps=settings.cluster_min_lamps,
            cluster_window_minutes=settings.cluster_window_minutes,
        )
    except DatabaseError:
        logger.exception("Database insert failed after image upload; cleaning up object")
        try:
            storage.delete(image_path)
        except Exception:
            logger.exception("Failed to delete orphaned image %s", image_path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save report.",
        )

    return ReportCreateResponse(
        report_id=created.report_id,
        ticket_id=created.ticket_id,
        status=created.status,  # type: ignore[arg-type]
        hazard_type=created.hazard_type,  # type: ignore[arg-type]
        priority=created.priority,  # type: ignore[arg-type]
        feeder_id=created.feeder_id,
        is_duplicate=created.is_duplicate,
        report_count=created.report_count,
    )
