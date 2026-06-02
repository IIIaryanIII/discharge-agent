import json
import logging

from src.llm import call_llm, parse_json
from src.schema import Status

logger = logging.getLogger(__name__)

# Learning mechanism: past clinician corrections are loaded from CorrectionMemory
# and injected into future planning prompts so the agent can produce better first
# drafts over time — without retraining the underlying model.
try:
    from part2.learn import CorrectionMemory
    _memory = CorrectionMemory()
    MEMORY_AVAILABLE = True
except Exception:
    MEMORY_AVAILABLE = False

KNOWN_TOOLS = {"pdf_search", "conflict_check", "reconcile_meds", "drug_interaction", "escalate", "finish"}

PLANNER_SYSTEM_PROMPT = """You are a planning agent building a clinical discharge summary from raw medical notes.

RULES — read carefully, they are non-negotiable:
- You MUST NEVER invent, guess, or assume any clinical fact.
- If a field has no supporting evidence in the provided notes, mark it missing or pending and move on. Do NOT fill it in.
- Your only job is to decide the single most useful next action.

AVAILABLE TOOLS:
  pdf_search(field, query)
      Search the raw patient notes for evidence about a named discharge summary field.
      Use this first for any field that is still MISSING.

  conflict_check(field)
      Check whether different notes disagree on the value of a field.
      Use this when a field has been found but may be inconsistent across documents.

  reconcile_meds()
      Compare the admission medication list against the discharge medication list and
      flag any unexplained additions, removals, or dose changes.

  drug_interaction(med_list)
      Run a mock safety check on a list of medication names.
      med_list should be a JSON array of strings.

  escalate(reason)
      Flag an issue for clinician review. Use when a conflict cannot be resolved
      automatically or when a safety concern is found.

  finish
      Call this when all fields are either resolved (OK) or have been appropriately
      flagged (CONFLICT / PENDING / escalated). This ends the agent loop.

OUTPUT FORMAT:
  Reply with EXACTLY ONE action as a valid JSON object — nothing else:
  {"why": "<one sentence explaining your reasoning>", "tool": "<tool_name>", "args": {<tool arguments>}}

  - "why" is required and must be a non-empty string.
  - "tool" must be one of the tool names listed above.
  - "args" must be an object (use {} if the tool takes no arguments).
  - Never include any text outside the JSON object. No markdown, no explanation.
"""


def build_planner_prompt(state: dict) -> str:
    """Format a full prompt from current agent state for the planner LLM."""
    summary = state.get("summary")
    step = state.get("step", 0)
    max_steps = state.get("max_steps", 25)
    conflicts = state.get("conflicts", [])

    filled_lines: list[str] = []
    unfilled_names: list[str] = []

    if summary is not None:
        for name, f in summary.all_fields().items():
            if f.status == Status.OK:
                value_preview = (f.value[:80] + "…") if len(f.value) > 80 else f.value
                filled_lines.append(f"  {name}: {value_preview}")
            else:
                unfilled_names.append(f"  {name} [{f.status.value}]")

    filled_section = "\n".join(filled_lines) if filled_lines else "  (none yet)"
    unfilled_section = "\n".join(unfilled_names) if unfilled_names else "  (none)"
    conflicts_section = (
        "\n".join(f"  - {c}" for c in conflicts) if conflicts else "  (none)"
    )

    # Build the optional past-corrections section.
    # For each unresolved field, past clinician edits are retrieved from
    # CorrectionMemory and prepended as few-shot examples so the agent learns
    # to write better first drafts without needing model fine-tuning.
    hints_lines: list[str] = []
    if MEMORY_AVAILABLE:
        for entry in unfilled_names:
            # Extract the bare field name (strip leading spaces and "[status]" suffix)
            field_name = entry.strip().split()[0]
            hint = _memory.get_hints(field_name)
            if hint:
                hints_lines.append(hint)

    hints_section = ""
    if hints_lines:
        hints_section = (
            "\n## Past Corrections (learn from these):\n"
            + "\n".join(hints_lines)
            + "\n"
        )

    return (
        f"{PLANNER_SYSTEM_PROMPT}\n"
        f"---\n"
        f"CURRENT STATE  (step {step} / {max_steps})\n\n"
        f"Resolved fields (status OK):\n{filled_section}\n\n"
        f"Unresolved fields:\n{unfilled_section}\n"
        f"{hints_section}\n"
        f"Conflicts found so far:\n{conflicts_section}\n\n"
        f"Choose the single most useful next action."
    )


_FALLBACK = {"why": "plan parse failed", "tool": "finish", "args": {}}


def plan_next_action(state: dict) -> dict:
    """Ask the LLM for the next agent action and return a validated action dict."""
    try:
        prompt = build_planner_prompt(state)
        raw = call_llm(prompt, expect_json=True)
        action = parse_json(raw)

        tool = action.get("tool", "")
        args = action.get("args")

        if tool not in KNOWN_TOOLS or not isinstance(args, dict):
            logger.warning("Planner returned invalid action: %s", action)
            return _FALLBACK

        return action

    except Exception as exc:
        logger.error("plan_next_action failed: %s", exc)
        return _FALLBACK
