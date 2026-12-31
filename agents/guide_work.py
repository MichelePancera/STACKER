"""
What the Guide does with a question itself, straight away (issue #79: "a person can just chat with the Guide and
that is enough"; Michele, 2026-12-28: raise what the assistants in the chats can do). Until now it could only show a
question and hand everything else over: it couldn't say whether a question works, what mark an answer gets, or change
one word of it.

- write_now: a new question, or a change to one, by ONE call to the AI author (its instructions, its model), then
  the build's own free checks and STACK, with at most two more calls to repair what they find. No plan to agree and
  no review: that is the full road (start_new_question), one sentence away. A NEW question is tried by the practice
  students once it is on the screen, in the background (try_afterwards; Michele, 2026-12-28: "answer in seconds, then
  checks"): nobody waits for them, and nobody is told anything but what they found. What passes is saved
  as a draft and shown; it reaches the bank only when the person says so.
- write_several, change_set (agents/several_now.py): a set of new questions, made on its own page (agents/question_set.py).
- put_back: a question as it was before the last change, or as an earlier version of the bank. No AI call.
- check_question, try_answer, show_question: STACK's word on a question, instead of a guess. No AI call.
- check_questions: the same for a category or the whole bank ("which of my questions have problems?"). No AI call.
- bring_in: questions of a Moodle file the person attached, into the bank (agents/bring_in.py); write_now and
  check_questions read that file too. No AI call.
- questions_from: a document they attached or keep in their materials, read into a list of the questions it can give,
  on a page where they tick the ones to make (agents/document_run.py). The reader's calls, in the background.
- change_bank: the bank's description and settings, what its Overview page saves. No AI call.

WHY THE AUTHOR WRITES AND NOT THE GUIDE: the fields format, the house rules and the checks are the Author's; a second
writer would need them all in the Guide's instructions, on every message of every chat, and would drift from them.

WHAT NEVER HAPPENS HERE: nothing goes into the bank; a change STACK doesn't pass is not saved over what was there. A NEW
question that still fails after the last try is kept, as a draft on the screen that says what is wrong (2026-12-29: it was
thrown away, and a lecturer who knows STACK mends in a minute what the AI couldn't); Add to bank refuses it as any other.
"""

import contextlib
import dataclasses
import re
import threading
from types import SimpleNamespace
from typing import Callable, Optional

from agents import several_now
from agents import close_by
from agents.progress_log import emit
from agents.qtest_observation import PARTLY, UNREDUCED

WRITE_NOW, CHECK_QUESTION = "write_now", "check_question"
PUT_BACK = "put_back"
DISCARD_DRAFT = "discard_draft"
CHECK_QUESTIONS, CHANGE_BANK, BRING_IN = "check_questions", "change_bank", "bring_in"
QUESTIONS_FROM = "questions_from"
TOOL_NAMES = frozenset({WRITE_NOW, CHECK_QUESTION, PUT_BACK, DISCARD_DRAFT, CHECK_QUESTIONS, CHANGE_BANK, BRING_IN, QUESTIONS_FROM, several_now.WRITE_SEVERAL, several_now.CHANGE_SET,
                        "try_answer", "show_question"})
AT_ONCE = frozenset({WRITE_NOW})  # writes with no plan: not offered where one is wanted (agents/modes.py)
SETS = frozenset({several_now.WRITE_SEVERAL, several_now.CHANGE_SET})   # not offered where the pipeline builds in its own way
CHECKS_AT_ONCE = 3       # STACK runs on the person's own computer, which they are using
CHECKS_PER_CALL = 60     # about a minute; the rest is said, and checked by calling again
MAX_CALLS = 3  # the Author's rounds: the first, then two on what the checks found
MENDING_CALLS = 2  # of the one go more on what the build lets pass: somebody is waiting

# Why a draft can't be written on now ("" when it can): an assistant is at work on it. Set by the server.
_busy: Callable[[Optional[str]], str] = lambda branch: ""


# A draft was made or changed here: whoever keeps a list of the bank's drafts reads it again. Set by the server.
_saved_in: Callable[[str], None] = lambda bank_name: None


def use_draft_guard(guard: Callable[[Optional[str]], str], saved_in: Optional[Callable[[str], None]] = None) -> None:
    global _busy, _saved_in
    _busy, _saved_in = guard, saved_in or (lambda bank_name: None)


