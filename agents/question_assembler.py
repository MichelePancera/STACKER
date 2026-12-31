"""
Deterministic, non-LLM assembler: turns an AuthorFields (see
agents/author_fields.py) into a complete, Moodle-importable STACK question
XML document — the ONLY place in this pipeline that ever emits full XML.

WHY THIS EXISTS:
Two XML-render-failure bug classes recurred across this project's history
despite repeated prompt fixes to Author (see PROJECT_LOG.md, "Audited every
STACK-API failure in the project's history", 2026-07-16): a missing
`<?xml?>`/`<quiz>` wrapper on a from-scratch draft, and an un-CDATA'd `<`,
`>`, or `&` inside a Maxima comparison (feedbackvariables, a qtest
`<value>`). Both bug classes only exist because an LLM was asked to
hand-write raw XML syntax. Neither can recur once nothing but this module
ever produces XML: the wrapper is never optional in the code that builds
it, and every field this module places into a `<text>` element gets
CDATA-wrapped deterministically — content-sniffed for whether it actually
needs it (matching the existing "don't CDATA where nothing requires it"
minimal-XML philosophy), rather than asked of a model that has,
historically, forgotten.

THE ONE-TIME REMAINING RISK, NOW CLOSED (2026-07-22):
Until 2026-07-22, Reviewer hand-wrote real PRT/QTEST fragments as literal
XML (see agents/author_fields.py's module docstring for why that existed) —
dropped into the assembled document verbatim, which reopened exactly the
escaping risk this module otherwise closes by construction, and was also a
measured, real cost: a live Reviewer response averaging that much raw XML
ran to 18,138 output tokens in one call (see PROJECT_LOG.md). The author now
writes a compact PRT/QTEST spec instead (agents/prt_qtest_format.py) —
judgment only (which comparison, which branch, which score/feedback), never
XML syntax — and `_expand_prt_qtest(fields)` below turns that into real XML
the same deterministic way this module already builds everything else. This
closes the escaping risk for the same reason the rest of this module does:
nothing but generated code produces a `<text>`/`<value>` element anymore, so
`ensure_cdata_wrapped()` below (kept as defense-in-depth, not removed) should
now genuinely never need to fix anything real — every field, PRT/QTEST
included, is CDATA-wrapped deterministically as it's built, not hand-typed.
`check_well_formed()` below is kept for the same reason: a syntax error in
the *spec* the Author writes is now caught as a parse error with a specific
message (agents/prt_qtest_format.py raises ValueError, same contract as
every other parser in this pipeline) well before assembly, but a local,
free well-formedness check on the final document costs nothing and remains
a genuine last line of defense.
"""

import re
from typing import Optional
from xml.etree import ElementTree

from agents.author_fields import AuthorFields, InputSpec
from agents.answer_tests import FLOAT_ANSWER_TESTS
from agents.question_settings import apply_settings, parse_settings
from agents.prt_qtest_format import (
    NEW_QUESTION_PENALTY, effective_question_penalty, expand_prt_qtest_spec, inputs_graded_by,
)


def cdata(content: str) -> str:
    """`content` as CDATA. A `]]>` inside it, as in `l[k[1]]>0`, would close the section early and break the whole
    file (2026-12-29): it is split over two sections, which every reader joins again."""
    return "<![CDATA[" + content.replace("]]>", "]]]]><![CDATA[>") + "]]>"


def _cdata_wrap_if_needed(content: str) -> str:
    """
    Wrap `content` in `<![CDATA[...]]>` if it contains a literal `<`, `>`,
    or `&` — the exact condition the pre-reshape Author prompt asked a
    model to apply by hand — otherwise leave it bare, preserving the
    project's existing minimal-XML style (don't add CDATA where nothing
    requires it).
    """
    if not content.strip():
        return content
    if re.search(r"[<>&]", content):
        return cdata(content)
    return content


def _text_field(tag: str, content: str, format_attr: str = "") -> str:
    """Build one `<tag><text>...</text></tag>` element, CDATA-wrapped if needed."""
    inner = _cdata_wrap_if_needed(content.strip())
    attr = f' format="{format_attr}"' if format_attr else ""
    return f"<{tag}{attr}>\n<text>{inner}</text>\n</{tag}>"


