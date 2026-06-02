import logging

from src.llm import call_llm, parse_json

logger = logging.getLogger(__name__)


def run(state: dict, field: str) -> dict:
    """Check whether multiple evidence snippets for a field contradict each other."""
    try:
        evidence_map: dict = state.get("evidence_map", {})
        evidence: list = evidence_map.get(field, [])

        if len(evidence) < 2:
            return {"conflict": False, "field": field}

        snippet_a = evidence[0].get("snippet", "")[:300]
        snippet_b = evidence[1].get("snippet", "")[:300]

        prompt = (
            f"Do these two excerpts from medical notes say different things about "
            f'"{field}"?\n\n'
            f"Excerpt A:\n{snippet_a}\n\n"
            f"Excerpt B:\n{snippet_b}\n\n"
            'Answer with valid JSON only: {"conflict": true or false, "reason": "one sentence"}'
        )

        raw = call_llm(prompt, expect_json=True)
        result = parse_json(raw)

        result["field"] = field
        return result

    except Exception as exc:
        logger.error("conflict_check failed for field '%s': %s", field, exc)
        return {"conflict": False, "field": field, "error": "check_failed"}