def tools(bank: dict, question_path: dict, user_language: dict) -> list:
    """The four tools; `bank` and `question_path` are the Guide's own schema pieces (agents/concierge.py)."""
    draft = {"type": "string", "description": "An open draft's branch, to look at the draft instead of the bank's version."}
    on = {"bank_name": bank, "relative_path": question_path, "branch_name": draft}
    from_file = {"type": "string", "description": "A Moodle file the user attached: the from_file its line gives."}
    number = {"type": "integer", "description": "With from_file: which of its questions (its number in that line)."}
    seed = {"type": "integer", "description": "Which random variant (optional)."}
    return [
        {"name": WRITE_NOW,
         "description": "Write a new question, or change one, at once: one AI call, checked by STACK, saved as a draft "
                        "and shown to the user in about a minute. Nothing goes into the bank. For a change give "
                        "relative_path; for a new question, category and name; to put right a question of an attached file, "
                        "from_file, category and what is wrong.",
         "input_schema": {"type": "object", "required": ["bank_name"], "properties": {
             "bank_name": bank,
             "request": {"type": "string", "description": "All the user asked, in their words, with what the "
                         "conversation settled and every choice you made for them (level, numbers, what gets marks). "
                         "Leave out only to rename a question: relative_path and name, free."},
             "relative_path": question_path, "branch_name": draft,
             "category": {"type": "string", "description": "For a new question: an existing category, as the bank writes it."},
             "name": {"type": "string", "description": "The question's title, short, as a teacher would give it: for a new "
                      "question, or when the user asks for another or a change makes the old one wrong (a triangle becomes a trapezium)."},
             "from_file": {**from_file, "description": from_file["description"] + " The question starts from that one and is put right as asked. With relative_path "
                           "too: a draft made from that file is begun again from the file."},
             "number": number,
             "user_language": user_language}}},
        *several_now.tools(bank, user_language),
        {"name": PUT_BACK,
         "description": "Undo: put a question back as it was before the last change to it, or as one of the bank's "
                        "earlier versions. Saved as a draft and shown; nothing goes into the bank. Free.",
         "input_schema": {"type": "object", "required": ["bank_name", "relative_path"], "properties": {
             "bank_name": bank, "relative_path": question_path, "branch_name": draft,
             "version": {"type": "integer", "description": "The bank's version to go back to, as the question's page "
                         "numbers them (1 is the first). Leave out for the one before the last change."}}}},
        {"name": DISCARD_DRAFT,
         "description": "Throw a question's draft away for good: the bank keeps its own version. Only when the user asks for that. "
                        "On a draft that holds several new questions, only this one is left out.",
         "input_schema": {"type": "object", "properties": on, "required": ["bank_name", "relative_path"]}},
        {"name": CHECK_QUESTION,
         "description": "Whether a question works: STACK builds it and runs its question tests on several variants. "
                        "Free, no AI. Use it before saying a question is right or wrong.",
         "input_schema": {"type": "object", "properties": on, "required": ["bank_name", "relative_path"]}},
        {"name": CHECK_QUESTIONS,
         "description": "Which questions of a category, or of the whole bank, have problems: STACK builds each and runs "
                        f"its question tests. Free, no AI; about a minute for {CHECKS_PER_CALL}, the most one call checks.",
         "input_schema": {"type": "object", "required": ["bank_name"], "properties": {
             "bank_name": bank,
             "category": {"type": "string", "description": "A category as the bank writes it, its subcategories "
                          "included. Leave out for the whole bank."},
             "from_file": {**from_file, "description": from_file["description"] + " Its questions are checked, not the bank's."},
             "start_at": {"type": "integer", "description": "Which question to start at, when the last call said more are left."}}}},
        {"name": BRING_IN,
         "description": "Add questions of a Moodle file the user attached to the bank, straight away, as they are. Only when "
                        "they asked for them in the bank. One that doesn't work: check_questions, then write_now with from_file.",
         "input_schema": {"type": "object", "required": ["bank_name", "from_file"], "properties": {
             "bank_name": bank, "from_file": from_file,
             "numbers": {"type": "array", "items": {"type": "integer"}, "description": "Which of its questions; leave out for all the STACK ones."},
             "category": {"type": "string", "description": "Where they go; leave out to keep the file's own categories."}}}},
        {"name": QUESTIONS_FROM,
         "description": "Questions from a document of the user's (a sheet, a chapter, notes, a photo): reads it in the background and "
                        "opens a page that fills with the questions it can give, where they tick the ones to make, then get "
                        "a quiz of them. Use it when they want the document's exercises, or questions on what it says.",
         "input_schema": {"type": "object", "required": ["bank_name", "material"], "properties": {
             "bank_name": bank, "material": {"type": "string", "description": 'Its name in their materials, as in [Material "..."].'},
             "wish": {"type": "string", "description": "What they want from it, in their words (\"ten questions on the theory\"). "
                      "Leave out when they want its own exercises."},
             "pages": {"type": "string", "description": "Only these pages, such as 3-5, if they said so."}}}},
        {"name": CHANGE_BANK,
         "description": "The bank's own description and settings, the same for everyone who uses it: read them (give only "
                        "bank_name), or change what the user asked to change. Saved straight away in the bank.",
         "input_schema": {"type": "object", "required": ["bank_name"], "properties": {
             "bank_name": bank,
             "description": {"type": "string", "description": "The whole new description, in Markdown."},
             "stack_version": {"type": "string", "description": "The STACK release on the Moodle its questions go to, such as 4.11.1."},
             "feedback": {"type": "string", "enum": ["next_to_each_answer", "all_after_the_question"]},
             "new_questions": {"type": "string", "enum": ["ask", "private", "community"],
                               "description": "What Add to bank does: ask each time, or always private or community."}}}},
        {"name": "try_answer",
         "description": "What mark and feedback branch STACK gives to a student's answer. Free. Use it before stating "
                        "how a question marks something.",
         "input_schema": {"type": "object", "required": ["bank_name", "relative_path", "answers"], "properties": {
             **on, "seed": seed, "answers": {"type": "object", "additionalProperties": {"type": "string"},
                                             "description": 'Answer box -> what the student types, e.g. {"ans1": "(n+2)^2"}.'}}}},
        {"name": "show_question",
         "description": "The question's text and worked solution as a student sees them on one variant, as text for "
                        "you to read (preview_question shows it to the user). Free.",
         "input_schema": {"type": "object", "required": ["bank_name", "relative_path"], "properties": {**on, "seed": seed}}},
    ]


def _client():
    from agents import editor_store  # the STACK client, where tests and the stand-in put theirs
    return editor_store.StackApiClient()


def _places(relative_path: str, branch_name: str, bank) -> list:
    """Where the question is written now: its open drafts, or the bank (agents/human_edit.py's SaveTarget)."""
    from agents.human_edit import save_targets_for_question
    from agents.question_bank import questions_changed_on_branch
    if branch_name:  # a question's file, named by its folder twice, cost three calls and a minute (2026-12-29)
        with contextlib.suppress(RuntimeError, ValueError, OSError):
            held = questions_changed_on_branch(branch_name, bank_root=bank.path, layout=bank.layout)
            same = [one for one in held if one.rpartition("/")[2] == f"{relative_path}/".rpartition("/")[0].rpartition("/")[2].removesuffix(".xml") + ".xml"]
            if relative_path not in held and len(same) == 1:
                relative_path = same[0]
    places = save_targets_for_question(relative_path, bank_root=bank.path, layout=bank.layout)
    if branch_name:
        chosen = [p for p in places if p.branch_name == branch_name]
        if not chosen:
            raise ValueError(f"'{relative_path}' has no draft on '{branch_name}'. Its drafts: "
                             f"{', '.join(p.branch_name for p in places if p.branch_name) or 'none'}.")
        return chosen
    return places


def has_a_draft(relative_path: str, bank) -> bool:
    with contextlib.suppress(ValueError, RuntimeError):
        return any(place.branch_name and place.current_xml.strip() for place in _places(relative_path, "", bank))
    return False


def _question(tool_input: dict, bank) -> tuple:
    """(the question's XML, where it is in words). ValueError, for the Guide to read, when there is none."""
    path = str(tool_input.get("relative_path") or "").strip()
    if not path:
        raise ValueError("relative_path is needed.")
    from agents.question_bank import read_question_file
    branch = str(tool_input.get("branch_name") or "").strip()
    if not branch:
        with contextlib.suppress(ValueError):
            xml = read_question_file(path, bank_root=bank.path, layout=bank.layout)
            if xml.strip():
                return xml, "in the bank"
    place = _places(path, branch, bank)[0]
    if not place.current_xml.strip():
        raise ValueError(f"'{path}' isn't in this bank, or is still empty. survey_bank lists its questions.")
    return place.current_xml, f"draft '{place.branch_name}'" if place.branch_name else "in the bank"


# How check() begins when STACK never tried the question: nothing is known of it (webapp/server/bring_in_routes.py).
NOT_TRIED = "STACK isn't answering, so it couldn't be checked"


def check(xml: str, client) -> str:
    """STACK's word on the question, for the Guide to pass on."""
    from agents import own_tests
    result = client.check_question(xml)
    if result.connection_error:
        return f"{NOT_TRIED}: {result.connection_error}"
    if not result.passed:
        return "It does NOT pass. STACK says:\n" + "\n".join(f"- {m}" for m in result.messages)
    failing = own_tests.in_words(result)
    if failing:
        return "It builds, but some of its own question tests fail:\n" + "\n".join(f"- {line}" for line in failing)
    return ("It works: it builds, and every one of its question tests ends where it says, on the variants tried."
            + "".join(f"\n- {line}" for line in own_tests.listed(xml)))


