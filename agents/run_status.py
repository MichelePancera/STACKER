"""
What the chat says about a run in plain words (cleanup review D2,
2026-10-02): the status line while the agents work, the message when a
run crashes, and the summary when a sitting ends.

WHY: while the agents worked, the only sign was "Working… ⏳"; a crash
showed the raw Python error ("The pipeline crashed: Error code: 529 ..."),
and a finished sitting listed "succeeded=True, stopped_reason=approved".
None of that says what is happening or what to do next.

Pure functions over the session's log records and the run's outcome, so
they can be tested directly. In agents/ since the web app's phase 0
(2026-10-07): the dev UI's chat panel and the web app's server say the
same words.

NOT A RUNNING COST: Michele's call on the review page (D2), "no running
cost at least for now". And the agents' thinking already shows in the chat
(the live bubble and the logged one), so the status line names who is
working and on what, and doesn't repeat the thinking.
"""

import os
from typing import Optional

import anthropic
import openai
import requests

from agents import agent_registry, ai_account
from agents.app_service import CONVERSATIONAL_AGENTS, current_agent
from agents.backend import EmptyFinalReplyError, ModelDeclined, ResponseCutOffError
from agents.question_bank import DraftChangedElsewhere

AGENT_NAMES = {agent.name: agent.title for agent in agent_registry.AGENTS}

# The two agents the user talks to; the last one of them to speak is who a
# new message goes to (agents/app_service.py's current_agent).
_CONVERSATIONAL = CONVERSATIONAL_AGENTS

# What a tool call means, in words, for the status line. A tool missing
# here still gets a line, without its name: "<Agent> is working" (a tester read "judge_findings" there, 2026-12-30).
_TOOL_DOINGS = {
    "survey_bank": "looking through the bank",
    "read_question_description": "reading a question's description",
    "read_question_file": "reading a question",
    "read_question_metadata": "reading a question's history",
    "preview_question": "opening a question in the preview",
    "show_page": "opening a page for you",
    "change_display": "changing how the app looks",
    "write_now": "writing the question",
    "write_several": "writing the questions",
    "put_back": "putting the question back as it was",
    "discard_draft": "throwing the draft away",
    "check_question": "checking the question with STACK",
    "check_questions": "checking the questions with STACK",
    "bring_in": "adding the file's questions to your bank",
    "change_bank": "looking at the bank's settings",
    "try_answer": "trying an answer on the question",
    "start_new_question": "making the question's draft",
    "read_web_page": "reading a web page",
    "search_web": "searching the web",
    "list_repo_files": "listing the bank's files",
    "read_repo_file": "reading a file in the bank",
    "write_repo_file": "writing a file in the bank",
    "delete_repo_file": "deleting a file in the bank",
    "create_repo_branch": "creating a branch",
    "delete_repo_branch": "deleting a branch",
    "merge_branch_to_main": "merging into the bank",
    "view_issue": "reading an issue",
    "read_issue": "reading the issue",
    "edit_issue": "updating the issue",
    "create_or_use_issue": "filing the issue on GitHub (a draft for each question takes a few seconds more)",
    "start_work_on_question": "opening a session on the question",
    "export_to_moodle": "preparing the Moodle file",
    "print_sheet": "preparing the sheet",
    "list_quizzes": "looking through the quizzes",
    "read_quiz": "reading a quiz",
    "save_quiz": "saving the quiz as a draft",
    "export_quiz": "preparing the quiz's Moodle files",
    "finish_session": "wrapping up",
    "hand_to_orchestrator": "handing the request to the orchestrator",
    "read_batch": "reading the batch",
    "set_questions": "writing the batch's list of questions",
    "start_batch": "starting the batch",
    "save_brief": "writing the batch's brief into the request",
    "save_batch_plan": "writing the batch plan",
    "read_batch_plan": "reading the batch plan",
    "set_sources": "naming the batch's documents",
    "send_changes": "sending a Planner a change to its plan",
    "message_planner": "writing to a Planner",
    "read_planner": "reading a Planner's conversation",
    "back_to_concierge": "wrapping up",
    "read_reference_file": "reading the STACK documentation",
    "read_app_docs": "reading the app's documentation",
    "select_sheets": "choosing reference sheets for the Author",
    "save_plan_draft": "writing the plan",
    "finalize_plan": "locking in the plan",
    "judge_findings": "going through what the students found",
    "ask_docs": "asking the STACK documentation",
    "try_maxima": "trying a calculation in STACK",
    "web_search": "searching the web",
    "search_materials": "looking through your materials",
    "read_material": "reading your materials",
    "assign_question": "giving a question to its Planner",
    "suggest_changes": "noting what a question should change",
    "read_reviews": "reading the reviews",
    "submit_review_decision": "recording your decision",
    "abandon_session": "closing the session",
    # The students' own tools (agents/student_view.py).
    "show_question": "reading the question as a student would",
    "check_answer": "checking how STACK reads its answers",
    "submit_answers": "trying answers as a student would",
}

