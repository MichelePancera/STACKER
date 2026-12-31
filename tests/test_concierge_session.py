"""
agents/concierge_session.py — the interactive Concierge loop.

WHAT CHANGED HERE (2026-07-31): this file used to test a protocol
interpreter. Concierge signalled by writing labelled text blocks, so the
loop had to sniff each reply for three block types, execute whichever it
found, feed the outcome back as a synthetic user turn, re-check the new
reply for another block, and cap that chain — and these tests exercised all
of it, including a regression test for a chained second block being
silently dropped (found live 2026-07-19).

That machinery is gone. A tool result already returns to the model inside
the same turn, so "chaining" is simply several tool calls in one turn, and
the loop's only remaining job is to relay messages and check afterwards
whether a tool ended the stretch. The chaining behaviour is still tested
below — it's a real requirement, live-proven (a tracking issue plus its
first child; an edit then a branch against it) — but as an outcome rather
than as the mechanism that used to deliver it.
"""

import json

import pytest

from agents.concierge_session import describe_concierge_intro, run_concierge_session


@pytest.fixture(autouse=True)
def _every_branch_exists(monkeypatch):
    """These sittings hand off to made-up branch names; the real check asks GitHub (tests/test_concierge.py covers it)."""
    monkeypatch.setattr("agents.concierge.branch_exists_on_origin", lambda branch, bank_root=None: True)


class _Reply:
    """
    The minimum agents/concierge_session.py actually reads off a response:
    its text. Deliberately not the full FakeResponse from conftest — this
    loop never touches token counts or cost, and a fake carrying fields
    nothing reads would imply coverage that isn't here.
    """

    def __init__(self, text):
        self.text = text


class ToolCallingBackend:
    """
    A backend that makes real tool calls, because that is now how Concierge
    decides anything.

    `script` is a list of (tool_calls, reply_text) pairs, one per turn;
    `tool_calls` is a list of (tool_name, tool_input). Each turn invokes the
    executor the session handed in, exactly as a real backend's tool loop
    would, then returns the accompanying prose. Several calls in one turn is
    how a real model chains actions now, so it's how these tests do too.
    """

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        tool_calls, text = self.script.pop(0) if self.script else ([], "")
        executor = kwargs.get("tool_executor")
        for tool_name, tool_input in tool_calls:
            executor(tool_name, tool_input)
        return _Reply(text)


BANK = "bank"  # resolved by the sandboxed fallback bank from conftest


def _new_issue(title, paths=()):
    return ("create_or_use_issue", {
        "bank_name": BANK, "action": "CREATE_NEW", "issue_title": title,
        "issue_body": "body", "new_question_paths": list(paths),
    })


def _bank_name():
    from agents.question_banks import list_known_banks
    return list_known_banks()[0].name


# --- actions execute, and the conversation carries on ------------------------

def test_an_issue_action_is_executed_and_the_sitting_continues(monkeypatch):
    executed = []
    bank = _bank_name()
    backend = ToolCallingBackend([
        ([("create_or_use_issue", {
            "bank_name": bank, "action": "CREATE_NEW",
            "issue_title": "Vector algebra question set", "issue_body": "Tracking issue.",
        })], "Filed it — issue is up."),
        ([("finish_session", {})], "Righto, see you."),
    ])
    typed = iter(["create a vector-algebra issue", "that's me done"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))

    result = run_concierge_session(
        backend, execute_issue_action=lambda p: executed.append(p) or f"created {p.issue_title}",
    )

    assert [p.issue_title for p in executed] == ["Vector algebra question set"]
    assert result.decision is None
    # The conversation kept going after the action, rather than the action
    # ending it — two real turns happened.
    assert len(result.responses) == 2


def test_concierge_turns_never_let_a_fence_swallow_the_conversation(monkeypatch):
    """
    Concierge replies are chat the user reads — decisions travel as tool
    calls, never as a fenced payload — so the backend's
    keep-only-the-last-fence stripping must be off, same as plan_turn's
    (see tests/test_planner.py's twin test and the 2026-09-02 live Planner
    mangling that proved the failure mode).
    """
    backend = ToolCallingBackend([([("finish_session", {})], "Righto, see you.")])
    typed = iter(["that's me done"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))

    run_concierge_session(backend, execute_issue_action=lambda p: "")

    assert backend.calls, "the session must have made at least one real turn"
    assert all(call["strip_code_fence"] is False for call in backend.calls), \
        "a fence quoted mid-conversation must never delete the prose around it"


