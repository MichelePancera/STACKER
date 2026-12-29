"""
Analyze in the app's chat (Michele, 2026-12-01: "we want to be able to use it as any other pipeline"): while it is the
way of working picked (agents/modes.py) or the pipeline in use, the Guide gets one more tool, `analyze`.

One `start` does the whole analysis (agents/analysis_run.py) and opens its page, which fills in as it goes; the Guide
then talks about what was found, and about what to fix. Until 2026-12-29 the Guide led every step itself, each a call
and a line in the chat, and nothing but its lines showed how far it was.

WHAT IT ACTS ON: a configured bank, by name (as every bank tool of the Guide). A folder or a Moodle export on the
person's own computer is the skill's (a hosted server must not read paths the person types).
"""

import os

from agents import bank_analysis

ANALYZE = "analyze"
_ACTIONS = ("start", "runs", "summary", "finding", "decide", "groups", "go", "stop", "handover_preview", "handover")
# Over this many questions the parts that use the person's AI wait for their yes: the free check starts by itself.
ASK_FIRST_ABOVE = 60


def in_use() -> bool:
    """Whether this session works with an analysis pipeline (agents/pipelines.py)."""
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
            "Look at a bank's questions as a set: what is wrong, what may mark a right answer wrongly, what could be "
            "better, what is missing. start does it all by itself and opens its page, where the person follows it and "
            "ticks what to fix: say so in a line, and wait for nothing. summary: what it has found, now or at the end, "
            "when they ask. finding, decide (choice batch: to fix): when they choose in the chat instead of on the "
            "page. go, stop: carry it on, stop it. handover_preview, and handover only on their own \"fix them\": an "
            "issue and its batch, for the Coordinator. Never present as a fact a fault nobody checked on STACK."),
        "input_schema": {
            "type": "object",
            "required": ["action"],
            "properties": {
                "action": {"type": "string", "enum": list(_ACTIONS)},
                "bank_name": bank_property,
                "run": {"type": "string", "description": "The run's name, from start or runs."},
                "only": {"type": "array", "items": {"type": "string"},
                         "description": "start: only the questions whose path matches (a folder, or a glob)."},
                "ai": {"type": "boolean", "description": (
                    f"start, go: also the parts that use their AI (each question read, groups, what is missing). By "
                    f"itself up to {ASK_FIRST_ABOVE} questions; for more, only once they said yes.")},
                "outline": {"type": "string", "description": "start: the course's outline, if they gave one."},
                "text": {"type": "string", "description": "groups: the person's edited groups, in the format shown."},
                "finding": {"type": "string", "description": "finding, decide: F1..., or a missing question M1..."},
                "path": {"type": "string", "description": "decide: a question's path, or * for all of the finding's."},
                "choice": {"type": "string", "enum": list(bank_analysis.CHOICES)},
            },
        },
    }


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


def _start(tool_input: dict) -> str:
    from agents import analysis_run
    from agents.show_page_tool import execute_show_page
    bank = tool_input.get("bank_name")
    if not bank:
        return "Error: say which bank (bank_name)."
    run = analysis_run.begin(bank, tool_input.get("only") or [], ai=False, outline=tool_input.get("outline") or "")
    total = analysis_run.view(run)["total"]
    wanted = tool_input.get("ai")
    with_ai = total <= ASK_FIRST_ABOVE if wanted is None else bool(wanted)
    if with_ai:
        analysis_run.go(run, ai=True)
    execute_show_page({"page": "analysis", "bank_name": bank, "run": run}, "concierge")
    return (f"Run `{run}`: {total} questions, on its page now, which fills in by itself. "
            + ("STACK checks them (free) and the AI reads them." if with_ai else
               f"The free check on STACK is running. The parts that use their AI are not: with {total} questions, ask "
               f"first, or they press Read them with the AI on the page."))


def execute(tool_input: dict) -> str:
    """The `analyze` tool, as the Guide calls it. Refusals come back in words."""
    from agents import analysis_run
    action, run = tool_input.get("action", ""), tool_input.get("run", "")
    try:
        if action == "start":
            return _start(tool_input)
        if action == "go":
            analysis_run.go(run, tool_input.get("ai"))
            return "Going on. Its page shows how far it is."
        if action == "stop":
            analysis_run.stop(run)
            return "Stopping: what is done is kept, and `go` carries it on."
        if action not in _ACTIONS:
            return f"Error: action is one of {', '.join(_ACTIONS)}."
        return bank_analysis.step({**tool_input, "bank": tool_input.get("bank_name", "")}, None)
    except bank_analysis.AnalyzeError as problem:
        return f"Error: {problem}"
