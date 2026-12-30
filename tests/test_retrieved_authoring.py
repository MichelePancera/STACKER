"""
agents/retrieved_authoring.py — the build phase (2026-07-31).

What's worth pinning here is the WIRING, not the quality of anything either
agent produces (that stays live-test territory, as always): that the
Retriever runs before the Author and its sheets actually reach the Author's
message, that a failure re-runs the Retriever in FIX mode rather than only
re-prompting the Author, that the phase touches no git at all, and that the
Author's on/off switch still means something sensible now that there is no
second agent behind it.
"""

from agents.agent_settings import live_settings
from agents.author_fields import FIELDS_FORMAT_EXAMPLE
from agents.authoring_loop import RoundFailure
from agents.reference_cache import ReferenceCache
from agents.retrieved_authoring import BuildResult, build_question, summarize_build_result
from agents.stack_api_client import StackApiCheckResult
from tests.conftest import FakeResponse

# A real path from the cheat-sheet corpus — the fake makes real select_sheets
# tool calls (that is how the retriever answers since 2026-08-11), and the
# paste step reads the actual sheet content off disk.
_REAL_SHEET = "Authoring/Answer_Tests/Grading_recipes.md"


class _ScriptedBackend:
    """
    One backend for both agents, replying by agent_label so a single fake can
    play the whole phase. A retriever "reply" is a LIST OF PATHS, delivered by
    actually invoking the select_sheets executor the call handed in — mirroring
    tests/test_planning_session.py's tool-calling fake — or None for a model
    that never calls the tool at all. Author replies stay plain text.
    """

    def __init__(self, retriever_replies, author_replies):
        self.retriever_replies = list(retriever_replies)
        self.author_replies = list(author_replies)
        self.calls = []

    def generate(self, **kwargs):
        label = kwargs.get("agent_label", "fake")
        self.calls.append(kwargs)
        if label == "retriever":
            selection = self.retriever_replies.pop(0)
            if selection is not None:
                kwargs["tool_executor"]("select_sheets", {"paths": selection})
            return FakeResponse(text="", agent_label=label)
        return FakeResponse(text=self.author_replies.pop(0), agent_label=label)


class _PassingApi:
    def __init__(self):
        self.calls = 0

    def check_question(self, xml):
        self.calls += 1
        return StackApiCheckResult(passed=True, messages=["ok"])


class _FailThenPassApi:
    def __init__(self):
        self.calls = 0

    def check_question(self, xml):
        self.calls += 1
        if self.calls == 1:
            return StackApiCheckResult(passed=False, messages=["synthetic failure: TANS is undefined"])
        return StackApiCheckResult(passed=True, messages=["ok"])


def _author_calls(backend):
    return [c for c in backend.calls if c.get("agent_label") == "author"]


def _retriever_calls(backend):
    return [c for c in backend.calls if c.get("agent_label") == "retriever"]


def test_the_retriever_runs_first_and_its_sheets_reach_the_author():
    """
    The whole point of the phase: the Author is not left to discover what it
    needs with a tool round-trip, it is handed the sheets up front (Michele's
    "paste + tool fallback", 2026-07-30). If the paste ever silently stopped
    happening, every build would still pass this suite while quietly running
    without the gotcha sheets it was supposed to have.

    Since 2026-08-10 the sheets arrive in the system prompt's tail block
    rather than the user message — see agents/question_editor.py's "SECOND
    SYSTEM BLOCK" section for the measured cache reasoning.
    """
    backend = _ScriptedBackend([[_REAL_SHEET]], [FIELDS_FORMAT_EXAMPLE])
    result = build_question(
        backend, "a plan", question_title="Q", stack_api_client=_PassingApi(),
    )

    assert result.succeeded is True
    assert result.selected_references == [_REAL_SHEET]
    assert _retriever_calls(backend), "the retriever must be called before the author"
    sent_to_author = _author_calls(backend)[0]["system_prompt_tail"]
    assert _REAL_SHEET in sent_to_author
    # Not just the path — the sheet's actual content has to be in there.
    assert len(sent_to_author) > len(_REAL_SHEET) + 500


def test_a_test_the_plan_names_has_its_entry_in_the_task_and_not_twice():
    """
    2026-10-21: the Int entry's constant was in the pasted sheets and missed.
    A test the plan's ANSWER TESTS names has its sheet entry in the task, next
    to the plan, and the pasted sheet points there instead of repeating it.
    """
    plan = "GOAL: factorise.\n\nANSWER TESTS (negotiable):\n- (a) FacForm on x.\n\nFEEDBACK:\n- none\n"
    backend = _ScriptedBackend([["Authoring/Answer_Tests/Form.md"]], [FIELDS_FORMAT_EXAMPLE])
    build_question(backend, plan, question_title="Q", stack_api_client=_PassingApi())

    author_call = _author_calls(backend)[0]
    assert "- **FacForm** — equivalent and factored" in author_call["user_message"]
    assert "- **FacForm** — equivalent and factored" not in author_call["system_prompt_tail"]
    assert "- **FacForm**: its entry is in the task, next to the plan." in author_call["system_prompt_tail"]
    assert "- **PartFrac** —" in author_call["system_prompt_tail"], "the tests the plan doesn't name stay in the sheet"


