"""
The one road (issue #46, docs/one_road.md): agents/work.py starts every
question's Planner, in the item that holds the question or in one of its own,
and the batch's scheduler follows both kinds the same way.
"""

import pytest

from agents import batch as batches
from agents import work
from tests.test_batch import FakeHost, World, host, world  # noqa: F401 - fixtures used by name


def _start(**given):
    fields = {"bank_name": "Bank", "path": "algebra/eigen.xml", "first_message": "A 2x2 eigenvalue question."}
    return work.Start(**{**fields, **given})


def test_a_question_started_on_its_own_is_an_item_of_one_with_no_batch_rules(world, host):
    joined = []
    started = work.start_question(_start(before_start=joined.append), host=host)

    item = batches.store().load(started.batch_id)
    assert item.single and item.state == batches.RUNNING and item.issue == 0  # no issue needed (condition 2)
    assert started.sitting == "s1" and joined == ["s1"]  # in its conversation before its first message
    first = host.started[0]
    assert first.sender == "person"  # the person's words (condition 3)
    assert first.branch == ""  # a new question: its Planner's first step makes the draft
    # Not a batch: no batch page, list or request sees it.
    assert batches.store().batches() == [] and batches.store().for_issue("Bank", 0) is None


def test_the_scheduler_follows_it_learns_its_draft_and_ends_it_without_closing_anything(world, host):
    started = work.start_question(_start(), host=host)
    view = host.views[started.sitting]
    view["conversation"]["question"] = {"relative_path": "algebra/eigen_2.xml", "branch_name": "question-edit/eigen"}
    host.plan_drafted(started.sitting)
    host.plan_locked(started.sitting)
    host.reviewed(started.sitting)
    batches.tick(started.batch_id, host)

    item = batches.store().load(started.batch_id)
    q = item.questions[0]
    assert (q.branch, q.path) == ("question-edit/eigen", "algebra/eigen_2.xml")
    assert q.locked_plan == "GOAL: locked plan"
    assert item.cross_check_due == ""  # no orchestrator for one question (condition 1)
    assert host.built == []  # Build it is pressed in its own conversation, never sent by the scheduler

    host.ended(started.sitting)
    batches.tick(started.batch_id, host)
    item = batches.store().load(started.batch_id)
    assert item.state == batches.DONE and item.questions[0].outcome == batches.ADDED
    assert world.edits == []  # its PR closes its issue; the scheduler closes nothing


def test_a_draft_whose_planner_works_is_refused_and_one_whose_planner_ended_starts_again_in_its_item(world, host):
    first = work.start_question(_start(branch="question-edit/eigen"), host=host)
    with pytest.raises(work.AlreadyWorking, match="already working on this draft"):
        work.start_question(_start(branch="question-edit/eigen"), host=host)
    assert len(host.started) == 1

    # The sitting its conversation is replacing doesn't count: it is being stopped.
    host.ended(first.sitting, added=False, outcome="paused")
    batches.tick(first.batch_id, host)
    again = work.start_question(_start(branch="question-edit/eigen", first_message="Carry on."), host=host)
    assert again.batch_id == first.batch_id and again.sitting == "s2"
    q = batches.store().load(first.batch_id).questions[0]
    assert q.outcome == "" and q.sitting == "s2"
    assert batches.store().load(first.batch_id).state == batches.RUNNING


def test_the_conversation_being_replaced_is_not_in_the_way(world, host):
    first = work.start_question(_start(branch="question-edit/eigen"), host=host)
    again = work.start_question(_start(branch="question-edit/eigen", replacing=first.sitting), host=host)
    assert again.batch_id == first.batch_id and again.sitting == "s2"


def test_a_batchs_question_is_refused_while_its_planner_works_and_started_again_in_the_batch_after(world, host):
    batch = batches.create("Bank", 10)
    batches.start(batch.id)
    batches.tick(batch.id, host)
    q1 = batches.store().load(batch.id).questions[0]

    with pytest.raises(work.AlreadyWorking, match="question 1 of the batch for issue #10"):
        work.start_question(_start(branch=q1.branch, issue=11), host=host)
    with pytest.raises(work.AlreadyWorking, match="question 1 of the batch"):
        work.check("Bank", issue=11, host=host)  # Start working on this: no second draft (issue #44)

    host.ended(q1.sitting, added=False, outcome="paused")
    batches.tick(batch.id, host)
    assert work.check("Bank", issue=11, host=host) == {"branch": q1.branch, "path": q1.path}
    again = work.start_question(_start(branch=q1.branch, path=q1.path, issue=11), host=host)
    assert again.batch_id == batch.id and again.position == 1
    assert len(batches.store().all()) == 1  # no item of one beside the batch


def test_a_question_the_batch_has_not_started_yet_is_left_to_the_batch(world, host, monkeypatch):
    monkeypatch.setattr(batches, "max_runs", lambda: 1)
    batch = batches.create("Bank", 10)
    batches.start(batch.id)
    batches.tick(batch.id, host)
    with pytest.raises(work.AlreadyWorking, match="question 2 of the batch for issue #10, which starts it"):
        work.check("Bank", issue=12, host=host)
    assert work.check("Bank", issue=99, host=host) is None  # nobody holds it


