import base64
import json
import logging
import re
from typing import Any, Protocol

import httpx

from app.triage.models import TriageOutcome
from app.triage.rules import decide_triage_outcome

logger = logging.getLogger(__name__)

HAZARD_ENUM = [
    "fallen_pole",
    "snapped_wire",
    "tree_on_line",
    "leaning_pole",
    "lamp_out",
    "unknown",
]

TRIAGE_PROMPT = (
    "You are triaging a citizen-submitted photo for a KSEB streetlight and "
    "electric pole fault alert system. Inspect the photo and return JSON with "
    "exactly these fields:\n"
    "- is_valid: true if the photo appears to show a real streetlight, electric "
    "pole, overhead wire, or related fault; false if unrelated, blank, or invalid.\n"
    "- hazard_type: one of fallen_pole, snapped_wire, tree_on_line, "
    "leaning_pole, lamp_out, unknown. Count a snapped or broken pole hanging "
    "mid-air or bent sharply as fallen_pole (same critical P1 hazard as a pole "
    "lying on the ground). Use leaning_pole only for an intact pole tilted "
    "from vertical.\n"
    "- confidence: number between 0 and 1 for how sure you are about the classification."
)

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def _has_keyword(text: str, keywords: tuple[str, ...]) -> bool:
    return any(re.search(rf"\b{re.escape(word)}\b", text) for word in keywords)


class TriageClient(Protocol):
    def classify(
        self,
        *,
        image_bytes: bytes,
        content_type: str,
        description: str | None,
    ) -> TriageOutcome: ...


class MockTriageClient:
    """Offline deterministic classifier used when MOCK_AI=true."""

    def __init__(self, *, confidence_threshold: float = 0.6) -> None:
        self._confidence_threshold = confidence_threshold

    def classify(
        self,
        *,
        image_bytes: bytes,  # noqa: ARG002
        content_type: str,  # noqa: ARG002
        description: str | None,
    ) -> TriageOutcome:
        text = (description or "").lower()

        if _has_keyword(text, ("invalid", "selfie")):
            raw = {"is_valid": False, "hazard_type": "unknown", "confidence": 0.2}
        elif _has_keyword(text, ("unclear", "blurry")):
            raw = {
                "is_valid": True,
                "hazard_type": "leaning_pole",
                "confidence": 0.35,
            }
        elif _has_keyword(text, ("tree", "branch")):
            raw = {
                "is_valid": True,
                "hazard_type": "tree_on_line",
                "confidence": 0.88,
            }
        elif _has_keyword(text, ("fallen", "broken pole", "down")):
            raw = {
                "is_valid": True,
                "hazard_type": "fallen_pole",
                "confidence": 0.92,
            }
        elif _has_keyword(text, ("wire", "cable", "snapped")):
            raw = {
                "is_valid": True,
                "hazard_type": "snapped_wire",
                "confidence": 0.9,
            }
        elif _has_keyword(text, ("leaning", "tilted")):
            raw = {
                "is_valid": True,
                "hazard_type": "leaning_pole",
                "confidence": 0.85,
            }
        else:
            raw = {
                "is_valid": True,
                "hazard_type": "lamp_out",
                "confidence": 0.86,
            }

        return decide_triage_outcome(
            raw,
            confidence_threshold=self._confidence_threshold,
            is_mock=True,
        )


def _strip_code_fences(text: str) -> str:
    return _CODE_FENCE_RE.sub("", text.strip()).strip()


def _extract_gemini_json(response_data: dict[str, Any]) -> dict[str, Any]:
    candidates = response_data.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("Missing candidates in Gemini response")

    parts = candidates[0].get("content", {}).get("parts")
    if not isinstance(parts, list) or not parts:
        raise ValueError("Missing content parts in Gemini response")

    text: str | None = None
    for part in parts:
        if not isinstance(part, dict) or part.get("thought") is True:
            continue
        candidate_text = part.get("text")
        if isinstance(candidate_text, str) and candidate_text.strip():
            text = candidate_text
            break

    if text is None:
        raise ValueError("Missing non-thought text payload in Gemini response")

    parsed = json.loads(_strip_code_fences(text))
    if not isinstance(parsed, dict):
        raise ValueError("Gemini JSON payload is not an object")
    return parsed