def test_selecting_nothing_is_a_valid_outcome_and_still_builds():
    """"(none)" is an explicitly correct retriever answer for a question with no STACK-specific traps — it must not stall or fail the phase."""
    backend = _ScriptedBackend([[]], [FIELDS_FORMAT_EXAMPLE])
    result = build_question(backend, "a plan", question_title="Q", stack_api_client=_PassingApi())

    assert result.succeeded is True
    assert result.selected_references == []


def test_a_failure_re_runs_the_retriever_in_fix_mode_not_just_the_author():
    """
    Michele's explicit design call (2026-07-30): on a failure it is not only
    the Author that tries again, it's the CHOICE of what the Author is
    reading. The second retriever call must see the fields that failed and
    the engine's own complaint — without them it would just re-reason from
    the plan and hand back the same sheets that already weren't enough.
    """
    backend = _ScriptedBackend(
        [[], [_REAL_SHEET]],
        [FIELDS_FORMAT_EXAMPLE, FIELDS_FORMAT_EXAMPLE],
    )
    result = build_question(backend, "a plan", question_title="Q", stack_api_client=_FailThenPassApi())

    assert result.succeeded is True
    assert result.rounds_used == 2
    retriever_calls = _retriever_calls(backend)
    assert len(retriever_calls) == 2
    fix_message = retriever_calls[1]["user_message"]
    assert "STACK-API FEEDBACK" in fix_message
    assert "TANS is undefined" in fix_message
    assert "AUTHORED FIELDS" in fix_message
    # And the re-picked sheet actually reaches the author's retry: in the
    # retry message since 2026-10-21, so round 1's tail stays cached.
    assert _REAL_SHEET in _author_calls(backend)[1]["user_message"]


# === Planner's cheat-sheet suggestions, added 2026-07-31 ======================
#
# Planner names sheets in its REFERENCE POINTERS; they ride in on the reference
# cache and are handed to the Retriever as a hint. Two behaviours to pin: they
# arrive in planning mode, and they are deliberately NOT repeated in fix mode.

def test_planner_suggested_sheets_reach_the_retriever_in_planning_mode():
    cache = ReferenceCache(recommended_paths=[_REAL_SHEET])
    backend = _ScriptedBackend([[_REAL_SHEET]], [FIELDS_FORMAT_EXAMPLE])
    build_question(
        backend, "a plan", question_title="Q",
        stack_api_client=_PassingApi(), reference_cache=cache,
    )
    sent = _retriever_calls(backend)[0]["user_message"]
    assert "SHEETS THE PLANNER SUGGESTED" in sent
    assert _REAL_SHEET in sent


def test_planner_suggestions_are_not_repeated_once_a_build_has_actually_failed():
    """
    Fix mode has better evidence than a pointer written before any code
    existed — the engine's own complaint about real fields. Re-sending the
    planning-time suggestion would pull the re-selection back toward the plan
    and away from the failure, which is the exact thing fix mode exists to
    avoid (see test_a_failure_re_runs_the_retriever_in_fix_mode_not_just_the_author).
    """
    cache = ReferenceCache(recommended_paths=[_REAL_SHEET])
    backend = _ScriptedBackend(
        [[_REAL_SHEET], [_REAL_SHEET]],
        [FIELDS_FORMAT_EXAMPLE, FIELDS_FORMAT_EXAMPLE],
    )
    build_question(
        backend, "a plan", question_title="Q",
        stack_api_client=_FailThenPassApi(), reference_cache=cache,
    )
    fix_message = _retriever_calls(backend)[1]["user_message"]
    assert "SHEETS THE PLANNER SUGGESTED" not in fix_message
    assert "STACK-API FEEDBACK" in fix_message


def test_a_recommended_on_demand_doc_does_not_become_a_bogus_sheet_suggestion():
    """
    Planner writes both kinds into one list. An on-demand path must stay with
    the Author's own reference material, not be offered to the Retriever as a
    sheet it cannot resolve.
    """
    cache = ReferenceCache(recommended_paths=["stack-docs/Specialist_tools/JSXGraph/Binding.md"])
    backend = _ScriptedBackend([[]], [FIELDS_FORMAT_EXAMPLE])
    build_question(
        backend, "a plan", question_title="Q",
        stack_api_client=_PassingApi(), reference_cache=cache,
    )
    assert "SHEETS THE PLANNER SUGGESTED" not in _retriever_calls(backend)[0]["user_message"]


