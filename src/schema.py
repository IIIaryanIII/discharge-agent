from dataclasses import dataclass, field, fields
from enum import Enum


class Status(str, Enum):
    """Lifecycle state of a single discharge summary field."""

    OK = "ok"
    MISSING = "missing"
    PENDING = "pending"
    CONFLICT = "conflict"


@dataclass
class Citation:
    """A traceable reference to the source evidence for a field value."""

    doc: str      # filename of the source PDF
    page: int     # page number, 1-indexed
    snippet: str  # exact supporting text, max 300 chars


@dataclass
class Field:
    """A single section of a discharge summary with its extraction status and provenance."""

    value: str = ""
    status: Status = Status.MISSING
    citations: list[Citation] = field(default_factory=list)
    flag_note: str = ""  # reason for CONFLICT / MISSING / PENDING


@dataclass
class DischargeSummary:
    """Complete structured discharge summary built incrementally by the agent."""

    patient_demographics: Field = field(default_factory=Field)
    admission_date: Field = field(default_factory=Field)
    discharge_date: Field = field(default_factory=Field)
    principal_diagnosis: Field = field(default_factory=Field)
    secondary_diagnoses: Field = field(default_factory=Field)
    hospital_course: Field = field(default_factory=Field)
    procedures: Field = field(default_factory=Field)
    discharge_medications: Field = field(default_factory=Field)
    allergies: Field = field(default_factory=Field)
    follow_up: Field = field(default_factory=Field)
    pending_results: Field = field(default_factory=Field)
    discharge_condition: Field = field(default_factory=Field)

    def all_fields(self) -> dict[str, Field]:
        """Return a mapping of field name to Field for iteration over all sections."""
        return {f.name: getattr(self, f.name) for f in fields(self)}

    def is_complete(self) -> bool:
        """Return True only when every section has been extracted (no MISSING fields)."""
        return all(f.status != Status.MISSING for f in self.all_fields().values())
