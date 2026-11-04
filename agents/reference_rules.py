"""
A deterministic construct -> documentation-page table.

NOT WIRED IN. Nothing in the pipeline imports this module; only
archive/evaluation/retrieval/score_rules.py does, which is what it exists for. It is
a proposal, deliberately built and tested on its own so we can judge it
before deciding whether it replaces, feeds, or sits in front of whatever
chooses reference material.

It used to say "the retrieval machinery in agents/rag_retriever.py" here.
That module was removed 2026-08-10 (see PROJECT_LOG.md) — which does not
change this table's own status, since it was never wired into that either.
What chooses reference material today is agents/retriever.py, an agent
picking cheat-sheets; the open question this table poses is whether a
deterministic lookup should come first.

THE IDEA
--------
Today an agent decides for itself which STACK documentation page it needs,
and pays a tool round-trip to ask for it. That treats "which page covers
matrix inputs?" as a search problem. It isn't. It's a lookup: a STACK
question is a *finite form*, and almost every documentation page exists
because of a specific construct you can see in the XML. `<type>matrix</type>`
always means Matrix_input.md. `[[lang` always means Languages.md. `NumSigFigs`
always means the numerical answer-test page. No embedding, no similarity
score, no threshold — a table, which is free, always gives the same answer,
and is identical on every model.

What is genuinely NOT a lookup — "this question is about proving a subspace
property, what's the idiomatic STACK approach?" — stays a search problem.
That residue is what a real retriever should be aimed at. Separating the two
is the point: right now the retriever is asked to do both, and is measured
on neither.

HOW TO READ A RULE
------------------
Each rule says: when this marker appears in a question, these pages are
relevant, and here is the human reason why. The reason is not decoration —
if a rule ever fires wrongly, the reason is what tells you whether the rule
or the marker was wrong.

PAGES THAT ALREADY HAVE A CHEAT SHEET
-------------------------------------
Some on-demand pages have a condensed twin the Author can be given without
spending a fetch. A rule may still name such a page — a condensation can be
too thin — but the suggestion is flagged `has_cheat_sheet=True` so a caller
can choose to say "you already have this" instead. This flag is DERIVED from
what is actually on disk, not hand-listed, so it can never drift out of date.

REPOINTED 2026-07-31: this used to read reference/stack-docs/core/, the
always-injected block in the Author's prompt. That layer is retired — it was
an older generation of the same idea, and the Retriever now selects
per-question from reference/stack-docs/cheat-sheets/ instead. The question
this flag answers ("does the agent already have a condensed version?") is
unchanged; only the folder that answers it moved. Left pointing at the
deleted folder it would have silently returned False for everything, which
is worse than wrong — it looks like a finding.

This matters more than it sounds. On the frozen 2026-07-29 evaluation
snapshot (archive/evaluation/retrieval/), 11 of the 20 real fetches agents made were
for pages whose condensed version was already sitting in their prompt.

WHAT THIS TABLE CANNOT DO
-------------------------
It reads a question that already exists. For a brand-new question there is no
XML yet, only a plan in prose — `suggest_from_plan_text()` covers the part of
that which is still mechanical (an answer test named in a plan is still that
answer test), and nothing more. Guessing a page from a topic description is
exactly the semantic job that belongs to a retriever, not here.
"""

import os
import re
from dataclasses import dataclass, field

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ON_DEMAND_DOCS = os.path.join(_PROJECT_ROOT, "reference", "stack-docs", "on-demand")
_CHEAT_SHEETS = os.path.join(_PROJECT_ROOT, "reference", "stack-docs", "cheat-sheets")


# --------------------------------------------------------------- rule shapes

@dataclass(frozen=True)
class Rule:
    """
    One trigger and what it implies.

    `name`   short id, used in tests and in explaining why a page was suggested
    `why`    plain-English description of the trigger, for a human reading a log
    `pages`  reference paths, in the same "stack-docs/..." form the agent's
             read_reference_file tool already accepts
    """
    name: str
    why: str
    pages: tuple


@dataclass
class Suggestion:
    """One page, plus every rule that asked for it."""
    path: str
    has_cheat_sheet: bool
    reasons: list = field(default_factory=list)


