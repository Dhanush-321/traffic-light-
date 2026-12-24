import logging

from fastapi import HTTPException, status

from app.clustering.models import ClusterCoordinate, OutageClusterItem
from app.db.repository import DatabaseError, DatabaseRepository

logger = logging.getLogger(__name__)


def list_active_clusters(
    *,
    repository: DatabaseRepository,
    min_lamps: int = 3,
    window_minutes: int = 30,
) -> list[OutageClusterItem]:
    try:
        records = repository.list_active_clusters(
            min_lamps=min_lamps,
            window_minutes=window_minutes,
        )
    except DatabaseError:
        logger.exception("Failed to list active outage clusters")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not load outage clusters.",
        )

    return [
        OutageClusterItem(
            cluster_id=record.cluster_id,
            feeder_id=record.feeder_id,
            feeder_name=record.feeder_name,
            section=record.section,
            priority="P2",
            ticket_count=record.ticket_count,
            window_start=record.window_start,
            window_end=record.window_end,
            center_latitude=record.center_latitude,
            center_longitude=record.center_longitude,
            ticket_ids=record.ticket_ids,
            coordinates=[
                ClusterCoordinate(
                    ticket_id=coord.ticket_id,
                    latitude=coord.latitude,
                    longitude=coord.longitude,
                )
                for coord in record.coordinates
            ],
        )
        for record in records
    ]
