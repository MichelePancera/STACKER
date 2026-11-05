"""
Each named mistake computed twice (Michele, 2026-11-05): the Maxima author writes a mistake's Maxima from
its own description ("forgot to bring the exponent down"), and until now nothing checked that the value is
what that description gives, unless it happened to collide with the model answer. Reading finished
questions by hand found such defects.

Agreed with Michele on 2026-11-05: an independent double computation, not a model reviewer reading the
Maxima (reading Maxima is the same skill that fails when writing it). So a small model that never saw the
Maxima author's work (the blind solver's backend and its own system prompt) reads the question as a
student sees it on a drawn variant, and each mistake by its description only, and says what that student
would type. Code then compares its value with the core's value of that mistake on the same variant,
through STACK's engine and algebraically (ATAlgEquiv, as _mistake_collisions compares), never as strings.
A disagreement goes back to the Maxima author like the blind solver's: it keeps its mistake (KEEP) or
fixes the core.

This is a check, never a reason to fail the build: a reply that doesn't read is sent back once, then the
variant is left out quietly; a value the engine can't read is left out the same way.

Wiring it into the build (agents/small_steps.py, after the blind solver) is the builder's job; this
module only computes and words the result.
"""

import re
from dataclasses import dataclass
from typing import Optional

from agents.definitions import agent_prompt
from agents.progress_log import emit
from agents.review_checks import _as_text
from agents.small_steps_format import CHOICE_TYPES

# Variants each mistake is recomputed on, with different drawn values: one model call each. Two, not the
# solver's three: a mistake defined wrong is wrong on most draws, and a second draw tells a slip of the
# recomputation from a real defect (2026-11-05).
RECOMPUTE_VARIANTS = 2

# Relative tolerance for decimals: a student asked for decimals types 0.33 where the core holds 1/3, and
# that is the same mistake. Tried on the local engine (2026-11-05): ATNumRelative answers false, without
# an error, on what isn't a number (an expression in x, an equation). It applies only when one of the two
# values holds a decimal: between exact values it hid real defects (review, 2026-11-05: a sample size of
# 385 where the description gives 384, 0.26% apart, counted as agreeing), so 1000 and 1009 differ.
NUMBER_TOLERANCE = 0.01

# What the engine is never handed from a model's line: a statement separator or an assignment would run
# as Maxima in the question, and `@`, `#` or a backslash would break the CASText the probe sits in.
_UNSAFE = re.compile(r"[@#;$\"\\]|:")
_LONGEST = 300

# The mark that cuts the probe's output out of the rendered question text.
_MARK = "MCHECK"

# The message the recomputing model reads (agent-facing wording: DRAFT for Michele). It keeps the blind
# solver's system prompt (definitions/agents/solver/), which says how to type in STACK's syntax; this
# message changes the job from "answer right" to "answer as the student who makes this mistake".
RECOMPUTE_MESSAGE = (
    "The question, as a student sees it:\n\n"
    "{question}\n\n"
    "This time you don't answer it right. Each line below is a mistake a student makes; for each, work out "
    "what that student would type in that box, on the numbers of this very question:\n"
    "{mistakes}\n\n"
    "Reply one line per mistake, nothing else:\n"
    "{format}\n"
    "Type in STACK's syntax, as the student would. A mistake you can't work out: leave its line out."
)

# What the Maxima author is told, worded like the blind solver's disagreement (agent-facing wording:
# DRAFT for Michele).
DISAGREEMENT_INTRO = ("A second computation, by someone who saw only each mistake's description and the question "
                      "as a student sees it, disagrees with your named mistakes:")
DISAGREEMENT_LINE = "{mistake} ({description}): theirs gives `{theirs}` on variant {variant}{where}; yours gives `{ours}`."
DISAGREEMENT_END = "If yours is right, reply only KEEP; otherwise reply the core, fixed."


@dataclass
class Disagreement:
    mistake: str        # m1_1
    variant: int        # 1 for the first variant recomputed, 2 for the second
    theirs: str         # what the second computation says that student types
    ours: str           # the core's value of the mistake on that variant, as Maxima prints it
    description: str    # the mistake's own description, the only thing the second computation read
    where: str = ""     # the variant's drawn values (its question note), when it has one


class Recomputed(list):
    """
    The disagreements found (a list of Disagreement), and `compared`: how many values the engine actually
    compared. An empty list means they agree only when `compared` is above 0; with 0 nothing was checked
    (the model failed, its reply didn't read, the engine refused every value), and the review must not
    say a check was done (review, 2026-11-05).
    """

    def __init__(self, found=(), compared: int = 0):
        super().__init__(found)
        self.compared = compared


