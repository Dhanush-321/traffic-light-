from fastapi import APIRouter, Depends

from app.clustering.models import OutageClusterItem
from app.clustering.service import list_active_clusters
from app.config import Settings
from app.db.repository import DatabaseRepository
from app.dependencies import get_app_settings, get_repository
from app.security import require_staff_key

router = APIRouter(tags=["clusters"])


@router.get(
    "/clusters",
    response_model=list[OutageClusterItem],
    dependencies=[Depends(require_staff_key)],
)
def get_clusters(
    repository: DatabaseRepository = Depends(get_repository),
    settings: Settings = Depends(get_app_settings),
) -> list[OutageClusterItem]:
    return list_active_clusters(
        repository=repository,
        min_lamps=settings.cluster_min_lamps,
        window_minutes=settings.cluster_window_minutes,
    )
