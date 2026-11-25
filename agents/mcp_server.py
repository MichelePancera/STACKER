"""
STACKER's checks as MCP tools, for a person working in their own CLI (Claude
Code, and any client that speaks MCP): the second way of using STACKER, beside
the app (docs/skills_and_tools_design.md; Michele, 2026-11-23/24).

THIS FIRST PIECE (the design note's build steps 1 and 2, 2026-11-24 night):
the code tools only, every one plain code, no model and no API key, nothing
written to a bank. A teacher in Claude Code can write or edit a question and
have it checked exactly as the app's build checks it:

- `list_banks`: the configured banks (question_banks.json), with their layout.
- `local_checks`: the Author's fields, through every check the build runs before
  the STACK-API (agents/authoring_loop.py's local_checks, the same function).
- `check_question`: STACK's render and tests, one seed per call, the display
  check and the placeholder check (StackApiClient.check_question).
- `observe_qtests`: the answers the build tries (model answers, other forms,
  near misses, named mistakes, a letter in a numeric matrix, follow-through),
  their outcomes on every variant, the problems that would fail a round, and
  the question with the steady outcomes kept as test cases.
- `display_check`: each variant rendered and read for "x - -3", "1x" and the like.
- `unreached_routes`: the routes through each PRT that no test case reaches.
- `preview`: the interactive preview (real inputs, live validation, Submit) as
  an HTML file to open in a browser.

THE CONDUCTOR (build step 4, 2026-11-25): `next_step` and `submit`
(agents/conductor.py) run the app's build from an agreed plan: the reference
desk's finder and readers, then the Author, each a subagent of the plugin
(plugin/stacker/, tools/build_plugin.py) that fetches its own step and hands
it back; our code checks each reply as the app does. `read_reference_file`
is the Author's own tool, so its instructions hold here too.

Not here yet (the design note's later steps, waiting for Michele's comments):
the Planner and review steps, the skill pack, the students as subagents, the
bank tools (save, PR, merge).

THE PROTOCOL: JSON-RPC 2.0, one message per line on stdin/stdout, written by
hand as tools/blind_browser_mcp.py does, so no new package. Other option: the
official `mcp` Python package (one more dependency for a protocol this small).

To add it to Claude Code, from this project's folder:

    claude mcp add stacker -- python -m agents.mcp_server

A question is given as a file (`path`, relative to the folder the server was
started in) or as text (`xml`). STACK-API: STACK_API_URL in .env, as for the app.
"""

import json
import os
import sys
import tempfile
from typing import Callable, Optional

SERVER_NAME = "stacker"
SERVER_VERSION = "0.1"

# A student's own tools, as in the app (agents/student_view.py), on a run's passing question: what a student
# sees, never the XML.
from agents.student_view import STUDENT_TOOLS as _STUDENT_TOOLS  # noqa: E402

_QUESTION = {
    "path": {"type": "string", "description": "A question's Moodle XML file."},
    "xml": {"type": "string", "description": "The question's Moodle XML itself, instead of a path."},
}