def execute(tool_name: str, tool_input: dict, bank) -> str:
    """One call, with its bank resolved. Problems come back as text the Guide reads, never as exceptions."""
    try:
        if tool_name == WRITE_NOW:
            return write_now(tool_input, bank)
        if tool_name == several_now.WRITE_SEVERAL:
            return several_now.write_several(tool_input, bank)
        if tool_name == several_now.CHANGE_SET:
            return several_now.change_set(tool_input, bank)
        if tool_name == PUT_BACK:
            return put_back(tool_input, bank)
        if tool_name == DISCARD_DRAFT:
            return discard_draft(tool_input, bank)
        if tool_name == CHECK_QUESTIONS:
            return check_questions(tool_input, bank)
        if tool_name == BRING_IN:
            return bring_in(tool_input, bank)
        if tool_name == QUESTIONS_FROM:
            return questions_from(tool_input, bank)
        if tool_name == CHANGE_BANK:
            return change_bank(tool_input, bank)
        xml, where = _question(tool_input, bank)
        if tool_name == CHECK_QUESTION:
            return f"({where}) " + check(xml, _client())
        from agents.review_checks import run_review_check
        return f"({where}) " + run_review_check(tool_name, tool_input, lambda: xml, _client())
    except (ValueError, RuntimeError, OSError) as problem:
        return f"Error: {problem}"


def check_questions(tool_input: dict, bank) -> str:
    """STACK's word on every question of a category or the bank: only the ones with a problem are listed."""
    from concurrent.futures import ThreadPoolExecutor
    from agents import bring_in as moodle_file
    from agents.question_bank import read_all_question_files
    from agents.quiz import in_category
    category = str(tool_input.get("category") or "").strip()
    if tool_input.get("from_file"):
        every = {f"{q.number}. {q.name}": q.xml for q in moodle_file.found_in(moodle_file.kept(tool_input["from_file"])) if not q.problem}
        if not every:
            return "The file holds no STACK question: any other type stays in Moodle."
    else:
        every = {path: xml for path, xml in sorted(read_all_question_files(bank_root=bank.path, layout=bank.layout).items())
                 if not category or in_category(path, category, True, bank.layout)}
    if not every:
        return f"Error: no questions in '{category}'. survey_bank lists the categories." if category else "The bank has no questions yet."
    start = max(1, int(tool_input.get("start_at") or 1))
    now = list(every.items())[start - 1:start - 1 + CHECKS_PER_CALL]
    if not now:
        return f"Error: there are only {len(every)} questions."
    emit("concierge", "guide_working", f"Checking {len(now)} question{'s' if len(now) != 1 else ''} with STACK…")
    client = _client()

    def one(xml: str) -> str:
        try:
            return check(xml, client)
        except Exception as problem:  # one broken file never ends the round for the others
            return f"It couldn't be checked: {problem}"
    with ThreadPoolExecutor(CHECKS_AT_ONCE) as pool:
        said = list(pool.map(one, (xml for _, xml in now)))
    bad = [(path, words) for (path, _), words in zip(now, said) if not words.startswith("It works")]
    lines = [f"Checked {len(now)} of {len(every)} questions: {len(now) - len(bad)} work, {len(bad)} don't."]
    lines += [f"\n{path}\n{words}" for path, words in bad]
    if start - 1 + len(now) < len(every):
        lines.append(f"\nNot checked yet: {len(every) - (start - 1 + len(now))}. Go on with start_at {start + len(now)}.")
    return "\n".join(lines)


def bring_in(tool_input: dict, bank) -> str:
    """The attached file's questions into the bank (agents/bring_in.py), and the first of them on screen."""
    from agents import bring_in as moodle_file
    from agents.show_page_tool import execute_show_page
    found = moodle_file.found_in(moodle_file.kept(str(tool_input.get("from_file") or "")))
    numbers = tool_input.get("numbers")
    chosen = [q for q in found if (q.number in numbers if numbers else not q.problem)]
    # One the bank already has isn't made twice: the same is left alone, one corrected in Moodle is its next version.
    here = moodle_file.already_here(chosen, bank)
    chosen = [q for q in chosen if not here.get(q.number, {}).get("same")]
    if not chosen:
        return "Nothing to add: every question of the file is already in the bank, the same as in the file."
    paths = moodle_file.add(chosen, bank, tool_input.get("category"), {number: q["path"] for number, q in here.items()})
    updated = [paths[number] for number in paths if number in here]
    many = f"{len(paths)} question{'s' if len(paths) != 1 else ''}"
    emit("concierge", "bank_changed", f"{many} from your file: in your bank.", bank_name=bank.name, merged=True)
    if len(paths) == 1:
        execute_show_page({"page": "question", "bank_name": bank.name, "relative_path": next(iter(paths.values()))}, "concierge")
    left = [f"{q.number}. {q.name}: {q.problem or ('already in the bank, the same' if q.number in here else 'not chosen')}"
            for q in found if q.number not in paths]
    return (f"Added {many} to the bank, as they were in the file (not checked):\n" + "\n".join(paths.values())
            + ("\nOf these, already in the bank and now at a new version:\n" + "\n".join(updated) if updated else "")
            + ("\nLeft out:\n" + "\n".join(left) if left else ""))


def questions_from(tool_input: dict, bank) -> str:
    """A document's questions, listed on their own page as the reader finds them (agents/document_run.py)."""
    from agents import document_run
    from agents.show_page_tool import execute_show_page
    run = document_run.begin(bank, str(tool_input.get("material") or "").strip(), str(tool_input.get("wish") or "").strip(),
                             str(tool_input.get("pages") or "").strip())
    execute_show_page({"page": "document", "bank_name": bank.name, "run": run}, "concierge")
    return ("The page is open and fills by itself in a few seconds. There they untick what they don't want and press Make the "
            "questions; the quiz is one click after that. Say so in a line; don't list or write the questions yourself.")


def change_bank(tool_input: dict, bank) -> str:
    """The bank's description (its README) and settings, read or changed: what the Overview page saves, by the same code."""
    from agents import bank_overview, bank_settings
    settings = bank_settings.read_settings(bank.path, fetch=True, strict=True)
    wanted = dict(settings)
    release = str(tool_input.get("stack_version") or "").strip()
    if release:
        number = dict(bank_settings.STACK_RELEASES).get(release.lower().removeprefix("stack").strip(), release)
        wanted["stack_version"] = number
    if tool_input.get("feedback"):
        wanted["feedback_placement"] = {"next_to_each_answer": "inline", "all_after_the_question": "end"}[tool_input["feedback"]]
    if tool_input.get("new_questions"):
        wanted["sharing"] = tool_input["new_questions"]
    done = []
    if wanted != settings:
        try:
            settings = bank_settings.save_settings(wanted, bank.path, settings)
        except bank_settings.SettingsChanged as problem:
            raise ValueError(str(problem)) from None
        done.append("settings")
    if str(tool_input.get("description") or "").strip():
        old = bank_overview.read_description(bank.path, fetch=True)
        try:
            bank_overview.save_description(tool_input["description"], bank.path, old)
        except bank_overview.DescriptionChanged as problem:
            raise ValueError(str(problem)) from None
        done.append("description")
    if done:
        emit("concierge", "bank_changed", f"The bank's {' and '.join(done)}: saved.", bank_name=bank.name, merged=True)
    version = settings["stack_version"]
    return (f"{'Saved: the ' + ' and '.join(done) + '. ' if done else ''}Now: STACK version "
            f"{(bank_settings.release_name(version) or version) if version else 'not set'}; feedback "
            f"{'next to each answer' if settings['feedback_placement'] == 'inline' else 'all after the question'}; new questions: "
            f"{settings['sharing']}.\nDescription:\n{bank_overview.read_description(bank.path) or '(none)'}")


