"""tools/author_bench.py (2026-10-21): the build phase alone, on plans that stay the same."""

import json
import os
import subprocess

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


def test_a_dry_run_of_the_small_steps_pipeline_builds_with_its_four_agents(tmp_path, monkeypatch):
    """--pipeline small_steps (2026-11-02): the same plans, built by that pipeline's block; scripted, free."""
    from agents.pipelines import get
    from agents.stack_api_client import StackApiCheckResult

    class Engine:
        def render(self, xml):
            # Each variant its own draw, as on STACK: alike ones go back to the core (2026-11-03).
            seed = xml.split("<deployedseed>")[1].split("<")[0] if "<deployedseed>" in xml else ""
            return {"questionrender": f"<p>Differentiate (variant {seed})</p>", "questionsamplesolutiontext": ""}, None

        def test(self, xml):
            return None, "no engine in the tests"

        def check_question(self, xml):
            return StackApiCheckResult(passed=True, messages=["All checks passed."])

    monkeypatch.setattr(bench, "StackApiClient", Engine)
    commit = _bank(tmp_path, _METADATA)
    out = tmp_path / "out"
    out.mkdir()
    result = bench.run_case({"id": "X", "commit": commit, "path": "algebra/q"}, "scripted", str(tmp_path), "low",
                            True, str(out), pipeline=get("small_steps"), step_models={})
    assert result["succeeded"] and result["pipeline"] == "small_steps" and result["first_time"]
    assert result["calls_by_agent"]["author"] == 0
    assert result["calls_by_agent"]["maxima"] >= 2 and result["calls_by_agent"]["writer"] >= 4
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