# Input options STACK expects as a literal "1"/"0", not a natural-language
# word — confirmed against every boolean-valued option actually used in
# this project's own merged questions (checked directly against real XML in
# the question bank, 2026-07-18). Author wrote "FORBIDFLOAT: yes" live
# (2026-07-17 and again 2026-07-17 live-testing enable/disable) and the
# assembler passed it straight through to <forbidfloat>yes</forbidfloat>,
# which the real STACK API rejected outright ("invalid bool value") — every
# option in this set is equally exposed to the same trap, not just this one.
_BOOLEAN_OPTION_KEYS = {
    "forbidfloat", "requirelowestterms", "checkanswertype",
    "mustverify", "showvalidation", "insertstars", "strictsyntax",
}

_TRUTHY_WORDS = {"yes", "true", "on"}
_FALSY_WORDS = {"no", "false", "off"}


def _normalize_option_value(key: str, value: str) -> str:
    """
    Map a natural-language yes/no/true/false/on/off spelling to the literal
    "1"/"0" STACK actually expects, for the known boolean-valued option keys
    in _BOOLEAN_OPTION_KEYS — the same "make it structurally impossible"
    approach ensure_cdata_wrapped() already uses, rather than relying on
    Author remembering the exact literal STACK wants for each option
    individually (confirmed live: it doesn't, reliably).

    Anything else passes through completely unchanged: a key outside this
    set (nothing here should touch forbidwords, boxsize, ...), or a value
    already numeric — including showvalidation's non-binary "3" ("compact"
    mode, per the STACK docs) — which this must never rewrite.
    """
    if key not in _BOOLEAN_OPTION_KEYS:
        return value
    word = value.strip().lower()
    if word in _TRUTHY_WORDS:
        return "1"
    if word in _FALSY_WORDS:
        return "0"
    return value


# Option KEY names STACK expects spelled differently than the intuitive
# guess a model reaches for — same "make it structurally impossible" idea
# as _BOOLEAN_OPTION_KEYS above, but for the key itself rather than its
# value. Confirmed against real, working XML already merged in the question
# bank (2026-07-18: `<allowwords>a</allowwords>`), after Author wrote
# "ALLOWEDWORDS: lam" live — matching this project's own reference doc's
# prose label ("Allowed words", see stack-docs/Authoring/Inputs/
# Input_options.md, which never spells out the literal tag) letter for
# letter, but not STACK's actual tag name. The assembler passed it straight
# through as `<allowedwords>lam</allowedwords>` — a tag STACK doesn't
# recognize at all, so it was silently ignored: the real "Forbidden
# variable or constant: lam" error persisted completely unchanged even with
# the (mis-named) allow-list sitting right there in the XML, and it took a
# human noticing the STACK API's response never changed to catch it.
_OPTION_KEY_ALIASES = {
    "allowedwords": "allowwords",
}


def _normalize_option_key(key: str) -> str:
    """Map a plausible-but-wrong option key (see _OPTION_KEY_ALIASES) to the literal one STACK expects."""
    return _OPTION_KEY_ALIASES.get(key, key)


# Answer tests whose entire purpose is comparing a floating-point quantity —
# a tolerance, a decimal-place count, a significant-figure count — so if
# Author picks one of these, the true answer is BY DEFINITION expected to be
# a genuine float. Confirmed live 2026-07-19 (dot_product_and_angle, PR #40):
# a `numerical` input with no `forbidfloat` set at all still rejected a
# valid decimal answer ("floating point numbers... not allowed here") —
# STACK's own default for a bare numerical input, it turns out, forbids
# floats, which directly fights the point of choosing one of these tests.
# Same "make it structurally impossible, don't rely on the model
# remembering" approach as `_normalize_option_value` above: if Author
# doesn't explicitly set `forbidfloat` for one of these, default it to "0"
# rather than let STACK's own opposite default silently reject a correct
# decimal answer.
#
# Since 2026-10-19 (issue #24) the test that counts is the one a PRT node
# grades the input with, not only the input's own ANSWERTEST field: the
# Author leaves that at AlgEquiv and puts NumSigFigs on the node, which
# would otherwise refuse the very decimal the node checks.
_ANSWERTESTS_EXPECTING_FLOAT_ANSWERS = FLOAT_ANSWER_TESTS


