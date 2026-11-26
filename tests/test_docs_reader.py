"""
The docs finder and reader (agents/docs_reader.py, 2026-11-04): pages named from the index only, each
part of a sheet read on its own, every quoted line checked to be in the part, and one more finder
round when no part had anything. What a model quotes well is the bench's to measure; this pins the
contracts and the small contexts.
"""

import pytest

from agents.docs_reader import DocsReplyError, consult, parse_pages, parse_quotes, parts_of, split_page
from tests.conftest import FakeResponse

REVEAL = "Authoring/Question_blocks/Dynamic_blocks.md"
CASTEXT = "Authoring/CASText.md"
SHEETS = {
    REVEAL: ("---\ntitle: Dynamic blocks\nsource: on-demand/x.md\n---\n# Dynamic blocks\n\n"
             "## `[[reveal input=\"ans1\" value=\"true\"]]`\nShows content on a match of an input's value.\n"
             "- **Trap:** with an MCQ input, match the NUMBERED value.\n"),
    CASTEXT: "# CASText\n\n`{@x@}` shows the value of x.\n",
}
QUOTE = "QUOTE:\nShows content on a match of an input's value.\n- **Trap:** with an MCQ input, match the NUMBERED value."


class Docs:
    """Plays the finder (a queue of replies) and the readers (a function of the part they get); records each call."""

    def __init__(self, finder=(), reader=None):
        self.finder = list(finder)
        self.reader = reader or (lambda message: "NOTHING")
        self.calls = []

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        label = kwargs["agent_label"]
        if label == "docs_finder":
            text = self.finder.pop(0) if self.finder else "PAGES:"
        else:
            text = self.reader(kwargs["user_message"])
        return FakeResponse(text=text, agent_label=label)

    def asked(self, label):
        return [call["user_message"] for call in self.calls if call["agent_label"] == label]


def _reveal_only(message):
    return QUOTE if "Shows content" in message else "NOTHING"


def test_the_finder_names_real_pages_it_hasn_t_read_three_at_most():
    assert parse_pages(f"PAGES:\n- `{REVEAL}`\n{CASTEXT}\n", SHEETS) == [REVEAL, CASTEXT]
    assert parse_pages(f"PAGES:\n{REVEAL}\n{CASTEXT}", SHEETS, read=(REVEAL,)) == [CASTEXT]
    assert parse_pages("PAGES:\n", SHEETS) == []
    with pytest.raises(DocsReplyError, match="Not in the index: `Authoring/Reveal.md`"):
        parse_pages("PAGES:\nAuthoring/Reveal.md", SHEETS)
    with pytest.raises(DocsReplyError, match="Start the reply with `PAGES:`"):
        parse_pages(REVEAL, SHEETS)


def test_a_heading_of_the_finder_s_own_is_no_path_and_a_ticked_path_keeps_its_words_out():
    """The planner bench, 2026-11-06: "EXAMPLES:" was refused as a path, and every page named with it was lost."""
    assert parse_pages(f"PAGES:\n{REVEAL}\n\nEXAMPLES:\n{CASTEXT}\n", SHEETS) == [REVEAL, CASTEXT]
    assert parse_pages(f"PAGES:\n{REVEAL}\n\n**SOLVED EXAMPLES:**\n", SHEETS) == [REVEAL]
    assert parse_pages(f"PAGES:\n- `{CASTEXT}`: the closest match, with `{{@x@}}` in it.\n", SHEETS) == [CASTEXT]


def test_a_line_that_names_nothing_is_dropped_when_the_reply_names_a_real_page():
    """The planner bench, 2026-11-06: one lookup in 13 lost its real pages to a sentence and a `..` path."""
    assert parse_pages(f"PAGES:\n{REVEAL}\nThese cover the reveal block.\n", SHEETS) == [REVEAL]
    climbing = REVEAL.replace("/", "/Question_blocks/../", 1)
    assert climbing != REVEAL and parse_pages(f"PAGES:\n{climbing}\n", SHEETS) == [REVEAL]
    with pytest.raises(DocsReplyError, match="Not in the index: `Examples`"):
        parse_pages("PAGES:\nExamples\n", SHEETS)


def test_a_quote_must_be_in_the_part_as_written():
    part = SHEETS[REVEAL]
    assert parse_quotes(QUOTE, part) == [QUOTE.split("\n", 1)[1]]
    assert parse_quotes("NOTHING", part) == []
    # A line the page wraps may come back joined: the words and their order are what count.
    assert parse_quotes("QUOTE:\nShows content on a    match\nof an input's value.", part)
    with pytest.raises(DocsReplyError, match="isn't in the part as written"):
        parse_quotes("QUOTE:\nShows a part when the student picks the option.", part)
    with pytest.raises(DocsReplyError, match="under `QUOTE:`"):
        parse_quotes("The reveal block shows content.", part)
    # The trial of 2026-11-04: right lines fenced in ``` with a remark of the reader's own between them.
    fenced = ("QUOTE:\n```\nShows content on a match of an input's value.\n```\n\nAnd the trap that goes with it:\n"
              "```\n- **Trap:** with an MCQ input, match the NUMBERED value.\n```")
    assert parse_quotes(fenced, part) == ["Shows content on a match of an input's value.\n"
                                          "- **Trap:** with an MCQ input, match the NUMBERED value."]


