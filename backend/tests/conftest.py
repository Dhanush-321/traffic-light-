import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.clustering.rules import (
    ACTIVE_EXCLUDED_STATUSES,
    choose_escalated_hazard,
    choose_escalated_priority,
    choose_merged_status,
)
from app.config import Settings
from app.db.repository import (
    ClusterCoordinateRecord,
    CreatedReportRecord,
    DatabaseError,
    OutageClusterRecord,
    TicketRecord,
)
from app.db.storage import StorageError
from app.dependencies import (
    get_app_settings,
    get_repository,
    get_storage,
    get_triage_client,
)
from app.main import create_app
from app.triage.models import TriageOutcome

TEST_STAFF_KEY = "test-staff-key-123"
VALID_JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
)


class FakeStorage:
    """In-memory replacement for SupabaseStorage used by tests."""

    def __init__(self, bucket: str = "reports") -> None:
        self.bucket = bucket
        self.files: dict[str, bytes] = {}
        self.deleted_paths: list[str] = []
        self.fail_upload = False
        self.fail_sign = False

    def upload(self, *, data: bytes, content_type: str, extension: str) -> str:
        if self.fail_upload:
            raise StorageError("Simulated upload failure")
        path = f"{self.bucket}/2026/12/{uuid4().hex}.{extension}"
        self.files[path] = data
        return path

    def delete(self, object_path: str) -> None:
        self.deleted_paths.append(object_path)
        self.files.pop(object_path, None)

    def create_signed_url(self, *, object_path: str, expires_in: int = 3600) -> str:
        if self.fail_sign:
            raise StorageError("Simulated signing failure")
        return (
            f"https://supabase.invalid/storage/v1/object/sign/"
            f"{object_path}?token=mock&expires={expires_in}"
        )


class FakeTriageClient:
    """In-memory replacement for GeminiTriageClient / MockTriageClient."""

    def __init__(self) -> None:
        self.outcome: TriageOutcome | None = TriageOutcome(
            hazard_type="unknown",
            priority=None,
            status="needs_review",
            ai_result={
                "is_valid": False,
                "hazard_type": "unknown",
                "confidence": 0.0,
                "error": "mock_default",
                "mock": False,
            },
        )
        self.raise_error = False

    def classify(
        self,
        *,
        image_bytes: bytes,  # noqa: ARG002
        content_type: str,  # noqa: ARG002
        description: str | None,  # noqa: ARG002
    ) -> TriageOutcome:
        if self.raise_error:
            raise RuntimeError("Simulated unexpected triage crash")
        assert self.outcome is not None
        return self.outcome


def _haversine_meters(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    earth_radius = 6_371_000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    )
    return 2.0 * earth_radius * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