@contextlib.contextmanager
def _saying_so(what: str, new: bool = False, name: str = ""):
    """
    While the Author works the chat shows it, as a build is shown: each attempt, STACK's word, the thinking, the
    question as it is written (the page draws one card from guide_working to guide_worked). It was one line, "Still
    on it…", and Michele looked at that for four minutes (2026-12-29). `new`: a new question, which can still be planned first.
    """
    from agents.live_thinking import showing_the_question
    emit("concierge", "guide_working", what, card=True, new=new, name=name)
    try:
        with showing_the_question():
            yield
    finally:
        emit("concierge", "guide_worked", "", console=False)


_changing: set = set()   # (bank name, draft's branch) being changed by the Guide now, for In progress


@contextlib.contextmanager
def _at_work_on(bank, branch: Optional[str]):
    _changing.add((bank.name, branch))
    try:
        yield
    finally:
        _changing.discard((bank.name, branch))


def drafts_being_changed(bank_name: str) -> list:
    """Two drafts, one being changed and one idle, read the same on In progress (T33, 2026-12-30)."""
    return sorted(branch for name, branch in set(_changing) if name == bank_name and branch)


def _place_to_change(path: str, tool_input: dict, bank):
    """The one place where the question is written now and may be changed. ValueError, for the Guide, otherwise."""
    places = _places(path, str(tool_input.get("branch_name") or "").strip(), bank)
    if len(places) > 1:
        raise ValueError("it has several drafts (" + ", ".join(p.branch_name for p in places) + "): ask the user "
                         "which one, then call again with its branch_name.")
    place = places[0]
    if not place.current_xml.strip():
        raise ValueError(f"'{path}' isn't in this bank, or is still empty. For a new question give category and name.")
    refused = _busy(place.branch_name)
    if refused:
        raise ValueError(refused)
    return place


_PUT_BACK_TO = "Put back as it was at "


def put_back(tool_input: dict, bank) -> str:
    path = str(tool_input.get("relative_path") or "").strip()
    if not path:
        raise ValueError("relative_path is needed.")
    branch, which, changed, xml = _back_to(path, _place_to_change(path, tool_input, bank), int(tool_input.get("version") or 0), bank)
    if _bank_holds(path, xml, bank):
        from agents.show_page_tool import execute_show_page
        _saved_in(bank.name)
        execute_show_page({"page": "question", "bank_name": bank.name, "relative_path": path}, "concierge")
        return (f"Done: '{path}' is as the bank has it ({which}), so there is nothing to add: say so in a line. Its draft "
                f"'{branch}' holds nothing new; discard_draft throws it away if they want it gone.\n\nWhat changed:\n{changed}")
    _show(path, branch, xml, bank)
    return (f"Done: '{path}' is back ({which}), on its draft (branch_name '{branch}', for your tools, never for the user), NOT in the bank, and on the user's "
            f"screen. Say so in a line, and that they can add it to the bank.\n\nWhat changed:\n{changed}")


def _bank_holds(path: str, xml: str, bank) -> bool:
    """Whether the bank's own version is this one: "add it to the bank" was said of a draft no different (2026-12-28)."""
    from agents.human_edit import describe_fields_change, fields_text_from_xml
    from agents.question_bank import read_question_file
    try:
        theirs = read_question_file(path, bank_root=bank.path, layout=bank.layout)
        # By its fields: a draft is saved with every element written out, the bank's own file may not be.
        return theirs.strip() == xml.strip() or not describe_fields_change(fields_text_from_xml(theirs), fields_text_from_xml(xml))
    except ValueError:  # not in the bank yet
        return False


def discard_draft(tool_input: dict, bank) -> str:
    """The draft thrown away, as Discard on In progress does it (agents/bank_requests.py)."""
    from agents.bank_requests import discard_draft as throw_away
    from agents.question_bank import derive_question_title, list_question_files, questions_changed_on_branch
    from agents.show_page_tool import execute_show_page
    path = str(tool_input.get("relative_path") or "").strip()
    if not path:
        raise ValueError("relative_path is needed.")
    place = _place_to_change(path, tool_input, bank)
    if not place.branch_name:
        raise ValueError(f"'{path}' has no draft: what the user sees is the bank's version.")
    others = [one for one in questions_changed_on_branch(place.branch_name, bank_root=bank.path, layout=bank.layout) if one != path]
    if others:
        several_now.take_out(place.branch_name, path, bank)
        emit("concierge", "bank_changed", f"“{derive_question_title(path)}” was left out of the draft.", bank_name=bank.name)
        execute_show_page({"page": "question", "bank_name": bank.name, "relative_path": others[0], "draft": True}, "concierge")
        return f"Done: it is left out. Still on the draft, none in the bank: {', '.join(others)}."
    left = throw_away(bank, place.branch_name)
    in_bank = path in list_question_files(bank_root=bank.path, layout=bank.layout)
    emit("concierge", "bank_changed", f"The draft of “{derive_question_title(path)}” was discarded. Your bank wasn't changed.",
         bank_name=bank.name)
    execute_show_page({"page": "question", "bank_name": bank.name, "relative_path": path} if in_bank
                      else {"page": "questions", "bank_name": bank.name}, "concierge")
    return ("Done: the draft is gone; the bank keeps its own version, on the user's screen now." if in_bank else
            "Done: the draft is gone. The question was not in the bank, so nothing of it is left.") + (
            f" Left on GitHub: {'; '.join(left)}." if left else "")


def restore(path: str, version: int, bank) -> str:
    """Restore this version, the question's page (no assistant): the draft's branch. ValueError in words."""
    branch = _back_to(path, _place_to_change(path, {}, bank), version, bank)[0]
    _saved_in(bank.name)
    return branch


def _back_to(path: str, place, wanted: int, bank) -> tuple:
    """(the draft's branch, which version it is, what changed, its XML): the draft holds that version again."""
    from agents.human_edit import describe_fields_change, fields_text_from_xml, open_session_for_save
    from agents.question_bank import commit_progress, list_question_versions, read_version_xml
    versions = list_question_versions(path, bank_root=bank.path, branch_name=place.branch_name, layout=bank.layout, fetch=False)
    in_bank = [v for v in versions if v.ref_label == "main"][::-1]
    if wanted:
        if not 0 < wanted <= len(in_bank):
            raise ValueError(f"the bank has {len(in_bank)} version(s) of it.")
        found, which = in_bank[wanted - 1], f"version {wanted} of the bank"
    else:
        # Undo after undo goes further back, instead of returning to what was just undone.
        at = versions[0].subject.partition(_PUT_BACK_TO)[2][:12] if versions else ""
        start = next((i for i, v in enumerate(versions) if at and v.commit.startswith(at)), 0)
        found = next((v for v in versions[start + 1:]
                      if read_version_xml(v, path, bank_root=bank.path, layout=bank.layout).strip() not in ("", place.current_xml.strip())),
                     None)
        if found is None:
            raise ValueError("there is no earlier version of it to go back to.")
        which = "as it was before the last change"
    xml = read_version_xml(found, path, bank_root=bank.path, layout=bank.layout)
    changed = describe_fields_change(fields_text_from_xml(place.current_xml), fields_text_from_xml(xml))
    if not changed:
        raise ValueError(f"it is the same as {which} already.")
    session = open_session_for_save(place, path, bank_root=bank.path, layout=bank.layout)
    commit_progress(session, path, xml, f"{_PUT_BACK_TO}{found.commit[:12]}")
    return session.branch_name, which, changed, xml


