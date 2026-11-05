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
    examples = {"Doc-Examples/Reveal": Example("Doc-Examples/Reveal", "Reveal", "STACK's documentation example",
                                               tags_of(fields), "How many roots?", fields)}
    line = '[[reveal input="ans1" value="2"]]<p>[[input:ans2]] [[validation:ans2]]</p>[[/reveal]]'

    docs = Docs(finder=[f"PAGES:\n{REVEAL}\nDoc-Examples/Reveal.md"] * 3,
                reader=lambda m: f"QUOTE:\n{line}" if line in m else _reveal_only(m))
    desk = ReferenceDesk("show the second box by the choice", docs, docs, sheets=SHEETS, examples=examples)
    found = desk.for_job("Build the whole question.")
    assert found == (f"{QUOTED}\n=== {REVEAL} ===\n" + QUOTE.split("\n", 1)[1] +
                     f"\n\n{QUOTED_EXAMPLES}\n=== Doc-Examples/Reveal ===\n{line}"), "each shelf under its heading"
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
    assert desk.pages == [REVEAL, "Doc-Examples/Reveal"]
    assert ReferenceDesk("p", docs, docs, sheets=SHEETS, docs=False).answer("q") == \
        "(nothing in STACK's documentation or its examples on this)", "a desk with no shelf open has nothing"
