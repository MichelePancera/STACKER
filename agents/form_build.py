"""
Small steps since 2026-12-29: one short form filled in by a small model, everything else code's
(the form: agents/question_form.py; why and the measures: docs/small_steps_pipeline.md).

THE ROAD OF ONE QUESTION (build_form):
1. The form filler writes the whole form from the plan; `candidates` of them at once, the first that STACK
   accepts kept (generate and test: STACK and code choose, not another model).
2. Code reads it, computes it on hundreds of draws in one render, picks the variants, writes the question
   (agents/question_form.py), then runs the same checks as every build (agents/authoring_loop.py).
3. What is wrong goes back named by the form's own labels, and the form filler replies with those fields only;
   at most `rounds` rounds. The same problem three times running: a fresh form, told what went wrong.
4. The blind solver answers two variants as a student. Where it disagrees, it is asked again twice; when it never
   finds the right answer, the form filler looks: its answer kept (KEEP, noted for the review) or mended.

The person sees the text and one variant's values as soon as a form reads (agents/first_look.py).
"""

import contextvars
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

from agents import first_look, question_form
from agents.agent_settings import live_settings
from agents.authoring_loop import RoundFailure, check_fields, check_with_engine
from agents.definitions import agent_prompt
from agents.progress_log import emit
from agents.question_form import FormProblem
from agents.retrieved_authoring import BuildResult
from agents.rules import with_rules
from agents.seed_choice import with_deployed_seeds
from agents.small_steps_format import parse_answers
from agents.small_steps_sheet import check_xml
from agents.stack_api_client import StackApiClient, _xml_with_seeds

AGENTS = ("form_filler", "solver")
SOLVED = 2          # variants the blind solver answers
SOLVER_TRIES = 3    # its tries at one where it disagrees, before the form filler is asked
IN_STACKS_WORDS = ("(In STACK's words: ta1 is the right answer to ans1, m1_2 its second MISTAKE, prt_ans1 its marking, "
                   "node 0 the CHECK.)")
FIX = ("Reply only with the fields to change, each whole and under its label (a box's under its `BOX ansN: type` line; all of "
       "its MISTAKE or OPTION lines together).")
_UNSUPPORTED = re.compile(r"^\W*UNSUPPORTED\W*:?\s*(.*)$", re.M)
_forms = {}          # a finished draft's fields -> its form, so the next round of a review changes fields, not everything


class _Unsupported(Exception):
    """The plan needs an answer box the form doesn't have."""


class _Unreachable(Exception):
    """STACK's engine isn't answering."""


class _Try:
    """One form on its way: its fields as written, and what the last look found."""

    def __init__(self, source: list):
        self.source = source
        self.form = None
        self.problems = []
        self.fields = ""
        self.xml = None
        self.chosen, self.numeric = [], set()
        self.checked = None      # EngineChecked, once the engine has seen it
        self.warnings = []

    @property
    def passed(self) -> bool:
        return self.checked is not None and not self.problems


