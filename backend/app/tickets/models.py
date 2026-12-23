from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

HazardType = Literal[
    "fallen_pole",
    "snapped_wire",
    "tree_on_line",
    "leaning_pole",
    "lamp_out",
    "unknown",
]

TicketStatus = Literal[
    "needs_review",
    "reported",
    "verified",
    "assigned",
    "restored",
    "rejected",
]

Priority = Literal["P1", "P2", "P3"]


class TicketItem(BaseModel):
    id: UUID
    feeder_id: str | None
    hazard_type: HazardType
    priority: Priority | None
    status: TicketStatus
    latitude: float
    longitude: float
    created_at: datetime
    updated_at: datetime
    report_count: int
