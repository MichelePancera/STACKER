"""
agents/planner.py — parse_decision()'s new AGENT_SETTINGS_CHANGE field and
parse_agent_settings_change() (2026-07-19, see PROJECT_LOG.md). Deterministic
text parsing, no AI involved, same as the rest of this file's DECISION
parsing — never previously covered by pytest, so these tests establish a
baseline for the existing fields too, not just the new one.
"""

from agents.definitions import agent_prompt
from agents.planner import (
    SAVED,
    REVIEW_RESULT_INSTRUCTIONS_TEMPLATE,
    REVIEW_SIGNAL_TOOLS,
    build_review_signal_executor,
    describe_final_question,
    parse_agent_settings_change,
)


def _sys() -> str:
    """
    Planner's system prompt with whitespace normalized to single spaces.

    Every presence check below goes through this. The assertions used to run
    against the raw template and embed the line breaks — "not a second\nchance
    to ask about it again" — so re-flowing a paragraph broke eight tests at
    once while the rules they defend were all still there, word for word. A
    test that fails on re-wrapping is testing the layout, not the contract.
    """
    return " ".join(agent_prompt("planner").split())


def _review() -> str:
    """
    Same, for the review instructions: since 2026-10-20 (evening) the
    Planner's own Review part (definitions/agents/planner/7_review.md), no
    longer the review turn's message.
    """
    from agents.definitions import agent_parts
    (part,) = [p for p in agent_parts("planner") if p.name == "Review"]
    return " ".join(part.text.split())


def test_the_review_instructions_are_a_part_of_the_planners_prompt_and_the_turn_brings_the_result():
    """
    2026-10-20 (evening): the review's instructions lived in the code, sent
    with each result: not on the Agents page, and not something the Planner
    knew was its job until a draft arrived. Now a part; the turn says where.
    """
    assert "Review it as a critic, before any student meets it." in _sys()  # the critic draft, adopted 2026-10-22
    turn = REVIEW_RESULT_INSTRUCTIONS_TEMPLATE.format(result_summary="Build SUCCEEDED (passed).")
    assert turn.startswith("The approved plan was built. Result:\n\nBuild SUCCEEDED (passed).")
    assert "Review part" in turn
    # the part names the message it is for, so it reads right in the system prompt
    assert _review().startswith('A build result comes back to you as a message that begins "The approved plan was built"')


def test_describe_final_question_does_not_render_as_a_chat_message(fake_backend):
    """
    CONFIRMED LIVE (2026-07-24): describe_final_question()'s reply is a
    one-shot internal write for the question's plan file (see
    agents/planned_authoring.py's caller), not a chat turn — but going
    through generate()'s default event="message" made it render as a
    second, near-identical plan bubble in the UI right after the user had
    already said "done, merge". Pinning the emit_event it passes (see
    agents/backend.py's generate() docstring for what that changes) —
    fake_backend records exactly the kwargs a real backend would act on.
    """
    backend = fake_backend(["GOAL: ...\nDESCRIPTION: ...\n"])
    describe_final_question(backend, "plan text", "result summary")
    assert backend.calls[0]["emit_event"] == "final_description"


def test_planner_prompt_defers_the_answer_test_choice_to_the_author():
    """
    The Planner describes WHAT to check; the Author picks the test. Since
    2026-10-19 (issue #24, Michele: "only if it matters") the Planner may
    name a STACK answer test when the user asks for one or it changes what
    the student is told; before, it never could (2026-07-19).
    """
    prompt = " ".join(_sys().split())  # line breaks don't matter
    assert "describe WHAT to check. Name a STACK answer test only when" in prompt
    assert "otherwise the Author chooses" in prompt
    assert "never WHICH STACK answer test" not in prompt


def test_planner_prompt_frames_qtest_suggestions_as_the_explicit_request_channel():
    """
    Michele's call, 2026-08-11, the Planner half of the qtest-doctrine cut
    (see agents/author.py's "Qtests are cheap probes"): the Author's default
    is now the correct answer plus trivial probes, so PRT/QTEST SUGGESTIONS
    is the one channel that still commissions a real extra test case. The
    prompt must SAY that default exists — a Planner still told to enumerate
    every edge case would keep re-loading the Author through this channel,
    and the whole point of the change was to unload it.
    """
    assert "explicit-request channel" in _sys()
    # Since 2026-10-22 the build tries those itself (agents/qtest_observation.py),
    # and FEEDBACK names each likely mistake as the wrong answer itself.
    prompt = " ".join(_sys().split())
    assert "The build already tries the model answer, other forms, 0 and each mistake FEEDBACK names" in prompt
    assert "as the wrong answer itself" in prompt


def test_review_result_prompt_warns_against_folding_a_requested_tweak_into_approve():
    """
    Confirmed live 2026-07-19 (see PROJECT_LOG.md): asked for one small
    QUESTIONNOTE tweak before approving; Planner's own reasoning agreed to
    send it back to Author, but it still emitted DECISION: APPROVE with
    FEEDBACK_TO_AUTHOR: (not applicable), silently merging the draft without
    the requested change ever reaching Author.
    """
    assert "is not acceptance of the CURRENT draft" in _review()
    assert "Never fold a requested-but-not-yet-built change into an APPROVE" in _review()


def test_review_result_prompt_requires_quoting_evidence_for_a_specific_bug_claim():
    """
    Confirmed live 2026-07-22 (see PROJECT_LOG.md): Planner confidently
    diagnosed a "missing <feedbackvariables> block for prt_ans2" that,
    checked directly against the actual committed draft (git diff between
    the two build rounds), had never been touched — the diagnosis was
    flatly wrong, and cost a whole extra build round acting on it.
    """
    assert "quote the exact line(s)" in _review()
    # "above" became "in the result" when the text moved into the system prompt (2026-10-20, evening)
    assert "from the draft in the result, or from the engine's reported error" in _review(), \
        "since 2026-08-10 the engine's own failure text is in the summary too, so it counts as quotable evidence"
    assert "say what you suspect and why, not that it's confirmed" in _review()


