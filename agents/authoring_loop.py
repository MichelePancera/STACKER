"""
Author <-> STACK API validation loop — propose a change to a question's
FIELDS (see agents/author_fields.py; diff or full rewrite, Author's own
choice, see agents/question_editor.py), apply it if needed, assemble the
result into real XML (agents/question_assembler.py — deterministic, no
LLM involved), check that against the real STACK/Maxima engine, and if
something is genuinely wrong, send that specific feedback back to Author
and try again. Bounded to a small number of rounds (see MAX_ROUNDS) — if
the question still isn't right after that many tries, this stops and says
so clearly, rather than quietly handing back something known to be broken.
One refinement (2026-08-10): a response that fails at the FORMAT stage —
unparseable, a diff that didn't apply, an empty diff against a confirmed
failure — gets ONE free retry within the same round, because it produced
zero validation signal and a round consumed on it teaches nothing (defects
2 and 3 of the 08-01 live sittings; see the format-stage comment in the
loop body for the cost bound).

THE RETRIEVER RIDES ALONG, VIA A CALLBACK (2026-07-31):
Reference material for a round arrives as `reference_text` — cheat-sheets
already chosen and pasted by agents/retriever.py — and `refresh_references`
lets whoever owns that retriever re-choose them before every RETRY, given
the fields that just failed and the engine's own complaint. That is
Michele's explicit call (2026-07-30): on a failure it is not only the
Author that should try again with more information, it is also the choice
of what the Author is reading. This loop deliberately knows nothing about
the retriever itself — it is handed text and a callback to get more, the
same way it is handed a backend rather than knowing which model it runs.

SUPERSEDES agents/validated_authoring.py AND agents/edited_authoring.py:
Those two modules used to be genuinely separate loops — one always asking
Author for a complete rewrite (used when there was no existing content to
edit), the other always asking for a diff (used when there was, with the
diff-applies-but-still-fails case handing off to the full-rewrite loop as
a fallback). Both are now the same loop, because Author itself decides
per call which format to use — see agents/question_editor.py's module
docstring for the cost reasoning this is based on (PROJECT_LOG.md, "diff
vs. full rewrite cost crossover"). There is no more hand-off between two
different mechanisms: every round of this one loop can independently be a
diff or a full rewrite, whichever Author judges cheaper that round.

THE FIELDS TEXT IS THE SOURCE OF TRUTH; THE XML IS A DERIVED ARTIFACT:
Every round works over `reference_fields`/`candidate_fields` — the same
flat text Author reads and diffs against (see agents/author_fields.py's
module docstring for why) — and only ASSEMBLES it into XML, via
agents/question_assembler.py, at the point a STACK-API check is actually
needed. `question_title` (the question's own `<name>`) is threaded through
for exactly that assembly step — see that module's assemble_xml()
docstring for why it's a caller-supplied argument, not something Author
decides.

WHY IT STOPS EARLY ON A CONNECTION FAILURE:
Unchanged from before: if the STACK API itself can't be reached at all,
that's an infrastructure problem, not something a better draft will fix —
retrying would just spend money on Author calls that have no chance of
passing. A test run that times out right after the render answered is not
one (2026-12-09): STACK was reached, and the question made it hang; the
Author gets it back with a hint (agents/stack_api_client.py, "A FAILED
TEST RUN").

WHY IT ALSO STOPS EARLY ON THE SAME ERROR TWICE IN A ROW (2026-07-19):
Found live in a real session (dot_product_and_angle, 2026-07-18): a STACK-API
failure whose actual cause was outside Author's own scope entirely (at the
time, a gap in a deterministic testoptions-default table in
agents/author_fields.py — since designed away entirely) still got fed back
to Author as retry_feedback every round, and Author dutifully
rewrote its fields differently each time — but the exact same STACK-API
error text came back regardless, for all 3 rounds, because nothing in
Author's fields could ever have touched the actual broken part. Planner's
own escalation afterward asked Author to do something its fields format has
no way to express, so the SAME 3 rounds repeated identically a second time.
Six identical failures, no chance any of them could have passed. If the
exact same check_result.messages recurs on a SECOND consecutive real
STACK-API failure (not a parse/apply/scope failure — those already retry
cheaply with no API call), that's a strong signal the fault isn't in
whatever Author is changing round to round, so this stops immediately
instead of spending a 3rd round (and, one layer up, risking a whole second
3-round pass after a Planner REJECT) on a failure no rewrite can fix. The
stopped_reason and an explicit note are threaded through to the metadata log
(agents/retrieved_authoring.py's round-trace callback) so whoever
reads the session next — Planner or a human — sees plainly that this needs a
code-level look, not another content rewrite.

WHY EVERY FAILED ROUND'S REASON LEAVES THIS LOOP, NOT JUST THE FINAL ONE:
Michele's own call, and it has survived two redesigns of how: a failed
attempt is worth recording, the same as a passing one. Otherwise a round
that failed the STACK-API check only ever lived in the `reference_fields`
Python variable below, gone the moment the loop ended. It is `round_failures`
on the returned AuthoringResult that carries it now (see RoundFailure) —
plain return values, read by whoever called this.

It used to be an `on_round_complete` callback instead, invoked once per
round with a RoundOutcome, because back then the caller's job was to COMMIT
each round to the session's git branch and this loop must not know what a
commit is. The 2026-07-31 in-memory rewire removed that caller and left the
callback with none; it was deleted 2026-08-10, along with ~30 lines of
docstring explaining a mechanism nothing used. The rule it protected is
unchanged and still worth stating: this loop imports no git and knows
nothing about recording — it returns values and the layer above decides
what they mean (see agents/retrieved_authoring.py's "WHY THIS IS ITS OWN
MODULE").
"""