def recompute_mistakes(core, variants: list, backend, client, *, system_prompt: Optional[str] = None,
                       responses: Optional[list] = None) -> Recomputed:
    """
    The disagreements between the core's named mistakes and a second computation from their descriptions,
    on up to RECOMPUTE_VARIANTS of `variants`: (xml with one variant deployed, its render), as the blind
    solver's _solver_variants gives them. `backend` is the solver's; `system_prompt` is the solver's own
    (agent_prompt("solver") when not given); each model response is added to `responses` when given, so
    the build counts its cost. Empty when they agree, when there is nothing to check, or when it can't
    tell; its `compared` says which (see Recomputed).
    """
    from agents.small_steps import _for_reader, _solver_view   # here, not at the top: small_steps may use this module
    answers = {answer.name: answer for answer in core.answers}
    # A mistake on a choice box is an option, picked from a list whose places the student sees and the
    # core's values don't match (B6, 2026-11-04): the blind solver grades those already, so they're left out.
    mistakes = [m for m in core.mistakes if m.input in answers and answers[m.input].type not in CHOICE_TYPES]
    if not mistakes or not variants:
        return Recomputed()
    system_prompt = agent_prompt("solver") if system_prompt is None else system_prompt
    chosen = variants[:RECOMPUTE_VARIANTS]
    emit("solver", "recomputing", f"a second computation of {len(mistakes)} named mistake(s), from their "
                                  f"descriptions only, on {len(chosen)} variant(s)...")
    found, compared = [], 0
    for number, (xml, data) in enumerate(chosen, start=1):
        view = _solver_view(data, core.answers)[0]
        values = _recomputed(view, mistakes, backend, system_prompt, responses)
        if not values:
            continue
        note = _for_reader(re.sub(r"<[^>]+>|\\[()]", "", _as_text(data.get("questionnote", "")))).strip()
        meaning = {m.name: m.meaning for m in mistakes}
        for name, (equal, ours) in _compare(xml, values, client).items():
            # Maxima prints a name the question variables don't define as the name itself: no value to compare
            # (tried on the local engine, 2026-11-05). The core's own checks say a mistake is undefined.
            if ours == name:
                continue
            compared += 1
            if not equal:
                found.append(Disagreement(name, number, values[name], ours, meaning[name],
                                          f" ({note})" if note else ""))
    if found:
        emit("solver", "mistakes_differ", "a named mistake differs from its description: "
             + "; ".join(f"{d.mistake} on variant {d.variant}: `{d.theirs}`, the core `{d.ours}`" for d in found))
    elif compared:
        emit("solver", "mistakes_agree", f"the named mistakes are what their descriptions give ({compared} value(s) compared)")
    else:
        emit("solver", "mistakes_unchecked", "the second computation compared nothing: no reply read, or the engine refused it")
    return Recomputed(found, compared)


def disagreement_lines(disagreements: list) -> str:
    """
    The disagreements alone, without the instruction to the Maxima author: what a review note shows the
    person, who is never the one to "reply only KEEP" (review, 2026-11-05). '' when there are none.
    """
    if not disagreements:
        return ""
    lines = [DISAGREEMENT_LINE.format(mistake=d.mistake, description=d.description, theirs=d.theirs,
                                      variant=d.variant, where=d.where, ours=d.ours) for d in disagreements]
    return DISAGREEMENT_INTRO + "\n" + "\n".join(f"- {line}" for line in lines)


def disagreement_message(disagreements: list) -> str:
    """What the Maxima author is told: the disagreements, then KEEP or the core fixed. '' when there is nothing to tell."""
    return disagreement_lines(disagreements) + "\n" + DISAGREEMENT_END if disagreements else ""


# --- The second computation ----------------------------------------------------------------------

def recompute_message(view: str, mistakes: list) -> str:
    """The message for one variant: the question as the student sees it, each mistake by its description only."""
    listing = "\n".join(f"- {m.name}, on {m.input}: {m.meaning}" for m in mistakes)
    shape = "\n".join(f"{m.name} | <what that student would type>" for m in mistakes)
    return RECOMPUTE_MESSAGE.format(question=view, mistakes=listing, format=shape)


class _Unreadable(ValueError):
    """A reply with no line for any mistake asked; the message says so, for the one retry."""


def parse_recomputed(text: str, names: list) -> dict:
    """
    The `m1_1 | value` lines of a reply, for the mistakes asked. `m1_1: value` reads too: the solver's
    system prompt asks for `ans1: value` lines, and a small model may keep that shape. A line saying it
    can't tell (`?`, `-`, empty) is left out, as a line not written.
    """
    wanted = set(names)
    given = {}
    for line in (text or "").replace("**", "").splitlines():
        match = re.match(r"^\s*[-*•]?\s*`?(\w+)`?\s*[|:]\s*(.*?)\s*$", line)
        if not match or match.group(1) not in wanted:
            continue
        value = match.group(2).strip().rstrip(".").strip("`").strip()
        if value and value not in ("?", "-", "—"):
            given[match.group(1)] = value
    if not given:
        raise _Unreadable("There is no line for any of the mistakes: reply one line per mistake, "
                          "`" + (names[0] if names else "m1_1") + " | <what that student would type>`, nothing else.")
    return given


