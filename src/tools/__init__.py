from src import reconcile
from src.tools import conflict, drug_interaction, escalate, pdf_search

TOOLS: dict = {
    "pdf_search": pdf_search.run,
    "conflict_check": conflict.run,
    "reconcile_meds": reconcile.run,
    "drug_interaction": drug_interaction.run,
    "escalate": escalate.run,
}
