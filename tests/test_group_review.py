"""
agents/group_review.py, the sequence review of an analysis (2026-12-01): the code's facts about a group in order,
the brief the reviewers read, their replies read back into question paths, and the app making the calls. No model
and no engine: the reviewer is a stand-in.
"""

import json
import os
import re

import pytest

from agents import bank_analysis as a
from agents import group_review as s
from agents.author_fields import FIELDS_FORMAT_EXAMPLE
from agents.question_fields_bridge import apply_fields_to_xml

XML = apply_fields_to_xml("", FIELDS_FORMAT_EXAMPLE, "Worked example")
# The same question but for numbers: a near-duplicate of XML.
TWIN = XML.replace("rand(10)+1", "rand(20)+1")
# Another question: other words, a numerical box, nothing drawn, no worked solution.
OTHER = (XML.replace("Differentiate", "Evaluate the derivative of")
         .replace("<type>algebraic</type>", "<type>numerical</type>")
         .replace("rand_with_prohib(-5, 5, [0])", "3").replace("rand(10)+1", "4")
         .replace("By the power rule, the derivative of", ""))
OTHER = re.sub(r"<generalfeedback.*?</generalfeedback>", "", OTHER, flags=re.S)


def _bank(root, questions):
    """A native bank: {path: xml}."""
    for relative, xml in questions.items():
        leaf = relative.rsplit("/", 1)[-1]
        folder = root / "questions" / relative
        folder.mkdir(parents=True)
        (folder / f"{leaf}.xml").write_text(xml, encoding="utf-8")
    return str(root)


@pytest.fixture
def home(tmp_path):
    return str(tmp_path / "runs")


def _run(tmp_path, home, questions):
    """A run over a tmp bank: (run name, its folder, the run's question paths by their leaf name)."""
    bank = _bank(tmp_path / "bank", questions)
    run = re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)
    folder, info = a._load(run, home)
    return run, folder, {q["path"].rsplit("/", 1)[-1]: q["path"] for q in info["questions"]}


def _groups(folder, groups):
    with open(os.path.join(folder, "groups.json"), "w", encoding="utf-8") as f:
        json.dump(groups, f)


def _group(gid, paths, title="Derivatives", goal="differentiate polynomials"):
    return {"id": gid, "title": title, "goal": goal, "paths": paths, "source": "organizer"}


# --- the code's facts ---------------------------------------------------------------------------------------------

def test_the_facts_give_each_position_its_boxes_draw_parts_and_solution():
    said = s.group_properties([("U1/q1", XML), ("U1/q2", OTHER)])
    first, second = said.splitlines()[:2]
    assert first.startswith("1. q1: boxes algebraic; randomised; 1 part, 1 marking node;")
    assert "a worked solution" in first and "no worked solution" not in first
    assert second.startswith("2. q2: boxes numerical; not randomised;") and "no worked solution" in second
    assert "parts: 1, 1 (the same throughout)" in said and "randomised: 1 of 2" in said


def test_the_facts_name_the_maxima_used_but_not_the_draws():
    xml = XML.replace("fx: a*x^2+b*x;", "fx: expand((x+a)*(x+b));")
    said = s.group_properties([("q1", xml)])
    assert "uses expand;" in said and "rand" not in said.split("uses", 1)[1].split(";")[0]


def test_a_maxima_comment_is_not_a_function():
    xml = XML.replace("ta1: 2*a*x+b;", "ta1: 2*a*x+b; /* the answer (by the power rule) */")
    assert "uses no Maxima function" in s.group_properties([("q1", xml)])


def test_near_duplicates_and_a_run_of_the_same_boxes_are_pointed_out():
    said = s.group_properties([("q1", XML), ("q2", TWIN), ("q3", XML.replace("Differentiate", "Find d/dx of"))])
    assert "near-duplicates (the same but for numbers): 1 = 2" in said
    assert "positions 1-3: 3 in a row with the same boxes (algebraic)" in said


def test_an_unreadable_question_is_said_and_keeps_its_position():
    said = s.group_properties([("q1", XML), ("q2", "not xml at all"), ("q3", "")])
    lines = said.splitlines()
    assert lines[1] == "2. q2: couldn't be read" and lines[2] == "3. q3: couldn't be read"
    assert "couldn't be read: 2 of 3" in said


# --- the brief ----------------------------------------------------------------------------------------------------

