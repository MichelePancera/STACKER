"""
The "Ben system (demonstration)" pipeline (agents/ben_kit.py, agents/ben_pipeline.py; 2026-11-25): Ben
Davies's roles run as his /develop-section runs them, with his kit's world as their tools. No model, no
network, no STACK engine: a small fake kit stands in for his (his text is never in this repo), its checks
are tiny programs that pass or fail on what the draft says, and the roles are scripted.
"""

import os
import subprocess
import sys
import textwrap

import pytest

from agents import ben_kit, ben_pipeline, pipelines
from agents.backend import AgentResponse

GOOD = "<quiz><question type=\"stack\"><name><text>Q</text></name></question></quiz>\n"


def _check_program(name: str) -> str:
    """A check that fails when the file says BROKEN (and, for the reviewer's own edits, BADEDIT)."""
    return textwrap.dedent(f"""\
        import sys
        text = open(sys.argv[1], encoding="utf-8").read()
        bad = "BROKEN" in text or "BADEDIT" in text
        print("{name}: " + ("FAIL" if bad else "PASS"))
        sys.exit(1 if bad else 0)
    """)


@pytest.fixture
def kit(tmp_path, monkeypatch):
    """A kit shaped like his: the four roles, the templates, the checks; a git clone at a commit."""
    root = tmp_path / "kit"
    for role in ben_kit.ROLES:
        path = root / ".claude" / "agents" / f"textbook-{role}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"---\nname: textbook-{role}\ndescription: his {role}\n---\n\nHIS {role.upper()} TEXT\n",
                        encoding="utf-8")
    for part in ("templates/project/content/drafts", "templates/project/feedback", "templates/extensions",
                 "tools/stackapi"):
        (root / part).mkdir(parents=True, exist_ok=True)
    (root / "templates" / "project" / "AGENTS.md").write_text("project\n", encoding="utf-8")
    (root / "style-guide.md").write_text("HIS STYLE GUIDE\n", encoding="utf-8")
    (root / "tools" / "stackapi" / "api_check.py").write_text(_check_program("api-check"), encoding="utf-8")
    (root / "tools" / "stackapi" / "render_sweep.py").write_text(_check_program("render-sweep"), encoding="utf-8")
    (root / "tools" / "audit-draft.py").write_text(_check_program("audit-draft"), encoding="utf-8")
    for args in (["init", "-q"], ["add", "."], ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "kit"]):
        subprocess.run(["git", *args], cwd=root, check=True)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
    monkeypatch.setenv(ben_kit.KIT_ENV, str(root))
    monkeypatch.setattr(ben_kit, "KIT_COMMIT", head[:7])
    monkeypatch.setattr(ben_pipeline, "emit", lambda *a, **k: None)
    monkeypatch.setattr(ben_pipeline, "_stack_version", lambda bank_root: "")
    monkeypatch.setattr(ben_pipeline, "stack_down", lambda: "")
    return root


class Role:
    """A scripted role: each dispatch runs the next step, which may call the tools, and returns its text."""

    def __init__(self, *steps):
        self.steps, self.messages, self.systems = list(steps), [], []

    def generate(self, system_prompt, user_message, tools=None, tool_executor=None, **_options):
        self.systems.append(system_prompt)
        self.messages.append(user_message)
        text = self.steps.pop(0)(tool_executor)
        return AgentResponse(text=text, model="scripted", input_tokens=0, output_tokens=0)


def writes(content, then="AUTHOR HAND-OFF: done", path="project/content/drafts/Q1.xml"):
    def step(tool):
        tool("write_file", {"path": path, "content": content})
        return then
    return step


def says(text):
    return lambda tool: text


# --- The kit's world ---------------------------------------------------------------------------------