# The students' step (agents/students.py): how long it takes is said, as it is capped (TIME_LIMIT).
_STUDENTS_TRYING = "Trying the draft as students would (about a minute)"

# A step of a build round, by (who logged it, what it logged).
_BUILD_STEPS = {
    ("retriever", "selecting"): "Retriever is choosing reference sheets for the Author",
    ("retriever", "selected"): "Author is writing the draft",
    ("retriever", "reused"): "Author is writing the draft",
    ("author", "proposing"): "Author is writing the draft",
    ("pipeline", "applying_edits"): "Applying the Author's changes",
    ("pipeline", "assembling"): "Putting the draft together",
    ("stack_api", "checking"): "Checking the draft with STACK",
    ("stack_api", "check_failed"): "STACK found a problem, so the Author is having another go",
    ("stack_api", "check_passed"): "The draft passed STACK's checks; the Planner is reviewing it",
    ("breaker", "trying"): _STUDENTS_TRYING,
    ("student", "trying"): _STUDENTS_TRYING,
    ("own_reader", "trying"): _STUDENTS_TRYING,
    ("breaker", "time_up"): "The students' minute is up; they are writing what they found",
    ("student", "time_up"): "The students' minute is up; they are writing what they found",
    ("own_reader", "time_up"): "The students' minute is up; they are writing what they found",
}


def _build_round(records: list) -> Optional[str]:
    """
    "build 2", or "try 2 of 3" of its author's, while a build is under way, None
    for a first one ("round 1", "build round 2 of 3" and "Attempt 2 of 3" stood on
    one screen for the same thing, evals T31, 2026-12-30): the
    newest round_start since the Concierge or Planner last spoke (every
    round opens with one and ends with the Planner's review). None outside
    a build.
    """
    for record in reversed(records):
        if record.get("agent") in _CONVERSATIONAL and record.get("event") in ("message", "tool_call", "question_preview"):
            return None
        if record.get("event") == "round_start":
            number, total = record.get("round"), record.get("max_rounds")
            if number is None or number < 2:
                return None
            return f"try {number} of {total}" if total else f"build {number}"
    return None


def _latest_doing(records: list) -> str:
    """What the newest log record says is happening, in words."""
    for record in reversed(records):
        agent, event = record.get("agent"), record.get("event")
        name = AGENT_NAMES.get(agent)
        if (agent, event) in _BUILD_STEPS:
            return _BUILD_STEPS[(agent, event)]
        if event == "retry":
            return "The AI service is busy, so the agents are waiting a moment and trying again"
        if event == "tool_call" and name:
            tool = record.get("tool_name") or ""
            doing = _TOOL_DOINGS.get(tool, "working")
            return f"{name} is {doing}"
        if event == "round_start":
            return "Starting a build round"
        if agent == "user" and event == "message":
            return f"{AGENT_NAMES[current_agent(records)]} is reading your message"
        if event == "message" and name:
            # An agent has just finished speaking and the run carries on
            # without waiting for the user: the next step hasn't logged yet.
            return "Getting the next step ready"
    return "The agents are starting"


def _being_added(records: list) -> bool:
    """Add to bank was pressed (or the Planner approved) and the merge hasn't happened yet."""
    for record in reversed(records):
        if record.get("event") == "pr_merged":
            return False
        if record.get("event") == "review_decision":
            return record.get("decision") == "APPROVE"
    return False


def _guide_writing(records: list) -> str:
    """
    While the Guide has a question written itself (agents/guide_work.py): its own words, never "Author is writing
    the draft (build round 1 of 3)", which said nothing of how long to a teacher in a hurry (blind test, 2026-12-28).
    "" otherwise.
    """
    for record in reversed(records):
        event, agent = record.get("event"), record.get("agent")
        if event == "touching_up":
            return "You can use the question now; its author is taking a second look at the details…"
        if event == "guide_working" and not record.get("of_set"):
            return f"{(record.get('message') or '').rstrip('…. ')} (usually one to four minutes in all)…"
        if agent == "concierge" and event in ("question_preview", "guide_changed"):
            return "The question is on the page; the Guide is telling you what it did…"
        if agent == "user" or (agent == "concierge" and event in ("message", "tool_call")):
            return ""
    return ""


