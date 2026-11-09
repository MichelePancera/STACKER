"""
Small steps' Planner (Michele, 2026-11-05; docs/small_steps_planner.md): the plan written with the
teacher by code leading the conversation over the plan's form (agents/plan_form.py), with small calls,
each checked right after. The goal is the pipeline's: shrink the largest model anywhere in it, so the
Planner can't stay the strong reasoner (Sonnet) it is in ours.

WHO DOES WHAT.
- Code keeps the form, knows which field the teacher decided and which one was proposed, checks it,
  chooses the ONE next question (what it tests first, then the parts, then what is still wrong, then
  the whole plan for approval), searches for similar questions (agents/plan_search.py) at the start and
  again once what it tests and its parts are agreed, and writes today's plan from the form when it is
  ready, so the build reads a plan as it always has.
- The plan router says what kind of message the teacher wrote (about the plan, yes, go ahead, a pick,
  stop, about the app).
- The plan listener writes the teacher's message as the rows it changes; the teacher's rows win over
  every proposal, and no assistant changes them after.
- The plan drafter proposes the fields nobody decided, a group at a time (what it tests and its parts;
  the values drawn; each part's box, right answer and what counts as right; the mistakes), shown the
  nearest plans of the library as ideas. A change to what it tests or to the parts redrafts what hangs
  on them (the levels of docs/small_steps_pipeline.md §6).
- The plan voice writes the message: one question, in the teacher's language and words. Code adds the
  plan and the similar questions below it.

THE SAME ENDS AS TODAY'S PLANNER: a plan ready for Build it (`ready`), or a stop (`abandoned`). The
review of the built question stays ours for now (definitions/agents/planner/7_review.md).
"""

import re
from dataclasses import dataclass, field
from typing import Callable, Optional

from agents.definitions import agent_prompt
from agents.plan_form import (ASKS_MENU, ASSISTANT, BOX_KINDS, PERSON, PlanForm, accept_menu_text, apply_rows,
                              box_key, chosen, label, problems, read_rows, render, to_plan_text, to_rows, unconfirmed)
from agents.plan_search import PlanIndex, adopt, example_block, proposal_lines
from agents.castext_tidy import language_problems
from agents.plan_check import DRAW_FORMS, check as plan_check
from agents.small_steps_format import ReplyError

AGENTS = ("plan_router", "plan_listener", "plan_drafter", "plan_voice")
ROUTES = ("plan", "yes", "go", "stop", "app", "other")
_PICK = re.compile(r"^pick\s*#?\s*(\d+)$")

# What the drafter writes, a group at a time, in this order: each group's rows lean on the ones before.
# Agent text, a line each (Michele, 2026-11-06: new lines are fine if minimal).
GROUPS = {
    "what": ({"GOAL", "ASKS", "COURSE", "KEYWORDS", "PART ASK"},
             "GOAL (what it tests, one sentence); ASKS (one of: " + ", ".join(ASKS_MENU) + "); COURSE (the notions "
             "it needs); KEYWORDS (English words to find similar questions by); PART n ASK for each part (a few "
             "words, never its answer): one part unless the request needs more."),
    "values": ({"PARAMETER", "CASES"},
               "a PARAMETER row for each value drawn at random, written as " + ", ".join(DRAW_FORMS) + "; and a "
               "row for each value made from them (`PARAMETER b | a^2+1`). Draw what the question must control (the "
               "roots, then expand). CASES: how each answer of a yes/no or a choice comes up about equally often, "
               "or (none)."),
    "parts": ({"PART BOX", "PART ACCEPT", "PART ANSWER", "PART FOLLOWS", "PARAMETER"},
              "for each part: BOX (one of: " + ", ".join(BOX_KINDS) + "); ACCEPT (from the menu below); ANSWER (the "
              "right answer, in Maxima, in the values drawn; none for a choice); FOLLOWS (`part k` when this answer "
              "may use an earlier one's, else (none)). A part with several boxes: BOX, ACCEPT, ANSWER for each, named."),
    "mistakes": ({"PART MISTAKE", "PARAMETER"},
                 "for each part, one or two `PART n MISTAKE | the wrong answer itself, in Maxima | its score | the "
                 "hint`: mistakes students really make here."),
}
# The problems a teacher's yes may leave as they are: what the build can do without (the cases to balance, a
# mistake's hint). The rest (no goal, a part with no box or no right answer) the build needs: asked until fixed.
WAIVABLE = re.compile(r"^(CASES|PART \d+ (MISTAKES|ROUNDING|FORM)( \S+)?)$")
# The groups whose Maxima is checked as they are drafted, and how many problems one retry names at most
# (B74 on the bench had 18: a retry that long is a wall for a small model).
CHECKED_GROUPS = ("values", "parts", "mistakes")
MAX_PROBLEMS = 6
# A change to these (the teacher's) redrafts the groups after them, where nobody decided.
UPPER_KEYS = ("GOAL",)
# What code says when a message isn't about the plan.
OFF_PLAN = "Here I only plan this question; for the app itself, the Guide or the ? help can answer."
STOPPED = "Stopped: nothing more happens on this question."


