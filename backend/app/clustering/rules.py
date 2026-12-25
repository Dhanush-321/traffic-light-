ACTIVE_EXCLUDED_STATUSES: tuple[str, ...] = ("restored", "rejected")

PRIORITY_RANK: dict[str | None, int] = {
    None: 0,
    "P3": 1,
    "P2": 2,
    "P1": 3,
}


def choose_escalated_priority(
    existing: str | None,
    incoming: str | None,
) -> str | None:
    """Escalate priority to higher severity (P1 > P2 > P3 > None); never downgrade."""
    if PRIORITY_RANK.get(incoming, 0) > PRIORITY_RANK.get(existing, 0):
        return incoming
    return existing


def choose_escalated_hazard(
    *,
    existing_priority: str | None,
    existing_hazard: str,
    incoming_priority: str | None,
    incoming_hazard: str,
) -> str:
    """Upgrade hazard_type when incoming report escalates priority or replaces unknown."""
    if (
        PRIORITY_RANK.get(incoming_priority, 0) > PRIORITY_RANK.get(existing_priority, 0)
        and incoming_hazard != "unknown"
    ):
        return incoming_hazard
    if existing_hazard == "unknown" and incoming_hazard != "unknown":
        return incoming_hazard
    return existing_hazard


def choose_merged_status(
    *,
    existing_status: str,
    incoming_status: str,
    existing_priority: str | None,
    incoming_priority: str | None,
) -> str:
    """Promote needs_review to reported on confirmed merge without overriding active states."""
    if existing_status != "needs_review":
        return existing_status
    if incoming_status != "needs_review" or (
        PRIORITY_RANK.get(incoming_priority, 0)
        > PRIORITY_RANK.get(existing_priority, 0)
    ):
        return "reported"
    return "needs_review"
