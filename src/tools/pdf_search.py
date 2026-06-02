import logging

from src.ingest import search_pages

logger = logging.getLogger(__name__)


def run(state: dict, field: str, query: str) -> dict:
    """Search patient docs for evidence supporting a named summary field."""
    try:
        results = search_pages(state["docs"], query, top_n=5)

        if not results:
            return {"found": False, "field": field, "evidence": []}

        evidence = [
            {
                "doc": r["doc"],
                "page": r["page"],
                "snippet": r["text"][:300],
            }
            for r in results
        ]
        return {"found": True, "field": field, "evidence": evidence}

    except Exception as exc:
        logger.error("pdf_search failed for field '%s': %s", field, exc)
        return {"found": False, "error": str(exc)}
