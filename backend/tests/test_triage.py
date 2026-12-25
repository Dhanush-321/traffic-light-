import json

import httpx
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
from app.triage.client import (
    GeminiTriageClient,
    MockTriageClient,
    TRIAGE_PROMPT,
    _extract_gemini_json,
)
from tests.conftest import (
    FakeRepository,
    FakeStorage,
    FakeTriageClient,
    TEST_STAFF_KEY,
    VALID_JPEG_BYTES,
)


def _mock_httpx_client(monkeypatch: pytest.MonkeyPatch, handler) -> list[httpx.Request]:
    captured: list[httpx.Request] = []

    def recording_handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return handler(request)

    transport = httpx.MockTransport(recording_handler)
    real_client = httpx.Client

    def mocked_client(*args, **kwargs) -> httpx.Client:
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", mocked_client)
    return captured


@pytest.mark.parametrize(
    ("description", "expected_hazard", "expected_priority", "expected_status"),
    [
        ("Fallen pole blocking road", "fallen_pole", "P1", "reported"),
        ("Snapped wire on footpath", "snapped_wire", "P1", "reported"),
        ("Tree fallen on power line", "tree_on_line", "P1", "reported"),
        ("Leaning pole near junction", "leaning_pole", "P2", "reported"),
        ("Streetlight lamp not working", "lamp_out", "P3", "reported"),
        (None, "lamp_out", "P3", "reported"),
        ("Blurry photo taken at night", "leaning_pole", None, "needs_review"),
        ("Invalid selfie upload", "unknown", None, "needs_review"),
    ],
)
def test_mock_triage_client_maps_hazards_and_fallbacks(
    description: str | None,
    expected_hazard: str,
    expected_priority: str | None,
    expected_status: str,
) -> None:
    client = MockTriageClient(confidence_threshold=0.6)
    outcome = client.classify(
        image_bytes=VALID_JPEG_BYTES,
        content_type="image/jpeg",
        description=description,
    )
    assert outcome.hazard_type == expected_hazard
    assert outcome.priority == expected_priority
    assert outcome.status == expected_status
    assert outcome.ai_result["mock"] is True


@pytest.mark.parametrize(
    ("hazard_type", "expected_priority"),
    [
        ("fallen_pole", "P1"),
        ("snapped_wire", "P1"),
        ("tree_on_line", "P1"),
        ("leaning_pole", "P2"),
        ("lamp_out", "P3"),
    ],
)
def test_gemini_triage_high_confidence_priority_mapping(
    monkeypatch: pytest.MonkeyPatch,
    hazard_type: str,
    expected_priority: str,
) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "is_valid": True,
                                            "hazard_type": hazard_type,
                                            "confidence": 0.91,
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )

    captured = _mock_httpx_client(monkeypatch, handler)
    triage = GeminiTriageClient(api_key="test-gemini-key", model="gemini-3.8-flash")

    outcome = triage.classify(
        image_bytes=VALID_JPEG_BYTES,
        content_type="image/jpeg",
        description="Near bus stop",
    )

    assert len(captured) == 1
    req = captured[0]
    assert req.headers["x-goog-api-key"] == "test-gemini-key"
    assert "test-gemini-key" not in str(req.url)
    assert "/models/gemini-3.8-flash:generateContent" in req.url.path

    assert outcome.hazard_type == hazard_type
    assert outcome.priority == expected_priority
    assert outcome.status == "reported"
    assert outcome.ai_result == {
        "is_valid": True,
        "hazard_type": hazard_type,
        "confidence": 0.91,
        "mock": False,
    }


def test_gemini_triage_low_confidence_leaves_priority_null_and_needs_review(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "is_valid": True,
                                            "hazard_type": "fallen_pole",
                                            "confidence": 0.45,
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )

    _mock_httpx_client(monkeypatch, handler)
    triage = GeminiTriageClient(api_key="test-gemini-key", confidence_threshold=0.6)
    outcome = triage.classify(
        image_bytes=VALID_JPEG_BYTES,
        content_type="image/jpeg",
        description=None,
    )

    assert outcome.hazard_type == "fallen_pole"
    assert outcome.priority is None
    assert outcome.status == "needs_review"
    assert outcome.ai_result["confidence"] == 0.45


