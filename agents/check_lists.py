"""
The lists the checks know, as files anyone can read and change (issue #66 part 3, Michele, 2026-11-26: the code
between the assistants editable "just like the documentation and the prompts, by the user and by the agents").

A check's code says HOW it checks; what it checks against is often a list of house choices: the advice for each
function STACK forbids, the words that mean a text isn't finished, the answer tests that look only at the form,
the other forms of a model answer the build tries. Those lists live here as files:

- ours: definitions/checks/<name>.json, shipped with the app, {"_about": ..., "value": ...};
- the person's own copy: <MY_CHECKS_DIR or my_checks/>/<name>.json (untracked; in the desktop app, their data
  folder, webapp/server/desktop.py), used in ours' place on their computer only.

A check reads its list when it runs (value()), never at import, so a change applies at the next check. A
person's copy that can't be read or doesn't have the list's shape is never used: ours runs, and the page says why
(problem()). A broken file never fails a build. Saving checks the shape first (save_mine refuses, ListRefused).

What is NOT here: STACK's own facts (the names it forbids, its functions' arguments: agents/stack_forbidden_names.py,
generated from STACK's source), which a person can't change by wishing.
"""

import json
import os
import re
from dataclasses import dataclass
from typing import Callable, Optional

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OURS_DIR = os.path.join(_PROJECT_ROOT, "definitions", "checks")
MY_CHECKS_ENV = "MY_CHECKS_DIR"


class ListRefused(ValueError):
    """A list that doesn't have its shape: nothing was saved; the message says what is wrong, in words."""


def _strings(value, what: str) -> None:
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise ListRefused(f"{what} is a list of words, none empty")


def _check_alternatives(value) -> None:
    if not isinstance(value, dict) or not value:
        raise ListRefused("the list is each function's name, then the advice")
    for name, advice in value.items():
        if not re.fullmatch(r"[A-Za-z_%][A-Za-z0-9_%]*", name):
            raise ListRefused(f"{name!r} isn't a function's name")
        if not isinstance(advice, str) or not advice.strip():
            raise ListRefused(f"{name}: the advice is empty")


def _check_placeholders(value) -> None:
    if not isinstance(value, dict) or set(value) != {"words", "phrases"}:
        raise ListRefused("the list has `words` and `phrases`, nothing else")
    _strings(value["words"], "words")
    _strings(value["phrases"], "phrases")


def _check_form_only(value) -> None:
    from agents.answer_tests import ANSWER_TEST_TABLE
    _strings(value, "the list")
    unknown = [name for name in value if name not in ANSWER_TEST_TABLE]
    if unknown:
        raise ListRefused(f"no answer test called {', '.join(map(repr, unknown))}")


def _check_answers_tried(value) -> None:
    if not isinstance(value, list) or not value:
        raise ListRefused("the list is each answer's label and its Maxima")
    for entry in value:
        if not isinstance(entry, dict) or set(entry) != {"label", "maxima"}:
            raise ListRefused("each answer is {\"label\": ..., \"maxima\": ...}")
        if not str(entry["label"]).strip() or not str(entry["maxima"]).strip():
            raise ListRefused("an answer's label or Maxima is empty")
        try:
            str(entry["maxima"]).format(tans="ta")
        except (KeyError, IndexError, ValueError):
            raise ListRefused(f"{entry['label']}: the Maxima may name only {{tans}}, the model answer") from None


@dataclass(frozen=True)
class CheckList:
    name: str
    title: str
    step: str                  # the step that reads it (agents/pipeline_steps.py)
    check: Callable            # raises ListRefused on a value without the list's shape


LISTS = {spec.name: spec for spec in (
    CheckList("forbidden_alternatives", "What to use instead of a forbidden function", "forbidden_names",
              _check_alternatives),
    CheckList("placeholder_words", "Words that mean a text isn't finished", "engine_check", _check_placeholders),
    CheckList("form_only_tests", "Answer tests that look only at the form", "form_only", _check_form_only),
    CheckList("answers_tried", "Other forms of the model answer tried", "answers_tried", _check_answers_tried),
)}