class FakeRepository:
    """In-memory replacement for PostgresRepository used by tests."""

    def __init__(self) -> None:
        self.feeders: dict[str, dict] = {}
        self.poles: list[dict] = []
        self.tickets: list[dict] = []
        self.reports: list[dict] = []
        self.clusters: list[dict] = []
        self.cluster_tickets: set[tuple[UUID, UUID]] = set()
        self.fail_health = False
        self.fail_create = False
        self.fail_list = False
        self.fail_update = False
        self.fail_clusters = False

    def check_health(self) -> None:
        if self.fail_health:
            raise DatabaseError("Simulated database outage: secret-dsn-should-not-leak")

    def _find_nearest_feeder(
        self,
        *,
        latitude: float,
        longitude: float,
        radius_meters: float,
    ) -> str | None:
        matches: list[tuple[float, str]] = []
        for pole in self.poles:
            distance = _haversine_meters(
                pole["latitude"],
                pole["longitude"],
                latitude,
                longitude,
            )
            if distance <= radius_meters:
                matches.append((distance, pole["feeder_id"]))
        if not matches:
            return None
        matches.sort(key=lambda item: item[0])
        return matches[0][1]

    def _sync_feeder_cluster(
        self,
        *,
        feeder_id: str,
        min_lamps: int,
        window_minutes: int,
    ) -> None:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=window_minutes)
        lamp_tickets = [
            t
            for t in self.tickets
            if t["feeder_id"] == feeder_id
            and t["hazard_type"] == "lamp_out"
            and t["status"] not in ACTIVE_EXCLUDED_STATUSES
            and t["created_at"] >= cutoff
        ]
        if len(lamp_tickets) >= min_lamps:
            active_cluster = next(
                (c for c in self.clusters if c["feeder_id"] == feeder_id and c["active"]),
                None,
            )
            if active_cluster is None:
                active_cluster = {
                    "id": uuid4(),
                    "feeder_id": feeder_id,
                    "created_at": datetime.now(timezone.utc),
                    "active": True,
                }
                self.clusters.append(active_cluster)
            for t in lamp_tickets:
                self.cluster_tickets.add((active_cluster["id"], t["id"]))
        else:
            for c in self.clusters:
                if c["feeder_id"] == feeder_id and c["active"]:
                    c["active"] = False

    def create_ticket_and_report(
        self,
        *,
        image_path: str,
        latitude: float,
        longitude: float,
        description: str | None,
        hazard_type: str,
        status: str,
        priority: str | None,
        source: str,
        ai_result: dict | None = None,
        duplicate_radius_meters: float = 50.0,
        duplicate_window_hours: int = 24,
        feeder_match_radius_meters: float = 50.0,
        cluster_min_lamps: int = 3,
        cluster_window_minutes: int = 30,
    ) -> CreatedReportRecord:
        if self.fail_create:
            raise DatabaseError("Simulated insert failure")

        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(hours=duplicate_window_hours)

        candidates: list[tuple[float, float, dict]] = []
        for t in self.tickets:
            if t["status"] in ACTIVE_EXCLUDED_STATUSES:
                continue
            if t["created_at"] < cutoff:
                continue
            distance = _haversine_meters(
                t["latitude"],
                t["longitude"],
                latitude,
                longitude,
            )
            if distance <= duplicate_radius_meters:
                candidates.append((distance, -t["created_at"].timestamp(), t))

        report_id = uuid4()
        if candidates:
            candidates.sort(key=lambda item: (item[0], item[1]))
            matched = candidates[0][2]
            existing_priority = matched["priority"]
            existing_status = matched["status"]
            matched["priority"] = choose_escalated_priority(
                existing_priority,
                priority,
            )
            matched["hazard_type"] = choose_escalated_hazard(
                existing_priority=existing_priority,
                existing_hazard=matched["hazard_type"],
                incoming_priority=priority,
                incoming_hazard=hazard_type,
            )
            matched["status"] = choose_merged_status(
                existing_status=existing_status,
                incoming_status=status,
                existing_priority=existing_priority,
                incoming_priority=priority,
            )
            matched["updated_at"] = now
            ticket_id = matched["id"]
            ticket_status = matched["status"]
            ticket_hazard = matched["hazard_type"]
            ticket_priority = matched["priority"]
            ticket_feeder_id = matched["feeder_id"]
            is_duplicate = True
        else:
            ticket_id = uuid4()
            ticket_status = status
            ticket_hazard = hazard_type
            ticket_priority = priority
            ticket_feeder_id = self._find_nearest_feeder(
                latitude=latitude,
                longitude=longitude,
                radius_meters=feeder_match_radius_meters,
            )
            is_duplicate = False
            self.tickets.append(
                {
                    "id": ticket_id,
                    "feeder_id": ticket_feeder_id,
                    "hazard_type": hazard_type,
                    "priority": priority,
                    "status": status,
                    "latitude": latitude,
                    "longitude": longitude,
                    "created_at": now,
                    "updated_at": now,
                }
            )

        self.reports.append(
            {
                "id": report_id,
                "ticket_id": ticket_id,
                "image_url": image_path,
                "description": description,
                "latitude": latitude,
                "longitude": longitude,
                "ai_result": ai_result,
                "source": source,
                "created_at": now,
            }
        )
        if ticket_feeder_id is not None:
            self._sync_feeder_cluster(
                feeder_id=ticket_feeder_id,
                min_lamps=cluster_min_lamps,
                window_minutes=cluster_window_minutes,
            )
        report_count = sum(1 for r in self.reports if r["ticket_id"] == ticket_id)
        return CreatedReportRecord(
            report_id=report_id,
            ticket_id=ticket_id,
            status=ticket_status,
            hazard_type=ticket_hazard,
            priority=ticket_priority,
            image_url=image_path,
            feeder_id=ticket_feeder_id,
            is_duplicate=is_duplicate,
            report_count=report_count,
        )

    def list_tickets(
        self,
        *,
        status: str | None = None,
        priority: str | None = None,
        limit: int = 100,
    ) -> list[TicketRecord]:
        if self.fail_list:
            raise DatabaseError("Simulated query failure")

        matched = [
            t
            for t in self.tickets
            if (status is None or t["status"] == status)
            and (priority is None or t["priority"] == priority)
        ]
        matched.sort(key=lambda t: t["created_at"], reverse=True)
        result: list[TicketRecord] = []
        for t in matched[:limit]:
            ticket_reports = sorted(
                (r for r in self.reports if r["ticket_id"] == t["id"]),
                key=lambda r: r["created_at"],
                reverse=True,
            )
            latest_report = ticket_reports[0] if ticket_reports else None
            result.append(
                TicketRecord(
                    id=UUID(str(t["id"])),
                    feeder_id=t["feeder_id"],
                    hazard_type=t["hazard_type"],
                    priority=t["priority"],
                    status=t["status"],
                    latitude=t["latitude"],
                    longitude=t["longitude"],
                    created_at=t["created_at"],
                    updated_at=t["updated_at"],
                    report_count=len(ticket_reports),
                    latest_image_path=(
                        latest_report["image_url"] if latest_report else None
                    ),
                    latest_description=(
                        latest_report["description"] if latest_report else None
                    ),
                    latest_ai_result=(
                        latest_report["ai_result"] if latest_report else None
                    ),
                    latest_source=(
                        latest_report["source"] if latest_report else "citizen"
                    ),
                )
            )
        return result

    def update_ticket(
        self,
        *,
        ticket_id: UUID,
        update_status: bool,
        status: str | None,
        update_priority: bool,
        priority: str | None,
        cluster_min_lamps: int = 3,
        cluster_window_minutes: int = 30,
    ) -> TicketRecord | None:
        if self.fail_update:
            raise DatabaseError("Simulated update failure")

        for t in self.tickets:
            if UUID(str(t["id"])) == ticket_id:
                if update_status:
                    t["status"] = status
                if update_priority:
                    t["priority"] = priority
                t["updated_at"] = datetime.now(timezone.utc)
                if t["feeder_id"] is not None:
                    self._sync_feeder_cluster(
                        feeder_id=t["feeder_id"],
                        min_lamps=cluster_min_lamps,
                        window_minutes=cluster_window_minutes,
                    )
                ticket_reports = sorted(
                    (r for r in self.reports if r["ticket_id"] == t["id"]),
                    key=lambda r: r["created_at"],
                    reverse=True,
                )
                latest_report = ticket_reports[0] if ticket_reports else None
                return TicketRecord(
                    id=UUID(str(t["id"])),
                    feeder_id=t["feeder_id"],
                    hazard_type=t["hazard_type"],
                    priority=t["priority"],
                    status=t["status"],
                    latitude=t["latitude"],
                    longitude=t["longitude"],
                    created_at=t["created_at"],
                    updated_at=t["updated_at"],
                    report_count=len(ticket_reports),
                    latest_image_path=(
                        latest_report["image_url"] if latest_report else None
                    ),
                    latest_description=(
                        latest_report["description"] if latest_report else None
                    ),
                    latest_ai_result=(
                        latest_report["ai_result"] if latest_report else None
                    ),
                    latest_source=(
                        latest_report["source"] if latest_report else "citizen"
                    ),
                )
        return None

    def list_active_clusters(
        self,
        *,
        min_lamps: int = 3,
        window_minutes: int = 30,
    ) -> list[OutageClusterRecord]:
        if self.fail_clusters:
            raise DatabaseError("Simulated clusters query failure")

        cutoff = datetime.now(timezone.utc) - timedelta(minutes=window_minutes)
        grouped: dict[str, list[dict]] = {}
        for t in self.tickets:
            if (
                t["feeder_id"] is not None
                and t["feeder_id"] in self.feeders
                and t["hazard_type"] == "lamp_out"
                and t["status"] not in ACTIVE_EXCLUDED_STATUSES
                and t["created_at"] >= cutoff
            ):
                grouped.setdefault(t["feeder_id"], []).append(t)

        clusters: list[OutageClusterRecord] = []
        for feeder_id, group_tickets in grouped.items():
            if len(group_tickets) < min_lamps:
                continue
            group_tickets.sort(key=lambda t: t["created_at"])
            active_cluster = next(
                (c for c in self.clusters if c["feeder_id"] == feeder_id and c["active"]),
                None,
            )
            feeder = self.feeders[feeder_id]
            latitudes = [t["latitude"] for t in group_tickets]
            longitudes = [t["longitude"] for t in group_tickets]
            timestamps = [t["created_at"] for t in group_tickets]
            clusters.append(
                OutageClusterRecord(
                    cluster_id=active_cluster["id"] if active_cluster else None,
                    feeder_id=feeder_id,
                    feeder_name=feeder["name"],
                    section=feeder["section"],
                    priority="P2",
                    ticket_count=len(group_tickets),
                    window_start=min(timestamps),
                    window_end=max(timestamps),
                    center_latitude=sum(latitudes) / len(latitudes),
                    center_longitude=sum(longitudes) / len(longitudes),
                    ticket_ids=[UUID(str(t["id"])) for t in group_tickets],
                    coordinates=[
                        ClusterCoordinateRecord(
                            ticket_id=UUID(str(t["id"])),
                            latitude=t["latitude"],
                            longitude=t["longitude"],
                        )
                        for t in group_tickets
                    ],
                )
            )
        clusters.sort(key=lambda c: c.window_end, reverse=True)
        return clusters


@pytest.fixture
def test_settings() -> Settings:
    # Construct settings without reading the real .env file.
    return Settings(
        _env_file=None,
        supabase_url="http://supabase.invalid",
        supabase_service_key="sb_secret_test_only",
        database_url="postgresql://invalid:invalid@127.0.0.1:1/invalid",
        staff_key=TEST_STAFF_KEY,
    )


@pytest.fixture
def fake_repo() -> FakeRepository:
    return FakeRepository()


@pytest.fixture
def fake_storage() -> FakeStorage:
    return FakeStorage()


@pytest.fixture
def fake_triage() -> FakeTriageClient:
    return FakeTriageClient()


@pytest.fixture
def client(
    test_settings: Settings,
    fake_repo: FakeRepository,
    fake_storage: FakeStorage,
    fake_triage: FakeTriageClient,
) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_app_settings] = lambda: test_settings
    app.dependency_overrides[get_repository] = lambda: fake_repo
    app.dependency_overrides[get_storage] = lambda: fake_storage
    app.dependency_overrides[get_triage_client] = lambda: fake_triage
    return TestClient(app)