def test_review_result_prompt_tells_planner_to_start_from_the_engines_own_error():
    """
    Defect 1 of the 2026-08-01 live sittings, the prompt half of the fix.
    Carrying STACK's complaint out to this agent (see
    agents/retrieved_authoring.py's summarize_build_result) changes nothing
    on its own if the prompt still frames a failed build as something to
    reason about: both live failure-reviews theorised about nested Maxima and
    variable scope while the engine had already named the cause. Also pins
    the repeated-error rule, which is the one case where the right answer is
    to stop rather than retry.
    """
    assert "start there, not with" in _review()
    assert "a diagnosis that contradicts it is simply wrong" in _review()
    assert "SAME error repeats across rounds" in _review()


def test_planner_prompt_documents_the_new_agent_settings_change_field():
    assert "agent_settings_change" in _sys(), "the tool argument must be named, or Planner never passes it"
    assert "is the one setting you can actually apply yourself" in _sys()


def test_review_result_prompt_warns_against_reusing_the_plan_approval_line():
    """
    Confirmed live 2026-07-23: after a user approved a passing build,
    Planner replied "Great, locking this in.\n\nCONFIRMED — plan is
    final." — the PLAN-approval step's own exact boilerplate — instead of
    the DECISION: APPROVE block this step actually requires. Nothing
    parses that sentence at this point in the pipeline, so it silently sat
    re-prompting for a decision it never received until a human noticed
    and spelled out the missing DECISION: APPROVE line by hand.
    """
    # The warning this asserted is GONE, deliberately: the CONFIRMED line
    # itself is gone, so the mistake it guarded against (reusing the plan-
    # approval marker at review time, where nothing parses it) can no longer
    # be expressed at all. What remains to pin is that the review template
    # names its own tool — the thing that DOES end this conversation.
    assert "submit_review_decision" in _review()
    assert "CONFIRMED" not in _review(), "the retired marker must not linger in the prompt"


def test_planner_prompt_says_what_turning_the_author_off_now_actually_does():
    """
    The 2026-07-22 guidance this replaces told Planner to propose turning the
    Author off whenever a fix was "entirely Reviewer's domain" — sound then,
    actively harmful now: with the Reviewer retired there is no second agent
    left to do that work, so a round with the Author off changes nothing at
    all. The prompt has to say so, or Planner keeps offering a shortcut that
    silently drops the user's requested fix.
    """
    assert "the round runs with no authoring at all" in _sys()
    assert "do NOT suggest it as a way to get a grading-only fix" in _sys()


def test_planner_prompt_documents_agent_settings_change_at_plan_confirmation_too():
    """
    2026-07-19: AGENT_SETTINGS_CHANGE was originally only ever produced by
    the review conversation's DECISION block, which meant a suggestion
    Planner made right as the very first plan was confirmed (the actual
    scenario that motivated this whole field — see PROJECT_LOG.md) had no
    structured way to reach the pipeline at all. This is the plan-
    confirmation side of that field, right after CONFIRMED_MARKER.
    """
    assert "when you call finalize_plan" in _sys()


def test_planner_prompt_describes_concierge_and_the_full_pipeline():
    """Cross-agent awareness gap, closed 2026-07-19: Planner previously had no idea Concierge even existed."""
    assert "The Guide already talked to the user" in _sys()
    assert "the user goes back to the Guide" in _sys()


def test_planner_prompt_warns_against_reopening_settled_ground_on_approval():
    """
    Confirmed live 2026-07-20 (see PROJECT_LOG.md): the user approved a
    presented plan ("go on"), but Planner used that turn to re-verify a
    requirement it had already settled earlier in the conversation instead
    of locking the plan in, forcing the user to approve a second time
    before Planner actually closed the loop.
    """
    assert "Approval closes the loop — it is not an invitation to reopen or re-verify" in _sys()
    assert "never use the turn where the user finally" in _sys()


def test_planner_prompt_warns_against_reasking_an_already_agreed_settings_toggle():
    """
    Confirmed live 2026-07-23: a session asked "are you happy with
    disabling Author for this round?", got a plain yes, then immediately
    re-presented an unchanged plan and asked "do you approve this as
    final?" — two separate approval-asks back to back for the same round,
    which read to the user as being asked the same thing twice. Extends
    the 2026-07-20 "approval closes the loop" guidance to explicitly cover
    a settings toggle already agreed earlier in the same conversation.
    """
    assert "is not a second chance to ask about it again" in _sys()


def _submitted(**tool_input):
    """Run one submit_review_decision call through the real executor and return the resulting decision."""
    executor, outcome = build_review_signal_executor()
    executor("submit_review_decision", {"decision": "REJECT", "keep_draft": True, **tool_input})
    return outcome.review_decision


def test_a_submitted_settings_change_reaches_the_decision():
    assert _submitted(agent_settings_change="author=off").agent_settings_change == "author=off"


def test_an_omitted_settings_change_is_an_empty_string():
    """The old text field needed "(not applicable)" placeholders normalized away; a tool argument is simply absent."""
    assert _submitted().agent_settings_change == ""


def test_feedback_and_settings_are_separate_arguments_that_cannot_bleed():
    """
    The old regex parser needed a dedicated regression test because adding a
    field after FEEDBACK_TO_AUTHOR changed its parsing boundary. Tool
    arguments have no boundaries to get wrong — pinned so the property the
    old test protected stays stated.
    """
    decision = _submitted(
        feedback_to_author="Add FORBIDFLOAT: 0 to ans2.", agent_settings_change="author=off",
    )
    assert decision.feedback_to_author == "Add FORBIDFLOAT: 0 to ans2."
    assert decision.agent_settings_change == "author=off"

# === Qtest observation verdicts (2026-08-13, the qtest severity split) ========
#
# Sub-full-marks qtest mismatches no longer fail a build — they arrive at the
# review as observations, and the decision executor enforces, IN CODE, that
# APPROVE/REJECT resolves every one of them. Same graduation from prompt rule
# to executor rule as keep_draft-on-PAUSE: a rule the model could skip becomes
# one it cannot.

