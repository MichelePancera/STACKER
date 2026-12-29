"""
Which block builds a question from a locked plan (2026-11-02): the pipeline
in use says (agents/pipelines.py). One call for the callers
(agents/planned_authoring.py, tools/author_bench.py), so neither needs to
know which blocks exist, and the AI author's own block
(agents/retrieved_authoring.py) stays exactly as it was.

- "author": build_question, unchanged.
- "one_form": agents/form_build.py, Small steps since 2026-12-29: one short form, the rest code's.
- "finest": agents/finest.py, the AI author's build examined and made better.
- "small_steps": agents/small_steps.py, its first version (the small_steps_v1 pipeline). A plan it can't build yet (an answer
  box it doesn't make) goes to the AI author, and the review is told so.
  With the AI author switched off, no agent builds anything in either block:
  the person writes by hand and the build only checks their draft, as before.
"""

from typing import Optional

from agents.agent_settings import live_settings
from agents.pipelines import BUILD_BLOCKS, PipelineProblem, build_for, chosen
from agents.progress_log import emit
from agents.retrieved_authoring import BuildResult, build_question


def choose(new_question: bool) -> tuple:
    """
    (block, settings) for one question, decided once when its build starts: the pipeline in use
    (PIPELINE), or ours when that pipeline can't be read, said where the person sees it.
    """
    try:
        pipeline = chosen()
    except PipelineProblem as problem:
        emit("pipeline", "pipeline_unusable", f"{problem} This question is built with ours.")
        return "author", {}
    block = build_for(pipeline, new_question)
    if block != pipeline.block:
        emit("pipeline", "pipeline_otherwise",
             f"The {pipeline.title} pipeline builds new questions only: the AI author builds this change.")
    return block, (pipeline.settings if block == pipeline.block else {})


def build(
    block: str,
    author_backend,
    plan: str,
    *,
    question_title: str,
    settings: Optional[dict] = None,
    existing_fields: str = "",
    existing_xml: str = "",
    instruction: Optional[str] = None,
    step_backends: Optional[dict] = None,
    **author_options,
) -> BuildResult:
    """
    Build with `block`. `author_options` go to build_question as they always have (retriever_backend,
    stack_api_client, reference_cache, bank_root, previous_selection, max_rounds); `step_backends` are
    the Small steps agents' own (built from Settings when omitted).
    """
    if block not in BUILD_BLOCKS:
        raise ValueError(f"There's no build block called {block!r}.")
    if block == "ben":
        # Ben Davies's kit (agents/ben_pipeline.py): his roles on their own backends, from Settings.
        from agents.ben_pipeline import build_ben
        return build_ben(plan, question_title=question_title, settings=settings, existing_xml=existing_xml,
                         backends=step_backends, bank_root=author_options.get("bank_root"))
    if block == "finest" and live_settings().get("author").enabled:
        from agents.finest import build_finest
        given = {name: default for name, (_kind, default) in BUILD_BLOCKS["finest"].items()} | (settings or {})
        return build_finest(author_backend, plan, question_title=question_title, settings=given,
                            existing_fields=existing_fields, existing_xml=existing_xml, instruction=instruction,
                            code_tools=_author_tools(settings), steps_off=author_steps_off(settings), **author_options)
    if block in ("one_form", "small_steps") and live_settings().get("author").enabled:
        defaults = {name: default for name, (_kind, default) in BUILD_BLOCKS[block].items()}
        options = dict(question_title=question_title, settings={**defaults, **(settings or {})},
                       existing_fields=existing_fields, instruction=instruction,
                       stack_api_client=author_options.get("stack_api_client"), bank_root=author_options.get("bank_root"),
                       backends=step_backends)
        if block == "one_form":
            from agents.form_build import build_form
            result, why = build_form(plan, **options)
        else:
            from agents.small_steps import build_small_steps
            # The sheets the Planner named reach the docs finder as a hint, as they reach ours' Retriever.
            cache = author_options.get("reference_cache")
            result, why = build_small_steps(
                plan, suggested_sheets=cache.suggested_sheets() if cache is not None else None, **options)
        if result is not None:
            return result
        fallback = build_question(author_backend, plan, question_title=question_title, existing_fields=existing_fields,
                                  existing_xml=existing_xml, instruction=instruction,
                                  code_tools=_author_tools(settings), steps_off=author_steps_off(settings),
                                  **author_options)
        note = f"Small steps can't build this question yet ({why}): the AI author built it."
        fallback.deviations = "\n".join(part for part in (note, fallback.deviations) if part)
        return fallback
    # The code tools ours turns on reach the AI author's loop (2026-11-03; agents/fields_tidy.py).
    return build_question(author_backend, plan, question_title=question_title, existing_fields=existing_fields,
                          existing_xml=existing_xml, instruction=instruction,
                          code_tools=_author_tools(settings), steps_off=author_steps_off(settings), **author_options)


def author_steps_off(settings: Optional[dict]) -> tuple:
    """The house rules the pipeline switches off that the AI author's build has (agents/pipeline_steps.py)."""
    from agents.pipeline_steps import ORDER
    return tuple(name for name in (settings or {}).get("steps_off", ()) if name in ORDER["author"])


def _author_tools(settings: Optional[dict]) -> tuple:
    """The pipeline's code tools the AI author's loop knows how to call (agents/code_tools.py)."""
    from agents.code_tools import CODE_TOOLS
    return tuple(t for t in (settings or {}).get("tools", ()) if t in CODE_TOOLS and "author" in CODE_TOOLS[t].blocks)
