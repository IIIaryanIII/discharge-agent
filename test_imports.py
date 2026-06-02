"""
Sanity-check every module in src/ and part2/ by importing it.
Run from the discharge-agent root:  python test_imports.py
"""
import importlib
import sys
import traceback

MODULES = [
    "src.config",
    "src.schema",
    "src.ingest",
    "src.llm",
    "src.planner",
    "src.reconcile",
    "src.verifier",
    "src.trace",
    "src.tools",
    "src.tools.pdf_search",
    "src.tools.conflict",
    "src.tools.drug_interaction",
    "src.tools.escalate",
    "src.agent",
    "part2.reviewer",
    "part2.reward",
    "part2.learn",
    "part2.evaluate",
]

failures = []

for module in MODULES:
    try:
        importlib.import_module(module)
        print(f"  OK   {module}")
    except Exception:
        print(f"  FAIL {module}")
        traceback.print_exc()
        failures.append(module)

print()
if failures:
    print(f"FAILED ({len(failures)}/{len(MODULES)}):", ", ".join(failures))
    sys.exit(1)
else:
    print(f"All {len(MODULES)} modules imported successfully.")
    sys.exit(0)
