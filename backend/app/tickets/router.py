from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.config import Settings
from app.db.repository import DatabaseRepository
from app.db.storage import ImageStorage
from app.dependencies import get_app_settings, get_repository, get_storage
from app.security import require_staff_key
from app.tickets.models import Priority, TicketItem, TicketStatus, TicketUpdateRequest
from app.tickets.service import list_tickets, update_ticket

router = APIRouter(tags=["tickets"])


@router.get(
    "/tickets",
    response_model=list[TicketItem],
    dependencies=[Depends(require_staff_key)],
)
def get_tickets(
    status: TicketStatus | None = Query(default=None),
    priority: Priority | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    repository: DatabaseRepository = Depends(get_repository),
    storage: ImageStorage = Depends(get_storage),
    settings: Settings = Depends(get_app_settings),
) -> list[TicketItem]:
    return list_tickets(
        repository=repository,
        storage=storage,
        signed_url_expires_seconds=settings.signed_url_expires_seconds,
        ticket_status=status,
        priority=priority,
        limit=limit,
    )


@router.patch(
    "/tickets/{ticket_id}",
    response_model=TicketItem,
    dependencies=[Depends(require_staff_key)],
)
def patch_ticket(
    ticket_id: UUID,
    payload: TicketUpdateRequest,
    repository: DatabaseRepository = Depends(get_repository),
    storage: ImageStorage = Depends(get_storage),
    settings: Settings = Depends(get_app_settings),
) -> TicketItem:
    return update_ticket(
        repository=repository,
        storage=storage,
        signed_url_expires_seconds=settings.signed_url_expires_seconds,
        ticket_id=ticket_id,
        payload=payload,
        cluster_min_lamps=settings.cluster_min_lamps,
        cluster_window_minutes=settings.cluster_window_minutes,
    )
