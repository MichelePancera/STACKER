"""
A question's exam: answers to type and what each deserves, written by an agent that has not seen how the question
marks, then typed by code (the Finest pipeline, agents/finest.py; 2026-12-29).

WHY WRITTEN BLIND. A student agent that sees the marks explains them away, or takes a mark it didn't expect for a
fault: about half of what one reader called unfair was not (log of 2026-12-29). Here the expectation is on paper
before STACK answers, so a disagreement is a fact found by code; and a disagreement is not yet a fault: the marking
judge, who sees the question's fields, says which of the two is wrong (dispute).

WHAT COMES OUT. Sittings: the answers of one line on one variant, box by box, with the mark and the feedback STACK
gave. They can be typed again into a later version of the question, free (sit_again), as long as its variant still
has the same right answers.
"""

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace

from agents.preview_service import with_preview_seed
from agents.student_view import BlindQuestion

RIGHT, WRONG, REFUSED = "right", "wrong", "refused"
# STACK-API calls at once: others use the same one.
AT_ONCE = 4

_BOX = re.compile(r"\s*([A-Za-z]\w*)\s*=\s*(.*?)\s+is\s+(right|wrong|refused)\s*(?:;|$)", re.S | re.I)
_TEXT = re.compile(r"^\W*TEXT\s*\|\s*(.+?)\s*$", re.M | re.I)


@dataclass(frozen=True)
class Sitting:
    """One line of the exam, and what STACK did with it."""
    variant: int                 # as the examiner counts them, from 1
    seed: int
    typed: dict                  # box -> what is typed
    deserves: dict               # box -> right, wrong or refused
    why: str                     # the form or the mistake it is
    marks: dict = field(default_factory=dict)      # box -> its mark, 0 to 1
    feedback: str = ""           # what the student is shown
    refused: bool = False        # STACK did not mark it
    key: str = ""                # the variant's right answers, as STACK holds them: the same later, the same numbers

    def disagreement(self) -> str:
        """What the examiner would object, in the marking judge's words; "" when STACK does as expected."""
        if self.refused:
            return "" if any(v != RIGHT for v in self.deserves.values()) else "a right answer is refused"
        for box, deserves in self.deserves.items():
            mark = self.marks.get(box)
            if mark is None:
                continue
            if deserves == RIGHT and mark < 1:
                return f"{box}: a right answer loses marks"
            if deserves != RIGHT and mark >= 1:
                return f"{box}: {'an answer to refuse' if deserves == REFUSED else 'a wrong answer'} gets full marks"
        return ""

    def answers(self) -> str:
        return ", ".join(f"{box}={value}" for box, value in self.typed.items())

    def got(self) -> str:
        if self.refused:
            return "not marked, the box refuses it"
        return ", ".join(f"{box} {mark:g} of 1" for box, mark in self.marks.items()) or "no mark"


def read_exam(reply: str, boxes: list, variants: list) -> tuple:
    """(lines, remarks) of an examiner's reply: [(variant, typed, deserves, why)], what it says of the text."""
    lines = []
    for line in (reply or "").splitlines():
        # The answers may hold | (an absolute value): the first bar and the last are the format's.
        variant, _, rest = line.partition("|")
        found, _, why = rest.rpartition("|")
        number = re.fullmatch(r"\W*(\d+)\s*", variant)
        if not number or int(number.group(1)) not in variants:
            continue
        said = {box: (value.strip(" `"), deserves.lower()) for box, value, deserves in _BOX.findall(found)}
        if set(said) != set(boxes) or not all(value for value, _ in said.values()):
            continue
        lines.append((int(number.group(1)), {b: said[b][0] for b in boxes}, {b: said[b][1] for b in boxes}, why.strip()))
    return lines, _TEXT.findall(reply or "")


