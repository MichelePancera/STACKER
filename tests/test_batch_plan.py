"""
A batch's own plan, the documents it works from, and the Coordinator's check of the plans while they are
made (agents/batch.py, agents/orchestrator.py; Michele, 2026-11-26): the plan saved in the request and the
batch, approved by the person as the version they saw, read by every Planner (its shared part and its own
row); the check due once every running Planner's plan is ready, run in the Coordinator's chat when it is
open and by itself when not, capped; its changes sent to a Planner, or kept for the person when the person
is talking to it, switched the changes off, or the Coordinator already sent its share.
"""

import time

import pytest

from agents import batch as batches, orchestrator
from tests.test_batch import FakeHost, World, _running_batch, world, host, talk  # noqa: F401 - fixtures

PLAN = """\
Level: first year. Matrices are capital letters; vectors bold lower case.

Q1 Eigenvalues of a 2x2
Aim: the characteristic polynomial, integer eigenvalues.
Source: private/unit8.pdf, pages 3-4

Q2 Eigenvectors
Aim: one eigenvector for each eigenvalue of Q1's kind of matrix.
"""


def test_a_plan_splits_into_its_shared_part_and_one_row_per_question():
    shared, rows = batches.plan_parts(PLAN)
    assert shared.startswith("Level: first year") and set(rows) == {1, 2}
    assert rows[1].startswith("Q1 Eigenvalues") and "Q2" not in rows[1]
    assert batches.plan_sources(rows[1]) == ["private/unit8.pdf, pages 3-4"]
    assert batches.plan_parts("Only shared words.") == ("Only shared words.", {})
    assert set(batches.plan_parts("## Q1 A\nx\n**Q2** B\ny")[1]) == {1, 2}  # headings and bold count too


def test_the_plan_goes_in_the_request_in_place_of_the_brief_and_the_person_approves_the_version_they_saw(world):
    batch = batches.create("Bank", 10)
    batches.save_brief(batch.id, "Matrices in bold capitals.")
    saved = batches.save_batch_plan(batch.id, PLAN, by="coordinator")
    body = world.requests[10]["body"]
    assert batches.PLAN_START in body and batches.BRIEF_START not in body, "the plan replaces the brief"
    assert "Q1 Eigenvalues" in body and saved.plan_version == 1 and not batches.plan_approved_now(saved)
    # Start waits for the person's approval of the plan as it is.
    with pytest.raises(ValueError, match="waits for the person's approval"):
        batches.start(batch.id)
    assert "The batch plan waits for your approval before the batch starts." in batches.view(batch.id)["needs"]
    # The person edits it: onto the version they opened, and an old one is refused.
    edited = batches.save_batch_plan(batch.id, PLAN + "\nShared notation: lambda.", by="person", seen_version=1)
    assert edited.plan_version == 2 and edited.plan_by == "person"
    with pytest.raises(ValueError, match="changed since you opened it"):
        batches.save_batch_plan(batch.id, "Another.", by="person", seen_version=1)
    # Said in the page's words, never "saved by the person" (tester, 2026-12-04).
    with pytest.raises(ValueError, match=r"changed since you saw it: it is version 2 now, yours\."):
        batches.approve_batch_plan(batch.id, 1)
    assert batches.plan_approved_now(batches.approve_batch_plan(batch.id, 2))
    assert batches.view(batch.id)["batch_plan"]["approved"] is True
    batches.start(batch.id)  # approved as it is now: it starts
    # An edit after the approval undoes it, as for a question's plan.
    assert not batches.plan_approved_now(batches.save_batch_plan(batch.id, PLAN, by="coordinator"))
    assert batches.view(batch.id)["batch_plan"]["asks_approval"] is True


def test_a_batch_that_goes_on_by_itself_never_asks_to_approve_the_plan_its_coordinator_writes(world):
    """Two of three questions were in the bank and the page still asked it (2026-12-28)."""
    batch = batches.create("Bank", 10)
    batches.start(batch.id, go_on=True)
    batches.save_batch_plan(batch.id, PLAN, by="coordinator")
    assert batches.view(batch.id)["batch_plan"]["asks_approval"] is False
    assert not any("batch plan" in need for need in batches.view(batch.id)["needs"])
    batches.set_go_on(batch.id, False)  # they take the reins again: the plan waits for them
    assert batches.view(batch.id)["batch_plan"]["asks_approval"] is True


