"""
The Analysis pipeline in the app's chat (Michele, 2026-12-01: "we want to be able to use it as any other pipeline"):
when it is the pipeline in use, the Guide gets one more tool, `analyze`, the same steps as the `analyze` skill and
the MCP tool (agents/bank_analysis.py's `step`), with the model calls made by the app (its backend: the person's model
choice for each agent, their key, the cost log) instead of the person's subagents.

WHAT RUNS IN THE BACKGROUND, so the chat keeps answering: the free check (a thread of the server's own: the packaged
app has no Python to start a worker process with) and the model's parts (the reading, the group reviews, the gaps),
each in a thread that carries the chat's session (its model choices). `check` and `ai_status` say what is new.

WHAT IT ACTS ON: a configured bank, by name (as every bank tool of the Guide). A folder or a Moodle export on the
person's own computer is the skill's (a hosted server must not read paths the person types).
"""

import os
import threading
from typing import Optional

from agents import bank_analysis

ANALYZE = "analyze"
_ACTIONS = ("start", "runs", "status", "check", "stop", "organize", "groups", "run_ai", "ai_status", "bank_view",
            "summary", "finding", "decide", "handover_preview", "handover", "finish")

# run -> {part: thread}, and run -> {part: what it said when it ended}
_THREADS: dict = {}
_SAID: dict = {}
_LOCK = threading.Lock()


def in_use() -> bool:
    """Whether the pipeline in use is an analysis pipeline (agents/pipelines.py)."""
    from agents import pipelines
    try:
        return pipelines.chosen().kind == "analysis"
    except pipelines.PipelineProblem:
        return False


def tool(bank_property: dict) -> dict:
    """The Guide's `analyze` tool; `bank_property` is its enum of the configured banks."""
    return {
        "name": ANALYZE,
        "description": (
            "Analyse a bank's questions as a whole made of groups (the Analysis pipeline). In order: start (the bank, "
            "`only` to narrow); check (the free check runs on in the background; call again for news, one short line "
            "to the person each time); organize (the bank organizer proposes groups, each a sequence or a set; show "
            "them with groups; the person's changes go back with groups and `text`); then ask the person, in one "
            "message, which parts that use their AI to run, and run_ai with them (all in the background; ai_status "
            "for news); summary once the check and the parts are done; finding and decide (choice batch: fix it in "
            "the batch); handover_preview, and handover only on the person's own \"Start fixing\"; then the batch is "
            "the Coordinator's. Never present a fault the reading didn't confirm on STACK as a fact."),
        "input_schema": {
            "type": "object",
            "required": ["action"],
            "properties": {
                "action": {"type": "string", "enum": list(_ACTIONS)},
                "bank_name": bank_property,
                "run": {"type": "string", "description": "The run's name, from start."},
                "only": {"type": "array", "items": {"type": "string"},
                         "description": "start: only the questions whose path matches (a glob or a folder)."},
                "outline": {"type": "string", "description": "organize, run_ai: the course's outline, as text."},
                "text": {"type": "string", "description": "groups: the person's edited groups, in the format shown."},
                "reading": {"type": "boolean", "description": "run_ai: the analysis reviewer reads each question."},
                "describe": {"type": "string", "enum": ["none", "missing", "all"],
                             "description": "run_ai, with reading: description files for none, the missing, all."},
                "group_review": {"type": "boolean", "description": "run_ai: a group reviewer for each group."},
                "gaps": {"type": "boolean", "description": "run_ai: what is missing, in the whole set and each group."},
                "finding": {"type": "string", "description": "finding, decide: F1..., or a missing question M1..."},
                "path": {"type": "string", "description": "decide: a question's path, or * for all of the finding's."},
                "choice": {"type": "string", "enum": list(bank_analysis.CHOICES)},
                "how": {"type": "string", "enum": ["list", "replies", "gaps"], "description": "finish: what to give."},
            },
        },
    }


