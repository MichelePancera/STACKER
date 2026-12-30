"""
The "Ben system (demonstration)" pipeline: Ben Davies's kit run by STACKER (docs/ben_demo_pipeline.md;
Michele, 2026-11-25: "capace di fare tutto quello che fa. Però nel nostro sistema").

His /develop-section (external/ben-toolkit/.claude/commands/develop-section.md) is a coordinator in the main
conversation dispatching his roles one at a time. Here that coordination is code, step for step:

PLAN (the plan block "ben_planner", run_ben_planning_session): the teacher's words are the source
material (project/sources/<id>.md); his planner, given the section spec his Step 1 gathers, writes the plan
file (Step 2); the plan is shown in the chat and on the plan card, and the teacher approves it or answers
the planner (Step 3: "flagged items: surface them, get answers, update the plan file first"). Build it, or
a yes, locks it as ours does.

BUILD (the build block "ben", build_ben):
- Step 4, his author executes the plan into the draft and validates it with his checks.
- Step 5, code validates it again itself: audit-draft, api-check, render-sweep ("do not skip either because
  the author said it passed"); a failure goes straight back to the author. His validation gets 3 rounds.
  test-question.sh (a real Moodle import) is not run: no Moodle here.
- Step 6, his reviewer, with the draft, the plan and the author's hand-off; Step 7, a REVISE goes back to
  the author, two times at most, each a new author with three rounds of its own; ESCALATE stops, for the person.
- STACK not answering stops it too, before anybody is paid for a round nothing can check ("pause and say so").
- His enricher, a separate command in his kit, runs on the approved file when switched on (Settings), and
  is validated again; a file it breaks is not kept.
Then the question goes to STACKER's review as any build's does: the preview, the students, the bank.

Each role is his instructions as they are, then our part (definitions/agents/ben_<role>/), on the model
its agent.json and Settings give, with ben_kit's tools.
"""

import os
import re
from typing import Optional

from agents import ben_kit, first_look
from agents.progress_log import emit

BUILD_BLOCK = "ben"
PLAN_BLOCK = "ben_planner"
MAX_TOOL_ROUNDS = 80
# Step 1's spec, for one question (DRAFT for Michele: the coordinator's words, Claude's).
SPEC = """Section spec (one question, for STACKER):
1. Topic: {topic}
2. Chapter: none, one question
3. Section: {id}
4. Source: project/sources/{id}.md, the teacher's own words
5. Page range: none
6. Output filename: project/content/drafts/{id}.xml
7. Target quiz: none (no Moodle here)
8. Overrides: none
9. Anything unusual: none

Write the plan to project/content/plans/{id}.md."""
TEACHER_SAYS = "The teacher answers:\n{said}\n\nUpdate project/content/plans/{id}.md when the plan changes."
HAND_EDIT = ("The teacher edited the plan file by hand; project/content/plans/{id}.md now holds their version. "
             "Work from it.")
AUTHOR_TASK = ("Plan: project/content/plans/{id}.md. Output filename: project/content/drafts/{id}.xml. "
               "Target quiz: none (no Moodle here).{existing}")
EXISTING = " The draft already exists (the question as it is in the bank): change it to the plan."
GATE_FAILED = "Validation of project/content/drafts/{id}.xml failed (round {round} of {rounds}):\n{report}\n\nFix it and validate again."
REVISE = "The reviewer returned REVISE. Its requests:\n{report}\n\nMake them, validate, and hand off again."
REVIEW_TASK = ("Draft: project/content/drafts/{id}.xml. Plan: project/content/plans/{id}.md. Section spec: one "
               "question, {id}, no target quiz. The author's hand-off notes:\n{handoff}")
