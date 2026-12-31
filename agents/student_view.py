"""
The students' tools: a question exactly as a Moodle student gets it, and
nothing more (session 3 of docs/batch_work_plan.md, 2026-10-22; the two
students agreed in the log of 2026-10-22, near midnight).

BLIND BY CODE, NOT BY PROMPT. A student agent works through a BlindQuestion
and never holds the XML: the question is kept inside it, and its three
methods answer only with what a student's screen shows.
- show:   the question text of one variant, each input as a box (with its
          options for a choice input, and the text a box starts with);
- check:  how STACK reads one answer (Moodle's validation line);
- submit: the answers marked: a score and the feedback per feedback box,
          then the worked solution, as Moodle shows it after an attempt.
Never sent to the agent: the question variables, the model answers (STACK's
`samplesolution`), the PRTs and their names, the answer notes, the
question note, the test cases, the plan.

Inputs a student drags or draws (Parsons, a graph) are hidden boxes in
STACK's reply; the tools name them and leave them out.

Engine calls only (the local STACK-API), no model. Each method returns text
for the model and never raises: an engine failure is a line it can read.
"""
import json
import re
from typing import Optional

from agents.preview_service import with_preview_seed
from agents.review_checks import MATHS_NOTE, _as_text
from agents.stack_api_client import _DEPLOYED_SEED, explicit_specificfeedback, with_check_seeds

_STACK_QUESTION = re.compile(r"<question type=\"stack\">.*?</question>", re.S)
_INPUT_TAG = re.compile(r"\[\[input:([A-Za-z0-9_]+)\]\]")
_VALIDATION_TAG = re.compile(r"\[\[validation:[A-Za-z0-9_]+\]\]")
_FEEDBACK_TAG = re.compile(r"\[\[feedback:([A-Za-z0-9_]+)\]\]")
_MATRIX = re.compile(r"\s*(?:matrix\((.*)\)|(\[.*\]))\s*", re.S)
_CHOICE_TYPES = ("radio", "dropdown", "checkbox")
# How many times one student may submit: enough to try a dozen forms, few
# enough that a model stuck in a loop stops.
MAX_SUBMISSIONS = 20
# How many tries one call may carry (Michele, 2026-11-02: "students should not take so long").
# In team run 4 each student spent about 19 model rounds, 85 s, on its 20 submissions, one or two
# a round; its findings came as often from its last tries as from its first, so the tries stay and
# the rounds go: several in one call.
MAX_PER_CALL = 10


def _matrix_cells(name: str, value: str, height=None) -> Optional[dict]:
    """
    'matrix([1,2],[3,4])' -> {name_sub_0_0: '1', ...}: /grade wants one key per cell (as Moodle's form sends). [[1,2],[3,4]] and,
    for one row or one column, [1,2] fill the boxes as well; None for anything else.

    A practice student wrote [[1,0,1]], was told STACK couldn't read it, and reported the question for it: the text went to the
    teacher saying "Enter it as matrix([x, y, z])" over three plain boxes (T55, 2026-12-31).
    """
    match = _MATRIX.fullmatch(value)
    rows = re.findall(r"\[([^\[\]]*)\]", match.group(1) or match.group(2)) if match else []
    if not rows:
        return None
    cells = {}
    for i, row in enumerate(rows):
        depth, current, entries = 0, "", []
        for ch in row:
            depth += ch in "(["
            depth -= ch in ")]"
            if ch == "," and depth == 0:
                entries.append(current)
                current = ""
            else:
                current += ch
        entries.append(current)
        for j, entry in enumerate(entries):
            cells[f"{name}_sub_{i}_{j}"] = entry.strip()
    if len(rows) == 1 and str(height or 1) == str(len(cells)):   # [1,2,3] into a column
        return {f"{name}_sub_{j}_0": entry for j, entry in enumerate(cells.values())}
    return cells


def _configuration(detail: dict) -> dict:
    config = detail.get("configuration") or {}
    if isinstance(config, str):
        try:
            config = json.loads(config)
        except ValueError:
            config = {}
    return config if isinstance(config, dict) else {}


