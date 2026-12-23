import logging

from fastapi import HTTPException, status

from app.db.repository import DatabaseError, DatabaseRepository
from app.tickets.models import Priority, TicketItem, TicketStatus

logger = logging.getLogger(__name__)


def list_tickets(
    *,
    repository: DatabaseRepository,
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
        TicketItem(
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
        )
        for record in records
    ]
