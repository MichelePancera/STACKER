"""
Usage log — records every agent call we make: when, what topic, which
model, how many tokens (including cache activity), how long it took, which
on-demand reference files (if any) it fetched, and how much it cost.

WHY THIS FILE EXISTS:
Michele wants to see the cost of every run, in tokens and in dollars, without
having to ask for it each time. This writes one row per run to a plain CSV
file (experiments/usage_log.csv) that can be opened directly in Excel, or
any text editor.
"""

import csv
import datetime
import os

from agents.backend import AgentResponse
from agents.pricing import response_cost_usd

LOG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "experiments",
    "usage_log.csv",
)

COLUMN_NAMES = [
    "timestamp", "topic", "model",
    "input_tokens", "output_tokens",
    "cache_creation_input_tokens", "cache_read_input_tokens",
    "duration_seconds", "tool_calls", "hit_tool_round_limit",
    "cost_usd",
]


def log_run(topic: str, response: AgentResponse, duration_seconds: float = None) -> float:
    """
    Append one row to the usage log for a single agent call, and return the
    cost in USD so the caller can also print it immediately.
    """
    cost_usd = response_cost_usd(response)

    file_already_exists = os.path.exists(LOG_PATH)
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)

    with open(LOG_PATH, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_already_exists:
            writer.writerow(COLUMN_NAMES)
        writer.writerow([
            datetime.datetime.now().isoformat(timespec="seconds"),
            topic,
            response.model,
            response.input_tokens,
            response.output_tokens,
            response.cache_creation_input_tokens,
            response.cache_read_input_tokens,
            f"{duration_seconds:.1f}" if duration_seconds is not None else "",
            "; ".join(response.tool_calls or []),
            response.hit_tool_round_limit,
            f"{cost_usd:.6f}",
        ])

    return cost_usd