_NO_CATEGORY = {"top", "the top", "top of the bank", "the top of the bank", "none", "no category", "uncategorised", "uncategorized"}


def _category(asked, bank) -> str:
    """
    The category as asked; "" for the pages' own words for no category, "The top of the bank (no category)", unless
    the bank has one so named: a question went into a new folder, Top/ (live try, 2026-12-28).
    """
    from agents.question_bank import list_question_files
    category = str(asked or "").strip()
    plain = re.sub(r"\s*\(no category\)$", "", category, flags=re.IGNORECASE).strip().lower()
    if plain in _NO_CATEGORY and not any(path.lower().startswith(f"{plain}/") for path in
                                         list_question_files(bank_root=bank.path, layout=bank.layout)):
        return ""
    return category


def write_now(tool_input: dict, bank) -> str:
    request = str(tool_input.get("request") or "").strip()
    path = str(tool_input.get("relative_path") or "").strip()
    title = " ".join(str(tool_input.get("name") or "").split())
    if path and title and not request:
        return _rename(title, path, _place_to_change(path, tool_input, bank), bank)
    if not request:
        raise ValueError("request is needed: what the question should ask, or what should change.")
    language = str(tool_input.get("user_language") or "").strip()
    name, theirs = title, ""
    if tool_input.get("from_file"):
        from agents.bring_in import one_of
        question = one_of(str(tool_input["from_file"]), tool_input.get("number"))
        name, theirs = name or question.name, question.xml
    if path:
        return _change(request, path, _place_to_change(path, tool_input, bank), bank, title, theirs)
    if not name:
        raise ValueError("a new question needs a name, a short title.")
    if "_" in name and " " not in name:
        name = name.replace("_", " ")  # a file's name given for a title
    name = name[0].upper() + name[1:]
    return _new(request, name, _category(tool_input.get("category"), bank), language, bank, theirs)


def _failing_tests(result) -> list:
    """The question's own tests that ended elsewhere than they say, in words (the build leaves these to a review)."""
    from agents import own_tests
    return own_tests.in_words(SimpleNamespace(passed=True, observations=result.observations))


def _written(request: str, bank, title: str, old_xml: str = "", only_that: bool = False, usable: Optional[Callable] = None):
    """
    The Author's question. In a build, a test that got another mark than it says is left for the review to settle;
    here there is no review, so the Author gets it back once. The first live tries gave full marks to a wrong sum
    of fractions, and it came out only at "add it" (2026-12-28). So does a slip students would see ("1x^2", "+ -3"),
    which a build only tells the reviewer: the Guide used to find it and start a second change by itself.
    `usable(result)` is called with what passed, before it goes back for those: nobody needs to wait for a touch-up.
    """
    result = _by_the_author(request, bank, title, old_xml, only_that=only_that)
    if result.succeeded and not (only_that and _marking(result.final_xml) == _marking(old_xml)):
        _reduced_by_code(result)
    if not result.succeeded:
        return result
    left = _left_wrong(result, old_xml, only_that)
    if any(left) and usable:
        usable(result)
    start, start_left = result, left
    for go in range(2):
        if not any(start_left):
            break
        again = _by_the_author(f"{request}\n\n" + _what_is_left(*start_left), bank, title, start.final_xml,
                               _how_to_mend(*start_left), only_that, calls=MENDING_CALLS)
        # A failing test taken out mends nothing: "the right value, but not reduced" went so, and 14/72 got full marks
        # (live try, 2026-12-28).
        if not again.succeeded or _own_tests(again.final_xml) < _own_tests(result.final_xml):
            break
        again_left = _left_wrong(again, old_xml, only_that)
        if _how_wrong(again_left) < _how_wrong(left):
            result, left = again, again_left
        # One go more only where the marking was put right and a new test of it was not: "Expand" had its check at last,
        # with a test of x*(x+a-b)-a*b, which is expanded where a = b; the check was thrown away with it (T04, 2026-12-30).
        if not (again is result and again_left[0] and len(again_left[1]) < len(start_left[1])):
            break
        start, start_left = again, again_left
    return result


def _left_wrong(result, old_xml: str, only_that: bool) -> tuple:
    """(tests that end elsewhere than they say, ways round the question, what is shown badly)."""
    return _failing_tests(result), _loose(result, old_xml, only_that), _slips(result)


def _how_wrong(left: tuple) -> tuple:
    """What the marking gets wrong counts first, a way round the question before a test; then what is shown."""
    failing, loose, slips = map(len, left)
    return failing + loose, loose, slips


def _what_is_left(failing: list, loose: list, slips: list) -> str:
    lines = ["The question is written, but:"]
    if failing:
        lines += ["Some of its own tests end with another mark than they say:"] + [f"- {line}" for line in failing]
    lines += [f"{_loose_words(one)} gets full marks on some variant." for one in loose]
    if slips:
        lines += ["Some variants are written as no teacher would:"] + [f"- {line}" for line in slips]
    return "\n".join(lines)


def _how_to_mend(failing: list, loose: list, slips: list) -> str:
    how = []
    if failing:
        how.append("Put right each test listed. Work out by hand what that answer deserves on every variant: if the marking is "
                   "wrong, change the marking; if the test's answer or expected mark is wrong, change the test (an answer wrong on "
                   "most variants can be right on one: x*(x+a-b)-a*b is expanded where a = b). Never delete a test.")
    how += [{UNREDUCED: REDUCE_IT, PARTLY: FACTORISE_IT}.get(one, CLOSE_IT) for one in loose]
    if slips:
        how.append("Put right how each expression listed is shown, on every variant.")
    return " ".join(how + ["Change nothing else."])


def _reduced_by_code(result) -> None:
    """"One fraction in lowest terms" marked by STACK's two tests, without another call (agents/fraction_nodes.py); kept if it marks no worse and every test passes."""
    from agents import own_tests
    from agents.fraction_nodes import one_reduced_fraction
    from agents.qtest_observation import asks_lowest_terms, as_shown_with_full_marks
    mended = one_reduced_fraction(result.final_xml)
    if mended == result.final_xml or not asks_lowest_terms(mended) or own_tests.failing(mended, _client()) != []:
        return
    left = as_shown_with_full_marks(mended, _client())
    if len(left) <= len(_loose(result, "", False)):    # 5/2+5/12 passed too, and only a student tried it
        result.final_xml, result.as_shown, result.observations = mended, left, []