class BlindQuestion:
    """One question as a student meets it. See the module docstring for what never leaves it."""

    def __init__(self, xml: str, client, language: Optional[str] = None):
        prepared = with_check_seeds(explicit_specificfeedback(xml))
        self.__xml = prepared
        self.__client = client
        self.__language = language
        self._seeds = [int(seed) for seed in _DEPLOYED_SEED.findall(prepared)] or [1]
        self._inputs = {}           # name -> (type, config), learnt from the first render
        self._boxes = {}            # PRT name -> its feedback box's number, in reading order
        self.submissions = 0
        self.seen_solution = set()  # variants whose worked solution was shown

    @property
    def variants(self) -> int:
        return len(self._seeds)

    # --- the engine, behind the class -------------------------------------------------

    def __body(self, seed: int, answers: dict) -> dict:
        from agents.preview_service import with_preview_language
        xml = with_preview_seed(self.__xml, seed)
        if self.__language:
            xml = with_preview_language(xml, self.__language)
        question = _STACK_QUESTION.search(xml)
        definition = question.group(0) if question else xml
        return {"questionDefinition": f"<quiz>\n{definition}\n</quiz>", "answers": answers, "seed": seed,
                "renderInputs": "stack1__", "readOnly": False}

    def __ask(self, route: str, body: dict) -> tuple:
        return self.__client.ask(route, body)

    def _seed(self, variant: Optional[int]) -> tuple:
        """(seed, error): variant n (1-based) of the ones this question has."""
        number = 1 if variant in (None, "") else variant
        try:
            number = int(number)
        except (TypeError, ValueError):
            return None, f"Error: variant is a number from 1 to {self.variants}."
        if not 1 <= number <= self.variants:
            return None, f"Error: this question has variants 1 to {self.variants}."
        return self._seeds[number - 1], None

    # --- what the student sees ------------------------------------------------------------

    def _without_prt_names(self, text: str) -> str:
        """
        `text` with each [[feedback:prtX]] tag as "[feedback N]" (STACK's
        replies keep the tags in the feedback below the question and can in
        the worked solution: a PRT's name can give the answer away, B1 of the
        review of 2026-10-22). Validation tags go too.
        """
        text = _VALIDATION_TAG.sub("", text or "")
        return _FEEDBACK_TAG.sub(lambda m: f"[feedback {self._boxes.setdefault(m.group(1), len(self._boxes) + 1)}]",
                                 text)

    def _box(self, name: str, detail: dict) -> str:
        config = _configuration(detail)
        kind = config.get("type") or "?"
        self._inputs[name] = (kind, config)
        render = detail.get("render") or ""
        if "display:none" in render.replace(" ", ""):
            return f"[input {name}: answered by dragging blocks or on a graph; these tools can't operate it, leave it out]"
        if kind in _CHOICE_TYPES:
            options = [f"{key}) {_as_text(label)}" for key, label in (config.get("options") or {}).items() if key != ""]
            how = "one or more option numbers, comma-separated" if kind == "checkbox" else "one option number"
            return f"[input {name}, choose {how}: " + "; ".join(options) + "]"
        if kind == "matrix":
            return (f"[input {name}: a {config.get('height', '?')}x{config.get('width', '?')} grid of boxes, one entry in each: "
                    "a student types no brackets and no matrix(). To fill it with these tools write matrix([row 1],[row 2],...)]")
        starts = re.search(r'\svalue="([^"]*)"', render)
        start_text = f", it starts with: {_as_text(starts.group(1))}" if starts and starts.group(1) else ""
        hint = config.get("syntaxHint") or ""
        hint_text = f", hint shown: {hint}" if hint and config.get("syntaxHintType") == "placeholder" else ""
        return f"[input {name}: type your answer ({kind}){start_text}{hint_text}]"

    def show(self, variant: Optional[int] = None) -> str:
        """The question of one variant, as the student reads it."""
        seed, error = self._seed(variant)
        if error:
            return error
        reply, error = self.__ask("render", self.__body(seed, {}))
        if error is not None:
            return f"Error: STACK could not show the question: {error}"
        inputs = reply.get("questioninputs") or {}
        text = reply.get("questionrender") or ""
        text = _INPUT_TAG.sub(lambda m: self._box(m.group(1), inputs.get(m.group(1)) or {}), text)
        text = _VALIDATION_TAG.sub("", text)
        for prt in _FEEDBACK_TAG.findall(text):
            self._boxes.setdefault(prt, len(self._boxes) + 1)
        text = _FEEDBACK_TAG.sub(lambda m: f"[feedback {self._boxes[m.group(1)]}]", text)
        return f"Variant {self._seeds.index(seed) + 1} of {self.variants}. {MATHS_NOTE}\n\n{_as_text(text)}"

    def _answers(self, answers: dict) -> tuple:
        """(the answers as STACK's form sends them, error): option numbers and matrices expanded."""
        if not self._inputs:
            return None, "Error: look at the question first (show_question)."
        unknown = [name for name in answers if name not in self._inputs]
        if unknown:
            return None, f"Error: the question has no input {', '.join(unknown)}; its inputs are {', '.join(self._inputs)}."
        sent = {}
        for name, value in answers.items():
            kind, _ = self._inputs[name]
            value = str(value).strip()
            if kind == "checkbox":
                for option in [part.strip() for part in value.split(",") if part.strip()]:
                    sent[f"{name}_{option}"] = option
            elif kind == "matrix":
                cells = _matrix_cells(name, value, self._inputs[name][1].get("height")) if value else {}
                if cells is None:
                    return None, (f"Error: {name} is a grid of boxes; with these tools write it as matrix([row 1],[row 2],...). "
                                  "This is about the tool: a student fills the boxes, so it is no fault of the question.")
                sent.update(cells)
            else:
                sent[name] = value
        return sent, None

    def check(self, input_name: str, answer: str, variant: Optional[int] = None) -> str:
        """How STACK reads one answer, before it is marked."""
        seed, error = self._seed(variant)
        if error:
            return error
        sent, error = self._answers({input_name: answer})
        if error:
            return error
        body = self.__body(seed, sent)
        body["inputName"] = input_name
        reply, error = self.__ask("validate", body)
        if error is not None:
            return f"Error: STACK could not read it: {error}"
        return _as_text(reply.get("validation") or "") or "(STACK shows nothing for this answer)"

    def _why_not_read(self, seed: int, answers: dict) -> str:
        """STACK's own words on each answer it refuses: a missing star was told to the teacher as "could not read", no more (T04, 2026-12-30)."""
        left_out = [name for name in self._inputs if not str(answers.get(name, "")).strip()]
        said = [f" Left out: {', '.join(left_out)}."] if left_out else []
        for name, value in answers.items():
            sent, error = self._answers({name: value})
            if error or name in left_out:
                continue
            reply, error = self.__ask("validate", {**self.__body(seed, sent), "inputName": name})
            words = "" if error is not None else _as_text(reply.get("validation") or "")
            if words:
                said.append(f" {name}: {words}")
        return "".join(said)

    def _marked(self, seed: int, answers: dict) -> str:
        """The answers marked on one variant: the mark, then each feedback box as the student sees it."""
        sent, error = self._answers(answers)
        if error:
            return error
        reply, error = self.__ask("grade", self.__body(seed, sent))
        if error is not None:
            return f"Error: STACK could not mark it: {error}"
        if not reply.get("isgradable", True):
            return "Not marked: STACK could not read these answers." + self._why_not_read(seed, answers)
        lines = [f"Variant {self._seeds.index(seed) + 1}. Mark: {round(float(reply.get('score') or 0), 3)} of 1."]
        weights = reply.get("scoreweights") or {}
        for prt, feedback in (reply.get("prts") or {}).items():
            number = self._boxes.setdefault(prt, len(self._boxes) + 1)
            score = (reply.get("scores") or {}).get(prt)
            marks = f" ({score} of 1 for this part)" if score is not None and weights.get(prt) else ""
            lines.append(f"Feedback {number}{marks}: {_as_text(self._without_prt_names(feedback)) or '(none)'}")
        # The feedback below the question, without its tags: when it is only the
        # tags (the usual case: each box's text is listed above), nothing is added.
        general = reply.get("specificfeedback") or ""
        if _as_text(_FEEDBACK_TAG.sub("", _VALIDATION_TAG.sub("", general))):
            lines.append(f"Feedback below the question: {_as_text(self._without_prt_names(general))}")
        return "\n".join(lines)

    def marks(self, answers: dict, seed: int) -> Optional[tuple]:
        """
        For code, never for an agent (it names the PRTs): (PRT -> its score, the feedback a student reads, whether STACK
        marked it) of these answers on this seed; None when STACK doesn't answer. agents/exam.py types an exam with it.
        """
        sent, error = self._answers(answers)
        if error:
            return {}, error, False
        reply, error = self.__ask("grade", self.__body(seed, sent))
        if error is not None:
            return None
        if not reply.get("isgradable", True):
            return {}, "", False
        shown = [_as_text(self._without_prt_names(text)) for text in (reply.get("prts") or {}).values()]
        return ({prt: float(score or 0) for prt, score in (reply.get("scores") or {}).items() if prt != "total"},
                "\n".join(text for text in shown if text), True)

    def submit(self, answers: dict, variant: Optional[int] = None) -> str:
        """The answers marked, as Moodle shows them; the worked solution the first time a variant is submitted."""
        seed, error = self._seed(variant)
        if error:
            return error
        if self.submissions >= MAX_SUBMISSIONS:
            return f"Error: that's {MAX_SUBMISSIONS} submissions; report what you found."
        if not self._inputs:
            return "Error: look at the question first (show_question)."
        self.submissions += 1
        text = self._marked(seed, dict(answers or {}))
        if not text.startswith(("Error", "Not marked")) and seed not in self.seen_solution:
            self.seen_solution.add(seed)
            shown, error = self.__ask("render", self.__body(seed, {}))
            solution = (_as_text(self._without_prt_names((shown or {}).get("questionsamplesolutiontext") or ""))
                        if error is None else "")
            if solution:
                text += f"\n\nWorked solution (Moodle shows it after the attempt):\n{solution}"
        return text

    def replay(self, answers: dict, variant: Optional[int] = None) -> str:
        """
        The same answers marked again, by the code, for the review: a
        finding's evidence, or a kept finding re-run on a new draft. No limit
        and no worked solution; the question is shown first if it wasn't.
        """
        seed, error = self._seed(variant)
        if error:
            return error
        if not self._inputs:
            shown = self.show(variant)
            if shown.startswith("Error"):
                return shown
        return self._marked(seed, dict(answers or {}))


