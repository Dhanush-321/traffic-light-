import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings
from app.db.repository import CreatedReportRecord, DatabaseError, TicketRecord
from app.db.storage import StorageError
from app.dependencies import get_app_settings, get_repository, get_storage
from app.main import create_app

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

    def upload(self, *, data: bytes, content_type: str, extension: str) -> str:
        if self.fail_upload:
            raise StorageError("Simulated upload failure")
        path = f"{self.bucket}/2026/12/{uuid4().hex}.{extension}"
        self.files[path] = data
        return path

    def delete(self, object_path: str) -> None:
        self.deleted_paths.append(object_path)
        self.files.pop(object_path, None)


class FakeRepository:
    """In-memory replacement for PostgresRepository used by tests."""

    def __init__(self) -> None:
        self.tickets: list[dict] = []
        self.reports: list[dict] = []
        self.fail_health = False
        self.fail_create = False
        self.fail_list = False

    def check_health(self) -> None:
        if self.fail_health:
            raise DatabaseError("Simulated database outage: secret-dsn-should-not-leak")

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
    ) -> CreatedReportRecord:
        if self.fail_create:
            raise DatabaseError("Simulated insert failure")

        now = datetime.now(timezone.utc)
        ticket_id = uuid4()
        report_id = uuid4()

        self.tickets.append(
            {
                "id": ticket_id,
                "feeder_id": None,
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
                "ai_result": None,
                "source": source,
                "created_at": now,
            }
        )
        return CreatedReportRecord(
            report_id=report_id,
            ticket_id=ticket_id,
            status=status,
            hazard_type=hazard_type,
            priority=priority,
            image_url=image_path,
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
            report_count = sum(1 for r in self.reports if r["ticket_id"] == t["id"])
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
                    report_count=report_count,
                )
            )
        return result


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
def client(
    test_settings: Settings,
    fake_repo: FakeRepository,
    fake_storage: FakeStorage,
) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_app_settings] = lambda: test_settings
    app.dependency_overrides[get_repository] = lambda: fake_repo
    app.dependency_overrides[get_storage] = lambda: fake_storage
    return TestClient(app)
