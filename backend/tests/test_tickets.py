from fastapi.testclient import TestClient

from app.config import Settings
from app.dependencies import get_app_settings, get_repository, get_storage
from app.main import create_app
from tests.conftest import (
    FakeRepository,
    FakeStorage,
    TEST_STAFF_KEY,
    VALID_JPEG_BYTES,
)


def test_get_tickets_requires_staff_key(client: TestClient) -> None:
    response = client.get("/tickets")
    assert response.status_code == 401


def test_get_tickets_rejects_wrong_staff_key(client: TestClient) -> None:
    response = client.get("/tickets", headers={"X-Staff-Key": "wrong-key"})
    assert response.status_code == 401


def test_get_tickets_returns_503_when_staff_key_unconfigured(
    fake_repo: FakeRepository,
    fake_storage: FakeStorage,
) -> None:
    unconfigured = Settings(
        _env_file=None,
        supabase_url="http://supabase.invalid",
        supabase_service_key="sb_secret_test",
        database_url="postgresql://invalid",
        staff_key="",
    )
    app = create_app()
    app.dependency_overrides[get_app_settings] = lambda: unconfigured
    app.dependency_overrides[get_repository] = lambda: fake_repo
    app.dependency_overrides[get_storage] = lambda: fake_storage
    local_client = TestClient(app)

    response = local_client.get("/tickets", headers={"X-Staff-Key": "anything"})
    assert response.status_code == 503


def test_get_tickets_lists_created_ticket_and_filters_by_status(
    client: TestClient,
) -> None:
    create_resp = client.post(
        "/reports",
        data={
            "latitude": "11.8745",
            "longitude": "75.3704",
            "description": "Streetlight out",
        },
        files={"image": ("lamp.jpg", VALID_JPEG_BYTES, "image/jpeg")},
    )
    assert create_resp.status_code == 201
    ticket_id = create_resp.json()["ticket_id"]

    list_resp = client.get("/tickets", headers={"X-Staff-Key": TEST_STAFF_KEY})
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert len(items) == 1
    assert items[0]["id"] == ticket_id
    assert items[0]["feeder_id"] is None
    assert items[0]["hazard_type"] == "unknown"
    assert items[0]["priority"] is None
    assert items[0]["status"] == "needs_review"
    assert items[0]["latitude"] == 11.8745
    assert items[0]["longitude"] == 75.3704
    assert items[0]["report_count"] == 1

    filtered_match = client.get(
        "/tickets?status=needs_review",
        headers={"X-Staff-Key": TEST_STAFF_KEY},
    )
    assert filtered_match.status_code == 200
    assert len(filtered_match.json()) == 1

    filtered_empty = client.get(
        "/tickets?status=verified",
        headers={"X-Staff-Key": TEST_STAFF_KEY},
    )
    assert filtered_empty.status_code == 200
    assert filtered_empty.json() == []