# The house default for an input a student types maths into, when the Author
# sets none: insert stars for implied multiplication, so 3n+2, -4x-23 and
# n(3n+7)/2 are read as typed. Moodle's own default, which an omitted option
# gets on import (agents/moodle_import_defaults.py), is 0: "3n+2" is then
# invalid. 89 of the Test bank's 91 inputs had it; the students, typing as
# students do, found it twice (live batch tests, 2026-10-22 and 2026-10-23).
# Only implied multiplication (1): spaces (3) would turn `sin x` into a
# product, single-letter names (2) would read `xe^x` as (x*e)^x
# (Input_syntax.md). An explicit INSERTSTARS from the Author always wins.
_HOUSE_INSERTSTARS = "1"
# With units, both (4), whatever the Author chose: "24 km/h" is how everybody writes it, and below 4 STACK refuses it, or
# "24km/h" (checked on the engine with each option). A teacher asked for it over three builds and gave up (T54, 2026-12-30).
_UNITS_INSERTSTARS = "4"
_UNITS = "mm cm dm m km s ms min h g mg kg t N J kJ W kW Pa kPa V A Hz K C mol L ml mL cL".split()
_SAYS_UNIT = re.compile(r"\b(?:units?|unit(?:à|a) di misura|unités?|Einheit(?:en)?|unidad(?:es)?)\b", re.I)


def answers_with_a_unit(tans: str, question_variables: str, question_text: str) -> bool:
    """
    Whether an algebraic box takes a value with its unit, `ta1: v*m/s`, in a question that speaks of units: written so rather than as a
    `units` box, "31.6 m/s" was refused for its space, and the text told the student to leave it out (T54, 2026-12-31).
    """
    given = {name: value for name, value in re.findall(r"(?m)^\s*([A-Za-z_]\w*)\s*:\s*([^;$]+)[;$]", question_variables or "")}
    said = given.get((tans or "").strip(), tans or "")
    last = re.search(r"\*\s*\(?\s*([A-Za-z]+)(?:\s*\^\s*\d+)?(?:\s*[*/]\s*([A-Za-z]+)(?:\s*\^\s*\d+)?)?\s*\)?\s*$", said)
    names = [name for name in (last.groups() if last else ()) if name]
    return bool(names) and all(name in _UNITS and name not in given for name in names) and bool(_SAYS_UNIT.search(question_text or ""))


_TYPED_INPUT_TYPES = ("algebraic", "equiv", "matrix", "varmatrix", "textarea")


def _input_block(input_spec: InputSpec, graded_as_float: bool = False, decimal_comma: bool = False, with_unit: bool = False) -> str:
    """
    One <input> block. `graded_as_float`: a PRT node grades this input with a
    numerical test (see assemble_xml), so it must accept decimals. `decimal_comma`: the question sets how a decimal is
    written, so a number box must take one: "give it with a comma" refused 7,5 and every other decimal (T23, 2026-12-29).
    `with_unit`: an algebraic box whose answer is a value with its unit (answers_with_a_unit).
    """
    options = dict(input_spec.options)
    if input_spec.type in _TYPED_INPUT_TYPES and not any(_normalize_option_key(k) == "insertstars" for k in options):
        options["insertstars"] = _HOUSE_INSERTSTARS
    if input_spec.type == "units" or with_unit:
        options = {k: v for k, v in options.items() if _normalize_option_key(k) != "insertstars"} | {"insertstars": _UNITS_INSERTSTARS}
    expects_float = with_unit or graded_as_float or (decimal_comma and input_spec.type == "numerical") or input_spec.answertest in _ANSWERTESTS_EXPECTING_FLOAT_ANSWERS
    if "forbidfloat" not in options and expects_float:
        options["forbidfloat"] = "0"
    if "showvalidation" in options and _normalize_option_value("showvalidation", options["showvalidation"]) == "0":
        # Moodle's own question-editing form hard-rejects mustverify=Yes +
        # showvalidation=No on import ("You cannot choose to require two
        # step validation but not show the results of validation to the
        # student after the first step. This puts the student in an
        # impossible position.") — confirmed live, 2026-07-28, on several
        # recently-generated questions (mostly but not only MCQ inputs,
        # where author.py tells Author to always turn showvalidation off).
        # STACK's own default for mustverify is Yes, and nothing in this
        # pipeline ever set it explicitly, so every showvalidation:0 input
        # silently inherited the conflicting default. Requiring a two-step
        # verify with nothing shown back after step one is nonsensical
        # anyway, so forcing mustverify off alongside it (same "make it
        # structurally impossible" approach as forbidfloat above) is never
        # a real loss — it overrides even an explicit MUSTVERIFY: 1 on the
        # same input, since that combination is exactly the one Moodle
        # rejects outright.
        options["mustverify"] = "0"

    lines = [
        "<input>",
        f"<name>{input_spec.name}</name>",
        f"<type>{input_spec.type}</type>",
        f"<tans>{input_spec.tans}</tans>",
    ]
    for key, value in options.items():
        real_key = _normalize_option_key(key)
        lines.append(f"<{real_key}>{_normalize_option_value(real_key, value)}</{real_key}>")
    lines.append("</input>")
    return "\n".join(lines)


