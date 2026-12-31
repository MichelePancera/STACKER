"""
agents/bank_analysis.py, the `analyze` skill's code (2026-11-30): choosing the questions, the check a few at a time
with its progress lines, the whole set's view, the model's reading with its answers graded, the report, and the
guided fix on copies. No engine and no model: the check and the engine are stand-ins.
"""

import json
import os
import re
import subprocess
from types import SimpleNamespace

import pytest

from agents import bank_analysis as a
from agents import mcp_server
from agents.author_fields import FIELDS_FORMAT_EXAMPLE
from agents.question_fields_bridge import apply_fields_to_xml

XML = apply_fields_to_xml("", FIELDS_FORMAT_EXAMPLE, "Worked example")


def _bank(root, questions):
    """A native bank: {path: xml}."""
    for relative, xml in questions.items():
        leaf = relative.rsplit("/", 1)[-1]
        folder = root / "questions" / relative
        folder.mkdir(parents=True)
        (folder / f"{leaf}.xml").write_text(xml, encoding="utf-8")
    return str(root)


def _engine(levels):
    """check_with_engine as a stand-in: the question's level comes from a word in its file."""
    def check(xml, client, bank_root, say=None):
        for word, (passed, problems, warnings) in levels.items():
            if word in xml:
                break
        else:
            passed, problems, warnings = True, [], []
        result = SimpleNamespace(passed=passed, messages=["Render failed: An Error occured"], connection_error="")
        return SimpleNamespace(check_result=result, warnings=list(warnings),
                               observation=SimpleNamespace(problems=list(problems)))
    return check


LEVELS = {
    "BROKEN": (False, [], []),
    "GRADING": (True, ["The model answers don't get full marks; variant 1: prt1 0 (prt1-1-F). Fix it."], []),
    "LETTER": (True, ["ans1 accepts a letter in its cells and marks it (prt1 0 (prt1-1-F))"], []),
    "CLUMSY": (True, [], ["Variant 1, question text: Let the engine write the term: {@a*x@} prints x"]),
}


@pytest.fixture
def home(tmp_path):
    return str(tmp_path / "runs")


# --- choosing ------------------------------------------------------------------------------------------------

def test_a_path_is_read_as_a_native_bank_a_gitsync_bank_or_loose_files(tmp_path):
    (tmp_path / "n" / "questions").mkdir(parents=True)
    (tmp_path / "g" / "top").mkdir(parents=True)
    (tmp_path / "l").mkdir()
    assert a.resolve_source(path=str(tmp_path / "n"))["layout"] == "native"
    assert a.resolve_source(path=str(tmp_path / "g"))["layout"] == "gitsync"
    assert a.resolve_source(path=str(tmp_path / "l"))["layout"] == "loose"
    with pytest.raises(a.AnalyzeError):
        a.resolve_source(path=str(tmp_path / "nowhere"))
    with pytest.raises(a.AnalyzeError, match="Say which questions"):
        a.resolve_source()


def test_a_moodle_export_is_split_one_file_a_question_and_other_types_are_left_out(tmp_path):
    export = tmp_path / "unit3.xml"
    export.write_text('<quiz><question type="category"><category><text>$course$/U3</text></category></question>'
                      '<question type="stack"><name><text>First one</text></name></question>'
                      '<question type="multichoice"><name><text>MC</text></name></question>'
                      '<question type="stack"><name><text>Second: one?</text></name></question></quiz>',
                      encoding="utf-8")
    found = a.loose_questions(str(export), str(tmp_path / "run"))
    assert [q[0] for q in found] == ["unit3/001-First-one", "unit3/002-Second-one"]
    assert "<name><text>Second: one?</text></name>" in open(found[1][1], encoding="utf-8").read()


def test_a_community_bank_is_found_by_its_short_name(tmp_path, monkeypatch):
    copy = tmp_path / "STACKER-bank-calculus-76e791db"
    copy.mkdir()
    monkeypatch.setattr("agents.community_banks.bank_dirs", lambda: [str(copy)])
    monkeypatch.setattr("agents.question_banks.list_known_banks", lambda: [])
    monkeypatch.setattr("agents.question_banks.resolve_bank", lambda name: (_ for _ in ()).throw(ValueError(name)))
    found = a.resolve_source(bank="Calculus")
    assert found["name"] == "calculus" and found["layout"] == "gitsync" and found["dir"] == str(copy)
    with pytest.raises(a.AnalyzeError, match="Known: open bank, calculus"):
        a.resolve_source(bank="topology")


def test_only_takes_a_glob_or_the_start_of_a_path_in_either_case():
    assert a._matches("Unit 3/Eigen/q1", ["unit 3"]) and a._matches("Unit 3/Eigen/q1", ["*eigen*"])
    assert not a._matches("Unit 30/q", ["Unit 3"]), "a folder's name, not any path starting with the same letters"


def test_start_keeps_the_chosen_questions_and_says_where_they_are(tmp_path, home):
    bank = _bank(tmp_path / "b", {"U1/a": XML, "U1/b": XML, "U2/c": XML})
    said = a.start(path=bank, only=["U1"], home=home)
    run = re.search(r"Run `([^`]+)`", said).group(1)
    assert "2 STACK questions" in said and "U1 (2)" in said
    with pytest.raises(a.AnalyzeError, match="No STACK question"):
        a.start(path=bank, only=["U9"], home=home)
    assert "0 checked" in a.where_it_stands(run, home)


# --- the check, a few at a time ---------------------------------------------------------------------------------

def test_each_call_checks_a_few_and_names_each_new_kind_once(tmp_path, home, monkeypatch):
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", _engine(LEVELS))
    bank = _bank(tmp_path / "b", {"a": XML + "<!--GRADING-->", "b": XML + "<!--GRADING-->", "c": XML + "<!--LETTER-->",
                                  "d": XML + "<!--CLUMSY-->", "e": XML})
    run = re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)
    first = a.check_next(run, client=None, count=2, workers=1, home=home)
    assert first.startswith("2/5 checked. Real problems: 2")
    assert first.count("new: the model answer doesn't get full marks") == 1
    assert "left" in first
    rest = a.check_next(run, client=None, count=10, workers=1, home=home)
    assert "the model answer doesn't get full marks" not in rest, "a kind already said isn't said again"
    assert "house rule only 1" in rest and "warnings only 1" in rest and "Real problems: 2" in rest
    assert rest.rstrip().endswith("then the model's reading if the person wants it.")
    assert a.check_next(run, client=None, home=home).startswith("Done: all 5 checked.")


def test_each_kind_shows_its_own_message_not_the_question_s_first(tmp_path, home, monkeypatch):
    """The trial on the calculus bank (2026-11-30): a sign printed clumsily showed the untested route's message."""
    both = (True, [], ["These routes give marks, but no test case reaches them: prt8",
                       "Variant 1, question text: Let the engine write the term: {@a*x@} prints x"])
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", _engine({"BOTH": both}))
    bank = _bank(tmp_path / "b", {"a": XML + "<!--BOTH-->"})
    run = re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)
    a.check_next(run, client=None, home=home)
    shown = {f["kind"]: f["detail"] for f in a.findings(run, home, write=False)}
    assert shown["a sign or coefficient printed clumsily"].startswith("Variant 1, question text")
    assert shown["a route giving marks that no test reaches"].startswith("These routes")


def test_kinds_are_read_from_the_engine_s_own_words():
    assert a.kind_of("Input ans1: its syntax hint `[x1,y1]` is itself a correct answer (prt1 gives it full marks)") \
        == "the syntax hint is itself a right answer"
    assert a.kind_of("Seed 1: 1 test case(s) failed — ") == "its own test cases fail"
    assert a.kind_of("something nobody has seen") == "something nobody has seen"
    # Regression (2026-12-31): a finding's title was "Other: Two numbers ... write the product in one i", cut in a word.
    assert a.kind_of("Two numbers next to each other read as one: write the product in one injection, {@k*b*y@}, or put \\cdot "
                     "between them.") == "two numbers side by side, read as one"
    assert a.kind_of("The drawing has no axes: students can't read the point off it.") == "The drawing has no axes"
    long = a.kind_of("a word " * 40)
    assert long.endswith("word…") or long.endswith("a…")
    assert len(long) <= 90
    record = {"failed": ["Seed 1: 1 test case(s) failed — ", "  Test case 1, PRT 'prt1': got score 0"], "warnings": []}
    assert a.kinds_of(record) == ["its own test cases fail"], "an indented detail line belongs to the line above"