ENRICH_TASK = "File: project/content/approved/{id}.xml (approved). Enrich it in place and validate it."
YES = {"yes", "y", "ok", "okay", "approve", "approved", "go", "go ahead", "sì", "si", "va bene", "ok, vai", "vai"}
STOP = {"stop", "abandon", "cancel"}
# "Yes, go ahead, two boxes is fine" went back to his planner, twice, three minutes each, and the teacher left with no question (T13, 2026-12-30).
_GO = re.compile(r"\b(?:go ahead|build it|write (?:it|the question)|(?:it is|it's|i) approved?|procedi|vai (?:pure|avanti)|scrivila|costruiscila)\b", re.I)
_NOT_YET = re.compile(r"\b(?:don't|do not|not yet|before|until|unless|wait|non|prima|aspetta)\b", re.I)
_SAYS_YES = re.compile(r"\s*(?:yes|ok|okay|fine|good|great|perfect|approved|go ahead|sì|si|va bene|perfetto)\b", re.I)
APPROVED_WITH = "\n\n## Decided by the teacher when approving\n\n{said}\n\nWhere this differs from the plan above, this holds.\n"
GATE = ("audit-draft", "api-check", "render-sweep")
_OUTCOME = re.compile(r"Outcome:\s*\**\s*(PASS|REVISE|ESCALATE)", re.IGNORECASE)


def question_id(name: str) -> str:
    """His file names for one question: letters, digits and underscores, from the title or the bank path."""
    base = os.path.splitext(os.path.basename(name or ""))[0]
    slug = re.sub(r"[^A-Za-z0-9]+", "_", base).strip("_")
    return (slug or "question")[:40]


def role_prompt(name: str) -> str:
    """His role's instructions as they are, then ours (definitions/agents/ben_<name>/)."""
    from agents.definitions import agent_prompt
    _description, his = ben_kit.role(name)
    return f"{his.rstrip()}\n\n# In STACKER\n\n{agent_prompt('ben_' + name)}"


def _backend(name: str, backends: Optional[dict]):
    if backends and name in backends:
        return backends[name]
    from agents.backend_router import build_backend
    return build_backend("ben_" + name)


_TAKES = {"planner": "Ben's planner reads his kit, then writes a whole plan: two or three minutes.",
          "author": "Ben's author writes it and runs his checks: a few minutes."}


def run_role(name: str, message: str, backends: Optional[dict] = None, history: Optional[list] = None, tools=ben_kit.run_tool):
    """One dispatch of one of his roles, with his kit's world as its tools."""
    emit("pipeline", "ben_dispatch", _TAKES.get(name, "Ben's {name} is at work.").format(name=name), console=True)
    return _backend(name, backends).generate(
        system_prompt=role_prompt(name), user_message=message, tools=ben_kit.AGENT_TOOLS,
        tool_executor=tools, max_tool_rounds=MAX_TOOL_ROUNDS, agent_label="ben_" + name,
        conversation_history=history, strip_code_fence=False,
    )


def _stack_version(bank_root: Optional[str]) -> str:
    try:
        from agents.bank_settings import settings_for
        return settings_for(bank_root).get("stack_version", "")
    except Exception:  # an unreadable bank setting only means his checks send the API's version
        return ""


# --- Plan ------------------------------------------------------------------------------------------

def ben_planner_applies(pipeline, xml: str, plan_on_branch: str, locked_plan: str) -> bool:
    """Whether his planner plans this question: the pipeline plans with it and nothing was planned yet."""
    return (pipeline is not None and pipeline.plan_block == PLAN_BLOCK
            and not plan_on_branch.strip() and not locked_plan.strip())