class FormBuild:
    def __init__(self, plan: str, *, question_title: str, settings: dict, existing_fields: str, instruction: str,
                 client, bank_root: Optional[str], backends: dict):
        self.plan, self.title, self.settings = plan, question_title, settings
        self.existing, self.instruction = (existing_fields or "").strip(), (instruction or "").strip()
        self.client, self.bank_root, self.backends = client, bank_root, backends
        self.types = [t for t in settings["input_types"] if t in question_form.TYPES]
        self.systems = {"form_filler": with_rules(agent_prompt("form_filler", input_types=", ".join(self.types)), bank_root,
                                                  can_ask=False),
                        "solver": agent_prompt("solver")}
        self.responses, self.failures, self.notes = [], [], []
        self.missed_tests = set()
        self.round = 0

    # --- The model ---------------------------------------------------------------------------------

    def _call(self, agent: str, message: str) -> str:
        response = self.backends[agent].generate(system_prompt=self.systems[agent], user_message=message, agent_label=agent,
                                                 strip_code_fence=False)
        self.responses.append(response)
        return response.text or ""

    def _ask_form(self, message: str) -> str:
        reply = self._call("form_filler", message)
        unsupported = _UNSUPPORTED.search(reply)
        if unsupported and "TEXT" not in reply:
            raise _Unsupported(unsupported.group(1).strip()[:200] or "another kind of answer box")
        return reply

    def _plan(self) -> str:
        parts = [f"THE PLAN:\n{self.plan.strip()}"]
        if self.instruction:
            parts.append(f"CHANGE ASKED FOR (it wins over the plan):\n{self.instruction}")
        return "\n\n".join(parts)

    def _new_form(self, avoid: tuple = ()) -> _Try:
        message = "Fill in the form.\n\n" + self._plan()
        if self.existing:
            message += f"\n\nTHE QUESTION SO FAR, as STACK's fields (keep what the change doesn't touch):\n{self.existing}"
        if avoid:
            message += "\n\nAN EARLIER FORM FAILED ON THIS; do it another way:\n" + "\n".join(f"- {p}" for p in avoid)
        reply = self._ask_form(message)
        return _Try(question_form.split(reply))

    def _mend(self, one: _Try, problems: list, may_keep: bool = False) -> Optional[_Try]:
        """The form with the fields the model changed; None when it keeps its form (may_keep)."""
        message = "\n\n".join([
            "Mend the form.", self._plan(), f"YOUR FORM:\n{question_form.show(one.source)}",
            "WHAT IS WRONG:\n" + "\n".join(f"- {p}" for p in problems)
            + (f"\n{IN_STACKS_WORDS}" if re.search(r"\bta\d|\bm\d+_\d|prt_|node \d", " ".join(problems), re.I) else ""),
            FIX + (" If your answer is right, reply only `KEEP`." if may_keep else "")])
        reply = self._ask_form(message)
        if may_keep and re.match(r"^\W*KEEP\b", reply.strip()):
            return None
        return _Try(question_form.merge(one.source, reply))

    # --- Code's checks -----------------------------------------------------------------------------

    def _look(self, one: _Try) -> _Try:
        """Everything short of the test cases: the form read, computed on many draws, written as a question."""
        try:
            form = one.form = question_form.parse_form(one.source, self.types)
        except FormProblem as problem:
            one.problems = problem.problems
            return one
        rows = question_form.sample_rows(form) or [[]]
        data, error = self.client.render(check_xml(question_form.probe_code(form, rows), "fp_report", "FORMREPORT"))
        if error is not None and "Could not reach" in error:
            raise _Unreachable(error)
        probe = question_form.read_probe((data or {}).get("questionrender", ""))
        if probe is None:
            one.problems = [f"STACK's Maxima can't read the form's expressions: {_short(error or 'no answer', 500)}"]
            return one
        wanted = self.settings["variants"]
        one.problems = question_form.probe_problems(form, probe, rows, wanted)
        chosen = question_form.choose_rows(form, probe, rows, wanted)
        if one.problems or not chosen:
            one.problems = one.problems or ["ONLY IF: no variant is left."]
            return one
        one.problems = question_form.mend_shown(form, probe)
        if one.problems:
            return one
        answers = [cells.split(" & ") for _n, whys, cells, _s in probe.rows if not whys]
        numeric = {box.name for at, box in enumerate(form.boxes)
                   if all(not question_form.names_in(row[at]) - {"matrix"} for row in answers if at < len(row))}
        one.chosen, one.numeric = chosen, numeric
        first_look.look(self._write(one), whole=True)
        return one

    def _write(self, one: _Try, follow_tests: bool = True) -> str:
        """The question written from the form, and the checks every build gets before STACK's."""
        one.fields = question_form.fields(one.form, one.chosen, one.numeric, follow_tests)
        checked = check_fields(one.fields, "", self.plan, "", self.title, self.client, (), say=_quiet)
        one.fields, one.problems = checked.fields, list(checked.problems)
        self.notes += [n for n in checked.name_fixes if n not in self.notes]
        if checked.xml is not None:
            one.xml = with_deployed_seeds(checked.xml, [str(k) for k in range(1, len(one.chosen) + 1)] if one.form.values else [])
        return one.fields

    def _engine(self, one: _Try) -> _Try:
        """STACK's own verdict on a form that reads."""
        self._verdict(one)
        if one.problems and one.checked and "Right from a wrong " in one.fields:
            # Code's own test of a follow-through (a wrong earlier answer) can break where the plan never goes, a
            # determinant of 0: without it the route is only named for the review.
            self._write(one, follow_tests=False)
            self._verdict(one)
        return one

    def _verdict(self, one: _Try) -> None:
        if one.problems or one.xml is None:
            return
        one.checked = check_with_engine(one.xml, self.client, self.bank_root, missed_before=self.missed_tests)
        one.xml, one.warnings = one.checked.xml, list(one.checked.warnings)
        result = one.checked.check_result
        one.problems = list(one.checked.observation.problems)
        if result is not None and not result.passed:
            if result.connection_error:
                raise _Unreachable(result.connection_error)
            one.problems += list(result.messages)

    def _failed(self, one: _Try) -> None:
        self.failures.append(RoundFailure(self.round, "\n".join(one.problems)))
        emit("stack_api" if one.checked else "pipeline", "round_failed", "\n".join(one.problems)[:1500])

    # --- The rounds --------------------------------------------------------------------------------

    def _start(self) -> _Try:
        """The first form STACK accepts of `candidates` asked at once; else the one with the least wrong."""
        kept = _forms.get(self.existing) if self.existing and self.instruction else None
        if kept:
            mended = self._mend(_Try(kept), [f"The person asked: {self.instruction}"])
            return self._engine(self._look(mended))
        count = self.settings["candidates"]
        emit("form_filler", "form", "filling in the form" + (f", {count} at once..." if count > 1 else "..."))
        tried, stopped = [], []
        pool = ThreadPoolExecutor(max_workers=count)
        try:
            waiting = [pool.submit(contextvars.copy_context().run, self._new_form) for _ in range(count)]
            for done in as_completed(waiting):
                try:
                    one = self._engine(self._look(done.result()))
                except _Unsupported as why:
                    stopped.append(why)
                    continue
                tried.append(one)
                if one.passed:
                    break
        finally:
            pool.shutdown(wait=True)   # every call is paid for: its cost is in this build's
        if not tried or len(stopped) * 2 > count:
            raise stopped[0]
        return min(tried, key=lambda one: (len(one.problems), one.checked is None))

    def run(self) -> BuildResult:
        self.round = 1
        one = self._start()
        same, last, solved, tidied = 0, None, False, False
        while True:
            if one.passed:
                display = _twice(one.warnings)
                if display and not tidied and self.round < self.settings["rounds"]:
                    # Right but clumsy on the page (a sign twice): one try at the text, kept only if it still passes.
                    tidied = True
                    better = self._engine(self._look(self._mend(one, display + [
                        "Put the whole expression in one pair of braces, in TEXT and SOLUTION: `{@a*x+b@}`."])))
                    if better.passed and len(_twice(better.warnings)) < len(display):
                        one = better
                if not solved:
                    solved = True
                    wrong = self._solve(one)
                    if wrong and self.round < self.settings["rounds"]:
                        mended = self._mend(one, wrong, may_keep=True)
                        if mended is not None:
                            self.failures.append(RoundFailure(self.round, "\n".join(wrong)))
                            self.round += 1
                            solved = False
                            one = self._engine(self._look(mended))
                            continue
                    if wrong:
                        self.notes.append("A blind student never found the right answer below; the form filler kept it. "
                                          "Worth a look in the review:\n" + "\n".join(wrong))
                return self._result(one, True, "passed")
            self._failed(one)
            if self.round >= self.settings["rounds"]:
                return self._result(one, False, "author_failed")
            same = same + 1 if one.problems == last else 0
            last = list(one.problems)
            self.round += 1
            emit("form_filler", "mend", f"round {self.round}: mending what was wrong...")
            one = self._new_form(tuple(last)) if same >= 2 else self._mend(one, one.problems)
            one = self._engine(self._look(one))

    def _solve(self, one: _Try) -> list:
        """What the blind solver never got right, in words for the form filler; [] when it agrees or can't tell."""
        from agents.small_steps import _grade, _solver_view
        if not live_settings().get("solver").enabled:
            return []
        seeds = re.findall(r"<deployedseed>\s*(\d+)\s*</deployedseed>", one.xml)[:SOLVED] or [None]
        boxes = one.form.boxes
        emit("solver", "solving", f"a student solves {len(seeds)} variant(s), seeing only what a student sees...")

        def attempt(xml: str, view: str, options: dict, teacher: dict) -> dict:
            """box -> the answer that was wrong."""
            try:
                answers = parse_answers(self._call("solver", "The question, as you see it:\n\n" + view), boxes)
            except Exception:  # noqa: BLE001 - the solver is a check: its failure stops nothing
                return {}
            wrong = {n: f"option {options[n].get(p.strip(), p)}" for n, p in answers.items()
                     if n in teacher and p.strip() in options[n] and p.strip() != teacher[n]}
            typed = {n: p for n, p in answers.items() if n not in teacher and _box(boxes, n).type != "checkbox"}
            scores = _grade(xml, self.client, typed) if typed else None
            return {**wrong, **{n: f"`{typed[n]}`" for n in typed if scores and scores.get(f"prt_{n}") == 0}}

        def variant(seed) -> list:
            xml = _xml_with_seeds(one.xml, [seed]) if seed else one.xml
            data, error = self.client.render(xml)
            if error is not None or not data:
                return []
            view, options, teacher = _solver_view(data, boxes)
            tries = [attempt(xml, view, options, teacher)]
            while tries[-1] and len(tries) < SOLVER_TRIES:
                tries.append(attempt(xml, view, options, teacher))
            note = re.sub(r"\\[()]|<[^>]+>|[{}]", "", data.get("questionnote", "")).split(": ", 1)[-1]
            always = [n for n in tries[0] if all(n in t for t in tries)]
            return [f"BOX {n}: on the variant {note}, a student who saw only TEXT answered {', '.join(t[n] for t in tries)}; "
                    f"your ANSWER marks that wrong. Either ANSWER is wrong, or TEXT doesn't say what is wanted." for n in always]
        with ThreadPoolExecutor(max_workers=len(seeds)) as pool:
            found = [line for lines in pool.map(lambda s: contextvars.copy_context().run(variant, s), seeds) for line in lines]
        emit("solver", "disagrees" if found else "agrees", "; ".join(found) or "the student's answers are the right answers")
        return found

    def _result(self, one: Optional[_Try], passed: bool, reason: str) -> BuildResult:
        if passed:
            _forms[one.fields.strip()] = one.source
            self.notes.append("Checked by code and the engine: every condition, answer and mistake on each variant students get, "
                              "every test case on STACK. By AI: a blind student solved it. By a person: not yet; passing "
                              "checks are not a person's approval.")
        else:
            emit("pipeline", "stopped", f"Small steps could not produce a draft that passes the STACK API ({reason}).")
        checked = one.checked if one else None
        return BuildResult(
            succeeded=passed, final_xml=one.xml if one else None, final_fields=(one.fields or None) if one else None,
            stopped_reason=reason, rounds_used=self.round, responses=self.responses, deviations="\n".join(self.notes),
            round_failures=self.failures, warnings=one.warnings if passed else [],
            observations=list(getattr(getattr(checked, "check_result", None), "observations", None) or []) if passed else [],
            probes=getattr(getattr(checked, "observation", None), "table", "") if passed else "")