def my_checks_dir() -> str:
    return os.environ.get(MY_CHECKS_ENV) or os.path.join(_PROJECT_ROOT, "my_checks")


def _read(path: str):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def ours(name: str):
    """Our list, as shipped."""
    return _read(os.path.join(OURS_DIR, f"{LISTS[name].name}.json"))["value"]


def about(name: str) -> str:
    return _read(os.path.join(OURS_DIR, f"{LISTS[name].name}.json")).get("_about", "")


def _mine_path(name: str) -> str:
    return os.path.join(my_checks_dir(), f"{LISTS[name].name}.json")


def _mine(name: str) -> tuple:
    """(the person's list or None, why it can't be used or "")."""
    path = _mine_path(name)
    if not os.path.exists(path):
        return None, ""
    try:
        value = _read(path)["value"]
        LISTS[name].check(value)
    except (OSError, ValueError, KeyError, TypeError) as problem:
        return None, f"Your copy isn't used, ours is: {problem}"
    return value, ""


def value(name: str):
    """The list a check reads now: the person's own copy when there is a usable one, else ours."""
    mine, _problem = _mine(name)
    return ours(name) if mine is None else mine


def problem(name: str) -> str:
    """Why the person's copy isn't used ("" when there is none, or it is)."""
    return _mine(name)[1]


def save_mine(name: str, new_value) -> None:
    """Keep the person's own copy; refused, with nothing written, when it doesn't have the list's shape."""
    LISTS[name].check(new_value)
    if new_value == ours(name):
        reset_mine(name)   # the same as ours: no copy, so a later change of ours reaches them
        return
    os.makedirs(my_checks_dir(), exist_ok=True)
    with open(_mine_path(name), "w", encoding="utf-8") as f:
        json.dump({"value": new_value}, f, ensure_ascii=False, indent=2)
        f.write("\n")


def reset_mine(name: str) -> None:
    """Back to ours: the person's copy is deleted."""
    try:
        os.remove(_mine_path(name))
    except FileNotFoundError:
        pass


def text(name: str) -> str:
    """The list as the person's checks read it, as JSON text: what an assistant reads and edits."""
    return json.dumps(value(name), ensure_ascii=False, indent=2)


def save_text(name: str, new_text: str) -> str:
    """Save the person's copy from JSON text (an assistant's edit); the text as it now reads."""
    try:
        new_value = json.loads(new_text)
    except ValueError as error:
        raise ListRefused(f"that isn't JSON any more ({error})") from None
    save_mine(name, new_value)
    return text(name)


def view(name: str) -> dict:
    """One list as the Pipeline page shows it."""
    mine, why = _mine(name)
    return {"name": name, "title": LISTS[name].title, "about": about(name), "step": LISTS[name].step,
            "ours": ours(name), "mine": mine, "problem": why}


def views_for(step: str) -> list:
    return [view(name) for name, spec in LISTS.items() if spec.step == step]


def placeholder_patterns() -> tuple:
    """(whole words, any-case phrases) as two patterns, from the list now (agents/stack_api_client.py)."""
    words = value("placeholder_words")
    return (re.compile(r"\b(?:" + "|".join(re.escape(w) for w in words["words"]) + r")\b"),
            re.compile("|".join(re.escape(p) for p in words["phrases"]), re.IGNORECASE))


def form_only_tests() -> frozenset:
    return frozenset(value("form_only_tests"))


def answers_tried() -> tuple:
    """((label, Maxima), ...), as agents/qtest_observation.py's forms."""
    return tuple((entry["label"], entry["maxima"]) for entry in value("answers_tried"))


def alternative(name: str) -> Optional[str]:
    return value("forbidden_alternatives").get(name)