def test_every_call_from_both_agents_lands_in_responses_for_costing():
    """
    agents/pricing.py totals a run from these; a retriever call missing from
    the list is real money the session report silently doesn't mention (see
    the standing "always report costs" rule).
    """
    backend = _ScriptedBackend(
        [[], []],
        [FIELDS_FORMAT_EXAMPLE, FIELDS_FORMAT_EXAMPLE],
    )
    result = build_question(backend, "a plan", question_title="Q", stack_api_client=_FailThenPassApi())

    labels = [r.agent_label for r in result.responses]
    assert labels.count("retriever") == 2
    assert labels.count("author") == 2


def test_a_failing_build_reports_author_failed_rather_than_the_loops_own_wording():
    """
    "exhausted_rounds" is the inner loop's own vocabulary; at this layer the
    fact worth reporting to Planner and the user is that the AUTHOR didn't
    get there. Everything more specific (api_unreachable, stuck_error) keeps
    its own name, since those say something the generic word doesn't.
    """
    class _FailsDifferentlyEveryTime:
        """
        A DIFFERENT message each round on purpose: an identical one twice
        running trips the loop's own "stuck_error" early stop (see
        agents/authoring_loop.py), which is a different outcome from simply
        running out of rounds and is asserted separately.
        """

        def __init__(self):
            self.calls = 0

        def check_question(self, xml):
            self.calls += 1
            return StackApiCheckResult(passed=False, messages=[f"failure {self.calls}"])

    _AlwaysFails = _FailsDifferentlyEveryTime

    backend = _ScriptedBackend(
        [[]] * 3, [FIELDS_FORMAT_EXAMPLE] * 3,
    )
    result = build_question(backend, "a plan", question_title="Q", stack_api_client=_AlwaysFails())

    assert result.succeeded is False
    assert result.stopped_reason == "author_failed"


def test_an_unreachable_api_keeps_its_own_stopped_reason():
    class _Unreachable:
        def check_question(self, xml):
            return StackApiCheckResult(passed=False, messages=[], connection_error="connection refused")

    backend = _ScriptedBackend([[]], [FIELDS_FORMAT_EXAMPLE])
    result = build_question(backend, "a plan", question_title="Q", stack_api_client=_Unreachable())

    assert result.succeeded is False
    assert result.stopped_reason == "api_unreachable"


# --- the Author's on/off switch ---------------------------------------------

def test_a_disabled_author_checks_the_existing_draft_instead_of_writing():
    """
    Turning the Author off no longer means "let the other agent do it" —
    there is no other agent. It means the current draft is re-checked and
    handed straight back. Confirmed worth doing at all, live 2026-07-24
    (U3.08): a draft with a broken [[feedback:prt1]] tag was pushed to a PR
    as "ready as-is" because nothing looked at it on a round like this.
    """
    live_settings().set_enabled("author", False)
    api = _PassingApi()
    backend = _ScriptedBackend([], [])

    result = build_question(
        backend, "a plan", question_title="Q", existing_xml="<quiz>draft</quiz>",
        existing_fields="FIELDS", stack_api_client=api,
    )

    assert backend.calls == [], "no agent may be called with the author disabled"
    assert api.calls == 1, "the free local check must still run"
    assert result.succeeded is True
    assert result.stopped_reason == "author_disabled"
    assert result.final_xml == "<quiz>draft</quiz>"


def test_a_disabled_author_reports_a_draft_that_does_not_pass():
    live_settings().set_enabled("author", False)

    class _Fails:
        def check_question(self, xml):
            return StackApiCheckResult(passed=False, messages=["broken feedback tag"])

    result = build_question(
        _ScriptedBackend([], []), "a plan", question_title="Q",
        existing_xml="<quiz>draft</quiz>", stack_api_client=_Fails(),
    )

    assert result.succeeded is False
    assert result.stopped_reason == "disabled_check_failed"


def test_a_disabled_author_with_nothing_on_the_branch_does_not_call_the_api():
    """A brand-new question with the Author off has no draft to check — degenerate, but the user's call; it must not crash or invent one."""
    live_settings().set_enabled("author", False)
    api = _PassingApi()

    result = build_question(
        _ScriptedBackend([], []), "a plan", question_title="Q", stack_api_client=api,
    )

    assert api.calls == 0
    assert result.stopped_reason == "author_disabled"


# --- the summary Planner and the user actually read -------------------------

def test_the_summary_shows_the_assembled_xml_and_any_deviations():
    summary = summarize_build_result(BuildResult(
        succeeded=True, final_xml="<quiz>built</quiz>", final_fields="FIELDS",
        stopped_reason="passed", deviations="Used rand_with_prohib to exclude a=0.",
    ))
    assert "SUCCEEDED" in summary
    assert "<quiz>built</quiz>" in summary
    assert "rand_with_prohib" in summary