# --- the tools a student agent is given ----------------------------------------------------

SHOW_QUESTION = "show_question"
CHECK_ANSWER = "check_answer"
SUBMIT_ANSWERS = "submit_answers"

_VARIANT = {"type": "integer", "description": "Which variant (1 by default)."}

STUDENT_TOOLS = [
    {
        "name": SHOW_QUESTION,
        "description": "The question as a student sees it, for one variant. Inputs show as [input name: ...].",
        "input_schema": {"type": "object", "properties": {"variant": _VARIANT}},
    },
    {
        "name": CHECK_ANSWER,
        "description": "How STACK reads answers before marking them (what a student sees under the box). "
                       "Several in one call is faster.",
        "input_schema": {
            "type": "object",
            "properties": {
                "checks": {
                    "type": "array", "minItems": 1, "maxItems": MAX_PER_CALL,
                    "items": {"type": "object",
                              "properties": {"input": {"type": "string"}, "answer": {"type": "string"},
                                             "variant": _VARIANT},
                              "required": ["input", "answer"]},
                },
            },
            "required": ["checks"],
        },
    },
    {
        "name": SUBMIT_ANSWERS,
        "description": "Submit tries and get each one's mark and feedback. Several in one call is faster. "
                       "Inputs left out stay blank.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tries": {
                    "type": "array", "minItems": 1, "maxItems": MAX_PER_CALL,
                    "items": {"type": "object",
                              "properties": {"answers": {"type": "object", "additionalProperties": {"type": "string"},
                                                         "description": "Input name -> what the student types or picks."},
                                             "variant": _VARIANT},
                              "required": ["answers"]},
                },
            },
            "required": ["tries"],
        },
    },
]
STUDENT_TOOL_NAMES = frozenset(tool["name"] for tool in STUDENT_TOOLS)