def _recomputed(view: str, mistakes: list, backend, system_prompt: str, responses: Optional[list]) -> dict:
    """{mistake: what the second computation says that student types} on one variant; {} when it can't tell."""
    message = recompute_message(view, mistakes)
    names = [m.name for m in mistakes]
    reply = _call(backend, system_prompt, message, responses)
    for attempt in range(2):
        if reply is None:
            return {}
        try:
            return parse_recomputed(reply, names)
        except _Unreadable as problem:
            if attempt:
                # Twice unreadable: this variant says nothing. Never a reason to fail the build.
                emit("solver", "recompute_unread", f"the second computation didn't read twice ({problem}); left out")
                return {}
            emit("solver", "format_retry", f"its reply didn't read ({problem}); asked once more")
            reply = _call(backend, system_prompt, f"{message}\n\nYOUR LAST REPLY DIDN'T READ: {problem}\n"
                                                  f"Reply again, in the format asked. It was:\n{reply[:3000]}", responses)
    return {}


def _call(backend, system_prompt: str, message: str, responses: Optional[list]) -> Optional[str]:
    """One call to the model; None when it fails (a cut-off reply included): a check that can't run says nothing."""
    try:
        response = backend.generate(system_prompt=system_prompt, user_message=message, agent_label="solver",
                                    strip_code_fence=False)
    except Exception:  # noqa: BLE001 - the check is not a step: its failure stops nothing
        return None
    if responses is not None:
        responses.append(response)
    return response.text or ""


# --- The comparison on the engine ----------------------------------------------------------------

def _compare(xml: str, values: dict, client) -> dict:
    """
    {mistake: (equal, the core's value as Maxima prints it)} on the variant `xml` deploys, for each value
    the engine could read. All in one render; when that one fails (a value STACK can't parse, `2x`, breaks
    the whole question text: tried on the local engine, 2026-11-05) each is tried alone, and one that
    still fails is left out.
    """
    safe = {name: value for name, value in values.items() if len(value) <= _LONGEST and not _UNSAFE.search(value)}
    if not safe:
        return {}
    together = _probe(xml, safe, client)
    if together is not None:
        return together
    if len(safe) == 1:
        return {}
    alone = {}
    for name, value in safe.items():
        alone.update(_probe(xml, {name: value}, client) or {})
    return alone


def _has_decimal(value: str) -> str:
    """
    Maxima that is true when `value` holds a decimal anywhere (0.33, 0.5*x+1, a matrix with 1.5 in it):
    rationalize turns every decimal into a fraction and leaves an exact value as it is (tried on the
    local engine, 2026-11-05: 1000, 1/3 and x^2 stay, 0.333 and 0.5*x+1 change).
    """
    return f"not(is(rationalize({value})={value}))"


def _verdict(theirs: str, ours: str) -> str:
    """
    Maxima that is true when the two are the same value: STACK's ATAlgEquiv, or, when either holds a
    decimal, within NUMBER_TOLERANCE of each other (ATNumRelative). Two exact values: ATAlgEquiv alone.
    """
    return (f"(second(ATAlgEquiv({theirs},{ours})) or (({_has_decimal(theirs)} or {_has_decimal(ours)}) and "
            f"second(ATNumRelative({theirs},{ours},{NUMBER_TOLERANCE}))))")


def _probe(xml: str, values: dict, client) -> Optional[dict]:
    """
    One render of the variant with a probe at the top of its question text: the verdicts as a list, then
    each mistake's own value with {#...#} (Maxima's own print, `-(2*x)`, what the Maxima author wrote in).
    None when the engine refuses it or the probe doesn't come back whole.
    """
    names = list(values)
    verdicts = "[" + ",".join(_verdict(values[name], name) for name in names) + "]"
    shown = _MARK.join(f"{{#{name}#}}" for name in names)
    probe = f"<p>{_MARK}{{@{verdicts}@}}{_MARK}{shown}{_MARK}</p>"
    question = re.sub(r"(<questiontext[^>]*>\s*<text>)(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?(</text>)",
                      lambda m: f"{m.group(1)}<![CDATA[{probe}{m.group(2)}]]>{m.group(3)}",
                      xml, count=1, flags=re.S)
    if question == xml:
        return None
    try:
        data, error = client.render(question)
    except Exception:  # noqa: BLE001 - an engine that can't answer says nothing
        return None
    if error is not None or not data:
        return None
    parts = _as_text(data.get("questionrender", "")).split(_MARK)
    if len(parts) < len(names) + 3:
        return None
    found = [v.lower() for v in re.findall(r"\b(true|false)\b", parts[1], re.I)]   # STACK shows True, False
    if len(found) != len(names):
        return None
    return {name: (found[i] == "true", parts[2 + i].strip()) for i, name in enumerate(names)}
