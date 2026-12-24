import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.dependencies import get_app_settings, get_repository, get_storage
from app.main import create_app
from tests.conftest import FakeRepository, FakeStorage, TEST_STAFF_KEY


@pytest.fixture
def seeded_repo(fake_repo: FakeRepository) -> FakeRepository:
    fake_repo.feeders = {
        "FDR-KNR-01": {
            "id": "FDR-KNR-01",
            "name": "Kannur Town Feeder 1 (sample)",
            "section": "Kannur (sample data)",
        },
        "FDR-KNR-02": {
            "id": "FDR-KNR-02",
            "name": "Kannur Town Feeder 2 (sample)",
            "section": "Kannur (sample data)",
        },
    }
    fake_repo.poles = [
        {"id": "POLE-KNR-03", "feeder_id": "FDR-KNR-01", "latitude": 11.87435, "longitude": 75.37060},
        {"id": "POLE-KNR-04", "feeder_id": "FDR-KNR-01", "latitude": 11.87475, "longitude": 75.37020},
        {"id": "POLE-KNR-05", "feeder_id": "FDR-KNR-01", "latitude": 11.87520, "longitude": 75.37065},
        {"id": "POLE-KNR-06", "feeder_id": "FDR-KNR-02", "latitude": 11.87510, "longitude": 75.37180},
        {"id": "POLE-KNR-08", "feeder_id": "FDR-KNR-02", "latitude": 11.87560, "longitude": 75.37250},
    ]
    return fake_repo


def test_telemetry_requires_staff_key(client: TestClient) -> None:
    payload = {"event_type": "normal", "latitude": 11.8745, "longitude": 75.3704}
    assert client.post("/telemetry", json=payload).status_code == 401
    assert (
        client.post(
            "/telemetry",
            headers={"X-Staff-Key": "wrong-key"},
            json=payload,
        ).status_code
        == 401
    )


def test_telemetry_returns_503_when_staff_key_unconfigured(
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

    resp = local_client.post(
        "/telemetry",
        headers={"X-Staff-Key": "any"},
        json={"event_type": "normal", "latitude": 11.8745, "longitude": 75.3704},
    )
    assert resp.status_code == 503


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"event_type": "unknown_event", "latitude": 11.8745, "longitude": 75.3704},
        {"event_type": "lamp_out", "latitude": 95.0, "longitude": 75.3704},
        {"event_type": "lamp_out", "latitude": 11.8745, "longitude": 75.3704, "voltage": -5.0},
    ],
)
def test_telemetry_rejects_invalid_payloads(
    client: TestClient,
    bad_payload: dict,
) -> None:
    resp = client.post(
        "/telemetry",
        headers={"X-Staff-Key": TEST_STAFF_KEY},
        json=bad_payload,
    )
    assert resp.status_code == 422


