import argparse
import logging
import sys
from pathlib import Path

from src.config import DATA_DIR, LOG_LEVEL, OUTPUT_DIR
from src.ingest import load_patient
from src.agent import run_agent, save_outputs
from src.schema import Status

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the discharge-summary agent for a single patient."
    )
    parser.add_argument(
        "--patient",
        required=True,
        help="Patient folder name under data/patients/ (e.g. patient_1)",
    )
    args = parser.parse_args()

    folder: Path = DATA_DIR / args.patient
    if not folder.exists() or not folder.is_dir():
        print(f"ERROR: Patient folder not found: {folder}", file=sys.stderr)
        sys.exit(1)

    docs = load_patient(folder)
    if not docs:
        print(f"No PDFs found in {folder}", file=sys.stderr)
        sys.exit(1)

    summary, trace = run_agent(args.patient, docs)

    # Collect escalations from the trace steps
    escalations = [
        s for s in trace.steps
        if s.get("type") == "step"
        and s.get("action") == "escalate"
    ]
    # Also include any escalations recorded directly in state via escalate.run()
    # (which appends {"reason": ..., "step": ...} dicts — grab from trace decision entries)
    state_escalations: list[dict] = []
    for s in trace.steps:
        if s.get("type") == "step" and s.get("action") == "escalate":
            result = s.get("result", {})
            reason = result.get("reason", "")
            step_num = s.get("step", 0)
            if reason:
                state_escalations.append({"reason": reason, "step": step_num})

    save_outputs(args.patient, summary, trace, state_escalations)

    # Console summary
    all_fields = summary.all_fields()
    ok_count = sum(1 for f in all_fields.values() if f.status == Status.OK)
    flagged_count = len(all_fields) - ok_count

    out_dir = OUTPUT_DIR / args.patient
    print("\n" + "=" * 60)
    print(f"  Patient:        {args.patient}")
    print(f"  Fields OK:      {ok_count} / {len(all_fields)}")
    print(f"  Fields flagged: {flagged_count} (MISSING / PENDING / CONFLICT)")
    print(f"  Escalations:    {len(state_escalations)}")
    print(f"  Draft saved:    {out_dir / 'draft.md'}")
    print(f"  Trace saved:    {out_dir / 'trace.json'} + trace.md")
    print("=" * 60 + "\n")

    sys.exit(0)


if __name__ == "__main__":
    main()
