"""
A new question written with the AI author, started from the web app's
+ New question (plan section 3.3, "A new question, two roads"): straight to
the Planner, with no Concierge turn and nothing billed before it. Built
2026-10-07, web app phase 1 step 3.

WHAT HAPPENS: the person describes the question and picks its category;
pressing Start planning is asking for a draft, so the draft is made (a
branch with the empty question on it, agents/planned_authoring.py's NEW
path, the same one the Concierge's handoff used to take), then the Planner
session runs on it: plan, build, review, as in every sitting. The
description reaches the Planner as the person's first message (the web
app's server hands it over at the Planner's first prompt). When the
question's session ends (added, kept as a draft, discarded, stopped), the
sitting ends with it: the web app has no Concierge to land back at, so
there is no billed "what next?" turn either.

NO ISSUE IS FILED. A New question claims no request (mockup, ai.js); the
standing rule (Michele, 2026-09-29) is that no issue, branch or PR is made
unless the person asks, and Start planning asks for the draft only.

CHANGE WITH THE AI (the UI restructure, 2026-10-30, docs/ui_restructure.md
§8.4): the same direct road for a question already in the bank. `change`
makes the draft as the Concierge's "edit this question" handoff does
(planned_authoring's EDIT mode with no branch to resume: a fresh branch off
main, the question as it is there), and the Planner hears the person's
description of the change as their first message. No issue either.

THE BACKENDS are built when the run starts, through make_backends below,
which a test or the stand-in server replaces with replay backends
(agents/replay_backend.py): no test ever bills a model.
"""

import html
import re
import unicodedata
from typing import Callable, Optional

from agents import backend_router
from agents.concierge import ParsedConciergeDecision
from agents.interface_decision import buttons_decide
from agents.planned_authoring import PlannedPipelineResult, _run_one_question_session, _validate_save_path
from agents.progress_log import emit
from agents.stack_api_client import StackApiClient

# Said when the AI road is asked for with no AI key set up (+ New question, Change with the AI,
# Carry on with the AI on a draft): the web app's server refuses with it (422), and the page
# offers the hand road instead (docs/ui_restructure.md §8.4).
NO_AI_KEY = "Writing with the AI needs an AI key. Add one in Settings › AI keys, or write it yourself."

# How long a file name made from a description may be (letters before ".xml").
_NAME_CHARACTERS = 48
# Words that say nothing about a question's topic, left out of its file name.
_FILLER = {"a", "an", "the", "of", "in", "on", "to", "for", "and", "with", "that", "students", "student",
           "question", "questions", "i", "want", "we", "need", "make", "write", "some", "who", "where",
           "is", "are", "be", "by", "from", "respect"}


def file_name_for(description: str, taken: set, from_description: bool = False) -> str:
    """
    A file name for the new question, from the first words of its
    description ("Students factorise a monic quadratic…" ->
    "factorise_monic_quadratic.xml"), made unique against `taken` (names
    already in the category). Letters, digits and underscores only, so it
    is a safe file and folder name on every system (_validate_save_path).

    `from_description`: the words are the person's description of the
    question (+ New question), not a title someone chose (a batch's
    sub-issue, the Concierge's name): one-letter words and words with a digit are
    left out too, since in a maths description they are mostly its
    variables and ranges, and a word already used.
    """
    plain = unicodedata.normalize("NFKD", description).encode("ascii", "ignore").decode("ascii").lower()
    # "Differentiate a*x^n with respect to x, where a and n are random integers (a from 2 to 9..."
    # gave "differentiate_x_n_respect_x_n_are_random", the title the question then showed
    # ("Differentiate x n respect x n are random"; tester D, 2026-12-04, on the installed app).
    words = []
    for w in re.findall(r"[a-z0-9]+", plain):
        if w in _FILLER:
            continue
        # Any word with a digit is maths, not a topic word ("x^2-5x+6" gave "..._5x", 2026-12-04).
        if from_description and (len(w) < 2 or any(c.isdigit() for c in w) or w in words):
            continue
        words.append(w)
    stem = ""
    for word in words:
        longer = f"{stem}_{word}" if stem else word
        if len(longer) > _NAME_CHARACTERS:
            break
        stem = longer
    stem = stem or "new_question"
    name, number = stem, 2
    while f"{name}.xml" in taken:
        name, number = f"{stem}_{number}", number + 1
    return f"{name}.xml"


def save_path_for(category: str, file_name: str) -> str:
    """
    Where the new question goes: its category's folders, then the file
    ("algebra / linear" -> "algebra/linear/<file>"). ValueError, in words
    for the person, when the category can't be a folder path.
    """
    folders = [part.strip() for part in category.split("/") if part.strip()] if category else []
    path = "/".join(folders + [file_name])
    problem = _validate_save_path(path)
    if problem:
        raise ValueError(f"The category can't be used as it is: the path {problem}")
    return path


