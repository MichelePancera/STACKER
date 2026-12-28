"""
What the Guide does with a question itself, straight away (issue #79: "a person can just chat with the Guide and
that is enough"; Michele, 2026-12-28: raise what the assistants in the chats can do). Until now it could only show a
question and hand everything else over: it couldn't say whether a question works, what mark an answer gets, or change
one word of it.

- write_now: a new question, or a change to one, by ONE call to the AI author (its instructions, its model), then
  the build's own free checks and STACK, with at most two more calls to repair what they find. No plan to agree, no
  practice students, no review: that is the full road (start_new_question), one sentence away. What passes is saved
  as a draft and shown; it reaches the bank only when the person says so.
- put_back: a question as it was before the last change, or as an earlier version of the bank. No AI call.
- check_question, try_answer, show_question: STACK's word on a question, instead of a guess. No AI call.

WHY THE AUTHOR WRITES AND NOT THE GUIDE: the fields format, the house rules and the checks are the Author's; a second
writer would need them all in the Guide's instructions, on every message of every chat, and would drift from them.

WHAT NEVER HAPPENS HERE: nothing is saved that STACK doesn't pass, and nothing goes into the bank.
"""

import contextlib
import threading
from types import SimpleNamespace
from typing import Callable, Optional

from agents.progress_log import emit