def test_gemini_triage_invalid_photo_routes_to_needs_review(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "is_valid": False,
                                            "hazard_type": "lamp_out",
                                            "confidence": 0.95,
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )

    _mock_httpx_client(monkeypatch, handler)
    triage = GeminiTriageClient(api_key="test-gemini-key")
    outcome = triage.classify(
        image_bytes=VALID_JPEG_BYTES,
        content_type="image/jpeg",
        description=None,
    )

    assert outcome.hazard_type == "unknown"
    assert outcome.priority is None
    assert outcome.status == "needs_review"
    assert outcome.ai_result["is_valid"] is False


def test_gemini_triage_http_error_falls_back_safely(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _mock_httpx_client(
        monkeypatch,
        lambda _req: httpx.Response(500, json={"error": {"message": "server error"}}),
    )
    triage = GeminiTriageClient(api_key="super-secret-gemini-key")
    with caplog.at_level("WARNING"):
        outcome = triage.classify(
            image_bytes=VALID_JPEG_BYTES,
            content_type="image/jpeg",
            description=None,
        )
    assert outcome.hazard_type == "unknown"
    assert outcome.priority is None
    assert outcome.status == "needs_review"
    assert outcome.ai_result["error"] == "gemini_http_500"
    assert "HTTP 500" in caplog.text
    assert "server error" in caplog.text
    assert "super-secret-gemini-key" not in caplog.text


def test_gemini_request_sets_model_appropriate_thinking_config() -> None:
    gemini_3 = GeminiTriageClient(api_key="key", model="gemini-3.8-flash")
    body_3 = gemini_3._build_request_body(
        image_bytes=VALID_JPEG_BYTES,
        content_type="image/jpeg",
        description=None,
    )
    assert body_3["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "LOW"}

    gemini_25 = GeminiTriageClient(api_key="key", model="gemini-2.5-flash")
    body_25 = gemini_25._build_request_body(
        image_bytes=VALID_JPEG_BYTES,
        content_type="image/jpeg",
        description=None,
    )
    assert body_25["generationConfig"]["thinkingConfig"] == {"thinkingBudget": 0}


def test_triage_prompt_treats_hanging_or_bent_broken_pole_as_fallen_pole() -> None:
    prompt_lower = TRIAGE_PROMPT.lower()
    assert "hanging" in prompt_lower
    assert "bent sharply" in prompt_lower
    assert "fallen_pole" in prompt_lower


def test_extract_gemini_json_skips_thought_parts() -> None:
    parsed = _extract_gemini_json(
        {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {"thought": True, "text": "Analyzing image..."},
                            {
                                "text": json.dumps(
                                    {
                                        "is_valid": True,
                                        "hazard_type": "fallen_pole",
                                        "confidence": 0.94,
                                    }
                                )
                            },
                        ]
                    }
                }
            ]
        }
    )
    assert parsed == {
        "is_valid": True,
        "hazard_type": "fallen_pole",
        "confidence": 0.94,
    }


def test_gemini_triage_timeout_falls_back_safely(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def handler(_req: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timed out")

    _mock_httpx_client(monkeypatch, handler)
    triage = GeminiTriageClient(api_key="test-gemini-key")
    outcome = triage.classify(
        image_bytes=VALID_JPEG_BYTES,
        content_type="image/jpeg",
        description=None,
    )
    assert outcome.hazard_type == "unknown"
    assert outcome.priority is None
    assert outcome.status == "needs_review"
    assert outcome.ai_result["error"] == "gemini_timeout"


def test_gemini_triage_bad_json_falls_back_safely(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _mock_httpx_client(
        monkeypatch,
        lambda _req: httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "{not json"}]}}]},
        ),
    )
    triage = GeminiTriageClient(api_key="test-gemini-key")
    outcome = triage.classify(
        image_bytes=VALID_JPEG_BYTES,
        content_type="image/jpeg",
        description=None,
    )
    assert outcome.hazard_type == "unknown"
    assert outcome.priority is None
    assert outcome.status == "needs_review"
    assert outcome.ai_result["error"] == "gemini_invalid_json"


