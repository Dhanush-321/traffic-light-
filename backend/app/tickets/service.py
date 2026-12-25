import logging
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status

from app.db.repository import DatabaseError, DatabaseRepository, TicketRecord
from app.db.storage import ImageStorage, StorageError
from app.tickets.models import Priority, TicketItem, TicketStatus, TicketUpdateRequest

logger = logging.getLogger(__name__)


def _extract_is_valid(ai_result: dict[str, Any] | None) -> bool | None:
    """Expose AI validity without mislabelling AI errors or simulator events as spam."""
    if not isinstance(ai_result, dict):
        return None
    if ai_result.get("error") or ai_result.get("simulated"):
        return None
    value = ai_result.get("is_valid")
    return value if isinstance(value, bool) else None


def _to_ticket_item(
    record: TicketRecord,
    *,
    storage: ImageStorage,
    signed_url_expires_seconds: int,
) -> TicketItem:
    image_signed_url: str | None = None
    if record.latest_image_path:
        try:
            image_signed_url = storage.create_signed_url(
                object_path=record.latest_image_path,
                expires_in=signed_url_expires_seconds,
            )
        except StorageError:
            logger.warning(
                "Could not create signed URL for ticket %s object %s",
                record.id,
                record.latest_image_path,
            )
            image_signed_url = None

    return TicketItem(
        id=record.id,
        feeder_id=record.feeder_id,
        hazard_type=record.hazard_type,  # type: ignore[arg-type]
        priority=record.priority,  # type: ignore[arg-type]
        status=record.status,  # type: ignore[arg-type]
        latitude=record.latitude,
        longitude=record.longitude,
        created_at=record.created_at,
        updated_at=record.updated_at,
        report_count=record.report_count,
        image_signed_url=image_signed_url,
        description=record.latest_description,
        ai_result=record.latest_ai_result,
        is_valid=_extract_is_valid(record.latest_ai_result),
        source=record.latest_source,  # type: ignore[arg-type]
    )


def list_tickets(
    *,
    repository: DatabaseRepository,
    storage: ImageStorage,
    signed_url_expires_seconds: int,
    ticket_status: TicketStatus | None = None,
    priority: Priority | None = None,
    limit: int = 100,
) -> list[TicketItem]:
    try:
        records = repository.list_tickets(
            status=ticket_status,
            priority=priority,
            limit=limit,
        )
    except DatabaseError:
        logger.exception("Failed to list tickets")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not load tickets.",
        )

    return [
        _to_ticket_item(
            record,
            storage=storage,
            signed_url_expires_seconds=signed_url_expires_seconds,
        )
        for record in records
    ]


def update_ticket(
    *,
    repository: DatabaseRepository,
    storage: ImageStorage,
    signed_url_expires_seconds: int,
    ticket_id: UUID,
    payload: TicketUpdateRequest,
    cluster_min_lamps: int = 3,
    cluster_window_minutes: int = 30,
) -> TicketItem:
    update_status = "status" in payload.model_fields_set
    update_priority = "priority" in payload.model_fields_set

    try:
        record = repository.update_ticket(
            ticket_id=ticket_id,
            update_status=update_status,
            status=payload.status,
            update_priority=update_priority,
            priority=payload.priority,
            cluster_min_lamps=cluster_min_lamps,
            cluster_window_minutes=cluster_window_minutes,
        )
    except DatabaseError:
        logger.exception("Failed to update ticket %s", ticket_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not update ticket.",
        )

    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        )

    return _to_ticket_item(
        record,
        storage=storage,
        signed_url_expires_seconds=signed_url_expires_seconds,
    )