import html
import re
from dataclasses import dataclass, field
from typing import Callable, Optional

from agents import checked_marks, draft_parts, first_look
from agents.answer_probes import unseen_mark_problems
from agents.api_check_log import log_check
from agents.author_fields import parse_author_fields, whole_again
from agents.backend import AgentBackend
from agents.castext_tidy import language_blocks, standard_words_in_every_language
from agents.fields_tidy import full_marks_within_reach, hints_in_words, one_message_each, random_numbers_worked_out, tidy_fields, value_before_form
from agents.matrix_feedback import quiet_own_lists
from agents.edit_apply import apply_edits, describe_apply_failures
from agents.forbidden_names import fix_forbidden_names, single_backslashes
from agents.materials import names_line
from agents.pipeline_steps import OUR_LOCAL_CHECKS, Draft, run_checks
from agents.progress_log import emit
from agents.qtest_observation import BY_THE_BUILD, dropped_test_warnings, observe_qtests
from agents.maxima_eval import run_evals
from agents.bank_settings import settings_for, stamp_stack_version
from agents.seed_choice import deploy_checked_seeds
from agents.question_fields_bridge import apply_fields_to_xml
from agents.question_editor import parse_proposed_change, propose_question_change
from agents.reference_cache import ReferenceCache
from agents.retriever import pasted_sheet_paths, sheets_not_in
from agents.docs_reader import DESK_HEADINGS
from agents.unknown_functions import unknown_function_problems
from agents.stack_api_client import StackApiClient

MAX_ROUNDS = 3

# What the retriever's pasted cheat-sheets are introduced as, inside the
# reference block that rides as the system prompt's second cached block
# (since 2026-08-10 — see agents/question_editor.py's "SECOND SYSTEM
# BLOCK" section; before that, the same block was prepended to the user
# message). Author's system prompt already tells it these arrive and to
# read them before writing the part they cover (see agents/author.py's
# reference-material section) — this is just the seam where the pasted
# block starts, so it can't be mistaken for the instructions around it.
_CHEAT_SHEET_PREAMBLE = (
    "REFERENCE CHEAT-SHEETS, chosen for the specific STACK constructs this "
    "question uses. Read the ones that bear on what you are writing:"
)


def _with_sheets(retry_feedback, extra_reference: str):
    """The failure to fix, followed by the sheets chosen for it after round 1 (None stays None)."""
    if not retry_feedback or not extra_reference.strip():
        return retry_feedback
    return f"{retry_feedback}\n\nReference sheets chosen for this failure:\n\n{extra_reference}"


def new_reference(fresh: str, already: str) -> str:
    """
    What a retry's reference adds to what the Author already has: the pasted
    sheets not given already (sheets_not_in), and the reference desk's quoted
    lines (agents/docs_reader.py), under their own headings, unless given word
    for word already. The quotes have no sheet header, and sheets_not_in alone
    dropped them all: with the docs reader on, the desk was asked about every
    failure and the Author never saw its answer (found 2026-11-25, while the
    conductor was given the same moments).
    """
    # DESK_HEADINGS: the questions proposed whole too (2026-11-26), which have no sheet header either.
    starts = [fresh.find(heading) for heading in DESK_HEADINGS if heading in (fresh or "")]
    cut = min(starts) if starts else len(fresh or "")
    sheets, quotes = (fresh or "")[:cut], (fresh or "")[cut:].strip()
    if quotes and quotes in (already or ""):
        quotes = ""
    return "\n\n".join(part for part in (sheets_not_in(sheets, already), quotes) if part)


def _join_reference_sections(reference_text: str, cache_preamble: str, materials_line: str = "") -> str:
    """
    The Author's `already_fetched` block: the retriever's freshly pasted
    cheat-sheets (agents/retriever.py) first, then whatever this session
    had already fetched by other means (agents/reference_cache.py's own
    preamble — the read_reference_file tool's history, and any files
    Planner recommended). Either may be empty; "" when both are.

    Two channels rather than one because they answer different questions:
    the sheets are "here is what this question's constructs can silently
    get wrong", the cache is "don't pay to fetch these again".

    `materials_line` (2026-10-23) names the person's materials last: the same
    for every attempt, so it stays in the cached tail.
    """
    sections = []
    if reference_text.strip():
        sections.append(f"{_CHEAT_SHEET_PREAMBLE}\n\n{reference_text.strip()}")
    if cache_preamble.strip():
        sections.append(cache_preamble.strip())
    if materials_line.strip():
        sections.append(materials_line.strip())
    return "\n\n".join(sections)


