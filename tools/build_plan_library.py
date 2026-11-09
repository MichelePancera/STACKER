"""
Builds the plan library (agents/plan_library.py) into reference/plans/plan_library.json: a plan for
every question of STACK's library (HELM left out, issue #52) and of the person's own banks.

    python tools/build_plan_library.py                      # code's part only: free, about 30 s
    python tools/build_plan_library.py --words 20 --dry-run # the plan reader's words on 20, scripted: free
    python tools/build_plan_library.py --words 20 --model glm-5.3-flash   # billed: on Michele's go

WHAT IS FREE AND WHAT IS NOT. Code reads every question into its form (the parts, the boxes, what counts
as right, the mistakes, the values drawn): no model. The words (what it tests, what each part asks, what
each mistake means) are one call per question to the plan reader; --words N writes them for N questions
(a sample, spread over the library's topics and the banks), --words all for every one. Entries that
already have words keep them: a second run only adds.
"""

import argparse
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from agents.backend import AgentResponse  # noqa: E402
from agents.plan_library import (LIBRARY_PATH, bank_entries, carry_words, library_entries, load_library,  # noqa: E402
                                 save_library, words_message, write_words)


class _ScriptedReader:
    """--dry-run's plan reader: a goal and a keyword line in its own words, nothing else. Free."""

    def generate(self, **kwargs):
        return AgentResponse(text="GOAL | (scripted) what the question tests\nKEYWORDS | scripted",
                             model="claude-haiku-4-5", input_tokens=0, output_tokens=0,
                             agent_label=kwargs.get("agent_label", ""))


def sample(entries: list, n: int) -> list:
    """`n` entries spread over the topics: one per topic in turn, in a fixed order, so a run can be repeated."""
    by_topic = {}
    for entry in sorted(entries, key=lambda e: e.id):
        by_topic.setdefault(entry.topic or entry.kind, []).append(entry)
    picked, round_number = [], 0
    while len(picked) < n and any(len(group) > round_number for group in by_topic.values()):
        for topic in sorted(by_topic):
            if round_number < len(by_topic[topic]) and len(picked) < n:
                picked.append(by_topic[topic][round_number])
        round_number += 1
    return picked


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--words", default="0", help="how many entries get the plan reader's words: a number or 'all'")
    parser.add_argument("--model", default="", help="the plan reader's model (its recommended one when empty)")
    parser.add_argument("--dry-run", action="store_true", help="a scripted plan reader: free")
    parser.add_argument("--out", default="", help="where to save (the library's own file by default; a dry run's "
                                                    "goes beside it, so scripted words never reach the real one)")
    parser.add_argument("--no-banks", action="store_true", help="leave the person's banks out")
    parser.add_argument("--workers", type=int, default=8, help="plan reader calls at once")
    args = parser.parse_args()
    args.out = args.out or (LIBRARY_PATH.replace(".json", ".dry_run.json") if args.dry_run else LIBRARY_PATH)

    from agents.examples_catalog import library_dir
    source = library_dir()
    started = time.time()
    entries, unreadable = library_entries(source) if source else ([], [])
    if not source:
        print("STACK_SOURCE_DIR is not set in .env: STACK's library left out.")
    if not args.no_banks:
        own, own_unreadable = bank_entries()
        entries += own
        unreadable += own_unreadable
    # Words already written stay (a second run only adds), on what code reads today (carry_words).
    before = load_library(args.out)
    for i, entry in enumerate(entries):
        old = before.get(entry.id)
        if old is not None and old.words:
            entries[i].rows, entries[i].words = carry_words(entry.rows, old.rows), True
    print(f"{len(entries)} plans read by code ({sum(e.kind == 'library' for e in entries)} from STACK's library, "
          f"{sum(e.kind == 'bank' for e in entries)} from the banks), {len(unreadable)} questions unreadable, "
          f"{time.time() - started:.0f} s.")

    wanted = [e for e in entries if not e.words]
    count = len(wanted) if args.words == "all" else int(args.words or 0)
    if count:
        if args.dry_run:
            backend = _ScriptedReader()
        else:
            from agents.backend_router import build_backend
            backend = build_backend(agent_name="plan_reader", model=args.model or None)
        from agents.definitions import agent_prompt
        from agents.pricing import response_cost_usd
        system = agent_prompt("plan_reader")
        spent = 0.0

        lock = threading.Lock()

        def ask(message: str) -> str:
            nonlocal spent
            response = backend.generate(system_prompt=system, user_message=message, agent_label="plan_reader",
                                        strip_code_fence=False)
            with lock:
                spent += response_cost_usd(response) if not args.dry_run else 0.0
            return response.text or ""

        chosen = sample(wanted, count)
        by_id = {e.id: i for i, e in enumerate(entries)}
        written = 0
        # One call per entry, independent: --workers of them at once (1,400 in a row took hours).
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            for new in pool.map(lambda entry: write_words(entry, ask), chosen):
                entries[by_id[new.id]] = new
                written += new.words
        print(f"Words written for {written} of {len(chosen)}; ${spent:.4f}.")
        if chosen and not args.dry_run:
            print("One message the plan reader got, for checking:\n" + words_message(chosen[0])[:1500])
    for entry in entries:
        entry.question = ""   # rebuilt from the sources each time: not stored twice
    save_library(entries, args.out)
    print(f"Saved to {os.path.relpath(args.out, PROJECT_ROOT)}.")


if __name__ == "__main__":
    main()