def test_the_summary_lists_every_way_each_prt_ends_with_its_score():
    """
    2026-10-20: a mistake branch at full marks was found reading the XML 3
    times out of 5. As one line per route it reads plainly.
    """
    from agents.author_fields import parse_author_fields
    from agents.question_assembler import assemble_xml
    fields = parse_author_fields(
        "QUESTIONTEXT:\n<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>\n\n"
        "QUESTIONVARIABLES:\nta1: 2;\nhw: 1;\n\nINPUT ans1:\nTYPE: algebraic\nTANS: ta1\n\n"
        "PRT prt_ans1:\nNODE 0:\nDESCRIPTION: Right\nTANS: ta1\nTRUESCORE: 1\nFALSENEXT: 1\n"
        "NODE 1:\nDESCRIPTION: Forgot h0\nTANS: hw\nTRUESCORE: 0\nFALSESCORE: 0\n"
    )
    summary = summarize_build_result(BuildResult(
        succeeded=True, final_xml=assemble_xml(fields, "q"), stopped_reason="passed",
    ))
    assert "Scores, every way each PRT can end" in summary
    assert "prt_ans1: node 0 false → node 1 true (Forgot h0): 0" in summary
    assert summary.index("Scores, every way") < summary.index("Draft XML:")


def test_the_summary_sets_the_plans_named_tests_next_to_the_node_tests():
    """Review bench, 2026-10-20: Sonnet said AlgEquiv "matches the plan" where the plan named Diff, 0 times in 6."""
    from agents.author_fields import parse_author_fields
    from agents.question_assembler import assemble_xml
    fields = parse_author_fields(
        "QUESTIONTEXT:\n<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>\n\n"
        "QUESTIONVARIABLES:\nta1: 2*x;\n\nINPUT ans1:\nTYPE: algebraic\nTANS: ta1\n\n"
        "PRT prt_ans1:\nNODE 0:\nDESCRIPTION: Right\nTANS: ta1\nTRUESCORE: 1\nFALSESCORE: 0\n"
    )
    result = BuildResult(succeeded=True, final_xml=assemble_xml(fields, "q"), stopped_reason="passed")
    plan = "GOAL: differentiate\nANSWER TESTS (negotiable): Diff with respect to x\nFEEDBACK: a hint"

    summary = summarize_build_result(result, plan)

    assert "  The plan names these answer tests: Diff." in summary
    assert "The plan names" not in summarize_build_result(result), "no plan, no line"
    # And said by code, test against test (2026-11-05): with the line above alone, still 0 of 3.
    assert "  Named by the plan, used by no node: Diff." in summary
    assert "  Used by a node, not named by the plan: AlgEquiv." in summary
    assert "Named by the plan" not in summarize_build_result(result, plan.replace("Diff", "AlgEquiv"))


def test_the_summary_reads_the_draft_back_as_a_plan():
    from agents.author_fields import parse_author_fields
    from agents.question_assembler import assemble_xml
    fields = parse_author_fields(
        "QUESTIONTEXT:\n<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>\n\n"
        "QUESTIONVARIABLES:\nta1: 2*x;\n\nINPUT ans1:\nTYPE: algebraic\nTANS: ta1\n\n"
        "PRT prt_ans1:\nNODE 0:\nDESCRIPTION: Right\nTANS: ta1\nTRUESCORE: 1\nFALSESCORE: 0\n"
    )
    summary = summarize_build_result(BuildResult(succeeded=True, final_xml=assemble_xml(fields, "q"), stopped_reason="passed"))
    assert "The draft read back as a plan, by code" in summary
    assert "- part 1: algebraic box; counts as right: any equivalent form; right answer `2*x`" in summary
    assert summary.index("read back as a plan") < summary.index("Draft XML:")


def test_the_summary_shows_what_the_student_sees_before_answering():
    """
    2026-10-20 (afternoon): a merged question opened with the answer,
    `(n+1)^2`, already in its box (its syntax hint), and two had (a)'s answer
    in a Parsons block. One line in the XML; now one line in its own section.
    """
    from agents.author_fields import parse_author_fields
    from agents.question_assembler import assemble_xml
    fields = parse_author_fields(
        "QUESTIONTEXT:\n<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>\n"
        '[[parsons input="ans2"]]{# parsons_encode(proof_steps) #}[[/parsons]]\n'
        "<p>[[input:ans2]] [[validation:ans2]] [[feedback:prt_ans2]]</p>\n\n"
        'QUESTIONVARIABLES:\nstack_include_contrib("prooflib.mac");\nta1: (n+1)^2;\n'
        'proof_steps: [["b1", "Si ha \\\\(n^2+2n+1=(n+1)^2\\\\)."], ["d1", "Supponiamo vera P(n+1)."]];\n'
        'ta2: proof("b1");\n\n'
        "INPUT ans1:\nTYPE: algebraic\nTANS: ta1\nSYNTAXHINT: (n+1)^2\n\n"
        "INPUT ans2:\nTYPE: parsons\nTANS: [ta2, proof_steps]\n\n"
        "PRT prt_ans1:\nNODE 0:\nTANS: ta1\nTRUESCORE: 1\nFALSESCORE: 0\n\n"
        "PRT prt_ans2:\nNODE 0:\nSANS: parsons_decode(ans2)\nTANS: ta2\nTRUESCORE: 1\nFALSESCORE: 0\n"
    )
    summary = summarize_build_result(BuildResult(
        succeeded=True, final_xml=assemble_xml(fields, "q"), stopped_reason="passed",
    ))
    assert "What the student sees before answering" in summary
    assert "ans1 (algebraic): the box opens already filled in with (n+1)^2" in summary
    assert "b1: Si ha \\(n^2+2n+1=(n+1)^2\\)." in summary  # shown as on screen, single backslashes
    assert "d1: Supponiamo vera P(n+1)." in summary
    assert summary.index("What the student sees") < summary.index("Draft XML:")