# --- the whole set ----------------------------------------------------------------------------------------------

def test_the_whole_set_shows_twins_no_draw_no_solution_and_silent_trees(tmp_path, home):
    plain = re.sub(r"<generalfeedback.*?</generalfeedback>", "<generalfeedback format=\"html\"><text></text>"
                   "</generalfeedback>", XML, flags=re.S)
    no_draw = re.sub(r"rand\w*\([^)]*\)", "3", XML)
    bank = _bank(tmp_path / "b", {"a": XML, "b": XML.replace("2*a", "3*a"), "c": plain, "d": no_draw})
    run = re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)
    view = a.bank_view(run, home)
    assert "near-duplicates" in view and "never randomised" in view and "`d`" in view
    assert "no worked solution" in view and "`c`" in view
    assert "answer boxes: algebraic" in view


# --- the model's reading ----------------------------------------------------------------------------------------

REPLY = """=== A0001
QUALITY | 3 | marks a right form wrong
PROBLEMS | the expanded form is refused
TRY | ans1=b+2*a*x | right | the same, written out
TRY | ans1=wrongish | wrong | forgot the chain rule
TEACHING | "Correct" | name the mistake | feedback names the mistake
UNDERSTANDING | no | ask what the slope means at x=0
"""


def test_a_reply_is_read_as_data_and_a_wrong_one_is_refused_with_why():
    reading = a.read_reply(REPLY)
    assert reading["quality"] == 3 and reading["problems"] == ["the expanded form is refused"]
    assert reading["tries"][1] == {"answers": [("ans1", "wrongish")], "expected": "wrong", "why": "forgot the chain rule"}
    assert reading["understanding"] == {"verdict": "no", "text": "ask what the slope means at x=0"}
    with pytest.raises(ValueError, match="QUALITY"):
        a.read_reply("PROBLEMS | none\nUNDERSTANDING | yes | x")
    with pytest.raises(ValueError, match="UNDERSTANDING"):
        a.read_reply("QUALITY | 5 | fine\nPROBLEMS | none")
    with pytest.raises(ValueError, match="TRY"):
        a.read_reply("QUALITY | 5 | ok\nTRY | ans1=x | maybe | ?\nUNDERSTANDING | yes | x")


class _Engine:
    """Grades by the value typed: the model answer and b+2*a*x get full marks unless `refuses_expanded`."""

    def __init__(self, refuses_expanded=True, model_fails=False):
        self.refuses_expanded = refuses_expanded
        self.model_fails = model_fails

    def test(self, xml):
        results = {}
        for seed in ("1", "2"):
            outcomes = {}
            for case in re.findall(r"<qtest>.*?</qtest>", xml, re.S):
                number = re.search(r"<testcase>(\d+)</testcase>", case).group(1)
                value = re.search(r"<value>(.*?)</value>", case, re.S).group(1)
                value = re.sub(r"^CT:\{#(.*)#\}$", r"\1", value)  # what the student would have typed
                right = ("ta1" in value and not self.model_fails) or ("b+2*a*x" in value and not self.refuses_expanded)
                outcomes[number] = {
                    "inputs": {"ans1": {"inputentered": value, "inputstatus": "Score", "errors": ""}},
                    "outcomes": {"prt_ans1": {"score": 1.0 if right else 0.0, "penalty": 0,
                                              "answernote": "prt_ans1-1-T" if right else "prt_ans1-1-F"}}}
            results[seed] = {"outcomes": outcomes}
        return {"results": results}, None


def test_the_model_s_answers_are_graded_before_they_are_believed():
    tries = a.read_reply(REPLY)["tries"]
    graded = a.try_answers(XML, tries, _Engine())
    assert graded[0]["finding"] == "a right answer is marked wrong"
    assert "short of full marks on 2 of 2 variants" in graded[0]["outcome"]
    assert a.try_answers(XML, tries, _Engine(refuses_expanded=False))[0]["finding"] == "", "a claim the engine refutes"


def test_a_try_says_nothing_where_the_model_answers_fall_short_too():
    graded = a.try_answers(XML, a.read_reply(REPLY)["tries"], _Engine(model_fails=True))
    assert all(t["finding"] == "" and "the model answers themselves fall short" in t["outcome"] for t in graded)


def test_no_feedback_is_read_along_the_route_on_the_nodes_that_look_at_the_box():
    wrong = [{"answers": [("ans1", "wrongish")], "expected": "wrong", "why": "a slip"}]
    assert a.try_answers(XML, wrong, _Engine())[0]["finding"] == "", "node 0's false branch says something"
    silent = re.sub(r"<falsefeedback format=\"html\">\s*<text>.*?</text>", "<falsefeedback format=\"html\"><text></text>",
                    XML, flags=re.S)
    assert silent != XML
    assert a.try_answers(silent, wrong, _Engine())[0]["finding"] == "a wrong answer gets no feedback"


def _run_with_review(tmp_path, home, monkeypatch, engine_levels=None):
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", _engine(engine_levels or LEVELS))
    bank = _bank(tmp_path / "b", {"U1/q": XML, "U1/r": XML + "<!--LETTER-->"})
    run = re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)
    a.check_next(run, client=None, home=home)
    said = a.review_batches(run, size=1, home=home)
    assert "2 questions in 2 batches" in said
    folder = a._run_dir(run, home)
    assert "UNDERSTANDING" in open(f"{folder}/review/instructions.md", encoding="utf-8").read()
    (tmp_path / "runs" / run / "review" / "reply_01.md").write_text(REPLY, encoding="utf-8")
    (tmp_path / "runs" / run / "review" / "reply_02.md").write_text("=== A0002\nQUALITY | 9 | ?", encoding="utf-8")
    return run, bank


def test_the_report_counts_only_real_problems_and_lists_the_rest_apart(tmp_path, home, monkeypatch):
    run, _ = _run_with_review(tmp_path, home, monkeypatch)
    applied = a.review_apply(run, _Engine(), by="Claude Sonnet", home=home)
    assert "1 questions' answers graded" in applied and "1 replies to ask again" in applied
    assert "checked: a right answer is marked wrong: 1" in applied
    report = a.summary(run, home)
    assert "None fails STACK's checks" in report.splitlines()[2] and "1 may mark an answer wrongly" in report.splitlines()[2]
    assert report.startswith("## b: 2 questions analysed")
    assert "1 break only our house rule" in report
    assert "### Fix first" not in report, "no question here fails a check or has a grading problem"
    tried = report.split("### Answers that may be marked wrongly")[1].split("\n\n")[0]
    assert "is yours to judge" in tried, "graded on STACK, but the reviewer's 'right' is its claim"
    assert "1. **A right answer is marked wrong**: 1 question" in tried
    assert "`q`: ans1 = `b+2*a*x` (the reviewer: right, the same, written out): less than full marks on 2 of 2" in tried
    assert "- **Feedback names the mistake**: 1 question" in report.split("### Teaching")[1]
    assert "### Does it check understanding?\nYes 0 · partly 0 · no 1 (of 1 read)." in report
    assert report.rstrip().endswith("one finding at a time?"), "the report ends saying what comes next"


# --- the guided fix ---------------------------------------------------------------------------------------------