WRITE_NOW, CHECK_QUESTION = "write_now", "check_question"
PUT_BACK = "put_back"
TOOL_NAMES = frozenset({WRITE_NOW, CHECK_QUESTION, PUT_BACK, "try_answer", "show_question"})
MAX_CALLS = 3  # the Author's rounds: the first, then two on what the checks found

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
    seed = {"type": "integer", "description": "Which random variant (optional)."}
    return [
        {"name": WRITE_NOW,
         "description": "Write a new question, or change one, at once: one AI call, checked by STACK, saved as a draft "
                        "and shown to the user in about a minute. Nothing goes into the bank. For a change give "
                        "relative_path; for a new question, category and name.",
         "input_schema": {"type": "object", "required": ["bank_name", "request"], "properties": {
             "bank_name": bank,
             "request": {"type": "string", "description": "All the user asked, in their words, with what the "
                         "conversation settled and every choice you made for them (level, numbers, what gets marks)."},
             "relative_path": question_path, "branch_name": draft,
             "category": {"type": "string", "description": "For a new question: an existing category, as the bank writes it."},
             "name": {"type": "string", "description": "For a new question: a short title a teacher would give it."},
             "user_language": user_language}}},
        {"name": PUT_BACK,
         "description": "Undo: put a question back as it was before the last change to it, or as one of the bank's "
                        "earlier versions. Saved as a draft and shown; nothing goes into the bank. Free.",
         "input_schema": {"type": "object", "required": ["bank_name", "relative_path"], "properties": {
             "bank_name": bank, "relative_path": question_path, "branch_name": draft,
             "version": {"type": "integer", "description": "The bank's version to go back to, as the question's page "
                         "numbers them (1 is the first). Leave out for the one before the last change."}}}},
        {"name": CHECK_QUESTION,
         "description": "Whether a question works: STACK builds it and runs its question tests on several variants. "
                        "Free, no AI. Use it before saying a question is right or wrong.",
         "input_schema": {"type": "object", "properties": on, "required": ["bank_name", "relative_path"]}},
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
    places = save_targets_for_question(relative_path, bank_root=bank.path, layout=bank.layout)
    if branch_name:
        chosen = [p for p in places if p.branch_name == branch_name]
        if not chosen:
            raise ValueError(f"'{relative_path}' has no draft on '{branch_name}'. Its drafts: "
                             f"{', '.join(p.branch_name for p in places if p.branch_name) or 'none'}.")
        return chosen
    return places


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


def check(xml: str, client) -> str:
    """STACK's word on the question, for the Guide to pass on."""
    from agents import own_tests
    result = client.check_question(xml)
    if result.connection_error:
        return f"STACK isn't answering, so it couldn't be checked: {result.connection_error}"
    if not result.passed:
        return "It does NOT pass. STACK says:\n" + "\n".join(f"- {m}" for m in result.messages)
    failing = own_tests.in_words(result)
    if failing:
        return "It builds, but some of its own question tests fail:\n" + "\n".join(f"- {line}" for line in failing)
    return "It works: it builds, and every one of its question tests ends where it says, on the variants tried."


def execute(tool_name: str, tool_input: dict, bank) -> str:
    """One call, with its bank resolved. Problems come back as text the Guide reads, never as exceptions."""
    try:
        if tool_name == WRITE_NOW:
            return write_now(tool_input, bank)
        if tool_name == PUT_BACK:
            return put_back(tool_input, bank)
        xml, where = _question(tool_input, bank)
        if tool_name == CHECK_QUESTION:
            return f"({where}) " + check(xml, _client())
        from agents.review_checks import run_review_check
        return f"({where}) " + run_review_check(tool_name, tool_input, lambda: xml, _client())
    except (ValueError, RuntimeError, OSError) as problem:
        return f"Error: {problem}"


@contextlib.contextmanager
def _saying_so(what: str):
    """While the Author works the chat says what is happening: a minute with nothing to read feels broken."""
    done = threading.Event()

    def still():
        for wait, line in ((25, "Checking it with STACK, and putting right what it finds…"), (45, "Still on it…")):
            if done.wait(wait):
                return
            emit("concierge", "guide_working", line)
    emit("concierge", "guide_working", what)
    from agents.session import current_session, use_session
    session = current_session()

    def in_session():
        with use_session(session):
            still()
    threading.Thread(target=in_session, daemon=True).start()
    try:
        yield
    finally:
        done.set()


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
    from agents.human_edit import describe_fields_change, fields_text_from_xml, open_session_for_save
    from agents.question_bank import commit_progress, list_question_versions, read_version_xml
    path = str(tool_input.get("relative_path") or "").strip()
    if not path:
        raise ValueError("relative_path is needed.")
    place = _place_to_change(path, tool_input, bank)
    versions = list_question_versions(path, bank_root=bank.path, branch_name=place.branch_name, layout=bank.layout, fetch=False)
    in_bank = [v for v in versions if v.ref_label == "main"][::-1]
    wanted = int(tool_input.get("version") or 0)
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
    _show(path, session.branch_name, xml, bank)
    return (f"Done: '{path}' is back ({which}), on its draft '{session.branch_name}', NOT in the bank, and on the user's "
            f"screen. Say so in a line, and that they can add it to the bank.\n\nWhat changed:\n{changed}")


def write_now(tool_input: dict, bank) -> str:
    request = str(tool_input.get("request") or "").strip()
    if not request:
        raise ValueError("request is needed: what the question should ask, or what should change.")
    path = str(tool_input.get("relative_path") or "").strip()
    language = str(tool_input.get("user_language") or "").strip()
    if path:
        return _change(request, path, _place_to_change(path, tool_input, bank), bank)
    name = str(tool_input.get("name") or "").strip()
    if not name:
        raise ValueError("a new question needs a name, a short title.")
    if "_" in name and " " not in name:
        name = name.replace("_", " ")  # a file's name given for a title
    name = name[0].upper() + name[1:]
    return _new(request, name, str(tool_input.get("category") or "").strip(), language, bank)


def _failing_tests(result) -> list:
    """The question's own tests that ended elsewhere than they say, in words (the build leaves these to a review)."""
    from agents import own_tests
    return own_tests.in_words(SimpleNamespace(passed=True, observations=result.observations))


def _written(request: str, bank, title: str, old_xml: str = ""):
    """
    The Author's question. In a build, a test that got another mark than it says is left for the review to settle;
    here there is no review, so the Author gets it back once. The first live tries gave full marks to a wrong sum
    of fractions, and it came out only at "add it" (2026-12-28).
    """
    result = _by_the_author(request, bank, title, old_xml)
    failing = _failing_tests(result) if result.succeeded else []
    if failing:
        again = _by_the_author(
            f"{request}\n\nThe question is written, but some of its own tests end with another mark than they say:\n"
            + "\n".join(f"- {line}" for line in failing), bank, title, result.final_xml,
            "Put right each test listed. Work out by hand what that answer deserves on every variant: if the marking is "
            "wrong, change the marking; if the test's answer or expected mark is wrong, change the test. Change nothing else.")
        if again.succeeded and len(_failing_tests(again)) < len(failing):
            return again
    return result


def _by_the_author(request: str, bank, title: str, old_xml: str = "", instruction: str = ""):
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
    instruction = instruction or ("Change the question as asked, and nothing else." if old_xml else
                   "Write the question asked for. There is no plan: settle what is left open as a good teacher would. "
                   "Nobody tries it as a student before the teacher sees it, so mark what the question asks to DO: "
                   "where it asks to simplify, factorise, expand or solve, the expression it gives, typed back, gets no "
                   "full marks (a node of its own, with its hint and a question test).")
    return propose_and_validate_question(build_backend(agent_name="author"), topic=request, existing_fields=fields,
                                         instruction=instruction, question_title=title, stack_api_client=_client(),
                                         max_rounds=MAX_CALLS, existing_xml=old_xml, bank_root=bank.path)


def _not_written(result) -> str:
    if result.stopped_reason == "api_unreachable":
        return "Error: STACK isn't answering, so nothing could be checked or saved. Tell the user; try again later."
    return ("Error: it was written but doesn't pass STACK's checks after three tries, so nothing was saved. Offer the "
            "full road (start_new_question or start_work_on_question), where it is planned first. The last problem:\n"
            + (result.last_feedback or "")[:1500])


def _show(path: str, branch: str, xml: str, bank) -> None:
    """The draft on the person's screen, and in the lists that name it."""
    from agents.show_page_tool import execute_show_page
    _saved_in(bank.name)
    emit("concierge", "question_preview", f"Preview: {path}, on its draft.", relative_path=path, xml=xml,
         bank_name=bank.name, branch_name=branch)
    execute_show_page({"page": "question", "bank_name": bank.name, "relative_path": path, "draft": True},
                      "concierge")


def _saved(path: str, branch: str, xml: str, result, bank, changed: str = "") -> str:
    from agents.review_checks import show_question
    _show(path, branch, xml, bank)
    failing = _failing_tests(result)
    parts = [f"Done: '{path}' is a draft on '{branch}', NOT in the bank. Checked: STACK builds it"
             + (". " if failing else ", and its own question tests end where they say; no other answer was tried. ")
             + "It is on the user's screen now, to try. Say in two or three lines what you made or changed, naming any choice you "
             "made for them; then that they can add it to the bank (merge_branch_to_main, when they say so), ask for "
             "another change, or have it tested by practice students (start_work_on_question)."]
    if failing:
        parts.append("NOT right yet, and say so first: these tests of its own get another mark than they say, so the "
                     "marking or the test is wrong. Offer to put it right (write_now again):\n"
                     + "\n".join(f"- {line}" for line in failing))
    if changed:
        parts.append(f"What changed:\n{changed}")
    if result.warnings:
        parts.append("Worth a look:\n" + "\n".join(f"- {w}" for w in result.warnings[:4]))
    with contextlib.suppress(Exception):  # only to describe it: the question is saved already
        parts.append("As a student sees it:\n" + show_question(xml, _client())[:2500])
    return "\n\n".join(parts)


def _change(request: str, path: str, place, bank) -> str:
    from agents.human_edit import describe_fields_change, fields_text_from_xml, open_session_for_save
    from agents.question_bank import commit_progress, derive_question_title
    with _saying_so("Changing the question…"):
        result = _written(request, bank, derive_question_title(path), place.current_xml)
    if not result.succeeded:
        return _not_written(result)
    changed = describe_fields_change(fields_text_from_xml(place.current_xml), fields_text_from_xml(result.final_xml))
    if not changed:
        return "Error: the AI author changed nothing. Say more exactly in `request` what should be different."
    session = open_session_for_save(place, path, bank_root=bank.path, layout=bank.layout)
    commit_progress(session, path, result.final_xml, f"Changed from the chat: {request[:120]}")
    return _saved(path, session.branch_name, result.final_xml, result, bank, changed)


def _new(request: str, name: str, category: str, language: str, bank) -> str:
    from agents.human_edit import SaveTarget, open_session_for_save
    from agents.new_question import file_name_for, save_path_for
    from agents.question_bank import commit_progress, reserved_new_question_path
    from agents.question_settings import apply_settings
    wanted = save_path_for(category, file_name_for(name, set()))
    if language:
        request += f"\n\nWrite everything the student reads in the language the request asks for, else in {language}."
    with _saying_so("Writing the question…"):
        result = _written(request, bank, name)
    if not result.succeeded:
        return _not_written(result)
    xml = apply_settings(result.final_xml, f"NAME: {' '.join(name.split())}")
    with reserved_new_question_path(wanted, bank_root=bank.path, layout=bank.layout) as path:
        session = open_session_for_save(SaveTarget(branch_name=None, current_xml=""), path, bank_root=bank.path,
                                        layout=bank.layout)
        commit_progress(session, path, xml, f"Written from the chat: {name[:100]}")
    return _saved(path, session.branch_name, xml, result, bank)