def test_an_example_named_as_a_file_is_the_same_example():
    from agents.docs_reader import examples_corpus
    from agents.examples_catalog import Example
    corpus = examples_corpus({"Features/Radio": Example("Features/Radio", "Radio", "STACK's feature example")})
    assert parse_pages("PAGES:\nFeatures/Radio.md\nFeatures/Radio.xml", corpus) == ["Features/Radio"], "named once"
    with pytest.raises(DocsReplyError, match="Not in the index"):
        parse_pages("PAGES:\nFeatures/Checkbox.md", corpus)


def test_a_sheet_is_cut_at_its_headings_and_read_without_its_front_matter():
    page = "".join(f"## Part {n}\n" + "word " * 40 + "\n\n" for n in range(6))
    parts = split_page(page, limit=500)
    assert len(parts) > 1 and all(len(p) <= 500 for p in parts)
    assert all(p.startswith("## Part") for p in parts), "a part starts at a heading"
    assert "".join(parts).count("word") == 240, "nothing lost"
    assert parts_of(REVEAL, SHEETS) == [(REVEAL, SHEETS[REVEAL].split("---\n", 2)[2].strip())]


def test_each_agent_has_a_small_context_and_only_found_lines_come_back():
    docs = Docs(finder=[f"PAGES:\n{REVEAL}\n{CASTEXT}"], reader=_reveal_only)
    found = consult("THE PLAN:\nshow the roots' boxes by the student's choice", docs, docs, sheets=SHEETS)

    assert found.pages == [REVEAL, CASTEXT] and found.quotes == 1
    assert found.text == f"=== {REVEAL} ===\n" + QUOTE.split("\n", 1)[1]
    assert len(found.responses) == 3, "one finder call, one reader per part"
    finder = next(call for call in docs.calls if call["agent_label"] == "docs_finder")
    assert finder["system_prompt_tail"].startswith("THE INDEX (pages):"), "the index after the instructions, cached"
    assert "Shows content" not in finder["user_message"] + finder["system_prompt_tail"], "the finder never sees a sheet"
    for call in docs.calls:
        if call["agent_label"] == "docs_reader":
            assert not call["system_prompt_tail"] and call["user_message"].count("THE PART") == 1, "a reader sees one part"


def test_a_passage_already_quoted_line_by_line_is_left_out(monkeypatch):
    monkeypatch.setattr("agents.docs_reader.PART_CHARS", 150)   # two parts, the same line in each
    two = {REVEAL: SHEETS[REVEAL] + "\n# More\n\nShows content on a match of an input's value.\n"}
    docs = Docs(finder=[f"PAGES:\n{REVEAL}"],
                reader=lambda m: "QUOTE:\nShows content on a match of an input's value." if "Shows content" in m else "NOTHING")
    found = consult("THE QUESTION: reveal?", docs, docs, sheets=two)
    assert len(docs.asked("docs_reader")) >= 2 and found.quotes == 1


def test_when_no_part_has_anything_the_finder_is_asked_again_told_what_was_read():
    docs = Docs(finder=[f"PAGES:\n{CASTEXT}", f"PAGES:\n{REVEAL}"], reader=_reveal_only)
    found = consult("THE QUESTION: how do I show a part by the student's choice?", docs, docs,
                    suggested=[CASTEXT], sheets=SHEETS)

    first, second = docs.asked("docs_finder")
    assert "SUGGESTED BY THE PLANNER OR BY CODE" in first and CASTEXT in first.split("SUGGESTED BY", 1)[1]
    assert f"ALREADY READ, WITH NOTHING FOR THE REQUEST (never name them again):\n{CASTEXT}" in second
    assert found.pages == [CASTEXT, REVEAL] and found.quotes == 1


def test_a_reader_that_rewords_is_asked_once_more_then_left_out():
    docs = Docs(finder=[f"PAGES:\n{REVEAL}"], reader=lambda message: "QUOTE:\nReveal shows a part.")
    found = consult("THE QUESTION: reveal?", docs, docs, sheets=SHEETS)

    assert found.text == "" and found.quotes == 0
    retry = docs.asked("docs_reader")[1]
    assert "YOUR LAST REPLY DIDN'T READ" in retry and "isn't in the part as written" in retry