TOOLS = [
    {"name": "list_banks",
     "description": "The question banks configured on this computer, each with its name, folder and layout.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "local_checks",
     "description": ("Check a question written as STACKER's fields (the Author's format) with every check the "
                     "app's build runs before STACK itself: the fields read, every input graded, every node "
                     "described, forbidden names, wrong argument counts, a missing +c, a mark lost with no "
                     "hint, full marks for the form alone, answers read too early, functions STACK lacks. "
                     "With no problem and `save_as`, the assembled question is written there as XML."),
     "inputSchema": {"type": "object", "properties": {
         "fields": {"type": "string", "description": "The fields, as text."},
         "fields_path": {"type": "string", "description": "A file holding the fields, instead of `fields`."},
         "existing_path": {"type": "string", "description": "The question's XML before this change, when editing one."},
         "title": {"type": "string", "description": "The question's name."},
         "plan": {"type": "string", "description": "The plan or request, for the checks a plan may allow."},
         "save_as": {"type": "string", "description": "Where to write the assembled XML when every check passes."}}}},
    {"name": "check_question",
     "description": ("STACK's own check of a question: it renders, its test cases pass on each deployed variant "
                     "(one variant per call), every variant reads well, nothing a student sees is placeholder "
                     "text. Says PASSED or FAILED, with STACK's messages."),
     "inputSchema": {"type": "object", "properties": dict(_QUESTION)}},
    {"name": "observe_qtests",
     "description": ("Try the answers the app's build tries on every variant: the model answers (they must get "
                     "full marks), other correct forms, near misses, the mistakes the tree names, a letter in a "
                     "numeric matrix, an answer times a new letter, follow-through. Returns what each got, the "
                     "problems that would fail a build round, and with `save_as` the question with the steady "
                     "outcomes kept as test cases."),
     "inputSchema": {"type": "object", "properties": {**_QUESTION, "save_as": {
         "type": "string", "description": "Where to write the question with the kept test cases."}}}},
    {"name": "display_check",
     "description": ("Render each variant (its deployed seeds, else 1 to 10) and read what a student sees for "
                     "slips: 'x - -3', '1x', '+ -', a line break before a value."),
     "inputSchema": {"type": "object", "properties": dict(_QUESTION)}},
    {"name": "unreached_routes",
     "description": "The routes through each answer tree (PRT) that no test case of the question reaches.",
     "inputSchema": {"type": "object", "properties": dict(_QUESTION)}},
    {"name": "next_step",
     "description": ("STACKER's build, run by its own code while you and its subagents write. Start a run with "
                     "an agreed plan (`plan` or `plan_path`); continue one with `run`. Says the open step and "
                     "which subagent to start; with `full`, the step's own instructions, message and ticket, for "
                     "whoever does it. Today: the reference desk, then the Author, to a question written as an "
                     "import-safe file."),
     "inputSchema": {"type": "object", "properties": {
         "run": {"type": "string", "description": "The run to continue."},
         "full": {"type": "boolean", "description": "The step's text and ticket, for whoever does the step."},
         "part": {"type": "integer", "description": "A docs reader's part, when the step is the readers'."},
         "student": {"type": "string", "description": "Which student, when the step is the students'."},
         "plan": {"type": "string", "description": "To start a run: the agreed plan, as text."},
         "plan_path": {"type": "string", "description": "To start a run: a file holding the plan."},
         "title": {"type": "string", "description": "The question's name."},
         "existing_path": {"type": "string", "description": "The question's XML when revising one."},
         "bank": {"type": "string", "description": "A configured bank's name, for its rules and STACK version; nothing is written to it."},
         "save_as": {"type": "string", "description": "Where to write the question when it passes."}}}},
    {"name": "submit",
     "description": ("Hand back the open step's result with its ticket. Checked as the app's build checks a "
                     "round; the answer is next (passed), retry (the precise error; call next_step) or stop (why)."),
     "inputSchema": {"type": "object", "required": ["run", "ticket", "result"], "properties": {
         "run": {"type": "string"},
         "ticket": {"type": "string", "description": "The ticket next_step gave for this step."},
         "part": {"type": "integer", "description": "A docs reader's part, for that reader's reply."},
         "student": {"type": "string", "description": "Which student, for that student's findings."},
         "result": {"type": "string", "description": "The step's whole reply (the Author's: the fields or a diff)."}}}},
    *[{"name": tool["name"],
       "description": tool["description"] + " (A student of a STACKER run: give the run and your name.)",
       "inputSchema": {**tool["input_schema"], "properties": {
           "run": {"type": "string"}, "student": {"type": "string"}, **tool["input_schema"]["properties"]},
           "required": ["run", "student", *tool["input_schema"].get("required", [])]}}
      for tool in _STUDENT_TOOLS],
    {"name": "read_reference_file",
     "description": ("Read one STACK reference file (a cheat-sheet, a documentation page or an example question) "
                     "by its exact path. The path 'menu' lists every document."),
     "inputSchema": {"type": "object", "required": ["path"], "properties": {
         "path": {"type": "string", "description": "e.g. 'stack-docs/Authoring/Inclusions.md', or 'menu'."}}}},
    {"name": "preview",
     "description": ("The interactive preview of a question as an HTML file: real answer boxes, live validation, "
                     "a Submit button graded by STACK. Returns the file's path, to open in a browser."),
     "inputSchema": {"type": "object", "properties": {**_QUESTION,
         "seed": {"type": "integer", "description": "One variant, by its seed."},
         "save_as": {"type": "string", "description": "Where to write the HTML; a temporary file when left out."}}}},
]


class ToolError(Exception):
    """A tool's failure, said in words to the person's model."""


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError as exc:
        raise ToolError(f"Couldn't read {path}: {exc.strerror or exc}") from exc


def _write(path: str, text: str) -> str:
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return os.path.abspath(path)