def test_the_brief_writes_one_block_a_group_and_leaves_out_a_group_of_one(tmp_path, home):
    run, folder, p = _run(tmp_path, home, {"U1/q1": XML, "U1/q2": OTHER, "U1/q3": TWIN})
    _groups(folder, [_group("G1", [p["q1"], p["q2"], p["q3"]]), _group("G1.2", [p["q2"]])])
    said = s.group_brief(run, home=home)
    out = os.path.join(folder, "group_review")
    assert said.startswith("1 groups in 1 batches") and "reply_01.md" in said
    batch = open(os.path.join(out, "batch_01.md"), encoding="utf-8").read()
    assert "=== G1\n" in batch and "=== G1.2" not in batch
    assert "GOAL: differentiate polynomials" in batch and "near-duplicates (the same but for numbers): 1 = 3" in batch
    assert [m for m in re.findall(r"^--- (\d)\. ", batch, re.M)] == ["1", "2", "3"]
    assert open(os.path.join(out, "instructions.md"), encoding="utf-8").read() == a.agent_words("group_reviewer")
    assert json.load(open(os.path.join(out, "keys.json"), encoding="utf-8")) == {"G1": [p["q1"], p["q2"], p["q3"]]}


def test_the_brief_splits_groups_across_readers_and_never_splits_a_group(tmp_path, home):
    run, folder, p = _run(tmp_path, home, {"U1/q1": XML, "U1/q2": OTHER})
    _groups(folder, [_group(f"G{n}", [p["q1"], p["q2"]]) for n in range(1, 4)])
    assert "3 groups in 3 batches" in s.group_brief(run, home=home)   # 3 groups, up to 10 readers: one each
    assert "3 groups in 2 batches" in s.group_brief(run, home=home, size=2)
    out = os.path.join(folder, "group_review")
    assert sorted(n for n in os.listdir(out) if n.startswith("batch_")) == ["batch_01.md", "batch_02.md"]


def test_a_group_too_long_for_one_batch_gets_a_batch_of_its_own(tmp_path, home, monkeypatch):
    run, folder, p = _run(tmp_path, home, {"U1/q1": XML, "U1/q2": OTHER})
    _groups(folder, [_group(f"G{n}", [p["q1"], p["q2"]]) for n in range(1, 4)])
    monkeypatch.setattr(s, "BATCH_CHARACTERS", 100)
    assert "3 groups in 3 batches" in s.group_brief(run, home=home, size=10)


def test_a_path_not_in_the_run_keeps_its_position(tmp_path, home):
    run, folder, p = _run(tmp_path, home, {"U1/q1": XML, "U1/q2": OTHER})
    _groups(folder, [_group("G1", [p["q1"], "U1/gone", p["q2"]])])
    s.group_brief(run, home=home)
    out = os.path.join(folder, "group_review")
    batch = open(os.path.join(out, "batch_01.md"), encoding="utf-8").read()
    assert "2. gone: couldn't be read" in batch and "--- 2. U1/gone\n(couldn't be read)" in batch
    open(os.path.join(out, "reply_01.md"), "w", encoding="utf-8").write(
        "=== G1\nISSUE | order | 3 | x | y\nOK | z")
    s.group_apply(run, home=home)
    saved = json.load(open(os.path.join(folder, "group_review.json"), encoding="utf-8"))
    assert saved["G1"]["issues"][0]["paths"] == [p["q2"]]


def test_a_regrouping_leaves_nothing_of_the_last_round(tmp_path, home):
    run, folder, p = _run(tmp_path, home, {"U1/q1": XML, "U1/q2": OTHER, "U1/q3": TWIN})
    out = os.path.join(folder, "group_review")
    _groups(folder, [_group("G1", [p["q1"], p["q2"]])])
    s.group_brief(run, home=home)
    open(os.path.join(out, "reply_01.md"), "w", encoding="utf-8").write("=== G1\nISSUE | order | 1,2 | x | y\nOK | z")
    s.group_apply(run, home=home)
    _groups(folder, [_group("G1", [p["q3"], p["q1"]])])   # G1 now holds other questions
    s.group_brief(run, home=home)
    assert not os.path.exists(os.path.join(folder, "group_review.json"))
    open(os.path.join(out, "reply_01.md"), "w", encoding="utf-8").write("=== G1\nnothing to say")
    s.group_apply(run, home=home)
    assert json.load(open(os.path.join(folder, "group_review.json"), encoding="utf-8")) == {}
    assert "G1: G1 has neither" in open(os.path.join(out, "retry.md"), encoding="utf-8").read()
    _groups(folder, [])
    s.group_brief(run, home=home)   # no groups left: the last round's keys go too
    with pytest.raises(a.AnalyzeError):
        s.group_apply(run, home=home)


