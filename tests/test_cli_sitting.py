"""
STACKER whole in the person's CLI (agents/cli_sitting.py, agents/client_models.py), with no model:
the web app's own new-question road, on the test bank with the stand-in GitHub, driven through the
MCP server's own tools by a stand-in "CLI model" that does each call the pipeline hands out with the
scripted sitting's responses (webapp/server/scripted_sitting.py): the Planner's turns in the main
conversation, the other agents as subagents, every tool run by the app's own executors.

What these pin down:
- the whole road: plan, Build it, build, review with one mark, Add to bank refused until the mark is
  confirmed, then merged into main, with the mark adopted and the description written;
- only the person's `decide` adds: the Planner can't, on this road;
- the main conversation reads the Planner's instructions once, then "the same as in call N";
- a call made while another call's tool runs goes to whoever waits for that tool;
- a model call in the MCP server's process with no sitting to take it is refused, never billed.
"""

import json
import re
import subprocess
from collections import deque

import pytest

from agents import cli_sitting, client_models, mcp_server, new_question, question_bank
from agents.session import new_session
from webapp.server import scripted_sitting
from webapp.server.run_host import InProcessRunHost
from webapp.server.scripted_sitting import DESCRIPTION, ScriptedStackCheck, scripted_records
from webapp.server.standin import StandinGitHub

BANK_NAME = "Test bank"
SAVE_PATH = "algebra/factorise_monic_quadratic.xml"
QUESTION = "questions/algebra/factorise_monic_quadratic/factorise_monic_quadratic.xml"


@pytest.fixture
def cli(bank, tmp_path, monkeypatch):
    """The test bank by name, the stand-in GitHub, the scripted STACK check, and a run host of the test's own."""
    (tmp_path / "question_banks.json").write_text(
        json.dumps([{"name": BANK_NAME, "path": bank, "layout": "native"}]), encoding="utf-8")
    github = StandinGitHub(str(tmp_path))
    real_run = question_bank._run
    monkeypatch.setattr(question_bank, "_run", lambda args, cwd: (
        github.answer(list(args[1:]), cwd, real_run) if args and args[0] == "gh" else real_run(args, cwd)))
    monkeypatch.setattr(new_question, "StackApiClient", ScriptedStackCheck)
    monkeypatch.setattr(cli_sitting, "_browser", None)
    monkeypatch.setattr(cli_sitting, "WAIT_SECONDS", 20.0)
    host = InProcessRunHost(new_session=lambda: new_session(log_path=str(tmp_path / "sitting.jsonl")))
    cli_sitting.set_host(host)
    yield bank
    if cli_sitting._sitting_id is not None:
        try:
            host.command(cli_sitting._sitting_id, "stop", {}, client_id="test-teardown")
        except Exception:  # noqa: BLE001 - already over
            pass
    cli_sitting.set_host(None)


def _tool(tool_name: str, **arguments) -> str:
    """One MCP tool call, as the person's CLI makes it; a refusal comes back as its words."""
    content, failed = mcp_server.call_tool(tool_name, arguments)
    return content[0]["text"]


