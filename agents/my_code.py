"""
A person's own code for a check (issue #66 part 4, Michele, 2026-11-26: the code between the assistants editable
"just like the documentation and the prompts, by the user and by the agents").

WHICH CODE. The checks the build runs from the list of its steps (agents/pipeline_steps.py: those with a `run`):
nothing out of place, forbidden names, functions called rightly, +c, silent marks, form-only full marks, one
feedback for a wrong matrix, answers read too early. Each is one module of plain Python, a function that takes the
draft and returns its problems. A person's copy is that whole module, changed, kept at
<MY_CODE_DIR>/<module>.py, and its function runs in ours' place on their computer.

ONLY WHERE THE CODE RUNS ON THE PERSON'S OWN COMPUTER. MY_CODE_DIR is set by the desktop app (webapp/server/desktop.py),
or by a developer in their .env; with it unset (a server, a hosted app) nothing here loads, whatever files are in a
folder: the rule is in the loader, not the page (docs/webapp_plan.md §5.2: a person's code never runs on IDEMS's
servers; there, a change to code is a pull request to the project).

THE GATE. Before a copy is kept, it must load, have the check's function, and give a list of problems (words) on
every sample draft (definitions/checks/sample_drafts.json) within a few seconds each. Not the check's tests: the
desktop app ships neither pytest nor tests/ (packaging/runtime_files.py). What the gate can't know is whether the
copy is RIGHT, so the person sees where it says otherwise than ours on those drafts, and the build's summary names
every check that ran as the person's code. A copy that crashes during a build isn't trusted for that draft: ours
runs, and the progress log says so.

AN ASSISTANT'S CHANGE IS A PROPOSAL. An assistant writes it at <MY_CODE_DIR>/proposed/<module>.py
(agents/instructions_tool.py, when the person asked); it runs only after the person reads it and presses Accept on
the Assistants page, which puts it through the same gate.
"""

import ctypes
import importlib.util
import json
import os
import threading
from typing import Callable, Optional

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MY_CODE_ENV = "MY_CODE_DIR"
SAMPLES = os.path.join(_PROJECT_ROOT, "definitions", "checks", "sample_drafts.json")
SECONDS_A_DRAFT = 5


class CodeRefused(ValueError):
    """A copy that didn't pass the gate: nothing was kept; the message says why, in words."""


def code_steps() -> dict:
    """{step name: (module, function)} of the checks whose code a person may change."""
    from agents.pipeline_steps import STEPS
    return {name: (step.module, step.function) for name, step in STEPS.items() if step.run is not None}


def my_code_dir() -> Optional[str]:
    """The person's code folder, or None where their code mustn't run (no MY_CODE_DIR)."""
    return os.environ.get(MY_CODE_ENV) or None


def available() -> bool:
    return my_code_dir() is not None


def _file(step: str, proposed: bool = False) -> str:
    module = code_steps()[step][0].rsplit(".", 1)[-1]
    return os.path.join(my_code_dir(), *(("proposed",) if proposed else ()), f"{module}.py")


def ours(step: str) -> str:
    """Our code for the step, as shipped (the module's source; the desktop app ships these files as data)."""
    module = code_steps()[step][0]
    with open(os.path.join(_PROJECT_ROOT, *module.split(".")) + ".py", encoding="utf-8") as f:
        return f.read()


def _read(path: str) -> Optional[str]:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def mine(step: str) -> Optional[str]:
    return _read(_file(step)) if available() else None


def proposed(step: str) -> Optional[str]:
    return _read(_file(step, proposed=True)) if available() else None


def _load(step: str, source: str) -> Callable:
    """The step's function from `source`, loaded as a module of its own (never replacing ours)."""
    module_name, function = code_steps()[step]
    spec = importlib.util.spec_from_loader(f"stacker_mine_{step}", loader=None)
    module = importlib.util.module_from_spec(spec)
    module.__file__ = f"<your copy of {module_name}>"
    try:
        exec(compile(source, module.__file__, "exec"), module.__dict__)  # noqa: S102 - the person's own code, on their own computer (see the docstring)
    except Exception as error:  # noqa: BLE001 - whatever is wrong with it, it is said in words
        raise CodeRefused(f"it doesn't load: {type(error).__name__}: {error}") from None
    found = getattr(module, function, None)
    if not callable(found):
        raise CodeRefused(f"it has no function {function}(), the one the build calls")
    return found


def _samples() -> list:
    with open(SAMPLES, encoding="utf-8") as f:
        return json.load(f)["value"]


