"""
Two tools for the Planner's review: try an answer, and see the question as
STACK shows it (2026-10-20, evening; PROJECT_LOG.md of that day).

WHY. On the review bench that day the Planners asserted how a draft grades
and displays, and were wrong with confidence: one claimed a factored wrong
answer falls silent on a node it never reaches (FacForm also checks
equivalence); one sent a draft back for `\\frac{A}{@xa@}`, "almost certainly"
broken, which STACK shows as `\\frac{A}{x+6}`. Claude checked both against the
engine before contradicting them. These tools give the Planner the same
move: ask the engine instead of guessing.

- try_answer: answers (as a test case enters them: what the student types,
  or an expression in the question's variables) graded on one variant; the
  reply is each PRT's score, penalty and the branch it ended on.
- show_question: the question text and the worked solution of one variant,
  rendered by STACK, as text with the LaTeX left in. STACK's /render leaves
  the inputs as placeholders and the Parsons boxes empty (the review summary
  lists hints and blocks instead).

Only in a review, on the draft under review. Local engine calls, no model.
"""
import html
import re
from typing import Callable, Optional
from xml.sax.saxutils import escape

_CASE = 9201
_QTEST_BLOCK = re.compile(r"\s*<qtest>.*?</qtest>", re.S)
_NOTE = re.compile(r"^(?P<prt>.+)-(?P<node>\d+)-(?P<branch>[TF])$")
_SHOW_LIMIT = 6000

TRY_ANSWER_TOOL = {
    "name": "try_answer",
    "description": (
        "Review only: grade answers to the draft under review with STACK's engine, on one variant. "
        "Use it before stating how the question grades an answer. Give each input's value as a test "
        "case enters it: what the student would type, or an expression in the question's variables "
        "(e.g. ta1, or parsons_answer(proof(\"b2\",\"b1\"), proof_steps)). Inputs left out stay blank, "
        "so a PRT reading them doesn't run."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "answers": {
                "type": "object",
                "description": "Input name -> value, e.g. {\"ans1\": \"(n+2)^2\"}.",
                "additionalProperties": {"type": "string"},
            },
            "seed": {"type": "integer", "description": "Which variant (optional; the first by default)."},
        },
        "required": ["answers"],
    },
}

SHOW_QUESTION_TOOL = {
    "name": "show_question",
    "description": (
        "Review only: the draft's question text and worked solution as STACK renders them for one "
        "variant, as text with the LaTeX left in. Use it before stating how something displays. "
        "Inputs show as placeholders and Parsons boxes empty (the summary lists hints and blocks)."
    ),
    "input_schema": {
        "type": "object",
        "properties": {"seed": {"type": "integer", "description": "Which variant (optional)."}},
    },
}

JUDGE_FINDINGS = "judge_findings"
# The students' findings (agents/students.py, 2026-10-22): the Planner's verdict on each,
# kept on the session's board (agents/finding_board.py), where the person can overrule it.
JUDGE_FINDINGS_TOOL = {
    "name": JUDGE_FINDINGS,
    "description": (
        "Review only: your verdict on the students' findings listed in the build result (F1, F2, ...); "
        "call again to change one. 'defect': the question is wrong; it goes back to the Author and is "
        "re-run on later edits. 'not_a_defect': the student's own error, or what the question means to do. "
        "APPROVE needs a verdict on every finding and no defect; the user can overrule you."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "verdicts": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "finding": {"type": "string", "description": "The finding's number, e.g. F1."},
                        "verdict": {"type": "string", "enum": ["defect", "not_a_defect"]},
                        "reason": {"type": "string", "description": "One sentence, for the user."},
                    },
                    "required": ["finding", "verdict", "reason"],
                },
            },
        },
        "required": ["verdicts"],
    },
}

REVIEW_CHECK_TOOLS = [TRY_ANSWER_TOOL, SHOW_QUESTION_TOOL, JUDGE_FINDINGS_TOOL]
REVIEW_CHECK_TOOL_NAMES = frozenset(tool["name"] for tool in REVIEW_CHECK_TOOLS)


def _on_seed(xml: str, seed: Optional[int]) -> tuple:
    """
    (the question on one deployed seed, that seed, a note): the seed asked for if the question has
    it, else its first, and then the note says so. A randomised question with no deployed seeds gets
    the ones the build checked (1 to CHECK_SEEDS), not seed 1 alone: with seed 1 alone, seed 2 came
    back as seed 1 without a word, and the Planner's review concluded the variants didn't vary and
    went over everything again (live trial on Grok, 2026-10-31).
    """
    from agents.stack_api_client import _DEPLOYED_SEED, _xml_with_seeds, explicit_specificfeedback, with_check_seeds
    xml = with_check_seeds(explicit_specificfeedback(xml))
    seeds = _DEPLOYED_SEED.findall(xml)
    if seed is None or str(seed) in seeds:
        chosen, note = (seeds[0] if seed is None else str(seed)), ""
    else:
        chosen = seeds[0]
        note = f"Seed {seed} isn't one of this question's variants (its seeds: {', '.join(seeds)}); this is seed {chosen}. "
    return _xml_with_seeds(xml, [chosen]), chosen, note