# ------------------------------------------------------- what is already core

def _cheat_sheet_paths() -> set:
    """
    Which on-demand pages already have a condensed twin as a cheat sheet.

    Matching is by path below each root: cheat-sheets/Authoring/Variables.md
    is the condensed twin of on-demand/Authoring/Variables.md. That is the
    convention the folders were built with, so it is checked against the disk
    rather than restated by hand.
    """
    # As this person's agents see the sheets (agents/reference_files.py, 2026-10-15): one they
    # switched off no longer counts as a twin, one they added does.
    from agents import reference_files
    folder = "stack-docs/cheat-sheets/"
    return {"stack-docs/" + path[len(folder):] for path in reference_files.pages_in(folder.rstrip("/"))}


# ------------------------------------------------------------- answer tests

# STACK's answer tests, grouped by the family page that documents them. Every
# test ALSO has its own page of STACK's cases under Answer_Tests/Cases/, which
# is generated from the name rather than listed twice. Cases/ replaced
# Results/ on 2026-10-19 (issue #24): the same cases, written by
# tools/answer_test_brief.py without the HTML, ~10x fewer tokens per fetch.
_ANSWER_TEST_FAMILIES = {
    "stack-docs/Authoring/Answer_Tests/Equivalence.md": [
        "AlgEquiv", "AlgEquivNouns", "EqualComAss", "CasEqual", "SubstEquiv", "SysEquiv",
    ],
    "stack-docs/Authoring/Answer_Tests/Calculus.md": [
        "Diff", "Int", "Antidiff", "AddConst",
    ],
    "stack-docs/Authoring/Answer_Tests/Form.md": [
        "FacForm", "SingleFrac", "PartFrac", "CompSquare", "Expanded", "LowestTerms",
    ],
    "stack-docs/Authoring/Answer_Tests/Numerical.md": [
        "NumRelative", "NumAbsolute", "NumSigFigs", "NumDecPlaces", "NumDecPlacesWrong",
        "SigFigsStrict", "GT", "GTE",
    ],
    "stack-docs/Authoring/Answer_Tests/String.md": [
        "String", "StringSloppy", "SRegExp", "Levenshtein",
    ],
    "stack-docs/Authoring/Answer_Tests/Rule_based.md": [
        "EqualComAssRules",
    ],
    "stack-docs/Authoring/Answer_Tests/Other.md": [
        "Sets", "Equiv", "EquivFirst", "PropLogic", "Validator", "SameType",
    ],
    # STACK documents these in Topics/Units.md; the copy sits with the other
    # families since 2026-10-19, so they have a family page like the rest.
    "stack-docs/Authoring/Answer_Tests/Units.md": [
        "Units", "UnitsStrict", "UnitsAbsolute", "UnitsRelative",
        "UnitsStrictAbsolute", "UnitsStrictRelative",
    ],
}


def cases_page(test: str) -> str:
    """The on-demand page of STACK's own cases for one answer test."""
    return f"stack-docs/Authoring/Answer_Tests/Cases/{test}.md"


def _answer_test_rules() -> list:
    """
    Build one rule per answer test: the family page (context: what the whole
    group is for) plus that test's own Cases page (what STACK returns on its
    own test cases, edge cases included).

    Generated rather than typed out because the mapping is completely regular
    — and because a hand-written list of ~40 near-identical entries is where
    a typo hides forever.
    """
    rules = []
    for family_page, tests in _ANSWER_TEST_FAMILIES.items():
        for test in tests:
            rules.append(Rule(
                name=f"answertest-{test}",
                why=f"a PRT node uses the {test} answer test",
                pages=(family_page, cases_page(test)),
            ))
    return rules


# --------------------------------------------------------------- input types

