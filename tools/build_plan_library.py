"""
Builds the private index of the plan library (agents/plan_library.py): a plan for every question of the
person's own banks (question_banks.json), on this machine only, in reference/plans/private_index.json
(gitignored). STACK's library is in the open bank's index now (tools/build_open_bank.py, OPEN_BANK_DIR),
and the Planner searches both (load_library()).

    python tools/build_plan_library.py                      # code's part only: free, seconds
    python tools/build_plan_library.py --words-from C:/old/reference/plans/plan_library.json   # free
    python tools/build_plan_library.py --words 20 --dry-run # the plan reader's words on 20, scripted: free
    python tools/build_plan_library.py --words 20 --model glm-5.3-flash   # billed: on Michele's go
    python tools/build_plan_library.py --library --no-banks --out C:/somewhere/library_words.json --words all
                                                            # STACK's library, for the open bank: billed

WHAT IS FREE AND WHAT IS NOT. Code reads every question into its form (the parts, the boxes, what counts
as right, the mistakes, the values drawn): no model. The app does this part by itself whenever a bank
changed (agents/plan_library.py's private_library()), so running it by hand is only needed for the words.
The words (what it tests, what each part asks, what each mistake means) are one call per question to the
plan reader; --words N writes them for N questions (a sample, spread over the banks' topics), --words all
for every one. Words already written stay (a second run only adds): the private index's own, and with
--words-from those of a plan library built before the open bank (2026-11-26), so nothing is paid twice.

THE OPEN BANK'S QUESTIONS. --library adds STACK's library, as before the open bank; its entries belong to
the open bank, so they go to the file --out names (never the private index), to be carried into the open
bank with tools/build_open_bank.py --words-from.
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
from agents.plan_library import (bank_stamps, carry_words, library_entries, load_library, private_banks,  # noqa: E402
                                 private_entries, private_index_path, save_library, save_private_index,
                                 words_message, write_words)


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


def output_path(args) -> str:
    """
    Where the run saves. The private index by default; a dry run's beside it, so scripted words never reach
    the real one; with --library, only the file --out names, since STACK's library is the open bank's.
    """
    private = private_index_path()
    if args.library:
        if not args.out:
            raise SystemExit("--library writes STACK's library's plans, which belong to the open bank: name the "
                             "file with --out (then carry them in with tools/build_open_bank.py --words-from).")
        if os.path.normcase(os.path.abspath(args.out)) == os.path.normcase(os.path.abspath(private)):
            raise SystemExit("--out is the private index, which holds the person's banks only: name another file.")
        return args.out
    if args.dry_run:
        return (args.out or private).replace(".json", ".dry_run.json")
    return args.out or private


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--words", default="0", help="how many entries get the plan reader's words: a number or 'all'")
    parser.add_argument("--model", default="", help="the plan reader's model (its recommended one when empty)")
    parser.add_argument("--dry-run", action="store_true", help="a scripted plan reader: free")
    parser.add_argument("--out", default="", help="where to save (the private index by default; needed with --library)")
    parser.add_argument("--words-from", default="", help="a plan library built before, whose words are carried")
    parser.add_argument("--library", action="store_true", help="STACK's library too (its plans go to --out)")
    parser.add_argument("--no-banks", action="store_true", help="leave the person's banks out (with --library)")
    parser.add_argument("--workers", type=int, default=8, help="plan reader calls at once")
    args = parser.parse_args()
    out = output_path(args)
    private = not args.library

    started = time.time()
    entries, unreadable = [], []
    if args.library:
        from agents.examples_catalog import library_dir
        source = library_dir()
        if source:
            entries, unreadable = library_entries(source)
        else:
            print("STACK_SOURCE_DIR is not set in .env: STACK's library left out.")
    banks = [] if args.no_banks and args.library else private_banks()
    # Words already written stay (a second run only adds), on what code reads today (carry_words): this
    # file's own first, then the older build's.
    before = load_library(out)
    older = load_library(args.words_from) if args.words_from else {}
    own, own_unreadable = private_entries(banks, before, older)
    entries += own
    unreadable += own_unreadable
    for i, entry in enumerate(entries):
        old = before.get(entry.id) or older.get(entry.id)
        if entry.kind == "library" and old is not None and old.words:
            entries[i].rows, entries[i].words = carry_words(entry.rows, old.rows), True
    carried = sum(1 for e in entries if e.words)
    print(f"{len(entries)} plans read by code ({sum(e.kind == 'library' for e in entries)} from STACK's library, "
          f"{sum(e.kind == 'bank' for e in entries)} from {len(banks)} bank(s)), {carried} with words carried, "
          f"{len(unreadable)} questions unreadable, {time.time() - started:.0f} s.")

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
    if private:
        # With what it was built from, so the app doesn't build it again until a bank changes.
        save_private_index(entries, bank_stamps(banks), out)
    else:
        save_library(entries, out)
    print(f"Saved to {out}.")


if __name__ == "__main__":
    main()