def test_the_desk_reads_the_examples_like_the_documentation_from_one_index():
    """
    Michele, 2026-11-04: examples described and tagged, chosen like the documentation's pages and read
    piece by piece ("non c'è differenza fra come venga trattato un pezzo e l'altro"); one index, so one
    finder call a lookup.
    """
    from agents.docs_reader import MAX_PAGES, QUOTED, QUOTED_EXAMPLES, ReferenceDesk
    from agents.examples_catalog import Example, tags_of
    fields = ("QUESTIONTEXT:\n<p>How many roots? [[input:ans1]] [[validation:ans1]]</p>\n"
              "[[reveal input=\"ans1\" value=\"2\"]]<p>[[input:ans2]] [[validation:ans2]]</p>[[/reveal]]\n\n"
              "QUESTIONVARIABLES:\na: rand_with_prohib(-5,5,[0]);\n\nINPUT ans1:\nTYPE: radio\nTANS: ta1\n\n"
              "INPUT ans2:\nTYPE: algebraic\nTANS: ta2\n")
    assert tags_of(fields) == ["input:algebraic", "input:radio", "block:reveal", "rand:rand_with_prohib", "boxes:2"]
    examples = {"Features/Reveal": Example("Features/Reveal", "Reveal", "STACK's feature example",
                                               tags_of(fields), "How many roots?", fields)}
    line = '[[reveal input="ans1" value="2"]]<p>[[input:ans2]] [[validation:ans2]]</p>[[/reveal]]'

    docs = Docs(finder=[f"PAGES:\n{REVEAL}\nFeatures/Reveal.md"] * 3,
                reader=lambda m: f"QUOTE:\n{line}" if line in m else _reveal_only(m))
    desk = ReferenceDesk("show the second box by the choice", docs, docs, sheets=SHEETS, examples=examples)
    found = desk.for_job("Build the whole question.")
    assert found == (f"{QUOTED}\n=== {REVEAL} ===\n" + QUOTE.split("\n", 1)[1] +
                     f"\n\n{QUOTED_EXAMPLES}\n=== Features/Reveal ===\n{line}"), "each shelf under its heading"
    finder = docs.calls[0]
    assert finder["system_prompt_tail"].startswith("THE INDEX (pages and examples):")
    assert "SOLVED EXAMPLES, one row per example question" in finder["system_prompt_tail"]
    assert "block:reveal" in finder["system_prompt_tail"] and "rand_with_prohib(" not in finder["system_prompt_tail"], \
        "the finder sees the tags, never the fields"
    assert f"at most {MAX_PAGES}" in finder["system_prompt"], "its prompt says how many it may name"

    failure = desk.for_failure("Build the whole question.", "ans2 is not on the page", hints=(REVEAL,))
    assert QUOTED_EXAMPLES in failure and line in failure, "after a failure, the examples too"
    answer = desk.answer("how do I show a box only when the student picks an option?")
    assert QUOTED_EXAMPLES in answer and line in answer, "and for an author's question"
    asked = docs.asked("docs_finder")
    assert len(asked) == 3, "one finder call a lookup, both shelves in it"
    assert "SUGGESTED BY" in asked[1] and REVEAL in asked[1].split("SUGGESTED BY", 1)[1], "code's hints go with it"
    assert desk.pages == [REVEAL, "Features/Reveal"]
    assert ReferenceDesk("p", docs, docs, sheets=SHEETS, docs=False).answer("q") == \
        "(nothing in STACK's documentation or its examples on this)", "a desk with no shelf open has nothing"


# --- The shortlist, the view and the whole units (2026-11-05) ---------------------------------------

FIELDS = r"""QUESTIONTEXT:
<p>Expand \({@p1@}\). [[input:ans1]] [[validation:ans1]]</p>
<p>Is it a square?</p>
[[reveal input="ans2" value="true"]]
<p>Write the root: [[input:ans3]]</p>
[[/reveal]]

QUESTIONVARIABLES:
p1: (x+a)^2;
p2: expand(p1);

GENERALFEEDBACK:
First line of the feedback.
Second line of the feedback.

Another paragraph.

INPUT ans1:
TYPE: algebraic
TANS: p2
SYNTAXHINT:

PRT prt1:
VALUE: 1
FEEDBACKVARIABLES:
sa: expand(ans1);
NODE 0:
SANS: sa
TANS: p2
TRUENEXT: 1
NODE 1:
SANS: ans1
TANS: p2
TEST: CasEqual

QTEST 1:
INPUT ans1: p2
INPUT ans2:
EXPECT prt1: NODE1-T
"""
# An empty value keeps its space after the colon, as the fields view writes it.
FIELDS = FIELDS.replace("SYNTAXHINT:\n", "SYNTAXHINT: \n").replace("INPUT ans2:\n", "INPUT ans2: \n")


def _example(key, fields=FIELDS):
    from agents.examples_catalog import Example, tags_of
    return Example(key, key.split("/")[-1], "STACK's library", tags_of(fields), "Expand a square", fields)


def test_a_quote_from_an_example_widens_to_its_whole_unit():
    """
    Michele, 2026-11-05: "quote bigger pieces, whole fields or the meaningful unit of a field";
    `p2: expand(p1)` is useless without p1.
    """
    from agents.docs_reader import widen_quote
    variables = "QUESTIONVARIABLES:\np1: (x+a)^2;\np2: expand(p1);"
    assert widen_quote("p2: expand(p1);", FIELDS) == variables, "the variables: the section, heading included"
    assert widen_quote("sa: expand(ans1);", FIELDS) == "FEEDBACKVARIABLES:\nsa: expand(ans1);"
    assert widen_quote("TEST: CasEqual", FIELDS) == \
        "PRT prt1:\nNODE 1:\nSANS: ans1\nTANS: p2\nTEST: CasEqual", "a node, headed by its PRT"
    whole_prt = widen_quote("VALUE: 1", FIELDS)
    assert whole_prt.startswith("PRT prt1:\nVALUE: 1\nFEEDBACKVARIABLES:") and whole_prt.endswith("TEST: CasEqual"), \
        "the PRT's own lines: the whole PRT"
    assert widen_quote("TYPE: algebraic", FIELDS) == "INPUT ans1:\nTYPE: algebraic\nTANS: p2\nSYNTAXHINT: "
    qtest = "QTEST 1:\nINPUT ans1: p2\nINPUT ans2: \nEXPECT prt1: NODE1-T"
    assert widen_quote("EXPECT prt1: NODE1-T", FIELDS) == qtest, "an empty test input is no INPUT block"
    assert widen_quote("EXPECT prt1: NODE1-T", FIELDS.replace("ans2: \n", "ans2:\n")) == \
        qtest.replace("ans2: \n", "ans2:\n"), "nor without its space"
    assert widen_quote("<p>Write the root: [[input:ans3]]</p>", FIELDS) == \
        '[[reveal input="ans2" value="true"]]\n<p>Write the root: [[input:ans3]]</p>\n[[/reveal]]', "the CASText block"
    assert widen_quote("Second line of the feedback.", FIELDS) == \
        "GENERALFEEDBACK:\nFirst line of the feedback.\nSecond line of the feedback.", "else its paragraph"
    assert widen_quote("Another paragraph.", FIELDS) == "Another paragraph."
    # Two quotes in the part's order, each in its own unit, a blank line between them.
    assert widen_quote("TYPE: algebraic\np1: (x+a)^2;", FIELDS) == \
        variables + "\n\nINPUT ans1:\nTYPE: algebraic\nTANS: p2\nSYNTAXHINT: "
    # A line the example has twice (`TANS: p2`) is taken next to the rest of the quote.
    assert widen_quote("SANS: ans1\nTANS: p2", FIELDS) == "PRT prt1:\nNODE 1:\nSANS: ans1\nTANS: p2\nTEST: CasEqual"