def _make_observation(testcase="2", prt_name="prt_ans1", invalid=False):
    from agents.stack_api_client import QtestObservation
    return QtestObservation(
        testcase=testcase, prt_name=prt_name, entered="ans1='x+1'",
        expected_score="0", expected_penalty="0", expected_note=f"{prt_name}-2-T",
        observed_score=None if invalid else "0",
        observed_penalty=None if invalid else "0.1",
        observed_note="" if invalid else f"{prt_name}-1-F | {prt_name}-2-T",
        invalid=invalid,
    )


def _submit_with_observations(observations, **tool_input):
    """One submit through the real executor, against a real observation list. Returns (model_reply, decision-or-None)."""
    executor, outcome = build_review_signal_executor(observations=observations)
    reply = executor("submit_review_decision", {"decision": "APPROVE", "keep_draft": True, **tool_input})
    return reply, outcome.review_decision


def test_approve_with_every_observation_intended_is_recorded():
    reply, decision = _submit_with_observations(
        [_make_observation()],
        qtest_verdicts=[{"testcase": "2", "prt": "prt_ans1", "verdict": "intended"}],
    )
    assert decision is not None
    assert decision.qtest_verdicts == {("2", "prt_ans1"): "intended"}
    assert "Decision recorded" in reply


def test_approve_missing_a_verdict_is_refused_back_to_the_model():
    """Disabling the executor's completeness check fails exactly this test (mutation check)."""
    reply, decision = _submit_with_observations([_make_observation()], qtest_verdicts=[])
    assert decision is None
    assert "Error" in reply and "verdict" in reply


def test_reject_missing_a_verdict_is_refused_too():
    reply, decision = _submit_with_observations(
        [_make_observation(), _make_observation(testcase="3")],
        decision="REJECT",
        qtest_verdicts=[{"testcase": "2", "prt": "prt_ans1", "verdict": "bug"}],
    )
    assert decision is None
    assert "test case 3" in reply


def test_approve_runs_the_questions_own_tests_on_what_would_go_in_and_add_anyway_overrides():
    """Michele, 2026-11-02: a test failing on the version an APPROVE would add is said, not merged quietly."""
    asked = []

    def tests_before_add(verdicts):
        asked.append(verdicts)
        return ["Test 3 (“0 is never the answer”): it expects a mark of 0, STACK gives 1."]

    executor, outcome = build_review_signal_executor(observations=[_make_observation()], tests_before_add=tests_before_add)
    verdicts = [{"testcase": "2", "prt": "prt_ans1", "verdict": "intended"}]
    reply = executor("submit_review_decision", {"decision": "APPROVE", "keep_draft": True, "qtest_verdicts": verdicts})
    assert outcome.review_decision is None and reply.startswith("Error: not added.")
    assert "- Test 3 (“0 is never the answer”)" in reply and "add_anyway" in reply
    assert asked == [{("2", "prt_ans1"): "intended"}], "asked with the marks the APPROVE confirms"
    executor("submit_review_decision", {"decision": "APPROVE", "keep_draft": True, "qtest_verdicts": verdicts,
                                        "add_anyway": True})
    assert outcome.review_decision.add_anyway is True and len(asked) == 1
    # STACK not answering: nothing is added unchecked.
    down, waiting = build_review_signal_executor(tests_before_add=lambda verdicts: None)
    assert "isn't answering" in down("submit_review_decision", {"decision": "APPROVE", "keep_draft": True})
    assert waiting.review_decision is None
    # A REJECT is never held by them.
    executor, outcome = build_review_signal_executor(tests_before_add=tests_before_add)
    executor("submit_review_decision", {"decision": "REJECT", "keep_draft": True})
    assert outcome.review_decision.decision == "REJECT" and outcome.review_decision.add_anyway is False


def test_approve_with_a_bug_verdict_is_refused():
    """A confirmed grading bug must not merge — the executor, not a prompt paragraph, is what stops it."""
    reply, decision = _submit_with_observations(
        [_make_observation()],
        qtest_verdicts=[{"testcase": "2", "prt": "prt_ans1", "verdict": "bug"}],
    )
    assert decision is None
    assert "bug" in reply and "APPROVE" in reply


def test_reject_with_a_bug_verdict_is_fine():
    reply, decision = _submit_with_observations(
        [_make_observation()],
        decision="REJECT",
        qtest_verdicts=[{"testcase": "2", "prt": "prt_ans1", "verdict": "bug"}],
    )
    assert decision is not None
    assert decision.qtest_verdicts == {("2", "prt_ans1"): "bug"}


def test_verdict_naming_a_nonexistent_observation_is_refused():
    reply, decision = _submit_with_observations(
        [_make_observation()],
        qtest_verdicts=[{"testcase": "9", "prt": "prt_ans1", "verdict": "intended"}],
    )
    assert decision is None
    assert "no such observation" in reply


def test_invalid_value_observation_cannot_be_intended():
    """An invalid entered value has no outcome to adopt — 'intended' is refused with the fix named."""
    reply, decision = _submit_with_observations(
        [_make_observation(invalid=True)],
        qtest_verdicts=[{"testcase": "2", "prt": "prt_ans1", "verdict": "intended"}],
    )
    assert decision is None
    assert "INVALID" in reply and "bug" in reply


def test_pause_requires_no_verdicts():
    """PAUSE is an exit, not a resolution — demanding bookkeeping there would block the honest way out."""
    reply, decision = _submit_with_observations([_make_observation()], decision="PAUSE")
    assert decision is not None
    assert decision.decision == "PAUSE"
    assert decision.qtest_verdicts == {}


def test_no_observations_means_no_verdicts_needed_anywhere():
    """The pre-split behavior survives untouched when a build has nothing to resolve."""
    assert _submitted().qtest_verdicts == {}


