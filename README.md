# Discharge Summary Agent

An agentic pipeline that reads raw patient PDF notes and produces a structured,
cited, clinician-ready discharge summary draft — with a built-in no-fabrication
guardrail, conflict detection, medication reconciliation, and a reward-based
learning loop (Part 2).

---

## 1. Agent Loop Design

The agent runs a `while step < MAX_STEPS` loop (cap: 25 steps) inside
`src/agent.py`. Each iteration follows the same four-phase cycle:

```
┌──────────────────────────────────────────────────────────────┐
│                        AGENT LOOP                            │
│                                                              │
│   ┌─────────┐    action     ┌────────────┐   result          │
│   │ PLANNER │ ────────────► │   TOOLS    │ ──────────┐       │
│   │ (LLM)   │ ◄──────────── │            │           │       │
│   └─────────┘  updated state└────────────┘           │       │
│        │                                             │       │
│        │  finish / step cap                          ▼       │
│        └──────────────────────────────────► ┌──────────────┐ │
│                                             │   VERIFIER   │ │
│                                             │ (citation    │ │
│                                             │  gate)       │ │
│                                             └──────┬───────┘ │
└────────────────────────────────────────────────────┼─────────┘
                                                     │
                                                     ▼
                                          ┌─────────────────────┐
                                          │  DRAFT MARKDOWN     │
                                          │  outputs/{id}/      │
                                          │  draft.md           │
                                          └─────────────────────┘
```

**Planner** (`src/planner.py`): at every step, the LLM receives the full
current state — resolved fields, unresolved fields, conflicts found, step
count — and replies with exactly one JSON action:
`{"why": "...", "tool": "...", "args": {...}}`.

**Available tools:**

| Tool | Purpose |
|---|---|
| `pdf_search(field, query)` | Substring search across all patient PDF pages; returns top-5 evidence snippets |
| `conflict_check(field)` | Asks the LLM whether two evidence excerpts contradict each other |
| `reconcile_meds()` | Diffs admission vs discharge medication lists; flags unexplained stops/changes |
| `drug_interaction(med_list)` | Mock pairwise safety check against a hardcoded interaction dictionary |
| `escalate(reason)` | Records a clinician-review flag in the trace and state |
| `finish` | Terminates the loop cleanly |

After each tool call, `agent.py` applies the result back to the summary
(`apply_evidence`, `apply_conflict`) and updates `state`. The planner then
re-plans based on the new state — fields the previous step resolved are
removed from the "unresolved" list, so the agent naturally works through each
section until `finish` is called or the step cap is hit.

---

## 2. No-Fabrication Guardrail

Clinical AI must never invent facts. This pipeline uses a **two-layer defence**:

**Layer 1 — LLM system prompt** (`src/planner.py`):
The planner prompt opens with non-negotiable rules, including:
> *"You MUST NEVER invent, guess, or assume any clinical fact. If a field has
> no supporting evidence in the provided notes, mark it missing or pending and
> move on — do NOT fill it in."*

This primes the model to prefer `MISSING` over a plausible-but-unsourced value.

**Layer 2 — Verifier gate** (`src/verifier.py`):
After the loop, `verify(summary)` iterates every field marked `OK`. Any field
that is `OK` but has an empty citations list, a blank `doc`, or a page number
≤ 0 is **forcibly downgraded to `MISSING`**, its value is cleared, and a
`flag_note` is written explaining why. This means a hallucinated value — one
that slipped through the LLM prompt — is removed in code before it ever reaches
the output file.

**Output visibility:** every field in the rendered markdown is explicitly
labelled with its status. Unresolved fields appear as:

```
## Principal Diagnosis
**[MISSING — CLINICIAN MUST COMPLETE]**
No source citation found — value removed by verifier. Clinician must fill this field.
```

The document header also carries a bold warning that the output is an
AI-generated draft requiring clinician review before any clinical use.

---

## 3. Failure and Conflict Handling

The pipeline is designed to degrade gracefully rather than crash or silently
produce wrong output.

**LLM call retries** (`src/llm.py`): every call to the Gemini/Groq API is
wrapped with `tenacity.retry` — exponential back-off from 1 s to 8 s, up to
3 attempts. On total failure, `call_llm` returns a safe sentinel
(`{"error": "llm_failed"}`) instead of raising, and logs the error.

**Tool call isolation** (`src/agent.py`): every tool invocation is inside
`try/except`. A crashing tool produces `{"ok": False, "error": "..."}` and the
loop continues to the next step rather than aborting the whole run.