def test_several_actions_in_one_turn_all_execute(monkeypatch):
    """
    Live 2026-07-19: Concierge legitimately chains — file a tracking issue,
    then, once told its real number, that parent's first child. Under the
    old text-block transport the second block was silently dropped and the
    run sat waiting for a human who was never asked. Now both are simply
    tool calls in one turn.
    """
    executed = []
    bank = _bank_name()
    backend = ToolCallingBackend([
        ([
            ("create_or_use_issue", {
                "bank_name": bank, "action": "CREATE_NEW",
                "issue_title": "Vector algebra question set", "issue_body": "Tracking issue.",
            }),
            ("create_or_use_issue", {
                "bank_name": bank, "action": "CREATE_NEW", "parent_issue_number": 41,
                "issue_title": "Vector magnitude in 3D", "issue_body": "New question.",
                "new_question_paths": ["vector-algebra/vector_magnitude_3d/vector_magnitude_3d.xml"],
            }),
        ], "Parent and child are both created."),
        ([("finish_session", {})], "Bye."),
    ])
    typed = iter(["make a parent and a child", "done"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))

    run_concierge_session(backend, execute_issue_action=lambda p: executed.append(p) or "ok")

    assert [p.issue_title for p in executed] == ["Vector algebra question set", "Vector magnitude in 3D"]
    assert executed[1].issue_parent == "41"
    assert executed[1].branches == [("NEW", "vector-algebra/vector_magnitude_3d/vector_magnitude_3d.xml")]


def test_an_edit_and_an_action_can_chain_in_one_turn(monkeypatch):
    """Retitle an issue, then declare a branch against it — both must run."""
    edited, acted = [], []
    bank = _bank_name()
    backend = ToolCallingBackend([
        ([
            ("edit_issue", {"bank_name": bank, "issue_number": 46, "title": "Author eigenvalue questions (2x2 only)"}),
            ("create_or_use_issue", {
                "bank_name": bank, "action": "USE_EXISTING", "issue_number": 46,
                "new_question_paths": ["linear-algebra/eigenvalues_2x2/eigenvalues_2x2.xml"],
            }),
        ], "Both done."),
        ([("finish_session", {})], "Bye."),
    ])
    typed = iter(["retitle #46 then add the branch", "done"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))

    run_concierge_session(
        backend,
        execute_issue_action=lambda p: acted.append(p) or "branch created",
        execute_issue_edit=lambda p: edited.append(p) or "title updated",
    )

    assert [p.title for p in edited] == ["Author eigenvalue questions (2x2 only)"]
    assert acted[0].branches == [("NEW", "linear-algebra/eigenvalues_2x2/eigenvalues_2x2.xml")]


def test_a_session_without_executors_does_not_crash_on_an_action(monkeypatch):
    """
    A caller that passes neither writer (a read-only mode) must not crash —
    the tool reports that it isn't available and the sitting carries on.
    """
    bank = _bank_name()
    backend = ToolCallingBackend([
        ([("create_or_use_issue", {"bank_name": bank, "action": "CREATE_NEW", "issue_title": "x"})], "Can't do that."),
        ([("finish_session", {})], "Bye."),
    ])
    typed = iter(["create something", "done"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))

    assert run_concierge_session(backend).decision is None


# --- the two session-ending tools -------------------------------------------

def test_starting_work_ends_the_stretch_and_returns_the_decision(monkeypatch):
    bank = _bank_name()
    backend = ToolCallingBackend([
        ([("start_work_on_question", {
            "bank_name": bank,
            "relative_path": "algebra/quadratics/quadratics.xml",
            "resume_branch": "question-edit/abc123",
        })], "Starting on that now."),
    ])
    typed = iter(["yes, let's start on the quadratics one"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))

    result = run_concierge_session(backend)

    assert result.decision is not None
    assert result.decision.relative_path == "algebra/quadratics/quadratics.xml"
    assert result.decision.resume_branch == "question-edit/abc123"
    assert result.decision.mode == "EDIT"


def test_a_request_left_out_of_the_hand_over_is_what_the_person_said(monkeypatch):
    """The Planner asked "What should the question be about?" of somebody who had just said it (T21, 2026-12-29)."""
    monkeypatch.setattr("agents.question_bank.list_question_files", lambda bank_root=None, layout="native": [])
    backend = ToolCallingBackend([([("start_new_question", {"bank_name": _bank_name(), "category": "algebra", "name": "Cube"})], "")])
    typed = iter(["[Interface note: the user is looking at the page 'Overview'.]\n\nThe volume of a cube, with [0, 5] for the side"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))
    assert run_concierge_session(backend).decision.request == "The volume of a cube, with [0, 5] for the side"


