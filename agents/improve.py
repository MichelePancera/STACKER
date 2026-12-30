"""
Improve: one press on a question, or on several, and the app looks for what could be better and puts right what the
person leaves ticked (Michele, 2026-12-29: "for every question there could be an improve button. And if there are
improvements to make, it makes them, for batches too").

It is Analyze seen from a question instead of from a bank, so it IS an analysis (agents/analysis_run.py), on the same
page, with three differences:
- WHAT IT READS is each question as it stands now: its draft when it has one, else the bank's. Analyze reads the bank.
- WHAT IT DOES is what one question needs: STACK's checks, the AI's answers right and wrong, every variant. No groups,
  nothing on what a set is missing. What it finds arrives already ticked: the person takes away what they don't want.
- THE PLAN. A question written by Quick, or brought in from Moodle, has none, so nobody can carry on with it as with a
  Careful one. A plan is written from the question as it is after the changes, and saved with it in the same draft. A
  plan that was there is brought up to date with what changed.

CONTRACT
- begin(bank, files) -> the run's name: `files` as the bank names them ("Unit/q/q.xml"). AnalyzeError in words.
- wanted(state) -> the paths a plan will be written for; choose_plan(run, path, on) ticks one or takes it away.
- tick(run): everything found and not decided yet is ticked. Called as each part ends; never over the person's own word, and never
  what would change the question itself (changes_the_question): that is asked for, not taken away.
- plan_for(xml) -> a question's plan, written from it: one call. ValueError in words when the AI's answer isn't one.
- kept_true(plan, before, after) -> the plan after a change, or "" when it still holds.
"""

import os
import re
from typing import Optional

from agents import bank_analysis
from agents.bank_analysis import AnalyzeError

MOST = 40       # a press on a whole bank belongs to Analyze, which looks at it as a set
PLAN = "PLAN"   # what the page's tick on "write its plan" names, beside the findings' F1, F2...
WRITE, LATER, DONE = "write", "later", "done"


def run_path(file: str, layout: str) -> str:
    """The run's name of a question's file: "Unit/q/q.xml" is Unit/q in a bank with a folder per question."""
    path = file.replace("\\", "/").removesuffix(".xml")
    parts = path.split("/")
    return "/".join(parts[:-1]) if layout == "native" and len(parts) > 1 and parts[-1] == parts[-2] else path


def begin(bank: str, files: list) -> str:
    from agents import analysis_run
    from agents.human_edit import save_targets_for_questions
    from agents.question_bank import read_plan_at
    from agents.question_banks import resolve_bank
    files = list(dict.fromkeys(f for f in files if f))
    if not files:
        raise AnalyzeError("Choose at least one question.")
    if len(files) > MOST:
        raise AnalyzeError(f"That is {len(files)} questions: improve up to {MOST} at a time. To see how a whole bank stands first, use Analyze.")
    info, given, plans, drafts = resolve_bank(bank), [], {}, []
    places = save_targets_for_questions(files, bank_root=info.path, layout=info.layout)
    for file in files:
        place = places[file][0]
        if not place.current_xml.strip():
            raise AnalyzeError(f"'{file}' isn't written yet: there is nothing to improve.")
        path = run_path(file, info.layout)
        given.append((path, place.current_xml, file))
        if place.branch_name:
            drafts.append(path)
        if not read_plan_at(info.path, info.layout, file, place.branch_name, fetch=False).strip():
            plans[path] = WRITE
    return analysis_run.begin(bank, ai=True, given=given, improve={"plans": plans, "drafts": drafts})


def wanted(state: dict) -> list:
    return [path for path, how in (state.get("improve") or {}).get("plans", {}).items() if how == WRITE]


def choose_plan(run: str, path: str, on: bool) -> None:
    _plan_is(run, path, WRITE if on else LATER)


def plan_done(run: str, path: str) -> None:
    _plan_is(run, path, DONE)