def test_a_role_reads_the_kit_writes_only_under_project_and_runs_only_his_checks(kit):
    ben_kit.prepare_workspace()
    assert ben_kit.run_tool("read_file", {"path": "style-guide.md"}) == "HIS STYLE GUIDE\n"
    assert ben_kit.run_tool("write_file", {"path": "style-guide.md", "content": "x"}).startswith("Refused")
    assert ben_kit.run_tool("read_file", {"path": "../outside.txt"}).startswith("Refused")
    assert ben_kit.run_tool("read_file", {"path": ".git/config"}).startswith("Refused")
    assert ben_kit.run_tool("write_file", {"path": "project/content/drafts/a.xml", "content": GOOD}).startswith("Wrote")
    assert ben_kit.run_tool("edit_file", {"path": "project/content/drafts/a.xml", "old_string": "nope",
                                          "new_string": "x"}).startswith("old_string found 0 times")
    assert ben_kit.run_tool("run_check", {"check": "api-check", "path": "project/content/drafts/a.xml"}) == \
        "exit 0\napi-check: PASS"
    assert ben_kit.run_tool("run_check", {"check": "push-live", "path": "project/content/drafts/a.xml"}).startswith("Refused")
    # His onboarding's files, and how his roles run here.
    assert (kit / "project" / "AGENTS.md").is_file() and (kit / "extensions" / "harness.md").is_file()
    assert "STACK_VERSION=2026062900" in (kit / "tools" / "stackapi" / ".env").read_text(encoding="utf-8")
    # Onboarding done, as his /start leaves it (live trial 2026-11-25: the blank template told his planner to
    # stop), and STACK's own rule files where his roles look for them, since there is no curl here.
    project = (kit / "project" / "AGENTS.md").read_text(encoding="utf-8")
    assert "<One or two sentences" not in project and "<url>" not in project and "`2026062900`" in project
    assert ben_kit.run_tool("read_file", {"path": "agents/stack_essentials.md"}).startswith("# STACK essentials")
    assert (kit / "agents" / "stack_question_review.md").is_file()


def test_without_the_kit_it_says_how_to_fetch_it(tmp_path, monkeypatch):
    monkeypatch.setenv(ben_kit.KIT_ENV, str(tmp_path / "nothing"))
    assert "python tools/fetch_ben_kit.py" in ben_kit.kit_problem()
    with pytest.raises(ben_kit.KitProblem):
        ben_kit.prepare_workspace()


def test_a_role_is_his_text_as_it_is_then_ours(kit):
    prompt = ben_pipeline.role_prompt("reviewer")
    assert prompt.startswith("HIS REVIEWER TEXT") and "# In STACKER" in prompt and "REVIEWER REPORT" in prompt


# --- The build: his /develop-section, steps 4 to 7 -----------------------------------------------------

def test_a_failing_draft_goes_back_to_his_author_then_his_reviewer_approves_it(kit):
    author = Role(writes("BROKEN " + GOOD), writes(GOOD))
    reviewer = Role(says("REVIEWER REPORT\nOutcome: PASS"))
    result = ben_pipeline.build_ben("THE PLAN", question_title="Q1", backends={"author": author, "reviewer": reviewer},
                                    enricher=False)
    assert result.succeeded and result.stopped_reason == "passed" and result.rounds_used == 2
    assert result.final_xml == GOOD
    # Code validated it itself and told the author what failed, as his Step 5 does.
    assert "api-check: FAIL" in author.messages[1] and "round 1 of 3" in author.messages[1]
    assert len(result.round_failures) == 1
    # The plan reached his plan file; the approved file is in approved/, as his reviewer leaves it.
    assert (kit / "project" / "content" / "plans" / "Q1.md").read_text(encoding="utf-8") == "THE PLAN\n"
    assert (kit / "project" / "content" / "approved" / "Q1.xml").read_text(encoding="utf-8") == GOOD
    assert "Ben's reviewer (PASS)" in result.deviations and author.systems[0].startswith("HIS AUTHOR TEXT")


def test_a_revise_goes_back_to_the_author_and_two_revisions_are_the_cap(kit):
    author = Role(writes(GOOD), writes(GOOD.replace("Q", "Q2")), writes(GOOD.replace("Q", "Q3")))
    reviewer = Role(says("Outcome: REVISE, 1 issue\n- name it"), *[says("Outcome: REVISE, 1 issue\n- still")] * 2)
    result = ben_pipeline.build_ben("PLAN", question_title="Q1", backends={"author": author, "reviewer": reviewer},
                                    enricher=False)
    assert "The reviewer returned REVISE" in author.messages[1] and "- name it" in author.messages[1]
    assert not result.succeeded and len(reviewer.messages) == 3   # then the person decides


def test_a_draft_that_took_three_rounds_to_pass_can_still_be_revised(kit):
    """Regression, 2026-12-28: the reviewer's revisions were counted with the author's three rounds."""
    author = Role(writes("BROKEN"), writes("BROKEN"), writes(GOOD), writes("BROKEN"), writes(GOOD))
    reviewer = Role(says("Outcome: REVISE, 1 issue\n- name it"), says("Outcome: PASS"))
    result = ben_pipeline.build_ben("PLAN", question_title="Q1", backends={"author": author, "reviewer": reviewer},
                                    enricher=False)
    assert result.succeeded and result.rounds_used == 5
    assert "round 1 of 3" in author.messages[4]