def test_a_request_left_out_holds_what_was_said_before_the_question_asked_back(monkeypatch):
    monkeypatch.setattr("agents.question_bank.list_question_files", lambda bank_root=None, layout="native": [])
    backend = ToolCallingBackend([([], "Which category?"), ([("start_new_question", {"bank_name": _bank_name(), "category": "algebra", "name": "Cube"})], "")])
    typed = iter(["The volume of a cube", "algebra, yes go ahead"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))
    assert run_concierge_session(backend).decision.request == "The volume of a cube\nalgebra, yes go ahead"


def test_finishing_returns_no_decision_so_the_caller_stops_looping(monkeypatch):
    backend = ToolCallingBackend([([("finish_session", {})], "Goodbye.")])
    typed = iter(["I'm done for today"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))

    assert run_concierge_session(backend).decision is None


def test_the_handoff_reply_stays_in_the_transcript(monkeypatch):
    """
    The old loop deliberately dropped a decision reply from the history,
    because the reply WAS the raw machine block and showing it back to
    Concierge invited another one. Now the decision travels as a tool call
    and the accompanying text is ordinary prose meant for the user — so it
    belongs in the transcript, and losing it would lose real conversation.
    """
    bank = _bank_name()
    backend = ToolCallingBackend([
        ([("start_work_on_question", {
            "bank_name": bank, "relative_path": "algebra/q/q.xml", "resume_branch": "b",
        })], "Starting on the quadratics question now."),
    ])
    typed = iter(["go"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))

    result = run_concierge_session(backend)

    assert result.conversation_history[-1] == {
        "role": "assistant", "content": "Starting on the quadratics question now.",
    }


def test_the_guide_remembers_what_it_did_and_not_only_what_it_said(monkeypatch):
    """T45, 2026-12-31: a turn after starting two questions it saw no call of its own, and told the teacher it had made that up."""
    from agents import concierge_session
    from agents.concierge_session import _said_by_person, _what_it_did
    told = _what_it_did([("survey_bank", {"bank_name": "B"}, "a long list"), ("write_several", {"name": "Exam"}, "Two are\nbeing written.")])
    assert "write_several" in told and "Two are being written." in told and "survey_bank" not in told
    assert _what_it_did([("read_quiz", {}, "x")]) == ""
    assert _said_by_person("make the exam" + told) == "make the exam", "their words, when they are quoted, stay theirs"

    monkeypatch.setattr(concierge_session, "build_tool_executor",
                        lambda *a, **k: ((lambda name, given: "Saved."), type("O", (), {
                            "decision": None, "batch": None, "finished": False, "sources": [], "decided": lambda self=None: False})()))
    seen = []

    def turn(backend, history, message, tool_executor=None, stop_when=None):
        seen.append([dict(one) for one in history])
        if len(seen) == 2:
            raise KeyboardInterrupt
        tool_executor("save_quiz", {"name": "Exam"})
        return type("R", (), {"text": "It is made."})()
    monkeypatch.setattr(concierge_session, "concierge_turn", turn)
    typed = iter(["make the exam", "is it there?"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))
    with pytest.raises(KeyboardInterrupt):
        run_concierge_session(None)
    assert "save_quiz" in seen[1][0]["content"] and "Saved." in seen[1][0]["content"]


# --- coming back afterwards --------------------------------------------------

def test_an_outcome_note_triggers_a_real_opening_turn(monkeypatch):
    """
    Returning users get an informed greeting rather than silence — the note
    is sent as a real call, keeping this loop the one place a turn is ever
    added to the history. Since 2026-10-01 only for an outcome that comes
    with NO fixed greeting (a crash, a bad path — something the Concierge has
    to explain): see test_a_routine_return_is_greeted_without_a_billed_call.
    """
    backend = ToolCallingBackend([
        ([], "Good — that one's merged. What next?"),
        ([("finish_session", {})], "Bye."),
    ])
    typed = iter(["nothing else"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))

    result = run_concierge_session(backend, conversation_history=[], outcome_note="merged after 2 rounds")

    assert "merged after 2 rounds" in result.conversation_history[0]["content"]
    assert result.conversation_history[1]["content"] == "Good — that one's merged. What next?"