def test_a_fix_is_made_on_a_copy_rechecked_decided_and_written_only_when_asked(tmp_path, home, monkeypatch):
    run, bank = _run_with_review(tmp_path, home, monkeypatch)
    a.review_apply(run, _Engine(), home=home)
    a.summary(run, home)
    original = open(f"{bank}/questions/U1/r/r.xml", encoding="utf-8").read()
    copy = a.working_copy(run, "U1/r", home=home)
    with open(copy, "w", encoding="utf-8") as f:
        f.write(original.replace("<!--LETTER-->", ""))
    said = a.recheck(run, "U1/r", None, home)
    assert "was our house rules only" in said and "now clean" in said and "gone: a matrix cell takes a letter" in said
    letter = next(f for f in a.findings(run, home, write=False) if "letter" in f["kind"])
    assert "fixed for 1" in a.decide(run, letter["id"], "U1/r", "fixed", home=home)
    with pytest.raises(a.AnalyzeError):
        a.decide(run, letter["id"], "U1/r", "maybe", home=home)
    assert open(f"{bank}/questions/U1/r/r.xml", encoding="utf-8").read() == original, "nothing written before finish"
    assert "now clean" in a.finish(run, "list", home=home)
    written = a.finish(run, "copy", home=home)
    assert "NOT committed" in written
    assert "<!--LETTER-->" not in open(f"{bank}/questions/U1/r/r.xml", encoding="utf-8").read()


def test_a_copy_worse_than_the_original_is_said_and_held_back(tmp_path, home, monkeypatch):
    run, bank = _run_with_review(tmp_path, home, monkeypatch)
    copy = a.working_copy(run, "U1/q", home=home)
    with open(copy, "a", encoding="utf-8") as f:
        f.write("<!--BROKEN-->")
    assert "WORSE than the original" in a.recheck(run, "U1/q", None, home)
    assert "Held back" in a.finish(run, "copy", home=home)
    assert "BROKEN" not in open(f"{bank}/questions/U1/q/q.xml", encoding="utf-8").read()
    a.working_copy(run, "U1/q", reset=True, home=home)
    assert "BROKEN" not in open(copy, encoding="utf-8").read(), "reset undoes every change"


def test_not_for_this_course_is_remembered_for_the_bank(tmp_path, home, monkeypatch):
    run, bank = _run_with_review(tmp_path, home, monkeypatch)
    a.review_apply(run, _Engine(), home=home)
    a.summary(run, home)
    teaching = next(f for f in a.findings(run, home, write=False) if f["kind"].startswith("teaching: "))
    a.decide(run, teaching["id"], "*", "not_for_this_course", home=home)
    again = re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)
    a.check_next(again, client=None, home=home)
    a.review_batches(again, size=5, home=home)
    (tmp_path / "runs" / again / "review" / "reply_01.md").write_text(REPLY, encoding="utf-8")
    a.review_apply(again, _Engine(), home=home)
    assert "Feedback names the mistake" not in a.summary(again, home)


# --- the MCP tool -----------------------------------------------------------------------------------------------

def test_the_tool_is_listed_and_says_its_refusals_in_words(home, monkeypatch):
    monkeypatch.setenv(a.HOME_ENV, home)
    assert "analyze" in {t["name"] for t in mcp_server.TOOLS}
    content, failed = mcp_server.call_tool("analyze", {"action": "summary", "run": "nope"}, lambda: None)
    assert failed and "no analysis called 'nope'" in content[0]["text"]
    content, failed = mcp_server.call_tool("analyze", {"action": "dance"}, lambda: None)
    assert failed and "action is one of" in content[0]["text"]
    assert mcp_server.call_tool("analyze", {"action": "runs"}, lambda: None)[0][0]["text"] == "No analysis yet."


def test_a_configured_bank_is_read_from_its_main_branch_and_fixes_go_out_as_a_file(tmp_path, home, monkeypatch):
    """The app reads a bank's origin/main (agents/question_bank.py), so analyze reads the same, and writing over the
    clone's working tree would reach nothing: `copy` is refused there, `export` gives one file."""
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", _engine(LEVELS))
    monkeypatch.setattr("agents.question_banks.resolve_bank",
                        lambda name: SimpleNamespace(name="Algebra", path=str(tmp_path / "clone"), layout="native"))
    monkeypatch.setattr("agents.question_bank.list_question_files", lambda *a, **k: [])
    monkeypatch.setattr("agents.question_bank.read_all_question_files", lambda root, layout="native": {
        "U1/q/q.xml": XML + "<!--LETTER-->", "U1/mc/mc.xml": '<quiz><question type="multichoice"></question></quiz>'})
    said = a.start(bank="Algebra", home=home)
    run = re.search(r"Run `([^`]+)`", said).group(1)
    assert "1 STACK questions from Algebra" in said
    a.check_next(run, client=None, home=home)
    copy = a.working_copy(run, "U1/q", home=home)
    with open(copy, encoding="utf-8") as f:
        fixed = f.read().replace("<!--LETTER-->", "")
    with open(copy, "w", encoding="utf-8") as f:
        f.write(fixed)
    a.recheck(run, "U1/q", None, home)
    with pytest.raises(a.AnalyzeError, match="only a branch and a pull request"):
        a.finish(run, "copy", home=home)
    with open(copy, "a", encoding="utf-8") as f:
        f.write(" ")
    assert "changed since its recheck" in a.finish(run, "list", home=home)
    assert "Held back" in a.finish(run, "export", home=home), "a copy changed after its recheck isn't sent"
    a.recheck(run, "U1/q", None, home)
    exported = a.finish(run, "export", home=home)
    assert "1 fixed questions, import-safe, in one file" in exported
    target = exported.rsplit(": ", 1)[1].strip()
    assert '<question type="stack">' in open(target, encoding="utf-8").read()


def test_the_answers_are_graded_a_few_replies_a_call(tmp_path, home, monkeypatch):
    run, _ = _run_with_review(tmp_path, home, monkeypatch)
    (tmp_path / "runs" / run / "review" / "reply_02.md").write_text(REPLY.replace("A0001", "A0002"), encoding="utf-8")
    assert "1 replies left" in a.review_apply(run, _Engine(), count=1, home=home)
    assert "; done." in a.review_apply(run, _Engine(), count=1, home=home)


# --- descriptions, written by the same reading (Michele, 2026-11-30) ---------------------------------------------

DESCRIPTION = """GOAL: Differentiate a quadratic.
DESCRIPTION: The student differentiates `fx` and types it in `ans1`.
STRUCTURE: One part.
RANDOMIZATION: `a` and `b` are drawn.
ANSWER TESTS: `prt_ans1` compares `ans1` with `ta1`.
FEEDBACK: A hint on the power rule; a worked solution.
IMPLEMENTATION NOTES: Nothing notable beyond the above.
KEYWORDS: derivative, power rule, calculus
"""


def test_a_description_is_its_eight_sections_in_order_with_only_the_question_s_names():
    from agents.question_description import description_in
    stop = r"^(QUALITY|PROBLEMS)\s*\|"
    text = description_in(DESCRIPTION + "QUALITY | 5 | ok\n", XML, stop)
    assert text.startswith("GOAL:") and text.endswith("calculus") and "QUALITY" not in text
    with pytest.raises(ValueError, match="missing: KEYWORDS"):
        description_in(DESCRIPTION.split("KEYWORDS")[0], XML, stop)
    with pytest.raises(ValueError, match="aren't in the question: ans9"):
        description_in(DESCRIPTION.replace("`ans1` with", "`ans9` with"), XML, stop)


def test_described_questions_are_counted_and_only_the_missing_ones_are_asked_for(tmp_path, home, monkeypatch):
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", _engine(LEVELS))
    bank = _bank(tmp_path / "b", {"U1/q": XML, "U1/r": XML})
    (tmp_path / "b" / "questions" / "U1" / "r" / "r_description.md").write_text("GOAL: old.", encoding="utf-8")
    said = a.start(path=bank, home=home)
    assert "1 have a description file, 1 don't" in said
    run = re.search(r"Run `([^`]+)`", said).group(1)
    assert "1 to describe" in a.review_batches(run, size=5, describe="missing", home=home)
    review = tmp_path / "runs" / run / "review"
    batch = (review / "batch_01.md").read_text(encoding="utf-8")
    assert batch.index("DESCRIBE: yes") < batch.index("(U1/q)") and batch.count("DESCRIBE: yes") == 1
    assert "IMPLEMENTATION NOTES:" in (review / "instructions.md").read_text(encoding="utf-8")
    with pytest.raises(a.AnalyzeError):
        a.review_batches(run, describe="some", home=home)