class StandInModel:
    """
    The person's CLI model, played from the scripted responses: each call the sitting hands out is
    answered with the next scripted entry of its agent (its tools through `use_tool`, then its text
    through `reply`). The docs desk, which the script doesn't cover, names no page.
    """

    def __init__(self, scenario: str = "main"):
        self.script = {}
        # No Planner opening of its own: the sitting starts with the description on its way (2026-11-30).
        for record in scripted_records(scenario, opening=False):
            self.script.setdefault(record["agent_label"], deque()).append(record["response"])
        self.done = []          # (call id, agent, who did it: "main" or "sub")
        self.main_steps = []    # the text of each call the main conversation was given

    def do_call(self, call_id: str, given: str = "") -> str:
        call = cli_sitting.hub().call(call_id)
        self.done.append((call_id, call.agent, call.served_by))
        if call.served_by == client_models.MAIN:
            self.main_steps.append(given)
        else:
            _tool("step", call=call_id)
        if call.agent == "docs_finder":
            return _tool("reply", call=call_id, text="PAGES:\n")
        entry = self.script[call.agent].popleft()
        said = ""
        for tool_call in entry.get("tool_calls_detail") or []:
            said = _tool("use_tool", call=call_id, name=tool_call["name"], input=tool_call["input"])
            if "[That ended call" in said:
                return said
        if entry["text"]:
            return _tool("reply", call=call_id, text=entry["text"])
        return said

    def until_person(self, text: str) -> str:
        """Do every call the answers hand out, until the person's turn or the end; returns that answer."""
        for _ in range(60):
            if "THE PERSON'S TURN" in text or "THE SITTING IS OVER" in text or "THE SITTING CRASHED" in text:
                return text
            own = re.search(r"CALL (c\d+-[0-9a-f]+): you are STACKER's", text)
            subagents = re.findall(r'message "call (c\d+-[0-9a-f]+)"', text)
            if subagents and "START THESE SUBAGENTS" in text and (not own or text.index("START") < text.index("CALL")):
                for call_id in subagents:
                    self.do_call(call_id)
                text = _tool("wait")
            elif own:
                text = self.do_call(own.group(1), text)
            elif "STILL WORKING" in text or "Received" in text:
                text = _tool("wait")
            else:
                raise AssertionError(f"an answer the stand-in can't act on:\n{text}")
        raise AssertionError("the sitting never reached the person")


def _on_main(bank: str) -> str:
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=bank, check=True)
    return subprocess.run(["git", "ls-tree", "-r", "--name-only", "origin/main"], cwd=bank, check=True,
                          capture_output=True, text=True).stdout


def test_the_whole_new_question_road_runs_in_the_cli_and_only_the_persons_decide_adds(cli):
    model = StandInModel("main")
    text = model.until_person(_tool("start_sitting", road="new", bank=BANK_NAME, path=SAVE_PATH,
                                    description=DESCRIPTION))
    # The Planner's draft plan is on the branch, and the person is asked.
    assert "THE PERSON'S TURN" in text and "build_it" in text
    text = model.until_person(_tool("build_it"))
    # The review: one mark to confirm, laid out for the person, with the buttons in words.
    assert "THE REVIEW of round 1 is open: the draft passed" in text
    assert "test 4 / prt_ans1" in text and "not answered yet" in text
    # Add to bank with the mark unanswered: refused by the app's own check, nothing merged.
    refused = _tool("decide", choice="add")
    assert refused.startswith("Not done:")
    assert QUESTION not in _on_main(cli)
    _tool("mark", testcase="4", prt="prt_ans1", verdict="intended")
    text = model.until_person(_tool("decide", choice="add"))
    assert "THE SITTING IS OVER" in text and "it went into the bank" in text, text
    assert QUESTION in _on_main(cli)
    merged = subprocess.run(["git", "show", f"origin/main:{QUESTION}"], cwd=cli, check=True,
                            capture_output=True, text=True, encoding="utf-8").stdout
    assert "<expectedscore>1" in merged  # the confirmed mark adopted as test 4's expectation
    # Who did what: the Planner in the main conversation, the AI author and the reference picker as subagents.
    who = {agent: served for _call, agent, served in model.done}
    assert who["planner"] == client_models.MAIN and who["author"] == client_models.SUB
    assert not any(model.script[agent] for agent in model.script), "every scripted response was used"


def test_the_main_conversation_reads_the_planners_instructions_once(cli):
    model = StandInModel("main")
    model.until_person(_tool("start_sitting", road="new", bank=BANK_NAME, path=SAVE_PATH, description=DESCRIPTION))
    # One Planner call before the person's turn: the opening rode on the description (2026-11-30).
    (first,) = model.main_steps
    assert DESCRIPTION in first
    model.until_person(_tool("build_it"))
    second = model.main_steps[1]
    assert "=== YOUR INSTRUCTIONS ===" in first and "=== YOUR TOOLS ===" in first
    assert "=== YOUR INSTRUCTIONS ===" not in second
    assert re.search(r"Your instructions: the same as in call c\d+-[0-9a-f]+\.", second)
    # The turn it already took part in isn't given again; the new message (Build it's) is.
    assert "=== THE CONVERSATION SO FAR ===" not in second and DESCRIPTION not in second
    assert "finalize_plan" not in second, "code locks the plan on the page: no call to write it out again (2026-12-30)"
    # Asked in full, everything comes back.
    call_id = re.search(r"CALL (c\d+-[0-9a-f]+)", second).group(1)
    assert call_id  # the call is over by now; `step` in full is pinned on the hub (below)