# --- The hand road: a blank question, as Moodle's form starts one -------------------

# The form's sections as Moodle's new STACK question opens: the question text
# with its first answer box and tree (house style keeps the feedback tag in
# the question text), one algebraic input and one tree whose node compares
# it with the model answer.
#
# The model answer and node 1's teacher's answer are both `ta1`, the house
# name for the teacher's answer, which the person then defines in the
# question variables; not empty (UI restructure, 2026-10-30): with both empty
# the form didn't build, so a blank question opened red before the person had
# typed anything. The question variables stay empty on purpose: a made-up
# value there ("ta1: 0") would be a wrong answer nobody sees, while an
# undefined ta1 shows as "ta1" in the preview's model answer.
BLANK_TEACHERS_ANSWER = "ta1"
BLANK_SECTIONS = (
    ("QUESTIONVARIABLES", ""),
    ("QUESTIONTEXT", "<p></p>\n<p>[[input:ans1]] [[validation:ans1]]</p>\n<p>[[feedback:prt1]]</p>"),
    ("GENERALFEEDBACK", ""),
    ("QUESTIONNOTE", ""),
    ("INPUT ans1", f"TYPE: algebraic\nTANS: {BLANK_TEACHERS_ANSWER}\nANSWERTEST: AlgEquiv"),
    ("PRT prt1", f"NODE 0:\nSANS: ans1\nTANS: {BLANK_TEACHERS_ANSWER}\nTRUESCORE: 1\nFALSESCORE: 0"),
)

# What the edit is grafted onto (agents/human_edit.py's xml_from_fields_text
# needs a question it can read, and an empty model answer isn't one). Never
# shown: the form shows BLANK_SECTIONS, and an edit that leaves a model answer
# empty doesn't build, with the reason, as in Moodle, where they are required.
_SEED_FIELDS = (
    "QUESTIONTEXT:\n<p>[[input:ans1]] [[validation:ans1]]</p>\n<p>[[feedback:prt1]]</p>\n\n"
    "QUESTIONVARIABLES:\n\n\n"
    "INPUT ans1:\nTYPE: algebraic\nTANS: 0\nANSWERTEST: AlgEquiv\n\n"
    "PRT prt1:\nNODE 0:\nSANS: ans1\nTANS: 0\nTRUESCORE: 1\nFALSESCORE: 0\n"
)


def blank_question(bank_name: str, category: str, name: str, taken: set) -> dict:
    """
    A new question for the hand road: where it goes (`relative_path`, in its
    own folder in a native bank), the XML an edit is grafted onto, and the
    form's blank sections. Nothing is written: the first Save draft makes
    its branch and file. `taken`: the paths already in the bank.
    ValueError, in words for the person, for a category that can't be a path.
    """
    from agents.author_fields import parse_author_fields
    from agents.question_assembler import assemble_xml
    from agents.question_bank import _layout_for, _nest_new_question_path, with_existing_folder_case
    from agents.question_banks import resolve_bank

    bank = resolve_bank(bank_name)
    layout = bank.layout
    names = {path.replace("\\", "/").rsplit("/", 1)[-1] for path in taken}
    path = save_path_for(category, file_name_for(name or "new question", names))
    if _layout_for(layout).supports_folder_per_question:
        path = _nest_new_question_path(path)
    path = with_existing_folder_case(path, bank_root=bank.path, layout=layout)
    title = (name or "New question").strip()
    return {
        "relative_path": path,
        # <name> is written as given (assemble_xml), so a title with < or & is escaped here.
        "xml": assemble_xml(parse_author_fields(_SEED_FIELDS), html.escape(title, quote=False)),
        "sections": [{"label": label, "body": body} for label, body in BLANK_SECTIONS],
        "title": title,
    }


def as_copy(bank_name: str, path: str, name: str, commit: str = "") -> dict:
    """
    {xml, sections, title} of a new question that starts as the bank's question at `path`, to be changed by hand (Make a
    copy, 2026-12-29: a second question much like the first is how most are written, and without the AI it began from an
    empty form). Its ID number is left out: two questions can't share one in Moodle. `commit`: the version that was on
    screen, a draft or an older one. ValueError when it isn't there.
    """
    from agents.human_edit import sections_from_xml
    from agents.question_bank import read_question_file, read_question_file_at_commit
    from agents.question_banks import resolve_bank
    from agents.question_details import IDNUMBER, with_details
    from agents.question_settings import apply_settings
    bank = resolve_bank(bank_name)
    xml = (read_question_file_at_commit(commit, path, bank_root=bank.path, layout=bank.layout) if commit
           else read_question_file(path, bank_root=bank.path, layout=bank.layout))
    if not xml.strip():
        raise ValueError("That question isn't in this bank any more, so there is nothing to copy.")
    xml = with_details(apply_settings(xml, f"NAME: {name.strip()}") if name.strip() else xml, {IDNUMBER: ""})
    return {"xml": xml, "sections": [{"label": s.label, "body": s.body} for s in sections_from_xml(xml)],
            "title": name.strip()}