_TRUE_FEEDBACK = re.compile(r"(<truefeedback\b[^>]*>\s*<text>)(.*?)(</text>)", re.S)
_ONLY_CORRECT = re.compile(r"(?:(?:that(?:'s| is) |yes, |your answer is )?(?:correct|right)(?: answer)?|(?:very )?well done|good(?: job)?)", re.I)


def _said_once(xml: str, settings: str, trees: str) -> str:
    """
    A branch's "Correct." taken away where STACK already says it: a tree's own words, "Correct answer, well
    done.", stand right above, and the student read both (four blind testers, 2026-12-28). A question whose
    settings give PRTCORRECT chose its words, nothing included, and a tree with a FEEDBACKSTYLE of its own may
    show none: both are left as written.
    """
    if re.search(r"^\s*PRTCORRECT\s*:", settings or "", re.M) or "FEEDBACKSTYLE" in (trees or ""):
        return xml

    def once(match):
        words = re.sub(r"<!\[CDATA\[|\]\]>|<[^>]+>|&nbsp;", " ", match.group(2))
        sentences = [s.strip() for s in re.split(r"[.!,]", words) if s.strip()]
        only = sentences and all(_ONLY_CORRECT.fullmatch(s) for s in sentences)
        return f"{match.group(1)}{match.group(3)}" if only else match.group(0)
    return _TRUE_FEEDBACK.sub(once, xml)


def assemble_xml(fields: AuthorFields, question_title: str, penalty: Optional[str] = NEW_QUESTION_PENALTY) -> str:
    """
    Build a complete, minimal STACK question XML document from `fields` —
    deterministic, no LLM involved anywhere in this function.

    `penalty` is the question's own `<penalty>`: the fields' PENALTY when set,
    else 0 for a new question (Michele's default) or, on the edit path's
    last-resort rebuild (agents/question_fields_bridge.py), the old question's
    value or its lack of one (None: no element, so STACK charges its own 0.1).
    Every qtest's expected penalty is derived from this same value, so the
    tag and the tests can never disagree.

    `question_title` becomes the question's own `<name>` (shown in
    Moodle's question bank list) — derived by the CALLER from the
    question's own file path (see agents/retrieved_authoring.py), not
    something Author decides: it's page metadata, not question content,
    and every path segment is already known-safe by the time it reaches
    here (see agents/planned_authoring.py's _SAFE_PATH_SEGMENT), so it
    needs no escaping of its own.

    Follows the same MINIMAL XML philosophy the pre-reshape Author prompt
    used: no display-setting/grading-metadata tags (the `<penalty>` above is
    the one exception — STACK's default of 0.1 is exactly what the house rule
    rejects), no prtcorrect/prtpartiallycorrect/prtincorrect overrides,
    nothing STACK already defaults sensibly — only what `fields`/its inputs
    actually specify. Element order does not matter to STACK's own parser (confirmed
    by two real reference examples using different orderings without
    issue), so this uses a fixed, readable order rather than trying to
    match any one of them exactly.
    """
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<quiz>",
        '<question type="stack">',
        f"<name>\n<text>{question_title}</text>\n</name>",
        _text_field("questiontext", fields.question_text, format_attr="html"),
        _text_field("questionvariables", fields.question_variables),
    ]
    if fields.general_feedback.strip():
        parts.append(_text_field("generalfeedback", fields.general_feedback, format_attr="html"))
    if fields.question_note.strip():
        parts.append(_text_field("questionnote", fields.question_note, format_attr="moodle_auto_format"))
    if penalty is not None:
        parts.append(f"<penalty>{penalty}</penalty>")
    graded_as_float = inputs_graded_by(fields.prt_spec, FLOAT_ANSWER_TESTS)
    decimal_comma = parse_settings(fields.settings).get("decimals") == ","
    for input_spec in fields.inputs:
        parts.append(_input_block(input_spec, input_spec.name in graded_as_float, decimal_comma,
                                  input_spec.type == "algebraic" and answers_with_a_unit(input_spec.tans, fields.question_variables, fields.question_text)))
    prt_xml, qtest_xml = expand_prt_qtest_spec(
        fields.prt_spec, fields.qtest_spec, question_penalty=effective_question_penalty(penalty),
        question_variables=fields.question_variables, once_a_hint=True,
    )
    if prt_xml.strip():
        parts.append(prt_xml)
    if qtest_xml.strip():
        parts.append(qtest_xml)
    parts.append("</question>")
    parts.append("</quiz>")

    return apply_settings(_said_once(ensure_cdata_wrapped("\n".join(parts)), fields.settings, fields.prt_spec), fields.settings)


