"""
What the person chose in an analysis, put right at once (Michele, 2026-12-29: "analyze gives a report and possibly
corresponding actions"). Beside the handover to a batch (agents/analysis_handover.py: an issue, a Planner and a build
each), this is Quick's road for the same list: each question changed as asked and nothing else, a missing one
written, a few at a time, all in ONE draft that is read one after the other and added to the bank with one click.
No issue is made, and nothing goes into the bank.

THE SECOND LOOK. A finding that began with an answer STACK marked wrongly is checked with that same answer on the
changed question: the page says "(x+2)^2 no longer gets full marks", not only "changed". When it still does, the
Author gets it back once, and if it still does the finding stays chosen: never told as put right (tester T29, 2026-12-29).

WHAT THE PERSON SAID NO TO. The same fault can sit in two findings, one ticked and one taken away: the Author is told what was
taken away, and the code looks at the words those findings quote from the question: gone, they are asked back once, then said.

THE QUESTION ITSELF STAYS: its words, its numbers and its right answer, unless a chosen line asks for just that. Changed all the
same (sometimes a fault needs it), the page says so, and shows every change without being asked.

THE PLAN. In an Improve run (agents/improve.py) each question's plan goes with its change, and a question with nothing to
change but no plan gets the plan alone.

CONTRACT: fix(run, bank) starts it for what is chosen now (an AnalyzeError in words when nothing is); alive(run);
stop(run): the questions being written are finished, no other is started; view(run) -> {"running", "branch",
"items": [{key, path, file, title, new, state, said, checked, changes}]}. A question fixed gets the decision "fixed", so it
leaves the list of what is chosen; one that failed stays chosen and says why. The list itself is agents/written_list.py.
"""

import dataclasses
import os
import re
import threading

from agents import bank_analysis, improve
from agents.bank_analysis import AnalyzeError
from agents.written_list import WrittenList

FILE = "fixes.json"
_list = WrittenList(FILE, "analysis")
alive, stop = _list.alive, _list.stop


def view(run: str) -> dict:
    folder, _ = bank_analysis._load(run)
    return _list.view(run, folder)


def fix(run: str, bank) -> None:
    from agents import analysis_handover
    folder, info = bank_analysis._load(run)
    cannot = analysis_handover.can_hand_over(info)
    if cannot:
        raise AnalyzeError(cannot)
    items = {_key(item): item for item in analysis_handover.fix_items(run)}
    for path in improve.wanted(_state(folder)):   # nothing to change in it, but it has no plan yet
        items.setdefault(path, {"kind": "plan", "path": path, "title": "", "what": []})
    if not items:
        raise AnalyzeError("Nothing is chosen yet: tick what should be put right.")
    saving, draft = threading.Lock(), []

    def one(line: dict) -> dict:
        item = items[line["key"]]
        return {"new": _write, "plan": _only_plan}.get(item["kind"], _change)(run, folder, bank, item, saving, draft)
    _list.start(run, folder, [_listed(item, info) for item in items.values()], one)


def _state(folder: str) -> dict:
    from agents.analysis_run import _state as kept
    return kept(folder)


def _key(item: dict) -> str:
    return item["id"] if item["kind"] == "new" else item["path"]


def _listed(item: dict, info: dict) -> dict:
    from agents.analysis_run import question_file, question_title
    new = item["kind"] == "new"
    return {"key": _key(item), "path": "" if new else item["path"], "file": "" if new else question_file(item["path"], info), "new": new,
            "title": item["title"].removeprefix("New: ") if new else question_title(info, item["path"])}


# --- one question -------------------------------------------------------------------------------------------------

def _tries(folder: str, path: str) -> list:
    """The answers STACK marked as the reader says it shouldn't, on this question."""
    for reading in bank_analysis._jsonl(os.path.join(folder, "review.jsonl")):
        if reading["path"] == path:
            return [t for t in reading.get("tries", []) if t.get("finding")]
    return []


def _now_true(what: list) -> list:
    """What a fix that passed STACK's checks settles, from the kinds of finding it was asked to put right."""
    said = {"the model answer doesn't get full marks": "The model answer gets full marks now",
            "its own test cases fail": "Its own test cases pass now", "doesn't run in STACK": "It runs in STACK now",
            "the syntax hint is itself a right answer": "The hint no longer gives the answer away"}
    return [said[kind] for kind in dict.fromkeys(line.split(":", 1)[0] for line in what) if kind in said] or ["Changed, and STACK's checks pass"]


def _typed(tried: dict) -> str:
    return ", ".join(tried.get("typed") or [value for _, value in tried["answers"]])


