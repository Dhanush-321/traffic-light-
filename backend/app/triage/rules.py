from typing import Any

from pydantic import ValidationError

from app.tickets.models import HazardType, Priority
from app.triage.models import AITriagePayload, TriageOutcome

HAZARD_TO_PRIORITY: dict[HazardType, Priority | None] = {
    "fallen_pole": "P1",
    "snapped_wire": "P1",
    "tree_on_line": "P1",
    "leaning_pole": "P2",
    "lamp_out": "P3",
    "unknown": None,
}


def decide_triage_outcome(
    raw_payload: dict[str, Any] | None,
    *,
    confidence_threshold: float = 0.6,
    error_reason: str | None = None,
    is_mock: bool = False,
) -> TriageOutcome:
    """Apply backend safety and priority rules to an AI triage response."""
    if error_reason is not None or raw_payload is None:
        return TriageOutcome(
            hazard_type="unknown",
            priority=None,
            status="needs_review",
            ai_result={
                "is_valid": False,
                "hazard_type": "unknown",
                "confidence": 0.0,
                "error": error_reason or "invalid_ai_response",
                "mock": is_mock,
            },
        )

    try:
        parsed = AITriagePayload.model_validate(raw_payload)
    except ValidationError:
        return TriageOutcome(
            hazard_type="unknown",
            priority=None,
            status="needs_review",
            ai_result={
                "is_valid": False,
                "hazard_type": "unknown",
                "confidence": 0.0,
                "error": "invalid_ai_response",
                "mock": is_mock,
            },
        )

    ai_result: dict[str, Any] = {
        "is_valid": parsed.is_valid,
        "hazard_type": parsed.hazard_type,
        "confidence": parsed.confidence,
        "mock": is_mock,
    }

    if not parsed.is_valid or parsed.hazard_type == "unknown":
        return TriageOutcome(
            hazard_type="unknown",
            priority=None,
            status="needs_review",
            ai_result=ai_result,
        )

    if parsed.confidence < confidence_threshold:
        # Leave priority unassigned until staff review unconfirmed guesses.
        return TriageOutcome(
            hazard_type=parsed.hazard_type,
            priority=None,
            status="needs_review",
            ai_result=ai_result,
        )

    return TriageOutcome(
        hazard_type=parsed.hazard_type,
        priority=HAZARD_TO_PRIORITY[parsed.hazard_type],
        status="reported",
        ai_result=ai_result,
    )