def test_gemini_triage_missing_api_key_falls_back_safely() -> None:
    triage = GeminiTriageClient(api_key="")
    outcome = triage.classify(
        image_bytes=VALID_JPEG_BYTES,
        content_type="image/jpeg",
        description=None,
    )
    assert outcome.hazard_type == "unknown"
    assert outcome.priority is None
    assert outcome.status == "needs_review"
    assert outcome.ai_result["error"] == "gemini_api_key_not_configured"


def test_post_report_with_mock_triage_saves_ai_result_and_exposes_on_tickets(
    test_settings: Settings,
    fake_repo: FakeRepository,
    fake_storage: FakeStorage,
) -> None:
    app = create_app()
    app.dependency_overrides[get_app_settings] = lambda: test_settings
    app.dependency_overrides[get_repository] = lambda: fake_repo
    app.dependency_overrides[get_storage] = lambda: fake_storage
    app.dependency_overrides[get_triage_client] = lambda: MockTriageClient()
    local_client = TestClient(app)

    create_resp = local_client.post(
        "/reports",
        data={
            "latitude": "11.8745",
            "longitude": "75.3704",
            "description": "Fallen pole on main road",
        },
        files={"image": ("pole.jpg", VALID_JPEG_BYTES, "image/jpeg")},
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["hazard_type"] == "fallen_pole"
    assert created["priority"] == "P1"
    assert created["status"] == "reported"

    list_resp = local_client.get("/tickets", headers={"X-Staff-Key": TEST_STAFF_KEY})
    assert list_resp.status_code == 200
    ticket = list_resp.json()[0]
    assert ticket["ai_result"] == {
        "is_valid": True,
        "hazard_type": "fallen_pole",
        "confidence": 0.92,
        "mock": True,
    }


def test_post_report_survives_unexpected_triage_exception(
    client: TestClient,
    fake_repo: FakeRepository,
    fake_triage: FakeTriageClient,
) -> None:
    fake_triage.raise_error = True

    response = client.post(
        "/reports",
        data={
            "latitude": "11.8745",
            "longitude": "75.3704",
            "description": "Fallen pole",
        },
        files={"image": ("pole.jpg", VALID_JPEG_BYTES, "image/jpeg")},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["hazard_type"] == "unknown"
    assert body["priority"] is None
    assert body["status"] == "needs_review"
    assert len(fake_repo.reports) == 1
    assert fake_repo.reports[0]["ai_result"]["error"] == "triage_unexpected_error"


def _gemini_ok_response(hazard_type: str = "fallen_pole", confidence: float = 0.93) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps(
                                    {
                                        "is_valid": True,
                                        "hazard_type": hazard_type,
                                        "confidence": confidence,
                                    }
                                )
                            }
                        ]
                    }
                }
            ]
        },
    )


def test_settings_gemini_models_defaults_and_deduplication() -> None:
    defaults = Settings(_env_file=None)
    assert defaults.gemini_model == "gemini-3.5-flash-lite"
    assert defaults.gemini_fallback_models == "gemini-3.8-flash,gemini-3.1-flash-lite"
    assert defaults.gemini_models == [
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
        "gemini-3.1-flash-lite",
    ]

    custom = Settings(
        _env_file=None,
        gemini_model=" gemini-3.5-flash-lite ",
        gemini_fallback_models=" , gemini-3.8-flash , gemini-3.5-flash-lite , gemini-3.1-flash-lite , ",
    )
    assert custom.gemini_models == [
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
        "gemini-3.1-flash-lite",
    ]


