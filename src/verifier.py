import logging
from datetime import datetime, timezone

from src.schema import DischargeSummary, Field, Status

logger = logging.getLogger(__name__)


def verify(summary: DischargeSummary) -> DischargeSummary:
    """Gate pass: downgrade any OK field that lacks valid source citations."""
    for name, f in summary.all_fields().items():
        if f.status != Status.OK:
            continue

        bad_citation = not f.citations or any(
            not c.doc or c.page <= 0 for c in f.citations
        )

        if bad_citation:
            logger.warning(
                "[VERIFIER GATE] '%s' downgraded OK→MISSING — no valid citation found.",
                name,
            )
            f.status = Status.MISSING
            f.value = ""
            f.flag_note = (
                "No source citation found — value removed by verifier. "
                "Clinician must fill this field."
            )

    return summary


def render_markdown(
    summary: DischargeSummary, patient_id: str, escalations: list
) -> str:
    """Render a DischargeSummary as a clearly-flagged markdown draft for clinician review."""
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines: list[str] = []

    lines += [
        "# DISCHARGE SUMMARY — DRAFT FOR CLINICIAN REVIEW",
        "",
        "**THIS IS AN AI-GENERATED DRAFT. All flagged fields MUST be reviewed and "
        "corrected by a qualified clinician before this document is used for any "
        "clinical purpose.**",
        "",
        f"**Patient ID:** {patient_id}",
        f"**Generated:** {timestamp}",
        "",
    ]

    for name, f in summary.all_fields().items():
        heading = name.replace("_", " ").title()
        lines.append(f"## {heading}")

        if f.status == Status.OK:
            lines.append(f.value)
            if f.citations:
                sources = "  |  ".join(
                    f"*{c.doc} p.{c.page}*" for c in f.citations
                )
                lines.append(f"*Source: {sources}*")

        elif f.status == Status.MISSING:
            lines.append("**[MISSING — CLINICIAN MUST COMPLETE]**")
            if f.flag_note:
                lines.append(f.flag_note)

        elif f.status == Status.PENDING:
            lines.append("**[PENDING — RESULT NOT YET AVAILABLE]**")
            if f.flag_note:
                lines.append(f.flag_note)

        elif f.status == Status.CONFLICT:
            lines.append("**[CONFLICT — CLINICIAN MUST RESOLVE]**")
            if f.flag_note:
                lines.append(f.flag_note)

        lines.append("")

    lines.append("## Escalations & Safety Flags")
    if escalations:
        for item in escalations:
            reason = item.get("reason", str(item))
            step = item.get("step", "?")
            lines.append(f"- (step {step}) {reason}")
    else:
        lines.append("*No escalations recorded.*")

    lines += ["", "--- END OF DRAFT ---"]

    return "\n".join(lines)
