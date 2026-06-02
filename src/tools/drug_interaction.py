import logging
from itertools import combinations

logger = logging.getLogger(__name__)

# Hardcoded interaction pairs (both orderings handled by normalising the pair as a frozenset)
_INTERACTIONS: dict[frozenset, str] = {
    frozenset({"warfarin", "aspirin"}): "increased bleeding risk",
    frozenset({"warfarin", "ibuprofen"}): "increased bleeding risk",
    frozenset({"metformin", "contrast"}): "risk of lactic acidosis",
    frozenset({"metformin", "iodine"}): "risk of lactic acidosis",
    frozenset({"simvastatin", "amiodarone"}): "risk of myopathy / rhabdomyolysis",
    frozenset({"ssri", "tramadol"}): "risk of serotonin syndrome",
    frozenset({"fluoxetine", "tramadol"}): "risk of serotonin syndrome",
    frozenset({"sertraline", "tramadol"}): "risk of serotonin syndrome",
    frozenset({"ciprofloxacin", "amoxicillin"}): "potential antibiotic antagonism",
    frozenset({"doxycycline", "amoxicillin"}): "potential antibiotic antagonism",
}

# Any pair that are both known antibiotics may antagonise each other
_ANTIBIOTICS = {
    "amoxicillin", "ciprofloxacin", "doxycycline", "azithromycin",
    "clindamycin", "metronidazole", "trimethoprim", "cephalexin",
}


def run(state: dict, med_list: list[str]) -> dict:
    """Mock drug-interaction check — results MUST be verified by a clinician."""
    logger.warning(
        "[MOCK] drug_interaction check is simulated. "
        "Results are not clinically validated and must be reviewed by a pharmacist or clinician."
    )

    normalised = [m.strip().lower() for m in med_list if m.strip()]
    found: list[dict] = []

    for drug_a, drug_b in combinations(normalised, 2):
        pair = frozenset({drug_a, drug_b})

        if pair in _INTERACTIONS:
            found.append({"drugs": [drug_a, drug_b], "warning": _INTERACTIONS[pair]})
        elif drug_a in _ANTIBIOTICS and drug_b in _ANTIBIOTICS:
            found.append({"drugs": [drug_a, drug_b], "warning": "potential antibiotic antagonism"})

    return {"interactions_found": bool(found), "interactions": found}
