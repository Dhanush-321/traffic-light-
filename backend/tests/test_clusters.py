from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.dependencies import get_app_settings, get_repository, get_storage
from app.main import create_app
from app.triage.models import TriageOutcome
from tests.conftest import (
    FakeRepository,
    FakeStorage,
    FakeTriageClient,
    TEST_STAFF_KEY,
    VALID_JPEG_BYTES,
)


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
    # Space FDR-KNR-01 poles > 55 m apart so distinct lamp_out tickets do not merge as duplicates.
    fake_repo.poles = [
        {"id": "POLE-1", "feeder_id": "FDR-KNR-01", "latitude": 11.87450, "longitude": 75.37040},
        {"id": "POLE-2", "feeder_id": "FDR-KNR-01", "latitude": 11.87520, "longitude": 75.37040},
        {"id": "POLE-3", "feeder_id": "FDR-KNR-01", "latitude": 11.87590, "longitude": 75.37040},
        # Closer to (11.87450, 75.37075) than POLE-1 (38 m vs ~10 m)
        {"id": "POLE-4", "feeder_id": "FDR-KNR-02", "latitude": 11.87450, "longitude": 75.37082},
    ]
    return fake_repo


def _submit(
    client: TestClient,
    *,
    latitude: float,
    longitude: float,
):
    return client.post(
        "/reports",
        data={"latitude": str(latitude), "longitude": str(longitude)},
        files={"image": ("lamp.jpg", VALID_JPEG_BYTES, "image/jpeg")},
    )


def _lamp_out_triage() -> TriageOutcome:
    return TriageOutcome(
        hazard_type="lamp_out",
        priority="P3",
        status="reported",
        ai_result={
            "is_valid": True,
            "hazard_type": "lamp_out",
            "confidence": 0.9,
            "mock": True,
        },
    )


def test_nearest_pole_feeder_assignment_within_and_outside_50m(
    client: TestClient,
    seeded_repo: FakeRepository,
    fake_triage: FakeTriageClient,
) -> None:
    fake_triage.outcome = _lamp_out_triage()

    # ~11 m from POLE-1 (FDR-KNR-01)
    near_fdr1 = _submit(client, latitude=11.87450, longitude=75.37050)
    assert near_fdr1.status_code == 201
    assert near_fdr1.json()["feeder_id"] == "FDR-KNR-01"

    # ~8 m from POLE-4 (FDR-KNR-02), ~38 m from POLE-1 (FDR-KNR-01) -> nearest wins
    # Wait: far enough (>50 m) from near_fdr1? 11.87450,75.37075 is ~27 m from 75.37050, so move latitude south? No, submit separately or clear tickets.
    seeded_repo.tickets.clear()
    near_fdr2 = _submit(client, latitude=11.87450, longitude=75.37075)
    assert near_fdr2.status_code == 201
    assert near_fdr2.json()["feeder_id"] == "FDR-KNR-02"

    # ~1 km away -> no pole within 50 m -> null feeder_id
    far = _submit(client, latitude=11.88500, longitude=75.38500)
    assert far.status_code == 201
    assert far.json()["feeder_id"] is None


def test_three_lamp_out_tickets_on_same_feeder_trigger_p2_cluster(
    client: TestClient,
    seeded_repo: FakeRepository,
    fake_triage: FakeTriageClient,
) -> None:
    fake_triage.outcome = _lamp_out_triage()

    r1 = _submit(client, latitude=11.87450, longitude=75.37040)
    r2 = _submit(client, latitude=11.87520, longitude=75.37040)
    assert r1.status_code == 201
    assert r2.status_code == 201

    # Only 2 lamp_out tickets -> no cluster yet
    before = client.get("/clusters", headers={"X-Staff-Key": TEST_STAFF_KEY})
    assert before.status_code == 200
    assert before.json() == []

    # 3rd lamp_out ticket on FDR-KNR-01 -> triggers P2 outage cluster
    r3 = _submit(client, latitude=11.87590, longitude=75.37040)
    assert r3.status_code == 201

    resp = client.get("/clusters", headers={"X-Staff-Key": TEST_STAFF_KEY})
    assert resp.status_code == 200
    clusters = resp.json()
    assert len(clusters) == 1
    cluster = clusters[0]
    assert cluster["feeder_id"] == "FDR-KNR-01"
    assert cluster["feeder_name"] == "Kannur Town Feeder 1 (sample)"
    assert cluster["priority"] == "P2"
    assert cluster["ticket_count"] == 3
    assert set(cluster["ticket_ids"]) == {
        r1.json()["ticket_id"],
        r2.json()["ticket_id"],
        r3.json()["ticket_id"],
    }
    assert len(cluster["coordinates"]) == 3
    assert cluster["cluster_id"] is not None
    assert len(seeded_repo.clusters) == 1
    assert seeded_repo.clusters[0]["active"] is True
    assert len(seeded_repo.cluster_tickets) == 3

    # Restoring one lamp ticket drops active count to 2 -> clears cluster
    patch_resp = client.patch(
        f"/tickets/{r1.json()['ticket_id']}",
        headers={"X-Staff-Key": TEST_STAFF_KEY},
        json={"status": "restored"},
    )
    assert patch_resp.status_code == 200

    after = client.get("/clusters", headers={"X-Staff-Key": TEST_STAFF_KEY})
    assert after.status_code == 200
    assert after.json() == []
    assert seeded_repo.clusters[0]["active"] is False


def test_cluster_not_triggered_when_ticket_outside_30_min_window(
    client: TestClient,
    seeded_repo: FakeRepository,
    fake_triage: FakeTriageClient,
) -> None:
    fake_triage.outcome = _lamp_out_triage()

    _submit(client, latitude=11.87450, longitude=75.37040)
    _submit(client, latitude=11.87520, longitude=75.37040)
    _submit(client, latitude=11.87590, longitude=75.37040)

    # Backdate the first ticket beyond 30 minutes
    seeded_repo.tickets[0]["created_at"] -= timedelta(minutes=35)

    resp = client.get("/clusters", headers={"X-Staff-Key": TEST_STAFF_KEY})
    assert resp.status_code == 200
    assert resp.json() == []


def test_non_lamp_out_tickets_do_not_trigger_lamp_outage_cluster(
    client: TestClient,
    fake_triage: FakeTriageClient,
) -> None:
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

    _submit(client, latitude=11.87450, longitude=75.37040)
    _submit(client, latitude=11.87520, longitude=75.37040)
    _submit(client, latitude=11.87590, longitude=75.37040)

    resp = client.get("/clusters", headers={"X-Staff-Key": TEST_STAFF_KEY})
    assert resp.status_code == 200
    assert resp.json() == []


def test_get_clusters_requires_staff_key(client: TestClient) -> None:
    assert client.get("/clusters").status_code == 401
    assert (
        client.get("/clusters", headers={"X-Staff-Key": "wrong-key"}).status_code == 401
    )


def test_get_clusters_returns_503_when_staff_key_unconfigured(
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

    assert (
        local_client.get("/clusters", headers={"X-Staff-Key": "any"}).status_code == 503
    )
