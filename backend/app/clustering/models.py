from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class ClusterCoordinate(BaseModel):
    ticket_id: UUID
    latitude: float
    longitude: float


class OutageClusterItem(BaseModel):
    cluster_id: UUID | None = None
    feeder_id: str
    feeder_name: str
    section: str
    priority: Literal["P2"] = "P2"
    ticket_count: int
    window_start: datetime
    window_end: datetime
    center_latitude: float
    center_longitude: float
    ticket_ids: list[UUID]
    coordinates: list[ClusterCoordinate]