def _in_thread(run: str, part: str, work) -> None:
    """`work()` in a thread carrying this chat's session (its model choices); its last words kept for ai_status."""
    from agents.session import current_session, use_session
    session = current_session()

    def body():
        try:
            with use_session(session):
                said = work()
        except bank_analysis.AnalyzeError as problem:
            said = f"stopped: {problem}"
        except Exception as problem:  # noqa: BLE001 - said in the chat; the server stays up
            said = f"stopped: {type(problem).__name__}: {str(problem)[:200]}"
        with _LOCK:
            _SAID.setdefault(run, {})[part] = str(said)
    thread = threading.Thread(target=body, name=f"analysis-{part}-{run}", daemon=True)
    with _LOCK:
        _THREADS.setdefault(run, {})[part] = thread
    thread.start()


def running(run: str, part: str) -> bool:
    with _LOCK:
        thread = _THREADS.get(run, {}).get(part)
    return bool(thread and thread.is_alive())


def _spawn_check(run: str, home: Optional[str], workers: int) -> int:
    """The check's worker as a thread of this server (bank_analysis.check's `spawn`); its pid is the server's."""
    from agents.stack_api_client import StackApiClient
    client = StackApiClient()
    _in_thread(run, "check", lambda: bank_analysis.work(run, client, workers, home) or "checked")
    return os.getpid()


def organize_in_app(run: str, outline: str = "", ask=None) -> str:
    """The bank organizer, its call made by the app: brief, one call, apply."""
    from agents import review_groups
    ask = ask or bank_analysis.ask_agent
    review_groups.organizer_brief(run, outline)
    folder = bank_analysis._run_dir(run)
    out = os.path.join(folder, "groups")
    with open(os.path.join(out, "instructions.md"), encoding="utf-8") as f:
        words = f.read()
    with open(os.path.join(out, "overview.md"), encoding="utf-8") as f:
        reply = ask("bank_organizer", words, f.read())
    with open(os.path.join(out, "reply.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(reply)
    return review_groups.organizer_apply(run)


def run_ai(run: str, tool_input: dict) -> str:
    """The parts that use the person's AI, each in the background, all at once, none waiting for another."""
    from agents.stack_api_client import StackApiClient
    started = []
    if tool_input.get("reading"):
        client = StackApiClient()
        _in_thread(run, "reading", lambda: bank_analysis.read_in_app(run, client, tool_input.get("describe") or "none"))
        started.append("the reading of each question")
    if tool_input.get("group_review"):
        from agents import group_review
        _in_thread(run, "group_review", lambda: group_review.group_in_app(run))
        started.append("a group reviewer for each group")
    if tool_input.get("gaps"):
        _in_thread(run, "gaps", lambda: bank_analysis.gaps_in_app(run, tool_input.get("outline") or ""))
        started.append("what is missing, in the whole set and each group")
    if not started:
        return "Nothing asked: say which of reading, group_review and gaps to run."
    return "Started in the background: " + "; ".join(started) + ". `ai_status` for news."


def ai_status(run: str) -> str:
    """Which of the model's parts are still running, and what the finished ones said."""
    lines = []
    for part in ("reading", "group_review", "gaps"):
        with _LOCK:
            said = _SAID.get(run, {}).get(part)
            started = part in _THREADS.get(run, {})
        if running(run, part):
            lines.append(f"- {part}: running")
        elif said is not None:
            lines.append(f"- {part}: {said}")
        elif started:
            lines.append(f"- {part}: ended")
    return "\n".join(lines) or "None of the model's parts was started."


def execute(tool_input: dict) -> str:
    """The `analyze` tool, as the Guide calls it. Refusals come back in words."""
    action = tool_input.get("action", "")
    run = tool_input.get("run", "")
    try:
        if action == "start":
            if not tool_input.get("bank_name"):
                return "Error: say which bank (bank_name)."
            return bank_analysis.start(bank=tool_input["bank_name"], only=tool_input.get("only") or [])
        if action == "check":
            return bank_analysis.check(run, wait=45, spawn=_spawn_check)
        if action == "organize":
            return organize_in_app(run, tool_input.get("outline", ""))
        if action == "run_ai":
            return run_ai(run, tool_input)
        if action == "ai_status":
            return ai_status(run)
        if action == "stop":
            return "The check stops when the app does; the groups and results so far are kept."
        if action not in _ACTIONS:
            return f"Error: action is one of {', '.join(_ACTIONS)}."
        return bank_analysis.step({**tool_input, "bank": tool_input.get("bank_name", "")}, None)
    except bank_analysis.AnalyzeError as problem:
        return f"Error: {problem}"