def test_every_planner_starts_with_the_shared_part_its_own_row_and_the_documents(world, host, monkeypatch):
    from types import SimpleNamespace
    from agents import materials
    monkeypatch.setattr(materials, "find_material",
                        lambda name, root, fetch=False: SimpleNamespace(name="private/unit8.pdf"))
    batch = batches.create("Bank", 10)
    batches.save_batch_plan(batch.id, PLAN)
    batches.approve_batch_plan(batch.id, 1)
    batches.set_sources(batch.id, ["private/unit8.pdf"])
    batches.start(batch.id)
    batches.tick(batch.id, host)
    first, second = host.started[0].first, host.started[1].first
    assert "Level: first year" in first and "Q1 Eigenvalues" in first and "Q2 Eigenvectors" not in first
    assert "Q2 Eigenvectors" in second and "Q1 Eigenvalues of a 2x2\nAim" not in second
    assert "private/unit8.pdf" in first and "read_material" in first


def test_a_source_that_isnt_a_material_is_refused_in_words(world, monkeypatch):
    from agents import materials

    def refuse(name, root, fetch=False):
        raise materials.MaterialRefused(f"There is no material called '{name}'.")
    monkeypatch.setattr(materials, "find_material", refuse)
    batch = batches.create("Bank", 10)
    with pytest.raises(ValueError, match="no material called 'nope.pdf'"):
        batches.set_sources(batch.id, ["nope.pdf"])


# --- The Coordinator's check of the plans -------------------------------------------------------------


@pytest.fixture
def checks(monkeypatch):
    """The automatic checks on, the check itself a stand-in that records what it was given."""
    monkeypatch.setattr(batches, "AUTOMATIC_CHECKS", True)
    ran = []

    def check(batch_id):
        ran.append(batches.plan_check_material(batch_id))
        return "The plans fit."
    monkeypatch.setattr(batches, "_check_runner", check)
    return ran


