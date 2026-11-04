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
    assert "2 builds: 1 right first time, 2 passed, $0.15." in report
    assert "- Round 1: Too few arguments supplied to rand_with_prohib" in report


def test_a_crashing_build_is_recorded_and_the_others_go_on(tmp_path, monkeypatch):
    """2026-10-21: one API error in one case left a whole run without a report."""
    def boom(*args, **kwargs):
        raise RuntimeError("messages.2: user messages must have non-empty content")
    monkeypatch.setattr(bench, "run_case", boom)
    args = type("Args", (), {"effort": "low", "dry_run": True})()
    result = bench._run_case_safely(({"id": "A5"}, "m"), "", args, str(tmp_path))
    assert result["stopped_reason"] == "crashed: RuntimeError" and not result["succeeded"]
    assert "non-empty content" in (tmp_path / "A5_m.error.txt").read_text(encoding="utf-8")