def _question(args: dict) -> str:
    """The question's XML, from `xml` or `path`."""
    if (args.get("xml") or "").strip():
        return args["xml"]
    if args.get("path"):
        return _read(args["path"])
    raise ToolError("Give the question as `path` (a Moodle XML file) or `xml` (its text).")


def _default_client():
    from agents.stack_api_client import StackApiClient
    return StackApiClient()


# --- the tools ------------------------------------------------------------------------------------

def _list_banks(args: dict, client) -> str:
    from agents.question_banks import list_known_banks
    banks = list_known_banks()
    if not banks:
        return "No bank is configured (question_banks.json, or QUESTION_BANK_ROOT in .env)."
    return "\n".join(f"- {b.name}: {b.path} ({b.layout})" for b in banks)


def _local_checks(args: dict, client) -> str:
    from agents.authoring_loop import local_checks
    fields = args.get("fields") or (_read(args["fields_path"]) if args.get("fields_path") else "")
    if not fields.strip():
        raise ToolError("Give the fields as `fields` (text) or `fields_path` (a file).")
    existing_xml = _read(args["existing_path"]) if args.get("existing_path") else ""
    existing_fields = ""
    if existing_xml:
        from agents.question_fields_bridge import render_fields_view
        from agents.question_model import parse_question_xml
        existing_fields = render_fields_view(parse_question_xml(existing_xml))
    xml, problems = local_checks(fields, existing_fields, args.get("plan", ""), existing_xml,
                                 args.get("title") or "Question", client)
    if problems:
        return "FAILED, before STACK:\n" + "\n".join(f"- {p}" for p in problems)
    said = "PASSED every check before STACK. Next: check_question, then observe_qtests."
    if args.get("save_as") and xml:
        said += f"\nThe question, as XML: {_write(args['save_as'], xml)}"
    return said


def _check_question(args: dict, client) -> str:
    result = client.check_question(_question(args))
    if result.connection_error:
        raise ToolError(f"STACK couldn't be reached: {result.connection_error}")
    lines = [("PASSED" if result.passed else "FAILED") + (":" if result.messages else ".")]
    lines += [f"- {m}" for m in result.messages]
    if result.observations:
        lines.append("Test cases expecting less than full marks whose outcome differed (judge each: the test "
                     "or the grading is wrong):")
        lines += [f"- {o}" for o in result.observations]
    return "\n".join(lines)


def _observe_qtests(args: dict, client) -> str:
    from agents.qtest_observation import observe_qtests
    observation = observe_qtests(_question(args), client)
    if not observation.observed:
        raise ToolError("STACK didn't answer (is the STACK-API running?), or the question has no input with "
                        "a model answer and no answer tree.")
    lines = []
    if observation.problems:
        lines.append("PROBLEMS (each fails a round in the app's build):")
        lines += [f"- {p}" for p in observation.problems]
    else:
        lines.append("No problem.")
    if observation.table:
        lines.append(observation.table)
    if args.get("save_as"):
        lines.append(f"The question with {len(observation.kept)} kept test case(s): "
                     f"{_write(args['save_as'], observation.xml)}")
    return "\n".join(lines)


def _display_check(args: dict, client) -> str:
    from agents.display_check import display_problems
    from agents.stack_api_client import _DEPLOYED_SEED, CHECK_SEEDS
    xml = _question(args)
    seeds = _DEPLOYED_SEED.findall(xml) or [str(n) for n in range(1, CHECK_SEEDS + 1)]
    problems = display_problems(xml, client, seeds)
    if not problems:
        return f"Every variant reads well ({len(seeds)} rendered)."
    return f"On {len(seeds)} variants:\n" + "\n".join(f"- {p}" for p in problems)


def _unreached_routes(args: dict, client) -> str:
    from agents.answer_probes import unreached_routes
    routes = unreached_routes(_question(args), set())
    return ("No test case reaches:\n" + "\n".join(f"- {r}" for r in routes)) if routes else \
        "Every route has a test case reaching it."


def _preview(args: dict, client) -> str:
    from ui.interactive_preview import build_interactive_preview_html
    html = build_interactive_preview_html(_question(args), seed=args.get("seed"))
    path = args.get("save_as") or os.path.join(tempfile.mkdtemp(prefix="stacker-preview-"), "preview.html")
    return f"The preview: {_write(path, html)} (open it in a browser; STACK grades each Submit)."


