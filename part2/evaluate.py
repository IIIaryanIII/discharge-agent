import json
import logging
from pathlib import Path

try:
    import matplotlib.pyplot as plt
    _MPL_AVAILABLE = True
except ImportError:
    _MPL_AVAILABLE = False

from part2.learn import CorrectionMemory
from part2.reward import section_texts, total_reward
from part2.reviewer import SimulatedReviewer

logger = logging.getLogger(__name__)


def run_evaluation(
    draft_paths: list[Path],
    n_iterations: int = 5,
) -> dict:
    """
    Simulate n_iterations of reviewer editing and reward measurement.
    Returns per-iteration mean rewards and overall improvement.
    """
    reviewer = SimulatedReviewer()
    memory = CorrectionMemory()

    if not draft_paths:
        logger.warning("run_evaluation: no draft paths provided — returning empty results.")
        return {"iterations": [], "before": 0.0, "after": 0.0, "improvement": 0.0}

    iteration_means: list[float] = []

    # Keep the working drafts across iterations so edits accumulate
    working_drafts = {p: p.read_text(encoding="utf-8") for p in draft_paths}

    for iteration in range(n_iterations):
        iteration_rewards: list[float] = []

        for draft_path in draft_paths:
            draft_text = working_drafts[draft_path]
            edited_text = reviewer.edit(draft_text)

            reward = total_reward(draft_text, edited_text)
            iteration_rewards.append(reward)

            # Record per-section corrections into memory
            draft_sections = section_texts(draft_text)
            edited_sections = section_texts(edited_text)

            for section_name, edited_content in edited_sections.items():
                agent_content = draft_sections.get(section_name, "")
                if agent_content.strip() != edited_content.strip():
                    memory.add(
                        field=section_name,
                        agent_value=agent_content[:300],
                        edited_value=edited_content[:300],
                        reward=reward,
                    )

            # Advance: the edited version becomes the draft for the next iteration
            working_drafts[draft_path] = edited_text

        mean_reward = sum(iteration_rewards) / len(iteration_rewards)
        iteration_means.append(mean_reward)
        logger.info(
            "Iteration %d/%d — mean reward: %.4f", iteration + 1, n_iterations, mean_reward
        )

    before = iteration_means[0] if iteration_means else 0.0
    after = iteration_means[-1] if iteration_means else 0.0
    improvement = after - before

    return {
        "iterations": iteration_means,
        "before": before,
        "after": after,
        "improvement": improvement,
    }


def plot_curve(
    results: dict,
    save_path: str = "outputs/improvement_curve.png",
) -> None:
    """Plot reward vs iteration and save to file."""
    if not _MPL_AVAILABLE:
        logger.warning("plot_curve: matplotlib not installed — skipping chart.")
        return

    iterations = results.get("iterations", [])
    if not iterations:
        logger.warning("plot_curve: no iteration data to plot.")
        return

    x = list(range(1, len(iterations) + 1))
    baseline = results.get("before", iterations[0])

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(x, iterations, marker="o", linewidth=2, label="Mean Reward")
    ax.axhline(
        y=baseline,
        color="grey",
        linestyle="--",
        linewidth=1.2,
        label="Baseline",
    )
    ax.set_title("Edit Distance Reward Over Iterations")
    ax.set_xlabel("Iteration")
    ax.set_ylabel("Mean Reward (0 = full rewrite, 1 = perfect)")
    ax.set_ylim(0.0, 1.05)
    ax.set_xticks(x)
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()

    out_path = Path(save_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    logger.info("Improvement curve saved to %s", out_path)


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    outputs_dir = Path("outputs")
    draft_paths = sorted(outputs_dir.glob("*/draft.md"))

    if not draft_paths:
        print("No draft.md files found under outputs/. Run run.py first.")
    else:
        print(f"Found {len(draft_paths)} draft(s): {[str(p) for p in draft_paths]}")

        results = run_evaluation(draft_paths, n_iterations=5)
        plot_curve(results)

        print("\n" + "=" * 50)
        print(f"  Before (iter 1):  {results['before']:.4f}")
        print(f"  After  (iter 5):  {results['after']:.4f}")
        print(f"  Improvement:      {results['improvement']:+.4f}")
        print("=" * 50)
