import logging
from typing import Any

from fastapi import HTTPException, status

from app.config import Settings
from app.db.repository import DatabaseError, DatabaseRepository
from app.telemetry.models import TelemetryEventRequest, TelemetryResponse
from app.tickets.models import HazardType
from app.triage.rules import HAZARD_TO_PRIORITY

logger = logging.getLogger(__name__)

EVENT_TO_HAZARD: dict[str, HazardType] = {
    "fallen_pole": "fallen_pole",
    "pole_break": "fallen_pole",
    "snapped_wire": "snapped_wire",
    "tree_on_line": "tree_on_line",
    "leaning_pole": "leaning_pole",
    "tilt": "leaning_pole",
    "lamp_out": "lamp_out",
    "voltage_drop": "lamp_out",
}


def _build_description(payload: TelemetryEventRequest) -> str:
    if payload.description and payload.description.strip():
        return payload.description.strip()

    parts = [f"Simulated {payload.event_type} event"]
    if payload.pole_id:
        parts.append(f"at {payload.pole_id}")
    readings: list[str] = []
    if payload.voltage is not None:
        readings.append(f"voltage={payload.voltage:.1f}V")
    if payload.tilt_degrees is not None:
        readings.append(f"tilt={payload.tilt_degrees:.1f}°")
    if readings:
        parts.append(f"({', '.join(readings)})")
    return " ".join(parts)


def ingest_telemetry(
    *,
    payload: TelemetryEventRequest,
    repository: DatabaseRepository,
    settings: Settings,
) -> tuple[int, TelemetryResponse]:
    if payload.event_type == "normal":
        return (
            status.HTTP_200_OK,
            TelemetryResponse(
                accepted=True,
                ticket_created=False,
                event_type="normal",
                message="Normal telemetry received; no fault detected.",
            ),
        )

    hazard_type = EVENT_TO_HAZARD[payload.event_type]
    priority = HAZARD_TO_PRIORITY[hazard_type]
    description = _build_description(payload)

    telemetry_meta: dict[str, Any] = {
        "simulated": True,
        "source": "simulator",
        "event_type": payload.event_type,
        "pole_id": payload.pole_id,
        "voltage": payload.voltage,
        "tilt_degrees": payload.tilt_degrees,
        "timestamp": payload.timestamp.isoformat() if payload.timestamp else None,
    }

    try:
        created = repository.create_ticket_and_report(
            image_path="",
            latitude=payload.latitude,
            longitude=payload.longitude,
            description=description,
            hazard_type=hazard_type,
            status="reported",
            priority=priority,
            source="simulator",
            ai_result=telemetry_meta,
            duplicate_radius_meters=settings.duplicate_radius_meters,
            duplicate_window_hours=settings.duplicate_window_hours,
            feeder_match_radius_meters=settings.feeder_match_radius_meters,
            cluster_min_lamps=settings.cluster_min_lamps,
            cluster_window_minutes=settings.cluster_window_minutes,
        )
    except DatabaseError:
        logger.exception("Failed to persist simulated telemetry event")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save telemetry event.",
        )

    message = (
        "Simulated fault merged into existing ticket."
        if created.is_duplicate
        else "Simulated fault ticket created."
    )
    return (
        status.HTTP_201_CREATED,
        TelemetryResponse(
            accepted=True,
            ticket_created=True,
            event_type=payload.event_type,
            message=message,
            report_id=created.report_id,
            ticket_id=created.ticket_id,
            status=created.status,  # type: ignore[arg-type]
            hazard_type=created.hazard_type,  # type: ignore[arg-type]
            priority=created.priority,  # type: ignore[arg-type]
            feeder_id=created.feeder_id,
            is_duplicate=created.is_duplicate,
            report_count=created.report_count,
        ),
    )
