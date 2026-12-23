import httpx
import pytest
from fastapi.testclient import TestClient

from app.db.storage import SupabaseStorage
from tests.conftest import (
    FakeRepository,
    FakeStorage,
    VALID_JPEG_BYTES,
    VALID_PNG_BYTES,
)


def test_create_report_valid_jpeg(
    client: TestClient,
    fake_repo: FakeRepository,
    fake_storage: FakeStorage,
) -> None:
    response = client.post(
        "/reports",
        data={
            "latitude": "11.8745",
            "longitude": "75.3704",
            "description": "Pole leaning near bus stop",
        },
        files={"image": ("pole.jpg", VALID_JPEG_BYTES, "image/jpeg")},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["hazard_type"] == "unknown"
    assert body["status"] == "needs_review"
    assert body["priority"] is None
    assert body["report_id"]
    assert body["ticket_id"]

    assert len(fake_storage.files) == 1
    stored_path = next(iter(fake_storage.files))
    assert stored_path.startswith("reports/")
    assert stored_path.endswith(".jpg")
    assert fake_storage.files[stored_path] == VALID_JPEG_BYTES

    assert len(fake_repo.tickets) == 1
    assert len(fake_repo.reports) == 1
    assert fake_repo.reports[0]["image_url"] == stored_path
    assert fake_repo.reports[0]["description"] == "Pole leaning near bus stop"
    assert fake_repo.reports[0]["source"] == "citizen"


def test_create_report_valid_png_without_description(
    client: TestClient,
    fake_repo: FakeRepository,
    fake_storage: FakeStorage,
) -> None:
    response = client.post(
        "/reports",
        data={"latitude": "11.8746", "longitude": "75.3705"},
        files={"image": ("lamp.png", VALID_PNG_BYTES, "image/png")},
    )
    assert response.status_code == 201
    stored_path = next(iter(fake_storage.files))
    assert stored_path.startswith("reports/")
    assert stored_path.endswith(".png")
    assert fake_repo.reports[0]["description"] is None


def test_create_report_rejects_text_file(
    client: TestClient,
    fake_repo: FakeRepository,
    fake_storage: FakeStorage,
) -> None:
    response = client.post(
        "/reports",
        data={"latitude": "11.8745", "longitude": "75.3704"},
        files={"image": ("notes.txt", b"not an image", "text/plain")},
    )
    assert response.status_code == 415
    assert fake_storage.files == {}
    assert fake_repo.tickets == []


def test_create_report_rejects_renamed_file_with_bad_magic_bytes(
    client: TestClient,
    fake_repo: FakeRepository,
    fake_storage: FakeStorage,
) -> None:
    response = client.post(
        "/reports",
        data={"latitude": "11.8745", "longitude": "75.3704"},
        files={"image": ("fake.jpg", b"this is actually plain text", "image/jpeg")},
    )
    assert response.status_code == 415
    assert fake_storage.files == {}
    assert fake_repo.tickets == []


def test_create_report_rejects_file_over_5mb(
    client: TestClient,
    fake_repo: FakeRepository,
    fake_storage: FakeStorage,
) -> None:
    oversized = VALID_JPEG_BYTES + (b"\x00" * (5 * 1024 * 1024))
    response = client.post(
        "/reports",
        data={"latitude": "11.8745", "longitude": "75.3704"},
        files={"image": ("huge.jpg", oversized, "image/jpeg")},
    )
    assert response.status_code == 413
    assert fake_storage.files == {}
    assert fake_repo.tickets == []


@pytest.mark.parametrize(
    ("latitude", "longitude"),
    [
        ("95.0", "75.3704"),
        ("-91.0", "75.3704"),
        ("11.8745", "-200.0"),
        ("11.8745", "181.0"),
    ],
)
def test_create_report_rejects_bad_coordinates(
    client: TestClient,
    fake_repo: FakeRepository,
    fake_storage: FakeStorage,
    latitude: str,
    longitude: str,
) -> None:
    response = client.post(
        "/reports",
        data={"latitude": latitude, "longitude": longitude},
        files={"image": ("pole.jpg", VALID_JPEG_BYTES, "image/jpeg")},
    )
    assert response.status_code == 422
    assert fake_storage.files == {}
    assert fake_repo.tickets == []


def test_create_report_returns_502_when_storage_upload_fails(
    client: TestClient,
    fake_repo: FakeRepository,
    fake_storage: FakeStorage,
) -> None:
    fake_storage.fail_upload = True
    response = client.post(
        "/reports",
        data={"latitude": "11.8745", "longitude": "75.3704"},
        files={"image": ("pole.jpg", VALID_JPEG_BYTES, "image/jpeg")},
    )
    assert response.status_code == 502
    assert fake_repo.tickets == []


def test_create_report_cleans_up_image_when_db_insert_fails(
    client: TestClient,
    fake_repo: FakeRepository,
    fake_storage: FakeStorage,
) -> None:
    fake_repo.fail_create = True
    response = client.post(
        "/reports",
        data={"latitude": "11.8745", "longitude": "75.3704"},
        files={"image": ("pole.jpg", VALID_JPEG_BYTES, "image/jpeg")},
    )
    assert response.status_code == 500
    assert fake_storage.files == {}
    assert len(fake_storage.deleted_paths) == 1


def test_supabase_storage_sends_sb_secret_only_in_apikey_header(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json={"Key": "ok"})

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client

    def mocked_client(*args, **kwargs) -> httpx.Client:
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", mocked_client)

    storage = SupabaseStorage(
        supabase_url="https://example.supabase.co",
        service_key="sb_secret_dummy_value",
        bucket="reports",
    )
    object_path = storage.upload(
        data=VALID_JPEG_BYTES,
        content_type="image/jpeg",
        extension="jpg",
    )
    storage.delete(object_path)

    assert len(captured) == 2

    upload_req, delete_req = captured
    assert upload_req.method == "POST"
    assert upload_req.headers["apikey"] == "sb_secret_dummy_value"
    assert "authorization" not in {k.lower() for k in upload_req.headers}
    assert upload_req.headers["content-type"] == "image/jpeg"

    assert delete_req.method == "DELETE"
    assert delete_req.headers["apikey"] == "sb_secret_dummy_value"
    assert "authorization" not in {k.lower() for k in delete_req.headers}
    assert delete_req.url.path == "/storage/v1/object/reports"


def test_supabase_storage_create_signed_url_sends_apikey_and_normalizes_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(
            200,
            json={"signedURL": "/object/sign/reports/2026/12/sample.jpg?token=abc"},
        )

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client

    def mocked_client(*args, **kwargs) -> httpx.Client:
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", mocked_client)

    storage = SupabaseStorage(
        supabase_url="https://example.supabase.co",
        service_key="sb_secret_dummy_value",
        bucket="reports",
    )
    signed_url = storage.create_signed_url(
        object_path="reports/2026/12/sample.jpg",
        expires_in=3600,
    )

    assert len(captured) == 1
    req = captured[0]
    assert req.method == "POST"
    assert req.url.path == "/storage/v1/object/sign/reports/2026/12/sample.jpg"
    assert req.headers["apikey"] == "sb_secret_dummy_value"
    assert "authorization" not in {k.lower() for k in req.headers}
    assert req.read() == b'{"expiresIn":3600}'
    assert (
        signed_url
        == "https://example.supabase.co/storage/v1/object/sign/reports/2026/12/sample.jpg?token=abc"
    )