def _second_look(xml: str, tries: list) -> tuple:
    """(what the page says of each answer tried again, the ones still marked wrongly)."""
    from agents import guide_work
    if not tries:
        return [], []
    asked = [{"answers": [tuple(pair) for pair in t["answers"]], "expected": t["expected"], "why": t.get("why", "")} for t in tries]
    said, still = [], []
    for before, now in zip(tries, bank_analysis.try_answers(xml, asked, guide_work._client())):
        if now["outcome"].startswith("not graded"):
            continue
        if now["finding"]:
            still.append(now)
        else:
            said.append({"a wrong answer gets full marks": f"{_typed(before)} no longer gets full marks",
                         "a wrong answer gets no feedback": f"{_typed(before)} now gets feedback",
                         "a right answer is marked wrong": f"{_typed(before)} now gets full marks",
                         "a right answer is refused as invalid": f"{_typed(before)} is accepted now"}
                        .get(before["finding"], f"{_typed(before)} is marked as it should be"))
    return said, still


# Under the first of these a wrong answer that EQUALS the right one is a matter of its form, which AlgEquiv can't see. Haiku's
# own invention, is(equal(ans1 - expand(ans1), 0)), is always true (tester T29, 2026-12-29).
_OF_FORM = ("If that answer is equal to the right one, its form is what is wrong: keep the node that compares the values, and where it is "
            "true go to a node with STACK's own test of the form: Expanded, FacForm, LowestTerms or EqualComAss. Never write a test of the "
            "form yourself in the feedback variables: is(equal(...)) can't see one.")


_STAYS = ("What students are asked stays as it is: the question's words, its numbers and its right answer. Change marking, feedback, worked solution, "
          "hints and tests around it. Only where a line above asks for other words or other numbers, change those, and no more: to rule out a value, "
          "leave that value out.")
# When all that was ticked is feedback: "name the mistake; consider a non-integer c" brought other numbers and another sentence, and
# the lecturer threw the whole draft away (tester T29, 2026-12-31).
_STAYS_WHOLE = ("What students are asked stays exactly as it is: the question's words, its numbers and its right answer, also where a line above "
                "suggests others. Change marking, feedback, worked solution, hints and tests around it.")


def _feedback_only(what: list) -> bool:
    return all(line.startswith(("teaching: ", "a wrong answer gets no feedback", bank_analysis.COINCIDES))
               and not improve.changes_the_question({"kind": line.removeprefix("teaching: ").split(":", 1)[0]}) for line in what)


def _itself(changes: dict) -> list:
    """What of the question itself changed, in words: what students read (not its boxes), the values it draws, its right answer."""
    def lines(name: str, sign: str) -> list:
        return [text for part in changes.get("parts", []) if part["name"].lower().startswith(name) for how, text in part["lines"] if how == sign]

    def words(sign: str) -> str:
        return " ".join(re.sub(r"\[\[[^\]]*\]\]|<[^>]*>", " ", " ".join(lines("question text", sign))).split())

    def values(sign: str) -> dict:
        return dict(re.findall(r"(\w+)\s*:\s*([^;$]+)", " ".join(lines("question variables", sign))))
    before, now = values("-"), values("+")
    return (["what students read"] if words("-") != words("+") else []) + (["its numbers"] if any("".join(now.get(name, "").split()) != "".join(value.split())
                                                                                                 for name, value in before.items()) else [])


_HINT = re.compile(r"\s*\[\[hint\b[^\]]*\]\].*?\[\[/hint\]\]", re.S)


def _no_hint_unasked(old: str, new: str, what: list) -> str:
    """Without the hint button nobody ticked: "names the mistake" brought one that gave the method away (tester T29, 2026-12-30)."""
    return new if "[[hint" in old or any("hint" in line.lower() for line in what) else _HINT.sub("", new)


def _declined(run: str, path: str) -> list:
    """The findings on this question that the person took away or said are fine: [(its line, the words it quotes)]."""
    folder, _ = bank_analysis._load(run)
    latest = {(d["finding"], d["path"]): d["choice"] for d in bank_analysis._jsonl(os.path.join(folder, "decisions.jsonl"))}
    found = []
    for finding in bank_analysis.findings(run):
        if latest.get((finding["id"], path)) not in ("later", "skipped", "not_for_this_course"):
            continue
        detail = " ".join(((finding.get("details") or {}).get(path) or finding.get("detail") or "").split())
        quoted = re.match(r'"(.{4,}?)": ', detail)
        found.append((f"{finding['kind']}: {detail[:400]}", quoted.group(1) if quoted else ""))
    return found


def _taken_out(declined: list, old: str, new: str) -> list:
    """The declined findings whose quoted words were in the question and are there no more."""
    flat = [" ".join(text.split()) for text in (old, new)]
    return [(line, words) for line, words in declined if words and words in flat[0] and words not in flat[1]]