def test_a_new_brief_removes_the_last_rounds_replies(tmp_path, home):
    run, folder, p = _run(tmp_path, home, {"U1/q1": XML, "U1/q2": OTHER})
    _groups(folder, [_group("G1", [p["q1"], p["q2"]])])
    s.group_brief(run, home=home)
    reply = os.path.join(folder, "group_review", "reply_01.md")
    open(reply, "w", encoding="utf-8").write("=== G1\nOK | fine")
    s.group_brief(run, home=home)
    assert not os.path.exists(reply)


def test_no_groups_saved_is_said_in_a_sentence(tmp_path, home):
    run, folder, p = _run(tmp_path, home, {"U1/q1": XML})
    assert "No groups" in s.group_brief(run, home=home)
    _groups(folder, [_group("G1", [p["q1"]])])
    assert "No groups" in s.group_brief(run, home=home)


# --- reading a reply ----------------------------------------------------------------------------------------------

GOOD = """Some words before the first block are ignored.
=== G1
ISSUE | order | 3,4 | q4 is easier than q3 and needs nothing q3 teaches | swap 3 and 4
ISSUE | Notation | 2, 5 | the gradient is f' in 2 and df/dx in 5 | use one notation | everywhere
ISSUE | goal |  | nothing asks to choose a method | add one at the end
OK | builds from one-step to two-step equations
=== G2
OK | fine
"""


def test_a_good_reply_reads_every_group():
    found = s.read_group_reply(GOOD, {"G1", "G2"})
    assert found["G1"]["ok"] == "builds from one-step to two-step equations"
    order, notation, goal = found["G1"]["issues"]
    assert order == {"kind": "order", "positions": [3, 4], "what": "q4 is easier than q3 and needs nothing q3 teaches",
                     "change": "swap 3 and 4"}
    assert notation["kind"] == "notation" and notation["positions"] == [2, 5]
    assert notation["change"] == "use one notation | everywhere"   # an extra "|" stays in the change
    assert goal["positions"] == []                                 # an issue about the whole group
    assert found["G2"] == {"issues": [], "ok": "fine"}


@pytest.mark.parametrize("reply, why", [
    ("=== G9\nOK | fine", "isn't one of the groups"),
    ("=== G1\nISSUE | style | 1 | ugly | redo", "isn't a kind"),
    ("=== G1\nISSUE | order | three | wrong | swap", "aren't numbers"),
    ("=== G1\nISSUE | order | 1 | wrong", "an ISSUE line is"),
    ("=== G1\nthe sequence looks fine", "neither an ISSUE nor an OK"),
    ("OK | fine", "no `=== <group id>` line"),
])
def test_a_reply_that_doesnt_read_says_what_to_fix(reply, why):
    with pytest.raises(ValueError, match=re.escape(why)):
        s.read_group_reply(reply, {"G1"})


# --- applying the replies -----------------------------------------------------------------------------------------

def test_apply_turns_positions_into_paths_and_lists_the_groups_to_ask_again(tmp_path, home):
    run, folder, p = _run(tmp_path, home, {"U1/q1": XML, "U1/q2": OTHER, "U1/q3": TWIN})
    _groups(folder, [_group("G1", [p["q1"], p["q2"], p["q3"]]), _group("G2", [p["q3"], p["q1"]]),
                     _group("G3", [p["q2"], p["q3"]]), _group("G4", [p["q1"], p["q2"]])])
    s.group_brief(run, home=home, size=10)
    out = os.path.join(folder, "group_review")
    with open(os.path.join(out, "reply_01.md"), "w", encoding="utf-8") as f:
        f.write("=== G1\nISSUE | repetition | 1,3 | 3 repeats 1 | drop 3\nOK | rises well\n"
                "=== G2\nISSUE | order | 5 | wrong | swap\nOK | x\n"     # position 5 of a group of 2
                "=== G3\nISSUE | mood | 1 | x | y\n")                    # G4: no block at all
    said = s.group_apply(run, home=home)
    saved = json.load(open(os.path.join(folder, "group_review.json"), encoding="utf-8"))
    assert saved == {"G1": {"issues": [{"kind": "repetition", "positions": [1, 3], "paths": [p["q1"], p["q3"]],
                                        "what": "3 repeats 1", "change": "drop 3"}], "ok": "rises well"}}
    retry = open(os.path.join(out, "retry.md"), encoding="utf-8").read()
    assert "G2: position 5 is outside the group (its questions are 1 to 2)" in retry
    assert "G3: in G3, `mood` isn't a kind" in retry and "G4: no reply answered this group" in retry
    assert "1 of 4 groups read; 1 issues: repetition 1." in said and "3 groups to ask again" in said