# The value inside an <input>'s <type> element -> the page for that input kind.
# Types absent from this table (algebraic, boolean, ...) are covered well
# enough by the core Inputs cheat sheet and get no on-demand suggestion.
_INPUT_TYPE_PAGES = {
    "numerical": ("stack-docs/Authoring/Inputs/Numerical_input.md",),
    "matrix": ("stack-docs/Authoring/Inputs/Matrix_input.md",),
    "varmatrix": ("stack-docs/Authoring/Inputs/Matrix_input.md",),
    "checkbox": ("stack-docs/Authoring/Inputs/Multiple_choice_input.md",),
    "radio": ("stack-docs/Authoring/Inputs/Multiple_choice_input.md",),
    "dropdown": ("stack-docs/Authoring/Inputs/Multiple_choice_input.md",),
    "string": ("stack-docs/Authoring/Inputs/Text_input.md",),
    "textarea": ("stack-docs/Authoring/Inputs/Multiline_input.md",),
    "notes": ("stack-docs/Authoring/Inputs/Text_input.md",),
    "equiv": ("stack-docs/Specialist_tools/Equivalence_reasoning/Equivalence_input.md",),
    "units": ("stack-docs/Authoring/Answer_Tests/Units.md",),
    "parsons": ("stack-docs/Specialist_tools/Drag_and_drop/Question_block.md",),
    "geogebra": ("stack-docs/Specialist_tools/GeoGebra/Question_block.md",),
}


# ------------------------------------------------------------- textual rules
#
# Each entry is (rule name, regular expression searched in the relevant part of
# the XML, human reason, pages). Kept as plain data so the whole table can be
# read top to bottom by someone who does not read Python.

# Searched across the whole question (text, feedback, variables — a block can
# legitimately appear in any CASText field).
_WHOLE_QUESTION_RULES = [
    ("block-lang", r"\[\[\s*lang", "the question uses [[lang]] multilingual blocks",
     ("stack-docs/Authoring/Languages.md",)),
    ("block-parsons", r"\[\[\s*parsons", "the question uses a [[parsons]] drag-and-drop block",
     ("stack-docs/Specialist_tools/Drag_and_drop/Question_block.md",
      "stack-docs/Specialist_tools/Drag_and_drop/index.md")),
    ("block-jsxgraph", r"\[\[\s*jsxgraph", "the question embeds a [[jsxgraph]] interactive plot",
     ("stack-docs/Specialist_tools/JSXGraph/Question_block.md",
      "stack-docs/Specialist_tools/JSXGraph/Binding.md")),
    ("block-geogebra", r"\[\[\s*geogebra", "the question embeds a [[geogebra]] applet",
     ("stack-docs/Specialist_tools/GeoGebra/Question_block.md",)),
    ("block-javascript", r"\[\[\s*(javascript|iframe)", "the question runs custom client-side JavaScript",
     ("stack-docs/Specialist_tools/STACK-JS/index.md",)),
    ("plot", r"\bplot\s*\(", "the question draws a Maxima plot",
     ("stack-docs/CAS/Maxima_plot.md",)),
]

