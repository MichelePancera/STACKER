"""
The Quick bench: Quick, from a teacher's request to a checked question, with nothing written to a bank (2026-12-30,
PROJECT_LOG.md of that day). It runs the same code the app does (agents/guide_work.py), several requests at a time.

    python tools/quick_bench.py OUT_FOLDER --model claude-haiku-5-5
    python tools/quick_bench.py OUT_FOLDER --model claude-sonnet-5-6 --cases Q4,Q5

Billed: 8 to 30 cents a question with Claude Sonnet 5.6, a few with Haiku. Writes each question's .xml and runs.json (calls, cost,
seconds) in OUT_FOLDER. Whether a question is GOOD is a person's reading of its .xml: passing STACK's checks is where that starts.
Careful, on the same requests: tools/planner_bench.py --planner ours --build --review --cases-file tools/planner_bench/quality_cases.json
"""
import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
CASES = os.path.join(ROOT, "tools", "planner_bench", "quality_cases.json")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out")
    parser.add_argument("--model", required=True, help="the model of every assistant, e.g. claude-haiku-5-5")
    parser.add_argument("--cases", default="", help="their ids, e.g. Q1,Q4 (default: all)")
    parser.add_argument("--cases-file", default=CASES)
    parser.add_argument("--at-once", type=int, default=4)
    args = parser.parse_args()

    from dotenv import load_dotenv
    load_dotenv(os.path.join(ROOT, ".env"))
    from agents import agent_settings, close_by, guide_work, question_banks
    from agents.pricing import response_cost_usd

    agent_settings.recommend_only(args.model)
    os.makedirs(args.out, exist_ok=True)
    with open(args.cases_file, encoding="utf-8") as file:
        cases = json.load(file)
    wanted = [i for i in args.cases.split(",") if i]
    cases = [case for case in cases if not wanted or case["id"] in wanted]

    # Every go of the Author on one request, for what it cost: a request sent back is billed again.
    mine, by_the_author = threading.local(), guide_work._by_the_author

    def counted(*given, **named):
        result = by_the_author(*given, **named)
        mine.goes.append(result)
        return result
    guide_work._by_the_author = counted

    def one(case: dict) -> dict:
        mine.goes, began, name = [], time.monotonic(), case["path"].split("/")[-1].replace("_", " ")
        row = {"case": case["id"], "model": args.model}
        try:
            near = close_by.look(name, lambda *_a, **_k: None)
            asked = case["want"] + "\n\nWrite everything the student reads in the language the request asks for, else in English."
            result = guide_work._written(asked + (f"\n\n{near}" if near else ""), question_banks.resolve_bank(case["bank"]), name)
            row.update(ok=result.succeeded, why="" if result.succeeded else str(result.stopped_reason))
            with open(os.path.join(args.out, f"{case['id']}.xml"), "w", encoding="utf-8") as file:
                file.write(result.final_xml or "")
        except Exception as error:   # one request that crashes must not lose the others already paid for
            row.update(ok=False, why=repr(error))
        calls = [turn[0] for go in mine.goes for turn in go.history if turn[0] is not None]
        row.update(calls=len(calls), cost=round(sum(response_cost_usd(call) or 0 for call in calls), 4),
                   seconds=round(time.monotonic() - began))
        print(json.dumps(row), flush=True)
        return row

    with ThreadPoolExecutor(args.at_once) as pool:
        rows = list(pool.map(one, cases))
    with open(os.path.join(args.out, "runs.json"), "w", encoding="utf-8") as file:
        json.dump(rows, file, indent=1)
    print(f"{sum(row['ok'] for row in rows)} of {len(rows)} passed, ${sum(row['cost'] for row in rows):.2f}")


if __name__ == "__main__":
    main()
