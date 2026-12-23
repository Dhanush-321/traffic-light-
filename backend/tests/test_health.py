from fastapi.testclient import TestClient

from tests.conftest import FakeRepository


def test_health_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_returns_503_when_database_fails(
    client: TestClient,
    fake_repo: FakeRepository,
) -> None:
    fake_repo.fail_health = True
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unreachable"}
    assert "secret-dsn" not in response.text
