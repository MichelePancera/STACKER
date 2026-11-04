"""
Run one experiment: ask the Author agent to produce a STACK question about a
topic, print the result, save it into experiments/ so we can look back at it
and compare later, and log its token usage and cost.

This is a throwaway/experimental script, not the real pipeline yet — see
PROJECT_LOG.md for why we're building things this way (small experiments
first, real pipeline once we've learned what actually works).

Run it from the project root (costs real money):
    python scripts/run_experiment.py
"""

import datetime
import os
import sys
import time

# This script lives in scripts/, one level below the project root: put the
# root on the import path so `from agents ...` works when it's run as
# `python scripts/run_experiment.py`.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from agents.author import write_question  # noqa: E402
from agents.backend_router import build_backend  # noqa: E402
from agents.usage_log import log_run  # noqa: E402


def main():
    topic = (
        "Find the intersection point of two lines in a plane. There are two "
        "cases: the lines intersect at a single point, or the lines are "
        "parallel (no intersection). Randomize between these two cases so "
        "that the parallel case occurs about 1 in 4 times (25% probability) "
        "and the intersecting case occurs the rest of the time. Include a "
        "PRT that gives separate, appropriate feedback for each of the two "
        "cases."
    )

    # Whatever the Author runs at in the real pipeline — asked for by name,
    # so this can no longer drift from it (agents/agent_settings.py), and via
    # build_backend so it follows the Author onto a DeepSeek model too if one
    # is selected (agents/backend_router.py).
    backend = build_backend(agent_name="author")
    start_time = time.time()
    response = write_question(backend, topic)
    duration_seconds = time.time() - start_time

    if response.hit_tool_round_limit:
        print(
            "*** WARNING: the agent ran out of allowed reference lookups and had "
            "to give its best answer without finishing them — review this one "
            "more carefully than usual. ***\n"
        )

    print(response.text)

    # Save the output so we can compare experiments later.
    experiments_dir = os.path.join(PROJECT_ROOT, "experiments")
    os.makedirs(experiments_dir, exist_ok=True)

    # write_question() now returns Author's structured FIELDS text, not XML
    # (see the 2026-07-17 role reshape) — saved as .txt to
    # not misrepresent what this actually is.
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{timestamp}_author_two_lines_intersecting.txt"
    filepath = os.path.join(experiments_dir, filename)

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(response.text)

    print(f"\nSaved to: {filepath}")

    # Log token usage and cost for this run - see experiments/usage_log.csv
    cost_usd = log_run(topic, response, duration_seconds)
    print(
        f"Usage: model={response.model}, "
        f"input_tokens={response.input_tokens}, "
        f"output_tokens={response.output_tokens}, "
        f"cache_creation_input_tokens={response.cache_creation_input_tokens}, "
        f"cache_read_input_tokens={response.cache_read_input_tokens}, "
        f"duration_seconds={duration_seconds:.1f}, "
        f"tool_calls={response.tool_calls}, "
        f"cost=${cost_usd:.6f}"
    )


if __name__ == "__main__":
    main()