@dataclass
class Turn:
    """What a turn sends the teacher, and where the plan stands."""
    text: str
    ready: bool = False
    abandoned: bool = False


@dataclass
class _Asked:
    key: str                 # "GOAL", "STRUCTURE", "APPROVAL", or a field's key
    question: str            # what the teacher was asked, in code's words


@dataclass
class SmallPlanner:
    """One planning conversation. `backends`: agent -> backend; `index`: the plan library's (None: no search)."""
    backends: dict
    index: Optional[PlanIndex] = None
    settings: dict = field(default_factory=lambda: {"format_retries": 2, "proposals": 3, "examples": 2})
    exclude: Optional[Callable] = None          # library entries never proposed (the bench's own case)
    client: object = None                       # the STACK engine, for agents/plan_check.py (None: names only)
    form: PlanForm = field(default_factory=PlanForm)
    transcript: list = field(default_factory=list)   # [{"who": "teacher" | "planner", "text": ...}]
    responses: list = field(default_factory=list)    # every model reply, for the costs
    notes: list = field(default_factory=list)        # what code decided, for the record
    proposals: list = field(default_factory=list)    # [(PlanEntry, score)]: the list last shown
    asked: Optional[_Asked] = None
    waived: set = field(default_factory=set)         # problems the teacher said yes to: not asked again
    searched_with_form: bool = False
    shown_rows: str = ""                             # the plan as last shown, to show it again only when changed
    ready: bool = False
    abandoned: bool = False
    _last_reply: dict = field(default_factory=dict)  # agent -> its last reply, read or not
    calls: list = field(default_factory=list)        # [{"agent", "message", "reply"}]: every call, for the bench to read

    # --- The conversation ---------------------------------------------------------------------------

    def start(self, request: str) -> Turn:
        """The teacher's request: a first full draft at once, the similar questions, and the first question."""
        self.transcript.append({"who": "teacher", "text": request})
        self._draft("what")
        self._search(self._words())
        for group in ("values", "parts", "mistakes"):
            self._draft(group)
        self._code_defaults()
        return self._next(first=True)

    def reply(self, message: str) -> Turn:
        """The teacher's next message."""
        self.transcript.append({"who": "teacher", "text": message})
        route = self._route(message)
        if route == "stop":
            self.abandoned = True
            return self._say(STOPPED, ended=True)
        if route in ("app", "other"):
            return self._say(self._voice(OFF_PLAN, self.asked.question if self.asked else ""))
        if route not in ("yes",):
            self.ready = False   # a change, or a pick: the plan is asked about again before it is ready
        if isinstance(route, int):
            return self._pick(route)
        if route == "go":
            return self.go()
        if route == "yes":
            return self._yes()
        asked = self.asked.key if self.asked else ""
        self._listen(message)
        self._answered(asked, message)
        return self._next()

    def go(self, said: str = "") -> Turn:
        """
        Told to just go ahead, in words (the router's "go") or by the app's Build it (`said`, what the
        transcript shows; no router call for a button): what it tests and the parts are taken as they
        stand, and the plan is ready unless the build still needs something, which is asked next.
        """
        if said:
            self.transcript.append({"who": "teacher", "text": said})
        for key in unconfirmed(self.form):
            self.form.origin[key] = PERSON
        self.notes.append("The teacher said to go ahead: the proposed goal and parts taken as agreed.")
        return self._next(approving=True, agreed=True)

    def _answered(self, asked: str, message: str) -> None:
        """
        A question the build can do without (the cases, how close, the form, a hint), answered in words the
        rows didn't take: answered, not asked again; the cases keep the teacher's words. On the bench,
        2026-11-06: B81's cases asked three times, B61's "exact, no rounding" twice, until the messages ran out.
        """
        if not WAIVABLE.match(asked) or asked not in {key for key, _what in problems(self.form)}:
            return
        if asked == "CASES" and not self.form.get("CASES"):
            self.form.values["CASES"] = message.strip()[:400]
            self.form.origin["CASES"] = PERSON
        self.waived.add(asked)
        self.notes.append(f"The teacher answered about {label(asked)} in words the plan's rows didn't take: kept, "
                          f"not asked again.")

    # --- What each kind of message does ---------------------------------------------------------------

    def _agreed(self, asked: str) -> None:
        """What the teacher just answered counts as theirs: the goal, the parts, or both when asked together."""
        if asked in ("GOAL", "GOAL+STRUCTURE") and self.form.get("GOAL"):
            self.form.origin["GOAL"] = PERSON
        if asked in ("STRUCTURE", "GOAL+STRUCTURE"):
            for part in self.form.parts:
                if part.ask:
                    self.form.origin[f"PART {part.number} ASK"] = PERSON

    def _yes(self) -> Turn:
        asked = self.asked.key if self.asked else ""
        if asked in ("GOAL", "STRUCTURE", "GOAL+STRUCTURE"):
            self._agreed(asked)
        elif asked == "APPROVAL":
            return self._next(approving=True, agreed=True)
        elif WAIVABLE.match(asked):
            self.waived.add(asked)
        return self._next(agreed=True)

    def _pick(self, number: int) -> Turn:
        if not 1 <= number <= len(self.proposals):
            return self._say(self._voice(f"There is no similar question {number} in the list.",
                                         self.asked.question if self.asked else ""))
        entry = self.proposals[number - 1][0]
        self.form, changed = adopt(self.form, entry)
        self.notes.append(f"The teacher started from {entry.title} ({entry.id}): {len(changed)} fields taken as ideas.")
        for group in GROUPS:
            if self._open(group):
                self._draft(group)
        return self._next()

    def _listen(self, message: str) -> None:
        """The teacher's message as rows, theirs from now on; what hangs on a changed goal is drafted again."""
        asked = self.asked.question if self.asked else "(nothing in particular)"
        prompt = "\n\n".join([f"THE PLAN:\n{to_rows(self.form, keywords=False) or '(empty)'}",
                              f"WHAT THE TEACHER WAS ASKED:\n{asked}", f"THE TEACHER'S REPLY:\n{message}",
                              self._menus()])

        def parse(reply: str, strict: bool = True):
            rows = read_rows(reply)
            new, changed, _kept = apply_rows(self.form, rows, PERSON, mistakes="merge")
            wrong = [what for key, what in problems(new) if key in changed]
            if wrong and strict:
                raise ReplyError("these rows don't read as the plan needs: " + "; ".join(wrong))
            return new, changed

        result = self._ask("plan_listener", prompt, parse)
        if result is None:
            # Rows that read but don't fit (an ACCEPT off the menu): the teacher's words are kept as they
            # wrote them, and the problem is asked about next, rather than their message lost.
            try:
                result = parse(self._last_reply.get("plan_listener", ""), strict=False)
            except ReplyError:
                return
        self.form, changed = result
        # The teacher answered the question asked: what it was about counts as theirs.
        if self.asked:
            self._agreed(self.asked.key)
        if any(key in UPPER_KEYS or re.match(r"^PART \d+( ASK)?$", key) for key in changed):
            for group in ("values", "parts", "mistakes"):
                self._draft(group)
        else:
            for group in GROUPS:
                if self._open(group):
                    self._draft(group)

    # --- Choosing the next question -----------------------------------------------------------------

    def _next(self, first: bool = False, approving: bool = False, agreed: bool = False) -> Turn:
        """The one thing to ask now, the plan below when it changed, the similar questions when new."""
        new_proposals = first
        if not self.searched_with_form and not unconfirmed(self.form) and self.form.parts:
            # The plan is clear enough: search again with all it holds (Michele, 2026-11-05).
            self.searched_with_form = True
            before = [entry.id for entry, _ in self.proposals]
            self._search(self._words(), with_form=True)
            new_proposals = [entry.id for entry, _ in self.proposals] != before and bool(self.proposals)
        left = [(key, what) for key, what in problems(self.form) if key not in self.waived]
        open_keys = unconfirmed(self.form)
        say = "Here is a first full plan." if first else ""
        if new_proposals and self.proposals:
            say += " Similar questions are listed below: they can start from one."
        if approving and not left and not open_keys:
            self.ready = True
            self.asked = None
            return self._say(self._voice("The plan is ready: they can press Build it.", ""), show_plan=True)
        if agreed and (left or open_keys):
            say = (say + " It can't be built yet: one thing is still open.").strip()
        if "GOAL" in open_keys and not self.form.get("GOAL"):
            self.asked = _Asked("GOAL", "What should the question test?")
        elif "GOAL" in open_keys and self.form.parts and len(open_keys) > 1:
            # What it tests and its parts, the plan's two non-negotiables, confirmed together first.
            parts = _parts_said(self.form)
            self.asked = _Asked("GOAL+STRUCTURE", f"Should the question test this: \"{self.form.get('GOAL')}\", "
                                                  f"with these parts: {parts}?")
        elif "GOAL" in open_keys:
            self.asked = _Asked("GOAL", f"Should the question test this: \"{self.form.get('GOAL')}\"?")
        elif not self.form.parts:
            self.asked = _Asked("STRUCTURE", "What should the student be asked to answer?")
        elif open_keys:
            parts = _parts_said(self.form)
            self.asked = _Asked("STRUCTURE", f"Are these the parts: {parts}?")
        elif left:
            key, what = left[0]
            self.asked = _Asked(key, f"About {label(key)}: {what}. What would you like?")
        else:
            picked = chosen(self.form)
            if picked:
                say += " The starred lines in the plan are my proposals."
            self.asked = _Asked("APPROVAL", "Is the plan ready to build, or what would you change?")
        show = first or self.asked.key == "APPROVAL" or to_rows(self.form) != self.shown_rows
        return self._say(self._voice(say.strip(), self.asked.question), show_plan=show,
                         show_proposals=new_proposals and bool(self.proposals))

    def plan_text(self) -> str:
        """Today's plan, from the form: what the build gets."""
        return to_plan_text(self.form)

    def check_built(self, xml: str) -> list:
        """
        The review's check by code (definitions/agents/planner/7_review.md, point 1: a choice the plan made
        that the draft changed goes back): where the built question differs from the plan's form, in what
        code reads of both (agents/plan_reader.py's compare), one line each; a draft code can't read, said.
        """
        from agents.plan_reader import compare, form_from_xml
        built = form_from_xml(xml, own=True)
        if built is None:
            return ["the built question couldn't be read back, so nothing was compared with the plan"]
        return compare(self.form, built)

    # --- The steps -------------------------------------------------------------------------------------

    def _route(self, message: str):
        last = self.transcript[-2]["text"] if len(self.transcript) > 1 else ""
        prompt = f"THE ASSISTANT'S LAST MESSAGE:\n{last[:3000]}\n\nTHE TEACHER'S MESSAGE:\n{message}"

        def parse(reply: str):
            word = reply.strip().strip("`.").lower()
            word = word.splitlines()[0].strip() if word else ""
            pick = _PICK.match(word)
            if pick:
                return int(pick.group(1))
            if word in ROUTES:
                return word
            raise ReplyError(f"reply with one of: {', '.join(ROUTES)}, or pick N; not `{reply.strip()[:60]}`")

        return self._ask("plan_router", prompt, parse) or "plan"

    def _draft(self, group: str) -> None:
        """The drafter's rows for one group, checked; where it can't, the fields stay open for the teacher."""
        allowed, instruction = GROUPS[group]
        decided = [key for key, who in self.form.origin.items() if who == PERSON]
        blocks = [f"THE TEACHER'S REQUEST:\n{self.transcript[0]['text']}"]
        later = [t["text"] for t in self.transcript[1:] if t["who"] == "teacher"]
        if later:
            blocks.append("THE TEACHER SAID SINCE:\n" + "\n".join(f"- {text}" for text in later[-6:]))
        blocks.append(f"THE PLAN SO FAR:\n{to_rows(self.form, keywords=False) or '(empty)'}")
        if decided:
            blocks.append("DECIDED BY THE TEACHER (not yours to change): " + ", ".join(sorted(decided)))
        examples = example_block(self.proposals, self.settings.get("examples", 2))
        if examples and group != "what":
            blocks.append(examples)
        blocks.append(f"WRITE THESE ROWS: {instruction}")
        if group == "parts":
            blocks.append(self._menus())
        prompt = "\n\n".join(blocks)
        keys = _group_keys(group)

        def parse(reply: str):
            rows = read_rows(reply, allowed=allowed)
            new, changed, _kept = apply_rows(self.form, rows, ASSISTANT)
            wrong = [what for key, what in problems(new) if keys(key) and key in changed]
            if group in CHECKED_GROUPS:
                # Its Maxima: names never drawn, words in an expression, what the engine refuses (plan_check).
                wrong += [what for key, what in plan_check(new, self.client) if keys(key) and key in changed]
                wrong = wrong[:MAX_PROBLEMS]
            if wrong:
                raise ReplyError("; ".join(wrong))
            return new

        new = self._ask("plan_drafter", prompt, parse)
        if new is not None:
            self.form = new

    def _voice(self, say: str, ask: str) -> str:
        """The message's words, from the plan voice; code's own when it can't."""
        teacher = [t["text"] for t in self.transcript if t["who"] == "teacher"][-3:]
        prompt = "\n\n".join(["THE TEACHER'S MESSAGES (the last ones):\n" + "\n".join(f"- {t[:800]}" for t in teacher),
                              f"SAY: {say or '(nothing)'}", f"ASK: {ask or '(nothing)'}"])

        def parse(reply: str):
            text = "\n".join(line for line in reply.strip().splitlines() if "|" not in line).strip()
            if not text:
                raise ReplyError("write the message: one or two short sentences")
            wrong_script = language_problems(text, " ".join(teacher), "your message")
            if wrong_script:
                raise ReplyError(wrong_script[0].replace("the question's language", "the teacher's language"))
            # Longer, and it retells the plan, the teacher's changes called its own (bench, 2026-11-05, B2).
            if len(text) > 350:
                raise ReplyError("one or two short sentences only: say what SAY gives and ask what ASK gives, nothing else")
            return text

        return self._ask("plan_voice", prompt, parse) or " ".join(x for x in (say, ask) if x)

    def _search(self, words: str, with_form: bool = False) -> None:
        if self.index is None:
            return
        self.proposals = self.index.propose(words, self.form if with_form else None,
                                            k=self.settings.get("proposals", 3), exclude=self.exclude)

    def _code_defaults(self) -> None:
        """What the house rules decide (AUTHORING_RULES.md): penalty 0 for a new question; follow-through scores 1."""
        if not self.form.get("MARKING"):
            follows = any(p.follows for p in self.form.parts)
            self.form.values["MARKING"] = "penalty 0" + ("; follow-through scores full marks" if follows else "")
            self.form.origin["MARKING"] = "code"
        if not self.form.get("SOLUTION"):
            self.form.values["SOLUTION"] = "worked solution shown after the attempt"
            self.form.origin["SOLUTION"] = "code"

    # --- Helpers ---------------------------------------------------------------------------------------

    def _words(self) -> str:
        """What the search reads: the drafter's English search words and the goal, else the request."""
        words = " ".join(x for x in (self.form.get("KEYWORDS"), self.form.get("GOAL")) if x)
        return words or self.transcript[0]["text"]

    def _open(self, group: str) -> bool:
        """Whether a group has a field the build needs and nobody filled (the drafter fills it)."""
        if group == "what":
            return not self.form.get("GOAL") or not self.form.parts or any(not p.ask for p in self.form.parts)
        if group == "parts":
            return any(not b.kind or not b.accept for p in self.form.parts for b in p.boxes)
        if group == "mistakes":
            # A part none of whose boxes has had mistakes written: a part with three boxes may name mistakes for
            # one of them only, and isn't redrafted at every message for the other two.
            return any(not any(box_key(p.number, "MISTAKES", b.name) in self.form.origin for b in p.boxes)
                       for p in self.form.parts)
        return False

    def _menus(self) -> str:
        return menus()

    def _ask(self, agent: str, message: str, parse: Callable):
        """One call, read by `parse`; a reply that doesn't read goes back, free, `format_retries` times; then None."""
        system = agent_prompt(agent)
        reply = self._call(agent, system, message)
        # The voice has code's own words to fall back on: one more try is enough (the bench, 2026-11-05: three
        # tries running, too long each time, in 9 of 50 conversations).
        retries = 1 if agent == "plan_voice" else self.settings.get("format_retries", 2)
        for attempt in range(retries + 1):
            try:
                return parse(reply)
            except ReplyError as problem:
                if attempt == retries:
                    self.notes.append(f"The {agent}'s reply didn't read {retries + 1} times: {problem}")
                    return None
                reply = self._call(agent, system, f"{message}\n\nYOUR LAST REPLY DIDN'T READ: {problem}\n"
                                                  f"Reply again, in the format asked. It was:\n{reply[:3000]}")
        return None

    def _call(self, agent: str, system: str, message: str) -> str:
        response = self.backends[agent].generate(system_prompt=system, user_message=message, agent_label=agent,
                                                 strip_code_fence=False)
        self.responses.append(response)
        self._last_reply[agent] = response.text or ""
        self.calls.append({"agent": agent, "message": message, "reply": response.text or ""})
        return response.text or ""

    def _say(self, words: str, show_plan: bool = False, show_proposals: bool = False, ended: bool = False) -> Turn:
        text = words
        if show_plan:
            text += "\n\nTHE PLAN\n" + render(self.form)
            self.shown_rows = to_rows(self.form)
        if show_proposals:
            text += "\n\nSIMILAR QUESTIONS (say a number to start from one)\n" + proposal_lines(self.proposals)
        self.transcript.append({"who": "planner", "text": text})
        return Turn(text, ready=self.ready, abandoned=self.abandoned or ended)


