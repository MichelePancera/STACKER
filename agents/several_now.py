"""
Several new questions at once, by the Guide (write_several; Michele, 2026-12-28: batches are where people wait and get
lost). "Four questions on derivatives, getting harder" went to the Coordinator: an issue, a list to agree, a Planner,
a build and a review for each. That road stays for a set worth planning. This one is write_now for each question
(agents/guide_work.py), a few at a time, and one draft that holds them all: read one after the other, added to the
bank with one click.

- The first one ready opens on the screen; the others join it, each said in a line of the chat.
- Each is written in a session of its own, so the chat isn't four assistants talking at once; what they cost, and the
  chat's Stop, stay the chat's.
- One that doesn't pass STACK's checks is left out and named; the others are saved.
- `like`: a copy of a question with one thing changed. "The same three in French" gave three other questions (blind test,
  2026-12-28); a copy is a small change (ONLY_THAT), so the mathematics stays, and it takes seconds.
- The practice students try them all afterwards, as after write_now.

WHY ONE DRAFT AND NOT ONE EACH: they were asked for together. Adding four drafts is four merges of half a minute, and
In progress showed four rows for one request. take_out() leaves one of them out.
"""

import contextvars
import dataclasses
import os
import threading
from concurrent.futures import ThreadPoolExecutor

from agents import close_by, progress_log
from agents.progress_log import emit

WRITE_SEVERAL = "write_several"
MOST_TOGETHER = 8
AT_ONCE = 4  # the wait is the AI's, not this computer's: STACK's checks are a few seconds of each


def tool(bank: dict, user_language: dict) -> dict:
    return {
        "name": WRITE_SEVERAL,
        "description": f"Write 1 to {MOST_TOGETHER} new questions at once, as write_now does each: checked by STACK, together in ONE "
                       "draft, shown to the user, in one to three minutes. Nothing goes into the bank.",
        "input_schema": {"type": "object", "required": ["bank_name", "questions"], "properties": {
            "bank_name": bank,
            "category": {"type": "string", "description": "An existing category, as the bank writes it."},
            "shared": {"type": "string", "description": "What all of them follow: the level, the notation, how they are marked, "
                       "everything the user said of the set, in their words."},
            "questions": {"type": "array", "items": {"type": "object", "required": ["name", "request"], "properties": {
                "name": {"type": "string", "description": "A short title a teacher would give it."},
                "request": {"type": "string", "description": "What this one asks, and how it differs from the others. Not its number on a sheet."},
                "like": {"type": "string", "description": "The relative_path of a question to start from, when they want it again with "
                         "something changed (in French, with fractions): a copy, with only what `request` says changed. The original stays."}}}},
            "user_language": user_language}}}


def _asked(tool_input: dict) -> list:
    """[(name, request, the question it starts from, "" for none)], each name once."""
    asked, names = [], set()
    for one in tool_input.get("questions") or []:
        name, request = (str((one or {}).get(key) or "").strip().replace("_", " ") for key in ("name", "request"))
        if not name or not request:
            raise ValueError("each question needs a name and a request.")
        while name.lower() in names:
            name += " again"
        names.add(name.lower())
        asked.append((name[0].upper() + name[1:], request, str(one.get("like") or "").strip()))
    if not asked:
        raise ValueError("questions is needed: a name and a request for each.")
    if len(asked) > MOST_TOGETHER:
        raise ValueError(f"up to {MOST_TOGETHER} at once. For more, offer the first {MOST_TOGETHER} now, or the Coordinator, who "
                         "plans a longer set (hand_to_orchestrator).")
    return asked


def _heard_in(here, name: str):
    """
    The stream of one question of a set: its author's work reaches the chat too, under the question's name, and the
    page draws a card for each. Kept aside, three minutes of work showed as one line (2026-12-29).
    """
    from agents.event_stream import EventStream

    class Heard(EventStream):
        def add_record(self, record: dict):
            if record.get("agent") in ("author", "stack_api", "pipeline"):
                here.events.add_record({**record, "of_set": name})
            return super().add_record(record)
    return Heard()