**Safe planner fallback** (`src/planner.py`): if the LLM returns malformed JSON
or an unknown tool name, `plan_next_action` returns
`{"tool": "finish", "args": {}}` — the agent stops cleanly rather than
executing an invalid action.

**Step cap**: if the agent has not called `finish` after 25 steps, the loop
exits with a warning. The verifier still runs and outputs are still saved.

**Conflict detection**: `conflict_check` sends two evidence snippets from
different documents to the LLM and asks whether they disagree. In the provided
test patient data, page 1 (admission note) records a diagnosis of `DKA` while
page 2 (discharge note) records `Gastroenteritis`. The conflict check surfaces
this discrepancy, sets the field to `CONFLICT`, and escalates it for clinician
resolution.

---

## 4. Part 2 — Reward Design and Results

Part 2 (`part2/`) implements a lightweight reward-guided improvement loop
that lets the agent learn from simulated clinician edits without retraining.

**Reward function** (`part2/reward.py`):

- `edit_distance_reward(draft, edited)` — parses both documents into sections
  and computes `difflib.SequenceMatcher.ratio()` per section. A ratio of `1.0`
  means the reviewer left the section unchanged (perfect). A ratio of `0.0`
  means it was completely rewritten. The mean across all sections is the base
  reward.

- `safety_penalty(draft)` — checks the *agent draft* (before editing) for the
  presence of at least one `[MISSING]`, `[PENDING]`, or `[CONFLICT]` marker.
  If no markers exist at all, a penalty of **−0.5** is applied. This is an
  anti-gaming mechanism: without it, an agent could maximise edit-distance
  reward by quietly removing all safety flags and appearing "complete" — which
  would be clinically dangerous.

- `total_reward = edit_distance_reward + safety_penalty`, clipped to `[0, 1]`.

**Correction memory** (`part2/learn.py`): after each reviewer edit, changed
sections are recorded in `outputs/correction_memory.json` via `CorrectionMemory`.
On subsequent runs, `src/planner.py` loads this memory and injects the top-3
past corrections for each unresolved field into the planning prompt as few-shot
examples — steering the agent toward the reviewer's preferences without any
model fine-tuning.

**Improvement curve**: running `python -m part2.evaluate` applies the
`SimulatedReviewer` across multiple iterations and plots reward per iteration.
The chart is saved to `outputs/improvement_curve.png`.

---

## 5. Limitations and Future Work

**Current limitations:**

- **OCR quality**: `pdfplumber` and `pypdf` work well on typed/digital PDFs but
  struggle with scanned or handwritten notes. Pages with very little extracted
  text fall back to `pypdf`, but genuinely handwritten content will produce
  empty or garbled text.

- **Mock drug interactions**: the interaction dictionary in
  `src/tools/drug_interaction.py` covers only ~10 known pairs. It is not a
  substitute for a real pharmacovigilance database (e.g. DrugBank, OpenFDA).

- **Deterministic reviewer**: `SimulatedReviewer` applies fixed rule-based
  edits. A real clinician's corrections would be stochastic, context-dependent,
  and often contradictory across reviewers — the current reward signal cannot
  capture that variance.

- **LLM rate limits**: the free tiers of both Gemini and Groq have low
  request-per-minute quotas that interrupt the agent mid-run on longer documents.

**With more time:**

- Add **Tesseract OCR post-processing** for scanned PDF pages to handle
  handwritten notes.
- Integrate a **real drug interaction API** (OpenFDA or DrugBank) to replace the
  mock checker.
- Implement **human-in-the-loop reward labelling**: present draft/edited pairs
  to real clinicians for scoring instead of relying on the simulated reviewer.
- Once enough `(draft, edited)` pairs are collected (~500+), run **DPO
  (Direct Preference Optimisation)** fine-tuning on an open-source model to
  internalise reviewer preferences at the weights level rather than via prompt
  injection.
- Add a **confidence threshold**: fields where all evidence snippets score below
  a similarity threshold should be automatically routed to `PENDING` rather than
  `OK` to reduce verifier downgrades.

---

## Setup

```bash
git clone <repo-url>
cd discharge-agent

python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt

copy .env.example .env
# Open .env and add your GEMINI_API_KEY (or GROQ_API_KEY if using Groq)

python create_test_data.py          # generates data/patients/test_patient/test_notes.pdf
python test_imports.py              # sanity-check all module imports
python run.py --patient test_patient

# Part 2 evaluation (after at least one run.py output exists):
python -m part2.evaluate
```

Outputs are written to `outputs/{patient_id}/`:
- `draft.md` — the clinician-review draft
- `trace.json` / `trace.md` — full step-by-step agent trace
- `outputs/improvement_curve.png` — Part 2 reward curve