def menus() -> str:
    """
    The menus the listener and the drafter of the boxes are shown. Agent text: the first line says how a
    part with several boxes is written (the bench, 2026-11-05, B81: "Part 2 gives x, y and z as three
    separate boxes", which the form couldn't hold until 2026-11-06).
    """
    return ("SEVERAL BOXES IN ONE PART: name each, `PART 2 BOX x | algebraic`, `PART 2 ANSWER x | ...`.\n"
            "ANSWER BOXES: " + ", ".join(BOX_KINDS) + "\nKIND OF TASK (ASKS): " + ", ".join(ASKS_MENU)
            + "\nWHAT COUNTS AS RIGHT (ACCEPT), one of:\n" + accept_menu_text())


def _parts_said(form: PlanForm) -> str:
    """The parts as the teacher is asked about them: `1) the value of k; 2) the solution (boxes x, y, z)`."""
    return "; ".join(f"{p.number}) {p.ask}" + (f" (boxes {', '.join(b.name for b in p.boxes)})" if len(p.boxes) > 1 else "")
                     for p in form.parts)


def _group_keys(group: str) -> Callable[[str], bool]:
    """Whether a problem's key belongs to a group (so a group's retry names only its own problems)."""
    def belongs(key: str) -> bool:
        if group == "what":
            return key == "GOAL" or bool(re.match(r"^PART \d+ ASK$", key))
        if group == "values":
            return key == "CASES" or key.startswith("PARAMETER ")
        if group == "parts":
            return bool(re.match(r"^PART \d+ (BOX|ACCEPT|ANSWER|FOLLOWS)( \S+)?$", key)) or key.startswith("PARAMETER ")
        return bool(re.match(r"^PART \d+ MISTAKES( \S+)?$", key)) or key.startswith("PARAMETER ")
    return belongs
