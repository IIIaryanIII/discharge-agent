import logging

from src import ingest, reconcile
from src.config import MAX_STEPS, OUTPUT_DIR
from src.planner import plan_next_action
from src.schema import Citation, DischargeSummary, Field, Status
from src.tools import TOOLS
from src.trace import Trace
from src.verifier import render_markdown, verify

logger = logging.getLogger(__name__)


def apply_evidence(
    summary: DischargeSummary, field_name: str, evidence_list: list
) -> DischargeSummary:
    """Update a summary field with evidence returned by pdf_search."""
    if not evidence_list:
        return summary

    field: Field = getattr(summary, field_name, None)
    if field is None:
        logger.warning("apply_evidence: unknown field '%s'", field_name)
        return summary

    combined_text = " ".join(e.get("snippet", "") for e in evidence_list)
    field.value = combined_text[:500]
    field.citations = [
        Citation(
            doc=e.get("doc", ""),
            page=e.get("page", 0),
            snippet=e.get("snippet", "")[:300],
        )
        for e in evidence_list
    ]
    field.status = Status.OK
    return summary


def apply_conflict(
    summary: DischargeSummary, field_name: str, conflict_result: dict
) -> DischargeSummary:
    """Downgrade a field to CONFLICT status when contradictory evidence is found."""
    if not conflict_result.get("conflict"):
        return summary

    field: Field = getattr(summary, field_name, None)
    if field is None:
        logger.warning("apply_conflict: unknown field '%s'", field_name)
        return summary

    field.status = Status.CONFLICT
    field.flag_note = conflict_result.get("reason", "Conflicting information found.")
    field.citations = []
    return summary


def run_agent(
    patient_id: str, docs: dict
) -> tuple[DischargeSummary, Trace]:
    """Run the discharge-summary agent loop and return the verified summary and trace."""
    summary = DischargeSummary()
    trace = Trace(patient_id)
    step = 0
    escalations: list[dict] = []
    evidence_map: dict[str, list] = {}

    state: dict = {
        "patient_id": patient_id,
        "docs": docs,
        "summary": summary,
        "step": step,
        "max_steps": MAX_STEPS,
        "escalations": escalations,
        "evidence_map": evidence_map,
        "reconcile_result": {},
        "admission_med_text": "",
        "discharge_med_text": "",
    }

    # Pre-populate medication texts so reconcile.py can diff them without an LLM call.
    # We search for the top 3 pages mentioning each keyword and join their text.
    def _join_pages(results: list) -> str:
        return "\n".join(r["text"] for r in results[:3])

    state["admission_med_text"] = _join_pages(
        ingest.search_pages(docs, "medication", top_n=3)
    )
    state["discharge_med_text"] = _join_pages(
        ingest.search_pages(docs, "discharge", top_n=3)
    )

    finished_cleanly = False

    while step < MAX_STEPS:
        step += 1
        state["step"] = step

        action = plan_next_action(state)
        tool_name = action.get("tool", "finish")
        reasoning = action.get("why", "")
        args = action.get("args", {})

        if tool_name == "finish":
            trace.log_decision(f"Agent called finish at step {step}.")
            finished_cleanly = True
            break

        tool_fn = TOOLS.get(tool_name)
        if tool_fn is None:
            logger.warning("Step %d: unknown or unimplemented tool '%s' — skipping.", step, tool_name)
            continue

        try:
            result = tool_fn(state, **args)
        except Exception as exc:
            logger.error("Step %d: tool '%s' raised: %s", step, tool_name, exc)
            result = {"ok": False, "error": str(exc)}

        trace.log_step(
            step=step,
            reasoning=reasoning,
            action=tool_name,
            inputs=args,
            result=result,
            next_decision="continuing",
        )

        # Apply result back to summary / state
        if tool_name == "pdf_search":
            field_name = args.get("field", "")
            evidence = result.get("evidence", [])
            apply_evidence(summary, field_name, evidence)
            if evidence:
                evidence_map.setdefault(field_name, []).extend(evidence)

        elif tool_name == "conflict_check":
            field_name = args.get("field", "")
            apply_conflict(summary, field_name, result)

        elif tool_name == "reconcile_meds":
            state["reconcile_result"] = result
            for flag in result.get("flags", []):
                escalate_fn = TOOLS.get("escalate")
                if escalate_fn:
                    escalate_fn(state, reason=flag)

        elif tool_name == "drug_interaction":
            for interaction in result.get("interactions", []):
                warning = interaction.get("warning", "drug interaction flagged")
                drugs = interaction.get("drugs", [])
                reason = f"Drug interaction — {', '.join(drugs)}: {warning}"
                escalate_fn = TOOLS.get("escalate")
                if escalate_fn:
                    escalate_fn(state, reason=reason)

        elif tool_name == "escalate":
            # escalate.run() already appended to state["escalations"] directly
            pass

    if not finished_cleanly:
        logger.warning(
            "Agent hit MAX_STEPS (%d) without calling finish for patient '%s'.",
            MAX_STEPS,
            patient_id,
        )

    summary = verify(summary)
    state["escalations"] = escalations

    return summary, trace


def save_outputs(
    patient_id: str,
    summary: DischargeSummary,
    trace: Trace,
    escalations: list,
) -> None:
    """Write the draft markdown and full trace to outputs/{patient_id}/."""
    out_dir = OUTPUT_DIR / patient_id
    out_dir.mkdir(parents=True, exist_ok=True)

    draft_md = out_dir / "draft.md"
    draft_md.write_text(
        render_markdown(summary, patient_id, escalations),
        encoding="utf-8",
    )

    trace.save()
    logger.info("Outputs saved for patient %s", patient_id)