def test_a_second_sitting_is_refused_while_one_runs(cli):
    StandInModel("main").until_person(
        _tool("start_sitting", road="new", bank=BANK_NAME, path=SAVE_PATH, description=DESCRIPTION))
    assert "A sitting is running already" in _tool("start_sitting", road="guide")


def test_a_new_question_needs_its_description_and_a_known_bank(cli):
    assert "Say what the question should do" in _tool("start_sitting", road="new", bank=BANK_NAME)
    assert "No bank" in _tool("start_sitting", road="new", bank="Nowhere", description="x") \
        or "Nowhere" in _tool("start_sitting", road="new", bank="Nowhere", description="x")


# --- A batch ------------------------------------------------------------------------------------------


@pytest.fixture
def batch_world(monkeypatch, tmp_path):
    """test_batch.py's in-memory GitHub for a request with two sub-requests, and a Planner that makes one call."""
    from tests.test_batch import world as _world_fixture  # noqa: F401 - the same World, set up the same way
    from tests.test_batch import World, BANK
    from agents import batch as batches
    w = World()
    monkeypatch.setattr(batches, "_bank", lambda name: BANK)
    monkeypatch.setattr(batches, "_read_request", w.read)
    monkeypatch.setattr(question_bank, "create_issue", w.create_issue)
    monkeypatch.setattr(question_bank, "edit_issue", w.edit_issue)
    monkeypatch.setattr(question_bank, "pr_state", w.pr_state)
    monkeypatch.setattr(question_bank, "view_issue", lambda number, bank_root=None: {"branches": [], "title": f"#{number}"})
    monkeypatch.setattr(question_bank, "list_question_files", lambda bank_root=None, layout="native": [])
    from agents import planned_authoring
    monkeypatch.setattr(planned_authoring, "reserve_branch_for_issue", w.reserve)

    def one_call_planner(bank_name, path, **options):
        def pipeline():
            from agents import backend_router
            backend_router.build_backend(agent_name="planner").generate(
                system_prompt="THE PLANNER'S RULES", user_message=f"Plan {path}.", agent_label="planner")
            input("You: ")  # then waits, as a Planner waits for the Coordinator
        return pipeline

    monkeypatch.setattr(new_question, "new_question_pipeline", one_call_planner)
    host = InProcessRunHost(new_session=lambda: new_session(log_path=str(tmp_path / "sitting.jsonl")))
    cli_sitting.set_host(host)
    monkeypatch.setattr(cli_sitting, "WAIT_SECONDS", 10.0)
    yield w
    for listed in host.list("local"):
        try:
            host.command(listed["id"], "stop", {}, client_id=f"teardown-{listed['id']}")
        except Exception:  # noqa: BLE001 - already over
            pass
    cli_sitting.set_host(None)


def test_a_batchs_planners_are_subagents_and_its_page_is_the_batch_tool(batch_world):
    text = _tool("batch", action="create", bank="Bank", issue=10)
    assert "BATCH for request #10" in text and "1. Eigenvalues of a 2x2" in text and "2. Eigenvectors" in text
    _tool("batch", action="start", category="algebra")
    # The scheduler starts the Planners; each one's call is a subagent's, not the person's conversation's.
    text = _tool("wait")
    for _ in range(10):
        if "START THESE SUBAGENTS" in text:
            break
        text = _tool("wait")
    assert "`stacker:planner`" in text, text
    started = re.findall(r'message "call (c\d+-[0-9a-f]+)"', text)
    assert started and all(cli_sitting.hub().call(c).served_by == client_models.SUB for c in started)
    full = _tool("step", call=started[0])
    assert "THE PLANNER'S RULES" in full and "Plan " in full  # everything, for a subagent that starts empty
    assert _tool("reply", call=started[0], text="A plan.").startswith("Received. Your work is done")
    # The batch's limit in the CLI: fewer Planners at once than the app's 6.
    from agents import batch as batches
    assert batches.max_runs() == int(cli_sitting.CLI_MAX_RUNS)


