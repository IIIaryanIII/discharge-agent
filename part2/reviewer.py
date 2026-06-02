import copy
import logging
import re

logger = logging.getLogger(__name__)


class SimulatedReviewer:
    """
    Mimics a consistent clinician editor applying a fixed hidden policy to draft
    discharge summaries. The policy is transparent to us (defined as class
    constants) but unknown to the agent — this asymmetry lets us measure how
    well the agent learns to anticipate reviewer preferences.
    """

    # ── Policy constants ──────────────────────────────────────────────────────

    MAX_HOSPITAL_COURSE_SENTENCES = 3

    ABBREVIATIONS: dict[str, str] = {
        "DKA":  "Diabetic Ketoacidosis",
        "T2DM": "Type 2 Diabetes Mellitus",
        "UTI":  "Urinary Tract Infection",
        "AFI":  "Acute Febrile Illness",
        "B/L":  "Bilateral",
        "HTN":  "Hypertension",
        "CKD":  "Chronic Kidney Disease",
        "URTI": "Upper Respiratory Tract Infection",
    }

    DEFAULT_FOLLOWUP_WEEKS = 2

    # Matches a flagged section value line (MISSING / CONFLICT / PENDING markers)
    _FLAG_RE = re.compile(
        r"\*\*\[(MISSING|CONFLICT|PENDING)[^\]]*\]\*\*",
        re.IGNORECASE,
    )

    # Matches a markdown section heading (## Title)
    _HEADING_RE = re.compile(r"^(##\s+.+)$", re.MULTILINE)

    # Sentence splitter — splits on ". " or ".\n" followed by a capital letter
    _SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")

    # Detects whether a follow-up line already mentions a timeframe
    _TIMEFRAME_RE = re.compile(
        r"\b(\d+\s*(week|day|month|year)|follow[\s-]up\s+in)\b",
        re.IGNORECASE,
    )

    # ── Public interface ──────────────────────────────────────────────────────

    def edit(self, draft_md: str) -> str:
        """Apply all five policy rules to a draft markdown string."""
        draft_md = self._shorten_hospital_course(draft_md)
        draft_md = self._expand_abbreviations(draft_md)
        draft_md = self._reformat_medications(draft_md)
        draft_md = self._ensure_followup_timeframe(draft_md)
        draft_md = self._replace_flagged_sections(draft_md)
        logger.debug("SimulatedReviewer: edit complete.")
        return draft_md

    def batch_edit(self, drafts: list[str]) -> list[str]:
        """Apply edit() to each draft in a list and return the edited list."""
        return [self.edit(d) for d in drafts]

    # ── Private rule implementations ──────────────────────────────────────────

    def _shorten_hospital_course(self, text: str) -> str:
        """Truncate the Hospital Course section to MAX_HOSPITAL_COURSE_SENTENCES sentences."""
        def truncate_section(match: re.Match) -> str:
            body = match.group(1)
            sentences = self._SENTENCE_RE.split(body.strip())
            if len(sentences) <= self.MAX_HOSPITAL_COURSE_SENTENCES:
                return match.group(0)
            shortened = " ".join(sentences[: self.MAX_HOSPITAL_COURSE_SENTENCES]) + "."
            logger.debug(
                "Reviewer: hospital_course shortened from %d to %d sentences.",
                len(sentences),
                self.MAX_HOSPITAL_COURSE_SENTENCES,
            )
            return match.group(0).replace(body, "\n" + shortened + "\n")

        return re.sub(
            r"(?mi)^##\s+Hospital Course\s*\n(.*?)(?=^##|\Z)",
            truncate_section,
            text,
            flags=re.DOTALL | re.MULTILINE,
        )

    def _expand_abbreviations(self, text: str) -> str:
        """Replace known abbreviations with their full clinical terms in diagnosis sections."""
        def expand_section(match: re.Match) -> str:
            body = match.group(1)
            for abbr, full in self.ABBREVIATIONS.items():
                # Replace whole-word occurrences only (case-sensitive)
                body = re.sub(rf"\b{re.escape(abbr)}\b", full, body)
            return match.group(0)[: match.start(1) - match.start()] + body

        # Apply expansion inside Principal Diagnosis and Secondary Diagnoses sections
        for section_title in ("Principal Diagnosis", "Secondary Diagnoses"):
            text = re.sub(
                rf"(?mi)^##\s+{re.escape(section_title)}\s*\n(.*?)(?=^##|\Z)",
                expand_section,
                text,
                flags=re.DOTALL | re.MULTILINE,
            )
        return text

    def _reformat_medications(self, text: str) -> str:
        """Reformat medication lines to 'Name — Dose — Frequency — Duration'."""
        def reformat_section(match: re.Match) -> str:
            body = match.group(1)
            new_lines: list[str] = []
            for line in body.splitlines():
                stripped = line.strip()
                # Skip empty lines, citations, and already-formatted lines
                if not stripped or stripped.startswith("*") or "—" in stripped:
                    new_lines.append(line)
                    continue
                # Simple heuristic: if the line looks like a medication entry
                # (contains a dose indicator) but isn't formatted yet, reformat it
                if re.search(r"\b(mg|ml|mcg|units?|tab|cap|inj)\b", stripped, re.IGNORECASE):
                    tokens = re.split(r"[\s,/]+", stripped)
                    name = tokens[0] if tokens else stripped
                    rest = tokens[1:] if len(tokens) > 1 else []
                    # Heuristic slot assignment: dose, frequency, duration
                    dose = rest[0] if len(rest) > 0 else "dose NR"
                    freq = rest[1] if len(rest) > 1 else "frequency NR"
                    duration = " ".join(rest[2:]) if len(rest) > 2 else "duration NR"
                    reformatted = f"{name} — {dose} — {freq} — {duration}"
                    logger.debug("Reviewer: reformatted medication line: %s", reformatted)
                    new_lines.append(reformatted)
                else:
                    new_lines.append(line)
            return match.group(0).replace(body, "\n".join(new_lines))

        return re.sub(
            r"(?mi)^##\s+Discharge Medications\s*\n(.*?)(?=^##|\Z)",
            reformat_section,
            text,
            flags=re.DOTALL | re.MULTILINE,
        )

    def _ensure_followup_timeframe(self, text: str) -> str:
        """Add a default follow-up timeframe if none is mentioned in the Follow Up section."""
        def add_timeframe(match: re.Match) -> str:
            body = match.group(1)
            if self._TIMEFRAME_RE.search(body):
                return match.group(0)
            addition = (
                f"\nPatient to follow up in {self.DEFAULT_FOLLOWUP_WEEKS} weeks."
            )
            logger.debug("Reviewer: added default follow-up timeframe.")
            return match.group(0).rstrip() + addition + "\n"

        return re.sub(
            r"(?mi)^##\s+Follow Up\s*\n(.*?)(?=^##|\Z)",
            add_timeframe,
            text,
            flags=re.DOTALL | re.MULTILINE,
        )

    def _replace_flagged_sections(self, text: str) -> str:
        """Replace MISSING / CONFLICT / PENDING flag lines with a reviewer placeholder."""
        def replace_flag(match: re.Match) -> str:
            flag_type = match.group(1).upper()
            logger.debug("Reviewer: replacing %s flag.", flag_type)
            return f"**[REVIEWER NOTED — {flag_type}: requires clinician completion]**"

        return self._FLAG_RE.sub(replace_flag, text)