# Searched in <questionvariables> and PRT <feedbackvariables> only — these are
# Maxima code, and the same word inside question text usually means nothing.
_MAXIMA_RULES = [
    ("random-advanced", r"\brand_with_prohib\b|\brand_with_step\b|\brandom_subset\b|\brand_selection\b",
     "randomisation beyond a plain rand() — exclusions, steps, or random subsets",
     ("stack-docs/CAS/Random.md",)),
    ("random-of-matrix", r"\brand\s*\(\s*matrix",
     "a randomly generated matrix",
     ("stack-docs/CAS/Random.md", "stack-docs/CAS/Matrix.md")),
    ("matrix", r"\bmatrix\s*\(|\binvert\s*\(|\brank\s*\(|\btranspose\s*\(|\bdeterminant\s*\(|\bnullspace\s*\(|\btriangularize\s*\(",
     "the question works with matrices",
     ("stack-docs/CAS/Matrix.md",)),
    ("equations", r"\bsolve\s*\(|\blinsolve\s*\(|\balgsys\s*\(",
     "the question asks the student to solve an equation or system — comparing to a solution set directly is the classic trap",
     ("stack-docs/CAS/Equations.md",)),
    ("inequalities", r"\bstack_intersect\b|\bstack_union\b|%and\b|%or\b",
     "the answer involves inequalities or logical combinations",
     ("stack-docs/CAS/Inequalities.md", "stack-docs/CAS/Real_Intervals.md")),
    ("complex", r"\brectform\s*\(|\bpolarform\s*\(|\bcarg\s*\(|\bconjugate\s*\(",
     "the question displays or manipulates complex numbers",
     ("stack-docs/CAS/Complex_numbers.md",)),
    ("number-formatting", r"\bstackfltfmt\b|\bstackintfmt\b|\bdispdp\b|\bsignificantfigures\b|\bdecimalplaces\b",
     "the question controls how numbers are displayed or rounded",
     ("stack-docs/CAS/Numbers.md",)),
    ("no-simplification", r"simp\s*:\s*false",
     "the question turns automatic simplification off, which changes display and equality behaviour",
     ("stack-docs/CAS/Simplification.md",)),
    ("strings", r"\bsconcat\s*\(|\bsimplode\s*\(|\bssubst\s*\(|\bstring\s*\(",
     "the question builds or compares Maxima strings",
     ("stack-docs/CAS/Strings.md",)),
    ("statistics", r"\bmean\s*\(|\bstd\s*\(|\bvariance\s*\(|\brandom_normal\s*\(|\bpdf_\w+\s*\(",
     "the question uses Maxima's statistics packages",
     ("stack-docs/CAS/Statistics.md",)),
    ("permutations", r"\bpermutations\s*\(|\bcycle\w*\s*\(",
     "the answer is a permutation or product of cycles",
     ("stack-docs/CAS/Permutations.md",)),
    ("rewrite-rules", r"\bletsimp\s*\(|\blet\s*\(",
     "the question uses Maxima's pattern-rewriting rules",
     ("stack-docs/CAS/Rules.md",)),
    ("error-trapping", r"\berrcatch\s*\(",
     "the question traps a CAS runtime error",
     ("stack-docs/Authoring/Error_trapping.md",)),
    ("inclusions", r"\bstack_include\w*\s*\(",
     "the question pulls in shared code from elsewhere",
     ("stack-docs/Authoring/Inclusions.md",)),
    ("subscripts", r"\btexput\s*\(",
     "the question customises how a variable is TeX-displayed",
     ("stack-docs/CAS/Subscripts.md",)),
    ("predicates", r"\bis\s*\(\s*\w+p\s*\(|\bdefine\s*\(\s*\w+p\s*\(",
     "the question defines a true/false predicate used inside a PRT",
     ("stack-docs/CAS/Predicate_functions.md",)),
]

# Searched only in <input> blocks: options whose behaviour has its own page.
_INPUT_OPTION_RULES = [
    ("input-validator", r"<options>[^<]*\bvalidator\b", "an input uses a custom validator function",
     ("stack-docs/CAS/Validator.md",)),
    ("input-syntax", r"<insertstars>\s*[1-9]|<syntaxattribute>\s*1", "the input changes how student syntax is parsed",
     ("stack-docs/Authoring/Inputs/Input_syntax.md",)),
]


def all_rules() -> list:
    """Every rule in the table, in one flat list — used by tests and tooling."""
    rules = list(_answer_test_rules())
    for input_type, pages in sorted(_INPUT_TYPE_PAGES.items()):
        rules.append(Rule(
            name=f"input-type-{input_type}",
            why=f"the question has an input of type '{input_type}'",
            pages=pages,
        ))
    for name, _pattern, why, pages in _WHOLE_QUESTION_RULES + _MAXIMA_RULES + _INPUT_OPTION_RULES:
        rules.append(Rule(name=name, why=why, pages=pages))
    return rules


# --------------------------------------------------------------- the lookup

_INPUT_BLOCK = re.compile(r"<input>.*?</input>", re.DOTALL)
_INPUT_TYPE = re.compile(r"<type>\s*([\w-]+)\s*</type>")
_MAXIMA_BLOCK = re.compile(r"<(?:questionvariables|feedbackvariables)>.*?</(?:questionvariables|feedbackvariables)>", re.DOTALL)
_ANSWER_TEST = re.compile(r"<answertest>\s*([\w]+)\s*</answertest>")