def _twice(warnings: list) -> list:
    """The warnings on a sign printed twice, the slip on the page worth one more call."""
    return [w for w in warnings if w.startswith("Variant ") and "sign written twice" in w]


def _box(boxes: list, name: str):
    return next(box for box in boxes if box.name == name)


def _short(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + " [...]"


def _quiet(*_args, **_named) -> None:
    pass


def build_form(plan: str, *, question_title: str, settings: dict, existing_fields: str = "", instruction: Optional[str] = None,
               stack_api_client: Optional[StackApiClient] = None, bank_root: Optional[str] = None,
               backends: Optional[dict] = None) -> tuple:
    """
    (BuildResult, None), or (None, why) when the plan needs an answer box the form doesn't have (the caller then
    hands it to the pipeline's `otherwise`). `settings`: rounds, candidates, variants, input_types.
    """
    client = stack_api_client or StackApiClient()
    if backends is None:
        from agents.backend_router import build_backend
        backends = {agent: build_backend(agent) for agent in AGENTS}
    build = FormBuild(plan, question_title=question_title, settings=settings, existing_fields=existing_fields,
                      instruction=instruction or "", client=client, bank_root=bank_root, backends=backends)
    emit("pipeline", "phase_start", "=== Build, in small steps: one form filled in, the rest by code and STACK ===", header=True)
    try:
        with first_look.watching(client):
            return build.run(), None
    except _Unsupported as why:
        emit("pipeline", "unsupported", f"Small steps can't build this yet ({why}): the AI author builds it.")
        return None, str(why)
    except _Unreachable as error:
        emit("stack_api", "unreachable", f"UNREACHABLE: {error}")
        build.failures.append(RoundFailure(build.round, f"UNREACHABLE: {error}"))
        return build._result(None, False, "api_unreachable"), None