def test_the_description_is_written_in_the_run_then_beside_its_question_only_on_copy(tmp_path, home, monkeypatch):
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", _engine(LEVELS))
    bank = _bank(tmp_path / "b", {"U1/q": XML, "U1/r": XML})
    (tmp_path / "b" / "questions" / "U1" / "r" / "r_description.md").write_text("GOAL: old.", encoding="utf-8")
    run = re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)
    a.check_next(run, client=None, home=home)
    a.review_batches(run, size=5, describe="missing", home=home)
    review = tmp_path / "runs" / run / "review"
    keys = json.loads((review / "keys.json").read_text(encoding="utf-8"))
    q_key = next(k for k, v in keys.items() if v == "U1/q")
    r_key = next(k for k, v in keys.items() if v == "U1/r")
    bare = REPLY.replace("=== A0001\n", "")
    (review / "reply_01.md").write_text(f"=== {q_key}\n{bare}\n=== {r_key}\n{bare}", encoding="utf-8")
    refused = a.review_apply(run, _Engine(), by="Claude Sonnet", home=home)
    assert "1 replies to ask again" in refused and "its description" in (review / "retry.md").read_text(encoding="utf-8")
    (review / "reply_01.md").write_text(f"=== {q_key}\n{DESCRIPTION}{bare}", encoding="utf-8")
    assert "descriptions written: 1" in a.review_apply(run, _Engine(), by="Claude Sonnet", home=home)
    written = tmp_path / "runs" / run / "descriptions" / "questions" / "U1" / "q" / "q_description.md"
    assert written.read_text(encoding="utf-8").startswith("GOAL: Differentiate")
    assert "### Descriptions\n1 written, waiting in" in a.summary(run, home)
    beside = tmp_path / "b" / "questions" / "U1" / "q" / "q_description.md"
    assert not beside.exists(), "nothing reaches the bank before finish"
    assert "Descriptions written beside their questions, NOT committed: 1" in a.finish(run, "copy", home=home)
    assert beside.read_text(encoding="utf-8").startswith("GOAL: Differentiate")
    assert (tmp_path / "b" / "questions" / "U1" / "r" / "r_description.md").read_text(encoding="utf-8") == "GOAL: old."


# --- the command: this repo's door with no plugin -----------------------------------------------------------------

def test_the_command_takes_the_tool_s_arguments_as_options(home, monkeypatch, capsys):
    monkeypatch.setenv(a.HOME_ENV, home)
    assert a.main(["runs"]) == 0 and "No analysis yet." in capsys.readouterr().out
    assert a.main(["summary", "--run", "nope"]) == 1 and "no analysis called 'nope'" in capsys.readouterr().out


def test_this_repo_s_skill_is_the_same_skill_as_the_plugin_s():
    import os
    def description(path):
        with open(os.path.join(a.PROJECT_ROOT, path), encoding="utf-8") as f:
            return re.search(r"^description: (.+)$", f.read(), re.M).group(1)
    door = os.path.join(".claude", "skills", "analyze", "SKILL.md")
    assert description(door) == description(os.path.join("definitions", "skills", "analyze", "SKILL.md"))
    with open(os.path.join(a.PROJECT_ROOT, door), encoding="utf-8") as f:
        assert "definitions/skills/analyze/SKILL.md" in f.read()


# --- speed (2026-12-01): the same findings, faster ------------------------------------------------------------------

def test_stack_s_own_check_runs_the_question_s_own_tests_not_the_answers_just_tried(tmp_path, monkeypatch):
    own = XML.replace("</question>", "<qtest><testcase>1</testcase><expected><name>prt1</name></expected></qtest>"
                                     "<qtest><testcase>2</testcase></qtest></question>")
    observed = a._QTEST_BLOCK.sub("", own).replace("</question>", "<qtest><testcase>9301</testcase><expected/></qtest>"
                                                                   "</question>")
    seen = []
    proxy = a._OwnTestsOnly(SimpleNamespace(check_question=seen.append, base_url="u"), own)
    proxy.check_question(observed)
    assert "<testcase>1</testcase>" in seen[0] and "9301" not in seen[0]
    assert "<testcase>2</testcase>" not in seen[0], "a test with no expectation can't run in STACK"
    assert proxy.base_url == "u", "every other call goes to the real client"
    path = tmp_path / "q.xml"
    path.write_text(own, encoding="utf-8")
    used = []
    monkeypatch.setattr("agents.authoring_loop.check_with_engine",
                        lambda xml, client, root, say=None: used.append(client) or _engine({})(xml, client, root))
    a.check_sorted("q", str(path), "", SimpleNamespace(check_question=None))
    assert isinstance(used[0], a._OwnTestsOnly)
    a.check_one("q", str(path), "", "client")
    assert used[1] == "client", "tools/check_open_bank.py keeps the build's check exactly"


def test_fewer_variants_keeps_the_first_seeds_or_draws_some_for_a_randomised_question():
    seeded = XML.replace("</question>", "".join(f"<deployedseed>{n}</deployedseed>" for n in (7, 8, 9)) + "</question>")
    assert re.findall(r"<deployedseed>(\d+)", a.cap_seeds(seeded, 2)) == ["7", "8"]
    assert re.findall(r"<deployedseed>(\d+)", a.cap_seeds(XML, 3)) == ["1", "2", "3"], "XML draws with rand"
    fixed = re.sub(r"<questionvariables>.*?</questionvariables>", "<questionvariables><text>a:2;</text>"
                   "</questionvariables>", XML, flags=re.S)
    assert a.cap_seeds(fixed, 3) == fixed


def test_many_at_once_only_on_this_computer_s_stack_api():
    assert 2 <= a.default_workers("http://localhost:3080") <= 16
    assert a.default_workers("https://stack.example.ac.uk/api") == 2, "never flood a shared server"


@pytest.mark.skipif(os.name != "nt", reason="console windows are Windows' own")
def test_the_background_check_opens_no_window_and_neither_do_its_commands(tmp_path, home, monkeypatch):
    # DETACHED_PROCESS cancels CREATE_NO_WINDOW: every git the worker ran would open a terminal (380 of them on
    # Michele's desktop from a test server started that way, 2026-12-28).
    run = re.search(r"Run `([^`]+)`", a.start(path=_bank(tmp_path / "b", {"a": XML}), home=home)).group(1)
    seen = {}
    monkeypatch.setattr(subprocess, "Popen", lambda command, **k: seen.update(k) or SimpleNamespace(pid=1))
    a._spawn_worker(run, home, 1)
    assert seen["creationflags"] & subprocess.CREATE_NO_WINDOW
    assert not seen["creationflags"] & subprocess.DETACHED_PROCESS


def test_the_check_runs_in_the_background_and_each_call_says_what_is_new(tmp_path, home, monkeypatch):
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", _engine(LEVELS))
    bank = _bank(tmp_path / "b", {"a": XML + "<!--GRADING-->", "b": XML + "<!--LETTER-->", "c": XML})
    run = re.search(r"Run `([^`]+)`", a.start(path=bank, max_seeds=4, home=home)).group(1)
    started = []

    def spawn(run_name, home_dir, workers, every):   # the worker, here in this process
        started.append(workers)
        a.work(run_name, None, workers, home_dir, first_look=0 if every else a.FIRST_LOOK)
        return 0
    said = a.check(run, wait=0, workers=3, home=home, spawn=spawn)
    assert started == [3]
    assert said.startswith("3/3 checked. Real problems: 1") and "new: the model answer doesn't get full marks" in said
    assert said.rstrip().endswith("then the model's reading if the person wants it.")
    again = a.check(run, wait=0, home=home, spawn=spawn)
    assert started == [3], "nothing left: no worker started" and "new:" not in again
    assert json.loads(open(f"{home}/{run}/run.json", encoding="utf-8").read())["max_seeds"] == 4
    assert a.stop(run, home) == "No check is running for this run."