def test_a_routine_return_is_greeted_without_a_billed_call(monkeypatch):
    """
    2026-10-01 (cleanup review item C5): "it's merged, what next?" cost a
    billed call and ~13 s on Grok. A routine outcome now comes with a fixed
    greeting, and the Concierge learns what happened with the user's next
    message — the greeting quoted, since that message usually answers it.
    """
    backend = ToolCallingBackend([([("finish_session", {})], "Bye.")])
    typed = iter(["no, that's all"])

    def _type(prompt=""):
        assert backend.calls == [], "nothing may be billed before the user answers the greeting"
        return next(typed)

    monkeypatch.setattr("builtins.input", _type)

    result = run_concierge_session(
        backend, conversation_history=[], outcome_note="merged after 2 rounds",
        greeting="a.xml is merged. What next?",
    )

    sent = backend.calls[0]["user_message"]
    assert "merged after 2 rounds" in sent
    assert "a.xml is merged. What next?" in sent
    assert sent.endswith("no, that's all"), "the user's own words come last, after the report"
    assert result.conversation_history[0] == {"role": "user", "content": sent}, (
        "the history replays exactly what the Concierge was sent"
    )


def test_a_handoff_with_no_words_alongside_shows_and_keeps_a_fixed_line(monkeypatch):
    """
    The handoff turn now ends at the tool call (no closing-sentence request),
    so the reply can be empty. The fixed line goes into the history too:
    Claude's API rejects an empty assistant message, which would crash the
    Concierge's very next turn when the user comes back.
    """
    bank = _bank_name()
    backend = ToolCallingBackend([
        ([("start_work_on_question", {
            "bank_name": bank, "relative_path": "algebra/q/q.xml", "resume_branch": "b",
        })], ""),
    ])
    typed = iter(["go"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))

    result = run_concierge_session(backend)

    last = result.conversation_history[-1]
    assert last["role"] == "assistant"
    assert "algebra/q/q.xml" in last["content"]
    stop_when = backend.calls[0]["stop_when"]
    assert stop_when is not None and stop_when() is True


def test_the_caller_s_history_is_not_mutated(monkeypatch):
    """The conversation comes back on the result; the list passed in stays untouched."""
    backend = ToolCallingBackend([([("finish_session", {})], "Bye.")])
    typed = iter(["done"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))

    original = [{"role": "user", "content": "earlier"}]
    result = run_concierge_session(backend, conversation_history=original)

    assert original == [{"role": "user", "content": "earlier"}]
    assert len(result.conversation_history) > 1


# --- describe_concierge_intro() (2026-07-19) --------------------------------
#
# Michele's ask: the very first thing Concierge says should already name the
# real configured banks, not a generic "the question bank".

def _write_banks_config(entries):
    import agents.question_banks as question_banks
    with open(question_banks._config_path(), "w", encoding="utf-8") as f:
        json.dump(entries, f)


def test_intro_names_a_single_bank_in_the_singular():
    _write_banks_config([{"name": "Test bank", "path": "/a"}])
    assert "one question bank (Test bank)" in describe_concierge_intro()


def test_intro_lists_every_bank_when_there_are_several():
    _write_banks_config([
        {"name": "Test bank", "path": "/a"},
        {"name": "Linear Algebra STACK TEST", "path": "/b"},
    ])
    assert "2 question banks (Test bank, Linear Algebra STACK TEST)" in describe_concierge_intro()


def test_intro_degrades_gracefully_when_nothing_is_configured(monkeypatch):
    """
    The sitting's first line must not crash a run just because no bank is
    configured yet — that's a real problem, but a tool call that actually
    needs a bank is where it should surface.
    """
    import agents.question_banks as question_banks
    monkeypatch.setattr(question_banks, "load_dotenv", lambda *a, **k: None)
    monkeypatch.delenv("QUESTION_BANK_ROOT", raising=False)
    assert "a question bank" in describe_concierge_intro()


# --- the interface's own navigation requests (2026-09-09) ---------------------
#
# See agents/navigation_request.py. The dev UI's dropdowns send a marked
# message down the same input() channel as a typed reply; this loop must
# hand a Planner-addressed one straight back (no billed call) and turn a
# Concierge-addressed one into the system's own account of the choice.