def test_a_batch_takes_over_the_conversation_already_on_its_question_instead_of_a_second_planner(world, host,
                                                                                               monkeypatch):
    from agents import question_bank
    alone = work.start_question(_start(branch="question-edit/q11", path="algebra/q11.xml", issue=11), host=host)
    monkeypatch.setattr(question_bank, "view_issue", lambda number, bank_root=None: {
        "branches": [{"branch": f"question-edit/q{number}", "pr_url": ""}] if number == 11 else []})
    monkeypatch.setattr(question_bank, "questions_changed_on_branch",
                        lambda branch, bank_root=None, layout="native": ["algebra/q11.xml"])

    batch = batches.create("Bank", 10)
    batches.start(batch.id)
    batches.tick(batch.id, host)

    q1 = batches.store().load(batch.id).questions[0]
    assert q1.sitting == alone.sitting  # the person's conversation, now the batch's
    assert [s.path for s in host.started].count("algebra/q11.xml") == 1  # no second Planner on it
    with pytest.raises(KeyError):
        batches.store().load(alone.batch_id)  # the item of one is gone: the batch holds it
    assert batches.view(batch.id, host)["questions"][0]["stage"] != batches.WAITING


def test_a_start_that_fails_leaves_no_item_behind(world, host, monkeypatch):
    def broken(start):
        raise RuntimeError("the run host is closing")
    monkeypatch.setattr(host, "start_planner", broken)
    with pytest.raises(RuntimeError):
        work.start_question(_start(), host=host)
    assert batches.store().all() == []


def test_without_the_app_nothing_starts(world):
    batches.use_planner_host(None)
    with pytest.raises(RuntimeError, match="only in the app"):
        work.start_question(_start())


def test_after_a_restart_an_item_of_one_ends_stopped_and_carry_on_starts_it_again_in_it(world, host):
    from webapp.server.batch_routes import notice_batches_after_a_restart
    first = work.start_question(_start(branch="question-edit/eigen"), host=host)
    notice_batches_after_a_restart()
    item = batches.store().load(first.batch_id)
    assert item.state == batches.ENDED and item.questions[0].outcome == batches.STOPPED  # no page to resume it on

    batches.use_planner_host(FakeHost())  # the new process: the old sitting is gone
    again = work.start_question(_start(branch="question-edit/eigen", first_message="Carry on."),
                                host=batches.planner_host())
    assert again.batch_id == first.batch_id
    assert batches.store().load(first.batch_id).state == batches.RUNNING


# --- Make the question: straight to the finished draft (Michele, 2026-12-28) --------------------------


def test_make_the_question_builds_its_plan_and_answers_its_planner_once_without_the_person(world, host):
    started = work.start_question(_start(go_on=True), host=host)
    host.asked(started.sitting)
    batches.tick(started.batch_id, host)
    batches.tick(started.batch_id, host)
    assert host.answered == [(started.sitting, batches.YOU_DECIDE)]
    host.asked(started.sitting)
    batches.tick(started.batch_id, host)
    assert len(host.answered) == 1, "asked again all the same: it waits for the person"
    host.plan_drafted(started.sitting)
    batches.tick(started.batch_id, host)
    assert host.built == [started.sitting]


def test_once_the_person_writes_to_it_the_plan_is_theirs_to_build(world, host):
    started = work.start_question(_start(go_on=True), host=host)
    host.views[started.sitting]["person_commands"] = 1
    host.plan_drafted(started.sitting)
    batches.tick(started.batch_id, host)
    assert host.built == []


def test_a_question_on_its_own_takes_the_name_its_planner_gives_it(world, host):
    started = work.start_question(_start(title="students solve ax+b=c with small random"), host=host)
    host.views[started.sitting]["conversation"].update(question={"relative_path": "a.xml", "branch_name": "question-edit/a"})
    batches.tick(started.batch_id, host)
    assert batches.title_of_draft("question-edit/a") == "", "the start of the request is not a name"
    host.views[started.sitting]["conversation"]["name"] = "Solve ax + b = c"
    batches.tick(started.batch_id, host)
    assert batches.title_of_draft("question-edit/a") == "Solve ax + b = c"


def test_while_it_goes_on_by_itself_nothing_says_it_waits_for_the_person():
    from webapp.server.run_host import conversation_state
    said = {"event": "message", "agent": "user", "message": "A question on ax+b=c"}
    records = [{"event": "question_preview", "agent": "planner", "relative_path": "a.xml", "branch_name": "b"},
               {"event": "goes_on", "agent": "pipeline"}, said]
    asked = {"event": "message", "agent": "planner", "message": "Which level?"}
    state = lambda more: conversation_state(records + more)["on_its_own"]
    assert state([asked]), "the app answers it"
    assert not state([asked, {"event": "batch_went_on", "agent": "pipeline"}, asked]), "asked again: the person answers"
    assert not state([asked, said]), "the person writes to it: it is theirs"
    assert not conversation_state(records[:1] + [said, asked])["on_its_own"], "Show me the plan first"


def test_between_its_builds_nothing_says_it_waits_for_the_person_until_the_last():
    from webapp.server.run_host import conversation_state
    def state(says, build=1):
        return conversation_state([
            {"event": "question_preview", "agent": "planner", "relative_path": "a.xml", "branch_name": "b"},
            {"event": "goes_on", "agent": "pipeline"},
            {"event": "message", "agent": "user", "message": "A question on ax+b=c"},
            {"event": "review_ready", "agent": "pipeline", "round": build, "build_passed": True, "relative_path": "a.xml",
             "observations": [], "findings": []},
            {"event": "message", "agent": "planner", "message": says}])["on_its_own"]
    assert state("The hint is wrong.\n\nSuggested decision: REJECT"), "it goes back to be fixed by itself"
    assert not state("All good.\n\nSuggested decision: APPROVE")
    assert not state("The hint is wrong.\n\nSuggested decision: REJECT", build=batches.MAX_BUILDS_ALONE), \
        "enough builds: the person decides"