def test_from_claude_code_too_two_variants_first_and_the_others_when_asked(tmp_path, home, monkeypatch):
    # The app tried two and offered the rest; the command still tried them all, 47 minutes on a shared server (2026-12-31).
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", _engine(LEVELS))
    seeds = "".join(f"<deployedseed>{n}</deployedseed>" for n in range(1, 9))
    bank = _bank(tmp_path / "b", {"many": XML.replace("</question>", seeds + "</question>"), "one": XML})
    run = re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)
    asked = []

    def spawn(run_name, home_dir, workers, every):
        asked.append(every)
        a.work(run_name, None, 1, home_dir, first_look=0 if every else a.FIRST_LOOK)
        return 0
    first = a.check(run, wait=0, workers=1, home=home, spawn=spawn)
    assert first.startswith("2/2 checked. ") and "2 of them have more random variants" in first and "`every`" in first
    last = a.check(run, wait=0, workers=1, home=home, spawn=spawn, every=True)
    assert last.startswith("2/2 checked on every variant.") and "more random variants" not in last
    a.check(run, wait=0, workers=1, home=home, spawn=spawn, every=True)
    assert asked == [False, True], "nothing left: no worker started"


def test_with_no_size_the_reading_is_split_so_up_to_ten_subagents_read_at_once(tmp_path, home):
    bank = _bank(tmp_path / "b", {f"q{n:02d}": XML for n in range(25)})
    run = re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)
    assert "25 questions in 9 batches of up to 3" in a.review_batches(run, home=home)
    small = re.search(r"Run `([^`]+)`", a.start(path=bank, limit=8, home=home)).group(1)
    assert "8 questions in 8 batches of up to 1" in a.review_batches(small, home=home)


# --- what the set is missing (2026-12-01) -------------------------------------------------------------------------

GAPS_REPLY = """GAP | the chain rule | a step the set skips | chain rule, composite functions; differentiate; an expression; first-year
GAP | reading a derivative's meaning | a skill only computed, never understood | derivative as rate of change; interpret; a choice; first-year
COVERED | Differentiating polynomials term by term.
"""


class _Index:
    """The plan library's index as a stand-in: one plan for the chain rule, and the set's own question."""

    def propose(self, words, k=3, exclude=None):
        plans = [SimpleNamespace(id="open:Calc/chain", title="Chain rule practice", kind="open", source="Calc/chain.xml",
                                 licence="CC BY-SA", topic="Calc", community=""),
                 SimpleNamespace(id="open:own", title="Worked example", kind="open", source="x.xml",
                                 licence="CC BY-SA", topic="Calc", community="")]
        found = [(p, 1.0) for p in plans if "chain" in words and not (exclude and exclude(p))]
        return found[:k]


def test_the_gaps_reader_gets_the_set_s_overview_and_the_outline(tmp_path, home):
    bank = _bank(tmp_path / "b", {"U1/q": XML})
    run = re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)
    outline = tmp_path / "outline.txt"
    outline.write_text("1. Derivatives. 2. The chain rule.", encoding="utf-8")
    said = a.gaps_brief(run, outline=str(outline), home=home)
    assert "reply_whole.md" in said and "`gaps_apply`" in said
    view = open(f"{home}/{run}/gaps/scope_whole.md", encoding="utf-8").read()
    assert "- U1/q: Worked example. Differentiate" in view and "[algebraic; randomised]" in view
    assert "THE COURSE'S OUTLINE (from the teacher):\n1. Derivatives. 2. The chain rule." in view
    assert "GAP |" in open(f"{home}/{run}/gaps/instructions.md", encoding="utf-8").read()


def test_each_gap_names_a_question_that_already_fills_it_never_one_of_the_set(tmp_path, home):
    bank = _bank(tmp_path / "b", {"U1/q": XML})
    run = re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)
    a.gaps_brief(run, home=home)
    with pytest.raises(a.AnalyzeError):
        a.gaps_apply(run, home=home, index=_Index())
    reply = tmp_path / "runs" / run / "gaps" / "reply.md"
    reply.write_text("GAP | something | why | only a topic", encoding="utf-8")
    assert "Ask again: whole: in `only a topic`" in a.gaps_apply(run, home=home, index=_Index())
    reply.write_text(GAPS_REPLY, encoding="utf-8")
    assert a.gaps_apply(run, home=home, index=_Index()) == "2 gaps suggested in 1 scope(s); for 1 a similar question already exists."
    report = a.summary(run, home) if a._results(a._run_dir(run, home)) else "\n".join(a._gap_lines(a._run_dir(run, home)))
    assert "Covered well: Differentiating polynomials" in report
    assert "1. **The chain rule**: a step the set skips. Similar: Chain rule practice (the open bank). (M1)" in report
    assert "2. **Reading a derivative's meaning**" in report and "Nothing similar: a new question. (M2)" in report
    assert "Worked example (" not in report, "the set's own question is never suggested back"
    requests = a.finish(run, "gaps", home=home)
    assert requests.startswith("1. the chain rule\nTopic: chain rule, composite functions\nStudent: differentiate")


# --- the report, written to be read (2026-12-01) -------------------------------------------------------------------

def test_the_report_shows_short_names_without_the_folders_every_question_shares():
    info = {"questions": [{"path": "HELM/Course_quiz_12/top/Default/12-1-a"},
                          {"path": "HELM/Course_quiz_12/top/Default/12-1-b"},
                          {"path": "HELM/Course_quiz_12/top/Other/12-1-a"}]}
    assert a.short_names(info) == {"HELM/Course_quiz_12/top/Default/12-1-a": "Default/12-1-a",
                                   "HELM/Course_quiz_12/top/Default/12-1-b": "Default/12-1-b",
                                   "HELM/Course_quiz_12/top/Other/12-1-a": "Other/12-1-a"}
    long = {"questions": [{"path": "A/" + "x" * 70 + "/q1"}, {"path": "B/y/q2"}]}
    assert a.short_names(long)["A/" + "x" * 70 + "/q1"] == "q1", "still long: its last part"


def test_stack_s_messages_become_one_plain_phrase():
    assert a.plain_words("Seed 1951675873: 1 test case(s) failed — Test case 1, PRT 'prt1': got score 0 (expected 1), "
                         "penalty 0.1 (expected 0), answer note 'x'") == "its test 1 expects prt1 to give 1; it gives 0"
    assert a.plain_words("The model answers don't get full marks; variant 1313167693: prt1 0 (prt1-1-F); variant 2: "
                         "prt1 0 (prt1-1-F). Fix the model answer or the grading.") == \
        "for the model answer, prt1 gives 0 (variant 1313167693 and maybe others)"
    assert a.plain_words("The model answers don't get full marks: the input refuses ans1 (Forbidden variable or "
                         "constant: aax.); variant 1: prt1 did not run.") == \
        "the box ans1 refuses the model answer (Forbidden variable or constant: aax)"
    assert a.plain_words("STACK reported an upgrade/validation error and did not run the test cases, so a pass cannot "
                         "be confirmed: One image has no alt tag.") == "STACK won't run its tests: One image has no alt tag."
    assert a.plain_words("These routes give marks, but no test case reaches them, so nobody has seen them give the right "
                         "marks: prt8: node 0 false → node 1 true Add a test case for each: ...") == \
        "no test reaches a route that gives marks (prt8: node 0 false → node 1 true)"
    assert len(a.plain_words("word " * 100)) <= 150


# --- the Analysis pipeline (2026-12-01): one of the set, its settings what the analysis runs with ----------------------