def test_gemini_fallback_503_then_second_model_succeeds(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    responses = iter(
        [
            httpx.Response(503, json={"error": {"message": "UNAVAILABLE"}}),
            _gemini_ok_response("fallen_pole", 0.93),
        ]
    )
    captured = _mock_httpx_client(monkeypatch, lambda _req: next(responses))
    triage = GeminiTriageClient(
        api_key="super-secret-gemini-key",
        model="gemini-3.5-flash-lite",
        fallback_models="gemini-3.8-flash,gemini-3.1-flash-lite",
    )

    with caplog.at_level("WARNING"):
        outcome = triage.classify(
            image_bytes=VALID_JPEG_BYTES,
            content_type="image/jpeg",
            description="Pole down",
        )

    assert len(captured) == 2
    assert "/models/gemini-3.5-flash-lite:generateContent" in captured[0].url.path
    assert "/models/gemini-3.8-flash:generateContent" in captured[1].url.path
    assert outcome.hazard_type == "fallen_pole"
    assert outcome.priority == "P1"
    assert outcome.status == "reported"
    assert "gemini-3.5-flash-lite" in caplog.text
    assert "503" in caplog.text
    assert "super-secret-gemini-key" not in caplog.text


def test_gemini_fallback_429_then_503_then_third_model_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    responses = iter(
        [
            httpx.Response(429, json={"error": {"message": "quota exceeded"}}),
            httpx.Response(503, json={"error": {"message": "UNAVAILABLE"}}),
            _gemini_ok_response("leaning_pole", 0.87),
        ]
    )
    captured = _mock_httpx_client(monkeypatch, lambda _req: next(responses))
    triage = GeminiTriageClient(
        api_key="test-gemini-key",
        model="gemini-3.5-flash-lite",
        fallback_models="gemini-3.8-flash,gemini-3.1-flash-lite",
    )

    outcome = triage.classify(
        image_bytes=VALID_JPEG_BYTES,
        content_type="image/jpeg",
        description="Leaning pole",
    )

    assert len(captured) == 3
    assert "/models/gemini-3.5-flash-lite:generateContent" in captured[0].url.path
    assert "/models/gemini-3.8-flash:generateContent" in captured[1].url.path
    assert "/models/gemini-3.1-flash-lite:generateContent" in captured[2].url.path
    assert outcome.hazard_type == "leaning_pole"
    assert outcome.priority == "P2"
    assert outcome.status == "reported"


def test_gemini_fallback_all_models_503_falls_back_safely_and_report_still_201(
    monkeypatch: pytest.MonkeyPatch,
    test_settings: Settings,
    fake_repo: FakeRepository,
    fake_storage: FakeStorage,
) -> None:
    captured = _mock_httpx_client(
        monkeypatch,
        lambda _req: httpx.Response(503, json={"error": {"message": "UNAVAILABLE"}}),
    )
    triage = GeminiTriageClient(
        api_key="test-gemini-key",
        model="gemini-3.5-flash-lite",
        fallback_models="gemini-3.8-flash,gemini-3.1-flash-lite",
    )

    app = create_app()
    app.dependency_overrides[get_app_settings] = lambda: test_settings
    app.dependency_overrides[get_repository] = lambda: fake_repo
    app.dependency_overrides[get_storage] = lambda: fake_storage
    app.dependency_overrides[get_triage_client] = lambda: triage
    local_client = TestClient(app)

    resp = local_client.post(
        "/reports",
        data={"latitude": "11.8745", "longitude": "75.3704"},
        files={"image": ("pole.jpg", VALID_JPEG_BYTES, "image/jpeg")},
    )

    assert len(captured) == 3
    assert resp.status_code == 201
    body = resp.json()
    assert body["hazard_type"] == "unknown"
    assert body["priority"] is None
    assert body["status"] == "needs_review"
    assert fake_repo.reports[0]["ai_result"]["error"] == "gemini_http_503"


@pytest.mark.parametrize("status_code", [400, 403])
def test_gemini_fallback_does_not_retry_non_retryable_client_errors(
    monkeypatch: pytest.MonkeyPatch,
    status_code: int,
) -> None:
    captured = _mock_httpx_client(
        monkeypatch,
        lambda _req: httpx.Response(status_code, json={"error": {"message": "client error"}}),
    )
    triage = GeminiTriageClient(
        api_key="test-gemini-key",
        model="gemini-3.5-flash-lite",
        fallback_models="gemini-3.8-flash,gemini-3.1-flash-lite",
    )

    outcome = triage.classify(
        image_bytes=VALID_JPEG_BYTES,
        content_type="image/jpeg",
        description=None,
    )

    assert len(captured) == 1
    assert outcome.hazard_type == "unknown"
    assert outcome.priority is None
    assert outcome.status == "needs_review"
    assert outcome.ai_result["error"] == f"gemini_http_{status_code}"