# How long before there is something to read, measured on Haiku: a wait with no measure was left at 100 seconds, with the
# plan a minute away (T13, 2026-12-30). A step said once in the chat had scrolled away under the thinking.
_TAKES = {"planner": "a first plan takes about a minute", "ben_planner": "his whole plan takes two to four minutes",
          "ben_author": "writing and checking it takes a few minutes"}


def _planned(records: list) -> bool:
    """Whether the Planner has already said something of its own in this sitting: what follows is a reply, not a plan."""
    given = max((n for n, r in enumerate(records) if r.get("event") == "handed_over"), default=0)
    return any(r.get("agent") == "planner" and r.get("event") == "message" for r in records[given:])


def activity_line(records: list, live_agent: Optional[str] = None) -> str:
    """
    The status line while an agent is working: who, doing what, and which
    build round. `records` are this sitting's log records; `live_agent` is
    who is streaming thinking right now (agents/live_thinking.py), if
    anyone, which is the surest sign of who is working.
    """
    writing = _guide_writing(records)
    if writing:
        return writing
    name = AGENT_NAMES.get(live_agent or "")
    if _being_added(records):
        # After Add to bank the Planner writes the description kept with the question (team run 3: "thinking"
        # for 20 s after Add to bank read as stuck).
        doing = "Adding it to the bank: the Planner is writing the description kept with it"
    else:
        doing = f"{name} is thinking" if name else _latest_doing(records)
        # From its first second, not only once its thinking streams (T13, twice).
        working = live_agent if name else next((key for key in _TAKES if doing.startswith(f"{AGENT_NAMES.get(key)} is ")), "")
        if working in _TAKES and not (working == "planner" and _planned(records)):
            doing += f" ({_TAKES[working]})"
    build_round = _build_round(records)
    return f"{doing} ({build_round})…" if build_round else f"{doing}…"


def _which_command(text: str) -> str:
    """
    ' (`git push`)': the failed command's own words, without its arguments,
    which can name folders or carry a message. The browser gets the plain
    sentence only (agents/display_projection.py), and before this it
    couldn't say which command failed (finding 2 of the live batch test,
    2026-10-22).
    """
    words = []
    for word in text.split("\n", 1)[0][len("Command failed: "):].split():
        if word.startswith("-") or not word.isalpha():
            break
        words.append(word)
        if len(words) == 3:
            break
    return f" (`{' '.join(words)}`)" if words else ""


# The AI services by the address their calls go to: (host ends with, its name, the variable its key is kept in).
_SERVICES = (("anthropic.com", "Anthropic (Claude)", "ANTHROPIC_API_KEY"), ("x.ai", "xAI (Grok)", "XAI_API_KEY"),
             ("openrouter.ai", "OpenRouter", "OPENROUTER_API_KEY"), ("openai.com", "OpenAI", "OPENAI_API_KEY"),
             ("deepseek.com", "DeepSeek", "DEEPSEEK_API_KEY"))


def _out_of_credit(exc) -> str:
    """
    Whose account is empty, the ways on, and what needs no AI. "Top it up on the provider's website, then start a new
    session" left a newcomer stuck (blind tester, 2026-12-29): which provider, and was the work lost?
    """
    host = getattr(getattr(getattr(exc, "request", None), "url", None), "host", "") or ""
    empty = next((service for service in _SERVICES if host == service[0] or host.endswith("." + service[0])), None)
    others = [name for _, name, env in _SERVICES if os.environ.get(env, "").strip() and (empty is None or env != empty[2])]
    whose = f"Your {empty[1]} account" if empty else "The account behind the AI key"
    ways = "Top it up on their website and ask again"
    # Only when it is known which one is empty: otherwise "you also have a key for" could name the empty one.
    if empty and others:
        ways += f", or choose a model from {' or '.join(others)} in Settings: you have a key for it"
    return (f"{whose} is out of credit, so the AI stopped here. {ways}. What was saved is still there. Writing a question "
            "yourself, checking it with STACK and downloading it for Moodle need no AI.")


# Where a key is put right: the installed app has no .env (2026-12-30; the message had sent lecturers to a file they don't have).
_KEYS_PLACE = "Put it right in Settings > AI keys (in a developer's copy: the .env file, then restart)"