def _change(run: str, folder: str, bank, item: dict, saving, draft: list) -> dict:
    from agents import guide_work
    from agents.human_edit import describe_fields_change, fields_text_from_xml
    from agents.version_changes import changes
    from agents.qtest_observation import with_tests_of
    from agents.analysis_run import question_file, question_title
    _, info = bank_analysis._load(run)
    path = question_file(item["path"], info)
    place = guide_work._place_to_change(path, {}, bank)
    request = ("An analysis found this in the question. Put each right:\n" + "\n".join(f"- {line}" for line in item["what"])
               + "\nWhere one is a matter of taste, or already right, leave it as it is.")
    if any(line.startswith("a wrong answer gets full marks") for line in item["what"]):
        request += "\n" + _OF_FORM
    whole = _feedback_only(item["what"])
    request += "\n\n" + (_STAYS_WHOLE if whole else _STAYS)
    declined = _declined(run, item["path"])
    if declined:
        request += ("\n\nThe teacher said NO to these: leave what they are about exactly as it is, even where a line above names it too:\n"
                    + "\n".join(f"- {line}" for line, _ in declined))
    title, old = question_title(info, item["path"]), place.current_xml
    result = guide_work._written(request, bank, title, old, only_that=True)
    if not result.succeeded:
        raise ValueError(guide_work.not_written_plainly(result))
    chosen = {line.split(":", 1)[0] for line in item["what"]}
    tries = [t for t in _tries(folder, item["path"]) if t["finding"] in chosen]
    said, still = _second_look(result.final_xml, tries)
    fields = fields_text_from_xml(old)
    taken = _taken_out(declined, fields, fields_text_from_xml(result.final_xml))
    touched = _itself(changes(old, result.final_xml)) if whole else []
    if still or taken or touched:
        back = "\n\nChanged once already, but"
        if still:
            back += " STACK still marks these as before:\n" + "\n".join(f"- {t['finding']}: {t['outcome']}" for t in still)
        if taken:
            back += ("\n\nAnd" if still else "") + " these were to stay as they were. Put them back word for word:\n" + "\n".join(f"- {words}" for _, words in taken)
        if touched:
            back += ("\n\nAnd" if still or taken else "") + f" {' and '.join(touched)} changed, and nobody asked for that. Put it back as it was before."
        again = guide_work._written(request + back, bank, title, result.final_xml, only_that=True)
        if again.succeeded:
            said_again, still_again = _second_look(again.final_xml, tries)
            taken_again = _taken_out(declined, fields, fields_text_from_xml(again.final_xml))
            touched_again = _itself(changes(old, again.final_xml)) if whole else []
            if len(still_again) + len(taken_again) + len(touched_again) < len(still) + len(taken) + len(touched):
                result, said, still, taken = again, said_again, still_again, taken_again
    result.final_xml = _no_hint_unasked(old, result.final_xml, item["what"])
    if not describe_fields_change(fields_text_from_xml(old), fields_text_from_xml(result.final_xml)):
        raise ValueError("The AI found nothing to change in it. Look at it yourself, or say it is fine.")
    # A test for each answer put right: the author is asked to add none, and an expert looked for them (T29, 2026-12-30).
    open_still = [t["answers"] for t in still]
    result.final_xml, tests = with_tests_of(result.final_xml, [t["answers"] for t in tries if t["answers"] not in open_still], guide_work._client())
    if tests:
        said = [*said, f"{tests} question test{'' if tests == 1 else 's'} added, for the answers above"]
    plan, of_plan = improve.plan_after(run, bank, item["path"], path, place.branch_name, old, result.final_xml)
    branch = _save(folder, bank, path, result.final_xml, place, ("Improved: " if _state(folder).get("improve") else "Put right after the analysis: ") + title,
                   saving, draft, plan)
    if plan and item["path"] in improve.wanted(_state(folder)):
        improve.plan_done(run, item["path"])
    not_yet = {t["finding"] for t in still}
    kinds = {finding["id"]: finding["kind"] for finding in bank_analysis.findings(run)}
    for finding in _findings_chosen(run, item["path"]):
        if kinds.get(finding) not in not_yet:
            bank_analysis.decide(run, finding, item["path"], "fixed")
    alas = [f"NOT put right: {_typed(t)} is still marked as before" for t in still] + [f"You said no to changing “{words}”, and it changed all the same" for _, words in taken]
    different = changes(old, result.final_xml)
    alas += ["The question itself changed too: " + " and ".join(itself)] if (itself := _itself(different)) else []
    return {"said": "; ".join(alas) + (". Look at it before you add it" if alas else ""), "checked": (said or ([] if still else _now_true(item["what"]))) + ([of_plan] if of_plan else []),
            "file": path, "branch": branch, "changes": different}


