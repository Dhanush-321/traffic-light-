from fastapi.testclient import TestClient

from app.config import Settings
from app.dependencies import get_app_settings, get_repository
from app.main import create_app
from tests.conftest import FakeRepository


def test_health_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "mock_ai": False}


def test_health_returns_503_when_database_fails(
    client: TestClient,
    fake_repo: FakeRepository,
) -> None:
    fake_repo.fail_health = True
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {
        "status": "error",
        "database": "unreachable",
        "mock_ai": False,
    }
    assert "secret-dsn" not in response.text


def test_health_reports_mock_ai_true(fake_repo: FakeRepository) -> None:
    mock_settings = Settings(
        _env_file=None,
        supabase_url="http://supabase.invalid",
        supabase_service_key="sb_secret_test",
        database_url="postgresql://invalid",
        staff_key="key",
        mock_ai=True,
    )
    app = create_app()
    app.dependency_overrides[get_app_settings] = lambda: mock_settings
    app.dependency_overrides[get_repository] = lambda: fake_repo
    local_client = TestClient(app)

    response = local_client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "mock_ai": True}