def test_the_summary_carries_the_engines_answers_to_other_forms_before_the_xml():
    """2026-10-20 (evening): agents/answer_probes.py's section, built with the draft that passed."""
    summary = summarize_build_result(BuildResult(
        succeeded=True, final_xml="<quiz>built</quiz>", stopped_reason="passed",
        probes="Other answers, graded by STACK's engine on one variant (...):\n  ans1 = 0 (0): prt_ans1 0",
    ))
    assert "ans1 = 0 (0): prt_ans1 0" in summary
    assert summary.index("Other answers, graded") < summary.index("Draft XML:")


def test_the_summary_has_no_student_view_section_when_there_is_nothing_to_show():
    from agents.author_fields import parse_author_fields
    from agents.question_assembler import assemble_xml
    fields = parse_author_fields(
        "QUESTIONTEXT:\n<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>\n\n"
        "QUESTIONVARIABLES:\nta1: 2;\n\nINPUT ans1:\nTYPE: algebraic\nTANS: ta1\n\n"
        "PRT prt_ans1:\nNODE 0:\nTANS: ta1\nTRUESCORE: 1\nFALSESCORE: 0\n"
    )
    summary = summarize_build_result(BuildResult(
        succeeded=True, final_xml=assemble_xml(fields, "q"), stopped_reason="passed",
    ))
    assert "What the student sees" not in summary


def test_the_summary_says_plainly_when_a_build_failed():
    summary = summarize_build_result(BuildResult(
        succeeded=False, final_xml=None, stopped_reason="author_failed",
    ))
    assert "FAILED" in summary
    assert "author_failed" in summary


def test_a_failed_build_summary_quotes_the_engines_own_complaint_for_every_round():
    """
    Defect 1 of the four live sittings, 2026-08-01: this summary IS what the
    Planner reviews a failed build from, and it used to be "Build FAILED
    (stuck_error)" plus the XML — nothing else. BuildResult had no field for
    the engine's text at all, so both live failure-reviews were guesswork
    about nested Maxima and scope while the real messages (below, verbatim
    from that session) named the causes outright.

    Every round, not just the last: the same error twice means the fault is
    somewhere the Author's rewrites cannot reach, and one round's text can't
    show that.
    """
    round_one = "Forbidden function: displaydp. This input expects a number."
    round_two = "Test case 1, PRT 'prt_ans2': got score None (expected 1)"
    summary = summarize_build_result(BuildResult(
        succeeded=False, final_xml="<quiz>broken</quiz>", stopped_reason="stuck_error", rounds_used=2,
        round_failures=[RoundFailure(1, round_one), RoundFailure(2, round_two)],
    ))

    assert round_one in summary
    assert round_two in summary
    assert "Round 1" in summary and "Round 2" in summary, "which round failed how is the point of showing both"
    # The reason must come before the draft, so the verdict is followed by
    # its explanation rather than separated from it by several KB of XML.
    assert summary.index(round_one) < summary.index("<quiz>broken</quiz>")


def test_a_successful_build_summary_does_not_replay_rounds_the_author_already_fixed():
    """
    The deliberate other half of the choice above. A build that passes on
    round 3 still carries round 1 and 2's failures, and showing them to a
    Planner reviewing a draft that WORKS invites re-litigating solved
    problems. They stay in the progress log for whoever is debugging the loop.
    """
    summary = summarize_build_result(BuildResult(
        succeeded=True, final_xml="<quiz>built</quiz>", stopped_reason="passed", rounds_used=3,
        round_failures=[RoundFailure(1, "an error the Author then fixed")],
    ))

    assert "SUCCEEDED" in summary
    assert "an error the Author then fixed" not in summary


def _observation_for_summary():
    from agents.stack_api_client import QtestObservation
    return QtestObservation(
        testcase="2", prt_name="prt_ans1", entered="ans1='x+1'",
        expected_score="0", expected_penalty="0", expected_note="prt_ans1-2-T",
        observed_score="0", observed_penalty="0.1",
        observed_note="prt_ans1-1-F | prt_ans1-2-T",
    )