def test_the_analysis_pipeline_is_a_pipeline_like_any_other_with_the_analysis_in_front(monkeypatch):
    """Michele, 2026-12-01: "we want to be able to use it as any other pipeline"; and the agents at its end that
    edit and write the questions."""
    from agents import pipelines
    analysis = pipelines.get("analysis")
    assert analysis.kind == "analysis" and analysis.block == "author" and analysis.plan_block == "planner"
    front = {"bank_organizer", "group_reviewer", "analysis_reviewer", "gaps_reader"}
    assert front | {"orchestrator", "planner", "author"} <= set(analysis.agents)
    arrows = {(start, end) for start, end, _what in pipelines.arrows(analysis)}
    assert {("concierge", "bank_organizer"), ("bank_organizer", "group_reviewer"), ("group_reviewer", "analysis_reviewer"),
            ("group_reviewer", "gaps_reader"), ("concierge", "orchestrator"), ("orchestrator", "planner"),
            ("planner", "retriever"), ("retriever", "author")} <= arrows
    view = pipelines.view(analysis, "analysis")
    assert view["in_use"] and view["organize"]["title"] == "The bank organizer"
    assert "Variants checked of each question: all." in view["analyze"]["steps"]
    monkeypatch.setenv("PIPELINE", "analysis")
    assert pipelines.chosen().name == "analysis", "it can be the pipeline in use"
    with pytest.raises(pipelines.PipelineProblem, match="isn't an analysis pipeline"):
        pipelines.analysis_pipeline("standard")
    assert "analyze" not in pipelines.view(pipelines.get("standard"))


def test_an_analysis_pipeline_file_is_checked_like_any_other(tmp_path):
    from agents import pipelines
    path = tmp_path / "p.json"

    def read(data):
        path.write_text(json.dumps(data), encoding="utf-8")
        return pipelines._read("mine", str(path), ours=False)
    base = {"title": "Mine", "agents": ["concierge", "planner", "retriever", "author", "bank_organizer",
                                        "analysis_reviewer", "group_reviewer", "gaps_reader"],
            "build": {"block": "author"}, "analyze": {"block": "analysis"}}
    assert read(base).analysis_settings == {"questions_at_once": 0, "variants": 0, "readers_at_once": 10}
    with pytest.raises(pipelines.PipelineProblem, match="from 0 to 50"):
        read({**base, "analyze": {"block": "analysis", "variants": 80}})
    with pytest.raises(pipelines.PipelineProblem, match="needs 'gaps_reader'"):
        read({**base, "agents": [a for a in base["agents"] if a != "gaps_reader"]})
    with pytest.raises(pipelines.PipelineProblem, match="missing 'build'"):
        read({k: v for k, v in base.items() if k != "build"})


def test_the_analysis_runs_with_the_pipeline_s_settings(tmp_path, home, monkeypatch):
    from agents import pipelines
    real = pipelines.analysis_pipeline
    monkeypatch.setattr(pipelines, "analysis_pipeline", lambda name="analysis": SimpleNamespace(
        analysis_settings={"questions_at_once": 6, "variants": 3, "readers_at_once": 2}))
    assert a.default_workers("http://localhost:3080") == 6
    assert a.default_workers("https://stack.example.ac.uk") == 2, "never more than 2 on a shared server"
    bank = _bank(tmp_path / "b", {f"q{n}": XML for n in range(6)})
    run = re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)
    assert json.loads(open(f"{home}/{run}/run.json", encoding="utf-8").read())["max_seeds"] == 3
    assert "6 questions in 2 batches of up to 3" in a.review_batches(run, home=home)
    monkeypatch.setattr(pipelines, "analysis_pipeline", real)
    assert a.pipeline_settings() == {"questions_at_once": 0, "variants": 0, "readers_at_once": 10}


def test_the_app_s_own_calls_write_the_replies_and_apply_them(tmp_path, home, monkeypatch):
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", _engine(LEVELS))
    bank = _bank(tmp_path / "b", {"U1/q": XML})
    run = re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)
    a.check_next(run, client=None, home=home)
    asked = []

    def ask(agent, system, message):
        asked.append((agent, "UNDERSTANDING" in system or "GAP |" in system))
        return REPLY if agent == "analysis_reviewer" else GAPS_REPLY
    assert "1 questions' answers graded in all" in a.read_in_app(run, _Engine(), ask=ask, home=home)
    monkeypatch.setattr("agents.similar_questions.default_index", lambda: _Index())
    assert "2 gaps suggested" in a.gaps_in_app(run, ask=ask, home=home)
    asked = [each for each in asked if each[0] != "marking_judge"]   # a mark in dispute has its second opinion
    assert asked == [("analysis_reviewer", True), ("gaps_reader", True)], "each agent gets its own instructions"


def test_a_disputed_mark_is_told_only_when_a_second_reader_agrees(monkeypatch):
    tries = [dict(answers=[("ans1", "1/3")], expected="right", why="right: but not rounded", typed=["1/3"], outcome="short", finding="a right answer is marked wrong"),
             dict(answers=[("ans1", "x+1")], expected="wrong", why="w", typed=["x+1"], outcome="full marks", finding="a wrong answer gets full marks"),
             dict(answers=[("ans1", "0")], expected="wrong", why="w", typed=["0"], outcome="short", finding="a wrong answer gets no feedback")]
    asked = []

    def ask(agent, system, message):
        asked.append((agent, message))
        return "1 | fair | The text asks for two decimals.\n2 | unfair | x+1 is not a solution."
    kept = a.second_opinion(XML, tries, ask)
    assert [t["finding"] for t in kept] == ["", "a wrong answer gets full marks", "a wrong answer gets no feedback"]
    assert kept[0]["settled"] == "The text asks for two decimals." and kept[1]["why"] == "x+1 is not a solution."
    assert asked[0][0] == "marking_judge" and "3 |" not in asked[0][1], "only what is disputed is asked"
    a.second_opinion(XML, tries[2:], ask)
    assert len(asked) == 1, "nothing disputed, nothing asked"
    assert a.second_opinion(XML, tries, lambda *_: "I agree") == tries, "no verdict, no change"


def test_the_reader_s_calls_use_the_person_s_session_not_the_default(tmp_path, home, monkeypatch):
    # Regression (tester D, 2026-12-04): the reader's calls ran in bare pool threads, so they saw the default
    # session and billed its default model (Sonnet) while the person had chosen Haiku for every assistant.
    from agents.session import current_session, new_session, use_session
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", _engine(LEVELS))
    bank = _bank(tmp_path / "b", {"U1/q": XML})
    run = re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)
    a.check_next(run, client=None, home=home)
    seen = []

    def ask(agent, system, message):
        seen.append(current_session().session_id)
        return REPLY
    with use_session(new_session(session_id="the-person", write_log_file=False)):
        a.read_in_app(run, _Engine(), ask=ask, home=home)
    assert seen and set(seen) == {"the-person"}


# --- groups: gaps per group, sequences, the report by group (2026-12-01) ---------------------------------------------

def _grouped_run(tmp_path, home, monkeypatch):
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", _engine(LEVELS))
    bank = _bank(tmp_path / "b", {f"U1/q{n}": XML + ("<!--GRADING-->" if n == 2 else "") for n in range(1, 5)})
    run = re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)
    a.check_next(run, client=None, home=home)
    folder = a._run_dir(run, home)
    groups = [{"id": "G1", "title": "Derivatives", "goal": "Differentiate polynomials", "paths": ["U1/q1", "U1/q2", "U1/q3"]},
              {"id": "G1.1", "title": "Pairs", "goal": "Two in a row", "paths": ["U1/q3", "U1/q4"]}]
    with open(f"{folder}/groups.json", "w", encoding="utf-8") as f:
        json.dump(groups, f)
    return run, folder