def test_review_template_has_the_planner_read_the_score_table():
    """2026-10-20: mistake branches at full marks, caught in review 3 times out of 5; the table makes them plain."""
    assert "4. The score table: a route ending where a mistake or a wrong form is recognised scores less than 1" in _review()
    assert "each mistake route is reached" in _review()


def test_review_template_tells_planner_observations_are_open_questions():
    assert "Qtest observations" in _review()
    assert "qtest_verdicts" in _review()


def test_review_tool_schema_carries_the_verdict_field():
    (tool,) = REVIEW_SIGNAL_TOOLS
    properties = tool["input_schema"]["properties"]
    assert "qtest_verdicts" in properties
    assert properties["qtest_verdicts"]["items"]["properties"]["verdict"]["enum"] == ["intended", "bug"]


def test_parse_agent_settings_change_parses_a_single_change():
    assert parse_agent_settings_change("author=off") == [("author", False)]


def test_parse_agent_settings_change_parses_multiple_comma_separated_changes():
    """
    Only the Author is togglable today (2026-07-31), but the parser stays
    agnostic about WHICH agents exist — it just splits pairs, and
    agents/agent_settings.py's set_enabled() is what refuses an unknown or
    non-togglable one. A second name here holds that separation in place.
    """
    assert parse_agent_settings_change("author=off, planner=on") == [("author", False), ("planner", True)]


def test_parse_agent_settings_change_returns_empty_for_not_applicable_or_blank():
    assert parse_agent_settings_change("(not applicable)") == []
    assert parse_agent_settings_change("") == []
    assert parse_agent_settings_change("   ") == []


def test_parse_agent_settings_change_silently_skips_malformed_entries():
    """A malformed entry (no '=', or a state that isn't on/off) is skipped, not raised — advisory machinery, not something that should crash a round."""
    assert parse_agent_settings_change("author") == []
    assert parse_agent_settings_change("author=maybe") == []
    assert parse_agent_settings_change("author=off, garbage, planner=on") == [("author", False), ("planner", True)]


# === REFERENCE POINTERS now names cheat-sheets, added 2026-07-31 ==============
#
# Planner used to be told the OPPOSITE — "Many of these have a condensed
# cheat-sheet the Retriever will hand the Author automatically. Don't list
# those by default." So its pointers only ever named full on-demand docs, and
# the one agent that knows what a question is pedagogically FOR had no way to
# influence what reference material the build actually got.
#
# Whitespace is normalized before the presence checks: these assert that a rule
# is stated, not how a paragraph happens to wrap, so re-flowing the prompt must
# not turn into a red suite (learned the hard way on the Concierge rewrite).

def _prompt() -> str:
    from agents.planner import build_planner_system_prompt
    return " ".join(build_planner_system_prompt().split())


def test_planner_is_told_to_name_cheat_sheets_first():
    prompt = _prompt()
    assert "Name cheat-sheets first" in prompt
    # And the instruction it replaced must be gone, not merely contradicted
    # further down — a prompt saying both is worse than one saying neither.
    assert "Don't list those by default" not in prompt


def test_planner_is_told_why_it_is_worth_asking_rather_than_just_that_it_may():
    """
    The reason is the whole point: Planner sees something the Retriever
    structurally cannot — not which constructs the plan mentions, but what the
    question is FOR. Without that, "you may also suggest sheets" reads as
    optional ceremony and gets skipped.
    """
    prompt = _prompt()
    assert "what the question is *for*" in prompt
    assert "reads like plain algebra but is really testing rounding" in prompt


def test_planner_is_told_it_is_not_choosing_the_final_set():
    """It suggests; the Retriever decides. Otherwise it over-lists to be safe."""
    prompt = _prompt()
    assert "not choosing the full set" in prompt
    assert "leave the rest to it" in prompt


def test_planner_can_still_point_at_docs_no_cheat_sheet_covers():
    """
    ~20 on-demand docs have no sheet (GeoGebra, JSXGraph, free-text,
    drag-and-drop variants). If the prompt only talked about sheets, those
    would become unreachable through this channel entirely.
    """
    prompt = _prompt()
    assert "Full on-demand docs still work here too" in prompt
    assert "GeoGebra and JSXGraph blocks" in prompt


def test_the_planner_prompt_lists_every_sheet_it_may_name():
    """
    Naming a sheet requires seeing the list. This is the vocabulary check: a
    sheet missing from the prompt means a suggestion for it is a guess at a
    path. Names only since 2026-10-01 (cleanup review item C2) — see
    test_the_planner_prompt_no_longer_carries_the_catalogues.
    """
    from agents.planner import build_planner_system_prompt
    from agents.retriever import load_sheets

    prompt = build_planner_system_prompt()
    for path in load_sheets():
        assert path in prompt, path


def test_the_planner_prompt_no_longer_carries_the_catalogues():
    """
    Cleanup review item C2 (2026-10-01): the full on-demand menu (~2.2k
    tokens) and the manifest's summaries and tags (~3.9k) were 57% of the
    Planner's prompt, sent on every call, for a catalogue the logs show it
    consulting 24 times in its whole history. The menu is one lookup away
    instead (read_reference_file's `menu` path), and the prompt says so.
    """
    from agents.planner import build_planner_system_prompt
    from agents.reference_loader import MENU_PATH, build_on_demand_menu

    prompt = build_planner_system_prompt()
    assert "| Sheet | Summary | Covers |" not in prompt
    assert build_on_demand_menu() not in prompt
    assert f"`{MENU_PATH}`" in prompt, "the menu must stay reachable, and the Planner must be told how"


# === The 2026-07-31 rewrite ===================================================
#
# The prompt was reorganized around what Planner actually PRODUCES (a good
# question, and a plan the Author can execute without deciding anything)
# rather than as a list of topics, and lost 47% of its prose. These pin the
# things that rewrite either introduced or corrected — not its wording, which
# is why they all go through _sys()'s whitespace normalizer.

