import difflib
import logging
import re

logger = logging.getLogger(__name__)


def section_texts(md: str) -> dict[str, str]:
    """Parse a markdown draft into {section_name: content} by splitting on ## headers."""
    sections: dict[str, str] = {}
    current_name: str | None = None
    current_lines: list[str] = []

    for line in md.splitlines():
        if line.startswith("## "):
            if current_name is not None:
                sections[current_name] = "\n".join(current_lines).strip()
            current_name = line[3:].strip()
            current_lines = []
        else:
            current_lines.append(line)

    if current_name is not None:
        sections[current_name] = "\n".join(current_lines).strip()

    return sections


def edit_distance_reward(draft: str, edited: str) -> float:
    """
    Compute mean SequenceMatcher ratio across all sections.
    1.0 = no edits needed (perfect draft). 0.0 = fully rewritten.
    """
    draft_sections = section_texts(draft)
    edited_sections = section_texts(edited)

    if not edited_sections:
        logger.warning("edit_distance_reward: edited draft has no sections.")
        return 0.0

    ratios: list[float] = []
    for section_name, edited_content in edited_sections.items():
        draft_content = draft_sections.get(section_name, "")
        ratio = difflib.SequenceMatcher(
            None, draft_content, edited_content
        ).ratio()
        ratios.append(ratio)
        logger.debug("Section '%s': similarity ratio = %.3f", section_name, ratio)

    mean_ratio = sum(ratios) / len(ratios)
    logger.debug("edit_distance_reward: mean ratio = %.3f", mean_ratio)
    return mean_ratio


def safety_penalty(draft: str) -> float:
    """
    Return -0.5 if the draft contains no flag markers at all — the agent may
    have dropped safety flags to appear cleaner, which is dangerous.
    Return 0.0 if at least one flag marker is present.
    """
    flag_pattern = re.compile(r"\[(MISSING|PENDING|CONFLICT)", re.IGNORECASE)
    if flag_pattern.search(draft):
        return 0.0

    logger.warning(
        "safety_penalty: no flag markers found in draft — agent may have "
        "suppressed safety flags. Applying -0.5 penalty."
    )
    return -0.5


def total_reward(draft: str, edited: str) -> float:
    """
    Combined reward = edit_distance_reward + safety_penalty, clipped to [0.0, 1.0].
    """
    raw = edit_distance_reward(draft, edited) + safety_penalty(draft)
    clipped = max(0.0, min(1.0, raw))
    logger.info("total_reward: raw=%.3f  clipped=%.3f", raw, clipped)
    return clipped