def describe_crash(exc: BaseException) -> str:
    """
    What a crashed run's error means and what to do about it, in plain
    words. The technical details stay available (the chat panel shows them
    folded away under this), so this only has to say what the user can act
    on. Unknown errors get an honest general sentence, never a guess.
    """
    text = str(exc)
    lowered = text.lower()
    if "needs an api key" in lowered or "api_key client option must be set" in lowered:
        return (f"The model this assistant uses needs an API key that isn't set up. {_KEYS_PLACE}, or choose a model you "
                "have a key for, then ask again.")
    sdk_errors = (anthropic, openai)
    if any(isinstance(exc, sdk.AuthenticationError) for sdk in sdk_errors):
        return ("The AI service refused the API key: it may be mistyped, expired or revoked. "
                f"{_KEYS_PLACE}, then ask again.")
    if ai_account.for_credit(exc):
        return _out_of_credit(exc)
    if any(isinstance(exc, sdk.PermissionDeniedError) for sdk in sdk_errors):
        return ("The AI service refused the request: this API key isn't allowed to use that model. "
                "Choose another model in the top bar, or check the account on the provider's website.")
    if any(isinstance(exc, sdk.RateLimitError) for sdk in sdk_errors):
        return ("The AI service is limiting how many requests this account can make, and it was "
                "still busy after several tries. Wait a minute or two, then ask again.")
    if any(isinstance(exc, sdk.APIConnectionError) for sdk in sdk_errors):
        return ("Couldn't reach the AI service. Check the internet connection, then ask "
                "again.")
    if any(isinstance(exc, sdk.InternalServerError) for sdk in sdk_errors):
        return ("The AI service is having problems right now (overloaded or down), and it still "
                "was after several tries. Wait a few minutes, then ask again.")
    if isinstance(exc, ModelDeclined):
        return ("The AI model declined to answer this request: its provider's safety checks stopped it, sometimes by mistake. "
                "Nothing was lost. Say it in other words, or choose another model in the top bar.")
    if isinstance(exc, ResponseCutOffError):
        return ("An agent's reply grew too long and was cut off before it finished, so it couldn't "
                "be used. Starting again usually works; if it keeps happening, ask for a smaller "
                "change at a time.")
    if isinstance(exc, EmptyFinalReplyError):
        return ("An agent replied with nothing twice in a row. Starting a new session usually "
                "works.")
    if isinstance(exc, requests.exceptions.ConnectionError):
        return ("Couldn't reach a service the app uses, most likely the STACK checker. Settings > STACK says which STACK "
                "server checks your questions and whether it answers (your own server: start it), then ask again.")
    if isinstance(exc, DraftChangedElsewhere):
        return text  # already in plain words: who saved the draft, when, and what to do (issue #43)
    if text.startswith("Command failed: gh"):
        return ("A GitHub command failed" + _which_command(text) + ". Check that you're logged in "
                "(run `gh auth status` in a terminal) and that you can reach the bank's repository. "
                "The draft stays on its branch.")
    if text.startswith("Command failed: git"):
        return ("A git command on the question bank failed" + _which_command(text) + ". The bank's "
                "folder may have changes or a state git didn't expect. The draft stays on its branch; "
                "git's own message is in the session's log.")
    return ("Something went wrong inside the agents, and the run stopped. Everything committed "
            "before this stays on its branch. Start a new session to carry on; if it happens "
            "again, the details below say where.")


def reason_in_words(exc: BaseException) -> str:
    """
    Why one piece of a longer piece of work failed (a part of an analysis, a question of a list), for its line on the
    page. A provider's refusal is said as describe_crash says it: a newcomer met its error code and request id three
    times on one page (blind tester, 2026-12-29). Anything else keeps its own words, which our own errors write to be read.
    """
    if isinstance(exc, (anthropic.APIError, openai.APIError, ResponseCutOffError, EmptyFinalReplyError)):
        return describe_crash(exc)
    return str(exc).removeprefix("Error: ")[:600] or type(exc).__name__


# How a question's session ended, for the summary when a sitting finishes.
# Keyed by agents/planned_authoring.py's PlannedPipelineResult.stopped_reason.
_SESSION_ENDINGS = {
    "approved": "approved and merged into the bank",
    "paused": "paused: everything so far is saved on its branch, to pick up later",
    "abandoned_during_planning": "abandoned while planning; nothing was built",
    "abandoned_after_review": "abandoned after review; what was built was discarded",
    "stopped_after_stub_creation": "reserved as an empty question, to fill in later",
    "left_for_navigation": "left to work on something else; its session stays open",
    "invalid_save_path": "didn't start: the path for the new question wasn't valid",
    "save_path_collision": "didn't start: a question already exists at that path",
    "edit_target_missing": "didn't start: the question isn't in the bank's main branch",
    "bank_not_found": "didn't start: no configured bank has that name",
    "resume_target_unreadable": "didn't start: its unfinished session couldn't be read",
}


def describe_session_ending(relative_path: Optional[str], stopped_reason: str) -> str:
    """One line per question worked on in a sitting: "<question>: approved and merged into the bank"."""
    ending = _SESSION_ENDINGS.get(stopped_reason, f"ended ({stopped_reason.replace('_', ' ')})")
    return f"{relative_path or 'A question'}: {ending}"
