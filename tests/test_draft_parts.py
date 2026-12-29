"""The question's parts as they are written (agents/draft_parts.py), for the work panel beside the page."""

from agents import draft_parts, progress_log
from agents.event_stream import EventStream

ANSWER = """QUESTIONTEXT: <p>What is {@a@}?</p>
[[input:ans1]]

QUESTIONVARIABLES:
a: rand(5);

INPUT ans1:
TYPE: algebraic

PRT prt1:
NODE 1:
SANS: ans"""


def test_a_part_is_done_when_the_next_begins():
    parts = draft_parts.parts_of(ANSWER)
    assert [p["label"] for p in parts] == ["QUESTIONTEXT", "QUESTIONVARIABLES", "INPUT ans1", "PRT prt1"]
    assert [p["done"] for p in parts] == [True, True, True, False]
    assert parts[1]["text"] == "a: rand(5);"
    assert all(p["done"] for p in draft_parts.parts_of(ANSWER, whole=True))


def test_a_small_change_is_not_a_question_being_written():
    assert draft_parts.parts_of("QUESTIONVARIABLES:\na: 3;") == []
    assert draft_parts.parts_of("I will change the text.") == []


def test_an_answer_typed_in_a_question_test_is_not_an_answer_box():
    parts = draft_parts.parts_of(ANSWER + ": x\n\nQTEST 1:\nDESCRIPTION: right\nINPUT ans1: a+1\nEXPECT prt1: NODE0-T\n", whole=True)
    assert [p["label"] for p in parts][-2:] == ["PRT prt1", "QTEST 1"] and "INPUT ans1: a+1" in parts[-1]["text"]


def test_what_was_agreed_to_deviate_from_is_not_a_part():
    assert "DEVIATIONS" not in [p["label"] for p in draft_parts.parts_of(ANSWER + "\nDEVIATIONS: none")]


def test_a_draft_streams_and_goes_when_the_call_is_over():
    stream = EventStream()
    stream.set_live_draft(draft_parts.parts_of(ANSWER))
    assert stream.live_draft()[0]["label"] == "QUESTIONTEXT"
    stream.set_live_draft([])
    assert stream.live_draft() == []


def test_a_whole_version_is_kept_in_the_record(monkeypatch):
    seen = []
    monkeypatch.setattr(progress_log, "emit", lambda agent, event, message, **d: seen.append((agent, event, d["parts"])))
    draft_parts.written(ANSWER)
    draft_parts.written("no question here")
    [(agent, event, parts)] = seen
    assert (agent, event, len(parts)) == ("author", "draft_parts", 4)