def test_normal_telemetry_creates_no_ticket(
    client: TestClient,
    fake_repo: FakeRepository,
) -> None:
    resp = client.post(
        "/telemetry",
        headers={"X-Staff-Key": TEST_STAFF_KEY},
        json={
            "event_type": "normal",
            "pole_id": "POLE-KNR-01",
            "latitude": 11.8745,
            "longitude": 75.3704,
            "voltage": 230.2,
            "tilt_degrees": 0.4,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["accepted"] is True
    assert body["ticket_created"] is False
    assert body["source"] == "simulator"
    assert fake_repo.tickets == []


@pytest.mark.parametrize(
    ("event_type", "expected_hazard", "expected_priority"),
    [
        ("fallen_pole", "fallen_pole", "P1"),
        ("pole_break", "fallen_pole", "P1"),
        ("snapped_wire", "snapped_wire", "P1"),
        ("tree_on_line", "tree_on_line", "P1"),
        ("leaning_pole", "leaning_pole", "P2"),
        ("tilt", "leaning_pole", "P2"),
        ("lamp_out", "lamp_out", "P3"),
        ("voltage_drop", "lamp_out", "P3"),
    ],
)
def test_fault_telemetry_creates_simulated_ticket_and_skips_image_signing(
    client: TestClient,
    seeded_repo: FakeRepository,
    event_type: str,
    expected_hazard: str,
    expected_priority: str,
) -> None:
    resp = client.post(
        "/telemetry",
        headers={"X-Staff-Key": TEST_STAFF_KEY},
        json={
            "event_type": event_type,
            "pole_id": "POLE-KNR-08",
            "latitude": 11.87560,
            "longitude": 75.37250,
            "voltage": 0.0,
            "tilt_degrees": 25.0,
        },
    )
    assert resp.status_code == 201
    created = resp.json()
    assert created["ticket_created"] is True
    assert created["source"] == "simulator"
    assert created["hazard_type"] == expected_hazard
    assert created["priority"] == expected_priority
    assert created["feeder_id"] == "FDR-KNR-02"
    assert created["is_duplicate"] is False
    assert created["report_count"] == 1

    listed = client.get("/tickets", headers={"X-Staff-Key": TEST_STAFF_KEY})
    assert listed.status_code == 200
    ticket = listed.json()[0]
    assert ticket["source"] == "simulator"
    assert ticket["image_signed_url"] is None
    assert ticket["ai_result"]["simulated"] is True
    assert seeded_repo.reports[0]["source"] == "simulator"


def test_telemetry_merges_duplicates_and_escalates_priority(
    client: TestClient,
    seeded_repo: FakeRepository,
) -> None:
    first = client.post(
        "/telemetry",
        headers={"X-Staff-Key": TEST_STAFF_KEY},
        json={
            "event_type": "lamp_out",
            "pole_id": "POLE-KNR-06",
            "latitude": 11.87510,
            "longitude": 75.37180,
            "voltage": 0.0,
        },
    )
    assert first.status_code == 201
    assert first.json()["priority"] == "P3"

    second = client.post(
        "/telemetry",
        headers={"X-Staff-Key": TEST_STAFF_KEY},
        json={
            "event_type": "fallen_pole",
            "pole_id": "POLE-KNR-06",
            "latitude": 11.87522,
            "longitude": 75.37190,
            "voltage": 0.0,
            "tilt_degrees": 85.0,
        },
    )
    assert second.status_code == 201
    body = second.json()
    assert body["is_duplicate"] is True
    assert body["ticket_id"] == first.json()["ticket_id"]
    assert body["priority"] == "P1"
    assert body["hazard_type"] == "fallen_pole"
    assert body["report_count"] == 2
    assert len(seeded_repo.tickets) == 1


def test_telemetry_feeder_outage_burst_triggers_p2_cluster(
    client: TestClient,
    seeded_repo: FakeRepository,
) -> None:
    points = [
        ("POLE-KNR-03", 11.87435, 75.37060),
        ("POLE-KNR-04", 11.87475, 75.37020),
        ("POLE-KNR-05", 11.87520, 75.37065),
    ]
    for pole_id, lat, lon in points:
        resp = client.post(
            "/telemetry",
            headers={"X-Staff-Key": TEST_STAFF_KEY},
            json={
                "event_type": "lamp_out",
                "pole_id": pole_id,
                "latitude": lat,
                "longitude": lon,
                "voltage": 0.0,
            },
        )
        assert resp.status_code == 201
        assert resp.json()["feeder_id"] == "FDR-KNR-01"
        assert resp.json()["is_duplicate"] is False

    clusters_resp = client.get("/clusters", headers={"X-Staff-Key": TEST_STAFF_KEY})
    assert clusters_resp.status_code == 200
    clusters = clusters_resp.json()
    assert len(clusters) == 1
    assert clusters[0]["feeder_id"] == "FDR-KNR-01"
    assert clusters[0]["priority"] == "P2"
    assert clusters[0]["ticket_count"] == 3
    assert len(seeded_repo.clusters) == 1
