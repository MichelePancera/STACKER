"""
Small steps' Planner in the app's conversation (2026-11-09; Michele: "I want to be able to visualize and
use small steps in our app").

Until today Small steps' Planner (agents/small_planner.py) ran on the planner bench only
(tools/planner_bench.py): with Small steps chosen, the app still planned with ours' Planner and only the
build was Small steps'. This is the loop that lets the person plan with it in the chat, in place of
agents/planning_session.py's run_planning_session, with the same ends and the same return value, so
agents/planned_authoring.py builds and reviews exactly as it does after ours.

WHEN IT RUNS (run_planning_session decides, with small_planner_applies below): the pipeline in use plans
with the "small_planner" block (agents/pipelines.py), the question is a new one (nothing on its branch
yet), and no plan was saved for it before. Otherwise ours' Planner runs, for the same reasons the
Small steps build hands an edit to the AI author: the form starts empty and can't yet be read back from a
question or a plan written in words.

WHAT THE PERSON SEES. Each turn's message (the plan voice's words, with the plan and the similar questions
code adds under them) is the Planner's message in the chat ("planner"), as ours' replies are; the four
small agents' own calls are logged under their names and the chat leaves them out, as it leaves out
every agent the person doesn't talk with (webapp/web/src/chat/transcript.ts). The plan is saved on the
branch after every turn that changed it (commit_plan, the record the plan card follows), marked ready to
build while it is asked for the person's yes, so Build it shows as it does with ours.

HOW IT ENDS.
- Ready (the person said yes to the whole plan): the plan is locked in one commit, as finalize_plan locks
  ours' (PLAN_LOCKED_LABEL), and the build follows.
- Build it (the app sends "start", START_PHRASES): what it tests and the parts are taken as they stand
  (SmallPlanner.go); ready unless the build still needs something, which is then asked.
- Stop, in the person's words (the plan router reads them): abandoned, recorded, nothing built.
- The interface asked to go elsewhere (agents/navigation_request.py): left, recorded, as with ours.

A PLAN EDITED BY HAND mid-conversation can't be read back into the form yet. So it is kept: from then on
this loop never saves over it, says so once, and Build it builds the person's version (the build reads the
plan file before every round, agents/planned_authoring.py's _plan_edited_by_hand).
"""

from typing import Optional

from agents.human_edit import branch_identity
from agents.navigation_request import QuestionSwitchRequested, describe_left_session, parse_navigation_request
from agents.progress_log import emit
from agents.ui_bridge import first_message_on_its_way
from agents.question_bank import EditingSession, commit_plan, commit_progress, read_branch_plan, read_session_files
from agents.question_metadata import MetadataEntry, append_entry, next_sequence

SMALL_PLANNER_BLOCK = "small_planner"
# What the Build it button sends (agents/app_service.py's build_it), and its typed synonyms: the same set as
# ours' loop (agents/planning_session.py imports it from here, so the two never drift apart).
START_PHRASES = {"start", "let's start", "start building", "just start"}
# The first words when the person's request didn't come with the hand-over (another road into planning).
ASK_FIRST = "What should the question be about? Say it in your own words: I'll draft a whole plan from it."
HAND_EDIT_KEPT = ("You changed the plan by hand. Small steps' Planner can't read a plan edited by hand yet, so it "
                  "won't save over yours: Build it builds your version.")
INTRO = "=== Small steps' Planner ==="


def small_planner_applies(pipeline, xml: str, plan_on_branch: str, locked_plan: str) -> bool:
    """
    Whether this question is planned by Small steps' Planner: the pipeline in use plans with it, the
    question is new (no XML on its branch), and nothing was planned for it before (no plan saved, none locked).
    """
    return (pipeline is not None and pipeline.plan_block == SMALL_PLANNER_BLOCK
            and not xml.strip() and not plan_on_branch.strip() and not locked_plan.strip())


def _planner_for(pipeline, backends: Optional[dict] = None, index=None, client=None):
    """A SmallPlanner with the pipeline's plan settings, each agent's backend from Settings unless given,
    the plan library when it is built (tools/build_plan_library.py; None: no similar questions) and the
    STACK engine for the plan's Maxima (agents/plan_check.py says nothing when it can't be reached)."""
    from agents.small_planner import AGENTS, SmallPlanner
    if backends is None:
        from agents.backend_router import build_backend
        backends = {agent: build_backend(agent) for agent in AGENTS}
    if index is None:
        from agents.plan_library import load_library
        from agents.plan_search import PlanIndex
        library = load_library()
        index = PlanIndex(library) if library else None
    if client is None:
        from agents.stack_api_client import StackApiClient
        client = StackApiClient()
    return SmallPlanner(backends, index=index, settings=dict(pipeline.plan_settings), client=client)