def test_a_node_without_its_prt_in_the_part_and_a_block_on_one_line():
    from agents.docs_reader import widen_quote
    part = ("NODE 2:\nSANS: ans1\nTANS: ta\n\nQUESTIONTEXT:\n<p>Pick one.</p>\n"
            'Intro [[if test="a>0"]]positive[[/if]] and the rest.\nMore of it.')
    assert widen_quote("TANS: ta", part) == "NODE 2:\nSANS: ans1\nTANS: ta"
    assert widen_quote('[[if test="a>0"]]positive[[/if]]', part) == \
        'Intro [[if test="a>0"]]positive[[/if]] and the rest.', "a quote inside a block on one line: that line"
    assert widen_quote("and the rest.", part) == \
        'QUESTIONTEXT:\n<p>Pick one.</p>\nIntro [[if test="a>0"]]positive[[/if]] and the rest.\nMore of it.', \
        "beside the block, not in it: the paragraph"


def test_a_quoted_line_is_found_as_itself_before_a_line_that_contains_it():
    """
    Review of 2026-11-05: in Topics' test_1_integration the node's `TANS: ta` widened to the input
    holding `TANS: ta+c`, and the line the reader quoted was not in what the step got.
    """
    from agents.docs_reader import widen_quote
    part = ("PRT prt1:\nNODE 0:\nSANS: ans1\nTANS: ta1\nTEST: AlgEquiv\n"
            "NODE 1:\nSANS: ans1\nTANS: ta\nTEST: CasEqual")
    assert widen_quote("TANS: ta", part) == "PRT prt1:\nNODE 1:\nSANS: ans1\nTANS: ta\nTEST: CasEqual"
    integration = "INPUT ans1:\nTYPE: algebraic\nTANS: ta+c\n\nPRT prt1:\nNODE 0:\nSANS: ans1\nTANS: ta"
    assert widen_quote("TANS: ta", integration) == "PRT prt1:\nNODE 0:\nSANS: ans1\nTANS: ta"
    # Part of a line, which no line is exactly, still finds the line holding it.
    assert widen_quote("ta+c", integration) == "INPUT ans1:\nTYPE: algebraic\nTANS: ta+c"


def test_an_example_s_unit_is_kept_unless_one_earlier_unit_of_the_same_example_holds_it():
    """
    Review of 2026-11-05: Lib/Y's node (tb tested by CasEqual) went because Lib/X's two nodes held its
    lines between them; a unit is made of lines every example has.
    """
    from agents.docs_reader import examples_corpus
    x = ("PRT prt1:\nNODE 0:\nSANS: ans1\nTANS: ta\nTEST: CasEqual\n"
         "NODE 1:\nSANS: ans1\nTANS: tb\nTEST: AlgEquiv\n")
    y = "PRT prt1:\nNODE 0:\nSANS: ans1\nTANS: tb\nTEST: CasEqual\n"
    corpus = examples_corpus({"Lib/X": _example("Lib/X", x), "Lib/Y": _example("Lib/Y", y)})

    def reader(message):
        if "THE PART (Lib/X)" in message:   # both nodes, then one of them again
            return "QUOTE:\nTANS: ta\n\nQUOTE:\nTANS: tb\n\nQUOTE:\nTEST: AlgEquiv"
        return "QUOTE:\nTANS: tb"
    docs = Docs(finder=["PAGES:\nLib/X\nLib/Y"], reader=reader)
    found = consult("THE QUESTION: how do I test tb?", docs, docs, corpus=corpus)
    assert [label for label, _quote in found.blocks] == ["Lib/X", "Lib/X", "Lib/Y"], \
        "X's second node once, Y's node kept"
    assert found.blocks[2][1] == y.strip()


