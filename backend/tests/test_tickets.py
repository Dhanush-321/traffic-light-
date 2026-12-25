from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.dependencies import (
    get_app_settings,
    get_repository,
    get_storage,
    get_triage_client,
)
from app.main import create_app
from app.triage.models import TriageOutcome
from tests.conftest import (
    FakeRepository,
    FakeStorage,
    FakeTriageClient,
    TEST_STAFF_KEY,
    VALID_JPEG_BYTES,
)


def _create_sample_ticket(client: TestClient) -> str:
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
    return create_resp.json()["ticket_id"]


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
    ticket_id = _create_sample_ticket(client)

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
    assert items[0]["description"] == "Streetlight out"
    assert items[0]["image_signed_url"].startswith(
        "https://supabase.invalid/storage/v1/object/sign/reports/"
    )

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


def test_patch_ticket_requires_staff_key(client: TestClient) -> None:
    ticket_id = _create_sample_ticket(client)
    response = client.patch(f"/tickets/{ticket_id}", json={"status": "verified"})
    assert response.status_code == 401


def test_patch_ticket_rejects_wrong_staff_key(client: TestClient) -> None:
    ticket_id = _create_sample_ticket(client)
    response = client.patch(
        f"/tickets/{ticket_id}",
        headers={"X-Staff-Key": "wrong-key"},
        json={"status": "verified"},
    )
    assert response.status_code == 401


def test_patch_ticket_returns_404_when_not_found(client: TestClient) -> None:
    missing_id = uuid4()
    response = client.patch(
        f"/tickets/{missing_id}",
        headers={"X-Staff-Key": TEST_STAFF_KEY},
        json={"status": "verified"},
    )
    assert response.status_code == 404


def test_patch_ticket_updates_status_only_and_keeps_priority(client: TestClient) -> None:
    ticket_id = _create_sample_ticket(client)

    first = client.patch(
        f"/tickets/{ticket_id}",
        headers={"X-Staff-Key": TEST_STAFF_KEY},
        json={"priority": "P2"},
    )
    assert first.status_code == 200
    assert first.json()["priority"] == "P2"
    assert first.json()["status"] == "needs_review"

    second = client.patch(
        f"/tickets/{ticket_id}",
        headers={"X-Staff-Key": TEST_STAFF_KEY},
        json={"status": "assigned"},
    )
    assert second.status_code == 200
    assert second.json()["status"] == "assigned"
    assert second.json()["priority"] == "P2"


def test_patch_ticket_overrides_and_clears_priority(client: TestClient) -> None:
    ticket_id = _create_sample_ticket(client)

    set_p1 = client.patch(
        f"/tickets/{ticket_id}",
        headers={"X-Staff-Key": TEST_STAFF_KEY},
        json={"priority": "P1"},
    )
    assert set_p1.status_code == 200
    assert set_p1.json()["priority"] == "P1"

    cleared = client.patch(
        f"/tickets/{ticket_id}",
        headers={"X-Staff-Key": TEST_STAFF_KEY},
        json={"priority": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["priority"] is None


def test_patch_ticket_updates_both_fields_and_persists_in_list(client: TestClient) -> None:
    ticket_id = _create_sample_ticket(client)

    patched = client.patch(
        f"/tickets/{ticket_id}",
        headers={"X-Staff-Key": TEST_STAFF_KEY},
        json={"status": "verified", "priority": "P1"},
    )
    assert patched.status_code == 200
    body = patched.json()
    assert body["id"] == ticket_id
    assert body["status"] == "verified"
    assert body["priority"] == "P1"
    assert body["report_count"] == 1
    assert body["description"] == "Streetlight out"
    assert body["image_signed_url"].startswith(
        "https://supabase.invalid/storage/v1/object/sign/reports/"
    )

    listed = client.get("/tickets", headers={"X-Staff-Key": TEST_STAFF_KEY})
    assert listed.status_code == 200
    assert listed.json()[0]["status"] == "verified"
    assert listed.json()[0]["priority"] == "P1"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"status": None},
        {"status": "open"},
        {"priority": "P9"},
    ],
)
def test_patch_ticket_rejects_invalid_payloads(
    client: TestClient,
    payload: dict,
) -> None:
    ticket_id = _create_sample_ticket(client)
    response = client.patch(
        f"/tickets/{ticket_id}",
        headers={"X-Staff-Key": TEST_STAFF_KEY},
        json=payload,
    )
    assert response.status_code == 422


def test_get_tickets_falls_back_to_null_signed_url_when_signing_fails(
    client: TestClient,
    fake_storage: FakeStorage,
) -> None:
    _create_sample_ticket(client)
    fake_storage.fail_sign = True

    response = client.get("/tickets", headers={"X-Staff-Key": TEST_STAFF_KEY})
    assert response.status_code == 200
    items = response.json()
    assert len(items) == 1
    assert items[0]["image_signed_url"] is None
    assert items[0]["description"] == "Streetlight out"


def test_get_tickets_exposes_is_valid_without_mislabelling_errors(
    client: TestClient,
    fake_triage: FakeTriageClient,
) -> None:
    # 1. Invalid/unrelated photo -> is_valid=False, stays needs_review
    fake_triage.outcome = TriageOutcome(
        hazard_type="unknown",
        priority=None,
        status="needs_review",
        ai_result={
            "is_valid": False,
            "hazard_type": "unknown",
            "confidence": 0.2,
            "mock": True,
        },
    )
    invalid_resp = client.post(
        "/reports",
        data={"latitude": "11.8745", "longitude": "75.3704"},
        files={"image": ("selfie.jpg", VALID_JPEG_BYTES, "image/jpeg")},
    )
    assert invalid_resp.status_code == 201
    invalid_id = invalid_resp.json()["ticket_id"]

    # 2. Valid photo -> is_valid=True
    fake_triage.outcome = TriageOutcome(
        hazard_type="leaning_pole",
        priority="P2",
        status="reported",
        ai_result={
            "is_valid": True,
            "hazard_type": "leaning_pole",
            "confidence": 0.9,
            "mock": True,
        },
    )
    valid_resp = client.post(
        "/reports",
        data={"latitude": "11.8760", "longitude": "75.3720"},
        files={"image": ("pole.jpg", VALID_JPEG_BYTES, "image/jpeg")},
    )
    assert valid_resp.status_code == 201
    valid_id = valid_resp.json()["ticket_id"]

    # 3. AI outage/error -> is_valid=None (not flagged as spam)
    fake_triage.outcome = TriageOutcome(
        hazard_type="unknown",
        priority=None,
        status="needs_review",
        ai_result={
            "is_valid": False,
            "hazard_type": "unknown",
            "confidence": 0.0,
            "error": "gemini_http_503",
            "mock": False,
        },
    )
    error_resp = client.post(
        "/reports",
        data={"latitude": "11.8775", "longitude": "75.3740"},
        files={"image": ("dark.jpg", VALID_JPEG_BYTES, "image/jpeg")},
    )
    assert error_resp.status_code == 201
    error_id = error_resp.json()["ticket_id"]

    listed = client.get("/tickets", headers={"X-Staff-Key": TEST_STAFF_KEY})
    assert listed.status_code == 200
    by_id = {item["id"]: item for item in listed.json()}

    assert by_id[invalid_id]["is_valid"] is False
    assert by_id[invalid_id]["status"] == "needs_review"
    assert by_id[valid_id]["is_valid"] is True
    assert by_id[error_id]["is_valid"] is None
    assert by_id[error_id]["status"] == "needs_review"