class GeminiTriageClient:
    """Gemini REST API triage client with strict JSON schema and safe fallbacks."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gemini-3.8-flash",
        confidence_threshold: float = 0.6,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._confidence_threshold = confidence_threshold
        self._timeout_seconds = timeout_seconds

    def _build_request_body(
        self,
        *,
        image_bytes: bytes,
        content_type: str,
        description: str | None,
    ) -> dict[str, Any]:
        prompt = TRIAGE_PROMPT
        if description:
            prompt = f"{prompt}\n\nCitizen note: {description}"

        encoded_image = base64.b64encode(image_bytes).decode("ascii")
        generation_config: dict[str, Any] = {
            "temperature": 0.1,
            "responseMimeType": "application/json",
            "responseSchema": {
                "type": "OBJECT",
                "properties": {
                    "is_valid": {"type": "BOOLEAN"},
                    "hazard_type": {
                        "type": "STRING",
                        "enum": HAZARD_ENUM,
                    },
                    "confidence": {"type": "NUMBER"},
                },
                "required": ["is_valid", "hazard_type", "confidence"],
            },
        }
        model_lower = self._model.lower()
        if "gemini-2.5" in model_lower:
            generation_config["thinkingConfig"] = {"thinkingBudget": 0}
        elif "gemini-3" in model_lower:
            generation_config["thinkingConfig"] = {"thinkingLevel": "LOW"}

        return {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {
                            "inline_data": {
                                "mime_type": content_type,
                                "data": encoded_image,
                            }
                        },
                    ]
                }
            ],
            "generationConfig": generation_config,
        }

    def classify(
        self,
        *,
        image_bytes: bytes,
        content_type: str,
        description: str | None,
    ) -> TriageOutcome:
        if not self._api_key:
            logger.warning("GEMINI_API_KEY is not configured; falling back to needs_review")
            return decide_triage_outcome(
                None,
                confidence_threshold=self._confidence_threshold,
                error_reason="gemini_api_key_not_configured",
                is_mock=False,
            )

        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self._model}:generateContent"
        )
        headers = {
            "x-goog-api-key": self._api_key,
            "Content-Type": "application/json",
        }
        body = self._build_request_body(
            image_bytes=image_bytes,
            content_type=content_type,
            description=description,
        )

        try:
            with httpx.Client(timeout=self._timeout_seconds) as client:
                response = client.post(url, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            logger.warning(
                "Gemini triage request timed out after %.1fs (model=%s): %s",
                self._timeout_seconds,
                self._model,
                exc,
            )
            return decide_triage_outcome(
                None,
                confidence_threshold=self._confidence_threshold,
                error_reason="gemini_timeout",
                is_mock=False,
            )
        except httpx.HTTPError as exc:
            logger.warning(
                "Gemini triage network error (model=%s): %s",
                self._model,
                exc,
            )
            return decide_triage_outcome(
                None,
                confidence_threshold=self._confidence_threshold,
                error_reason="gemini_network_error",
                is_mock=False,
            )

        if response.status_code >= 400:
            logger.warning(
                "Gemini triage returned HTTP %s (model=%s): %s",
                response.status_code,
                self._model,
                response.text[:1000],
            )
            return decide_triage_outcome(
                None,
                confidence_threshold=self._confidence_threshold,
                error_reason=f"gemini_http_{response.status_code}",
                is_mock=False,
            )

        try:
            response_json = response.json()
            triage_payload = _extract_gemini_json(response_json)
        except (ValueError, KeyError, IndexError, TypeError):
            logger.warning(
                "Gemini triage returned malformed JSON (model=%s): %s",
                self._model,
                response.text[:1000],
            )
            return decide_triage_outcome(
                None,
                confidence_threshold=self._confidence_threshold,
                error_reason="gemini_invalid_json",
                is_mock=False,
            )

        return decide_triage_outcome(
            triage_payload,
            confidence_threshold=self._confidence_threshold,
            is_mock=False,
        )
