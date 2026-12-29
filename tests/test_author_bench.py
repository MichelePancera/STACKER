"""tools/author_bench.py (2026-10-21): the build phase alone, on plans that stay the same."""

import json
import os
import subprocess
import sys

import pytest

import tools.author_bench as bench

_METADATA = """# Metadata — algebra/q/q.xml

## Entry 1 — concierge (2026-10-20T12:00:00)

```text
Question reserved.
```

## Entry 2 — planner · plan locked (2026-10-20T12:01:00)

```text
GOAL (non-negotiable): the locked plan.
```
"""


def test_every_case_names_a_commit_a_path_and_what_it_covers():
    with open(bench.CASES_PATH, encoding="utf-8") as f:
        doc = json.load(f)
    ids = [case["id"] for case in doc["cases"]]
    assert len(ids) == len(set(ids)) == 10
    for case in doc["cases"]:
        assert case["commit"] and case["path"] and case["covers"], case


def _bank(tmp_path, metadata: str) -> str:
    """A one-commit bank clone holding questions/algebra/q/q_logs.md; its commit id."""
    folder = tmp_path / "questions" / "algebra" / "q"
    folder.mkdir(parents=True)
    (folder / "q_logs.md").write_text(metadata, encoding="utf-8")
    run = lambda *args: subprocess.run(["git", *args], cwd=tmp_path, capture_output=True, text=True, check=True)
    run("init", "-q")
    run("-c", "user.name=t", "-c", "user.email=t@t", "add", ".")
    run("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "plan")
    return run("rev-parse", "--short", "HEAD").stdout.strip()


def test_a_case_reads_the_locked_plan_at_its_commit(tmp_path):
    commit = _bank(tmp_path, _METADATA)
    plan, cache, name = bench.load_case({"id": "X", "commit": commit, "path": "algebra/q"}, str(tmp_path))
    assert plan.strip() == "GOAL (non-negotiable): the locked plan."
    assert name == "q"


def test_before_the_locked_label_the_plan_is_the_last_planner_entry(tmp_path):
    old = _METADATA.replace("planner · plan locked", "planner")
    commit = _bank(tmp_path, old)
    plan, _, _ = bench.load_case({"id": "X", "commit": commit, "path": "algebra/q"}, str(tmp_path))
    assert plan.strip() == "GOAL (non-negotiable): the locked plan."


def test_the_report_counts_right_first_time_and_quotes_each_failure(tmp_path):
    results = [
        {"case": "A1", "model": "m", "succeeded": True, "stopped_reason": "passed", "rounds": 1, "first_time": True,
         "local_reasks": 0, "failures": [], "author_calls": 1, "cost_usd": 0.05, "seconds": 9.0},
        {"case": "A2", "model": "m", "succeeded": True, "stopped_reason": "passed", "rounds": 2, "first_time": False,
         "local_reasks": 0, "failures": [{"round": 1, "text": "Too few arguments supplied to rand_with_prohib"}],
         "author_calls": 2, "cost_usd": 0.1, "seconds": 20.0},
    ]
    cases = {"A1": {"covers": "one"}, "A2": {"covers": "two"}}
    path = tmp_path / "report.md"
    bench._write_report(results, cases, str(path), "t")
    report = path.read_text(encoding="utf-8")
    assert ("2 builds: 1 right first time, 2 passed (2 with nothing left for review, "
            "0 with a named mistake left for review), $0.15.") in report
    assert "- Round 1: Too few arguments supplied to rand_with_prohib" in report


def test_the_report_counts_apart_a_build_that_left_a_named_mistake_for_review(tmp_path):
    """2026-11-03 (B15): the mistake scored 0 only by an engine error, and the build counted as passed."""
    left = "The mistake m1_1: left the expression uncanceled"
    results = [
        {"case": "A1", "model": "m", "succeeded": True, "stopped_reason": "passed", "rounds": 4, "first_time": False,
         "local_reasks": 0, "failures": [], "author_calls": 9, "cost_usd": 0.01, "seconds": 99.0,
         "observations": [left], "left_for_review": 1},
    ]
    path = tmp_path / "report.md"
    bench._write_report(results, {"A1": {"covers": "one"}}, str(path), "t")
    report = path.read_text(encoding="utf-8")
    assert "1 passed (0 with nothing left for review, 1 with a named mistake left for review)" in report
    assert "| yes, 1 for review |" in report and f"- Left for review: {left}" in report


def test_a_crashing_build_is_recorded_and_the_others_go_on(tmp_path, monkeypatch):
    """2026-10-21: one API error in one case left a whole run without a report."""
    def boom(*args, **kwargs):
        raise RuntimeError("messages.2: user messages must have non-empty content")
    monkeypatch.setattr(bench, "run_case", boom)
    monkeypatch.setattr(bench, "resolve_bank", lambda name: type("Bank", (), {"path": ""})())
    args = type("Args", (), {"effort": "low", "dry_run": True, "default_bank": "Test bank"})()
    result = bench._run_case_safely(({"id": "A5"}, "m", 0), args, str(tmp_path))
    assert result["stopped_reason"] == "crashed: RuntimeError" and not result["succeeded"]
    assert "non-empty content" in (tmp_path / "A5_m.error.txt").read_text(encoding="utf-8")
    # Several runs a case (2026-11-02): each build's files say which run.
    bench._run_case_safely(({"id": "B3", "bank": "SRM"}, "m", 2), args, str(tmp_path))
    assert (tmp_path / "B3_m_r2.error.txt").exists()


@pytest.mark.parametrize("name, calls", [("small_steps_v1", {"maxima": 2, "writer": 4}), ("small_steps", {"form_filler": 1})])
def test_a_dry_run_of_small_steps_builds_with_its_own_agents(tmp_path, monkeypatch, name, calls):
    """--pipeline small_steps (2026-11-02), and its one form (2026-12-29): the same plans, that pipeline's block; scripted, free."""
    from agents.pipelines import get
    from tests.form_example import FormEngine

    monkeypatch.setattr(bench, "StackApiClient", FormEngine)
    commit = _bank(tmp_path, _METADATA)
    out = tmp_path / "out"
    out.mkdir()
    result = bench.run_case({"id": "X", "commit": commit, "path": "algebra/q"}, "scripted", str(tmp_path), "low",
                            True, str(out), pipeline=get(name), step_models={})
    assert result["succeeded"] and result["pipeline"] == name and result["first_time"]
    assert result["calls_by_agent"]["author"] == 0
    assert all(result["calls_by_agent"][agent] >= least for agent, least in calls.items())
    assert (out / "X_scripted.xml").read_text(encoding="utf-8").count("<prt>") == 1


def test_a_model_asked_for_explicitly_stays_itself_on_small_steps():
    """2026-11-03: `--models claude-sonnet-5-5` on Small steps ran the recommended mix, the default having that value."""
    author = bench.RECOMMENDED["author"].model
    assert bench._models_asked(author, "small_steps", False) == author
    assert bench._models_asked(None, "small_steps", False) == "recommended"
    assert bench._models_asked(None, "author", False) == author
    assert bench._models_asked(None, "small_steps", True) == author, "a dry run keeps the scripted default"


def test_a_run_can_set_the_blocks_settings():
    """2026-11-03 night: the sheet measured on and off on the same cases."""
    assert bench._settings_given("sheet=true, core_candidates=3,x=ab") == {"sheet": True, "core_candidates": 3, "x": "ab"}


def test_a_run_can_turn_a_tool_on_or_off():
    """2026-11-04: the docs reader measured on and off on the same cases."""
    assert bench._tools_given(["tidy_maxima", "golden_examples"], "docs_reader, -golden_examples,tidy_maxima") == [
        "tidy_maxima", "docs_reader"]


def test_a_dry_run_gives_the_reference_desk_scripted_agents_with_either_of_its_tools():
    """2026-11-04: a dry run with examples_reader alone billed about a cent, the desk building real agents."""
    for tools in (("examples_reader",), ("docs_reader",), ("tidy_maxima", "examples_reader", "docs_reader")):
        backends = bench._desk_backends(tools, dry_run=True)
        assert set(backends) == {"docs_finder", "docs_reader"}
        assert all(isinstance(b, bench._ScriptedAuthor) for b in backends.values())
    assert bench._desk_backends(("tidy_maxima",), dry_run=True) is None


# --- Rounds with a simulated teacher (--user-rounds, 2026-11-05) -----------------------------------------

def _bank_with_question(tmp_path) -> str:
    """The one-commit bank of _bank, with the question the plan became beside its logs."""
    from tests.test_session_draft import QUESTION_XML
    folder = tmp_path / "questions" / "algebra" / "q"
    folder.mkdir(parents=True)
    (folder / "q.xml").write_text(QUESTION_XML, encoding="utf-8")
    (folder / "q_logs.md").write_text(_METADATA, encoding="utf-8")
    run = lambda *args: subprocess.run(["git", *args], cwd=tmp_path, capture_output=True, text=True, check=True)
    run("init", "-q")
    run("-c", "user.name=t", "-c", "user.email=t@t", "add", ".")
    run("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "plan and question")
    return run("rev-parse", "--short", "HEAD").stdout.strip()


class _Engine:
    """The STACK-API stand-in of the Small steps dry run: each variant its own draw, every check passed."""

    def render(self, xml):
        seed = xml.split("<deployedseed>")[1].split("<")[0] if "<deployedseed>" in xml else ""
        return {"questionrender": f"<p>Differentiate (variant {seed})</p>", "questionsamplesolutiontext": ""}, None

    def test(self, xml):
        return None, "no engine in the tests"

    def check_question(self, xml):
        from agents.stack_api_client import StackApiCheckResult
        return StackApiCheckResult(passed=True, messages=["All checks passed."])


class _Teacher:
    """A simulated teacher for the tests: a set answer, a priced model, and what it was shown."""

    def __init__(self, answer, input_tokens=0):
        self.answer, self.input_tokens, self.calls = answer, input_tokens, []

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        return bench.AgentResponse(text=self.answer, model="claude-haiku-4-5", input_tokens=self.input_tokens,
                                   output_tokens=0, agent_label=kwargs.get("agent_label", ""))


def _small_steps_rounds(tmp_path, monkeypatch, teacher, rounds):
    """A Small steps dry run of the case with `rounds` teacher rounds; no tool on, so no catalog or desk is read."""
    from dataclasses import replace
    from agents.pipelines import get

    monkeypatch.setattr(bench, "StackApiClient", _Engine)
    commit = _bank_with_question(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    pipeline = get("small_steps_v1")
    pipeline = replace(pipeline, settings={**pipeline.settings, "tools": []})
    result = bench.run_case({"id": "X", "commit": commit, "path": "algebra/q"}, "scripted", str(tmp_path), "low",
                            True, str(out), pipeline=pipeline, step_models={}, user_rounds=rounds,
                            user_backend=teacher)
    return result, out


def test_the_rounds_stop_at_the_first_pass(tmp_path, monkeypatch):
    """The first build fails (the dry run's agents wait for the teacher), the first round passes: no second."""
    teacher = _Teacher(bench._ScriptedUser.ANSWER)
    result, out = _small_steps_rounds(tmp_path, monkeypatch, teacher, rounds=3)
    assert not result["succeeded"] and result["passed_at_round"] == 1
    assert len(result["user_rounds"]) == 1 and len(teacher.calls) == 1
    assert result["user_rounds"][0]["succeeded"] and result["user_rounds"][0]["answer"] == bench._ScriptedUser.ANSWER
    assert (out / "X_scripted_u1.xml").exists() and not (out / "X_scripted.xml").exists()


def test_the_rounds_are_at_most_n(tmp_path, monkeypatch):
    """A teacher whose answers never help: N rounds, then never passed."""
    teacher = _Teacher("Keep the numbers small.")
    result, _ = _small_steps_rounds(tmp_path, monkeypatch, teacher, rounds=2)
    assert result["passed_at_round"] is None
    assert [e["round"] for e in result["user_rounds"]] == [1, 2] and len(teacher.calls) == 2
    # The decisions add up: the second round's teacher sees what it said in the first.
    assert "WHAT YOU SAID IN EARLIER ROUNDS:\n- Keep the numbers small." in teacher.calls[1]["user_message"]


def test_the_plan_the_draft_and_the_stuck_point_reach_the_simulated_teacher_never_the_original(tmp_path, monkeypatch):
    """Michele, 2026-11-05: "L'insegnante non deve vedere la domanda. Deve simulare un vero insegnante"."""
    teacher = _Teacher(bench._ScriptedUser.ANSWER)
    _small_steps_rounds(tmp_path, monkeypatch, teacher, rounds=1)
    message = teacher.calls[0]["user_message"]
    assert "ORIGINAL" not in message and "What is 1+1?" not in message, "the bank's finished question stays out"
    assert "THE DRAFT BUILT SO FAR:\nQUESTIONTEXT:" in message, "the draft, as a teacher would see it"
    assert "THE PLAN THE BUILD FOLLOWED (yours):" in message
    assert "GOAL (non-negotiable): the locked plan." in message
    # The scripted core calls rand with two arguments: the stuck point names it, with its kind.
    assert "WHERE THE BUILD GOT STUCK:" in message and "rand(" in message
    assert "(Maxima: a function unknown, forbidden or given wrong arguments)" in message
    # The teacher reads the prompt below the file's line of dashes, not the note for people above it.
    assert "DRAFT for Michele" not in teacher.calls[0]["system_prompt"]
    assert teacher.calls[0]["system_prompt"].startswith("You are the teacher")


def test_the_simulated_teachers_cost_is_labelled_apart(tmp_path, monkeypatch):
    teacher = _Teacher(bench._ScriptedUser.ANSWER, input_tokens=100_000)
    result, _ = _small_steps_rounds(tmp_path, monkeypatch, teacher, rounds=1)
    totals = result["with_rounds"]
    spent = totals["cost_by_agent"][bench.USER_LABEL]
    assert spent > 0 and result["user_cost_usd"] == spent
    assert totals["cost_usd"] == spent, "the scripted agents cost nothing: all of it is the teacher's"
    assert bench.spent([result]) == spent, "the run's cost counts every round"


def test_the_records_own_cost_and_calls_stay_the_first_builds(tmp_path, monkeypatch):
    """Review of 2026-11-05: the cost had added the rounds' agents while the calls stayed the first build's."""
    teacher = _Teacher(bench._ScriptedUser.ANSWER, input_tokens=100_000)
    result, _ = _small_steps_rounds(tmp_path, monkeypatch, teacher, rounds=1)
    assert bench.USER_LABEL not in result["cost_by_agent"] and result["cost_usd"] == 0.0
    first, again = result["calls_by_agent"], result["user_rounds"][0]["calls_by_agent"]
    totals = result["with_rounds"]
    assert totals["calls_by_agent"] == {agent: first[agent] + again.get(agent, 0) for agent in first}
    assert totals["author_calls"] == result["author_calls"] + result["user_rounds"][0]["author_calls"]
    assert totals["author_calls"] > result["author_calls"]


class _CrashingTeacher:
    def generate(self, **kwargs):
        raise RuntimeError("Error code: 400 - credit balance is too low")


def test_a_crashing_teacher_ends_the_rounds_and_keeps_the_first_build(tmp_path, monkeypatch):
    """Review of 2026-11-05: a teacher's provider error swapped the whole record for a crash, its failures lost."""
    result, out = _small_steps_rounds(tmp_path, monkeypatch, _CrashingTeacher(), rounds=2)
    assert not result["succeeded"] and result["passed_at_round"] is None
    assert result["failures"] and all("credit balance" not in f["text"] for f in result["failures"])
    assert any("rand(" in f["text"] for f in result["failures"]), "the first build's own failures"
    assert len(result["user_rounds"]) == 1
    assert result["user_rounds"][0]["stopped_reason"].startswith("crashed (teacher): RuntimeError")
    assert "credit balance" in (out / "X_scripted_u1.error.txt").read_text(encoding="utf-8")


def test_a_round_whose_build_crashes_ends_the_rounds_and_keeps_the_first_build(tmp_path, monkeypatch):
    real = bench._build_once

    def build_once(**kwargs):
        if kwargs.get("user_round"):
            raise TimeoutError("Upstream idle timeout exceeded")
        return real(**kwargs)

    monkeypatch.setattr(bench, "_build_once", build_once)
    result, _ = _small_steps_rounds(tmp_path, monkeypatch, _Teacher(bench._ScriptedUser.ANSWER), rounds=2)
    assert result["failures"] and result["stopped_reason"] != "crashed: TimeoutError"
    entry = result["user_rounds"][0]
    assert entry["answer"] == bench._ScriptedUser.ANSWER
    assert entry["stopped_reason"].startswith("crashed (build): TimeoutError") and len(result["user_rounds"]) == 1


def test_a_long_draft_is_cut_and_says_so():
    """Review of 2026-11-05 (then of the original, now of the draft): a cut is said, never silent."""
    teacher = _Teacher("Exclude 0.")
    assert bench.ORIGINAL_LIMIT >= 21140, "a draft as long as the longest bank question (B86) fits whole"
    bench.ask_user(teacher, "plan", "x" * 100, "stuck", [])
    assert "cut here" not in teacher.calls[0]["user_message"]
    bench.ask_user(teacher, "plan", "x" * (bench.ORIGINAL_LIMIT + 50), "stuck", [])
    assert "[... cut here: 50 more characters not shown]" in teacher.calls[1]["user_message"]


def test_a_passing_first_build_asks_no_teacher(tmp_path, monkeypatch):
    """With rounds asked but a first build that passes (an agent that needs no telling), no call is made."""
    teacher = _Teacher(bench._ScriptedUser.ANSWER)
    monkeypatch.setattr(bench, "_told", lambda until_told, message: True)
    result, _ = _small_steps_rounds(tmp_path, monkeypatch, teacher, rounds=2)
    assert result["succeeded"] and result["passed_at_round"] == 0 and not teacher.calls


def test_the_original_is_the_question_at_its_final_commit(tmp_path):
    commit = _bank_with_question(tmp_path)
    original = bench.load_original({"id": "X", "commit": commit, "path": "algebra/q"}, str(tmp_path))
    assert "What is 1+1?" in original and "ta1: 2" in original
    assert bench.load_original({"id": "X", "commit": commit, "path": "algebra/none"}, str(tmp_path)) == ""


def test_the_teachers_reply_is_three_sentences_and_no_code():
    reply, dropped = bench.teacher_reply(
        "Draw a from 2 to 9. Use `a: rand(8)+2` for it. Exclude b = 0. Accept any order. Keep it short.")
    assert reply == "Draw a from 2 to 9. Exclude b = 0. Accept any order."
    assert dropped == ["Use `a: rand(8)+2` for it.", "Keep it short."]
    assert bench.teacher_reply("ta1: makelist(i, i, 1, 3);")[0] == ""


def test_the_code_filter_drops_maxima_and_castext_and_keeps_decisions():
    """Review of 2026-11-05: an assignment and {#a#} went through, "Accept `2*x`." was dropped, "e.g." split."""
    reply, dropped = bench.teacher_reply("Set ta1: diff(fx, x) as the answer. Show {#a#} in the text. Accept `2*x`.")
    assert reply == "Accept `2*x`." and len(dropped) == 2
    assert bench.teacher_reply("Let m1_1: 2*a be the slip.")[0] == ""
    reply, dropped = bench.teacher_reply("Draw a from 1 to 9, e.g. 3. Exclude 0. Accept fractions. Keep it short.")
    assert reply == "Draw a from 1 to 9, e.g. 3. Exclude 0. Accept fractions." and dropped == ["Keep it short."]
    assert bench.teacher_reply("Note: accept both orders.")[0] == "Note: accept both orders.", "English, not Maxima"


def test_the_stuck_point_is_the_last_rounds_failures_by_kind():
    record = {"stopped_reason": "author_failed", "failures": [
        {"round": 1, "text": "[maxima core] Render failed: inpart: invalid index 4 of list or matrix."},
        {"round": 2, "text": "[maxima core] `ceil(` in QUESTIONVARIABLES: neither Maxima nor STACK has a function ceil"},
        {"round": 2, "text": "[maxima core] `ceil(` in QUESTIONVARIABLES: neither Maxima nor STACK has a function ceil"}]}
    stuck = bench.stuck_point(record)
    assert stuck.startswith("The build did not pass (author_failed).")
    assert "inpart" not in stuck and stuck.count("ceil(") == 1
    assert "(Maxima: a function unknown, forbidden or given wrong arguments)" in stuck


def test_the_report_counts_the_passes_after_each_round(tmp_path):
    base = {"model": "m", "stopped_reason": "author_failed", "rounds": 3, "first_time": False, "local_reasks": 0,
            "failures": [{"round": 1, "text": "x"}], "author_calls": 1, "cost_usd": 0.0, "seconds": 1.0}
    results = [{**base, "case": "A1", "succeeded": True, "stopped_reason": "passed", "failures": [], "first_time": True,
                "passed_at_round": 0},
               {**base, "case": "A2", "succeeded": False, "passed_at_round": 2, "user_cost_usd": 0.01,
                "user_rounds": [{"round": 1, "answer": "Draw a from 2 to 9.", "dropped": [], "succeeded": False,
                                 "stopped_reason": "author_failed", "failures": []},
                                {"round": 2, "answer": "Exclude b = 0.", "dropped": [], "succeeded": True,
                                 "failures": []}]},
               {**base, "case": "A3", "succeeded": False, "passed_at_round": None}]
    path = tmp_path / "report.md"
    bench._write_report(results, {c: {"covers": c} for c in ("A1", "A2", "A3")}, str(path), "t", user_rounds=2)
    report = path.read_text(encoding="utf-8")
    assert "| 0 | 1 of 3 | 33% | - |" in report
    assert "| 1 | 1 of 3 | 33% | 1 |" in report and "| 2 | 2 of 3 | 67% | 1 |" in report
    assert "($0.01 of it the simulated teacher)" in report
    assert '- Teacher, round 2: "Exclude b = 0." Then: passed.' in report
    assert "author_failed; passed at teacher round 2" in report


def test_a_numbered_answer_keeps_its_sentences():
    """The trial of 2026-11-05 (B10): "1. ... 2. ..." made "1." and "2." two of the three sentences kept."""
    from tools.author_bench import teacher_reply
    reply, dropped = teacher_reply("1. Points print as (x, y) with one comma. 2. In the circle case use three "
                                   "*different* quarter-turn rotations. 3. Keep the line case as it is.")
    assert reply == ("Points print as (x, y) with one comma. In the circle case use three different quarter-turn "
                     "rotations. Keep the line case as it is.")
    assert dropped == []


def test_a_dry_run_refuses_a_pipeline_it_has_no_scripted_agents_for(monkeypatch, capsys):
    """2026-12-28: a "free" dry run of ben_demo built with its real models and cost $0.36."""
    monkeypatch.setattr(sys, "argv", ["author_bench.py", "--dry-run", "--pipeline", "ben_demo"])
    monkeypatch.setattr(bench, "_run_case_safely", lambda *args: pytest.fail("a build started"))
    with pytest.raises(SystemExit):
        bench.main()
    assert "billed" in capsys.readouterr().err


def test_a_dear_model_is_refused_unless_michele_named_it(monkeypatch, capsys):
    """2026-12-29: a night of checks on Opus and Sonnet cost $16 nobody had agreed to."""
    from agents import agent_settings
    from tools import only_haiku
    from webapp.server import teamstand
    monkeypatch.setattr(bench, "_run_case_safely", lambda *args: pytest.fail("a build started"))
    for argv in (["--models", "claude-sonnet-5-5"], ["--pipeline", "small_steps", "--step-models", "writer=claude-opus-5-6"]):
        monkeypatch.setattr(sys, "argv", ["author_bench.py", *argv])
        with pytest.raises(SystemExit):
            bench.main()
        assert "--dear" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        teamstand.main(["--team", "x", "--user", "ana", "--ai", "recommended"])
    assert "--dear" in capsys.readouterr().err
    before = dict(agent_settings.RECOMMENDED)
    try:
        only_haiku.keep(None, type("Args", (), {"dear": False}), ["", only_haiku.HAIKU])
        assert {s.model for s in agent_settings.RECOMMENDED.values()} == {only_haiku.HAIKU}
    finally:
        agent_settings.RECOMMENDED.update(before)