def test_a_unit_longer_than_the_limit_stays_as_quoted():
    from agents.docs_reader import UNIT_CHARS, widen_quote
    long_variables = "QUESTIONVARIABLES:\n" + "".join(f"v{n}: {n}*x;\n" for n in range(UNIT_CHARS // 8))
    assert widen_quote("v3: 3*x;", long_variables) == "v3: 3*x;"
    assert widen_quote("p2: expand(p1);", FIELDS, limit=20) == "p2: expand(p1);"


class FakeIndex:
    """Plays agents/examples_search.py's ExampleIndex: a fixed shortlist, and what it was asked."""
    asked = []

    def __init__(self, examples):
        self.examples = examples

    def shortlist(self, request, code="", k=15):
        FakeIndex.asked.append((request, code, k))
        return {key: e for key, e in self.examples.items() if key.endswith("Chosen")}


def _desk(monkeypatch, docs, **kwargs):
    from agents.docs_reader import ReferenceDesk
    FakeIndex.asked = []
    monkeypatch.setattr("agents.docs_reader.ExampleIndex", FakeIndex)
    examples = {key: _example(key) for key in ("Lib/Chosen", "Lib/Other")}
    return ReferenceDesk("expand a square", docs, docs, sheets=SHEETS, examples=examples, **kwargs)


def test_the_finder_sees_and_may_name_only_the_shortlist_code_chose(monkeypatch):
    from agents.docs_reader import SHORTLIST
    docs = Docs(finder=["PAGES:\nLib/Other", "PAGES:\nLib/Other"])
    desk = _desk(monkeypatch, docs)
    assert desk.for_job("Build the whole question.", code="p1: (x+a)^2;") == ""

    first, second = (call for call in docs.calls if call["agent_label"] == "docs_finder")
    tail = first["system_prompt_tail"]
    assert "`Lib/Chosen`" in tail and "Lib/Other" not in tail, "only the shortlist in the index"
    assert tail.index("STACK'S DOCUMENTATION") < tail.index("SOLVED EXAMPLES"), "the documentation first, cached"
    assert "Not in the index: `Lib/Other`" in second["user_message"], "an example outside the shortlist is refused"
    request, code, k = FakeIndex.asked[0]
    assert request == "expand square" and code == "p1: (x+a)^2;" and k == SHORTLIST, \
        "the plan's words (stopwords out) and the code reach the shortlist"

    desk.for_job("Build the whole question.", code="p1: (x+a)^2;")
    assert len(FakeIndex.asked) == 1, "the same request and code: not asked again"
    desk.for_job("Build the whole question.", code="p1: (x-a)^2;")
    assert len(FakeIndex.asked) == 2 and FakeIndex.asked[1][1] == "p1: (x-a)^2;", "new code, a new lookup"
    desk.for_failure("Build the whole question.", "ans1 is wrong", code="c1")
    desk.answer("how?", code="c2")
    assert [code for _r, code, _k in FakeIndex.asked[2:]] == ["c1", "c2"]


def test_the_shortlist_searches_by_the_plan_s_goal_not_its_whole_text(monkeypatch):
    """
    2026-11-05, the varied set: from the whole plan, B10's circle ranked differential equations first (the
    plan's words on grading and variants are rare in the library); from its GOAL line, the circle questions.
    """
    from agents.docs_reader import ReferenceDesk, plan_goal
    plan = ("Here's the plan:\nGOAL (non-negotiable): Test whether the student can find the circle through three "
            "points.\nGRADING: radio, random variants")
    assert plan_goal(plan) == "Test whether the student can find the circle through three points."
    assert plan_goal("no goal line, just a plan") == "no goal line, just a plan"
    FakeIndex.asked = []
    monkeypatch.setattr("agents.docs_reader.ExampleIndex", FakeIndex)
    docs = Docs(finder=["PAGES:"] * 3)
    desk = ReferenceDesk(plan, docs, docs, sheets=SHEETS, examples={"Lib/Chosen": _example("Lib/Chosen")})
    desk.for_job("Build it.")
    desk.for_failure("Build it.", "inpart: fell off the end")
    desk.answer("how do I draw a point?")
    searched = [request for request, _code, _k in FakeIndex.asked]
    assert searched[0] == "circle through three points", \
        "the goal only, for the job, without its talk of assessing ('Test whether the student can')"
    assert "inpart: fell off the end" in searched[1] and "GRADING" not in searched[1], "goal and failure"
    assert searched[2].startswith("how do I draw a point?") and "random variants" not in searched[2]


def test_stack_s_feature_examples_and_templates_stay_on_the_shelf_whatever_the_words(monkeypatch):
    """
    A request rarely names the feature it needs (B6, 2026-11-04: boxes shown by the student's choice are a
    reveal block): STACK's feature examples and templates are always in the finder's index; another
    collection's question only when the shortlist chose it.
    """
    from agents.docs_reader import ReferenceDesk
    FakeIndex.asked = []
    monkeypatch.setattr("agents.docs_reader.ExampleIndex", FakeIndex)
    examples = {key: _example(key) for key in ("HELM/Chosen", "HELM/Other", "Features/Reveal", "Templates/Parsons")}
    docs = Docs(finder=["PAGES:"])
    ReferenceDesk("show a box by the student's choice", docs, docs, sheets=SHEETS, examples=examples).for_job("x")
    tail = next(call for call in docs.calls if call["agent_label"] == "docs_finder")["system_prompt_tail"]
    assert "`HELM/Chosen`" in tail and "`Features/Reveal`" in tail and "`Templates/Parsons`" in tail
    assert "HELM/Other" not in tail, "a collection's question that matched nothing stays off the shelf"


def test_the_desk_quotes_whole_units_of_an_example_and_never_widens_a_sheet(monkeypatch):
    from agents.docs_reader import QUOTED, QUOTED_EXAMPLES

    def reader(message):
        if "THE PART (Lib/Chosen)" in message:
            # Two quotes from the same node: one passage once widened.
            return "QUOTE:\np2: expand(p1);\n\nQUOTE:\nTEST: CasEqual\n\nQUOTE:\nSANS: ans1"
        return "QUOTE:\nShows content on a match of an input's value." if "Shows content" in message else "NOTHING"
    docs = Docs(finder=[f"PAGES:\n{REVEAL}\nLib/Chosen"], reader=reader)
    found = _desk(monkeypatch, docs).for_job("Build the whole question.")
    assert found == (f"{QUOTED}\n=== {REVEAL} ===\nShows content on a match of an input's value.\n\n"
                     f"{QUOTED_EXAMPLES}\n=== Lib/Chosen ===\nQUESTIONVARIABLES:\np1: (x+a)^2;\np2: expand(p1);\n\n"
                     "=== Lib/Chosen ===\nPRT prt1:\nNODE 1:\nSANS: ans1\nTANS: p2\nTEST: CasEqual"), \
        "the sheet's line as quoted, the example's units whole, the node once"


def test_the_view_is_applied_to_each_example_before_it_is_cut(monkeypatch):
    docs = Docs(finder=["PAGES:\nLib/Chosen"],
                reader=lambda m: "QUOTE:\nSTEP 1, THE VARIABLES" if "STEP 1" in m else "NOTHING")
    desk = _desk(monkeypatch, docs, examples_view=lambda fields: "STEP 1, THE VARIABLES\n" + fields)
    assert "STEP 1, THE VARIABLES" in desk.for_job("Build the whole question.")
    part = docs.asked("docs_reader")[0]
    assert "THE PART (Lib/Chosen):\nSTEP 1, THE VARIABLES\nQUESTIONTEXT:" in part


def test_a_desk_without_examples_is_the_documentation_alone():
    from agents.docs_reader import QUOTED, ReferenceDesk
    docs = Docs(finder=[f"PAGES:\n{REVEAL}"], reader=_reveal_only)
    found = ReferenceDesk("show the box", docs, docs, sheets=SHEETS).for_job("Build the whole question.")
    assert found == f"{QUOTED}\n=== {REVEAL} ===\n" + QUOTE.split("\n", 1)[1], "a sheet's quote as the reader made it"
    assert "SOLVED EXAMPLES" not in docs.calls[0]["system_prompt_tail"]


# --- WHOLE, pieces or NOTHING, and "a part" as a piece (2026-11-26) ----------------------------------------

# A question of two parts: prt1 reads ans1, prt2 reads both boxes (ans2 against ans1), and each test case
# gives both boxes a value. ans10 is there so a part of ans1 can't catch it by its name.
TWO_PARTS = r"""QUESTIONTEXT:
<p>Let \(f(x)={@f@}\).</p>
<p>Find \(f'(x)\): [[input:ans1]] [[validation:ans1]]</p>
<p>Find \(f'(2)\): [[input:ans2]] [[validation:ans2]]</p>
<p>A note for later: [[input:ans10]]</p>

QUESTIONVARIABLES:
f: x^3;
ta1: diff(f,x);
ta2: subst(x=2,ta1);

INPUT ans1:
TYPE: algebraic
TANS: ta1

INPUT ans2:
TYPE: numerical
TANS: ta2

INPUT ans10:
TYPE: string
TANS: "x"

PRT prt1:
NODE 0:
SANS: ans1
TANS: ta1
TEST: AlgEquiv

PRT prt2:
FEEDBACKVARIABLES:
own: subst(x=2,ans1);
NODE 0:
SANS: ans2
TANS: ta2
TEST: NumAbsolute
NODE 1:
SANS: ans2
TANS: own
TEST: NumAbsolute

PRT prt3:
NODE 0:
SANS: ans10
TANS: "x"
TEST: String

QTEST 1:
DESCRIPTION: all right
INPUT ans1: ta1
INPUT ans2: ta2
INPUT ans10: "x"
EXPECT prt1: NODE0-T
EXPECT prt2: NODE0-T
EXPECT prt3: NODE0-T

QTEST 2:
INPUT ans1: 3*x
EXPECT prt1: NODE0-F
"""


def test_a_part_is_everything_the_question_does_with_one_answer_box():
    """
    Michele, 2026-11-26: "a part" as a piece size. The units widened from quotes are scattered; a part is the
    box's text, its INPUT, the PRTs that read it and its test lines, in the fields view's own format.
    """
    from agents.docs_reader import question_boxes, question_part
    assert question_boxes(TWO_PARTS) == ["ans1", "ans2", "ans10"]
    assert question_boxes(SHEETS[REVEAL]) == [], "a page of the documentation has no boxes"
    # The text is one paragraph: its line holding no box stays, the other boxes' lines go.
    assert question_part(TWO_PARTS, "ans2") == (
        "QUESTIONTEXT:\n<p>Let \\(f(x)={@f@}\\).</p>\n<p>Find \\(f'(2)\\): [[input:ans2]] [[validation:ans2]]</p>\n\n"
        "INPUT ans2:\nTYPE: numerical\nTANS: ta2\n\n"
        "PRT prt2:\nFEEDBACKVARIABLES:\nown: subst(x=2,ans1);\nNODE 0:\nSANS: ans2\nTANS: ta2\nTEST: NumAbsolute\n"
        "NODE 1:\nSANS: ans2\nTANS: own\nTEST: NumAbsolute\n\n"
        "QTEST 1:\nDESCRIPTION: all right\nINPUT ans2: ta2\nEXPECT prt2: NODE0-T"), \
        "a test that gives the box no value (QTEST 2) is left out"
    part1 = question_part(TWO_PARTS, "ans1")
    assert "PRT prt1:" in part1 and "PRT prt2:" in part1, "prt2's feedback variables read ans1 too"
    assert "prt3" not in part1 and "ans10" not in part1, "ans1 never catches ans10"
    assert part1.endswith("QTEST 1:\nDESCRIPTION: all right\nINPUT ans1: ta1\nEXPECT prt1: NODE0-T\n"
                          "EXPECT prt2: NODE0-T\n\nQTEST 2:\nINPUT ans1: 3*x\nEXPECT prt1: NODE0-F")
    assert question_part(TWO_PARTS, "ans3") == "", "no such box"


def test_a_part_keeps_its_paragraph_without_the_lines_of_the_other_boxes():
    """STACK's "Identifying quadratics" (open bank, Introductory Mathematics week 1) puts its boxes in one <ol>."""
    from agents.docs_reader import question_part
    fields = ("QUESTIONTEXT:\n<p>Are these quadratic?</p>\n<ol>\n<li>\\(x^2=1\\) [[input:ans1]] [[validation:ans1]]</li>\n"
              "<li>\\(x=1\\) [[input:ans2]] [[validation:ans2]]</li>\n</ol>\n\n"
              "INPUT ans1:\nTYPE: boolean\nTANS: true\n\nINPUT ans2:\nTYPE: boolean\nTANS: false\n")
    assert question_part(fields, "ans2") == (
        "QUESTIONTEXT:\n<p>Are these quadratic?</p>\n<ol>\n<li>\\(x=1\\) [[input:ans2]] [[validation:ans2]]</li>\n</ol>"
        "\n\nINPUT ans2:\nTYPE: boolean\nTANS: false")
    # In a CASText block, the block is the box's text.
    reveal = question_part(FIELDS + "\nINPUT ans3:\nTYPE: algebraic\nTANS: r\n", "ans3")
    assert reveal == ('QUESTIONTEXT:\n[[reveal input="ans2" value="true"]]\n<p>Write the root: [[input:ans3]]</p>\n'
                      "[[/reveal]]\n\nINPUT ans3:\nTYPE: algebraic\nTANS: r")


def test_the_reader_s_whole_answer_reads_with_why_and_what_differs():
    """Michele, 2026-11-26: the docs reader decides whole / pieces / nothing, saying why and how a match differs."""
    from agents.docs_reader import Offer, parse_reply
    offer = Offer(whole=True, boxes=["ans1", "ans2"])
    reply = parse_reply("**WHOLE**\nWHY: it differentiates a cubic and evaluates it\n"
                        "DIFFERS: uses x^3; the plan asks\na random cubic\n\nQUOTE:\nTEST: AlgEquiv", TWO_PARTS, offer)
    assert reply.whole.reason == "it differentiates a cubic and evaluates it"
    assert reply.whole.differences == "uses x^3; the plan asks a random cubic", "a wrapped line is one"
    assert reply.quotes == [] and reply.boxes == [], "a whole choice has no pieces"
    assert parse_reply("WHOLE:\nWHY: same question\nDIFFERS: nothing", TWO_PARTS, offer).whole.differences == "nothing"
    with pytest.raises(DocsReplyError, match="`DIFFERS: ...`"):
        parse_reply("WHOLE\nWHY: same question", TWO_PARTS, offer)
    with pytest.raises(DocsReplyError, match="`WHY: ...`"):
        parse_reply("WHOLE\nDIFFERS: nothing", TWO_PARTS, offer)
    with pytest.raises(DocsReplyError, match="only for a part the message says is the whole question"):
        parse_reply("WHOLE\nWHY: same\nDIFFERS: nothing", TWO_PARTS, Offer(boxes=["ans1"]))
    # Parts by their box, written as its tag too; a quote alongside.
    reply = parse_reply("PART: ans2\n- PART: [[input:ans1]]\n\nQUOTE:\nf: x^3;", TWO_PARTS, offer)
    assert reply.boxes == ["ans2", "ans1"] and reply.quotes == ["f: x^3;"]
    assert parse_reply("PART: ans7\nPART: ans1", TWO_PARTS, offer).boxes == ["ans1"], "a wrong box beside a right one"
    with pytest.raises(DocsReplyError, match="no answer box `ans7`: name one of ans1, ans2"):
        parse_reply("PART: ans7", TWO_PARTS, offer)
    with pytest.raises(DocsReplyError, match="only for a question whose parts the message lists"):
        parse_reply("PART: ans1", TWO_PARTS)
    assert parse_reply("PART: ans1\nQUOTE:\nf: x^3;", TWO_PARTS).quotes == ["f: x^3;"], \
        "a PART: line where none is offered is dropped when the quotes read"
    # What a reader may give is named in the correction; for a cheat-sheet, as before.
    with pytest.raises(DocsReplyError, match="under `QUOTE:`, `PART:` and an answer box, `WHOLE`, or only"):
        parse_reply("It is a good match.", TWO_PARTS, offer)
    with pytest.raises(DocsReplyError, match=r"^Reply with the lines under `QUOTE:`, or only `NOTHING`\.$"):
        parse_reply("It is a good match.", TWO_PARTS)


def test_a_corpus_that_can_t_be_taken_whole_refuses_whole_and_asks_again():
    """A cheat-sheet is never taken whole: the reader isn't offered it, and a WHOLE reply is re-asked free."""
    replies = iter(["WHOLE\nWHY: it is all about reveal\nDIFFERS: nothing", QUOTE])
    docs = Docs(finder=[f"PAGES:\n{REVEAL}"], reader=lambda message: next(replies))
    found = consult("THE QUESTION: reveal?", docs, docs, sheets=SHEETS)
    first, second = docs.asked("docs_reader")
    assert first.endswith(SHEETS[REVEAL].split("---\n", 2)[2].strip()), "a page's message as before: no offer"
    assert "`WHOLE` is only for a part the message says is the whole question" in second
    assert found.wholes == [] and found.quotes == 1


def test_an_example_read_in_two_parts_is_never_offered_whole(monkeypatch):
    """A reader who saw half a question can't tell whether it fits as a whole; it may still name a part."""
    from agents.docs_reader import examples_corpus, offer_for
    corpus = examples_corpus({"Lib/Two": _example("Lib/Two", TWO_PARTS)}, wholes=True)
    assert offer_for(corpus, "Lib/Two", 1).whole and offer_for(corpus, "Lib/Two", 1).boxes == ["ans1", "ans2", "ans10"]
    monkeypatch.setattr("agents.docs_reader.PART_CHARS", 400)
    assert len(corpus.parts("Lib/Two")) > 1
    docs = Docs(finder=["PAGES:\nLib/Two"], reader=lambda m: "NOTHING")
    consult("THE QUESTION: derivative?", docs, docs, corpus=corpus)
    asked = docs.asked("docs_reader")
    assert all("THIS IS THE WHOLE QUESTION" not in message for message in asked)
    assert all("THE QUESTION'S PARTS, one per answer box" in message and "ans1, ans2, ans10" in message
               for message in asked)


def test_with_whole_examples_off_a_reader_reads_exactly_what_it_read_before(monkeypatch):
    """
    2026-11-26: the whole_examples tool is off in both pipelines until the Planner and the Author act on a
    whole choice, and off must mean the reader's message and prompt are as they were before it (the
    examples reader's measure, 20 of 20, was made on them). A WHOLE reply is then a reply that doesn't read.
    """
    from agents.definitions import agent_prompt
    from agents.docs_reader import examples_corpus, offer_for
    corpus = examples_corpus({"Lib/Two": _example("Lib/Two", TWO_PARTS)})
    assert offer_for(corpus, "Lib/Two", 1).whole is False and not offer_for(corpus, "Lib/Two", 1).boxes
    replies = iter(["WHOLE\nWHY: fits\nDIFFERS: nothing", "NOTHING"])
    docs = Docs(finder=["PAGES:\nLib/Two"], reader=lambda m: next(replies))
    found = consult("THE QUESTION: derivative?", docs, docs, corpus=corpus)
    first = docs.asked("docs_reader")[0]
    label, part = corpus.parts("Lib/Two")[0]
    assert first == f"THE REQUEST:\nTHE QUESTION: derivative?\n\nTHE PART ({label}):\n{part}", "the message before the open bank"
    assert found.wholes == [], "WHOLE not offered: not taken"
    assert "WHOLE" not in agent_prompt("docs_reader") and "PART:" not in agent_prompt("docs_reader")


def test_a_part_named_comes_back_whole_and_a_quote_it_holds_goes():
    from agents.docs_reader import examples_corpus, question_part
    corpus = examples_corpus({"Lib/Two": _example("Lib/Two", TWO_PARTS)}, wholes=True)
    docs = Docs(finder=["PAGES:\nLib/Two"], reader=lambda m: "PART: ans2\n\nQUOTE:\nTEST: NumAbsolute\n\nQUOTE:\nf: x^3;")
    found = consult("THE QUESTION: how is f'(2) marked?", docs, docs, corpus=corpus)
    assert found.blocks == [("Lib/Two (part: ans2)", question_part(TWO_PARTS, "ans2")),
                            ("Lib/Two", "QUESTIONVARIABLES:\nf: x^3;\nta1: diff(f,x);\nta2: subst(x=2,ta1);")], \
        "the node quoted is in the part; the variables are not, and come as their unit"


def test_the_desk_shows_a_whole_choice_first_with_its_key_source_reason_and_differences(monkeypatch):
    from dataclasses import replace
    from agents.authoring_loop import new_reference
    from agents.docs_reader import PROPOSED_WHOLE, QUOTED, ReferenceDesk, WholeChoice
    FakeIndex.asked = []
    monkeypatch.setattr("agents.docs_reader.ExampleIndex", FakeIndex)
    chosen = replace(_example("Lib/Chosen", TWO_PARTS), source="Topics/Calculus/derivative.xml", licence="CC BY-SA 4.0")
    examples = {"Lib/Chosen": chosen, "Lib/Other": _example("Lib/Other")}

    def reader(message):
        if "THE PART (Lib/Chosen)" in message:
            assert "THIS IS THE WHOLE QUESTION. If the request could start from it as it is, reply only:" in message
            return "WHOLE\nWHY: a derivative, then its value at a point\nDIFFERS: x^3; the plan asks x^4"
        return _reveal_only(message)
    docs = Docs(finder=[f"PAGES:\n{REVEAL}\nLib/Chosen"], reader=reader)
    desk = ReferenceDesk("differentiate x^4, then at 2", docs, docs, sheets=SHEETS, examples=examples,
                         whole_examples=True)
    text = desk.for_job("Build the whole question.")
    assert text == (f"{PROPOSED_WHOLE}\n=== Lib/Chosen (whole) ===\nSOURCE: Topics/Calculus/derivative.xml, CC BY-SA 4.0\n"
                    "WHY: a derivative, then its value at a point\nDIFFERS: x^3; the plan asks x^4\n\n"
                    f"{TWO_PARTS.strip()}\n\n{QUOTED}\n=== {REVEAL} ===\n" + QUOTE.split("\n", 1)[1])
    assert desk.wholes == [WholeChoice("Lib/Chosen", "a derivative, then its value at a point",
                                       "x^3; the plan asks x^4", TWO_PARTS, "Topics/Calculus/derivative.xml, CC BY-SA 4.0")]
    # A retry's reference keeps a whole choice: it has no sheet header, and would go with the sheets given.
    whole_only = desk.shelved([], desk.wholes)
    assert new_reference(whole_only, "") == whole_only
    # With no whole choice, the desk's text is what it always was.
    blocks = [(REVEAL, "Shows content.")]
    assert desk.shelved(blocks) == desk.shelved(blocks, []) == f"{QUOTED}\n=== {REVEAL} ===\nShows content."