def _until(condition, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return False


def test_the_check_runs_once_every_running_plan_is_ready_by_itself_when_no_chat_is_open(world, host, checks):
    batch_id = _running_batch(world, host)
    host.plan_drafted("s1")
    batches.tick(batch_id, host)
    assert checks == [], "question 2's Planner is still planning"
    host.plan_drafted("s2")
    batches.tick(batch_id, host)
    assert _until(lambda: checks), "every running plan is ready: the check runs"
    assert "Q1" in checks[0] and "GOAL: draft" in checks[0]
    assert _until(lambda: batches.store().load(batch_id).plan_checks == 1)
    batches.tick(batch_id, host)
    time.sleep(0.1)
    assert len(checks) == 1, "the same plans aren't checked twice"
    assert batches.view(batch_id, host)["coordination"][-1]["text"] == "The plans fit."
    # A plan saved again is a new set of plans: checked again.
    host.plan_drafted("s1")
    batches.tick(batch_id, host)
    assert _until(lambda: len(checks) == 2)


def test_with_its_chat_open_the_check_is_a_turn_there(world, host, checks, talk):
    batch_id = _running_batch(world, host)
    talk(batch_id)
    host.plan_drafted("s1")
    host.plan_drafted("s2")
    batches.tick(batch_id, host)
    assert host.told and host.told[0].startswith("[PLANS]") and checks == []
    # The chat shows the plan check's line, not the final reviews' (tester, 2026-12-04: "Every question's final
    # review is in" showed while both questions only had plans).
    assert host.told_lines[0] == batches.PLAN_CHECK_LINE


def test_the_person_can_switch_the_check_off_and_the_checks_are_capped(world, host, checks):
    batch_id = _running_batch(world, host)
    batches.set_auto_coordinate(batch_id, False)
    host.plan_drafted("s1")
    host.plan_drafted("s2")
    batches.tick(batch_id, host)
    time.sleep(0.1)
    assert checks == []
    batches.set_auto_coordinate(batch_id, True)

    def at_the_cap(b):
        b.plan_checks = batches.PLAN_CHECKS_PER_QUESTION * len(b.questions)
    batches.store().update(batch_id, at_the_cap)
    batches.tick(batch_id, host)
    time.sleep(0.1)
    assert checks == [], "capped: no loop with nobody in it runs for ever"


def test_a_change_goes_to_the_planner_or_is_kept_for_the_person(world, host):
    batch_id = _running_batch(world, host)
    host.plan_drafted("s1")
    said = batches.send_changes(batch_id, 1, "Use capital letters for matrices.", host)
    assert said.startswith("Sent") and host.sent[-1][0] == "s1" and "capital letters" in host.sent[-1][1]
    assert batches.store().load(batch_id).question(1).auto_changes == 1
    second = batches.send_changes(batch_id, 1, "And lambda for eigenvalues.", host)
    assert second.startswith("Sent") and batches.store().load(batch_id).question(1).auto_changes == 2, second
    kept = batches.send_changes(batch_id, 1, "A third.", host)
    assert kept.startswith("Not sent") and "already sent" in kept, "two by itself, then the person's"
    assert batches.store().load(batch_id).question(1).suggested == "A third."
    # The person talking to a Planner: kept for them.
    host.views["s2"]["person_commands"] = 1
    host.plan_drafted("s2")
    assert "the person is talking to its Planner" in batches.send_changes(batch_id, 2, "Bold vectors.", host)
    log = [line["text"] for line in batches.view(batch_id, host)["coordination"]]
    assert any(line.startswith("Q1: sent to its Planner") for line in log)
    assert any("kept for you to send" in line for line in log)


def test_the_coordinators_check_with_nobody_there_has_only_reading_and_sending_tools(world, host, monkeypatch):
    batch_id = _running_batch(world, host)
    host.plan_drafted("s1")
    seen = {}

    class Backend:
        def generate(self, **kwargs):
            seen.update(kwargs)
            refused = kwargs["tool_executor"]("abandon_batch", {"delete_drafts": True, "close_issues": True})
            seen["refused"] = refused
            from agents.backend import AgentResponse
            return AgentResponse(text="Q1 fits.", model="m", input_tokens=0, output_tokens=0)

    said = orchestrator.run_plan_check(batch_id, backend=Backend())
    assert said == "Q1 fits." and seen["user_message"].startswith("[PLANS]")
    assert {t["name"] for t in seen["tools"]} == set(orchestrator.AUTOMATIC_TOOLS)
    assert seen["refused"].startswith("Error: with nobody in the conversation")
    assert batches.store().load(batch_id).state == batches.RUNNING, "nothing abandoned"


def test_the_coordinator_reads_a_planners_whole_conversation_when_it_asks(world, host):
    batch_id = _running_batch(world, host)
    view = host.views["s1"]
    view["records"] += [{"event": "message", "agent": "user", "message": "Keep it to integers."},
                        {"event": "message", "agent": "planner", "message": "Integer eigenvalues, then."},
                        {"event": "orchestrator_message", "agent": "orchestrator", "message": "Capitals, please."}]
    whole = batches.planner_summary(batch_id, 1, host, whole=True)
    assert "The person: Keep it to integers." in whole and "You (the Coordinator): Capitals, please." in whole
    assert "The conversation:" not in batches.planner_summary(batch_id, 1, host)


def test_approving_the_plan_tells_the_coordinators_open_chat_so_the_person_needn_t(world, host, talk):
    # Michele, 2026-12-03: "when i push the approve button i dont want to have to tell the chat".
    batch = batches.create("Bank", 10)
    batches.save_batch_plan(batch.id, PLAN)
    talk(batch.id)
    batches.approve_batch_plan(batch.id, 1)
    assert len(host.told) == 1 and host.told[0].startswith("[BATCH PLAN APPROVED]")
    assert "version 1" in host.told[0] and "not a yes to start_batch" in host.told[0]
    assert batches.store().load(batch.id).plan_approval_untold == 0


def test_an_approval_its_chat_was_busy_for_is_told_at_a_tick_once_it_waits(world, host, talk):
    batch = batches.create("Bank", 10)
    batches.save_batch_plan(batch.id, PLAN)
    talk(batch.id)
    host.busy = True  # the Coordinator is taking a turn
    batches.approve_batch_plan(batch.id, 1)
    assert host.told == [] and batches.store().load(batch.id).plan_approval_untold == 1
    batches.tick(batch.id, host)
    assert host.told == [], "still busy: still kept"
    host.busy = False
    batches.tick(batch.id, host)
    assert len(host.told) == 1 and batches.store().load(batch.id).plan_approval_untold == 0
    batches.tick(batch.id, host)
    assert len(host.told) == 1, "told once"


def test_no_open_chat_keeps_nothing_and_an_edit_drops_an_approval_still_to_tell(world, host, talk):
    batch = batches.create("Bank", 10)
    batches.save_batch_plan(batch.id, PLAN)
    batches.approve_batch_plan(batch.id, 1)  # no chat open: the next talk opens with the plan and its approval
    assert host.told == [] and batches.store().load(batch.id).plan_approval_untold == 0
    talk(batch.id)
    host.busy = True
    batches.save_batch_plan(batch.id, PLAN + "\nMore.", by="person", seen_version=1)
    batches.approve_batch_plan(batch.id, 2)
    assert batches.store().load(batch.id).plan_approval_untold == 2
    batches.save_batch_plan(batch.id, PLAN, by="coordinator")  # undoes the approval
    host.busy = False
    batches.tick(batch.id, host)
    assert host.told == [] and batches.store().load(batch.id).plan_approval_untold == 0