def _where(note: str) -> str:
    """'prt_ans1-2-F' -> 'node 1 false', in the score table's words; '' for a note of another shape."""
    match = _NOTE.match(note)
    if not match:
        return ""
    return f"node {int(match.group('node')) - 1} {'true' if match.group('branch') == 'T' else 'false'}"


def try_answer(xml: str, client, answers: dict, seed: Optional[int] = None) -> str:
    """The engine's grading of `answers` on one variant, one line per input and per PRT."""
    from agents.question_model import parse_question_xml
    from agents.stack_api_client import _as_dict, _observed_notes
    if not answers:
        return "Error: give at least one input's value in answers."
    model = parse_question_xml(xml)
    known = {item.name for item in model.inputs}
    unknown = [name for name in answers if name not in known]
    if unknown:
        return f"Error: the question has no input {', '.join(unknown)}; its inputs are {', '.join(sorted(known))}."
    on_seed, chosen, note = _on_seed(xml, seed)
    inputs = "".join(
        f"\n  <testinput>\n    <name>{name}</name>\n    <value>{escape(str(value))}</value>\n  </testinput>"
        for name, value in answers.items()
    )
    expected = "".join(
        f"\n  <expected>\n    <name>{prt.name}</name>\n    <expectedscore>0</expectedscore>"
        f"\n    <expectedpenalty>0</expectedpenalty>\n    <expectedanswernote></expectedanswernote>\n  </expected>"
        for prt in model.prts
    )
    case = f"<qtest>\n  <testcase>{_CASE}</testcase>{inputs}{expected}\n</qtest>"
    reply, error = client.test(_QTEST_BLOCK.sub("", on_seed).replace("</question>", case + "\n</question>", 1))
    if error is not None:
        return f"Error: the engine could not run it: {error}"
    if reply.get("isupgradeerror"):
        return "Error: STACK refused to run test cases on this draft (an upgrade/validation error)."
    seed_result = next(iter(_as_dict(reply.get("results", {})).values()), {}) or {}
    outcome = _as_dict(seed_result.get("outcomes", {})).get(str(_CASE)) or {}
    if not outcome:
        return f"Error: the engine returned no result for these answers. {seed_result.get('messages', '')}".strip()
    lines = [f"{note}Variant (seed) {chosen}:"]
    for name, detail in _as_dict(outcome.get("inputs", {})).items():
        status = str(detail.get("inputstatus", "") or "").strip() or "?"
        errors = f", {detail['errors']}" if detail.get("errors") else ""
        lines.append(f"  {name}: entered {detail.get('inputentered', '')!r} ({status}{errors})")
    for prt_name, prt_outcome in _as_dict(outcome.get("outcomes", {})).items():
        notes = _observed_notes(prt_outcome or {})
        if not notes and prt_outcome.get("score") is None:
            lines.append(f"  {prt_name}: did not run (an input it reads is blank or invalid)")
            continue
        where = _where(notes[-1]) if notes else ""
        lines.append(
            f"  {prt_name}: score {prt_outcome.get('score')}, penalty {prt_outcome.get('penalty')}"
            + (f", ended on {where}" if where else "")
            + (f" (notes: {' | '.join(notes)})" if notes else "")
        )
    return "\n".join(lines)


MATHS_NOTE = "(Maths is shown as LaTeX source, as the page writes it before display.)"

_MATHS_SPAN = re.compile(r"\\\(.*?\\\)|\\\[.*?\\\]", re.S)
# A plain value in braces: a number or one letter.
_BRACED_VALUE = re.compile(r"\{\s*(-?\d+(?:\.\d+)?|-?[A-Za-z])\s*\}")
_DOUBLED_GROUP = re.compile(r"\{\s*\{([^{}]*)\}\s*\}")
# Before a brace that is part of the maths, not around a value: x^{2}, a_{1}, \frac{1}{2}, \sqrt{3}.
_GROUPING_BEFORE = re.compile(r"(?:[\^_}\]]|\\[A-Za-z]+)\s*$")


def _without_value_braces(maths: str) -> str:
    """
    `maths` without the braces STACK puts around each value it inserts:
    `A({-6}, {3})` reads `A(-6, 3)`, as on the student's screen (finding 4 of
    the live batch test, 2026-10-22: a student reported them as a display
    bug, and the Planner once sent a round back for them). Braces that do
    something stay: after ^, _, a command or another group.
    """
    def unbrace(match: re.Match) -> str:
        if _GROUPING_BEFORE.search(maths[:match.start()]):
            return match.group(0)
        return match.group(1)
    maths = _BRACED_VALUE.sub(unbrace, maths)
    # \\frac{ {x+1} }{ {x+2} }, an expression inserted in a group: the inner braces alone say nothing, and Haiku
    # read them as a broken fraction and told the teacher so (2026-12-28).
    return _DOUBLED_GROUP.sub(r"{\1}", maths)


