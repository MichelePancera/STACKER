"""
agents/run_status.py: what the chat says about a run in plain words (cleanup
review D2, 2026-10-02) — the status line while the agents work, a crash
explained, and the summary when a sitting ends. Built from log records
shaped like the ones real sittings logged.
"""

import anthropic
import httpx
import openai
import requests

from agents.backend import ResponseCutOffError
from agents.run_status import activity_line, describe_crash, describe_session_ending


def _record(agent, event, message="", **details):
    return {"agent": agent, "event": event, "message": message, **details}


# --- The status line ----------------------------------------------------------

def test_the_line_names_who_is_thinking_right_now():
    records = [_record("user", "message", "edit U15.B01")]
    assert activity_line(records, live_agent="author") == "AI author is thinking…"


def test_a_first_plan_says_how_long_it_takes_and_a_reply_does_not():
    # A tester left Ben's planner at 100 seconds, the plan a minute away (T13, 2026-12-30).
    records = [_record("user", "message", "completing the square")]
    assert activity_line(records, live_agent="planner") == "Planner is thinking (a first plan takes about a minute)…"
    assert "two to four minutes" in activity_line(records, live_agent="ben_planner")
    records += [_record("planner", "message", "Here is the plan."), _record("user", "message", "smaller numbers")]
    assert activity_line(records, live_agent="planner") == "Planner is thinking…"


def test_after_the_users_message_the_agent_they_talk_to_is_reading_it():
    records = [
        _record("concierge", "message", "Handing you to the Planner."),
        _record("planner", "message", "Here is the plan."),
        _record("user", "message", "looks good"),
    ]
    assert activity_line(records) == "Planner is reading your message…"


def test_a_tool_call_is_said_in_words():
    records = [_record("user", "message", "go to the MOOC bank"),
               _record("concierge", "tool_call", "survey_bank({...})", tool_name="survey_bank")]
    assert activity_line(records) == "Guide is looking through the bank…"


def test_while_the_guide_has_a_question_written_the_line_says_how_long_not_a_round():
    """Regression, 2026-12-28: "Author is writing the draft (build round 1 of 3)" said nothing to a teacher in a hurry."""
    records = [_record("user", "message", "a question on fractions"),
               _record("concierge", "guide_working", "Writing the question…"),
               _record("author", "tool_call", "read_reference_file({...})", tool_name="read_reference_file")]
    line = activity_line(records)
    assert line.startswith("Writing the question (usually one to four minutes") and "round" not in line
    records.append(_record("concierge", "message", "Here it is."))
    assert "one to four minutes" not in activity_line(records)


def test_an_unknown_tool_still_gets_a_line():
    records = [_record("planner", "tool_call", "new_tool()", tool_name="new_tool")]
    assert activity_line(records) == "Planner is working (a first plan takes about a minute)…"   # never the tool's own name


def test_a_build_step_carries_its_round():
    records = [
        _record("planner", "message", "Plan locked in."),
        _record("pipeline", "round_start", "=== Plan<->Build<->Review round 2 ===", round=2),
        _record("retriever", "selected", "selected 6 sheet(s)"),
        _record("author", "proposing", "proposing a change..."),
        _record("pipeline", "assembling", "assembling fields into XML..."),
        _record("stack_api", "checking", "checking the result (render + test)..."),
    ]
    assert activity_line(records) == "Checking the draft with STACK (build 2)…"


def test_the_students_step_says_how_long_it_takes():
    """Michele, 2026-11-02: "students should not take so long"; they have a minute, and the line says so."""
    records = [
        _record("pipeline", "round_start", "=== Plan<->Build<->Review round 1 ===", round=1),
        _record("stack_api", "check_passed", "passed"),
        _record("breaker", "trying", "Trying the question as a student…"),
    ]
    assert activity_line(records) == "Trying the draft as students would (about a minute)…"
    records.append(_record("student", "tool_call", "submit_answers(...)", tool_name="submit_answers"))
    assert activity_line(records) == "Typical student is trying answers as a student would…"
    records.append(_record("student", "time_up", "Time's up"))
    assert activity_line(records).startswith("The students' minute is up")


def test_a_round_with_a_known_limit_says_of_how_many():
    records = [_record("pipeline", "round_start", "=== Authoring round 2/3 ===", round=2, max_rounds=3),
               _record("author", "proposing")]
    assert activity_line(records, live_agent="author") == "AI author is thinking (try 2 of 3)…"


def test_no_round_is_shown_once_the_planner_has_spoken_again():
    """A round ends with the Planner's review: the next Planner turn is not part of the build."""
    records = [
        _record("pipeline", "round_start", "round 1", round=1),
        _record("planner", "draft_ready", "Draft ready for review."),
        _record("planner", "message", "The draft passes. Approve?"),
        _record("user", "message", "approve"),
    ]
    assert activity_line(records) == "Planner is reading your message…"


def test_a_retry_says_the_service_is_busy():
    records = [_record("author", "retry", "Transient error (RateLimitError) — retrying in 2.1s")]
    assert "busy" in activity_line(records)


def test_before_anything_is_logged():
    assert activity_line([]) == "The agents are starting…"


# --- A crash, explained -------------------------------------------------------

_REQUEST = httpx.Request("POST", "https://api.example.test/v1/messages")


def _response(status):
    return httpx.Response(status, request=_REQUEST)


def test_a_rejected_key_says_to_check_the_key():
    exc = anthropic.AuthenticationError("invalid x-api-key", response=_response(401), body=None)
    assert "refused the API key" in describe_crash(exc)


