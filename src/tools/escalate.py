import logging

logger = logging.getLogger(__name__)


def run(state: dict, reason: str) -> dict:
    """Record a clinician-review escalation in agent state and log it."""
    if "escalations" not in state:
        state["escalations"] = []

    entry = {"reason": reason, "step": state.get("step", 0)}
    state["escalations"].append(entry)

    logger.warning("[ESCALATION] step=%d — %s", entry["step"], reason)

    return {"escalated": True, "reason": reason}