def _next_step(args: dict, client) -> str:
    from agents import conductor
    try:
        full = bool(args.get("full"))
        if args.get("run"):
            return conductor.next_step(args["run"], args.get("part"), full=full, student=args.get("student", "")).text
        plan = args.get("plan") or (_read(args["plan_path"]) if args.get("plan_path") else "")
        existing = _read(args["existing_path"]) if args.get("existing_path") else ""
        state = conductor.start(plan, args.get("title", ""), existing, args.get("bank", ""), args.get("save_as", ""))
        return conductor.next_step(state["run"], full=full).text
    except (conductor.ConductorError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


def _submit(args: dict, client) -> str:
    from agents import conductor
    try:
        answer = conductor.submit(args.get("run", ""), args.get("ticket", ""), args.get("result", ""),
                                  client_factory=lambda: client, part=args.get("part"),
                                  student=args.get("student", ""))
    except conductor.ConductorError as exc:
        raise ToolError(str(exc)) from exc
    return f"{answer.verdict.upper()}: {answer.text}"


def _student_tool(name: str):
    def run_it(args: dict, client) -> str:
        from agents import conductor
        given = {key: value for key, value in args.items() if key not in ("run", "student")}
        try:
            return conductor.student_tool(args.get("run", ""), args.get("student", ""), name, given, lambda: client)
        except conductor.ConductorError as exc:
            raise ToolError(str(exc)) from exc
    return run_it


def _read_reference_file(args: dict, client) -> str:
    from agents.reference_loader import read_on_demand_file
    return read_on_demand_file(args.get("path", ""))


HANDLERS: dict = {
    "list_banks": _list_banks,
    "local_checks": _local_checks,
    "check_question": _check_question,
    "observe_qtests": _observe_qtests,
    "display_check": _display_check,
    "unreached_routes": _unreached_routes,
    "preview": _preview,
    "next_step": _next_step,
    "submit": _submit,
    "read_reference_file": _read_reference_file,
    **{tool["name"]: _student_tool(tool["name"]) for tool in _STUDENT_TOOLS},
}
assert set(HANDLERS) == {tool["name"] for tool in TOOLS}


def call_tool(name: str, arguments: dict, client_factory: Callable = _default_client) -> tuple:
    """(content, failed) for one tool call: any failure goes back in words, never as a crash."""
    handler = HANDLERS.get(name)
    if handler is None:
        return [{"type": "text", "text": f"There is no tool '{name}'. Tools: {', '.join(HANDLERS)}."}], True
    try:
        return [{"type": "text", "text": handler(arguments or {}, client_factory())}], False
    except ToolError as exc:
        return [{"type": "text", "text": str(exc)}], True
    except Exception as exc:  # noqa: BLE001 - the person's model hears what went wrong, the server stays up
        first = (str(exc).splitlines() or [type(exc).__name__])[0][:300]
        return [{"type": "text", "text": f"That didn't work: {type(exc).__name__}: {first}"}], True


def handle(message: dict, client_factory: Callable = _default_client) -> Optional[dict]:
    """The reply to one JSON-RPC message, or None for a notification."""
    method, ident = message.get("method"), message.get("id")
    if method == "initialize":
        version = (message.get("params") or {}).get("protocolVersion", "2025-03-26")
        return {"jsonrpc": "2.0", "id": ident, "result": {
            "protocolVersion": version, "capabilities": {"tools": {}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION}}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": ident, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = message.get("params") or {}
        content, failed = call_tool(params.get("name", ""), params.get("arguments") or {}, client_factory)
        return {"jsonrpc": "2.0", "id": ident, "result": {"content": content, "isError": failed}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": ident, "result": {}}
    if ident is not None:
        return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": f"unknown method {method}"}}
    return None  # a notification needs no answer


def main() -> int:
    # The project's .env (STACK_API_URL and the rest), as the app loads it.
    try:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
    except ImportError:
        pass
    stdout = sys.stdout.buffer
    # Stdout is the protocol's: anything else printed (the progress log's console lines, a library's
    # warning) goes to stderr, where the CLI shows it as the server's log, or one stray line breaks the session.
    sys.stdout = sys.stderr
    for raw in sys.stdin.buffer:
        if not raw.strip():
            continue
        try:
            message = json.loads(raw)
        except json.JSONDecodeError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "not JSON"}}
        else:
            reply = handle(message)
        if reply is not None:
            stdout.write((json.dumps(reply) + "\n").encode("utf-8"))
            stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