def test_planner_is_told_the_plan_is_an_executable_document():
    """
    Michele's framing, 2026-07-31: the plan exists to make the Author's job
    "way less about thinking and way more about executing". Without that said
    outright, "negotiable" reads as licence to leave a section vague, and
    every vague section becomes a decision the Author makes alone.
    """
    prompt = _sys()
    assert "A plan the Author can execute without deciding anything" in prompt
    assert "every choice you leave open is one it has to make alone" in prompt
    assert "Every section must have real content" in prompt


def test_planner_is_not_told_the_retriever_is_unsteerable():
    """
    REGRESSION. The prompt used to say of the Retriever that "it makes no
    decisions you need to steer" — written before Planner could suggest
    cheat-sheets, and left in place when REFERENCE POINTERS gained exactly
    that power earlier the same day. A prompt that both grants a capability
    and denies it is worse than one that never mentioned it: the denial is
    the shorter, earlier, more memorable sentence.
    """
    prompt = _sys()
    assert "makes no decisions you need to steer" not in prompt
    assert "a Retriever picks reference" in prompt
    assert "you can suggest some" in prompt


def test_planner_is_told_not_to_plan_multilingual_work():
    """
    Translations are a separate narrow pass after the base question is built
    and approved (agents/multilingual_pass.py). Weaving languages into
    GOAL/STRUCTURE would have the Author building something the pipeline
    never asks it to build in that round.
    """
    prompt = _sys()
    assert "Multilingual questions are never planned here" in prompt
    assert "ADDITIONAL LANGUAGES" in prompt


def test_the_plan_format_still_names_every_section_the_parsers_expect():
    """
    The rewrite reflowed the format block. These six labels are a contract
    with agents/planner.py's own splitters and with the Author's plan reader
    — a renamed or dropped one breaks the pipeline, not just the prose.
    """
    prompt = _sys()
    for label in (
        "GOAL", "STRUCTURE", "RANDOMIZATION", "ANSWER TESTS", "FEEDBACK",
        "PRT/QTEST SUGGESTIONS", "REFERENCE POINTERS", "ADDITIONAL LANGUAGES",
    ):
        assert label in prompt, f"the plan format lost {label}"


def test_the_prompt_names_the_signal_tools_that_end_a_conversation():
    """
    The exact-marker-line test this replaces existed because the loop
    matched those strings literally. The loop now matches nothing — but the
    prompt must still tell Planner WHICH tool ends which conversation, or
    conversations end never.
    """
    prompt = _sys()
    assert "finalize_plan" in prompt
    assert "abandon_session" in prompt
    assert "submit_review_decision" in _review()

def test_follow_through_marking_is_still_the_default_and_still_confirmed():
    """
    Both halves matter and the short version loses one: follow-through is the
    DEFAULT when a later answer can depend on an earlier one, AND the
    principle gets confirmed with the user rather than silently applied.
    """
    prompt = _sys()
    assert "Follow-through is the default" in prompt
    assert "confirm the *principle* with the user" in prompt


def test_planner_puts_a_rejected_value_as_a_restriction_first():
    """
    Live, 2026-08-01: the plan's PRT/QTEST SUGGESTIONS asked for a case where
    the student enters "3.0" and it "must be marked invalid/incorrect". Then
    no qtest could express it, and the Author, trying to comply, dropped the
    real requirement: the input restriction was never set and decimals were
    marked correct.

    Since 2026-10-14 the test itself works (EXPECT NULL, issue #9), so the
    old "never suggest it" was a stale rule (removed 2026-10-19). What still
    holds: the refusal is first a restriction on the input, in the plan, and
    the test is optional on top. Planner writes the qtest suggestions and the
    review feedback, so both say so.
    """
    prompt = _sys()
    assert "Never suggest a qtest for a value the input would reject" not in prompt
    assert "is first a restriction: put it under ANSWER TESTS" in prompt
    # A generation-time check, not just an explanation (live, 2026-08-01:
    # Planner only applied the rule once challenged).
    assert "Check each suggestion as you write it" in prompt
    # The way it actually recurred: echoed forward from the previous review.
    assert "a previous review of this same" in prompt
    # And the review path asks for feedback too, which is where the
    # requirement was demanded the first time.
    schema_text = str(REVIEW_SIGNAL_TOOLS)
    assert "ask for the input restriction first" in schema_text, (
        "the rule rides the FEEDBACK_TO_AUTHOR field spec into the tool schema — "
        "losing it there loses it everywhere"
    )
    assert "it cannot pass" not in schema_text


def test_what_the_compression_dropped_from_the_planner_is_back():
    """
    2026-10-19 audit of the 2026-10-02 compression (old prompt against
    today's): four things it dropped that shape a plan. The usual mistakes
    to look for; what STACK can grade and how finely it randomises (what is
    realistic to promise); what a right and a wrong answer are told, per
    part; and the one use of switching the Author off.
    """
    prompt = _sys()
    assert "sign slips, over-distribution, index laws, fraction errors" in prompt
    assert "(factored, expanded, partial fractions, completed square, lowest terms)" in prompt
    assert "Randomisation can exclude values, step a range, draw distinct values" in prompt
    assert "per part, what a right and a wrong answer are told" in prompt
    assert "Useful to re-check a draft without paying for a rewrite" in prompt


# === already_fetched rides the system tail, not the user message (2026-08-10) ==

