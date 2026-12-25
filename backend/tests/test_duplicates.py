from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.triage.models import TriageOutcome
from tests.conftest import (
    FakeRepository,
    FakeTriageClient,
    TEST_STAFF_KEY,
    VALID_JPEG_BYTES,
)


def _submit(
    client: TestClient,
    *,
    latitude: float,
    longitude: float,
    description: str = "Fault report",
):
    return client.post(
        "/reports",
        data={
            "latitude": str(latitude),
            "longitude": str(longitude),
            "description": description,
        },
        files={"image": ("pole.jpg", VALID_JPEG_BYTES, "image/jpeg")},
    )


def _triage(hazard_type: str, priority: str | None, status: str = "reported") -> TriageOutcome:
    return TriageOutcome(
        hazard_type=hazard_type,  # type: ignore[arg-type]
        priority=priority,  # type: ignore[arg-type]
        status=status,  # type: ignore[arg-type]
        ai_result={
            "is_valid": priority is not None,
            "hazard_type": hazard_type,
            "confidence": 0.9 if priority is not None else 0.4,
            "mock": True,
        },
    )


def test_nearby_report_within_radius_and_window_merges(
    client: TestClient,
    fake_repo: FakeRepository,
    fake_triage: FakeTriageClient,
) -> None:
    fake_triage.outcome = _triage("lamp_out", "P3")

    first = _submit(client, latitude=11.8745, longitude=75.3704, description="First")
    assert first.status_code == 201
    first_body = first.json()
    assert first_body["is_duplicate"] is False
    assert first_body["report_count"] == 1

    # ~15 m away within the 50 m radius and 24 h window
    second = _submit(client, latitude=11.87462, longitude=75.37046, description="Second")
    assert second.status_code == 201
    second_body = second.json()
    assert second_body["is_duplicate"] is True
    assert second_body["ticket_id"] == first_body["ticket_id"]
    assert second_body["report_count"] == 2
    assert second_body["priority"] == "P3"

    listed = client.get("/tickets", headers={"X-Staff-Key": TEST_STAFF_KEY})
    assert listed.status_code == 200
    items = listed.json()
    assert len(items) == 1
    assert items[0]["report_count"] == 2
    assert fake_repo.tickets[0]["updated_at"] >= fake_repo.tickets[0]["created_at"]


def test_report_outside_radius_creates_new_ticket(
    client: TestClient,
    fake_triage: FakeTriageClient,
) -> None:
    fake_triage.outcome = _triage("lamp_out", "P3")

    first = _submit(client, latitude=11.8745, longitude=75.3704)
    # ~122 m north (well beyond 50 m)
    second = _submit(client, latitude=11.8756, longitude=75.3704)

    assert first.status_code == 201
    assert second.status_code == 201
    assert second.json()["is_duplicate"] is False
    assert second.json()["ticket_id"] != first.json()["ticket_id"]
    assert second.json()["report_count"] == 1


def test_report_outside_time_window_creates_new_ticket(
    client: TestClient,
    fake_repo: FakeRepository,
    fake_triage: FakeTriageClient,
) -> None:
    fake_triage.outcome = _triage("leaning_pole", "P2")

    first = _submit(client, latitude=11.8745, longitude=75.3704)
    assert first.status_code == 201

    # Backdate the ticket beyond the 24-hour duplicate window
    fake_repo.tickets[0]["created_at"] -= timedelta(hours=25)

    second = _submit(client, latitude=11.8745, longitude=75.3704)
    assert second.status_code == 201
    assert second.json()["is_duplicate"] is False
    assert second.json()["ticket_id"] != first.json()["ticket_id"]
    assert len(fake_repo.tickets) == 2


@pytest.mark.parametrize("closed_status", ["restored", "rejected"])
def test_closed_tickets_are_not_merged_into(
    client: TestClient,
    fake_repo: FakeRepository,
    fake_triage: FakeTriageClient,
    closed_status: str,
) -> None:
    fake_triage.outcome = _triage("fallen_pole", "P1")

    first = _submit(client, latitude=11.8745, longitude=75.3704)
    assert first.status_code == 201
    fake_repo.tickets[0]["status"] = closed_status

    second = _submit(client, latitude=11.8745, longitude=75.3704)
    assert second.status_code == 201
    assert second.json()["is_duplicate"] is False
    assert second.json()["ticket_id"] != first.json()["ticket_id"]
    assert len(fake_repo.tickets) == 2