def test_with_stack_down_it_pauses_and_says_so_instead_of_paying_for_another_round(kit, monkeypatch):
    """Regression, 2026-12-28: a refused connection went back to his author as a failed check, three times."""
    states = iter(["", "STACK didn't answer"])
    monkeypatch.setattr(ben_pipeline, "stack_down", lambda: next(states))
    author = Role(writes("BROKEN"))
    result = ben_pipeline.build_ben("PLAN", question_title="Q1", backends={"author": author}, enricher=False)
    assert result.stopped_reason == "api_unreachable" and len(author.messages) == 1
    assert "BROKEN" in result.final_xml and "didn't answer" in result.round_failures[-1].text
    monkeypatch.setattr(ben_pipeline, "stack_down", lambda: "STACK didn't answer")
    assert ben_pipeline.build_ben("PLAN", question_title="Q1", backends={"author": author}).stopped_reason == "api_unreachable"
    assert len(author.messages) == 1   # nothing written before anything can check it


def test_an_escalation_stops_for_the_person(kit):
    result = ben_pipeline.build_ben("PLAN", question_title="Q1", enricher=False, backends={
        "author": Role(writes(GOOD)), "reviewer": Role(says("Outcome: ESCALATE: the plan contradicts the source"))})
    assert not result.succeeded and result.stopped_reason == "stuck_error"
    assert "contradicts the source" in result.deviations


def test_a_draft_that_never_passes_stops_after_three_rounds(kit):
    author = Role(writes("BROKEN"), writes("BROKEN"), writes("BROKEN"))
    result = ben_pipeline.build_ben("PLAN", question_title="Q1", backends={"author": author}, enricher=False)
    assert not result.succeeded and result.stopped_reason == "author_failed" and result.rounds_used == 3


def test_the_enricher_runs_on_the_approved_file_and_a_file_it_breaks_is_not_kept(kit):
    approved = "project/content/approved/Q1.xml"
    result = ben_pipeline.build_ben("PLAN", question_title="Q1", enricher=True, backends={
        "author": Role(writes(GOOD)), "reviewer": Role(says("Outcome: PASS")),
        "enricher": Role(writes("BADEDIT " + GOOD, then="enriched", path=approved))})
    assert result.succeeded and result.final_xml == GOOD
    assert "was not kept" in result.deviations
    improved = GOOD.replace("<text>Q</text>", "<text>Q, better</text>")
    result = ben_pipeline.build_ben("PLAN", question_title="Q1", enricher=True, backends={
        "author": Role(writes(GOOD)), "reviewer": Role(says("Outcome: PASS")),
        "enricher": Role(writes(improved, then="enriched", path=approved))})
    assert result.final_xml == improved and "Ben's enricher:\nenriched" in result.deviations


# --- The pipeline ------------------------------------------------------------------------------------

def test_the_pipeline_is_ours_with_his_blocks_and_its_page_words():
    pipeline = pipelines.load()["ben_demo"]
    assert pipeline.title == "Ben system (demonstration)"
    assert (pipeline.block, pipeline.plan_block) == ("ben", "ben_planner")
    assert {"ben_planner", "ben_author", "ben_reviewer", "ben_enricher", "planner"} <= set(pipeline.agents)
    steps = pipelines.block_view("ben", pipeline.settings)["steps"]
    assert any("at most 3 rounds" in step for step in steps)
    assert ("concierge", "planner") in pipeline.dropped_arrows


def test_the_build_block_hands_the_plan_to_his_system(monkeypatch):
    from agents import build_blocks
    seen = {}
    monkeypatch.setattr("agents.ben_pipeline.build_ben",
                        lambda plan, **options: seen.update(plan=plan, **options) or "RESULT")
    assert build_blocks.build("ben", None, "PLAN", question_title="T", settings={"author_rounds": 3},
                              bank_root="BANK") == "RESULT"
    assert seen["plan"] == "PLAN" and seen["bank_root"] == "BANK" and seen["question_title"] == "T"


# --- The plan: his planner in the chat ----------------------------------------------------------------