def test_gaps_run_on_the_whole_and_on_each_group_big_enough(tmp_path, home, monkeypatch):
    run, folder = _grouped_run(tmp_path, home, monkeypatch)
    said = a.gaps_brief(run, home=home)
    assert "One subagent a scope (2)" in said, "the whole set and G1; G1.1 has too few questions"
    scope = open(f"{folder}/gaps/scope_G1.md", encoding="utf-8").read()
    assert scope.startswith("THE GROUP: G1 Derivatives") and "ITS GOAL: Differentiate polynomials" in scope
    assert scope.index("U1/q1") < scope.index("U1/q2") < scope.index("U1/q3") and "U1/q4" not in scope
    open(f"{folder}/gaps/reply_whole.md", "w", encoding="utf-8").write(GAPS_REPLY)
    open(f"{folder}/gaps/reply_G1.md", "w", encoding="utf-8").write(
        "GAP | the power rule's proof | a skill only computed | power rule; explain why; a choice; first-year\nCOVERED | drills\n")
    assert a.gaps_apply(run, home=home, index=_Index()).startswith("3 gaps suggested in 2 scope(s)")
    data = a._gaps(folder)
    assert [(g["id"], g["group"]) for g in data["gaps"]] == [("M1", ""), ("M2", ""), ("M3", "G1")]
    assert a.decide(run, "M3", "", "batch", home=home) == "M3: batch."
    assert a._jsonl(f"{folder}/decisions.jsonl")[-1] == {"finding": "M3", "kind": "missing: the power rule's proof",
                                                          "path": "", "choice": "batch", "note": ""}


def test_the_report_has_each_group_with_its_sequence_and_its_gaps(tmp_path, home, monkeypatch):
    run, folder = _grouped_run(tmp_path, home, monkeypatch)
    with open(f"{folder}/group_review.json", "w", encoding="utf-8") as f:
        json.dump({"G1": {"issues": [{"kind": "order", "positions": [2, 3], "paths": ["U1/q2", "U1/q3"],
                                      "what": "q3 is easier than q2", "change": "swap them"}], "ok": "one topic"}}, f)
    with open(f"{folder}/gaps.json", "w", encoding="utf-8") as f:
        json.dump({"gaps": [{"id": "M1", "group": "G1", "what": "a proof", "why": "never explained", "request": {},
                             "found": []}], "covered": {"G1": "drills"}, "searched": True}, f)
    report = a.summary(run, home)
    by_group = report.split("### By group")[1]
    assert "#### G1 Derivatives\n_Differentiate polynomials_ 3 questions, 1 to fix." in by_group
    assert "- Order (questions 2, 3): q3 is easier than q2. To do: swap them" in by_group
    assert "- Missing: **A proof**: never explained. Nothing similar: a new question. (M1)" in by_group
    assert "##### G1.1 Pairs" in by_group, "a subgroup one level deeper"
    reviewed = next(f for f in a.findings(run, home, write=False) if f["track"] == "group")
    assert reviewed["kind"] == "G1: order" and reviewed["paths"] == ["U1/q2", "U1/q3"]
    assert "batch" in a.CHOICES


def test_a_reply_sits_beside_its_batch_whatever_the_folder_is_called():
    """Found by the sequence review's builder (2026-12-01): a folder with "batch_" in its name sent replies nowhere."""
    import os
    assert a.reply_of(os.path.join("runs", "my_batch_folder", "review", "batch_03.md")) == \
        os.path.join("runs", "my_batch_folder", "review", "reply_03.md")



def test_the_reading_goes_group_by_group_each_question_once_with_its_group_s_goal(tmp_path, home, monkeypatch):
    run, folder = _grouped_run(tmp_path, home, monkeypatch)
    a.review_batches(run, size=10, home=home)
    batch = open(f"{folder}/review/batch_01.md", encoding="utf-8").read()
    assert batch.count("THE QUESTION (U1/q3)") == 1, "in G1 and G1.1, read once"
    assert "IN GROUP: G1 Derivatives: Differentiate polynomials\nTHE QUESTION (U1/q1)" in batch
    assert batch.index("(U1/q1)") < batch.index("(U1/q2)") < batch.index("(U1/q3)") < batch.index("(U1/q4)")


def test_a_gap_whose_request_holds_a_bar_is_still_read():
    # HELM (2026-12-01): `κ(x)=|x f′(x)/f(x)|` split the line at its bars and the whole scope's gaps were lost.
    from agents.bank_analysis import read_gaps
    gaps, _covered = read_gaps("GAP | Condition number formula | Skill only judged, never computed | Conditioning; "
                               "derive κ(x)=|x f′(x)/f(x)| and evaluate it at a point; a number; first-year\n")
    assert gaps[0]["what"] == "Condition number formula"
    assert gaps[0]["request"]["student"] == "derive κ(x)=|x f′(x)/f(x)| and evaluate it at a point"
    assert gaps[0]["request"]["level"] == "first-year"


def test_the_analysis_ends_with_a_report_page_that_says_what_the_chat_summary_says(tmp_path, home, monkeypatch):
    # Michele, 2026-12-01: "i want the end of the analysis pipeline to be a report".
    run, folder = _grouped_run(tmp_path, home, monkeypatch)
    with open(f"{folder}/group_review.json", "w", encoding="utf-8") as f:
        json.dump({"G1": {"issues": [{"kind": "order", "positions": [2, 3], "paths": ["U1/q2", "U1/q3"],
                                      "what": "q3 <harder> than q2", "change": "swap them"}], "ok": ""}}, f)
    said = a.report(run, home)
    assert said.startswith("The report: ") and "report.html" in said
    page = open(f"{folder}/report.html", encoding="utf-8").read()
    assert page.startswith("<!doctype html>") and "</html>" in page
    assert "<h3>G1 Derivatives</h3>" in page or "<h4>G1 Derivatives</h4>" in page
    assert "q3 &lt;harder&gt; than q2" in page, "the reviewers' text is escaped"
    assert "**" not in page and "Next:" not in page, "Markdown made into HTML; the chat's question left out"
    assert page.count("<ul>") + page.count("<ol>") == page.count("</ul>") + page.count("</ol>")
    assert "report" in a.ACTIONS


def test_a_report_page_keeps_underscores_in_code_and_nests_examples():
    page = a.report_page("## B: 2 questions analysed\n\n**1 need fixing**\n\n### Fix first\n"
                         "1. **Kind**: 1 question (F1)\n   - `Course_quiz_6_3`: wrong\n2. **Other**: 1 question (F2)\n"
                         "\n### Worth a look\n_Not counted._\n- **X**: e.g. `a_b`: fine (F3)", "B", "meta")
    assert "<code>Course_quiz_6_3</code>" in page and "<em>" not in page.split("Worth a look")[0]
    assert '<p class="headline"><strong>1 need fixing</strong></p>' in page
    assert "<ol><li><strong>Kind</strong>: 1 question (F1)<ul><li><code>Course_quiz_6_3</code>: wrong</li></ul>" \
           "</li><li><strong>Other</strong>" in page.replace("\n", "")
    assert '<p class="note">Not counted.</p>' in page


def test_a_try_written_with_its_result_is_graded_as_the_answer_before_the_sign():
    """The reviewer wrote "a+(n-1)*d=ta1" for "right"; typed whole it is an equation, and was reported as a fault (2026-12-04)."""
    assert a._without_result("a+(n-1)*d=ta1", "ta1") == "a+(n-1)*d"
    assert a._without_result("x=2", "x=ta1") == "x=2" and a._without_result("x<=2", "x<=3") == "x<=2"
    assert a._without_result("2*ta1", "ta1") == "2*ta1"


def test_a_finding_keeps_its_number_while_the_analysis_goes_on(tmp_path):
    """The person chooses F1 while worse findings still arrive: F1 must stay what they chose."""
    first = a._finding_ids(str(tmp_path), [{"track": "check", "kind": "a sign"}, {"track": "teaching", "kind": "units"}], True)
    later = a._finding_ids(str(tmp_path), [{"track": "check", "kind": "a wrong key"}, {"track": "teaching", "kind": "units"},
                                           {"track": "check", "kind": "a sign"}], True)
    assert first == {"check|a sign": "F1", "teaching|units": "F2"} and later == {**first, "check|a wrong key": "F3"}