def _own_tests(xml: str) -> int:
    """How many question tests its author wrote (the build adds its own, and says so in their names)."""
    from agents.qtest_observation import BY_THE_BUILD
    return sum(BY_THE_BUILD not in test for test in re.findall(r"<qtest>.*?</qtest>", xml or "", re.S))


CLOSE_IT = ("If the question asks to change the form of that expression (expand, factorise, simplify, work out), typing it back "
            "is no answer: mark it down in a node of its own, with a hint and a question test, using STACK's answer test for "
            "that form (Expanded, FacForm, EqualComAss against the model answer). For one fraction it is SingleFrac against the model answer, "
            "and only if the question's text asks for lowest terms also LowestTerms after it, which alone passes 1/7+1/5: where it doesn't ask, "
            "6/8 keeps full marks. Comparing the answer with its own "
            "expansion or simplification is always true and catches nothing. If it asks for no such thing, leave the marking as it is.")


REDUCE_IT = ("The question asks for lowest terms: mark the right value not reduced down in a node of its own, with a hint and a "
             "question test that types such a fraction. Use STACK's answer test LowestTerms on the answer itself: with the tree's "
             "simplification on, a gcd of its num and denom is taken after STACK has reduced it, and catches nothing.")


FACTORISE_IT = ("The question asks to factorise: mark the right value written as a sum with a product in it, x*(x+5)+6 for x^2+5x+6, down in a node "
                "of its own after the value's, with a hint and a question test that types one. STACK's answer test FacForm against the model answer "
                "says no to it, and yes to the factors in any order.")


def _loose_words(loose: str) -> str:
    if loose == PARTLY:
        return "The right value factorised only in part, like `x*(x+5)+6`,"
    return "The right value as a fraction not in lowest terms" if loose == UNREDUCED else f"The expression it shows, `{loose}`, typed back unchanged"


def _loose(result, old_xml: str, only_that: bool) -> list:
    """
    The expression the question gives, when typing it back gets full marks, and UNREDUCED (agents/qtest_observation.py).
    A small change answers for it only when it touched the marking: "smaller numbers" is not asked to mend that.
    """
    from agents.qtest_observation import as_shown_with_full_marks
    if only_that and _marking(result.final_xml) == _marking(old_xml):
        return []
    if getattr(result, "as_shown", None) is None:
        result.as_shown = as_shown_with_full_marks(result.final_xml, _client())
    return result.as_shown


def _marking(xml: str) -> str:
    return "".join("".join(re.findall(r"<prt>.*?</prt>", xml or "", re.S)).split())


def _slips(result) -> list:
    """What the display check only tells ("1x", "+ -3"), from the build's warnings."""
    return [line for line in (result.warnings or []) if line.startswith("Variant ")]


# "make the numbers smaller, change nothing else" came back with feedback, a label and six tests (blind test, 2026-12-28).
ONLY_THAT = ("Change the question as asked, and nothing else. Every part the request doesn't touch stays word for word as it "
             "is: add no feedback, label, option, comment or question test, even one the house rules would want. Only what the "
             "change itself makes wrong follows it (a test's answer, a worked solution's numbers). A hint asked for goes in a "
             "`[[hint title=\"Hint\"]]...[[/hint]]` block, which the student opens, its title in the question's language; it says how to "
             "start, never the answer or a part of it, unless they gave its words or its place.")


MEND = "Put the question right: whatever stops it from working or from marking fairly. Keep the rest as its author wrote it."


def try_afterwards(written: list, branch: str, bank) -> bool:
    """
    The practice students on questions already on the person's screen, [(path, XML, its name, "" when it is the only
    one)], one after the other; whether they were started (Settings can switch them off). They work in a session of their own, so the chat's status line, thinking and Stop stay the
    Guide's; the chat gets one line when they start and one when they are done, and what they cost.
    """
    from agents import students
    from agents.event_stream import COST, EventStream
    from agents.run_context import use_run
    from agents.session import current_session, use_session
    if not students.students_on():
        return False
    here = current_session()


    def try_one(path: str, xml: str, name: str):
        aside = dataclasses.replace(here, events=EventStream(), log_path=None)
        findings, silent = [], ["they could not be started"]
        with use_session(aside), use_run(path), contextlib.suppress(Exception):  # advice: the question is there without it
            findings, _, silent = students.run_students(xml, _client(), students.build_backends())
            findings = _once_each(findings)
        for event in aside.events.events_after(0):
            if event.kind == COST:
                here.events.add(COST, **event.data)
        with use_session(here):
            emit("concierge", "students_tried", (f"“{name}”: " if name else "") + _what_they_found(findings, silent),
                 findings=students.as_records(findings), bank_name=bank.name, relative_path=path, branch_name=branch)
    emit("concierge", "students_trying", f"Practice students are trying {'them' if len(written) > 1 else 'it'} now. What they find shows "
         "here; you don't have to wait.", bank_name=bank.name, relative_path=written[0][0], branch_name=branch)
    _aside(lambda: [try_one(*one) for one in written])
    return True


def _once_each(findings: list) -> list:
    """Both students often type the same wrong answer: the first one's words are enough."""
    seen = {}
    for finding in findings:
        key = (finding.about, finding.variant, tuple(sorted(finding.answers.items()))) if finding.answers else id(finding)
        seen.setdefault(key, finding)
    return list(seen.values())


def _aside(work: Callable[[], None]) -> None:
    threading.Thread(target=work, name="students-after", daemon=True).start()


def _what_they_found(findings: list, silent: list) -> str:
    if any(finding.about == "marking" for finding in findings):
        return "The practice students tried it and doubt some of the marking. They can be wrong: you decide."
    if findings:
        return "The practice students tried it and found no fault in the marking."
    if silent:
        return "The practice students couldn't finish trying it, so that says nothing about the question."
    return "The practice students tried it and found nothing wrong."


def _by_the_author(request: str, bank, title: str, old_xml: str = "", instruction: str = "", only_that: bool = False,
                   calls: int = MAX_CALLS):
    """One go of the build's own loop (agents/authoring_loop.py), checks and repairs included."""
    from agents.agent_settings import live_settings
    from agents.api_keys import missing_key_message
    from agents.authoring_loop import propose_and_validate_question
    from agents.backend_router import build_backend
    from agents.human_edit import fields_text_from_xml
    missing = missing_key_message(live_settings().get("author").model)
    if missing:
        raise ValueError(missing)
    fields = fields_text_from_xml(old_xml)
    instruction = instruction or (ONLY_THAT if only_that else MEND if old_xml else
                   "Write the question asked for. There is no plan: settle what is left open as a good teacher would. "
                   "An expression, numbers or wording they give for the student's text is used as given, never randomised, unless they call it an "
                   "example or ask for random values (one they want among random ones is variant 1's, which is deployed first: `p: if stack_seed = 1 then 2 else rand(9)`). Add nothing to the text they didn't ask for (a level, an example, a tip). "
                   "A message about the form of an answer (\"not factorised yet\") shows only where its value is right. "
                   "Nobody tries it as a student before the teacher sees it, so mark what the question asks to DO: "
                   "where it asks to simplify, factorise, expand or solve, the expression it gives, typed back, gets no "
                   "full marks (a node of its own, with its hint and a question test). Expanded and collected: EqualComAss against the model "
                   "answer (Expanded alone passes 3x-30x). One fraction in lowest terms: two nodes, SingleFrac "
                   "against the model answer and then LowestTerms (alone it passes 1/7+1/5), both on the answer itself, never a gcd of its num and denom, which STACK has already reduced.")
    result = propose_and_validate_question(build_backend(agent_name="author"), topic=request, existing_fields=fields,
                                         instruction=instruction, question_title=title, stack_api_client=_client(),
                                         max_rounds=calls, existing_xml=old_xml, bank_root=bank.path,
                                         only_that=only_that)
    if result.succeeded and result.observations:
        from agents.own_tests import typed_as_a_student
        result.final_xml, result.observations = typed_as_a_student(result.final_xml, result.observations, _client())
    return result