def test_plan_turn_routes_context_to_the_system_tail_and_keeps_the_message_plain():
    """
    The cache-faithfulness fix from the 08-01 sittings' cost data. plan_turn
    used to prepend `already_fetched` to the turn's user message, while
    agents/planning_session.py stored only the PLAIN message in history — so
    every later turn replayed a conversation that didn't byte-match what was
    actually sent, and the whole conversation was re-written to cache every
    call (measured: 14.5k tokens/call written where an incremental
    conversation writes ~1-2k; the Concierge, with no prepend, ran 5.2x
    read:write the same day the Planner ran 1.8x).

    The property this pins: the user message the model sees IS the message
    the history will replay, byte for byte, and the context rides in the
    separately-cached system tail instead. If someone reintroduces the
    prepend, this fails before a live sitting pays for it.
    """
    from agents.planner import plan_turn
    from tests.conftest import FakeResponse

    calls = []

    class FakeBackend:
        def generate(self, **kwargs):
            calls.append(kwargs)
            return FakeResponse(text="a planner reply", agent_label="planner")

    history = [{"role": "user", "content": "earlier turn"}, {"role": "assistant", "content": "earlier reply"}]
    plan_turn(FakeBackend(), history, "the new message", already_fetched="ISSUE #46 CONTEXT BLOCK")

    sent = calls[0]
    assert sent["user_message"] == "the new message", \
        "the message must stay plain — it is what conversation_history will replay next turn"
    assert sent["system_prompt_tail"] == "ISSUE #46 CONTEXT BLOCK"
    assert sent["conversation_history"] == history


def test_plan_turn_with_no_context_sends_no_tail_block():
    """An empty tail must be omitted, not sent as an empty block — an empty string block would still occupy a cache breakpoint."""
    from agents.planner import plan_turn
    from tests.conftest import FakeResponse

    calls = []

    class FakeBackend:
        def generate(self, **kwargs):
            calls.append(kwargs)
            return FakeResponse(text="reply", agent_label="planner")

    plan_turn(FakeBackend(), [], "hello", already_fetched="")
    assert calls[0]["system_prompt_tail"] is None


def test_plan_turn_never_lets_a_fence_swallow_the_conversation():
    """
    Planner turns are chat the user reads — the plan and the review decision
    travel as tool calls, never as a fenced payload — so the backend's
    keep-only-the-last-fence stripping must be off. CONFIRMED LIVE
    (2026-09-02): a review reply quoting a buggy Maxima line in a fence
    reached the user as just that line, twice; the "shall I reject?"
    question around it was silently discarded and the sitting stalled on a
    question nobody could see.
    """
    from agents.planner import plan_turn
    from tests.conftest import FakeResponse

    calls = []

    class FakeBackend:
        def generate(self, **kwargs):
            calls.append(kwargs)
            return FakeResponse(text="reply", agent_label="planner")

    plan_turn(FakeBackend(), [], "hello")
    assert calls[0]["strip_code_fence"] is False, \
        "a fence quoted mid-conversation must never delete the prose around it"


# === One tool list in every phase (2026-10-01, cleanup review C1) ============
#
# A prompt cache is keyed on the tools as well as the system prompt, tools
# first. The Planner used to send a different list when planning, reviewing
# and writing the final description, so every phase change threw away its
# cached ~11k-token prompt (logged on Sonnet: a review opening wrote 23,425
# tokens to cache and read 0). The list is now fixed; the phase's executor
# refuses the tools that don't belong to it.

def _capturing_backend(calls):
    from tests.conftest import FakeResponse

    class FakeBackend:
        def generate(self, **kwargs):
            calls.append(kwargs)
            return FakeResponse(text="reply", agent_label="planner")

    return FakeBackend()


def test_every_planner_call_sends_the_same_tool_list():
    from agents.planner import (
        PLANNER_TOOLS, build_planning_signal_executor, build_review_signal_executor, plan_turn,
    )

    calls = []
    backend = _capturing_backend(calls)
    planning_executor, _ = build_planning_signal_executor()
    review_executor, _ = build_review_signal_executor()
    plan_turn(backend, [], "plan it", signal_executor=planning_executor)
    plan_turn(backend, [], "review it", signal_executor=review_executor)
    describe_final_question(backend, "plan text", "result summary")

    sent = [call["tools"] for call in calls]
    assert sent[0] == sent[1] == sent[2] == PLANNER_TOOLS
    names = [tool["name"] for tool in PLANNER_TOOLS]
    assert {"finalize_plan", "abandon_session", "submit_review_decision"} <= set(names)


def test_the_planning_executor_refuses_the_review_tool_with_a_pointer():
    from agents.planner import build_planning_signal_executor

    executor, outcome = build_planning_signal_executor()
    reply = executor("submit_review_decision", {"decision": "APPROVE", "keep_draft": True})

    assert reply.startswith("Error:") and "finalize_plan" in reply
    assert not outcome.decided()


def test_the_review_executor_refuses_the_planning_tools_with_a_pointer():
    from agents.planner import build_review_signal_executor

    executor, outcome = build_review_signal_executor()
    for tool_name in ("finalize_plan", "abandon_session"):
        reply = executor(tool_name, {"plan": "GOAL: x"})
        assert reply.startswith("Error:") and "submit_review_decision" in reply, tool_name
    assert not outcome.decided()


def test_a_refused_signal_call_is_not_a_decision():
    """plan_turn's stop_when is outcome.decided: a REFUSED call must leave the turn running so the model sees why."""
    executor, outcome = build_review_signal_executor()
    executor("submit_review_decision", {"decision": "MAYBE", "keep_draft": True})
    assert not outcome.decided()
    executor("submit_review_decision", {"decision": "PAUSE", "keep_draft": True})
    assert outcome.decided()


def test_plan_turn_hands_its_stop_condition_to_the_backend():
    from agents.planner import build_planning_signal_executor, plan_turn

    calls = []
    executor, outcome = build_planning_signal_executor()
    plan_turn(_capturing_backend(calls), [], "hi", signal_executor=executor, stop_when=outcome.decided)
    assert calls[0]["stop_when"] == outcome.decided


# === The final description rides on the APPROVE (2026-10-01, cleanup C5) ======

def test_an_approve_keeps_its_final_description():
    executor, outcome = build_review_signal_executor()
    executor("submit_review_decision", {
        "decision": "APPROVE", "keep_draft": True, "final_description": "GOAL: x\nDESCRIPTION: y",
    })
    assert outcome.review_decision.final_description == "GOAL: x\nDESCRIPTION: y"


def test_a_description_sent_with_any_other_decision_is_dropped():
    """A question that isn't being merged has no merged description to write."""
    executor, outcome = build_review_signal_executor()
    executor("submit_review_decision", {
        "decision": "REJECT", "keep_draft": True, "feedback_to_author": "fix it", "final_description": "GOAL: x",
    })
    assert outcome.review_decision.final_description == ""


