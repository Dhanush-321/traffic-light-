import math
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.tickets.models import HazardType, Priority, TicketStatus

TelemetryEventType = Literal[
    "normal",
    "fallen_pole",
    "pole_break",
    "snapped_wire",
    "tree_on_line",
    "leaning_pole",
    "tilt",
    "lamp_out",
    "voltage_drop",
]


class TelemetryEventRequest(BaseModel):
    event_type: TelemetryEventType
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    pole_id: str | None = Field(default=None, max_length=64)
    feeder_id: str | None = Field(default=None, max_length=64)
    voltage: float | None = Field(default=None, ge=0.0)
    tilt_degrees: float | None = Field(default=None, ge=0.0, le=90.0)
    timestamp: datetime | None = None
    description: str | None = Field(default=None, max_length=1000)

    @field_validator("latitude", "longitude")
    @classmethod
    def check_finite(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("Coordinate must be a finite number.")
        return value


class TelemetryResponse(BaseModel):
    accepted: bool = True
    ticket_created: bool
    source: Literal["simulator"] = "simulator"
    event_type: TelemetryEventType
    message: str
    report_id: UUID | None = None
    ticket_id: UUID | None = None
    status: TicketStatus | None = None
    hazard_type: HazardType | None = None
    priority: Priority | None = None
    feeder_id: str | None = None
    is_duplicate: bool = False
    report_count: int = 0
