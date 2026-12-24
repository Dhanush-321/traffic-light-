from uuid import UUID

from pydantic import BaseModel

from app.tickets.models import HazardType, Priority, TicketStatus


class ReportCreateResponse(BaseModel):
    report_id: UUID
    ticket_id: UUID
    status: TicketStatus
    hazard_type: HazardType
    priority: Priority | None
    feeder_id: str | None = None
    is_duplicate: bool = False
    report_count: int = 1