def _not_written(result) -> str:
    if result.stopped_reason == "api_unreachable":
        return "Error: STACK isn't answering, so nothing could be checked or saved. Tell the user; try again later."
    return ("Error: it was written but doesn't pass STACK's checks after three tries, so nothing was saved. Offer the "
            "full road (start_new_question or start_work_on_question), where it is planned first, without naming a tool to the user. "
            "The last problem:\n"
            + (result.last_feedback or "")[:1500])


def not_written_plainly(result) -> str:
    """The same for a person's eyes, on a page: _not_written talks to the Guide, and a tester read its tools' names (T58, 2026-12-31)."""
    if result.stopped_reason == "api_unreachable":
        return "STACK isn't answering, so nothing could be checked. Nothing was changed: try again later."
    said = re.sub(r"\[STOPPED EARLY.*?\]", "", result.last_feedback or "", flags=re.S).strip()
    first = " ".join(said.split("\n\n")[0].split())
    return ("The AI tried, and STACK still refused what it wrote, so nothing was changed. Try again, or put it right by hand with Edit."
            + (f" What STACK said: {first[:300]}{'…' if len(first) > 300 else ''}" if first else ""))


def _kept_unfinished(path: str, branch: str, xml: str, result, bank) -> str:
    """A new question that doesn't pass yet, kept and shown: what the Guide says of it."""
    _show(path, branch, xml, bank)
    return (f"It does NOT work yet: after three tries STACK's checks still fail. It is kept as a draft all the same ('{path}', branch_name "
            f"'{branch}', for your tools, never for the user), on the user's screen now, NOT in the bank. Say so first, then in one plain line what is "
            "wrong, as a teacher would say it: no name of a tool, a tree or a variable. Then offer: they put it right by hand (Edit on its "
            "page), you try again with what they tell you (write_now with relative_path), or it is planned first "
            "(start_work_on_question). What STACK says:\n" + (result.last_feedback or "")[:1500])


def _show(path: str, branch: str, xml: str, bank, move: bool = True) -> None:
    """The draft on the person's screen, and in the lists that name it; `move` off: their screen was taken there already, and they may have gone elsewhere."""
    from agents.show_page_tool import execute_show_page
    _saved_in(bank.name)
    emit("concierge", "question_preview", f"Preview: {path}, on its draft.", relative_path=path, xml=xml,
         bank_name=bank.name, branch_name=branch)
    if move:
        execute_show_page({"page": "question", "bank_name": bank.name, "relative_path": path, "draft": True}, "concierge")


def _saved(path: str, branch: str, xml: str, result, bank, changed: str = "", new: bool = False, moved: bool = True) -> str:
    from agents.review_checks import show_question
    _show(path, branch, xml, bank, moved)
    tried = new and try_afterwards([(path, xml, "")], branch, bank)
    failing = _failing_tests(result)
    parts = [f"Done: '{path}' is written (branch_name '{branch}', for your tools, never for the user). Checked: STACK builds it"
             + (". " if failing else ", and its own question tests (the right answer, other ways to write it, usual mistakes) end where they say. ")
             + "It is on the user's screen now, to try. Say in two or three lines what you made or changed, naming any choice you "
             "made for them (where it is kept, a draft or the bank, is on the page, which stays right when it changes: leave it out); "
             "then that they can add it to the bank (merge_branch_to_main, when they say so), ask for "
             "another change" + (". Practice students are trying it now, and the chat shows what they find by itself: don't "
                                 "announce a result, or offer to start them." if tried else
                                 ", or have it tested by practice students (start_work_on_question).")]
    if failing:
        parts.append("NOT right yet, and say so first: these tests of its own get another mark than they say, so the "
                     "marking or the test is wrong. Offer to put it right (write_now again):\n"
                     + "\n".join(f"- {line}" for line in failing))
    if getattr(result, "as_shown", None):
        parts.append(f"{'; '.join(map(_loose_words, result.as_shown))}: full marks on some variant. If the question asks for another form, "
                     "say so first and offer to put it right; else leave it out.")
    if changed:
        parts.append(f"What changed (the chat shows it, folded):\n{changed}")
    if result.warnings:
        parts.append("Worth a look:\n" + "\n".join(f"- {w}" for w in result.warnings[:4]))
    with contextlib.suppress(Exception):  # only to describe it: the question is saved already
        parts.append("As a student sees it:\n" + show_question(xml, _client())[:2500])
    return "\n\n".join(parts)


def _rename(title: str, path: str, place, bank) -> str:
    """Its title alone, by code, in a draft. A tester asked for it four times and was told each time that it couldn't be done (2026-12-30)."""
    from agents.human_edit import open_session_for_save
    from agents.question_bank import commit_progress
    from agents.question_settings import apply_settings
    xml = apply_settings(place.current_xml, f"NAME: {title}")
    if xml == place.current_xml:
        return f"Its title is “{title}” already."
    session = open_session_for_save(place, path, bank_root=bank.path, layout=bank.layout)
    commit_progress(session, path, xml, f"Renamed from the chat: {title[:100]}")
    _show(path, session.branch_name, xml, bank)
    return (f"Its title is now “{title}”, in the draft on the user's screen (branch {session.branch_name}). It is in the bank once "
            "they press Add to bank.")


def _tags_put_in(theirs: str) -> tuple:
    """
    (the file's question, a result, the note for the Guide) with the validation tags it lacks put in by code. When that is all
    STACK wanted, `result` is what is saved, with no AI call; None: the AI goes on from there.
    """
    from agents.castext_tidy import validation_tags_put_in
    xml, boxes = validation_tags_put_in(theirs)
    if not boxes:
        return theirs, None, ""
    checked = _client().check_question(xml)
    tags = ", ".join(f"[[validation:{name}]]" for name in boxes)
    if checked.connection_error or not checked.passed:
        return xml, None, ""
    return xml, SimpleNamespace(succeeded=True, final_xml=xml, warnings=[], observations=checked.observations), (
        f"Only {tags} was missing. It was put in, with no AI, and nothing else in the file was touched: say so. If the user asked for "
        "more than making it work, that is NOT done: call write_now again for it, with relative_path and without from_file.\n\n")