def _picture(tag: str) -> str:
    said = re.search(r"\balt=(?:'([^']*)'|\"([^\"]*)\")", tag, re.I)
    words = " ".join((said.group(1) or said.group(2) or "").split()) if said else ""
    return f"\n[a picture is here: {words}]\n" if words else "\n[a picture is here]\n"


def _as_text(rendered: str) -> str:
    """HTML to plain text, the LaTeX left as written but for the braces around inserted values."""
    # A picture is said, not dropped: the practice students looked for a graph that was there, and a teacher read the first look of a
    # question about one with no graph in it (T50, 2026-12-30).
    text = re.sub(r"<img\b[^>]*>", lambda tag: _picture(tag.group()), rendered or "", flags=re.I)
    text = re.sub(r"<div\b[^>]*\bid=[\"']stack-iframe-holder[^>]*>", "\n[an interactive drawing is here]\n", text, flags=re.I)
    text = re.sub(r"<\s*(br|/p|/li|/div|/h\d|/tr|/summary)\b[^>]*>", "\n", text, flags=re.I)
    # Real tags only, as a browser reads them: `<` then a letter or `/`. `x<0` in the maths is text, and the
    # old `<[^>]+>` ate it up to the next `>`, so a reader saw `\begin{cases} 1 & x` cut off (GLM-5.3 Flash
    # loops, 2026-11-03, B46: a core and a text round each time, for a question that was fine).
    text = re.sub(r"<!--.*?-->|</?[A-Za-z][^<>]*>", "", text, flags=re.S)
    text = html.unescape(text)
    text = _MATHS_SPAN.sub(lambda span: _without_value_braces(span.group(0)), text)
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def show_question(xml: str, client, seed: Optional[int] = None) -> str:
    """The question text and worked solution of one variant, as STACK renders them."""
    on_seed, chosen, note = _on_seed(xml, seed)
    data, error = client.render(on_seed)
    if error is not None:
        return f"Error: the engine could not render it: {error}"
    text = (
        f"{note}Variant (seed) {chosen}. {MATHS_NOTE}\n\nQuestion text:\n{_as_text(data.get('questionrender', ''))}"
        f"\n\nWorked solution:\n{_as_text(data.get('questionsamplesolutiontext', '')) or '(none)'}"
    )
    return text if len(text) <= _SHOW_LIMIT else text[:_SHOW_LIMIT] + "\n[cut: the rest is longer than this tool shows]"


def judge_findings(tool_input: dict) -> str:
    """Record the Planner's verdicts on the board of this session's open review, and show them on the review screen."""
    from agents.progress_log import emit
    from agents.session import current_session
    board = current_session().findings
    if not board.numbers():
        return "Error: this build result lists no students' findings."
    kept = []
    for entry in tool_input.get("verdicts") or []:
        if not isinstance(entry, dict):
            return "Error: each verdict is an object with finding, verdict and reason."
        number = str(entry.get("finding") or "").strip().upper()
        verdict = str(entry.get("verdict") or "").strip().lower()
        reason = str(entry.get("reason") or "").strip()
        problem = board.judge(number, verdict, reason)
        if problem:
            return problem
        kept.append({"finding": number, "verdict": verdict, "reason": reason})
    if not kept:
        return "Error: give at least one verdict."
    emit("planner", "finding_verdicts", "; ".join(f"{k['finding']}: {k['verdict']}" for k in kept),
         console=False, verdicts=kept)
    left = board.unjudged()
    return "Recorded." + (f" Still without a verdict: {', '.join(left)}." if left else "")


def run_review_check(tool_name: str, tool_input: dict, draft_xml: Optional[Callable[[], Optional[str]]], client) -> str:
    """One review check on the draft under review; an error string, never an exception, for the model to read."""
    if tool_name == JUDGE_FINDINGS:
        return judge_findings(tool_input)
    xml = draft_xml() if draft_xml else None
    if not xml or client is None:
        return f"Error: {tool_name} works only in the review of a built draft, with STACK's engine running."
    seed = tool_input.get("seed")
    try:
        seed = int(seed) if seed is not None else None
    except (TypeError, ValueError):
        seed = None
    try:
        if tool_name == "try_answer":
            return try_answer(xml, client, dict(tool_input.get("answers") or {}), seed)
        if tool_name == "show_question":
            return show_question(xml, client, seed)
    except Exception as error:  # noqa: BLE001 - the model reads the failure; the review goes on
        return f"Error: {tool_name} failed: {error}"
    return f"Error: unknown tool '{tool_name}'."