@dataclass
class RoundFailure:
    """
    Why ONE round of this loop failed, in the words of whatever rejected it
    — the STACK API's own messages, or this loop's complaint about a diff
    that didn't apply, fields that didn't parse, or a scope violation.

    WHY THIS LEAVES THE LOOP AT ALL (2026-08-10, found live 2026-08-01):
    A failed round's reason used to reach nothing but the progress log. The
    Planner, whose whole job after a build is to review it, was told only
    "Build FAILED (stuck_error)" plus the draft XML (see
    agents/retrieved_authoring.py's summarize_build_result), so BOTH of its
    live failure reviews were guesswork — reasoning about nested Maxima and
    variable scope — while the engine's own text named the real causes in
    one line each: a forbidden `displaydp` in an input that expected a plain
    number, and a PRT scoring `None` instead of 1. Recorded for every failed
    round and carried out on AuthoringResult, then on BuildResult, so the
    critic reviews from evidence rather than from inference. See
    PROJECT_LOG.md, 2026-08-01 "later", defect 1.

    `round_number` is this loop's own round counter, and 0 means "no
    authoring round ran at all" — used by agents/retrieved_authoring.py's
    Author-disabled path, where what failed is the draft already on the
    branch rather than anything written this session.
    """
    round_number: int
    text: str


@dataclass
class AuthoringResult:
    """
    The outcome of the whole loop, not just the final draft — same "show
    how it got there, not just where it ended up" philosophy every other
    bounded loop in this project uses.

    `final_fields` is the real source of truth (see module docstring);
    `final_xml` is the assembled artifact matching it. Both are only
    meaningful together — see each field's own None-handling below.

    stopped_reason is one of: "passed", "exhausted_rounds", "api_unreachable",
    or "stuck_error" (see the loop's own "identical failure twice in a row"
    check below).

    `last_feedback` is what the NEXT round would have been told was wrong —
    the STACK-API's messages, or a parse/apply/scope complaint — and is ""
    on a run that passed. It exists so a caller running this loop one round
    at a time (see agents/retrieved_authoring.py) can carry the real reason
    forward without re-deriving it from `history`, where a round that never
    reached the API has no check result to read it off at all.

    `round_failures` is the same kind of text for EVERY failed round, not
    just the last one (see RoundFailure). The two are deliberately both
    here and are not the same thing: `last_feedback` is one string meant to
    be fed BACK to the Author as its next retry prompt, while
    `round_failures` is the trace a person or the Planner reads to tell a
    build that made progress from one that failed the same way three times.
    Empty on a run that passed on its first round.

    `observations` (2026-08-13, the qtest severity split) is the LAST
    checked round's qtest observations — mismatches on cases expecting less
    than full marks, which no longer fail a round (see
    agents/stack_api_client.py's QtestObservation). Carried whether the
    build passed or not: the Planner review resolves each one as "intended"
    or "bug" either way. Only the last round's, deliberately — earlier
    rounds' observations describe drafts that no longer exist.
    """
    succeeded: bool
    rounds_used: int
    final_xml: Optional[str]
    final_fields: Optional[str]
    deviations: str
    stopped_reason: str
    history: list = field(default_factory=list)  # list of (AgentResponse, StackApiCheckResult-or-None)
    last_feedback: str = ""
    round_failures: list = field(default_factory=list)  # RoundFailure, one per FAILED round
    observations: list = field(default_factory=list)  # QtestObservation, from the last checked round
    # The table of the answers tried on the passing draft (agents/qtest_observation.py), for the review.
    answers_tried: str = ""
    # What passed but the person should look at (2026-11-26): see EngineChecked.warnings.
    warnings: list = field(default_factory=list)


def local_checks(candidate_fields: str, existing_fields: str, topic: str, existing_xml: str, question_title: str,
                 stack_api_client, steps_off=()) -> tuple:
    """
    Everything checkable without the STACK API, reported together, as
    (xml, problems): what the build runs on each of the Author's replies, and
    the MCP server's `local_checks` tool (agents/mcp_server.py), so both run
    the same checks. `existing_fields`/`existing_xml` are the question before
    the change ("" for a new one); `topic`, the plan or instruction (the
    checks that a plan may allow read it). These used to run one at a time, each spending a
    whole round on one mistake (live 2026-10-09: an empty TRUENEXT one
    round, missing node DESCRIPTIONs the next).
    """
    try:
        parsed_fields = parse_author_fields(candidate_fields)
    except ValueError as e:
        return None, [f"Fields could not be parsed: {e}"]
    # The checks on the fields alone, from the list of the pipeline's steps, in its order (issue #66,
    # agents/pipeline_steps.py: what each one catches is written there, and the Pipeline page shows it):
    # nothing out of place, no forbidden name left, functions called rightly, +c in an integral, no
    # silent marks, full marks not for the form alone, one feedback for a wrong matrix, no answer read
    # too early. The plan in `topic` may allow some.
    draft = Draft(fields=candidate_fields, parsed=parsed_fields, existing=existing_fields, topic=topic)
    problems = run_checks(OUR_LOCAL_CHECKS, draft, off=steps_off)
    # The fields are mapped onto the question's existing XML
    # (agents/question_fields_bridge.py), so an edit keeps what it
    # doesn't change. Fields that parse can still fail here: a PRT
    # node whose TRUENEXT isn't a plain digit (live 2026-10-02).
    try:
        xml = apply_fields_to_xml(existing_xml, candidate_fields, question_title)
    except ValueError as e:
        xml = None
        problems.append(f"Fields could not be assembled: {e}")
    # A function neither Maxima nor STACK has (setequal, subtract):
    # one /render asks the engine, and says nothing if it can't
    # (agents/unknown_functions.py). Only for a draft otherwise sound.
    if xml is not None and not problems and "unknown_functions" not in steps_off:
        problems += unknown_function_problems(candidate_fields, xml, stack_api_client)
    return xml, problems