def test_an_account_out_of_credit_says_so_whatever_the_provider():
    claude = anthropic.BadRequestError("Your credit balance is too low to access the Anthropic API.",
                                       response=_response(400), body=None)
    grok = openai.PermissionDeniedError("Your team has no credits left.", response=_response(403), body=None)
    assert "out of credit" in describe_crash(claude)
    assert "out of credit" in describe_crash(grok)


def test_out_of_credit_names_whose_and_the_ways_on(monkeypatch):
    """A newcomer read "the provider's website" and didn't know which, or what still worked (2026-12-29)."""
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    exc = anthropic.BadRequestError("Your credit balance is too low to access the Anthropic API.",
                                    response=httpx.Response(400, request=request), body=None)
    for env in ("XAI_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY", "DEEPSEEK_API_KEY"):
        monkeypatch.delenv(env, raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key")
    said = describe_crash(exc)
    assert "Anthropic (Claude) account is out of credit" in said and "need no AI" in said
    assert "you have a key" not in said, "the empty one is not a way on"
    monkeypatch.setenv("OPENROUTER_API_KEY", "a-key")
    assert "choose a model from OpenRouter" in describe_crash(exc)


def test_an_overloaded_service_says_to_wait():
    exc = anthropic.InternalServerError("Overloaded", response=_response(529), body=None)
    assert "Wait a few minutes" in describe_crash(exc)


def test_no_connection_says_to_check_the_internet():
    assert "internet connection" in describe_crash(openai.APIConnectionError(request=_REQUEST))


def test_a_missing_key_points_to_the_settings_warning():
    exc = ValueError("Grok 4.6 needs an API key, and XAI_API_KEY isn't set. ...")
    assert "needs an API key" in describe_crash(exc)


def test_a_draft_a_colleague_saved_first_is_said_as_it_is_not_as_a_git_failure():
    """Issue #43: the blind team's coordinator saw git's "! [rejected] ... (fetch first)" three times."""
    from agents.question_bank import DraftChangedElsewhere
    words = "cai saved a newer version of this draft at 08:08 while this one was being written, ..."
    assert describe_crash(DraftChangedElsewhere(words)) == words


def test_a_cut_off_reply_is_explained():
    exc = ResponseCutOffError.__new__(ResponseCutOffError)
    assert "cut off" in describe_crash(exc)


def test_the_stack_checker_being_down_names_how_to_start_it():
    assert "STACK checker" in describe_crash(requests.exceptions.ConnectionError("localhost:3080 refused"))


def test_no_message_sends_a_lecturer_to_a_file_only_a_developer_has():
    """2026-12-30: a refused key said ".env file", STACK down said "docker compose in the stack-api folder"."""
    response = httpx.Response(401, request=_REQUEST)
    for exc in (ValueError("Grok 4.6 needs an API key, and XAI_API_KEY isn't set."),
                anthropic.AuthenticationError("bad key", response=response, body=None)):
        assert "Settings > AI keys" in describe_crash(exc) and "⚙️" not in describe_crash(exc)
    said = describe_crash(requests.exceptions.ConnectionError("localhost:3080 refused"))
    assert "Settings > STACK" in said and "docker" not in said


def test_a_request_the_model_declined_is_told_as_that():
    from agents.backend import ModelDeclined
    said = describe_crash(ModelDeclined("The model declined to answer (stop_reason 'refusal')."))
    assert "declined" in said and "other words" in said and "too long" not in said


def test_a_github_command_failure_says_to_check_the_login():
    exc = RuntimeError("Command failed: gh pr create --base main\nHTTP 401: Bad credentials")
    assert "gh auth status" in describe_crash(exc)


def test_an_unknown_error_gets_an_honest_general_sentence():
    message = describe_crash(KeyError("relative_path"))
    assert "Something went wrong" in message
    assert "relative_path" not in message, "the technical detail belongs in the folded-away details"


# --- A finished sitting -------------------------------------------------------

def test_each_question_of_a_sitting_is_summed_up_in_words():
    assert describe_session_ending("algebra/q1/q1.xml", "approved") == "algebra/q1/q1.xml: approved and merged into the bank"
    assert "paused" in describe_session_ending("algebra/q2/q2.xml", "paused")


def test_an_ending_without_wording_still_reads_as_words():
    assert describe_session_ending(None, "some_new_reason") == "A question: ended (some new reason)"


def test_a_failed_git_command_is_named_without_its_arguments():
    """Live batch test 2026-10-22, finding 2: nobody could see which git command had failed."""
    text = describe_crash(RuntimeError("Command failed: git push -u origin question-edit/x\nfatal: C:/Users/secret"))
    assert "(`git push`)" in text and "question-edit" not in text and "C:/" not in text
    assert "session's log" in text and "draft stays on its branch" in text
    assert "(`gh pr merge`)" in describe_crash(RuntimeError("Command failed: gh pr merge question-edit/x --merge\nno"))


def test_after_add_to_bank_the_line_says_the_description_is_being_written():
    # Team run 3 (2026-11-01): "Planner is thinking" for 20 s after Add to bank read as stuck.
    records = [{"agent": "interface", "event": "review_decision", "decision": "APPROVE"}]
    assert activity_line(records, live_agent="planner").startswith("Adding it to the bank:")
    assert not activity_line(records + [{"agent": "pipeline", "event": "pr_merged"}], live_agent="planner").startswith("Adding")


def test_how_long_is_said_before_any_thinking_streams():
    """Two testers waited for Ben's plan at "is working…", with no measure of it: his thinking comes late (T13, 2026-12-30)."""
    records = [_record("user", "message", "completing the square"), {**_record("ben_planner", "tool_call", ""), "tool_name": "x"}]
    assert activity_line(records) == "Ben's planner is working (his whole plan takes two to four minutes)…"