def test_the_summary_shows_observations_even_on_a_passing_build():
    """
    The severity split (2026-08-13): observations are the OPPOSITE of solved
    round_failures — open questions the review exists to answer — so unlike
    those they must appear on a SUCCEEDED build, with the engine's real
    numbers and the verdict duty stated.
    """
    summary = summarize_build_result(BuildResult(
        succeeded=True, final_xml="<quiz>built</quiz>", stopped_reason="passed",
        observations=[_observation_for_summary()],
    ))

    assert "Qtest observations" in summary
    assert "qtest_verdicts" in summary
    assert "penalty 0.1" in summary, "the engine's actual numbers, not a paraphrase"
    # Same ordering rule as failures: the open question before the XML dump.
    assert summary.index("Qtest observations") < summary.index("<quiz>built</quiz>")


def test_a_summary_without_observations_never_mentions_them():
    """No empty section inviting the Planner to invent verdicts for nothing."""
    summary = summarize_build_result(BuildResult(
        succeeded=True, final_xml="<quiz>built</quiz>", stopped_reason="passed",
    ))
    assert "Qtest observations" not in summary


def test_the_engines_complaint_survives_the_whole_build_phase_not_just_the_inner_loop():
    """
    The plumbing end to end: a real failing build through build_question()
    must arrive at the summary with its reason attached. Asserted here as
    well as on the inner loop because this phase is the layer that rebuilds
    the result object, and dropping the field on the way out is exactly the
    silent kind of gap that made defect 1 possible in the first place.
    """
    class _AlwaysFailsApi:
        def check_question(self, xml):
            return StackApiCheckResult(passed=False, messages=["synthetic failure: TANS is undefined"])

    backend = _ScriptedBackend(
        [[]] * 3, [FIELDS_FORMAT_EXAMPLE] * 3,
    )
    result = build_question(
        backend, "a plan", question_title="Q", stack_api_client=_AlwaysFailsApi(),
    )

    assert result.succeeded is False
    assert result.round_failures, "the phase must not drop the loop's failure text on the way out"
    assert "TANS is undefined" in summarize_build_result(result)


def test_observations_survive_the_whole_build_phase_not_just_the_inner_loop():
    """
    Same end-to-end plumbing assertion as the failure-text one above, for
    the severity split's observations (2026-08-13): this phase rebuilds the
    result object, and dropping the field on the way out would silently
    disconnect the review's verdict machinery from what the engine saw.
    """
    class _PassesWithObservationApi:
        def check_question(self, xml):
            return StackApiCheckResult(
                passed=True, messages=["All blocking checks passed. 1 qtest observation(s) recorded"],
                observations=[_observation_for_summary()],
            )

    backend = _ScriptedBackend([[]], [FIELDS_FORMAT_EXAMPLE])
    result = build_question(
        backend, "a plan", question_title="Q", stack_api_client=_PassesWithObservationApi(),
    )

    assert result.succeeded is True
    assert len(result.observations) == 1
    assert "Qtest observations" in summarize_build_result(result)


def test_a_disabled_authors_failing_draft_also_says_what_the_engine_reported():
    """
    The Author-off path has no authoring round to number (round 0), but it is
    the path that exists BECAUSE a broken draft once reached a PR unnoticed
    (2026-07-24, U3.08) — so "the draft doesn't pass" without the engine's
    reason is the same blind review, arriving a different way.
    """
    live_settings().set_enabled("author", False)

    class _FailingApi:
        def check_question(self, xml):
            return StackApiCheckResult(passed=False, messages=["[[feedback:prt1]] refers to no such PRT"])

    result = build_question(
        _ScriptedBackend([], []), "a plan", question_title="Q",
        existing_xml="<quiz>current draft</quiz>", existing_fields="FIELDS",
        stack_api_client=_FailingApi(),
    )

    assert result.stopped_reason == "disabled_check_failed"
    summary = summarize_build_result(result)
    assert "refers to no such PRT" in summary
    assert "Round 0" not in summary, "there was no authoring round — saying 'Round 0' would be a lie about what ran"


# === Reusing the last round's pick (2026-10-01, cleanup review item C4) =======
#
# In planning mode the Retriever sees only the plan and the Planner's
# suggestions — never the review's feedback to the Author. So a REJECT that
# keeps the plan as it was used to repeat the identical request: ~12 s and a
# call's cost for an answer it had already given.

