"""
STACK's rules for AI authors, copied at a pinned version (issue #49, tools/fetch_stack_ai_rules.py).
No network here: these check the copies in the repo against their pin.
"""

import json
import os
import re

from agents import reference_loader
from tools import fetch_stack_ai_rules as fetch

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _pin() -> dict:
    with open(fetch.PIN_PATH, encoding="utf-8") as handle:
        return json.load(handle)


def test_every_copy_matches_its_pin():
    # A copy is changed only by running the script: a hand edit, or a copy updated without its pin, fails here.
    pin = _pin()
    assert re.fullmatch(r"[0-9a-f]{40}", pin["commit"]) and pin["repo"] == "maths/moodle-qtype_stack"
    assert set(pin["files"]) == set(fetch.FILES)
    for path, entry in pin["files"].items():
        with open(os.path.join(_ROOT, entry["copy"]), "rb") as handle:
            assert fetch.sha256(handle.read()) == entry["sha256"], f"{entry['copy']} differs from its pin"


def test_the_hash_ignores_line_endings():
    assert fetch.sha256(b"a\r\nb\r\n") == fetch.sha256(b"a\nb\n")


def test_the_agents_find_the_two_files_for_them_and_not_the_api_one():
    # On the cheat-sheets' shelf with a manifest row each: the docs desk's finder (the Author's) reads the
    # manifest, the Planner reads the sheet names. stack_api.md is for us: our code calls the STACK-API.
    from agents.docs_reader import parts_of
    from agents.retriever import load_manifest, load_sheets
    sheets = load_sheets()
    manifest = load_manifest()
    for sheet in ("AI_authors/stack_essentials.md", "AI_authors/stack_question_review.md"):
        assert sheet in sheets and f"| `{sheet}` |" in manifest
    assert not any("stack_api" in path for path in sheets) and "stack_api" not in manifest
    # The desk reads the 38 KB file in parts cut at its headings, never whole.
    parts = parts_of("AI_authors/stack_essentials.md", sheets)
    assert len(parts) > 1 and "# STACK essentials for AI-assisted question authoring" in parts[0][1]
    assert "stack_essentials" not in reference_loader.build_on_demand_menu()


def test_the_weekly_job_runs_the_check_and_opens_an_issue_only_on_a_change():
    with open(os.path.join(_ROOT, ".github", "workflows", "stack-ai-rules.yml"), encoding="utf-8") as handle:
        job = handle.read()
    assert "schedule:" in job and "workflow_dispatch:" in job
    assert "python tools/fetch_stack_ai_rules.py --check" in job
    assert f"== {fetch.CHANGED_EXIT}" in job   # only the "changed" exit opens an issue, not a network failure
    assert "issues: write" in job


def test_release_tags_compare_by_version_not_by_name():
    # The independent review of 2026-11-11: GitHub's own order would put v4.9 before v4.15.
    assert fetch._version("v4.15.0") > fetch._version("v4.9.3") > fetch._version("v4.9")
    assert fetch._version("nightly") == () and fetch._version("v4.x") == ()
