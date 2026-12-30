"""
The question's text and values, on show while the rest is still being written.

WHY. Michele, 2026-12-29: "in more or less all instances, we should build first the variables and text. That should be
visible even while the rest is still being worked on." The Author writes these two fields first, a few seconds in; its
boxes, marking, hints and tests take most of the wait, then STACK's checks. Whether it is the question they wanted, a
person can say from the text and one set of values.

HOW. While a build runs (watching(), agents/authoring_loop.py), the Author's streamed answer is read; when the field
after QUESTIONVARIABLES begins, a small question of these two alone goes to STACK (0.1 s) and comes back as a
`first_look` record: its text with real values, and its XML, which the page can preview. Each later version that
changes them gives a new one. It is only shown: nothing is saved from it, and a look that can't be had is left out.
"""

import contextlib
import contextvars
import functools
import inspect
import re
import threading
import weakref

from agents.question_assembler import cdata
from agents.session import current_session

_TEXT = re.compile(r"^QUESTIONTEXT:[ \t]*\n?(.*?)(?=^[A-Z][A-Z ]*(?: \w+)?:)", re.S | re.M)
_VARIABLES = re.compile(r"^QUESTIONVARIABLES:[ \t]*\n?(.*?)(?=^(?:(?:INPUT|PRT|QTEST) \w+|QUESTION[A-Z]+|GENERALFEEDBACK|SPECIFICFEEDBACK|SETTINGS|PENALTY|NAME|DEVIATIONS)[ \t]*:|\Z)", re.S | re.M)
_BOX = '<span style="display:inline-block;min-width:7em;border-bottom:1px solid">&nbsp;</span>'
_watched = weakref.WeakKeyDictionary()  # stream -> STACK's client, while a build runs
_seen = weakref.WeakKeyDictionary()     # stream -> the last (text, variables) shown, across a question's rounds


@contextlib.contextmanager
def watching(client):
    """A build is under way: its question's first look goes to the current session as soon as it can be had."""
    stream = current_session().events
    _watched[stream] = client
    try:
        yield
    finally:
        _watched.pop(stream, None)


def while_building(build):
    """The build (a function with a `stack_api_client`) watched from start to end."""
    signature = inspect.signature(build)

    @functools.wraps(build)
    def watched(*args, **named):
        client = signature.bind(*args, **named).arguments.get("stack_api_client")
        if client is None:
            return build(*args, **named)
        with watching(client):
            return build(*args, **named)
    return watched


def text_and_variables(fields: str, whole: bool = False):
    """(text, variables) of an Author's answer once both are written; None before. `whole`: the answer is complete."""
    if "QUESTIONTEXT:" not in fields or "QUESTIONVARIABLES:" not in fields:
        return None
    text, variables = _TEXT.search(fields), _VARIABLES.search(fields)
    if not text or not variables or not text.group(1).strip():
        return None
    if not whole and variables.end() >= len(fields.rstrip()):
        return None  # still being written
    return text.group(1).strip(), variables.group(1).strip()


def small_question(text: str, variables: str) -> str:
    """A question of the text and the variables alone: a line where each answer box will be."""
    text = re.sub(r"\[\[input:\w+\]\]", _BOX, text)
    text = re.sub(r"\[\[(?:validation|feedback):\w+\]\]", "", text)

    def part(content: str) -> str:
        return cdata(content)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<quiz><question type="stack"><name><text>First look</text></name>'
            f'<questiontext format="html"><text>{part(text)}</text></questiontext>'
            '<generalfeedback format="html"><text></text></generalfeedback><stackversion><text></text></stackversion>'
            f'<questionvariables><text>{part(variables)}</text></questionvariables>'
            '<specificfeedback format="html"><text></text></specificfeedback>'
            '<questionnote><text>first look</text></questionnote><questionsimplify>1</questionsimplify>'
            '<deployedseed>1</deployedseed></question></quiz>')


def look(fields: str, whole: bool = False, wait: bool = False) -> None:
    """Show the text and values in `fields` if they are there and new. In a thread, unless `wait`: the Author's answer is still coming."""
    stream = current_session().events
    client = _watched.get(stream)
    found = text_and_variables(fields, whole) if client is not None else None
    if found:
        _show(found, client, wait)


def show(text: str, variables: str, client) -> None:
    """For a pipeline that has the two fields themselves (Small steps, Ben Davies's), not an answer being streamed."""
    if client is not None and (text or "").strip():
        _show((text.strip(), (variables or "").strip()), client, wait=False)


def show_file(xml: str, client) -> None:
    """The same, from a whole question's XML."""
    with contextlib.suppress(Exception):
        from agents.question_model import parse_question_xml
        model = parse_question_xml(xml)
        show(model.question_text.content, model.question_variables.content if model.question_variables else "", client)


def _show(found: tuple, client, wait: bool) -> None:
    stream = current_session().events
    if found == _seen.get(stream):
        return
    _seen[stream] = found

    def ask() -> None:
        with contextlib.suppress(Exception):  # a look, never what stops a build
            from agents.progress_log import emit
            from agents.review_checks import _as_text
            xml = small_question(*found)
            data, error = client.render(xml)
            shown = _as_text((data or {}).get("questionrender", "")).strip() if error is None else ""
            if shown and _seen.get(stream) == found:  # not overtaken by a newer version
                emit("pipeline", "first_look", shown[:4000], console=False, xml=xml)
    if wait:
        ask()
    else:
        threading.Thread(target=contextvars.copy_context().run, args=(ask,), name="first-look", daemon=True).start()