def run_ben_planning_session(session, relative_path: str, pipeline, request: str = "",
                             backends: Optional[dict] = None) -> tuple:
    """
    Plan with his planner in the chat; returns what run_planning_session returns (plan or None,
    responses, [], "").
    """
    from agents.human_edit import branch_identity
    from agents.navigation_request import QuestionSwitchRequested, describe_left_session, parse_navigation_request
    from agents.planning_session import PLAN_LOCKED_LABEL, emit_plan_saved
    from agents.question_bank import commit_plan, commit_progress, read_branch_plan, read_session_files
    from agents.question_metadata import MetadataEntry, append_entry, next_sequence
    from agents.small_planning_session import ASK_FIRST, START_PHRASES
    from agents.ui_bridge import first_message_on_its_way

    print(f"\n=== {pipeline.title}: Ben's planner ===")
    xml, metadata, _ = read_session_files(session, relative_path)
    emit("planner", "question_preview", f"Preview: {relative_path}.", console=False, relative_path=relative_path,
         xml=xml, **branch_identity(session))
    ben_kit.prepare_workspace(_stack_version(session.bank_root))
    qid = question_id(relative_path)
    plan_file = f"project/content/plans/{qid}.md"
    responses, history = [], []
    known_plan = read_branch_plan(session, relative_path)

    def say(text: str) -> None:
        print(f"\nPlanner: {text}\n")
        emit("planner", "message", text, console=False)

    def commit_outcome(body: str, message: str, round_label: str = "", plan_content: Optional[str] = None) -> None:
        nonlocal metadata
        metadata = append_entry(metadata, MetadataEntry(sequence=next_sequence(metadata), agent="planner",
                                                        body=body, round_label=round_label))
        commit_progress(session, relative_path, xml, message, metadata_content=metadata, plan_content=plan_content)

    def heard(message: str) -> None:
        request = parse_navigation_request(message)
        if request is not None:
            print(f"\n[Leaving this session — switching to {request.describe_target()}.]\n")
            commit_outcome(describe_left_session(request), "Planner: session left via the interface")
            raise QuestionSwitchRequested(request, responses)

    def his_tools(name: str, tool_input: dict) -> str:
        """The plan is on the page as soon as he writes it: he goes on checking it, and the page stood empty meanwhile (T13, 2026-12-30)."""
        nonlocal known_plan
        done = ben_kit.run_tool(name, tool_input)
        plan = (ben_kit.read_project_file(plan_file) or "") if name in ("write_file", "edit_file") else ""
        if plan.strip() and plan.strip() != known_plan.strip():
            commit_plan(session, relative_path, plan, "Ben's planner: plan saved")
            known_plan = plan
            emit_plan_saved(session, relative_path, plan, locked=False)
        return done

    def dispatch(message: str) -> None:
        nonlocal known_plan
        response = run_role("planner", message, backends, history=list(history), tools=his_tools)
        responses.append(response)
        history.extend([{"role": "user", "content": message}, {"role": "assistant", "content": response.text}])
        plan = ben_kit.read_project_file(plan_file) or ""
        if plan.strip() and plan.strip() != known_plan.strip():
            commit_plan(session, relative_path, plan, "Ben's planner: plan saved")
            known_plan = plan
        if plan.strip():
            emit_plan_saved(session, relative_path, plan, locked=False, ready_to_build=True)
        say(response.text.strip() or "The plan is on the plan card.")

    opening = request.strip()
    if not opening and not first_message_on_its_way():   # asked what they had just written (T13, 2026-12-30)
        say(ASK_FIRST)
    while not opening:
        opening = input("You: ").strip()
        if opening:
            heard(opening)
    ben_kit.put_aside(qid)
    ben_kit.run_tool("write_file", {"path": f"project/sources/{qid}.md", "content": opening + "\n"})
    dispatch(SPEC.format(topic=opening.splitlines()[0][:200], id=qid))
    while True:
        message = input("You: ").strip()
        if not message:
            continue
        heard(message)
        on_branch = read_branch_plan(session, relative_path)
        edited = on_branch.strip() and on_branch.strip() != known_plan.strip()
        if edited:   # the person's version wins, and the planner is told
            ben_kit.run_tool("write_file", {"path": plan_file, "content": on_branch})
            known_plan = on_branch
        lowered = message.lower().strip(" .!")
        if lowered in STOP:
            print("\nSession abandoned — no plan produced.\n")
            commit_outcome("Planning session abandoned before any plan was settled.", "Planner: session abandoned")
            return None, responses, [], ""
        goes = bool(_GO.search(message)) and not _NOT_YET.search(message) and "?" not in message
        if goes and known_plan.strip() and not _SAYS_YES.match(message):   # a change, then the go-ahead: his planner makes it, and it is built
            dispatch((HAND_EDIT.format(id=qid) + "\n\n" if edited else "") + TEACHER_SAYS.format(said=message, id=qid))
        elif goes and known_plan.strip() and lowered not in YES:
            known_plan = known_plan.rstrip() + APPROVED_WITH.format(said=message)
            ben_kit.run_tool("write_file", {"path": plan_file, "content": known_plan})
        if (goes or lowered in START_PHRASES or lowered in YES) and known_plan.strip():
            print("\n[Plan locked in — finalizing.]\n")
            commit_outcome(known_plan, "Planner: plan finalized", round_label=PLAN_LOCKED_LABEL,
                           plan_content=known_plan.rstrip() + "\n")
            emit_plan_saved(session, relative_path, known_plan, locked=True)
            return known_plan, responses, [], ""
        said = TEACHER_SAYS.format(said=message, id=qid)
        dispatch((HAND_EDIT.format(id=qid) + "\n\n" if edited else "") + said)


