import datetime
import json
import logging
from pathlib import Path

from rich.console import Console
from rich.panel import Panel

from src.config import OUTPUT_DIR

logger = logging.getLogger(__name__)
console = Console()


class Trace:
    """Records every agent step for auditability and saves structured + markdown traces."""

    def __init__(self, patient_id: str) -> None:
        self.patient_id = patient_id
        self.steps: list[dict] = []
        self.start_time = datetime.datetime.now()

    def log_step(
        self,
        step: int,
        reasoning: str,
        action: str,
        inputs: dict,
        result: dict,
        next_decision: str,
    ) -> None:
        """Record one agent step and print a rich summary panel to the console."""
        entry = {
            "type": "step",
            "step": step,
            "timestamp": datetime.datetime.now().isoformat(),
            "reasoning": reasoning,
            "action": action,
            "inputs": inputs,
            "result": result,
            "next_decision": next_decision,
        }
        self.steps.append(entry)

        reasoning_preview = (reasoning[:80] + "…") if len(reasoning) > 80 else reasoning
        content = (
            f"[bold]Action:[/bold] {action}\n"
            f"[bold]Reasoning:[/bold] {reasoning_preview}"
        )
        console.print(
            Panel(content, title=f"[bold blue]Step {step}[/bold blue]", border_style="blue")
        )

    def log_decision(self, message: str) -> None:
        """Record a free-text decision note and print it in yellow."""
        entry = {"type": "decision", "message": message}
        self.steps.append(entry)
        console.print(f"[yellow][DECISION] {message}[/yellow]")

    def save(self) -> None:
        """Persist the trace as JSON and markdown under outputs/{patient_id}/."""
        out_dir = OUTPUT_DIR / self.patient_id
        out_dir.mkdir(parents=True, exist_ok=True)

        trace_json = out_dir / "trace.json"
        trace_json.write_text(
            json.dumps(self.steps, indent=2, ensure_ascii=False, default=str),
            encoding="utf-8",
        )
        logger.info("Trace JSON saved to %s", trace_json)

        trace_md = out_dir / "trace.md"
        trace_md.write_text(
            render_markdown_trace(self.steps), encoding="utf-8"
        )
        logger.info("Trace markdown saved to %s", trace_md)


def render_markdown_trace(steps: list) -> str:
    """Convert a list of trace step dicts into a human-readable markdown document."""
    lines: list[str] = ["# Agent Trace\n"]

    for entry in steps:
        entry_type = entry.get("type")

        if entry_type == "step":
            step_num = entry.get("step", "?")
            lines.append(f"## Step {step_num}")
            lines.append(f"**Timestamp:** {entry.get('timestamp', '')}\n")

            lines.append("### Reasoning")
            lines.append(entry.get("reasoning", "") + "\n")

            lines.append("### Action")
            action = entry.get("action", "")
            inputs = entry.get("inputs", {})
            inputs_str = json.dumps(inputs, indent=2, default=str)
            lines.append(f"**Tool:** `{action}`")
            lines.append(f"```json\n{inputs_str}\n```\n")

            lines.append("### Result")
            result = entry.get("result", {})
            result_str = json.dumps(result, indent=2, default=str)
            # Truncate very large results for readability
            if len(result_str) > 800:
                result_str = result_str[:800] + "\n… (truncated)"
            lines.append(f"```json\n{result_str}\n```\n")

            lines.append("### Decision")
            lines.append(entry.get("next_decision", "") + "\n")
            lines.append("---\n")

        elif entry_type == "decision":
            lines.append(f"> **DECISION:** {entry.get('message', '')}\n")

    return "\n".join(lines)