def _change(request: str, path: str, place, bank, title: str = "", theirs: str = "") -> str:
    """`theirs`: the question of the person's file this draft was made from, to begin again from. It used to be ignored, and "do it again, touching nothing else" was answered "done" twice over the same rewritten draft (T04, 2026-12-31)."""
    from agents.human_edit import describe_fields_change, fields_text_from_xml, open_session_for_save
    from agents.question_bank import commit_progress, derive_question_title
    before, note = theirs or place.current_xml, ""
    with _at_work_on(bank, place.branch_name), _saying_so("Changing the question…"):
        start, result, note = _tags_put_in(theirs) if theirs else (before, None, "")
        if not result:
            asked = f"{request}\n\nSTACK says of it: {check(start, _client())}" if theirs else request
            result = _written(asked, bank, derive_question_title(path), start, only_that=True)
    if not result.succeeded:
        return _not_written(result)
    # "X instead of Y", and Y still there: put in by code, as in a set (agents/question_set.py), so that "done" is.
    from agents.question_set import _words_put_in
    result.final_xml = _words_put_in(request, before, result.final_xml) or result.final_xml
    changed = describe_fields_change(fields_text_from_xml(before), fields_text_from_xml(result.final_xml))
    if title:
        from agents.question_settings import apply_settings
        result.final_xml = apply_settings(result.final_xml, f"NAME: {title}")
        changed = f"Title: {title}\n{changed or ''}".strip()
    if not changed:
        return "Error: the AI author changed nothing. Say more exactly in `request` what should be different."
    session = open_session_for_save(place, path, bank_root=bank.path, layout=bank.layout)
    commit_progress(session, path, result.final_xml, f"Changed from the chat: {request[:120]}")
    _say_what_changed(changed)
    begun_again = "The draft was begun again from the user's file: what follows is how it differs from the file.\n" if theirs else ""
    return begun_again + note + _saved(path, session.branch_name, result.final_xml, result, bank, changed)


def _say_what_changed(changed: str) -> None:
    """The change, line by line, folded in the chat: testers wanted to see it, not to be told (2026-12-28). Its parts are named by code, beside whatever the Guide says."""
    from agents.question_set import _parts_changed
    parts = _parts_changed([{"changed": changed}])
    emit("concierge", "guide_changed", f"What changed: {', '.join(parts)}" if parts else "What changed", console=False, changed=changed[:8000])


def _new(request: str, name: str, category: str, language: str, bank, theirs: str = "") -> str:
    """A new question's draft; `theirs`: the XML it starts from, a question of the person's own file."""
    from agents.human_edit import SaveTarget, describe_fields_change, fields_text_from_xml, open_session_for_save
    from agents.new_question import file_name_for, save_path_for
    from agents.question_bank import commit_progress, reserved_new_question_path
    from agents.question_settings import apply_settings
    wanted = save_path_for(category, file_name_for(name, set()))
    start, by_code, note = _tags_put_in(theirs) if theirs else ("", None, "")
    if theirs and not by_code:
        request += ("\n\nIt is the person's own question, from a file that may not work: keep what it asks and how it marks, and "
                    "put right everything that stops it (its STACK syntax, what is missing from it).\nSTACK says of it: " + check(start, _client()))
    elif language and not theirs:
        request += f"\n\nWrite everything the student reads in the language the request asks for, else in {language}."
    with _saying_so("Putting your question right…" if theirs else "Writing the question…", new=not theirs, name=name):
        if not theirs:
            near = close_by.look(name, emit)
            request = f"{request}\n\n{near}" if near else request
        named = lambda result: apply_settings(result.final_xml, f"NAME: {' '.join(name.split())}")

        def save(result, note: str = "") -> tuple:
            xml = named(result)
            with reserved_new_question_path(wanted, bank_root=bank.path, layout=bank.layout) as path:
                session = open_session_for_save(SaveTarget(branch_name=None, current_xml=""), path, bank_root=bank.path,
                                                layout=bank.layout)
                commit_progress(session, path, xml, f"Written from the chat: {name[:100]}{note}")
            return path, session.branch_name, xml

        early = []

        def usable(result) -> None:
            """Saved and on the screen as soon as STACK takes it: a touch-up takes as long again (15 to 25 s of 40, 2026-12-30)."""
            path, branch, xml = save(result)
            early.append((path, branch, xml, _place_to_change(path, {"branch_name": branch}, bank).current_xml))
            _show(path, branch, xml, bank)
            emit("concierge", "touching_up", "It works in STACK: you can use it now. I'm taking a second look at some details.",
                 bank_name=bank.name, relative_path=path, branch_name=branch)
        result = by_code or _written(request, bank, name, start, usable=None if theirs else usable)
    if early:
        return _touched_up(*early[0], named(result), result, bank)
    if not result.succeeded and (result.stopped_reason == "api_unreachable" or not result.final_xml):
        return _not_written(result)
    path, branch, xml = save(result, "" if result.succeeded else " (doesn't pass yet)")
    if not result.succeeded:
        return _kept_unfinished(path, branch, xml, result, bank)
    changed = ""
    if theirs:  # their own question put right: the original beside the new one, line by line (blind test, 2026-12-28)
        with contextlib.suppress(Exception):  # a file too broken to be read has no lines to compare
            changed = describe_fields_change(fields_text_from_xml(theirs), fields_text_from_xml(xml))
            _say_what_changed(changed)
    return note + _saved(path, branch, xml, result, bank, changed, new=True)


def _touched_up(path: str, branch: str, before: str, stored: str, xml: str, result, bank) -> str:
    """`stored`: `before` as the draft holds it. The second look at a question already on the person's screen: saved over the first only while nobody has changed it or added it to the bank."""
    from agents.human_edit import describe_fields_change, fields_text_from_xml, open_session_for_save
    from agents.question_bank import commit_progress, writing_draft
    changed = "" if xml == before else describe_fields_change(fields_text_from_xml(before), fields_text_from_xml(xml))
    if not changed:
        return _saved(path, branch, before, result, bank, new=True, moved=False)
    # The person's own save waits for this one, or this one finds it and leaves it: never over it.
    with writing_draft(bank.path, branch):
        try:
            place = _place_to_change(path, {"branch_name": branch}, bank)
            untouched = place.current_xml == stored
        except (ValueError, RuntimeError):   # added to the bank or thrown away meanwhile
            untouched = False
        if untouched:
            session = open_session_for_save(place, path, bank_root=bank.path, layout=bank.layout)
            commit_progress(session, path, xml, "Touched up after a second look")
    if not untouched:
        emit("concierge", "touched_up", "The second look found something to put right, but you had already changed or added the question, so I left it alone.")
        return (f"Done: '{path}' was written and shown, and the user has changed it, added it to the bank or thrown it away since: it was left as they have it. Say that "
                "in a line, and offer to make this change (write_now with relative_path), which a second look found worth making:\n" + changed)
    emit("concierge", "touched_up", "The second look is done: the details are put right.")
    _say_what_changed(changed)
    return _saved(path, session.branch_name, xml, result, bank, changed, new=True, moved=False)
