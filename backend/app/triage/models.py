from typing import Any

from pydantic import BaseModel, Field

from app.tickets.models import HazardType, Priority, TicketStatus


class AITriagePayload(BaseModel):
    is_valid: bool
    hazard_type: HazardType
    confidence: float = Field(ge=0.0, le=1.0)


class TriageOutcome(BaseModel):
    hazard_type: HazardType
    priority: Priority | None
    status: TicketStatus
    ai_result: dict[str, Any]