def _add(found: dict, page: str, reason: str, cheat_sheet_pages: set) -> None:
    suggestion = found.get(page)
    if suggestion is None:
        suggestion = Suggestion(path=page, has_cheat_sheet=page in cheat_sheet_pages)
        found[page] = suggestion
    if reason not in suggestion.reasons:
        suggestion.reasons.append(reason)


def suggest_reference_pages(question_xml: str) -> list:
    """
    Look at one question's XML and return every documentation page the table
    says is relevant, each with the reason(s) it was suggested.

    Ordered most-triggered first, then alphabetically, so the output is stable
    — a table whose answer wobbles between runs is not much better than a
    similarity score.
    """
    cheat_sheet_pages = _cheat_sheet_paths()
    found: dict = {}

    input_blocks = "\n".join(_INPUT_BLOCK.findall(question_xml))
    maxima_blocks = "\n".join(_MAXIMA_BLOCK.findall(question_xml))

    # 1. Input types.
    for input_type in _INPUT_TYPE.findall(input_blocks):
        for page in _INPUT_TYPE_PAGES.get(input_type.lower(), ()):  # unknown type -> no suggestion
            _add(found, page, f"the question has an input of type '{input_type}'", cheat_sheet_pages)

    # 2. Answer tests used by the PRTs.
    families = {test: family for family, tests in _ANSWER_TEST_FAMILIES.items() for test in tests}
    for test in _ANSWER_TEST.findall(question_xml):
        reason = f"a PRT node uses the {test} answer test"
        if test in families:
            _add(found, families[test], reason, cheat_sheet_pages)
        page = cases_page(test)
        if os.path.isfile(os.path.join(_ON_DEMAND_DOCS, page[len("stack-docs/"):])):
            _add(found, page, reason, cheat_sheet_pages)

    # 3. Text rules, each searched in the part of the question where it means something.
    for rules, haystack in (
        (_WHOLE_QUESTION_RULES, question_xml),
        (_MAXIMA_RULES, maxima_blocks),
        (_INPUT_OPTION_RULES, input_blocks),
    ):
        for _name, pattern, why, pages in rules:
            if re.search(pattern, haystack, re.IGNORECASE):
                for page in pages:
                    _add(found, page, why, cheat_sheet_pages)

    return sorted(found.values(), key=lambda s: (-len(s.reasons), s.path))


def suggest_from_plan_text(plan_text: str) -> list:
    """
    The much smaller table that still works before a question exists: an
    answer test named in a plan is still that answer test.

    Deliberately narrow. Everything else about a plan — the topic, the
    pedagogy, the shape of the feedback — is prose, and turning prose into
    pages is a retrieval problem, not a lookup.
    """
    cheat_sheet_pages = _cheat_sheet_paths()
    found: dict = {}
    families = {test: family for family, tests in _ANSWER_TEST_FAMILIES.items() for test in tests}
    for test, family_page in sorted(families.items()):
        # Word boundary both sides so "Int" does not match "Integer".
        if re.search(rf"\b{re.escape(test)}\b", plan_text):
            reason = f"the plan names the {test} answer test"
            _add(found, family_page, reason, cheat_sheet_pages)
            _add(found, cases_page(test), reason, cheat_sheet_pages)
    return sorted(found.values(), key=lambda s: (-len(s.reasons), s.path))


def missing_pages() -> list:
    """
    Every page named by a rule that does not actually exist on disk.

    A rule pointing at a file that isn't there is worse than no rule: it sends
    an agent to fetch something it will be told doesn't exist, and it looks
    like coverage in a review. The test suite keeps this empty.
    """
    missing = []
    for rule in all_rules():
        for page in rule.pages:
            if not page.startswith("stack-docs/"):
                missing.append((rule.name, page))
                continue
            tail = page[len("stack-docs/"):].replace("/", os.sep)
            on_disk = os.path.join(_ON_DEMAND_DOCS, tail)
            sheet_on_disk = os.path.join(_CHEAT_SHEETS, tail)
            if not os.path.isfile(on_disk) and not os.path.isfile(sheet_on_disk):
                missing.append((rule.name, page))
    return missing