def test_his_planner_writes_the_plan_the_teacher_answers_and_a_yes_locks_it(kit, bank, monkeypatch):
    from agents.planning_session import PLAN_LOCKED_LABEL
    from agents.question_bank import read_branch_plan, read_session_files
    from tests.test_planning_session import _new_question_session
    from tests.test_small_planning_session import _inputs
    session, relative_path = _new_question_session(bank)
    qid = ben_pipeline.question_id(relative_path)
    plan_path = f"project/content/plans/{qid}.md"
    planner = Role(writes("PLAN v1\n", then="Here is the plan. One flag: decimals?", path=plan_path),
                   writes("PLAN v2\n", then="Updated.", path=plan_path))
    monkeypatch.setattr("agents.ben_pipeline.emit", lambda *a, **k: None)
    _inputs(monkeypatch, ["Integers only.", "Yes"])
    plan, responses, languages, change = ben_pipeline.run_ben_planning_session(
        session, relative_path, pipelines.load()["ben_demo"], request="Add two fractions.",
        backends={"planner": planner})
    assert plan == "PLAN v2\n" and len(responses) == 2 and (languages, change) == ([], "")
    assert f"project/sources/{qid}.md" in planner.messages[0] and "Add two fractions." in \
        (kit / "project" / "sources" / f"{qid}.md").read_text(encoding="utf-8")
    assert "The teacher answers:\nIntegers only." in planner.messages[1]
    assert read_branch_plan(session, relative_path).strip() == "PLAN v2"
    assert PLAN_LOCKED_LABEL in read_session_files(session, relative_path)[1]


def test_a_plan_shows_as_soon_as_he_writes_it_and_an_earlier_one_of_that_name_is_out_of_his_way(kit, bank, monkeypatch):
    """T13, 2026-12-30: two minutes with an empty page, and "the plan the teacher already approved" from another sitting."""
    from tests.test_planning_session import _new_question_session
    from tests.test_small_planning_session import _inputs
    session, relative_path = _new_question_session(bank)
    qid, shown = ben_pipeline.question_id(relative_path), []
    path = f"project/content/plans/{qid}.md"
    ben_kit.prepare_workspace()
    ben_kit.run_tool("write_file", {"path": path, "content": "PLAN of another sitting\n"})
    monkeypatch.setattr("agents.planning_session.emit_plan_saved", lambda *a, ready_to_build=False, locked=False, **k: shown.append((ready_to_build, locked)))

    def plans(tool):
        assert tool("read_file", {"path": path}).startswith("No such file")
        tool("write_file", {"path": path, "content": "PLAN v1\n"})
        assert shown == [(False, False)]
        return "Here is the plan."
    _inputs(monkeypatch, ["yes"])
    ben_pipeline.run_ben_planning_session(session, relative_path, pipelines.load()["ben_demo"], request="Vertex form.",
                                          backends={"planner": Role(plans)})
    assert shown == [(False, False), (True, False), (False, True)]
    kept = list((kit / "earlier").rglob(f"{qid}.md"))
    assert len(kept) == 1 and "another sitting" in kept[0].read_text(encoding="utf-8")


def test_run_planning_session_hands_the_question_to_his_planner_when_the_pipeline_plans_with_it(bank, monkeypatch):
    from agents.planning_session import run_planning_session
    from tests.test_planning_session import _new_question_session
    session, relative_path = _new_question_session(bank)
    monkeypatch.setattr("agents.ben_pipeline.run_ben_planning_session",
                        lambda s, path, pipeline, request="": ("BEN PLAN", [], [], ""))
    monkeypatch.setenv("PIPELINE", "ben_demo")
    assert run_planning_session(session, relative_path, backend=None, request="Fractions.")[0] == "BEN PLAN"


@pytest.mark.parametrize("answer, plans, held", [
    ("Yes, go ahead. Two boxes is fine.", 1, "Two boxes is fine."),        # agreed: built from the plan, with their words in it
    ("Use (x-h)^2+k. Then go ahead and write it.", 2, "PLAN v2"),          # a change and the go-ahead: one more plan, then built
])
def test_a_go_ahead_with_more_words_builds(kit, bank, monkeypatch, answer, plans, held):
    """T13, 2026-12-30: both went back to his planner and waited again; ten minutes, and no question."""
    from tests.test_planning_session import _new_question_session
    from tests.test_small_planning_session import _inputs
    session, relative_path = _new_question_session(bank)
    path = f"project/content/plans/{ben_pipeline.question_id(relative_path)}.md"
    planner = Role(writes("PLAN v1\n", then="Here is the plan.", path=path), writes("PLAN v2\n", then="Updated.", path=path))
    monkeypatch.setattr("agents.ben_pipeline.emit", lambda *a, **k: None)
    _inputs(monkeypatch, [answer])
    plan, responses, _, _ = ben_pipeline.run_ben_planning_session(session, relative_path, pipelines.load()["ben_demo"], request="Vertex form.",
                                                                  backends={"planner": planner})
    assert len(responses) == plans and held in plan