# --- One round's checks, shared by the app's build (below) and the conductor (agents/conductor.py) -----------
# The two front doors run the same code in the same order (docs/skills_and_tools_design.md, section 7:
# "two front doors to keep in step"); only the round's bookkeeping is each one's own. `say` is the
# progress log's emit in the app; the conductor, inside an MCP server, passes a silent one.

def read_reply(reply_text: str, reference_fields: str, round_entry_feedback: Optional[str],
               say: Optional[Callable] = None) -> tuple:
    """
    The Author's reply read as fields: (change, candidate_fields, problem).
    A complete fields block is taken as it is; a diff is applied to
    `reference_fields`. `problem` is None on success, otherwise a FORMAT
    failure in words for the Author: a reply that produced no candidate, so
    nothing could reach a check. `round_entry_feedback` is what the round set
    out to fix (None on a fresh start). Shared by the app's build and the
    conductor (agents/conductor.py).
    """
    say = say or emit
    try:
        change = parse_proposed_change(reply_text)
    except ValueError as e:
        say("author", "invalid_response", f"could not be parsed: {e}")
        return None, None, f"Your response could not be parsed: {e}"
    if change.format == "diff":
        if not change.edits and round_entry_feedback:
            # Defect 2 of the 08-01 sittings, three times live: an
            # empty diff against a round that exists BECAUSE a check
            # failed. Changing nothing cannot fix a confirmed
            # failure, so this is caught here, before a validation
            # round is spent re-checking unchanged fields.
            say("author", "empty_diff", "proposed an empty diff against a confirmed failure — nothing to check.")
            return change, None, (
                "You proposed an empty diff ([]), but this round exists because a "
                "previous attempt FAILED a real check — changing nothing cannot fix "
                "that. Propose the actual change; if you believe the failure is not "
                "fixable from the fields, say so under DEVIATIONS while still "
                "proposing your best attempt."
            )
        say("pipeline", "applying_edits", f"applying {len(change.edits)} proposed edit(s)...")
        apply_result = apply_edits(reference_fields, change.edits)
        if not apply_result.succeeded:
            # `reference_fields` passed so a not-found old_string
            # comes back with the closest text that IS there — the
            # live case lost a round to a near-miss the Author then
            # had to re-guess from memory (defect 3).
            failure_text = describe_apply_failures(apply_result.failures, document=reference_fields)
            say("pipeline", "apply_failed", f"diff did not apply cleanly:\n{failure_text}")
            return change, None, f"Some of your proposed edits could not be applied:\n{failure_text}"
        return change, apply_result.resulting_text, None
    say("author", "full_rewrite", "responded with a complete fields block, not a diff.")
    return change, whole_again(change.full_fields, reference_fields), None


@dataclass
class FieldsChecked:
    """What the build makes of the Author's fields before the STACK engine (check_fields)."""
    fields: str              # after the build's own mends: the next round starts from these
    xml: Optional[str]       # the assembled question, when the fields assemble
    problems: list           # [] when the fields are a usable question
    name_fixes: list         # forbidden names replaced (agents/forbidden_names.py), in words
    tidied: list             # what the code tools mended (agents/fields_tidy.py), in words


def check_fields(candidate_fields: str, existing_fields: str, topic: str, existing_xml: str, question_title: str,
                 stack_api_client, code_tools: tuple = (), say: Optional[Callable] = None,
                 steps_off=()) -> FieldsChecked:
    """
    The build's mends, then every check before the STACK engine (local_checks):
    a forbidden name with an exact replacement is replaced in the fields; the
    code tools the pipeline turns on mend what has one reading, on a new
    question only (on an edit they would change what nobody asked to change:
    the bank sweep of 2026-11-03, parentheses in 10 finished questions).
    """
    say = say or emit  # read now, not when the module loads, so a test that replaces emit is heard
    candidate_fields, doubled = single_backslashes(candidate_fields)
    if doubled:
        say("pipeline", "tidied", f"Code tidied the fields: the doubled backslashes of {doubled} formula{'s' if doubled > 1 else ''}")
    candidate_fields, name_fixes = fix_forbidden_names(candidate_fields)
    for fix in name_fixes:
        say("pipeline", "name_fixed", fix)
    tools_now = code_tools if not (existing_fields or "").strip() else ()
    candidate_fields, tidied, tidy_problems = tidy_fields(candidate_fields, tools_now)
    candidate_fields, worked_out = random_numbers_worked_out(candidate_fields)
    candidate_fields, shared_out = full_marks_within_reach(candidate_fields)
    candidate_fields, reordered = value_before_form(candidate_fields, existing_fields)
    candidate_fields, quieter = one_message_each(candidate_fields, existing_fields)
    tidied = list(tidied) + worked_out + shared_out + reordered + quieter
    if (existing_fields or "").strip():
        candidate_fields, hinted = hints_in_words(candidate_fields, existing_fields)
        tidied += hinted
    if "multilang" not in (existing_fields or ""):   # a bank whose Moodle has the filter keeps its way of writing
        candidate_fields, blocks = language_blocks(candidate_fields)
        tidied += blocks
    if "quiet_lists" not in steps_off:
        candidate_fields, quieted = quiet_own_lists(candidate_fields, existing_fields)
        tidied = list(tidied) + quieted
    for fix in tidied:
        say("pipeline", "tidied", f"Code tidied the fields: {fix}")
    say("pipeline", "assembling", "checking the fields and assembling them into XML...")
    xml, problems = local_checks(candidate_fields, existing_fields, topic, existing_xml, question_title, stack_api_client,
                                 steps_off)
    xml, said = standard_words_in_every_language(xml)
    for fix in said:
        say("pipeline", "tidied", f"Code tidied the question: {fix}")
    tidied = list(tidied) + said
    return FieldsChecked(fields=candidate_fields, xml=xml, problems=tidy_problems + problems,
                         name_fixes=name_fixes, tidied=tidied)