def test_a_plain_number_right_by_chance_is_no_finding_and_a_mistake_right_on_a_few_variants_is_another_one():
    """Two of the first three findings on the page were `4`, wrong in general and right where the draw said 4 (2026-12-29)."""
    class Some(_Engine):
        def test(self, xml):
            reply, error = super().test(xml)
            for case in reply["results"]["1"]["outcomes"].values():   # variant 1: the answer happens to be right
                case["outcomes"]["prt_ans1"]["score"] = 1.0
            return reply, error
    drawn = XML.replace("<questionvariables>\n      <text>", "<questionvariables>\n      <text>k:rand(5);", 1)
    drawn = drawn if drawn != XML else re.sub(r"(<questionvariables>\s*<text>(?:<!\[CDATA\[)?)", r"\1k:rand(5);", XML, count=1)
    tries = [{"answers": [("ans1", value)], "expected": "wrong", "why": "a slip"} for value in ("4", "k")]
    number, mistake = a.try_answers(drawn, tries, Some())
    assert number["finding"] == ""
    assert mistake["finding"] == a.COINCIDES and (mistake["full"], mistake["variants"]) == (1, 2)


def test_a_mistake_that_comes_out_right_is_told_as_the_draws_doing():
    """"It is wrong, yet STACK awards full marks", of a variant where the mistake gives the right value: a false alarm (T32, 2026-12-30)."""
    from agents import analysis_report
    said = analysis_report._tried({"typed": "8-2", "coincides": True, "said": "wrong", "why": "subtracts", "full": 1, "variants": 6, "invalid": False})
    assert "The marking is fine" in said and "1 of 6 variants" in said and "it is wrong" not in said


def test_one_try_that_does_not_read_does_not_lose_the_reading():
    # Regression (2026-12-29): the small model wrote 13 of 40 readings with a TRY line of its own shape, and each was thrown away.
    end = "QUALITY | 4 | fine\nUNDERSTANDING | no | a drill\n"
    kept = a.read_reply("TRY | ans1=2*ta1; | wrong, no feedback | doubles it\nTRY | ans1=ta1=right; ans1=ta2=wrong | both | x\n" + end)["tries"]
    assert kept == [{"answers": [("ans1", "2*ta1")], "expected": "wrong", "why": "doubles it"}]
    for odd in ("TRY | ans1=ta1 | marked right, should be wrong | x\n", "TRY | ans1=ta1; ans1=2 | right | x\n"):
        with pytest.raises(ValueError, match="each box once"):
            a.read_reply(odd + end)


# --- the planted course (2026-12-29): twelve questions, six faults put in; what the report got wrong -----------------

RUNTIME = ("The model answers don't get full marks; variant 4: prt1 did not run. On 2 of 10 variants the engine reported: This question "
           "generated the following errors at runtime. Division by zero. The field \"Question variables\" generated the following error: "
           "Division by zero.. Fix the question's variables, which stop with that error.")


def test_a_question_that_stops_with_an_error_fails_stack_and_says_so(tmp_path, home, monkeypatch):
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", _engine({"STOPS": (True, [RUNTIME], [])}))
    bank = _bank(tmp_path / "b", {"a": XML + "<!--STOPS-->"})
    run = re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)
    a.check_next(run, client=None, home=home)
    report = a.summary(run, home)
    assert "1 fail STACK's checks, 0 grade wrongly" in report and "**The question stops with an error**" in report
    assert "STACK stops with an error on 2 of 10 variants: Division by zero" in report
    assert a.plain_words(RUNTIME.replace("On 2 of 10 variants the", "The").replace(
        "Division by zero. The field", 'Error(s) in question-variables: Expected ")", "]", received ";". (At about line 6 character 30.). The field')) \
        == "STACK stops with an error: its variables don't read near line 6: something is missing before `;`"


def test_a_reason_with_brackets_in_it_is_told_whole():
    assert a.plain_words("ans=ev((k1+k2)/2,simp) (the reviewer: right, v = (k1+k2)/2 solves it.): ans typed as 2: short of full marks on 6 of 6 "
                         "variants, ending at 1-0-F") == "ans = `2` (the reviewer: right, v = (k1+k2)/2 solves it): less than full marks on 6 of 6 variants"


def test_a_coefficient_typed_as_one_times_x_is_our_way_of_writing_not_the_question_s_fault():
    untidy = lambda typed: bool(a._UNTIDY.search(typed))  # noqa: E731
    assert untidy("7*x*y+1*x^2*y") and untidy("(-1)*x") and untidy("0*x+3") and untidy("x^1+2")
    assert not untidy("21*x") and not untidy("x^12") and not untidy("2.1*x") and not untidy("7*x*y-2*x^2*y")


def test_the_skill_s_second_opinion_settles_the_marks_disputed(tmp_path, home):
    bank = _bank(tmp_path / "b", {"q": XML, "r": XML})
    run = re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)
    folder = tmp_path / "runs" / run
    assert a.judge_brief(run, home) == "No disputed answers: nothing to judge."
    tried = {"answers": [["ans1", "x+x"]], "expected": "right", "why": "expanded", "outcome": "short of full marks on 6 of 6 variants",
             "finding": "a right answer is marked wrong"}
    for path in ("q", "r"):
        a._append(str(folder / "review.jsonl"), {"path": path, "tries": [tried, dict(tried, finding="")]})
    assert a.judge_brief(run, home).startswith("2 questions with disputed answers")
    assert "=== J2" in (folder / "judge" / "disputes.md").read_text(encoding="utf-8")
    with pytest.raises(a.AnalyzeError, match="No reply from the judge"):
        a.judge_apply(run, home)
    (folder / "judge" / "reply.md").write_text("=== J1\n1 | fair | It isn't collected.\n=== J2\n1 | unfair | x+x is right.\n", encoding="utf-8")
    assert a.judge_apply(run, home) == "2 disputed answers judged: 1 hold, 1 settled as marked fairly."
    first, second = a._jsonl(str(folder / "review.jsonl"))
    assert first["tries"][0]["finding"] == "" and first["tries"][0]["settled"] == "It isn't collected."
    assert second["tries"][0]["finding"] and second["tries"][0]["why"] == "x+x is right."


def test_a_refusal_from_another_part_is_a_sentence_at_the_command_line(tmp_path):
    import sys
    done = subprocess.run([sys.executable, "-m", "agents.bank_analysis", "study", "--run", "nothing-here"], capture_output=True, text=True,
                          cwd=a.PROJECT_ROOT, env={**os.environ, "STACKER_ANALYZE_HOME": str(tmp_path)})
    assert done.returncode == 1 and "Traceback" not in done.stderr and done.stdout.strip()


def test_the_expression_typed_back_is_tried_where_another_form_is_asked():
    """"Expand" took the square itself with full marks, the reader called it right, and the report said nothing to fix (T05, 2026-12-30)."""
    drawn = XML.replace(XML[XML.index("<questiontext"):XML.index("</questiontext>")],
                        '<questiontext format="html"><text><![CDATA[<p>Expand {@(x+a)^2@}.</p> [[input:ans1]] [[validation:ans1]]]]></text>')
    (one,) = a._with_the_shown(drawn, [])
    assert one["answers"] == [("ans1", "(x+a)^2")] and one["expected"] == "wrong"
    assert a._with_the_shown(drawn.replace("Expand", "Work out"), []) == []
    assert a._with_the_shown("not xml", ["kept"]) == ["kept"]
    # The formula whole, where only its number is the question's: "2" was tried for (x+2)^2.
    whole = drawn.replace("{@(x+a)^2@}", r"\((x+{@a@})^2\)")
    assert a._with_the_shown(whole, [])[0]["answers"] == [("ans1", "(x+(a))^2")]
    assert a._with_the_shown(drawn.replace("{@(x+a)^2@}", r"\({@a@}x(x-1)\)"), [])[0]["answers"] == [("ans1", "(a)*x*(x-1)")]
    assert a._with_the_shown(drawn.replace("{@(x+a)^2@}", r"\(\sqrt{{@a@}}\)"), []) == []