def write_several(tool_input: dict, bank) -> str:
    from agents import guide_work
    from agents.event_stream import COST
    from agents.live_thinking import showing_the_question
    from agents.human_edit import SaveTarget, open_session_for_save
    from agents.new_question import file_name_for, save_path_for
    from agents.question_bank import commit_progress, reserved_new_question_path
    from agents.question_settings import apply_settings
    from agents.session import current_session, use_session
    asked = _asked(tool_input)
    category = guide_work._category(tool_input.get("category"), bank)
    models = {like: guide_work._question({"relative_path": like}, bank)[0] for _, _, like in asked if like}
    for name, _, _ in asked:
        save_path_for(category, file_name_for(name, set()))  # a category that can't be a folder is said before anything is paid
    shared, language = str(tool_input.get("shared") or "").strip(), str(tool_input.get("user_language") or "").strip()
    here, lock, saved, left_out, draft = current_session(), threading.Lock(), {}, {}, []

    def words(name: str, request: str, like: str) -> str:
        if like:  # a copy: only what was asked changes, and the others have nothing to say about it
            return "\n\n".join(part for part in (request, shared) if part)
        others = "; ".join(f"{other}: {what}" for other, what, _ in asked if other != name)
        return "\n\n".join(part for part in (
            request, shared and f"For the whole set: {shared}",
            others and f"It is one of a set, each written on its own. Don't repeat the others, and use their notation: {others}",
            language and f"Write everything the student reads in the language the request asks for, else in {language}.") if part)

    def save(name: str, result) -> None:
        with lock:
            xml = apply_settings(result.final_xml, f"NAME: {' '.join(name.split())}")
            with reserved_new_question_path(save_path_for(category, file_name_for(name, set())), bank_root=bank.path,
                                            layout=bank.layout) as path:
                if not draft:
                    draft.append(open_session_for_save(SaveTarget(branch_name=None, current_xml=""), path, bank_root=bank.path,
                                                       layout=bank.layout))
                session = dataclasses.replace(draft[0], relative_path=path)
                commit_progress(session, path, xml, f"Written from the chat: {name[:100]}")
                draft[0] = session  # it knows its pull request now
            first = not saved
            saved[name] = (path, xml, result)
            if first:
                guide_work._show(path, session.branch_name, xml, bank)
            guide_work._saved_in(bank.name)
            # `set`: the questions in the order they were asked for, which the question's page goes through them in.
            emit("concierge", "bank_changed", f"“{name}” is ready, as a draft ({len(saved)} of {len(asked)}).", bank_name=bank.name,
                 set=[saved[one][0] for one, _, _ in asked if one in saved])

    def one(name: str, request: str, like: str) -> None:
        aside = dataclasses.replace(here, events=_heard_in(here, name), log_path=None)
        emit("concierge", "guide_working", name, console=False, card=True, of_set=name)
        try:
            with use_session(aside), showing_the_question():
                near = "" if like else close_by.look(name, progress_log.emit)
                result = guide_work._written("\n\n".join(part for part in (words(name, request, like), near) if part), bank, name, models.get(like, ""), only_that=bool(like))
        except (ValueError, RuntimeError, OSError) as problem:
            left_out[name] = str(problem)
            return
        finally:
            emit("concierge", "guide_worked", "", console=False, of_set=name)
            for event in aside.events.events_after(0):
                if event.kind == COST:
                    here.events.add(COST, **event.data)
        if not result.succeeded:
            left_out[name] = guide_work._not_written(result).removeprefix("Error: ")
            emit("concierge", "guide_working", f"“{name}” didn't pass STACK's checks: it is left out.")
            return
        save(name, result)

    emit("concierge", "guide_working", f"Writing {len(asked)} questions. The first one ready opens here.")
    with ThreadPoolExecutor(AT_ONCE, thread_name_prefix="several") as pool:
        # Each in a copy of this context: the session, and the Stop button's.
        waiting = [pool.submit(contextvars.copy_context().run, one, *which) for which in asked]
        for done in waiting:
            done.result()
    return _in_words(asked, saved, left_out, draft[0].branch_name if draft else "", bank)


def _in_words(asked: list, saved: dict, left_out: dict, branch: str, bank) -> str:
    from agents import guide_work
    from agents.review_checks import show_question
    if not saved:
        return "Error: none could be written, and nothing was saved. The first problem:\n" + next(iter(left_out.values()))[:1200]
    tried = guide_work.try_afterwards([(saved[name][0], saved[name][1], name) for name, _, _ in asked if name in saved], branch, bank)
    parts = [f"Done: {len(saved)} of {len(asked)} questions, in one draft (branch_name '{branch}', for your tools, never for the user), NOT in "
             "the bank. STACK builds each, and its own question tests end where they say unless told below. The first is on the user's "
             "screen, with the others in a row above it and one button that adds them all. Say in a few lines what the set holds and "
             "any choice you made; one can be changed (write_now with its relative_path) or left out (discard_draft)."
             + (" Practice students are trying them now, and the chat shows what they find by itself: don't announce a result." if tried else "")]
    for name, _, _ in asked:
        if name not in saved:
            parts.append(f"“{name}”: NOT written. {left_out.get(name, '')[:500]}")
            continue
        path, xml, result = saved[name]
        lines = [f"“{name}” ({path})"]
        lines += [f"NOT right yet, say so: its own test {line}" for line in guide_work._failing_tests(result)]
        lines += [f"{guide_work._loose_words(one)} gets full marks on some variant: say so if it asks for another form."
                  for one in getattr(result, "as_shown", None) or []]
        try:
            lines.append(show_question(xml, guide_work._client())[:900])
        except Exception:  # noqa: BLE001 - only to describe it: the question is saved already
            pass
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def take_out(branch: str, path: str, bank) -> list:
    """One new question left out of a draft that holds others, which stay; the questions left on it. ValueError in words."""
    from agents import question_bank
    held = question_bank.questions_changed_on_branch(branch, bank_root=bank.path, layout=bank.layout)
    if path not in held:
        raise ValueError(f"'{path}' is not on that draft.")
    if len(held) < 2:
        raise ValueError("it is the only question on that draft: discard the draft.")
    if path in question_bank.list_question_files(bank_root=bank.path, layout=bank.layout):
        raise ValueError("this one is in the bank already: put it back as the bank has it instead.")
    session, _ = question_bank.resume_editing_session(branch, bank_root=bank.path, layout=bank.layout)
    root = session.worktree_path
    question_bank._run(["git", "checkout", branch], cwd=root)
    file = os.path.relpath(question_bank._safe_questions_filesystem_path(path, root, layout=session.layout), root)
    question_bank._run(["git", "rm", "-q", "--", file], cwd=root)
    question_bank._run(["git", "commit", "-m", f"Left out: {path}"], cwd=root)
    question_bank._push_branch(branch, root)
    return [one for one in held if one != path]