def test_apply_before_any_brief_says_what_to_do_first(tmp_path, home):
    run, _, _ = _run(tmp_path, home, {"U1/q1": XML})
    with pytest.raises(a.AnalyzeError, match="group_brief"):
        s.group_apply(run, home=home)


# --- the app making the calls -------------------------------------------------------------------------------------

def test_in_app_asks_each_batch_and_asks_once_more_for_a_group_that_didnt_read(tmp_path, home):
    run, folder, p = _run(tmp_path, home, {"U1/q1": XML, "U1/q2": OTHER})
    _groups(folder, [_group("G1", [p["q1"], p["q2"]]), _group("G2", [p["q2"], p["q1"]])])
    calls = []

    def ask(agent, instructions, message):
        calls.append((agent, message))
        assert agent == "group_reviewer" and instructions == a.agent_words("group_reviewer")
        if "DIDN'T READ" in message:
            assert "=== G2" in message and "=== G1" not in message
            return "=== G2\nOK | now in order"
        gid = re.search(r"^=== (\S+)", message, re.M).group(1)
        return "=== G1\nISSUE | variety | 1,2 | the same box twice | make 2 numerical\nOK | short" if gid == "G1" \
            else "=== G2\nall good"
    said = s.group_in_app(run, ask=ask, at_once=2, home=home)
    assert len(calls) == 3 and "2 of 2 groups read" in said and "variety 1" in said
    saved = json.load(open(os.path.join(folder, "group_review.json"), encoding="utf-8"))
    assert saved["G1"]["issues"][0]["paths"] == [p["q1"], p["q2"]] and saved["G2"]["ok"] == "now in order"
    assert open(os.path.join(folder, "group_review", "retry.md"), encoding="utf-8").read() == ""


def test_the_group_reviewer_s_calls_use_the_person_s_session_not_the_default(tmp_path, home):
    # Regression (tester D, 2026-12-04): the calls ran in bare pool threads, saw the default session and
    # billed its default model (Sonnet) while the person had chosen Haiku for every assistant.
    from agents.session import current_session, new_session, use_session
    run, folder, p = _run(tmp_path, home, {"U1/q1": XML, "U1/q2": OTHER})
    _groups(folder, [_group("G1", [p["q1"], p["q2"]]), _group("G2", [p["q2"], p["q1"]])])
    seen = []

    def ask(agent, instructions, message):
        seen.append(current_session().session_id)
        gid = re.search(r"^=== (\S+)", message, re.M).group(1)
        return f"=== {gid}\nOK | fine"
    with use_session(new_session(session_id="the-person", write_log_file=False)):
        s.group_in_app(run, ask=ask, at_once=2, home=home)
    assert seen and set(seen) == {"the-person"}


def test_a_reply_file_sits_beside_its_batch_even_in_a_folder_named_batch_(tmp_path):
    # Regression: replacing "batch_" in the whole path wrote the reply into a folder that doesn't exist.
    batch = os.path.join(str(tmp_path), "each_batch_x", "sequence", "batch_01.md")
    assert s._reply_of(batch) == os.path.join(str(tmp_path), "each_batch_x", "sequence", "reply_01.md")


def test_in_app_with_no_groups_calls_nobody(tmp_path, home):
    run, _, _ = _run(tmp_path, home, {"U1/q1": XML})
    said = s.group_in_app(run, ask=lambda *args: pytest.fail("no call expected"), home=home)
    assert "No groups" in said


def test_a_parent_read_whole_in_its_subgroups_is_not_read_again(tmp_path):
    import json
    from agents.group_review import _groups
    groups = [{"id": "G1", "paths": ["a", "b", "c", "d"]}, {"id": "G1.1", "paths": ["a", "b"]},
              {"id": "G1.2", "paths": ["c", "d"]}, {"id": "G2", "paths": ["e", "f", "g"]},
              {"id": "G2.1", "paths": ["e", "f"]}]
    (tmp_path / "groups.json").write_text(json.dumps(groups), encoding="utf-8")
    assert [g["id"] for g in _groups(str(tmp_path))] == ["G1.1", "G1.2", "G2", "G2.1"], "G2 has g outside its subgroups"



def test_each_group_says_its_kind_to_the_reviewer():
    from agents.group_review import _block
    block = _block({"id": "G2", "title": "Left over", "goal": "", "kind": "set", "paths": []}, {}, {})
    assert "KIND: set" in block
    assert "KIND: sequence" in _block({"id": "G1", "title": "T", "goal": "", "paths": []}, {}, {}), "a sequence when unsaid"
