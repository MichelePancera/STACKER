"""
STACKER's checks as MCP tools (agents/mcp_server.py, 2026-11-24 night): the protocol, each tool on a
fake STACK engine, and failures said in words. No STACK-API, no key, no bank write.
"""

import json
import os
import subprocess
import sys

from agents import mcp_server
from agents.author_fields import FIELDS_FORMAT_EXAMPLE
from agents.stack_api_client import StackApiCheckResult
from tests.test_qtest_observation import _matrix_question, _MatrixEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Engine(_MatrixEngine):
    """A matrix question's engine (tests/test_qtest_observation.py) that also renders and checks."""

    def __init__(self, passed=True):
        super().__init__()
        self.passed = passed

    def render(self, xml):
        return {"questionrender": "<p>A matrix.</p><p>[[input:ans1]] [[validation:ans1]]</p>",
                "questionsamplesolutiontext": ""}, None

    def check_question(self, xml):
        return StackApiCheckResult(passed=self.passed, messages=[] if self.passed else ["Seed 7: 1 test case(s) failed"])


def _call(name, arguments, engine=None):
    content, failed = mcp_server.call_tool(name, arguments, lambda: engine or _Engine())
    return content[0]["text"], failed


def test_the_server_answers_initialize_and_lists_its_tools_over_stdin():
    messages = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 3, "method": "no/such"}]
    run = subprocess.run([sys.executable, "-m", "agents.mcp_server"], cwd=ROOT, capture_output=True, text=True,
                         input="\n".join(json.dumps(m) for m in messages) + "\n", timeout=120)
    replies = [json.loads(line) for line in run.stdout.splitlines()]
    assert [r["id"] for r in replies] == [1, 2, 3]  # the notification gets no answer
    assert replies[0]["result"]["serverInfo"]["name"] == "stacker"
    assert replies[0]["result"]["protocolVersion"] == "2025-06-18"
    assert [t["name"] for t in replies[1]["result"]["tools"]] == [
        "list_banks", "local_checks", "check_question", "observe_qtests", "display_check", "unreached_routes",
        "next_step", "submit", "show_question", "check_answer", "submit_answers", "read_reference_file", "preview",
        "analyze",  # analyze a set of questions (agents/bank_analysis.py)
        # The whole app, a sitting (agents/cli_sitting.py).
        "start_sitting", "bank_overview", "say", "build_it", "go_on", "mark", "judge", "decide", "note",
        "stop_sitting", "batch", "add_material", "look", "wait", "step", "use_tool", "reply"]
    assert replies[2]["error"]["code"] == -32601


def test_every_tool_has_a_handler_and_a_schema():
    assert {t["name"] for t in mcp_server.TOOLS} == set(mcp_server.HANDLERS)
    assert all(t["inputSchema"]["type"] == "object" and t["description"] for t in mcp_server.TOOLS)


def test_check_question_says_passed_or_failed_with_stack_s_messages(tmp_path):
    path = tmp_path / "q.xml"
    path.write_text(_matrix_question(), encoding="utf-8")
    assert _call("check_question", {"path": str(path)}) == ("PASSED.", False)
    said, failed = _call("check_question", {"xml": _matrix_question()}, _Engine(passed=False))
    assert not failed and said.startswith("FAILED:") and "Seed 7" in said


def test_observe_qtests_reports_what_would_fail_a_round_and_writes_the_kept_cases(tmp_path):
    said, failed = _call("observe_qtests", {"xml": _matrix_question()})
    assert not failed and said.startswith("PROBLEMS") and "validator:validate_numeric" in said
    out = tmp_path / "kept.xml"
    said, _ = _call("observe_qtests", {"xml": _matrix_question(options="validator:validate_numeric"), "save_as": str(out)})
    assert said.startswith("No problem.") and "<expectedanswernote>NULL</expectedanswernote>" in out.read_text("utf-8")


def test_local_checks_runs_the_build_s_checks_and_writes_the_question_only_when_they_pass(tmp_path):
    out = tmp_path / "q.xml"
    said, failed = _call("local_checks", {"fields": FIELDS_FORMAT_EXAMPLE, "save_as": str(out)})
    assert not failed and said.startswith("PASSED") and '<question type="stack">' in out.read_text("utf-8")
    said, _ = _call("local_checks", {"fields": "QUESTIONTEXT:\n<p>hi</p>", "save_as": str(tmp_path / "no.xml")})
    assert said.startswith("FAILED, before STACK") and not (tmp_path / "no.xml").exists()


def test_display_check_and_unreached_routes_read_the_question(tmp_path):
    said, failed = _call("display_check", {"xml": _matrix_question()})
    assert not failed and said == "Every variant reads well (10 rendered)."
    said, failed = _call("unreached_routes", {"xml": _matrix_question()})
    assert not failed and "prt_ans1" in said


def test_a_missing_question_an_unreadable_file_and_an_unknown_tool_are_said_in_words():
    assert _call("check_question", {}) == ("Give the question as `path` (a Moodle XML file) or `xml` (its text).", True)
    said, failed = _call("check_question", {"path": "no/such/file.xml"})
    assert failed and said.startswith("Couldn't read no/such/file.xml")
    said, failed = _call("make_coffee", {})
    assert failed and said.startswith("There is no tool 'make_coffee'")


def test_an_engine_that_breaks_is_an_error_in_words_not_a_crash():
    class Broken(_Engine):
        def check_question(self, xml):
            raise RuntimeError("socket closed\nmore detail")
    said, failed = _call("check_question", {"xml": _matrix_question()}, Broken())
    assert failed and said == "That didn't work: RuntimeError: socket closed"
