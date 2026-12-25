from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, model_validator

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

ReportSource = Literal["citizen", "simulator"]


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
    image_signed_url: str | None = None
    description: str | None = None
    ai_result: dict[str, Any] | None = None
    is_valid: bool | None = None
    source: ReportSource = "citizen"


class TicketUpdateRequest(BaseModel):
    status: TicketStatus | None = None
    priority: Priority | None = None

    @model_validator(mode="after")
    def validate_fields(self) -> "TicketUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update: status or priority.")
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("status cannot be null.")
        return self