def _call(step: str, function: Callable, sample: dict) -> list:
    """The step's function on one sample draft, as the build calls it (agents/pipeline_steps.py's Step.run)."""
    from agents.author_fields import parse_author_fields
    from agents.pipeline_steps import STEPS, Draft
    try:
        parsed = parse_author_fields(sample["fields"])
    except ValueError:
        return []   # the build calls no check on fields that don't parse
    draft = Draft(fields=sample["fields"], parsed=parsed, existing=sample["existing"], topic=sample["topic"])
    return STEPS[step].run(draft, function)


def _within_time(run: Callable) -> list:
    """`run()`'s answer, or CodeRefused when it takes longer than SECONDS_A_DRAFT (its thread is then ended)."""
    answer: dict = {}

    def target():
        try:
            answer["value"] = run()
        except Exception as error:  # noqa: BLE001
            answer["error"] = error
    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(SECONDS_A_DRAFT)
    if thread.is_alive():
        # Given up on, a loop that never ends would go on at full speed until the app closes (found 2026-12-28:
        # the test suite's own endless loop held one worker's processor for the rest of the run). Python raises
        # this in the thread at its next step; code waiting inside a C call, or catching everything, is not reached.
        ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(thread.ident), ctypes.py_object(SystemExit))
        raise CodeRefused(f"it took longer than {SECONDS_A_DRAFT} seconds on a draft")
    if "error" in answer:
        error = answer["error"]
        raise CodeRefused(f"it stopped with {type(error).__name__}: {error}")
    return answer["value"]


def gate(step: str, source: str) -> list:
    """
    Put a copy through the gate: CodeRefused when it fails, else the drafts where it says otherwise than ours,
    one line each ([] when it agrees everywhere).
    """
    function = _load(step, source)
    ours_function = _load(step, ours(step))
    differences = []
    for sample in _samples():
        said = _within_time(lambda: _call(step, function, sample))
        if not isinstance(said, list) or not all(isinstance(p, str) for p in said):
            raise CodeRefused(f"on the draft '{sample['name']}' it didn't give a list of problems in words")
        expected = _call(step, ours_function, sample)
        if said != expected:
            differences.append(f"{sample['name']}: ours finds {len(expected)} problem(s), yours {len(said)}")
    return differences


def save_mine(step: str, source: str) -> list:
    """Keep the person's copy, through the gate; the differences from ours on the sample drafts."""
    if not available():
        raise CodeRefused("a check's code is changed in the desktop app; here it is a pull request to the project")
    if source == ours(step):
        reset_mine(step)
        return []
    differences = gate(step, source)
    os.makedirs(my_code_dir(), exist_ok=True)
    with open(_file(step), "w", encoding="utf-8") as f:
        f.write(source)
    _cache.pop(step, None)
    return differences


def reset_mine(step: str) -> None:
    if not available():
        return
    for path in (_file(step),):
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
    _cache.pop(step, None)


def propose(step: str, source: str) -> None:
    """An assistant's change, kept apart until the person accepts it (it doesn't run)."""
    if not available():
        raise CodeRefused("a check's code is changed in the desktop app; here it is a pull request to the project")
    os.makedirs(os.path.dirname(_file(step, proposed=True)), exist_ok=True)
    with open(_file(step, proposed=True), "w", encoding="utf-8") as f:
        f.write(source)


def accept(step: str) -> list:
    """The person accepts an assistant's proposal: through the gate, then it is theirs; the differences."""
    source = proposed(step)
    if source is None:
        raise CodeRefused("there is no proposal to accept")
    differences = save_mine(step, source)
    discard(step)
    return differences


def discard(step: str) -> None:
    if not available():
        return
    try:
        os.remove(_file(step, proposed=True))
    except FileNotFoundError:
        pass


# The person's functions, loaded once per change of their file: {step: (modification time, function)}.
_cache: dict = {}


def function(step: str) -> Optional[Callable]:
    """The person's function for the step, when their code may run here and their copy loads; else None (ours)."""
    if not available() or step not in code_steps():
        return None
    path = _file(step)
    try:
        stamp = os.path.getmtime(path)
    except OSError:
        return None
    cached = _cache.get(step)
    if cached and cached[0] == stamp:
        return cached[1]
    try:
        loaded = _load(step, _read(path) or "")
    except CodeRefused:
        loaded = None
    _cache[step] = (stamp, loaded)
    return loaded


def in_use() -> list:
    """The steps whose code runs as the person's own now, for the build's summary to the Planner."""
    return [step for step in code_steps() if function(step) is not None]


def view(step: str) -> dict:
    """What the Assistants page shows of a step's code."""
    return {"step": step, "available": available(), "module": code_steps()[step][0],
            "function": code_steps()[step][1], "mine": mine(step) is not None,
            "proposed": proposed(step)}