def test_an_unchanged_plan_reuses_the_last_rounds_sheets_without_a_call():
    first = _ScriptedBackend([[_REAL_SHEET]], [FIELDS_FORMAT_EXAMPLE])
    round_one = build_question(first, "a plan", question_title="Q", stack_api_client=_PassingApi())

    second = _ScriptedBackend([], [FIELDS_FORMAT_EXAMPLE])
    round_two = build_question(
        second, "a plan", question_title="Q", stack_api_client=_PassingApi(),
        previous_selection=round_one.planning_selection,
    )

    assert _retriever_calls(second) == [], "same plan, same suggestions: no Retriever call"
    assert round_two.selected_references == [_REAL_SHEET]
    assert _REAL_SHEET in _author_calls(second)[0]["system_prompt_tail"], "the reused sheets still reach the Author"
    assert all(response.agent_label != "retriever" for response in round_two.responses), (
        "a reused pick is not a new billed call and must not be costed twice"
    )


def test_a_changed_plan_calls_the_retriever_again():
    first = _ScriptedBackend([[_REAL_SHEET]], [FIELDS_FORMAT_EXAMPLE])
    round_one = build_question(first, "a plan", question_title="Q", stack_api_client=_PassingApi())

    second = _ScriptedBackend([[]], [FIELDS_FORMAT_EXAMPLE])
    build_question(
        second, "a REVISED plan", question_title="Q", stack_api_client=_PassingApi(),
        previous_selection=round_one.planning_selection,
    )

    assert len(_retriever_calls(second)) == 1


def test_changed_planner_suggestions_call_the_retriever_again():
    """The suggestions are the Retriever's other input — a new pointer is new information."""
    first = _ScriptedBackend([[]], [FIELDS_FORMAT_EXAMPLE])
    round_one = build_question(first, "a plan", question_title="Q", stack_api_client=_PassingApi())

    second = _ScriptedBackend([[_REAL_SHEET]], [FIELDS_FORMAT_EXAMPLE])
    build_question(
        second, "a plan", question_title="Q", stack_api_client=_PassingApi(),
        reference_cache=ReferenceCache(recommended_paths=[_REAL_SHEET]),
        previous_selection=round_one.planning_selection,
    )

    assert len(_retriever_calls(second)) == 1


# --- The reference desk in ours (the docs_reader tool, agents/docs_reader.py, 2026-11-04) -------------

_REVEAL = "Authoring/Question_blocks/Dynamic_blocks.md"
_REVEAL_LINE = ("Shows content on a **single direct string match** of an input's value. No `else` clause. "
                "Best with true/false or MCQ inputs.")


class _Desk:
    """The docs finder (always the reveal sheet) and the readers (its line, where the part holds it)."""

    def __init__(self):
        self.calls = []

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs["agent_label"] == "docs_finder":
            return FakeResponse(text=f"PAGES:\n{_REVEAL}", agent_label="docs_finder")
        text = f"QUOTE:\n{_REVEAL_LINE}" if _REVEAL_LINE in kwargs["user_message"] else "NOTHING"
        return FakeResponse(text=text, agent_label="docs_reader")


class _AskingAuthor(_ScriptedBackend):
    """Asks the desk once, with the ask_docs tool, then writes; its answers are kept in `answers`."""

    def __init__(self, author_replies):
        super().__init__([], author_replies)
        self.answers = []

    def generate(self, **kwargs):
        if kwargs.get("agent_label") == "author" and not self.answers:
            self.answers.append(kwargs["tool_executor"]("ask_docs", {"question": "how do I show a part by a choice?"}))
        return super().generate(**kwargs)


def test_with_the_docs_reader_the_desk_takes_the_retrievers_place_in_ours():
    from agents.author import ASK_DOCS_OFFER
    author, desk = _AskingAuthor([FIELDS_FORMAT_EXAMPLE, FIELDS_FORMAT_EXAMPLE]), _Desk()
    result = build_question(author, "a plan", question_title="Q", stack_api_client=_FailThenPassApi(),
                            code_tools=("docs_reader",), docs_backends={"docs_finder": desk, "docs_reader": desk})

    assert result.succeeded and not _retriever_calls(author), "no Reference picker with the desk"
    first, second = _author_calls(author)
    assert f"STACK'S DOCUMENTATION FOR THIS (quoted from it):\n=== {_REVEAL} ===\n{_REVEAL_LINE}" in first["system_prompt_tail"]
    assert ASK_DOCS_OFFER in first["user_message"]
    tools = [tool["name"] for tool in first["tools"]]
    assert "ask_docs" in tools and "read_reference_file" not in tools, "the same desk the Small-steps authors ask"
    assert _REVEAL_LINE in author.answers[0]
    finder = [call["user_message"] for call in desk.calls if call["agent_label"] == "docs_finder"]
    assert any("WHAT WENT WRONG:\nsynthetic failure: TANS is undefined" in m for m in finder), "a failure is looked up"
    assert any(getattr(r, "agent_label", "") == "docs_reader" for r in result.responses), "the desk's calls are counted"
    assert _REVEAL in result.selected_references