def _same_draw(before: str, after: str) -> bool:
    """Are the question variables of the two the same, so that its variants still are what they were?"""
    was, now = (re.search(r"<questionvariables>.*?</questionvariables>", xml or "", re.S) for xml in (before, after))
    return bool(was and now) and "".join(was.group(0).split()) == "".join(now.group(0).split())


@dataclass
class EngineChecked:
    """What the STACK engine makes of an assembled question (check_with_engine)."""
    xml: str                 # stamped, with the steady outcomes kept as test cases
    observation: object      # agents/qtest_observation.py's Observation; its `problems` fail the round
    check_result: object     # StackApiCheckResult, or None when the observation already failed the round
    # What passed but the person should look at, never failing the round (Michele, 2026-11-26): a clumsy but
    # right display, a route giving marks that no test case reaches, variants left out because a named mistake
    # equals another answer there. Each line says what and where.
    warnings: list = field(default_factory=list)


def check_with_engine(candidate_xml: str, stack_api_client, bank_root: Optional[str],
                      say: Optional[Callable] = None, steps_off=(), missed_before: Optional[set] = None) -> EngineChecked:
    """
    The engine's part of a round: the question stamped with the STACK version
    of the bank's Moodle (the stamp decides whether the test cases written next
    can expect a whole route of answer notes, agents/bank_settings.py); the
    answers worth trying, tried on every variant and kept as test cases
    (agents/qtest_observation.py), the model answers' case expecting full
    marks; a route giving marks that no test case reaches (agents/answer_probes.py,
    live 2026-11-09), asked only for what the build could not reach itself and
    only when the engine answered; then STACK's own render and tests.

    `missed_before`, one set for the whole build: the (tree, answer test) each round's model answers failed on
    are added to it, and a draft that passes without one of those tests in that tree is a warning for the
    Planner (qtest_observation.dropped_test_warnings; 2026-11-29).
    """
    say = say or emit
    say("stack_api", "observing", "trying the model answers, other forms and the named mistakes...")
    candidate_xml = stamp_stack_version(candidate_xml, settings_for(bank_root)["stack_version"])
    observation = observe_qtests(candidate_xml, stack_api_client)
    candidate_xml = observation.xml
    if observation.table:   # what each answer got, for the work panel
        say("stack_api", "answers_tried", observation.table, console=False)
    warnings = list(getattr(observation, "warnings", []) or [])
    if missed_before is not None:
        missed_before |= set(getattr(observation, "missed_tests", set()) or set())
    if observation.observed and not observation.problems and "unseen_marks" not in steps_off:
        # A route giving marks that no test case reaches: told, not failing the round (Michele, 2026-11-26: "non
        # sono convinto che sia necessariamente un errore"). Until then it failed the round (2026-11-09).
        warnings += unseen_mark_problems(candidate_xml, observation.seen)
    if observation.problems:
        return EngineChecked(xml=candidate_xml, observation=observation, check_result=None)
    drop = list(getattr(observation, "drop_seeds", []) or [])
    if drop:
        # The variants where a named mistake equals another answer, left out of those students get: the
        # check below then tests only the others, and they are the ones deployed (agents/seed_choice.py).
        from agents.seed_choice import with_deployed_seeds
        from agents.stack_api_client import CHECK_SEEDS, _DEPLOYED_SEED
        tried = _DEPLOYED_SEED.findall(candidate_xml) or [str(s) for s in range(1, CHECK_SEEDS + 1)]
        candidate_xml = with_deployed_seeds(candidate_xml, [s for s in tried if s not in drop])
    from agents.stack_api_client import _DEPLOYED_SEED, with_check_seeds
    say("stack_api", "checking", "checking the result (render + test)...", answers=candidate_xml.count("<qtest>"),
        variants=len(_DEPLOYED_SEED.findall(with_check_seeds(candidate_xml))))   # said while they wait: what STACK does here is what a chat doesn't
    check_result = stack_api_client.check_question(candidate_xml)
    warnings += list(getattr(check_result, "warnings", []) or [])
    if missed_before:
        warnings += dropped_test_warnings(missed_before, candidate_xml)
    if check_result.passed and not check_result.connection_error:
        checked_marks.keep(candidate_xml)   # the tick in the bank's list
    return EngineChecked(xml=candidate_xml, observation=observation, check_result=check_result, warnings=warnings)


def without_the_builds_tests(xml: str, existing_xml: str) -> str:
    """The question without the test cases the build added by itself, by their descriptions; those there before stay."""
    def kept(case) -> str:
        described = re.search(r"<description>(.*?)</description>", case.group(0), re.S)
        words = html.unescape(described.group(1).replace("<![CDATA[", "").replace("]]>", "")).strip() if described else ""
        own = words == "The model answers" or words.endswith(BY_THE_BUILD)
        return "" if own and words not in html.unescape(existing_xml) else case.group(0)
    return re.sub(r"\s*<qtest>.*?</qtest>", kept, xml, flags=re.S)


