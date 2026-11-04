"""
API check log — records every round of the Author <-> STACK API validation
loop: which topic, which round number, whether it passed, and the exact
messages the API gave back.

WHY THIS FILE EXISTS:
Michele asked for every iteration of this loop to be logged, not just
printed and lost, so a failed run can be reviewed afterward. Writes one row
per round to a plain CSV file (experiments/api_check_log.csv). Mirrors
agents/usage_log.py's approach (and the since-deleted review_log.py's); kept separate
since this loop has its own shape (round number, pass/fail, API messages)
that doesn't fit either of those column sets cleanly.
"""

import csv
import datetime
import os

LOG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "experiments",
    "api_check_log.csv",
)

COLUMN_NAMES = ["timestamp", "topic", "round", "passed", "messages"]


def log_check(topic: str, round_number: int, passed: bool, messages: list) -> None:
    """Append one row describing a single round's STACK API check result."""
    file_already_exists = os.path.exists(LOG_PATH)
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)

    with open(LOG_PATH, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_already_exists:
            writer.writerow(COLUMN_NAMES)
        writer.writerow([
            datetime.datetime.now().isoformat(timespec="seconds"),
            topic,
            round_number,
            passed,
            " | ".join(messages),
        ])
