import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class CorrectionMemory:
    """
    Persistent store of past agent→clinician corrections used to generate
    few-shot hints that steer future agent runs toward reviewer preferences.
    """

    def __init__(self, memory_path: str | Path = "outputs/correction_memory.json") -> None:
        self.memory_path = Path(memory_path)
        self.memories: list[dict] = []

        if self.memory_path.exists():
            try:
                self.memories = json.loads(
                    self.memory_path.read_text(encoding="utf-8")
                )
                logger.info(
                    "CorrectionMemory: loaded %d entries from %s",
                    len(self.memories),
                    self.memory_path,
                )
            except (json.JSONDecodeError, OSError) as exc:
                logger.warning(
                    "CorrectionMemory: could not load %s (%s) — starting fresh.",
                    self.memory_path,
                    exc,
                )

    def add(
        self,
        field: str,
        agent_value: str,
        edited_value: str,
        reward: float,
    ) -> None:
        """Record a correction and immediately persist it."""
        entry = {
            "field": field,
            "agent": agent_value,
            "edited": edited_value,
            "reward": reward,
        }
        self.memories.append(entry)
        self.save()
        logger.debug(
            "CorrectionMemory: added correction for field '%s' (reward=%.3f).",
            field,
            reward,
        )

    def get_hints(self, field: str, top_n: int = 3) -> str:
        """
        Return a formatted string of the top_n past corrections for a field,
        sorted by reward descending so the agent learns from the best examples.
        """
        relevant = [m for m in self.memories if m.get("field") == field]
        if not relevant:
            return ""

        relevant.sort(key=lambda m: m.get("reward", 0.0), reverse=True)
        top = relevant[:top_n]

        lines = [
            f"Past correction for {field}: "
            f"agent wrote '{entry['agent']}', "
            f"clinician changed to '{entry['edited']}'"
            for entry in top
        ]
        return "\n".join(lines)

    def save(self) -> None:
        """Persist all memories to the JSON file."""
        self.memory_path.parent.mkdir(parents=True, exist_ok=True)
        self.memory_path.write_text(
            json.dumps(self.memories, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        logger.debug("CorrectionMemory: saved %d entries to %s", len(self.memories), self.memory_path)