@first_look.while_building
def propose_and_validate_question(
    backend: AgentBackend,
    topic: str,
    existing_fields: str,
    instruction: str,
    question_title: str,
    stack_api_client: Optional[StackApiClient] = None,
    max_rounds: int = MAX_ROUNDS,
    reference_cache: Optional[ReferenceCache] = None,
    existing_xml: str = "",
    bank_root: Optional[str] = None,
    retry_feedback: Optional[str] = None,
    reference_text: str = "",
    refresh_references: Optional[Callable[[str, str], str]] = None,
    code_tools: tuple = (),
    ask_docs: Optional[Callable[[str], str]] = None,
    steps_off: tuple = (),
    only_that: bool = False,
) -> AuthoringResult:
    """
    `only_that`: a small change to a question already there ("smaller numbers, nothing else"). What the
    question lacked before the change is not held against it, and the build's own tests aren't kept in it: a
    one-line edit came back with feedback, a label and six tests, all asked for by the checks (2026-12-28).

    Propose a change implementing `instruction` against `existing_fields`
    (empty for a brand-new question), apply it if it's a diff, assemble the
    result into XML, and check that against the STACK API — retrying up to
    max_rounds times, with specific feedback each time, for a diff-
    application problem, unparseable fields, or a genuine STACK/Maxima
    problem in the assembled result. Each round re-fetches nothing from
    git — this is one continuous, in-process round-trip loop, exactly like
    the two loops it replaces (see module docstring); the cross-round git
    boundary lives one level up, in agents/planned_authoring.py — never inside
    this loop or the phase around it (see agents/retrieved_authoring.py).

    A round that fails the STACK-API check (as opposed to a diff that
    simply didn't apply) revises from that round's own resulting fields,
    not the original `existing_fields` — same "fix forward from your own
    latest attempt" behavior the two predecessor loops both already had.

    `question_title` is passed straight through to
    agents/question_assembler.py's assemble_xml() — see that function's
    docstring for why it's supplied by the caller rather than decided by
    Author.

    `reference_cache` — see agents/question_editor.py's
    propose_question_change() docstring; a fresh, empty one is created if
    not given, so this function still works when called on its own.

    `bank_root` — see agents/author.py's _tool_executor() docstring;
    passed straight through to every propose_question_change() call this
    loop makes.

    `retry_feedback` seeds round 1 with a problem already known before this
    call started — the failure a previous call of this same loop ended on
    (see agents/retrieved_authoring.py, which runs this one round at a
    time). Left None for a fresh start.

    `reference_text`/`refresh_references` — the cheat-sheets the Author
    reads, and how to re-choose them before a retry; see the module
    docstring's "THE RETRIEVER RIDES ALONG". `refresh_references` is called
    as `refresh_references(fields_that_just_failed, why_it_failed)` and
    returns the replacement reference text; omit it to keep round 1's
    sheets for every round.

    `ask_docs` — the reference desk's answer, with the docs_reader tool on
    (agents/docs_reader.py): the Author asks it in read_reference_file's place,
    and no file already read is pasted whole.
    """
    if stack_api_client is None:
        stack_api_client = StackApiClient()
    if reference_cache is None:
        reference_cache = ReferenceCache()

    history = []
    round_failures = []  # RoundFailure per failed round — see _record_failure() below
    reference_fields = existing_fields
    previous_failure_messages = None  # see module docstring's "WHY IT ALSO STOPS EARLY..."
    missed_tests = set()  # each round's (tree, answer test) the model answers failed on: check_with_engine
    # The maxima_eval tool, when the pipeline turns it on: the Author's try_maxima, answered by the engine.
    try_maxima = ((lambda variables, expression: run_evals(stack_api_client, [expression], variables))
                  if "maxima_eval" in code_tools else None)
    last_observations = []  # the last checked round's QtestObservations — see AuthoringResult
    failed_before_stack = False  # the last round never reached the STACK API
    # What the build itself changed in the Author's fields (forbidden names,
    # agents/forbidden_names.py): told to the Author on a retry, and to the
    # review with the deviations.
    name_fixes = []
    # Sheets a failure brought in after round 1, sent in the message (see below).
    extra_reference = ""
    # The names of the person's materials, read once for the whole build (agents/materials.py, 2026-10-23).
    materials_line = names_line(bank_root)

    for round_number in range(1, max_rounds + 1):
        emit("pipeline", "round_start", f"=== Authoring round {round_number}/{max_rounds} ===",
             header=True, round=round_number, max_rounds=max_rounds)

        # Re-choose the reference material for a retry, from what actually
        # went wrong — never on round 1, whose sheets the caller already
        # picked from the plan itself, and never after a format mistake the
        # local checks already named exactly (live 2026-10-09: the Retriever
        # misread those as STACK problems and picked unrelated sheets).
        #
        # Round 1's sheets stay where they are, byte for byte, so the cache
        # keeps reading them; a sheet the failure brings in goes in this
        # round's message, next to the failure it is for (2026-10-21: on
        # 2026-10-20 every retry rewrote 10-13k tokens of cache).
        if round_number > 1 and refresh_references is not None and retry_feedback and not failed_before_stack:
            new_sheets = new_reference(refresh_references(reference_fields, retry_feedback),
                                       f"{reference_text}\n\n{extra_reference}")
            extra_reference = "\n\n".join(part for part in (extra_reference, new_sheets) if part)
        failed_before_stack = False

        def _record_failure(messages):
            """
            Record WHY this round failed, so the reason can leave the loop on
            the returned AuthoringResult (see RoundFailure).

            Every failure branch below already computes the text explaining
            itself, and every one of them calls this — which is exactly why
            the recording lives here rather than being repeated seven times.
            A branch added later that forgot to call it would be the silent
            kind of gap: a Planner reviewing a failure with no reason
            attached, which is the bug this exists to prevent.
            """
            text = "\n".join(str(message) for message in messages).strip()
            if text:  # nothing to carry if the reason came through empty
                round_failures.append(RoundFailure(round_number=round_number, text=text))

        def _propose_and_apply():
            """
            One Author call, through parse and (for a diff) apply. Returns
            (response, change, candidate_fields, problem) — `problem` is None
            on success, otherwise a description of a FORMAT failure: a
            response that produced no candidate at all, so nothing could
            even reach a validation check.
            """
            emit("author", "proposing", "proposing a change (diff or full rewrite, its own choice)...")
            response = propose_question_change(
                backend, topic, reference_fields, instruction,
                retry_feedback=_with_sheets(retry_feedback, extra_reference),
                # The plan is the message's own topic; its copies in the
                # session history become a pointer (see preamble()).
                # A sheet the Retriever pasted isn't repeated among the files
                # already read (reference_cache.preamble's pasted_sheets).
                already_fetched=_join_reference_sections(
                    reference_text, reference_cache.preamble(
                        plan_shown_elsewhere=topic, pasted_sheets=pasted_sheet_paths(reference_text),
                        documents=ask_docs is None),
                    materials_line,
                ),
                bank_root=bank_root,
                ask_docs=ask_docs,
                try_maxima=try_maxima,
            )
            reference_cache.record(response)
            change, candidate_fields, problem = read_reply(response.text, reference_fields, round_entry_feedback)
            return response, change, candidate_fields, problem

        def _attempt():
            """
            One Author call through every local check: (response, change,
            candidate_fields, xml, problem). On a local problem the broken
            candidate comes back too, so the retry fixes forward from it.
            """
            response, change, candidate_fields, problem = _propose_and_apply()
            if problem is not None:
                return response, change, candidate_fields, None, problem
            # The build's mends and every check before the engine (check_fields above): the next round
            # starts from the mended fields, and the Author is told what was changed, so it keeps it.
            checked = check_fields(candidate_fields, existing_fields, topic, existing_xml, question_title,
                                   stack_api_client, code_tools, steps_off=steps_off)
            candidate_fields, xml, problems = checked.fields, checked.xml, checked.problems
            if only_that and problems:
                there_before = set(local_checks(existing_fields, existing_fields, topic, existing_xml, question_title,
                                                stack_api_client, steps_off)[1])
                problems = [p for p in problems if p not in there_before]
            for note in checked.name_fixes + [f"Code tidied the fields: {fix}" for fix in checked.tidied]:
                if note not in name_fixes:
                    name_fixes.append(note)
            first_look.look(candidate_fields, whole=True)
            draft_parts.written(candidate_fields)
            fixes = checked.name_fixes + checked.tidied
            if problems:
                problem_text = "\n".join(f"- {p}" for p in problems)
                emit("author", "invalid_fields", f"not a usable question yet:\n{problem_text}")
                if fixes:
                    problem_text += "\n\nThe build also changed your fields; keep these changes:\n" + "\n".join(fixes)
                return response, change, candidate_fields, None, f"Your response isn't a usable question yet:\n{problem_text}"
            return response, change, candidate_fields, xml, None

        # EVERY CHECK BEFORE THE STACK API GETS ONE FREE RETRY PER ROUND
        # (2026-08-10 for unparseable responses and diffs that didn't apply;
        # since 2026-10-09 also for fields that don't parse, assemble or
        # pass the scope check). Nothing reached the STACK API, so consuming
        # a round on it spends a third of the budget learning nothing. The
        # retry costs one extra Author call; a second failure consumes the
        # round, so a systematically broken Author still exhausts rather
        # than looping.
        round_entry_feedback = retry_feedback  # what this round set out to fix
        response, change, candidate_fields, candidate_xml, problem = _attempt()
        if problem is not None:
            history.append((response, None))
            _record_failure([f"{problem}\n[Recovered without spending a round — the Author was immediately re-asked.]"])
            if candidate_fields is not None:
                reference_fields = candidate_fields
            retry_feedback = (
                f"{round_entry_feedback}\n\nAdditionally, your latest response had a format "
                f"problem that must not recur:\n{problem}"
            ) if round_entry_feedback else problem
            emit("pipeline", "format_retry",
                 "that response never reached a validation check — re-asking within the "
                 "same round (this does not consume a round).")
            response, change, candidate_fields, candidate_xml, problem = _attempt()
        if problem is not None:
            history.append((response, None))
            _record_failure([problem])
            if candidate_fields is not None:
                reference_fields = candidate_fields
            retry_feedback = (
                f"{round_entry_feedback}\n\nAdditionally, your latest response had a format "
                f"problem that must not recur:\n{problem}"
            ) if round_entry_feedback else problem
            failed_before_stack = True
            continue

        # The engine's part (check_with_engine above): the stamp, the answers tried on every variant and
        # kept as test cases, the routes no test reaches, then STACK's render and tests.
        engine = check_with_engine(candidate_xml, stack_api_client, bank_root, steps_off=steps_off,
                                   missed_before=missed_tests)
        candidate_xml, observation = engine.xml, engine.observation
        if observation.problems:
            # The model answers miss full marks on some variant, or a route
            # that gives marks has no test case: the round fails as a failed
            # check does.
            emit("stack_api", "check_failed", "FAILED: " + "; ".join(observation.problems))
            log_check(topic, round_number, False, observation.problems)
            history.append((response, None))
            _record_failure(observation.problems)
            reference_fields = candidate_fields
            retry_feedback = "\n".join(observation.problems)
            if name_fixes:
                retry_feedback += "\n\nThe build also changed your fields; keep these changes:\n" + "\n".join(name_fixes)
            previous_failure_messages = observation.problems
            continue
        check_result = engine.check_result
        log_check(topic, round_number, check_result.passed, check_result.messages)
        history.append((response, check_result))
        last_observations = check_result.observations

        if check_result.connection_error:
            emit("stack_api", "unreachable", f"UNREACHABLE: {check_result.connection_error}")
            emit("pipeline", "stopped", "Stopping — this is an infrastructure problem, not something another attempt will fix.")
            _record_failure([f"UNREACHABLE: {check_result.connection_error}"])
            return AuthoringResult(
                succeeded=False, rounds_used=round_number, final_xml=candidate_xml,
                final_fields=candidate_fields, deviations="", stopped_reason="api_unreachable", history=history,
                last_feedback=f"UNREACHABLE: {check_result.connection_error}",
                round_failures=round_failures,
            )

        if check_result.passed:
            emit("stack_api", "check_passed", f"PASSED: {'; '.join(check_result.messages)}")
            if only_that:
                candidate_xml = without_the_builds_tests(candidate_xml, existing_xml)
            # The variants just tested become the ones students get (issue #60, agents/seed_choice.py).
            # Not by a small change that draws nothing new: the plot was mended, and six variants were gone (T32, 2026-12-30).
            if not (only_that and _same_draw(existing_xml, candidate_xml)):
                candidate_xml = deploy_checked_seeds(candidate_xml, stack_api_client)
            # On show at once, whatever is still touched up or reviewed after it (2026-12-29: a Quick question had
            # passed at 1:15 and came on the screen at 2:20).
            emit("stack_api", "passed_draft", "It works in STACK.", console=False, xml=candidate_xml)
            return AuthoringResult(
                succeeded=True, rounds_used=round_number, final_xml=candidate_xml,
                final_fields=candidate_fields, stopped_reason="passed", history=history,
                deviations="\n".join(part for part in [change.deviations.strip(), *name_fixes] if part),
                round_failures=round_failures,
                observations=check_result.observations,
                answers_tried=observation.table,
                warnings=engine.warnings,
            )

        emit("stack_api", "check_failed", f"FAILED: {'; '.join(check_result.messages)}")

        if check_result.messages and check_result.messages == previous_failure_messages:
            emit("pipeline", "stopped",
                 "Stopping — this exact STACK-API error repeated verbatim on a second consecutive "
                 "attempt with different fields content, so another rewrite is very unlikely to fix "
                 "it (probably a bug outside Author's own scope — see module docstring).")
            stuck_messages = list(check_result.messages) + [
                "",
                "[STOPPED EARLY: this exact error repeated verbatim across two consecutive attempts "
                "with different fields content — very unlikely to be something Author's fields can "
                "fix by rewriting. Needs a human/code-level look, not another retry.]",
            ]
            _record_failure(stuck_messages)
            return AuthoringResult(
                succeeded=False, rounds_used=round_number, final_xml=candidate_xml,
                final_fields=candidate_fields, deviations="", stopped_reason="stuck_error", history=history,
                last_feedback="\n".join(stuck_messages),
                round_failures=round_failures,
                observations=check_result.observations,
            )

        _record_failure(check_result.messages)
        reference_fields = candidate_fields
        retry_feedback = "\n".join(check_result.messages)
        if name_fixes:
            # The fields the Author continues from are the fixed ones: say why
            # they differ from what it wrote, so it keeps the change.
            retry_feedback += "\n\nThe build also changed your fields; keep these changes:\n" + "\n".join(name_fixes)
        previous_failure_messages = check_result.messages

    emit("pipeline", "exhausted",
         f"=== Stopped after {max_rounds} rounds — still not passing, not returning a broken question as final. ===",
         header=True, max_rounds=max_rounds)

    final_fields = reference_fields or None
    final_xml = None
    if final_fields:
        try:
            final_xml = apply_fields_to_xml(existing_xml, final_fields, question_title)
        except ValueError:
            final_xml = None  # last attempt's fields weren't even parseable — nothing sensible to assemble

    return AuthoringResult(
        succeeded=False, rounds_used=max_rounds, final_xml=final_xml,
        final_fields=final_fields, deviations="", stopped_reason="exhausted_rounds", history=history,
        last_feedback=retry_feedback or "",
        round_failures=round_failures,
        observations=last_observations,
    )
