import logging

from src.schema import Citation, Field, Status

logger = logging.getLogger(__name__)

_MED_INDICATORS = {"tab", "cap", "inj", "syrup", "mg", "ml"}


def parse_med_list(text: str) -> list[dict]:
    """Parse a free-text medication block into a list of {name, raw} dicts."""
    if not text or not text.strip():
        return []

    try:
        results: list[dict] = []
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            lower = stripped.lower()
            if any(indicator in lower for indicator in _MED_INDICATORS):
                name = stripped.split()[0].rstrip(",.;:")
                results.append({"name": name.lower(), "raw": stripped})
        return results
    except Exception as exc:
        logger.error("parse_med_list failed: %s", exc)
        return []


def reconcile(state: dict) -> dict:
    """Compare admission vs discharge medication lists and flag unexplained changes."""
    try:
        admission_text: str = state.get("admission_med_text", "")
        discharge_text: str = state.get("discharge_med_text", "")

        admission_meds = parse_med_list(admission_text)
        discharge_meds = parse_med_list(discharge_text)

        admission_by_name = {m["name"]: m for m in admission_meds}
        discharge_by_name = {m["name"]: m for m in discharge_meds}

        added = [m for name, m in discharge_by_name.items() if name not in admission_by_name]
        stopped = [m for name, m in admission_by_name.items() if name not in discharge_by_name]
        changed = [
            {"name": name, "admission": admission_by_name[name]["raw"], "discharge": discharge_by_name[name]["raw"]}
            for name in admission_by_name
            if name in discharge_by_name
            and admission_by_name[name]["raw"].lower() != discharge_by_name[name]["raw"].lower()
        ]

        flags: list[str] = []
        combined_text = (admission_text + "\n" + discharge_text).lower()

        for med in stopped:
            name_upper = med["name"].upper()
            # Check whether a reason for stopping appears anywhere near this med
            med_pos = combined_text.find(med["name"])
            context = combined_text[max(0, med_pos - 200): med_pos + 200] if med_pos != -1 else ""
            if "reason" not in context and "stop" not in context and "discontinue" not in context:
                flag = f"{name_upper} stopped with no documented reason — flag for reconciliation"
                flags.append(flag)
                logger.warning("[RECONCILE] %s", flag)

        for med in changed:
            name_upper = med["name"].upper()
            med_pos = combined_text.find(med["name"])
            context = combined_text[max(0, med_pos - 200): med_pos + 200] if med_pos != -1 else ""
            if "reason" not in context and "adjust" not in context and "change" not in context:
                flag = f"{name_upper} changed with no documented reason — flag for reconciliation"
                flags.append(flag)
                logger.warning("[RECONCILE] %s", flag)

        return {"added": added, "stopped": stopped, "changed": changed, "flags": flags}

    except Exception as exc:
        logger.error("reconcile failed: %s", exc)
        return {"added": [], "stopped": [], "changed": [], "flags": ["reconcile parse failed"]}


def run(state: dict) -> dict:
    """Tool entry point for reconcile_meds — delegates to reconcile()."""
    return reconcile(state)