def _json(raw):
    """`raw`, a JSON string decoded (Grok and DeepSeek can send one); anything else unchanged."""
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except ValueError:
            return None
    return raw


def _listed(tool_input: dict, key: str, single: tuple) -> list:
    """The entries of a call: its `key` list, or one entry from the single form (`single`'s fields) a model may still send."""
    tool_input = _json(tool_input) or {}
    if not isinstance(tool_input, dict):
        return []
    entries = _json(tool_input.get(key))
    if entries is None and any(field in tool_input for field in single):
        entries = [{field: tool_input.get(field) for field in single}]
    if isinstance(entries, dict):
        entries = [entries]
    return [entry for entry in (_json(entry) for entry in entries or []) if isinstance(entry, dict)]


def submitted_tries(tool_input: dict) -> list:
    """submit_answers' tries, each {"answers": {input: value as text}, "variant": ...}."""
    tries = []
    for entry in _listed(tool_input, "tries", ("answers", "variant")):
        answers = _json(entry.get("answers"))
        tries.append({"answers": {str(k): str(v) for k, v in answers.items()} if isinstance(answers, dict) else {},
                      "variant": entry.get("variant")})
    return tries


def checked_answers(tool_input: dict) -> list:
    """check_answer's checks, each {"input", "answer", "variant"}, as text."""
    return [{"input": str(entry.get("input") or ""), "answer": str(entry.get("answer") or ""),
             "variant": entry.get("variant")}
            for entry in _listed(tool_input, "checks", ("input", "answer", "variant"))]