class _TryingAuthor(_ScriptedBackend):
    """Tries its Maxima once with the try_maxima tool, then writes; the engine's answers kept in `answers`."""

    def __init__(self, author_replies):
        super().__init__([], author_replies)
        self.answers = []

    def generate(self, **kwargs):
        if kwargs.get("agent_label") == "author" and not self.answers and kwargs["tool_executor"]:
            self.answers.append(kwargs["tool_executor"]("try_maxima", {"question_variables": "c: rand(5)+1;",
                                                                       "expression": "[c, (c*x-2)*(c*x+2)]"}))
        return super().generate(**kwargs)


def test_with_maxima_eval_the_author_can_try_its_maxima_on_the_engine(monkeypatch):
    """2026-11-29 (Michele: Small steps' tools for any pipeline): the AI author's block has maxima_eval too."""
    tried = []
    monkeypatch.setattr("agents.authoring_loop.run_evals",
                        lambda client, snippets, before: tried.append((snippets, before)) or "EVAL RESULTS: [2,(2*x-2)*(2*x+2)]")
    author = _TryingAuthor([FIELDS_FORMAT_EXAMPLE, FIELDS_FORMAT_EXAMPLE])
    desk = _Desk()
    result = build_question(author, "a plan", question_title="Q", stack_api_client=_FailThenPassApi(),
                            code_tools=("docs_reader", "maxima_eval"), docs_backends={"docs_finder": desk, "docs_reader": desk})
    assert result.succeeded
    assert {"try_maxima", "ask_docs"} <= {tool["name"] for tool in _author_calls(author)[0]["tools"]}
    assert tried == [(["[c, (c*x-2)*(c*x+2)]"], "c: rand(5)+1;")] and author.answers == ["EVAL RESULTS: [2,(2*x-2)*(2*x+2)]"]
    plain = _ScriptedBackend([], [FIELDS_FORMAT_EXAMPLE, FIELDS_FORMAT_EXAMPLE])
    build_question(plain, "a plan", question_title="Q", stack_api_client=_FailThenPassApi(),
                   code_tools=("docs_reader",), docs_backends={"docs_finder": desk, "docs_reader": desk})
    assert "try_maxima" not in [tool["name"] for tool in _author_calls(plain)[0]["tools"]], "off unless turned on"


def test_with_the_examples_reader_alone_ours_keeps_its_retriever_and_adds_pieces_of_examples(monkeypatch):
    from agents.examples_catalog import Example
    line = '[[reveal input="ans1" value="2"]]<p>[[input:ans2]]</p>[[/reveal]]'
    catalog = {"Features/Reveal": Example("Features/Reveal", "Reveal", "STACK's feature example",
                                              ["block:reveal"], "How many?", f"QUESTIONTEXT:\n{line}\n")}
    monkeypatch.setattr("agents.retrieved_authoring.load_catalog", lambda: catalog)

    class _Library:
        def generate(self, **kwargs):
            if kwargs["agent_label"] == "docs_finder":
                return FakeResponse(text="PAGES:\nFeatures/Reveal", agent_label="docs_finder")
            return FakeResponse(text=f"QUOTE:\n{line}" if line in kwargs["user_message"] else "NOTHING",
                                agent_label="docs_reader")

    backend = _ScriptedBackend([[_REAL_SHEET]], [FIELDS_FORMAT_EXAMPLE])
    result = build_question(backend, "a plan", question_title="Q", stack_api_client=_PassingApi(),
                            code_tools=("examples_reader",), docs_backends={"docs_finder": _Library(), "docs_reader": _Library()})

    assert result.succeeded and _retriever_calls(backend), "without docs_reader the Reference picker stays"
    tail = _author_calls(backend)[0]["system_prompt_tail"]
    assert _REAL_SHEET in tail and f"SOLVED EXAMPLES FOR THIS (pieces quoted from them):\n=== Features/Reveal ===\n{line}" in tail
    assert "read_reference_file" in [tool["name"] for tool in _author_calls(backend)[0]["tools"]]


def test_a_second_build_of_the_same_plan_does_not_read_the_documentation_again():
    """The same request to the desk, 13 seconds and five calls a round (T20, 2026-12-30): ask_docs is there for the rest."""
    first_desk, second_desk = _Desk(), _Desk()
    first = build_question(_ScriptedBackend([], [FIELDS_FORMAT_EXAMPLE]), "a plan", question_title="Q", stack_api_client=_PassingApi(),
                           code_tools=("docs_reader",), docs_backends={"docs_finder": first_desk, "docs_reader": first_desk})
    author = _ScriptedBackend([], [FIELDS_FORMAT_EXAMPLE])
    build_question(author, "a plan", question_title="Q", stack_api_client=_PassingApi(), previous_selection=first.planning_selection,
                   code_tools=("docs_reader",), docs_backends={"docs_finder": second_desk, "docs_reader": second_desk})
    assert first_desk.calls and not second_desk.calls
    assert _REVEAL_LINE in _author_calls(author)[0]["system_prompt_tail"], "the lines read the first time"