def test_the_batch_plan_and_its_documents_from_the_cli(batch_world, tmp_path, monkeypatch):
    monkeypatch.setenv("MATERIALS_DIR", str(tmp_path / "materials"))
    _tool("batch", action="create", bank="Bank", issue=10)
    assert "Show the person the batch plan first" in _tool("batch", action="approve_plan")
    said = _tool("batch", action="save_plan", text="Shared: matrices in capitals.\n\nQ1 Eigenvalues\nAim: integers.")
    assert "waiting for the person's approval" in said
    shown = _tool("batch", action="plan")
    assert "Shared: matrices in capitals." in shown and "waits for the person's approval" in shown
    assert "approved by the person" in _tool("batch", action="approve_plan")
    # A document the person points at: a material first, then the batch works from it; never an image here.
    notes = tmp_path / "unit8.md"
    notes.write_text("Eigenvalues: det(A - lambda I) = 0.", encoding="utf-8")
    assert "Added: private/unit8.md" in _tool("add_material", path=str(notes))
    assert "Its documents: private/unit8.md" in _tool("batch", action="sources", materials=["private/unit8.md"])
    photo = tmp_path / "page.png"
    photo.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 20)
    assert "is an image" in _tool("add_material", path=str(photo))
    # The Coordinator's own changes, off and on.
    from agents import batch as batches
    _tool("batch", action="coordination", on=False)
    assert batches.store().load(cli_sitting._batch_id).auto_coordinate is False


def test_a_check_with_no_chat_open_is_done_by_the_cli_as_a_subagents_call(batch_world, monkeypatch):
    """The scheduler's own check of the plans (agents/batch.py's _coordinate) runs in the CLI's context."""
    from agents import batch as batches
    _tool("batch", action="create", bank="Bank", issue=10)
    seen = []

    def check(batch_id):
        from agents import backend_router
        response = backend_router.build_backend(agent_name="orchestrator").generate(
            system_prompt="THE COORDINATOR'S RULES", user_message="[PLANS] ...", agent_label="orchestrator")
        seen.append(response.text)
        return response.text
    monkeypatch.setattr(batches, "_check_runner", check)
    import threading
    threading.Thread(target=batches._run_check, args=(cli_sitting._batch_id, "plan0|1:1"), daemon=True).start()
    text = _tool("wait")
    for _ in range(5):
        if "START THESE SUBAGENTS" in text:
            break
        text = _tool("wait")
    call = re.search(r'message "call (c\d+-[0-9a-f]+)"', text).group(1)
    assert cli_sitting.hub().call(call).agent == "orchestrator"
    _tool("reply", call=call, text="The plans fit.")
    assert _until(lambda: seen or None) == ["The plans fit."]
    assert _until(lambda: batches.store().load(cli_sitting._batch_id).coordination or None)[-1]["text"] == "The plans fit."


def test_a_batch_command_with_no_batch_open_says_how_to_open_one(batch_world):
    assert "No batch is open" in _tool("batch", action="view")
    assert "isn't run as a batch" in _tool("batch", action="open", bank="Bank", issue=10)


# --- The hub on its own -------------------------------------------------------------------------------


def _in_thread(target):
    import threading
    box = {}

    def run():
        try:
            box["value"] = target()
        except BaseException as problem:  # noqa: BLE001 - the test reads it
            box["error"] = problem

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread, box


def test_a_call_made_while_a_tool_runs_goes_to_whoever_waits_for_that_tool():
    hub = client_models.ClientHub(poll_seconds=0.05)
    inner = []

    def executor(name, tool_input):
        # The Author's ask_docs, say: the tool asks another agent, through the same hub.
        response = hub.generate("finder's instructions", "which pages?", agent_label="docs_finder")
        inner.append(response.text)
        return f"quotes for: {response.text}"

    tools = [{"name": "ask_docs", "description": "Ask the desk.", "input_schema": {"type": "object"}}]
    thread, box = _in_thread(lambda: hub.generate("author's instructions", "write it", tools=tools,
                                                  tool_executor=executor, agent_label="author"))
    kind, calls = _until(lambda: hub.take_for_main())
    assert kind == "start" and calls[0].agent == "author"
    author = calls[0].id
    assert hub.tool(author, "ask_docs", {"question": "?"}) is None
    kind, nested = hub.wait_for(author, 5)
    assert kind == "nested" and nested[0].agent == "docs_finder" and nested[0].parent == author
    hub.reply(nested[0].id, "PAGES:\nCAS/Random.md")
    kind, answer = hub.wait_for(author, 5)
    assert kind == "answer" and answer.text == "quotes for: PAGES:\nCAS/Random.md"
    hub.reply(author, "the fields")
    thread.join(5)
    assert box["value"].text == "the fields" and box["value"].model == client_models.CLIENT_MODEL
    assert box["value"].tool_calls_detail == [{"name": "ask_docs", "input": {"question": "?"}}]