def _plan_is(run: str, path: str, how: str) -> None:
    from agents import analysis_run
    folder, _ = bank_analysis._load(run)

    def change(state: dict) -> None:
        plans = (state.get("improve") or {}).get("plans", {})
        if path not in plans:
            raise AnalyzeError("That question has its plan already.")
        plans[path] = how
    analysis_run._keep(folder, change)


# What can only be answered by changing what students are asked. Ticked by itself, a lecturer got other numbers and "in lowest terms" in a
# question they liked as it was (tester T29, 2026-12-29).
_OF_THE_QUESTION = ("randomisation changes the outcome", "one step a part", "clear wording")


def changes_the_question(finding: dict) -> bool:
    return any(rule in finding["kind"].lower() for rule in _OF_THE_QUESTION)


def tick(run: str) -> None:
    folder, _ = bank_analysis._load(run)
    decided = {(d["finding"], d["path"]) for d in bank_analysis._jsonl(os.path.join(folder, "decisions.jsonl"))}
    # Asked for ideas, the reader has one for every question: on one that already teaches its point they are listed, not ticked,
    # or no question would ever have nothing to improve.
    # Those known to need it, not those not known to be good: a question read between this line and the findings below was ticked
    # though it was good, one time in a hundred (2026-12-30).
    needs = {r["path"] for r in bank_analysis._jsonl(os.path.join(folder, "review.jsonl")) if (r.get("quality") or 0) < 4}
    for finding in bank_analysis.findings(run):
        if finding["track"] not in ("check", "tried", "teaching"):
            continue   # "checks understanding: partly" is a remark, and what nobody checked ("model") is the person's to tick (T29, 2026-12-30)
        if changes_the_question(finding):
            continue
        for path in finding["paths"]:
            if (finding["id"], path) not in decided and (path in needs or not finding["kind"].startswith("teaching: ")):
                bank_analysis.decide(run, finding["id"], path, "batch")


# --- the plan ----------------------------------------------------------------------------------------------------

def plan_for(xml: str, ask=None) -> str:
    from agents.description_keeper import AGENT
    from agents.human_edit import fields_text_from_xml
    from agents.question_description import DESCRIBE, description_in
    ask, fields, problem = ask or bank_analysis.ask_agent, fields_text_from_xml(xml), ""
    for _ in range(2):
        reply = ask(AGENT, DESCRIBE, "THE QUESTION:\n" + bank_analysis._as_model_reads(xml)
                    + (f"\n\nYour last answer can't be used: {problem}. Write it again, whole." if problem else ""))
        # Haiku sometimes sets the names in bold, or as headings: the same sections.
        reply = re.sub(r"^[ \t]*(?:#+[ \t]*)?\*{0,2}([A-Z][A-Z ]+)(?::\*\*|\*\*:|:)", r"\1:", reply, flags=re.M)
        try:
            return description_in(reply, fields, stop=r"^===")
        except ValueError as wrong:
            problem = str(wrong)
    raise ValueError("its plan couldn't be written")


def kept_true(plan: str, before: str, after: str, ask=None) -> str:
    from agents import description_keeper
    change = description_keeper.question_change(before, after)
    proposal = description_keeper.proposal_from(plan, (ask or description_keeper.ask_model)(plan, change))
    return proposal.description if proposal.state == "change" else ""


def plan_after(run: str, bank, path: str, file: str, branch: Optional[str], before: str, after: str) -> tuple:
    """(the plan to save with the question, or "", what its line says of it). A plan that can't be written never holds back the change."""
    from agents import analysis_run
    from agents.question_bank import read_plan_at
    folder, _ = bank_analysis._load(run)
    state = analysis_run._state(folder)
    if not state.get("improve"):
        return "", ""
    try:
        if path in wanted(state):
            return plan_for(after), "Its plan is written"
        there = read_plan_at(bank.path, bank.layout, file, branch)
        if there.strip() and before != after:
            new = kept_true(there, before, after)
            return new, "Its plan is up to date" if new else ""
    except Exception as problem:  # noqa: BLE001 - the change is good without it, and the line says so
        from agents.run_status import reason_in_words
        return "", f"Not its plan: {reason_in_words(problem)}"
    return "", ""