# --- Build -----------------------------------------------------------------------------------------

def gate(relative: str) -> tuple:
    """His Step 5, by code: (passed, report) of audit-draft, api-check and render-sweep on one file."""
    lines, passed = [], True
    for check in GATE:
        code, output = ben_kit.run_check(check, relative)
        passed = passed and code == 0
        lines.append(f"{check}: exit {code}\n{output[-3000:]}")
    return passed, "\n\n".join(lines)


def stack_down() -> str:
    """
    Why his checks can't reach STACK, "" when they can: any answer at all counts. His rule is "pause and say
    so"; a refused connection went back to his author as a failed check, three paid rounds (seen 2026-12-28).
    """
    from agents.stack_api_client import StackApiClient
    client = StackApiClient()
    return "" if client.is_reachable(timeout_seconds=20) else f"STACK didn't answer at {client.base_url}."


def _paused(why: str, draft: str, rounds: int, responses: list, failures: list, notes: list):
    from agents.authoring_loop import RoundFailure
    from agents.retrieved_authoring import BuildResult
    emit("stack_api", "unreachable", f"UNREACHABLE: {why}")
    xml = ben_kit.read_project_file(draft)
    return BuildResult(
        succeeded=False, final_xml=xml, final_fields=_fields(xml), stopped_reason="api_unreachable", rounds_used=rounds,
        responses=responses, deviations="\n\n".join(notes),
        round_failures=[*failures, RoundFailure(round_number=rounds, text=f"UNREACHABLE: {why}")])


def _outcome(report: str) -> str:
    found = _OUTCOME.findall(report or "")
    return found[-1].upper() if found else ""


def _enricher_on() -> bool:
    try:
        from agents.agent_settings import live_settings
        return live_settings().get("ben_enricher").enabled
    except Exception:  # the setting not readable: his /develop-section runs without it
        return False