def test_the_review_schema_asks_for_the_description_on_approve():
    (tool,) = REVIEW_SIGNAL_TOOLS
    description = tool["input_schema"]["properties"]["final_description"]["description"]
    assert "APPROV" in description and "IMPLEMENTATION NOTES" in description
    assert "final_description" not in tool["input_schema"]["required"], (
        "optional in the schema: an APPROVE without one falls back to the separate call"
    )


# === No "restate and confirm" round in the review (2026-10-01, cleanup C5) ====

def test_the_review_tells_the_planner_to_act_on_the_decision_in_the_same_reply():
    """
    1 Oct 2026, live: the user answered the review's question ("add the two
    missing settings"), the Planner replied "Ok: stessa bozza, con..." with
    no tool call, and the user had to confirm before it submitted — a whole
    extra turn. The old wording ("once the user has told you their decision,
    and only then") read as a cue to restate and wait.
    """
    review = _review()
    assert "and only then" not in review
    assert "in that same reply" in review
    assert "Do not restate the decision and ask them to confirm it first" in review


def test_the_review_says_a_decision_exists_only_through_the_tool():
    """
    2026-10-02 live-test: the user approved, the Planner replied "Merging
    as-is" with no submit_review_decision call, then told the user "the
    question is merged" — nothing was. Same rule as the Concierge's handoff.
    """
    assert "A decision exists only through that call" in _review()


def test_the_items_the_audit_restored_stay():
    """
    2026-10-02: an independent old-vs-new audit of the first compression
    found these lost. The Jordan block is a maths trap (a repeated diagonal
    entry is still diagonalisable, so the "no" case wasn't a "no"); a bare
    filename in REFERENCE POINTERS is silently read as a doc fetch, not a
    sheet hint; and switching the Author off silently drops a requested change.
    """
    prompt = _sys()
    assert "a genuine Jordan block" in prompt
    assert "by their exact path as listed below, folder included" in prompt
    assert "say plainly the change won't happen this round" in prompt
    assert "Your STACK knowledge stays general" in prompt


def test_the_second_audit_items_stay():
    """
    2026-10-02, a second independent audit: an Author-off already agreed goes
    into finalize_plan (07-23/24, PR #40's "Author disabled" that never took
    effect); agreement counts if given in this conversation; REFERENCE
    POINTERS reasons follow " — ", the only separator split_reference_pointers
    knows (a hyphen silently glues the reason onto the path); a failed build
    can't be approved whatever the user's words; messages stay a few sentences.
    """
    prompt = _sys()
    assert "goes into the final plan and the finalize_plan call" in prompt
    assert "only for agreement the user gave in this conversation" in prompt
    assert 'give the reason after " — "' in prompt
    assert "a few sentences, not a multi-paragraph analysis" in prompt
    assert "the answer is REJECT or PAUSE, however the user's words sound" in _review()


# === save_plan_draft (issue #6 part B, 2026-10-13) =============================
# The plan is editable by hand from the Planner's first draft, so the Planner
# saves drafts without locking or building. Wording approved by Michele.

def test_save_plan_draft_is_offered_with_its_approved_description():
    from agents.planner import PLANNER_TOOLS

    (tool,) = [t for t in PLANNER_TOOLS if t["name"] == "save_plan_draft"]
    # Agreed minimal with Michele (2026-11-29), with the half rule: the whole plan, or edits to it.
    assert tool["description"] == ("Save the plan for the user to edit, without locking it or building. Pass `plan` "
                                   "whole or, when less than about half of it changes, `edits`.")
    assert "required" not in tool["input_schema"], "either `plan` or `edits`"
    assert set(tool["input_schema"]["properties"]["edits"]["items"]["required"]) == {"old_string", "new_string"}


def test_a_small_change_to_the_saved_draft_is_saved_as_edits():
    """Michele, 2026-11-28: less than half changing is a diff, more is a rewrite; a plan as much as a question."""
    from agents.planner import build_planning_signal_executor
    saved = ["GOAL: differentiate x^n\nRANDOMIZATION: n from 2 to 9"]
    executor, _ = build_planning_signal_executor(save_draft=lambda plan, ready=False: saved.append(plan),
                                                 saved_plan=lambda: saved[-1])
    reply = executor("save_plan_draft", {"edits": [{"old_string": "n from 2 to 9", "new_string": "n from 2 to 5"}]})
    assert reply.startswith("Saved.") and saved[-1] == "GOAL: differentiate x^n\nRANDOMIZATION: n from 2 to 5"
    refused = executor("save_plan_draft", {"edits": [{"old_string": "n from 3 to 7", "new_string": "x"}]})
    assert refused.startswith("Not saved. The edits didn't apply") and len(saved) == 2, "nothing half-applied"
    bare, _ = build_planning_signal_executor(save_draft=saved.append, saved_plan=lambda: "")
    assert "No draft is saved yet" in bare("save_plan_draft", {"edits": [{"old_string": "a", "new_string": "b"}]})


def test_a_few_words_never_take_the_place_of_the_plan():
    """T36, 2026-12-31: edits with "(saved draft; see edits)" as the plan: the words were saved, locked and built."""
    from agents.planner import build_planning_signal_executor
    whole = "GOAL: factorise a monic quadratic.\n" + "- The two brackets may be typed in either order, with full marks.\n" * 5 + "RANDOMIZATION: p from 1 to 6"
    saved = [whole]
    executor, outcome = build_planning_signal_executor(save_draft=lambda plan, ready=False: saved.append(plan), saved_plan=lambda: saved[-1])
    edit = {"old_string": "p from 1 to 6", "new_string": "p from 1 to 4"}
    assert executor("save_plan_draft", {"plan": "(saved draft; see edits)", "edits": [edit]}).startswith("Saved.")
    assert saved[-1] == whole.replace("1 to 6", "1 to 4")
    for stand_in in ({"plan": "(as saved)"}, {"plan": "(see edits)", "edits": [edit]}):
        assert executor("save_plan_draft", stand_in).startswith("Not saved.") and len(saved) == 2
    assert executor("finalize_plan", {"plan": "(as saved)"}).startswith("Not locked.")
    executor("finalize_plan", {"plan": "(as saved)", "as_saved": True})
    assert "GOAL: factorise" in str(vars(outcome) if hasattr(outcome, "__dict__") else outcome)


