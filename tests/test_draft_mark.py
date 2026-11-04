"""
The mark that an assistant is writing a draft, on its pull request where every
computer reads it (agents/draft_mark.py; team run 3, 2026-11-01): claimed by
the one road and the batch, renewed while the Planner works, removed after.
"""

import datetime

import pytest

from agents import batch as batches
from agents import draft_mark, work
from tests.test_batch import FakeHost, World, host, world  # noqa: F401 - fixtures used by name


class FakePulls:
    """One pull request per branch, as GitHub keeps them; `me` is who this computer's gh is logged in as."""

    def __init__(self, me="ben"):
        self.me, self.bodies, self.edits = me, {}, 0

    def gh(self, args, root):
        if args[:2] == ["api", "user"]:
            return self.me + "\n"
        branch = args[2]
        if branch not in self.bodies:
            raise RuntimeError(f'no pull requests found for branch "{branch}"')
        if args[:2] == ["pr", "view"]:
            import json
            return json.dumps({"body": self.bodies[branch]})
        if args[:2] == ["pr", "edit"]:
            self.bodies[branch] = args[args.index("--body") + 1]
            self.edits += 1
            return ""
        raise AssertionError(args)


@pytest.fixture
def pulls(monkeypatch):
    fake = FakePulls()
    monkeypatch.setattr(draft_mark, "_gh", fake.gh)
    return fake


def _in(minutes):
    return datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=minutes)


def test_a_free_draft_is_claimed_and_its_text_keeps_its_words(pulls):
    pulls.bodies["d"] = "New question: eigenvalues.\n\nCloses #4."
    assert draft_mark.claim("/bank", "d") == ""
    body = pulls.bodies["d"]
    assert body.startswith("New question: eigenvalues.\n\nCloses #4.")
    assert draft_mark.holder(body)[0] == "ben"
    assert draft_mark.kept_line("/bank", "d") in body


def test_a_colleagues_fresh_mark_refuses_in_words_and_an_expired_one_doesnt(pulls):
    pulls.bodies["d"] = "x\n\n" + draft_mark.line_for("ana", _in(15))
    words = draft_mark.claim("/bank", "d")
    assert words.startswith("ana's assistant is writing this draft") and "Nothing was started" in words
    assert pulls.edits == 0

    pulls.bodies["d"] = "x\n\n" + draft_mark.line_for("ana", _in(-1))  # ana's app was closed
    assert draft_mark.claim("/bank", "d") == "" and draft_mark.holder(pulls.bodies["d"])[0] == "ben"


def test_my_own_mark_from_another_conversation_is_mine(pulls):
    pulls.bodies["d"] = draft_mark.line_for("Ben", _in(15))
    assert draft_mark.claim("/bank", "d") == ""


def test_renew_pushes_the_time_on_and_release_removes_only_my_mark(pulls):
    pulls.bodies["d"] = "x"
    draft_mark.claim("/bank", "d")
    first = draft_mark.holder(pulls.bodies["d"])[1]
    draft_mark._held[draft_mark._key("/bank", "d")] = draft_mark.line_for("ben", first)
    draft_mark.renew("/bank", "d")
    assert draft_mark.holder(pulls.bodies["d"])[1] >= first
    draft_mark.release("/bank", "d")
    assert pulls.bodies["d"] == "x" and draft_mark.kept_line("/bank", "d") == ""

    # Taken over by a colleague meanwhile (mine had expired): their mark stays.
    draft_mark.claim("/bank", "d")
    pulls.bodies["d"] = "x\n\n" + draft_mark.line_for("ana", _in(15))
    draft_mark.release("/bank", "d")
    assert draft_mark.holder(pulls.bodies["d"])[0] == "ana"


def test_no_pull_request_or_no_github_never_stops_a_start(pulls):
    assert draft_mark.claim("/bank", "no-pr-yet") == ""
    assert draft_mark.kept_line("/bank", "no-pr-yet") == ""


def test_the_one_road_refuses_a_draft_a_colleagues_assistant_writes_and_starts_nothing(world, host, pulls):
    pulls.bodies["question-edit/eigen"] = "x\n\n" + draft_mark.line_for("ana", _in(15))
    start = work.Start("Bank", "algebra/eigen.xml", "Carry on.", branch="question-edit/eigen")
    with pytest.raises(work.AlreadyWorking, match="ana's assistant is writing this draft"):
        work.start_question(start, host=host)
    assert host.started == [] and batches.store().all() == []


def test_the_one_road_marks_the_draft_and_the_scheduler_removes_the_mark_when_the_planner_stops(world, host, pulls):
    pulls.bodies["question-edit/eigen"] = "x"
    started = work.start_question(work.Start("Bank", "algebra/eigen.xml", "Carry on.", branch="question-edit/eigen"),
                                  host=host)
    assert draft_mark.holder(pulls.bodies["question-edit/eigen"])[0] == "ben"
    assert batches.store().load(started.batch_id).questions[0].mark_at

    host.ended(started.sitting, added=False, outcome="paused")
    batches.tick(started.batch_id, host)
    assert draft_mark.holder(pulls.bodies["question-edit/eigen"]) is None
    assert batches.store().load(started.batch_id).questions[0].mark_at == ""


def test_a_start_that_fails_gives_its_mark_back(world, host, pulls, monkeypatch):
    pulls.bodies["question-edit/eigen"] = "x"

    def broken(start):
        raise RuntimeError("the run host is closing")
    monkeypatch.setattr(host, "start_planner", broken)
    with pytest.raises(RuntimeError):
        work.start_question(work.Start("Bank", "algebra/eigen.xml", "Carry on.", branch="question-edit/eigen"),
                            host=host)
    assert draft_mark.holder(pulls.bodies["question-edit/eigen"]) is None


def test_a_batch_question_a_colleague_writes_waits_with_the_reason_on_its_row(world, host, pulls):
    pulls.bodies["question-edit/q11"] = "x\n\n" + draft_mark.line_for("cai", _in(15))
    pulls.bodies["question-edit/q12"] = "y"
    batch = batches.create("Bank", 10)
    batches.start(batch.id)
    batches.tick(batch.id, host)
    q1, q2 = batches.store().load(batch.id).questions
    assert q1.sitting == "" and q1.problem.startswith("cai's assistant is writing this draft")
    assert q2.sitting and q2.mark_at and draft_mark.holder(pulls.bodies["question-edit/q12"])[0] == "ben"