def check_well_formed(xml: str) -> Optional[str]:
    """
    Confirm `xml` actually parses as XML. Returns None if it does, or a
    short, specific error message if it doesn't — never raises.

    WHY THIS EXISTS, SEPARATE FROM ensure_cdata_wrapped() ABOVE:
    Historically (until 2026-07-22): Reviewer's hand-written PRT/QTEST XML
    was inserted verbatim — the one part of an assembled document nothing
    here deterministically constructed — so it was the one place a model
    could produce genuinely broken XML syntax ensure_cdata_wrapped() had no
    way to catch, e.g. a doubled/malformed CDATA close (confirmed real,
    live, 2026-07-21: a self-fix closed one as `]]><![CDATA[></text>`
    instead of `]]></text>`). That call only ever surfaced as a STACK-API
    render failure — a real, billed round-trip spent discovering something
    a free, local parse would have caught instantly. The Author now writes a
    compact spec, not XML (agents/prt_qtest_format.py), and a syntax
    mistake there is now caught earlier still, as a specific parse error
    (ValueError) before assembly ever runs — but this check is kept as a
    genuine, free last line of defense on the final document regardless,
    the same reasoning ensure_cdata_wrapped() below is kept for even though
    it too should now rarely have anything to actually fix.

    Called right after assemble_xml() and before spending a STACK-API check
    on the result — see agents/authoring_loop.py's retry loop — so a
    malformed spec feeds back into the Author's own existing
    retry loop (fix_own_revision()) immediately and for free, rather than
    waiting on a real API round-trip for something no server needed to tell
    us.
    """
    try:
        ElementTree.fromstring(xml)
    except ElementTree.ParseError as e:
        return f"Not well-formed XML: {e}"
    return None


_TEXT_OR_VALUE_BLOCK = re.compile(r"<(text|value|sans|tans)>(.*?)</\1>", re.DOTALL)


def ensure_cdata_wrapped(xml: str) -> str:
    """
    Deterministic safety net, run over the WHOLE assembled document: finds
    every `<text>...</text>`, `<value>...</value>`, `<sans>...</sans>`, or
    `<tans>...</tans>` block containing a literal `<`, `>`, or `&` that
    isn't already CDATA-wrapped, and wraps it. Idempotent — content already
    inside a CDATA section is left untouched, so running this over output
    that's already correct (every field this module builds, PRT/QTEST
    included as of 2026-07-22 — see module docstring) is always a safe
    no-op. Kept as defense-in-depth rather than removed now that nothing
    hand-writes XML into this document anymore — cheap, and one less thing
    to re-justify if that ever changes again.

    `sans`/`tans` ADDED 2026-07-23: unlike `<questiontext>`/`<generalfeedback>`/
    `<truefeedback>`/`<falsefeedback>`, which are rich-text fields always
    wrapped in a nested `<text>` (and so already covered by the alternation
    above), STACK's own schema has `<sans>`/`<tans>` hold a bare Maxima
    expression directly, with no `<text>` child of their own — both at the
    PRT-node level (agents/prt_qtest_format.py's `_build_node_xml`, e.g.
    `<sans>is(abs(ans1-se_true)<=0.01*se_true)</sans>`) and at the INPUT
    level (this module's own `_input_block`, e.g. `<tans>mu#12</tans>`). A
    PRT SANS expression routinely contains a literal `<`/`<=`/`>`/`>=`
    comparison — that's how PRT logic is normally written — so this was a
    real, reliably-reproducible (not intermittent) XML-render failure for
    any question whose PRT used a comparison operator: confirmed live
    2026-07-23, cost an entire build round (3 wasted self-fix attempts
    hitting the exact same parse error, with the Author never actually
    touching the true cause) before a human traced it to this gap. Adding
    these two tag names to the same existing alternation, rather than
    writing a second, separate check, keeps the "one safety net over the
    whole document" design this function already uses.
    """
    def _fix(match: "re.Match") -> str:
        tag, content = match.group(1), match.group(2)
        if content.strip().startswith("<![CDATA["):
            return match.group(0)
        if re.search(r"[<>&]", content):
            return f"<{tag}>{cdata(content)}</{tag}>"
        return match.group(0)

    return _TEXT_OR_VALUE_BLOCK.sub(_fix, xml)