def test_the_intro_mentions_the_controls_only_when_the_interface_has_them():
    """run_planned_experiment.py shares this text and has no dropdowns — its intro must stay exactly as before."""
    _write_banks_config([{"name": "Test bank", "path": "/a"}])
    plain = describe_concierge_intro()
    with_controls = describe_concierge_intro(interface_controls=True)
    assert "controls above" not in plain
    assert with_controls.startswith(plain)
    assert "controls above this chat" in with_controls
    assert "switch" in with_controls


def test_a_planner_request_is_returned_to_the_router_without_a_billed_call(monkeypatch):
    from agents.navigation_request import NavigationRequest, format_navigation_request

    request = NavigationRequest(bank_name=BANK, relative_path="algebra/roots/roots.xml", agent="planner")
    monkeypatch.setattr("builtins.input", lambda prompt="": format_navigation_request(request))
    backend = ToolCallingBackend([])

    result = run_concierge_session(backend)

    assert result.navigation == request
    assert result.decision is None
    assert backend.calls == [], "going straight to the Planner must not spend a Concierge turn"
    assert result.responses == []


def test_a_concierge_request_reaches_the_model_as_the_systems_own_words(monkeypatch):
    from agents.navigation_request import NAVIGATION_MARKER, NavigationRequest, format_navigation_request

    request = NavigationRequest(bank_name=BANK, relative_path="algebra/roots/roots.xml", agent="concierge")
    monkeypatch.setattr("builtins.input", lambda prompt="": format_navigation_request(request))
    backend = ToolCallingBackend([([("finish_session", {})], "Noted — bye for now.")])

    result = run_concierge_session(backend)

    assert len(backend.calls) == 1
    told = result.conversation_history[-2]
    assert told["role"] == "user"
    assert NAVIGATION_MARKER not in told["content"], "the raw wire form must never reach the model"
    assert "algebra/roots/roots.xml" in told["content"]
    assert "do not ask them to confirm" in told["content"]


def test_what_the_person_attached_rides_into_the_new_issue(monkeypatch):
    """Regression (round of 2026-10-12): a photo's text and a material's name stayed in the
    Concierge's chat, so the Planner, which reads the issue, searched the materials blind."""
    from agents.attachments import image_block, with_images
    from agents.concierge import SOURCES_HEADING
    from agents.materials import material_pointer

    photo = image_block("rotazioni.jpg", "Rotate the triangle 90° clockwise about the point marked ×")
    earlier = material_pointer("private/ESERCIZI.pdf")
    filed = []
    backend = ToolCallingBackend([
        ([("create_or_use_issue", {
            "bank_name": _bank_name(), "action": "CREATE_NEW", "issue_title": "Rotation",
            "issue_body": "A rotation question from the photo.",
            "new_question_paths": ["geometry/rot/rot.xml"],
        })], "Filed."),
        ([("finish_session", {})], "Bye."),
    ])
    typed = iter([with_images("make this a STACK question", [photo]), "that's all"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))

    run_concierge_session(backend, conversation_history=[{"role": "user", "content": earlier},
                                                         {"role": "assistant", "content": "ok"}],
                          execute_issue_action=lambda action: filed.append(action) or "Issue #1 filed.")

    body = filed[0].issue_body
    assert body.startswith("A rotation question from the photo.")
    assert body.index(SOURCES_HEADING) < body.index(earlier) < body.index(photo)


def test_start_now_ends_the_stretch_in_the_turn_that_reserved_the_branch(monkeypatch):
    """Regression (round of 2026-10-12): after reserving the branch the user had asked for, the
    Concierge stopped on "say when you want to start work on it" instead of handing off."""
    from agents.concierge import IssueActionSummary

    backend = ToolCallingBackend([
        ([("create_or_use_issue", {
            "bank_name": _bank_name(), "action": "CREATE_NEW", "issue_title": "Rotation", "issue_body": "b",
            "new_question_paths": ["geometry/rot.xml"], "start_now": True, "user_language": "Italian",
        })], ""),
    ])
    monkeypatch.setattr("builtins.input", lambda prompt="": "fammi una domanda sulle rotazioni, e iniziamo")

    result = run_concierge_session(backend, execute_issue_action=lambda parsed: IssueActionSummary(
        "Issue #9 created.", reserved=[("question-edit/new-question-1", "geometry/rot/rot.xml")], issue_number=9,
    ))

    assert len(result.responses) == 1
    assert result.decision.resume_branch == "question-edit/new-question-1"
    assert result.decision.relative_path == "geometry/rot/rot.xml"
    assert result.decision.user_language == "Italian"
    assert "geometry/rot/rot.xml" in result.conversation_history[-1]["content"]  # the fixed handoff line
