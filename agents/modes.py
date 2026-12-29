"""
The four ways of working, picked for one request (Michele, 2026-12-29: "the main options should be lightning, deep,
small steps, analyze ... extremely clear and available to the users").

  Lightning    creates, changes or answers at once, then checks (agents/guide_work.py, agents/several_now.py)
  Deep         the same with a plan, practice students and a review: our pipeline, `standard`
  Small steps  Deep's work cut small enough for small models: `small_steps`
  Analyze      reads a group of questions, reports, and does the fixes the person picks: `analysis`

THE CONTRACT. A mode is LIGHTNING or a pipeline's name (agents/pipelines.py), so a person's own pipeline, or Ben's, is
a mode too with nothing to add here. It lives on the session (agents/session.py's `way`): agents/pipelines.py's
chosen_name() reads it first, and the pipeline in use (Settings) stays what a session with no mode works with. It
travels with the work: a batch keeps it (agents/batch.py's Batch.pipeline), so a question started again after a restart
is planned and built the way it was asked for.
"""

from typing import Optional

LIGHTNING = "lightning"

NOTES = {
    "build": ("[Interface note: the person picked {title} for this: a new question or a change is planned before it is "
              "written. One: start_new_question or start_work_on_question. Several: {several}. Anything else, do or answer as usual.]"),
    "analysis": "[Interface note: the person picked Analyze: look at the questions they name as a set, with `analyze`.]",
}

BACK_TO_LIGHTNING = "[Interface note: the person picked Lightning again: what they ask for is done at once, with no plan.]"


class Way:
    """The mode the person picked in this session; "" while none was."""

    def __init__(self, mode: str = ""):
        self.mode = mode


def known(mode: str) -> bool:
    """Whether this is a mode there is: "" (none picked), Lightning, or a pipeline."""
    from agents import pipelines
    if mode in ("", LIGHTNING):
        return True
    try:
        pipelines.get(mode)
    except pipelines.PipelineProblem:
        return False
    return True


def picked_pipeline() -> str:
    """The pipeline picked in this session, by name; "" for none (Lightning is none: what it hands over goes to the one in use)."""
    from agents.session import current_session
    mode = current_session().way.mode
    return "" if mode == LIGHTNING else mode


def plans_first() -> bool:
    """Whether the person picked a way that plans before it writes: the Guide then has no tool that writes at once."""
    from agents import pipelines
    name = picked_pipeline()
    if not name:
        return False
    try:
        return pipelines.get(name).kind != "analysis"
    except pipelines.PipelineProblem:
        return False


def sets_too(mode: Optional[str] = None) -> bool:
    """Whether several questions are made as a set (agents/question_set.py) in this mode, the picked one when not given: Lightning, and Deep, which
    shows the list first. Another pipeline builds a question in its own way, so its several go to the Coordinator."""
    from agents import pipelines
    mode = picked_pipeline() if mode is None else mode
    return mode in ("", LIGHTNING, pipelines.DEFAULT) or known(mode) and pipelines.get(mode).kind == "analysis"


def note(mode: str) -> str:
    """What the Guide is told with a message sent in this mode; "" when there is nothing to say."""
    from agents import pipelines
    if mode in ("", LIGHTNING):
        return ""
    try:
        pipeline = pipelines.get(mode)
    except pipelines.PipelineProblem:
        return ""
    several = "write_several, whose list waits for their yes" if sets_too(mode) else "an issue, handed to the Coordinator"
    return NOTES["analysis" if pipeline.kind == "analysis" else "build"].format(title=pipeline.title, several=several)
