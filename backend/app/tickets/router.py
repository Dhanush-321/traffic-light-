from fastapi import APIRouter, Depends, Query

from app.db.repository import DatabaseRepository
from app.dependencies import get_repository
from app.security import require_staff_key
from app.tickets.models import Priority, TicketItem, TicketStatus
from app.tickets.service import list_tickets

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
) -> list[TicketItem]:
    return list_tickets(
        repository=repository,
        ticket_status=status,
        priority=priority,
        limit=limit,
    )