def test_a_draft_written_again_whole_says_what_fell_out_of_it():
    """A small model rewrote the plan from memory for one change, and lost the check of a missing constant (T31, 2026-12-30)."""
    from agents.planner import build_planning_signal_executor
    saved = ["GOAL: solve dy/dx = kxy.\n- The answer divided by e^(k x^2/2) must be a constant, free of x and y.\n"
             "- A missing constant of integration gets no marks and its own hint."]
    executor, _ = build_planning_signal_executor(save_draft=lambda plan, ready=False: saved.append(plan), saved_plan=lambda: saved[-1])
    reply = executor("save_plan_draft", {"plan": "GOAL: solve dy/dx = kxy.\n- When the constant of integration is missing: no marks, and a hint of its own.\n"
                                                 "- Any letter may name the constant the student chooses."})
    assert "divided by e^(k x^2/2) must be a constant" in reply and "`edits`" in reply
    assert "A missing constant" not in reply, "said in other words: kept"
    assert executor("save_plan_draft", {"edits": [{"old_string": "Any letter", "new_string": "Any one letter"}]}) == SAVED


def test_the_prompt_says_to_save_each_draft_next_to_finalize_plan():
    prompt = _sys()
    line = "Save each complete draft of the plan with save_plan_draft; finalize_plan locks it and builds."
    assert line in prompt
    assert prompt.index(line) < prompt.index("Building starts from the user's Build it button.")


def test_a_draft_the_user_agreed_is_saved_as_ready_to_build():
    """Michele, 2026-10-23: the Planner never builds on its own; it marks the plan ready and the button shows it."""
    from agents.planner import PLANNER_TOOLS, build_planning_signal_executor

    (tool,) = [t for t in PLANNER_TOOLS if t["name"] == "save_plan_draft"]
    assert tool["input_schema"]["properties"]["ready_to_build"]["type"] == "boolean"
    saved = []
    executor, outcome = build_planning_signal_executor(save_draft=lambda plan, ready=False: saved.append((plan, ready)))
    executor("save_plan_draft", {"plan": "GOAL: x", "ready_to_build": True})
    executor("save_plan_draft", {"plan": "GOAL: y", "ready_to_build": "yes"})
    assert saved == [("GOAL: x", True), ("GOAL: y", False)], "only a real true marks it ready"
    assert not outcome.decided(), "ready is not a build"


def test_a_saved_draft_goes_to_the_session_and_ends_nothing():
    from agents.planner import build_planning_signal_executor

    saved = []
    executor, outcome = build_planning_signal_executor(save_draft=saved.append)
    reply = executor("save_plan_draft", {"plan": "  GOAL: x  "})

    assert saved == ["GOAL: x"]
    assert reply == SAVED
    assert not outcome.decided(), "the conversation carries on after a draft"


def test_save_plan_draft_is_refused_without_a_plan_or_a_place_to_save():
    from agents.planner import build_planning_signal_executor

    saved = []
    executor, _ = build_planning_signal_executor(save_draft=saved.append)
    assert executor("save_plan_draft", {"plan": "  "}).startswith("Error:")
    assert saved == []
    bare_executor, _ = build_planning_signal_executor()
    assert bare_executor("save_plan_draft", {"plan": "GOAL: x"}).startswith("Error:")


def test_a_failed_save_is_told_to_the_planner_not_raised():
    from agents.planner import build_planning_signal_executor

    def _push_fails(plan):
        raise RuntimeError("Command failed: git push")

    executor, outcome = build_planning_signal_executor(save_draft=_push_fails)
    reply = executor("save_plan_draft", {"plan": "GOAL: x"})
    assert reply.startswith("Error:") and "git push" in reply
    assert not outcome.decided()


def test_the_review_executor_refuses_save_plan_draft_with_a_pointer():
    executor, outcome = build_review_signal_executor()
    reply = executor("save_plan_draft", {"plan": "GOAL: x"})
    assert reply.startswith("Error:") and "submit_review_decision" in reply and "revised_plan" in reply
    assert not outcome.decided()


def test_the_planner_drafts_the_plan_early_and_refines_it():
    """
    Michele, 2026-10-19: the first draft came "way too late". The old wording
    ("when enough is settled", "explore GOAL and STRUCTURE, don't assume
    them") made the Planner question the user for several turns first. Now a
    full draft comes in the first or second reply and the questions refine it;
    what it assumed about GOAL and STRUCTURE is said, and confirmed first.
    """
    prompt = _sys()
    assert "Present a first full draft early: in your first reply" in prompt
    assert "When enough is settled" not in prompt
    assert "in the first draft, say what you assumed about them; confirm only what the request leaves open" in prompt
    assert "don't assume them from the opening message" not in prompt


def test_the_review_checks_the_feedback_too():
    """
    Michele, 2026-10-19: "does the Planner know it has to function as an
    enricher as well?" It didn't: the review checked the plan and four house
    rules, nothing on feedback. The earlier project's Enricher's three checks, in one line.
    """
    text = _review()
    assert "no hint gives the answer away" in text
    assert "the worked solution names the method" in text
    # Since 2026-10-22 the build checks the silent branches itself (agents/silent_marks.py).
    assert "no branch that loses marks is silent" not in text


def test_the_review_looks_for_an_answer_shown_in_another_part():
    """Review bench, 2026-10-20: Sonnet read "nothing gives an answer away" as the Parsons order only."""
    assert "nothing in it gives any part's answer away, a block or another part's text included" in _review()