def run_small_planning_session(
    session: EditingSession, relative_path: str, pipeline, request: str = "",
    backends: Optional[dict] = None, index=None, client=None,
) -> tuple:
    """
    Plan a new question with Small steps' Planner, in the chat, until the plan is ready or the person stops.
    Returns what run_planning_session returns: (plan_text or None, responses, additional_languages,
    agent_settings_change); the last two are always empty here (the form has no languages field yet, and
    no assistant is switched from it). `backends`, `index`, `client`: the tests' stand-ins.
    """
    print("\n" + INTRO)
    xml, metadata, _ = read_session_files(session, relative_path)
    # The same line ours sends at its start: which question planning is about (nothing to show yet).
    emit("planner", "question_preview", f"Preview: {relative_path} is a brand-new question — nothing to render yet.",
         console=False, relative_path=relative_path, xml=xml, **branch_identity(session))
    emit("pipeline", "small_planner", f"{pipeline.title}: Small steps' Planner plans this question with you.",
         console=False)
    planner = _planner_for(pipeline, backends, index, client)
    known_plan = read_branch_plan(session, relative_path)
    hand_edited = False

    def commit_outcome(body: str, message: str, round_label: str = "", plan_content: Optional[str] = None) -> None:
        """One metadata entry on how the conversation ended, committed (the plan with it when locked)."""
        nonlocal metadata
        metadata = append_entry(metadata, MetadataEntry(
            sequence=next_sequence(metadata), agent="planner", body=body, round_label=round_label))
        commit_progress(session, relative_path, xml, message, metadata_content=metadata, plan_content=plan_content)

    def say(text: str) -> None:
        """The turn's message, as the Planner's in the chat (and on a terminal)."""
        print(f"\nPlanner: {text}\n")
        emit("planner", "message", text, console=False)

    def keep_up_with_hand_edits() -> None:
        """A hand save of the plan file since the last turn: kept, never saved over, said once."""
        nonlocal hand_edited, known_plan
        on_branch = read_branch_plan(session, relative_path)
        if not hand_edited and on_branch.strip() != known_plan.strip():
            hand_edited = True
            known_plan = on_branch
            say(HAND_EDIT_KEPT)

    def save_draft() -> None:
        """The plan from the form on the branch, when it changed; ready to build while it is asked for a yes."""
        nonlocal known_plan
        from agents.planning_session import emit_plan_saved
        if hand_edited:
            return
        plan = planner.plan_text()
        waiting_for_yes = planner.asked is not None and planner.asked.key == "APPROVAL"
        if plan.strip() and plan.strip() != known_plan.strip():
            commit_plan(session, relative_path, plan, "Small steps' Planner: plan draft saved")
            known_plan = plan
        if plan.strip():
            emit_plan_saved(session, relative_path, plan, locked=False, ready_to_build=waiting_for_yes)

    def ended(turn) -> Optional[tuple]:
        """The conversation's return value once it ended, else None."""
        from agents.planning_session import PLAN_LOCKED_LABEL, emit_plan_saved
        if turn.abandoned:
            print("\nSession abandoned — no plan produced.\n")
            commit_outcome("Planning session abandoned before any plan was settled.", "Planner: session abandoned")
            return None, planner.responses, [], ""
        if turn.ready:
            plan = read_branch_plan(session, relative_path) if hand_edited else planner.plan_text()
            print("\n[Plan locked in — finalizing.]\n")
            commit_outcome(plan, "Planner: plan finalized", round_label=PLAN_LOCKED_LABEL,
                           plan_content=plan.rstrip() + "\n")
            emit_plan_saved(session, relative_path, plan, locked=True)
            return plan, planner.responses, [], ""
        return None

    opening = request.strip()
    if not opening and not first_message_on_its_way():   # asked what they had just written (T13, 2026-12-30)
        say(ASK_FIRST)
    while not opening:
        opening = input("You: ").strip()
        if opening:
            _left(opening, commit_outcome, planner)
    turn = planner.start(opening)
    while True:
        say(turn.text)
        result = ended(turn)
        if result is not None:
            return result
        save_draft()
        message = input("You: ").strip()
        if not message:
            continue
        _left(message, commit_outcome, planner)
        keep_up_with_hand_edits()
        if message.lower() in START_PHRASES:
            # Build it, or the person's own "start": go ahead with the plan as it stands.
            turn = planner.go(said="Build it.")
            if hand_edited:
                turn.ready = True    # their version is what is built; the form has nothing more to ask
        else:
            turn = planner.reply(message)


def _left(message: str, commit_outcome, planner) -> None:
    """The interface asked to go elsewhere: the conversation is left, recorded, with no further call."""
    request = parse_navigation_request(message)
    if request is None:
        return
    print(f"\n[Leaving this session — switching to {request.describe_target()}.]\n")
    commit_outcome(describe_left_session(request), "Planner: session left via the interface")
    raise QuestionSwitchRequested(request, planner.responses)