def _each(entries: list, label, run) -> str:
    """One entry's reply as it is; several, each headed with what it was, so the model can tell them apart."""
    if not entries:
        return "Error: nothing to try: give at least one."
    if len(entries) == 1:
        return run(entries[0])
    replies = [f"{n}. {label(entry)}:\n{run(entry)}" for n, entry in enumerate(entries[:MAX_PER_CALL], start=1)]
    if len(entries) > MAX_PER_CALL:
        replies.append(f"Only the first {MAX_PER_CALL} were tried: send the rest in another call.")
    return "\n\n".join(replies)


def student_tool_executor(question: BlindQuestion):
    """The executor for STUDENT_TOOLS: every call goes through `question`, so the agent sees only its text."""

    def execute(name: str, tool_input: dict) -> str:
        try:
            if name == SHOW_QUESTION:
                return question.show((_json(tool_input) or {}).get("variant"))
            if name == CHECK_ANSWER:
                return _each(checked_answers(tool_input),
                             lambda c: f"{c['input']} = {c['answer']} (variant {c['variant'] or 1})",
                             lambda c: question.check(c["input"], c["answer"], c["variant"]))
            if name == SUBMIT_ANSWERS:
                return _each(submitted_tries(tool_input),
                             lambda t: f"{json.dumps(t['answers'], ensure_ascii=False)} (variant {t['variant'] or 1})",
                             lambda t: question.submit(t["answers"], t["variant"]))
        except Exception as error:  # noqa: BLE001 - the model reads the failure; the student goes on
            return f"Error: {name} failed: {error}"
        return f"Error: unknown tool '{name}'."

    return execute