def test_a_decision_tool_ends_the_call_without_a_reply():
    hub = client_models.ClientHub(poll_seconds=0.05)
    decided = []
    tools = [{"name": "finalize_plan", "description": "Lock it.", "input_schema": {"type": "object"}}]
    thread, box = _in_thread(lambda: hub.generate(
        "planner", "go", tools=tools, agent_label="planner", tool_executor=lambda n, i: decided.append(i) or "Locked.",
        stop_when=lambda: bool(decided)))
    kind, calls = _until(lambda: hub.take_for_main())
    assert kind == "call"
    hub.tool(calls[0].id, "finalize_plan", {"plan": "P"})
    kind, answer = hub.wait_for(calls[0].id, 5)
    assert answer.ended and answer.text == "Locked."
    thread.join(5)
    assert box["value"].text == ""
    with pytest.raises(client_models.CallError):
        hub.reply(calls[0].id, "too late")


def test_a_compact_turn_names_what_was_given_before_and_full_gives_it_again():
    hub = client_models.ClientHub(poll_seconds=0.05)
    history = []
    for turn, message in enumerate(("hello", "make it harder")):
        thread, box = _in_thread(lambda: hub.generate("THE PLANNER'S RULES", message, agent_label="planner",
                                                      conversation_history=list(history)))
        _kind, calls = _until(lambda: hub.take_for_main())
        compact = hub.step(calls[0].id, full=False)
        if turn == 0:
            assert "THE PLANNER'S RULES" in compact
        else:
            assert "THE PLANNER'S RULES" not in compact and re.search(r"the same as in call c1-[0-9a-f]+\.", compact)
            assert "=== THE CONVERSATION SO FAR ===" not in compact  # it took part in that turn itself
            assert "THE PLANNER'S RULES" in hub.step(calls[0].id, full=True)
        hub.reply(calls[0].id, f"reply {turn}")
        thread.join(5)
        history += [{"role": "user", "content": message}, {"role": "assistant", "content": box["value"].text}]


def test_a_calls_id_cant_be_guessed_from_its_number():
    hub = client_models.ClientHub(poll_seconds=0.05)
    thread, box = _in_thread(lambda: hub.generate("the author's instructions", "the fields", agent_label="author"))
    _kind, calls = _until(lambda: hub.take_for_main())
    assert re.fullmatch(r"c1-[0-9a-f]{6}", calls[0].id)
    with pytest.raises(client_models.CallError):
        hub.step("c1")  # what a student trying numbers would ask
    hub.reply(calls[0].id, "done")
    thread.join(5)


def test_a_tool_the_call_lacks_is_refused_and_nothing_runs():
    hub = client_models.ClientHub(poll_seconds=0.05)
    ran = []
    thread, box = _in_thread(lambda: hub.generate("x", "y", agent_label="author", tools=[],
                                                  tool_executor=lambda n, i: ran.append(n)))
    _kind, calls = _until(lambda: hub.take_for_main())
    assert "has no tool 'merge'" in hub.tool(calls[0].id, "merge", {})
    hub.reply(calls[0].id, "done")
    thread.join(5)
    assert ran == []


def test_with_no_sitting_a_model_call_in_the_servers_process_is_refused(monkeypatch):
    from agents.backend_router import build_backend
    monkeypatch.setattr(client_models, "_CLIENT_ONLY", __import__("threading").Event())
    client_models.set_client_only()
    with pytest.raises(client_models.NoClientModel):
        build_backend(agent_name="planner").generate(system_prompt="s", user_message="u", agent_label="planner")


def _until(take, timeout: float = 5.0):
    import time
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        taken = take()
        if taken is not None:
            return taken
        time.sleep(0.02)
    raise AssertionError("nothing came")