def build_ben(plan: str, *, question_title: str, settings: Optional[dict] = None, existing_xml: str = "",
              backends: Optional[dict] = None, bank_root: Optional[str] = None, enricher: Optional[bool] = None):
    """Build one question with his roles and checks; a BuildResult, as every block returns."""
    from agents.authoring_loop import RoundFailure
    from agents.retrieved_authoring import BuildResult
    settings = {"author_rounds": 3, "review_rounds": 2, **(settings or {})}
    ben_kit.prepare_workspace(_stack_version(bank_root))
    qid = question_id(question_title)
    draft, approved = f"project/content/drafts/{qid}.xml", f"project/content/approved/{qid}.xml"
    ben_kit.run_tool("write_file", {"path": f"project/content/plans/{qid}.md", "content": plan.rstrip() + "\n"})
    if existing_xml.strip():
        ben_kit.run_tool("write_file", {"path": draft, "content": existing_xml})
    stale = ben_kit._inside(approved, writable=True)
    if os.path.isfile(stale):
        os.remove(stale)   # an approved file of an earlier run isn't this run's approval
    responses, failures, notes = [], [], []
    message = AUTHOR_TASK.format(id=qid, existing=EXISTING if existing_xml.strip() else "")
    rounds = revisions = 0
    passed, outcome, handoff = False, "", ""

    why = stack_down()  # before the author is paid for a draft nothing can check
    if why:
        return _paused(why, draft, 0, responses, failures, notes)
    while True:
        # Steps 4 and 5: the author, then code's own validation; a failure straight back, up to the cap. A
        # revision is a new author in his kit, with rounds of its own.
        passed = False
        for attempt in range(1, settings["author_rounds"] + 1):
            rounds += 1
            response = run_role("author", message, backends)
            responses.append(response)
            handoff = response.text.strip()
            if ben_kit.read_project_file(draft) is None:
                report = f"No draft at {draft}."
            else:
                from agents.stack_api_client import StackApiClient
                first_look.show_file(ben_kit.read_project_file(draft), StackApiClient())
                passed, report = gate(draft)
            if passed:
                break
            why = stack_down()
            if why:
                return _paused(why, draft, rounds, responses, failures, notes)
            failures.append(RoundFailure(round_number=rounds, text=report))
            message = GATE_FAILED.format(id=qid, round=attempt, rounds=settings["author_rounds"], report=report)
        notes.append(f"Ben's author, hand-off (round {rounds}):\n{handoff}")
        if not passed:
            outcome = "FAILED"
            break
        # Steps 6 and 7: the reviewer; REVISE back to the author, two revisions at most, then the person.
        review = run_role("reviewer", REVIEW_TASK.format(id=qid, handoff=handoff), backends)
        responses.append(review)
        outcome = _outcome(review.text)
        notes.append(f"Ben's reviewer ({outcome or 'no outcome given'}):\n{review.text.strip()}")
        if outcome != "REVISE" or revisions >= settings["review_rounds"]:
            break
        revisions += 1
        message = REVISE.format(report=review.text.strip())

    final = ben_kit.read_project_file(approved) if outcome == "PASS" else None
    if outcome == "PASS" and final is None:   # his reviewer moves it; here it may only have said PASS
        final = ben_kit.read_project_file(draft)
        ben_kit.run_tool("write_file", {"path": approved, "content": final or ""})
    if outcome == "PASS" and final is not None:
        approved_ok, report = gate(approved)
        if not approved_ok:   # the reviewer's own edits must pass too
            outcome = "FAILED"
            failures.append(RoundFailure(round_number=rounds, text="The approved file fails validation:\n" + report))
        elif enricher if enricher is not None else _enricher_on():
            before = final
            enriched = run_role("enricher", ENRICH_TASK.format(id=qid), backends)
            responses.append(enriched)
            enriched_ok, report = gate(approved)
            if enriched_ok:
                final = ben_kit.read_project_file(approved)
                notes.append(f"Ben's enricher:\n{enriched.text.strip()}")
            else:
                ben_kit.run_tool("write_file", {"path": approved, "content": before})
                notes.append("Ben's enricher's file failed validation and was not kept:\n" + report)
    succeeded = outcome == "PASS"
    xml = final if succeeded else ben_kit.read_project_file(draft)
    emit("pipeline", "ben_done", f"Ben's system: {outcome or 'no outcome'} after {rounds} author round(s).")
    return BuildResult(
        succeeded=succeeded, final_xml=xml, final_fields=_fields(xml),
        stopped_reason="passed" if succeeded else ("stuck_error" if outcome == "ESCALATE" else "author_failed"),
        rounds_used=rounds, responses=responses, deviations="\n\n".join(notes), round_failures=failures,
    )


def _fields(xml: Optional[str]) -> Optional[str]:
    """STACKER's fields view of his XML, for the review's editor; None when it doesn't read as one question."""
    if not xml:
        return None
    try:
        from agents.question_fields_bridge import render_fields_view
        from agents.question_model import parse_question_xml
        return render_fields_view(parse_question_xml(xml))
    except Exception:  # a question our fields view can't hold (several in one file, say): the XML stands alone
        return None