# What counts as content in a question's text: anything left once the HTML tags, the
# [[input:…]]-style tags and the spaces are taken out, or a picture of some kind.
_STACK_TAG = re.compile(r"\[\[[^\]]*\]\]")
_HTML_TAG = re.compile(r"<[^>]+>")
_PICTURE = re.compile(r"<(img|svg|iframe|object|video|audio|canvas)\b", re.IGNORECASE)


def has_question_text(xml: str) -> bool:
    """
    Whether the question says anything to the student: its question text
    holds words, maths or a picture, beyond the answer boxes and feedback
    tags. The blank form's text is only those tags, so an untouched blank
    question has none (the walk of 2026-10-30 put one in the bank). A file
    that can't be read counts as having none.
    """
    from xml.etree import ElementTree

    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError:
        return False
    question = next((q for q in root.iter("question") if q.get("type") != "category"), None)
    text = question.findtext("questiontext/text", "") if question is not None else ""
    if _PICTURE.search(text):
        return True
    plain = html.unescape(_HTML_TAG.sub(" ", _STACK_TAG.sub(" ", text)))
    return bool(plain.strip())


def make_backends() -> dict:
    """The four agents' backends, each reading its model from the session's settings (agents/backend_router.py)."""
    return {agent: backend_router.build_backend(agent_name=agent)
            for agent in ("author", "retriever", "planner")}


def run_new_question(bank_name: str, save_path: str, backends: Optional[dict] = None,
                     stack_api_client: Optional[StackApiClient] = None, resume_branch: str = "",
                     change: bool = False) -> PlannedPipelineResult:
    """
    Make the draft at `save_path` in the bank, then the Planner session on
    it, to the end of the question's session. Returns its
    PlannedPipelineResult. `backends`: {"author", "retriever", "planner"},
    made by make_backends() when not given.

    `resume_branch` (2026-10-12, issue #5): the draft already exists, made
    by Start working on this on a request (agents/bank_requests.py), with
    the question at `save_path` on that branch; the Planner session runs on
    it, as after a Concierge handoff, instead of making a new one.

    `change` (Change with the AI, 2026-10-30): `save_path` is a question
    already in the bank; its draft is a fresh branch off main holding it as
    it is there, the same EDIT session a Concierge handoff starts.
    """
    backends = backends or make_backends()
    if resume_branch:
        emit("pipeline", "draft_question", f"Planning on the draft {resume_branch} in '{bank_name}': {save_path}",
             console=False, bank_name=bank_name, save_path=save_path, branch_name=resume_branch)
        decision = ParsedConciergeDecision(mode="EDIT", bank_name=bank_name, relative_path=save_path,
                                           resume_branch=resume_branch)
    elif change:
        # The page reads this record: the conversation is about changing this question
        # (webapp/server/run_host.py's conversation_state marks the question `change`).
        emit("pipeline", "change_question", f"Changing a question in '{bank_name}': {save_path}",
             console=False, bank_name=bank_name, relative_path=save_path)
        decision = ParsedConciergeDecision(mode="EDIT", bank_name=bank_name, relative_path=save_path)
    else:
        emit("pipeline", "new_question", f"Starting a new question in '{bank_name}': {save_path}",
             console=False, bank_name=bank_name, save_path=save_path)
        decision = ParsedConciergeDecision(mode="NEW", bank_name=bank_name, save_path=save_path)
    # The web app's road: only its Add to bank button approves a review (agents/interface_decision.py).
    with buttons_decide():
        result = _run_one_question_session(
            decision, backends["author"], backends["retriever"], backends["planner"],
            stack_api_client or StackApiClient(),
        )
    emit("pipeline", "question_session_ended", f"The question's session ended: {result.stopped_reason}.",
         console=False, stopped_reason=result.stopped_reason, relative_path=result.relative_path,
         succeeded=result.succeeded)
    return result


def new_question_pipeline(bank_name: str, save_path: str, backends_factory: Callable = None,
                          stack_api_factory: Callable = None, resume_branch: str = "",
                          change: bool = False) -> Callable:
    """
    What a sitting runs for a new question: a function of no arguments (an
    AgentRun's pipeline). The factories are called on the run's own thread,
    when it starts; by default they are looked up here at that moment, so a
    test can stand replay backends in (make_backends). `resume_branch` and
    `change`: as run_new_question's.
    """
    def pipeline():
        backends = (backends_factory or make_backends)()
        client = stack_api_factory() if stack_api_factory else None
        return run_new_question(bank_name, save_path, backends=backends, stack_api_client=client,
                                resume_branch=resume_branch, change=change)

    return pipeline