class Room:
    """One version of a question, ready to be shown and answered, for code only: it knows the right answers."""

    def __init__(self, xml: str, client):
        self.xml, self._client = xml, client
        self._blind = BlindQuestion(xml, client)
        self._renders = {}
        from agents.question_model import parse_question_xml
        model = parse_question_xml(xml)
        self.boxes = [item.name for item in model.inputs]
        prts = {prt.name: "\n".join([prt.feedback_variables or ""] + [node.sans for node in prt.nodes]) for prt in model.prts}
        # The tree that marks a box: its own (prt_ans1), else the first that reads it (boxes marked together).
        self._tree = {box: f"prt_{box}" if f"prt_{box}" in prts else
                      next((name for name, reads in prts.items() if re.search(rf"\b{re.escape(box)}\b", reads)), "")
                      for box in self.boxes}

    @property
    def seeds(self) -> list:
        return list(self._blind._seeds)

    def show(self, variant: int) -> str:
        return self._blind.show(variant)

    def rendered(self, seed: int) -> dict:
        if seed not in self._renders:
            self._renders[seed] = self._client.render(with_preview_seed(self._blind_xml(), seed))[0] or {}
        return self._renders[seed]

    def _blind_xml(self) -> str:
        from agents.stack_api_client import explicit_specificfeedback, with_check_seeds
        return with_check_seeds(explicit_specificfeedback(self.xml))

    def key(self, seed: int) -> str:
        inputs = self.rendered(seed).get("questioninputs") or {}
        return repr([(box, (inputs.get(box) or {}).get("samplesolution")) for box in self.boxes])

    def note(self, seed: int) -> str:
        from agents.review_checks import _as_text
        return _as_text(self.rendered(seed).get("questionnote") or "")

    def solution(self, seed: int) -> str:
        from agents.review_checks import _as_text
        return _as_text(self.rendered(seed).get("questionsamplesolutiontext") or "")

    def drawn(self) -> str:
        """The variants a student may get, a line each: the note, and the right answers as STACK writes them."""
        def line(pair):
            number, seed = pair
            inputs = self.rendered(seed).get("questioninputs") or {}
            key = ", ".join(f"{box} = {(inputs.get(box) or {}).get('samplesolutionrender', '?')}" for box in self.boxes)
            return f"{number}. {' '.join(self.note(seed).split())} | {key}"
        with ThreadPoolExecutor(AT_ONCE) as pool:
            return "\n".join(pool.map(line, enumerate(self.seeds, 1)))

    def sit(self, sitting: Sitting) -> Sitting:
        """The answers typed and marked."""
        if not self._blind._inputs:
            self.show(1)
        marked = self._blind.marks(sitting.typed, sitting.seed)
        if marked is None:
            return replace(sitting, marks={}, feedback="", refused=False, key="")   # STACK gave no answer: says nothing
        scores, feedback, gradable = marked
        return replace(sitting, refused=not gradable, feedback=feedback, key=self.key(sitting.seed),
                       marks={box: scores[tree] for box, tree in self._tree.items() if tree in scores} if gradable else {})

    def sit_all(self, sittings: list) -> list:
        self.show(1)
        with ThreadPoolExecutor(AT_ONCE) as pool:
            return list(pool.map(self.sit, sittings))

    def sit_again(self, sittings: list) -> list:
        """The sittings that still make sense in this version (same boxes, same right answers on that variant), typed again."""
        still = [s for s in sittings if s.seed in self.seeds and list(s.typed) == self.boxes and s.key == self.key(s.seed)]
        return self.sit_all(still)


def spread(count: int, wanted: int, skip: int = 0) -> list:
    """`wanted` variants of `count`, numbered from 1 and spread over them; `skip` moves them, for a second exam."""
    wanted = min(wanted, count)
    return sorted({(round(i * count / wanted) + skip) % count + 1 for i in range(wanted)})


def write_exam(room: Room, plan: str, variants: list, ask) -> tuple:
    """(sittings not sat yet, remarks): the examiner's exam on these variants. `ask`: (agent, message) -> its reply."""
    shown = "\n\n".join(room.show(v) for v in variants)
    message = f"THE PLAN:\n{plan}\n\nTHE QUESTION AS A STUDENT SEES IT:\n{shown}\n\nThe boxes: {', '.join(room.boxes)}."
    lines, remarks = read_exam(ask("examiner", message), room.boxes, variants)
    if not lines:
        lines, remarks = read_exam(ask("examiner", message + "\n\nYour last reply had no line in the format asked. Write the exam again."),
                                   room.boxes, variants)
    return [Sitting(variant=v, seed=room.seeds[v - 1], typed=typed, deserves=deserves, why=why)
            for v, typed, deserves, why in lines], remarks


def dispute(room: Room, sittings: list, ask) -> dict:
    """{index of the sitting: the judge's sentence} for each disagreement the marking judge upholds."""
    from agents.bank_analysis import _VERDICT, JUDGE_AGENT, _as_model_reads
    open_ = [(i, s) for i, s in enumerate(sittings) if s.disagreement()]
    if not open_:
        return {}
    shown = "\n\n".join(room.show(v) for v in sorted({room.seeds.index(s.seed) + 1 for _, s in open_}))
    lines = [f"{n} | on variant {room.seeds.index(s.seed) + 1}, typed: {s.answers()} | STACK: {s.got()}. It tells the student: "
             f"{' '.join(s.feedback.split())[:500] or 'nothing'} | the reviewer: {s.disagreement()}; {s.why}"
             for n, (_, s) in enumerate(open_, 1)]
    reply = ask(JUDGE_AGENT, f"THE QUESTION:\n{_as_model_reads(room.xml)}\n\nAS A STUDENT SEES IT:\n{shown}\n\nTHE ANSWERS:\n" + "\n".join(lines))
    said = {int(n): (verdict.lower(), why) for n, verdict, why in _VERDICT.findall(reply or "")}
    return {i: said[n][1] for n, (i, _) in enumerate(open_, 1) if said.get(n, ("",))[0] == "unfair"}