def _only_plan(run: str, folder: str, bank, item: dict, saving, draft: list) -> dict:
    """A question with nothing to put right, but no plan: the plan alone, written from it."""
    from agents import guide_work
    from agents.analysis_run import question_file, question_title
    _, info = bank_analysis._load(run)
    path = question_file(item["path"], info)
    place = guide_work._place_to_change(path, {}, bank)
    plan = improve.plan_for(place.current_xml)
    branch = _save(folder, bank, path, place.current_xml, place, "Its plan, written from it: " + question_title(info, item["path"]), saving, draft, plan)
    improve.plan_done(run, item["path"])
    return {"said": "", "checked": ["Its plan is written; the question is as it was"], "file": path, "branch": branch}


def _write(run: str, folder: str, bank, item: dict, saving, draft: list) -> dict:
    from agents import guide_work
    from agents.human_edit import SaveTarget
    from agents.new_question import file_name_for, save_path_for
    from agents.question_bank import reserved_new_question_path
    from agents.question_settings import apply_settings
    title = item["title"].removeprefix("New: ")
    request = "\n".join(filter(None, [item["request"], item["why"] and f"Why the set needs it: {item['why']}", _like_the_set(run)]))
    result = guide_work._written(request, bank, title)
    if not result.succeeded:
        raise ValueError(guide_work.not_written_plainly(result))
    xml = apply_settings(result.final_xml, f"NAME: {' '.join(title.split())}")
    category = _category(run, folder, item["group"])
    with reserved_new_question_path(save_path_for(category, file_name_for(title, set())), bank_root=bank.path, layout=bank.layout) as path:
        branch = _save(folder, bank, path, xml, SaveTarget(branch_name=None, current_xml=""), f"Written after the analysis: {title}", saving, draft)
    bank_analysis.decide(run, item["id"], "", "fixed")
    return {"said": "", "checked": ["Written, and its own tests pass"], "file": path, "branch": branch}


def _like_the_set(run: str) -> str:
    """One of the set's questions, so that a new one is in its language and wording, not in an example's."""
    from agents.bank_analysis import AnalyzeError
    from agents.human_edit import fields_text_from_xml
    _, info = bank_analysis._load(run)
    for question in info["questions"][:5]:
        try:
            with open(question["xml"], encoding="utf-8", errors="replace") as f:
                fields = fields_text_from_xml(f.read())
        except (OSError, ValueError, AnalyzeError):
            continue
        found = re.search(r"^QUESTIONTEXT:\s*(.+?)(?=^[A-Z][A-Z ]+:|\Z)", fields, re.M | re.S)
        if found:
            return "Write everything the student reads in the language of the set. One of its questions reads:\n" + found.group(1).strip()[:500]
    return ""


def _category(run: str, folder: str, group: str) -> str:
    """Where a missing question goes: the folder its group's questions are in, else the one most of the set is in."""
    _, info = bank_analysis._load(run)
    mine = next((g["paths"] for g in bank_analysis.run_groups(folder) if g["id"] == group), None) or [q["path"] for q in info["questions"]]
    folders = [p.rpartition("/")[0] for p in mine]
    return max(folders, key=folders.count) if folders else ""


def _findings_chosen(run: str, path: str) -> list:
    from agents.analysis_handover import BATCH_CHOICE
    folder, _ = bank_analysis._load(run)
    latest = {(d["finding"], d["path"]): d["choice"] for d in bank_analysis._jsonl(os.path.join(folder, "decisions.jsonl"))}
    return [finding for (finding, where), choice in latest.items() if where == path and choice == BATCH_CHOICE]


def _save(folder: str, bank, path: str, xml: str, place, message: str, saving, draft: list, plan: str = "") -> str:
    """On the draft the question has already, else on the one draft this run's fixes share."""
    from agents import guide_work
    from agents.human_edit import open_session_for_save
    from agents.question_bank import commit_progress
    with saving:
        if place.branch_name:
            session = open_session_for_save(place, path, bank_root=bank.path, layout=bank.layout)
        elif draft:
            session = dataclasses.replace(draft[0], relative_path=path)
        else:
            session = open_session_for_save(place, path, bank_root=bank.path, layout=bank.layout)
        commit_progress(session, path, xml, message[:140], **({"plan_content": plan.rstrip() + "\n"} if plan else {}))
        if not place.branch_name:
            draft[:] = [session]   # it knows its pull request now
            _list.keep(folder, branch=session.branch_name)
        guide_work._saved_in(bank.name)
        return session.branch_name