@pytest.mark.parametrize(
    (
        "first_hazard",
        "first_priority",
        "first_status",
        "second_hazard",
        "second_priority",
        "expected_hazard",
        "expected_priority",
    ),
    [
        ("lamp_out", "P3", "reported", "fallen_pole", "P1", "fallen_pole", "P1"),
        ("leaning_pole", "P2", "reported", "snapped_wire", "P1", "snapped_wire", "P1"),
        ("unknown", None, "needs_review", "leaning_pole", "P2", "leaning_pole", "P2"),
        ("fallen_pole", "P1", "reported", "lamp_out", "P3", "fallen_pole", "P1"),
        ("leaning_pole", "P2", "reported", "unknown", None, "leaning_pole", "P2"),
    ],
)
def test_duplicate_merge_escalates_priority_and_never_downgrades(
    client: TestClient,
    fake_triage: FakeTriageClient,
    first_hazard: str,
    first_priority: str | None,
    first_status: str,
    second_hazard: str,
    second_priority: str | None,
    expected_hazard: str,
    expected_priority: str | None,
) -> None:
    fake_triage.outcome = _triage(first_hazard, first_priority, first_status)
    first = _submit(client, latitude=11.8745, longitude=75.3704)
    assert first.status_code == 201

    fake_triage.outcome = _triage(second_hazard, second_priority)
    second = _submit(client, latitude=11.87455, longitude=75.37045)
    assert second.status_code == 201
    body = second.json()
    assert body["is_duplicate"] is True
    assert body["ticket_id"] == first.json()["ticket_id"]
    assert body["report_count"] == 2
    assert body["hazard_type"] == expected_hazard
    assert body["priority"] == expected_priority


def test_needs_review_ticket_promotes_to_reported_on_confirmed_duplicate_report(
    client: TestClient,
    fake_triage: FakeTriageClient,
) -> None:
    fake_triage.outcome = _triage("unknown", None, "needs_review")
    first = _submit(client, latitude=11.8745, longitude=75.3704, description="Blurry photo")
    assert first.status_code == 201
    assert first.json()["status"] == "needs_review"
    assert first.json()["priority"] is None

    fake_triage.outcome = _triage("fallen_pole", "P1", "reported")
    second = _submit(client, latitude=11.87455, longitude=75.37045, description="Clear photo")
    assert second.status_code == 201
    body = second.json()
    assert body["is_duplicate"] is True
    assert body["ticket_id"] == first.json()["ticket_id"]
    assert body["report_count"] == 2
    assert body["status"] == "reported"
    assert body["hazard_type"] == "fallen_pole"
    assert body["priority"] == "P1"

    listed = client.get("/tickets", headers={"X-Staff-Key": TEST_STAFF_KEY})
    assert listed.status_code == 200
    items = listed.json()
    assert len(items) == 1
    assert items[0]["status"] == "reported"
    assert items[0]["priority"] == "P1"
    assert items[0]["hazard_type"] == "fallen_pole"
    assert items[0]["report_count"] == 2


def test_needs_review_ticket_promotes_to_reported_on_telemetry_merge(
    client: TestClient,
    fake_triage: FakeTriageClient,
) -> None:
    fake_triage.outcome = _triage("unknown", None, "needs_review")
    first = _submit(client, latitude=11.8745, longitude=75.3704, description="Unclear photo")
    assert first.status_code == 201
    assert first.json()["status"] == "needs_review"

    telemetry = client.post(
        "/telemetry",
        headers={"X-Staff-Key": TEST_STAFF_KEY},
        json={
            "event_type": "leaning_pole",
            "pole_id": "POLE-KNR-01",
            "latitude": 11.87454,
            "longitude": 75.37043,
            "tilt_degrees": 25.0,
        },
    )
    assert telemetry.status_code == 201
    body = telemetry.json()
    assert body["is_duplicate"] is True
    assert body["ticket_id"] == first.json()["ticket_id"]
    assert body["report_count"] == 2
    assert body["status"] == "reported"
    assert body["hazard_type"] == "leaning_pole"
    assert body["priority"] == "P2"


def test_needs_review_ticket_stays_needs_review_when_duplicate_also_unconfirmed(
    client: TestClient,
    fake_triage: FakeTriageClient,
) -> None:
    fake_triage.outcome = _triage("unknown", None, "needs_review")
    first = _submit(client, latitude=11.8745, longitude=75.3704, description="Blurry 1")
    assert first.status_code == 201

    second = _submit(client, latitude=11.87455, longitude=75.37045, description="Blurry 2")
    assert second.status_code == 201
    body = second.json()
    assert body["is_duplicate"] is True
    assert body["ticket_id"] == first.json()["ticket_id"]
    assert body["report_count"] == 2
    assert body["status"] == "needs_review"
    assert body["priority"] is None


@pytest.mark.parametrize("active_status", ["reported", "verified", "assigned"])
@pytest.mark.parametrize(
    ("incoming_hazard", "incoming_priority", "incoming_status"),
    [
        ("fallen_pole", "P1", "reported"),
        ("unknown", None, "needs_review"),
    ],
)
def test_merging_into_active_ticket_preserves_status(
    client: TestClient,
    fake_repo: FakeRepository,
    fake_triage: FakeTriageClient,
    active_status: str,
    incoming_hazard: str,
    incoming_priority: str | None,
    incoming_status: str,
) -> None:
    fake_triage.outcome = _triage("lamp_out", "P3", "reported")
    first = _submit(client, latitude=11.8745, longitude=75.3704)
    assert first.status_code == 201
    fake_repo.tickets[0]["status"] = active_status

    fake_triage.outcome = _triage(incoming_hazard, incoming_priority, incoming_status)
    second = _submit(client, latitude=11.87455, longitude=75.37045)
    assert second.status_code == 201
    body = second.json()
    assert body["is_duplicate"] is True
    assert body["ticket_id"] == first.json()["ticket_id"]
    assert body["report_count"] == 2
    assert body["status"] == active_status
