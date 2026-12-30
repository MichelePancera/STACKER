"""
A quiz: an ordered set of a bank's questions, with the settings a Moodle
quiz needs (issue #8; session 4 of docs/batch_work_plan.md; research in
docs/webapp/research_quizzes.md; log "2026-10-22 (session 4)").

TWO FILES PER QUIZ, in the quiz's own folder (quizzes/<stem>/):

- `<stem>_quiz.json`: qbank_gitsync's quiz file, in gitsync's own schema,
  exactly (checked against maths/moodle-qbank_gitsync at commit 70a48fc:
  classes/external/export_quiz_data.php, import_quiz_data.php and
  testrepoparent/testrepo_quiz_quiz-1/import-quiz_quiz.json). Four blocks:
  `quiz` (name, intro, introformat, questionsperpage, grade, navmethod),
  `sections` (firstslot, heading, shufflequestions), `questions` (slot,
  page, requireprevious, maxmark, and one of quizfilepath/nonquizfilepath)
  and `feedback` (the overall-feedback bands). Not one key more: gitsync's
  CLI sends every key of `quiz` to Moodle, and Moodle's web-service check
  refuses an unexpected key ("Unexpected keys ... detected"), so a single
  extra key would break a gitsync import.
- `<stem>_quiz_settings.json`: ours. Everything gitsync doesn't carry, under
  Moodle's own field names (preferredbehaviour, attempts, grademethod, the
  review options...), so it maps one to one onto Moodle's form, the
  checklist and any future route. The random "pick N from a category"
  slots live here too, because gitsync has no random slots at all.

The stem is gitsync's own file name for the quiz (cli_helper.php's
get_quiz_structure_path): the name cut to 100 bytes, lowercased, each run of
gitsync's "bad characters" made one "-". gitsync's importquiztomoodle finds
the quiz file in a folder by the pattern `.*_quiz\\.json`, which our
`_quiz_settings.json` does not match, so the two files can share a folder.

SLOTS. Every slot has its number in the whole quiz. A fixed question is in
`<stem>_quiz.json`; a random pick of N questions takes N slots (as Moodle's
"Add a random question" does) starting at its `slot`, in the settings file.
Together they number 1..N with no gap. Pages run 1, 2, ... with the slots.

WHERE QUIZZES LIVE. In both layouts, a folder per quiz under `quizzes/` at the
bank's root. What the layout changes is how a question is named: the
`nonquizfilepath` is the question's path from the repo root with a leading
"/", as gitsync's manifest writes it ("/top/<category>/<file>.xml" in a
gitsync bank, "/questions/..." in a native one). For a gitsync bank that is
"today's layout, imported per quiz": `importquiztomoodle -d quizzes/<stem>
-p <the bank's manifest>`. gitsync's whole-course layout (a sibling
`<course>_quiz_<quiz>/` folder) is deferred (docs/batch_work_plan.md).
gitsync reads only .xml and .yml as questions, so these .json files are
never mistaken for one.

A CHANGE IS A PULL REQUEST, like a question's: one draft branch per quiz,
`quiz-edit/<stem>` (plus a short hash when the stem has other characters:
draft_branch), its commits and its PR; the quiz is in the bank once
someone merges it. Nothing here is called unless the person asked for that
quiz (CLAUDE.md, the standing rule on branches and PRs).

EXPORT. One import-safe Moodle XML file with every question the quiz needs
(its fixed questions and every question a random slot can pick from), each
in a category under one named after the quiz, plus a step-by-step checklist
for building the quiz in Moodle by hand. No Moodle connection (CLAUDE.md).
"""

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from typing import Optional
from xml.sax.saxutils import escape as xml_escape

from agents import question_bank
from agents.moodle_import_defaults import make_import_safe
from agents.app_name import APP_NAME

QUIZZES_FOLDER = "quizzes"
QUIZ_FILE_SUFFIX = "_quiz.json"  # gitsync's cli_helper::QUIZ_FILE
SETTINGS_FILE_SUFFIX = "_quiz_settings.json"
DRAFT_BRANCH_PREFIX = "quiz-edit/"

# gitsync's cli_helper::BAD_CHARACTERS, as a Python pattern: / \ ? % ' * : | " < > space . $ ! ` & tab.
_GITSYNC_BAD_CHARACTERS = re.compile(r"[/\\?%'*:|\"<> .$!`&\t]+")

# The exact keys of gitsync's file (export_quiz_data.php's execute_returns, minus the
# questionbankentryid and name the CLI swaps for a file path).
GITSYNC_TOP_KEYS = ("quiz", "sections", "questions", "feedback")
GITSYNC_QUIZ_KEYS = ("name", "intro", "introformat", "questionsperpage", "grade", "navmethod")
GITSYNC_SECTION_KEYS = ("firstslot", "heading", "shufflequestions")
GITSYNC_QUESTION_KEYS = ("slot", "page", "requireprevious", "maxmark")
GITSYNC_QUESTION_PATH_KEYS = ("quizfilepath", "nonquizfilepath")
GITSYNC_FEEDBACK_KEYS = ("feedbacktext", "feedbacktextformat", "mingrade", "maxgrade")

NAVIGATION_METHODS = ("free", "sequential")

# Moodle's question behaviours (core question/behaviour/), with the label its form shows.
BEHAVIOURS = {
    "deferredfeedback": "Deferred feedback",
    "adaptive": "Adaptive mode",
    "adaptivenopenalty": "Adaptive mode (no penalties)",
    "interactive": "Interactive with multiple tries",
    "immediatefeedback": "Immediate feedback",
    "deferredcbm": "Deferred feedback with CBM",
    "immediatecbm": "Immediate feedback with CBM",
}
# mod/quiz/lib.php: QUIZ_GRADEHIGHEST 1, QUIZ_GRADEAVERAGE 2, QUIZ_ATTEMPTFIRST 3, QUIZ_ATTEMPTLAST 4.
GRADE_METHODS = {1: "Highest grade", 2: "Average grade", 3: "First attempt", 4: "Last attempt"}
OVERDUE_HANDLING = {
    "autosubmit": "Open attempts are submitted automatically",
    "graceperiod": "There is a grace period when open attempts can be submitted, but no more questions answered",
    "autoabandon": "Attempts must be submitted before time expires, or they are not counted",
}
# mod/quiz/classes/admin/review_setting.php: the eight review rows and the four times.
REVIEW_FIELDS = {
    "reviewattempt": "The attempt",
    "reviewcorrectness": "Whether correct",
    "reviewmaxmarks": "Max marks",
    "reviewmarks": "Marks",
    "reviewspecificfeedback": "Specific feedback",
    "reviewgeneralfeedback": "General feedback",
    "reviewrightanswer": "Right answer",
    "reviewoverallfeedback": "Overall feedback",
}
REVIEW_TIMES = {
    "during": "During the attempt",
    "immediately": "Immediately after the attempt",
    "open": "Later, while the quiz is still open",
    "closed": "After the quiz is closed",
}


def _all_review_times() -> dict:
    return {time: True for time in REVIEW_TIMES}


def _default_review() -> dict:
    """Moodle's site defaults (mod/quiz/settings.php): every box ticked, except overall feedback during the attempt."""
    review = {name: _all_review_times() for name in REVIEW_FIELDS}
    review["reviewoverallfeedback"]["during"] = False
    return review


# Our settings file: Moodle's field name -> its default, Moodle's own site default
# (mod/quiz/settings.php, MOODLE_405_STABLE) unless noted.
SETTINGS_DEFAULTS = {
    "timeopen": 0,               # a Unix time; 0 = not set
    "timeclose": 0,
    "timelimit": 0,              # seconds; 0 = no limit
    "overduehandling": "autosubmit",
    "graceperiod": 86400,        # seconds; used with overduehandling "graceperiod"
    "attempts": 0,               # 0 = unlimited
    "grademethod": 1,
    "gradepass": 0,              # the gradebook's "Grade to pass"; 0 = not set
    "preferredbehaviour": "deferredfeedback",
    "shuffleanswers": True,
    "canredoquestions": False,
    "attemptonlast": False,
    "decimalpoints": 2,
    "questiondecimalpoints": -1,  # -1 = same as for overall grades
}
SETTINGS_KEYS = tuple(SETTINGS_DEFAULTS) + tuple(REVIEW_FIELDS) + ("randomslots",)
RANDOM_SLOT_KEYS = ("slot", "page", "maxmark", "category", "includesubcategories", "randomcount")


class QuizProblems(ValueError):
    """A quiz that can't be saved or exported as it is: `problems` says each thing wrong, in plain words."""

    def __init__(self, problems: list):
        self.problems = list(problems)
        super().__init__("This quiz can't be saved as it is:\n" + "\n".join(f"- {p}" for p in self.problems))


# Said wherever a quiz has random picks, because the Concierge twice told a person the opposite (live
# tests 2026-10-30). Checked in Moodle 4.5's code: quiz_start_new_attempt (mod/quiz/locallib.php)
# hands the fixed questions to random_question_loader as used, and the loader "will never return
# questions passed into the constructor as $usedquestions"; it marks each pick used too. (A category
# too small for its picks is refused before saving: quiz_problems.)
RANDOM_PICKS_NEVER_REPEAT = ("Moodle never gives a random pick a question already in the attempt, "
                             "whether a fixed one or another pick.")


class QuizNotFound(ValueError):
    """There's no quiz by that file name where it was looked for."""


@dataclass
class QuizQuestion:
    """
    One fixed slot. `question` is the question's path as the rest of the code
    names it (under the bank's root folder, agents/question_bank.py). A
    question in the quiz's own question bank (gitsync's `quizfilepath`, found
    only in a file gitsync exported) has `in_quiz_folder` set, and `question`
    is then its path under quizzes/<stem>/.
    """
    question: str
    slot: int
    page: int = 1
    maxmark: float = 1.0
    requireprevious: bool = False
    in_quiz_folder: bool = False


@dataclass
class RandomSlot:
    """`randomcount` slots from `slot` on, each a random question from `category` (a folder of the bank, "" = all of it)."""
    slot: int
    category: str
    randomcount: int = 1
    page: int = 1
    maxmark: float = 1.0
    includesubcategories: bool = False


@dataclass
class QuizSection:
    firstslot: int = 1
    heading: str = ""
    shufflequestions: bool = False


@dataclass
class FeedbackBand:
    """Overall feedback for a grade from `mingrade` (included) to `maxgrade` (not included), as Moodle stores it."""
    feedbacktext: str
    mingrade: float
    maxgrade: float
    feedbacktextformat: int = 0


@dataclass
class Quiz:
    """
    A quiz, both files read into one. `stem` is its file name, fixed when it
    was first saved (a later rename changes `name`, never the folder).
    `settings` holds every key of SETTINGS_DEFAULTS and REVIEW_FIELDS.
    """
    name: str
    questions: list = field(default_factory=list)       # [QuizQuestion]
    randomslots: list = field(default_factory=list)     # [RandomSlot]
    sections: list = field(default_factory=lambda: [QuizSection()])
    feedback: list = field(default_factory=list)        # [FeedbackBand]
    intro: str = ""
    introformat: int = 0
    questionsperpage: int = 1     # Moodle's "New page": 0 = never, n = every n questions
    grade: float = 10.0           # the quiz's maximum grade (Moodle's site default)
    navmethod: str = "free"
    settings: dict = field(default_factory=dict)
    stem: str = ""

    def __post_init__(self):
        self.settings = {**SETTINGS_DEFAULTS, **_default_review(), **(self.settings or {})}
        if not self.stem:
            self.stem = quiz_stem(self.name)

    def slot_count(self) -> int:
        return len(self.questions) + sum(r.randomcount for r in self.randomslots)

    def slots_in_order(self) -> list:
        """Every fixed question and every random pick, by slot."""
        return sorted([*self.questions, *self.randomslots], key=lambda s: s.slot)


# --- Names and places -----------------------------------------------------------------------


def quiz_stem(name: str) -> str:
    """
    gitsync's file name for a quiz called `name`, without "_quiz.json"
    (cli_helper::get_quiz_structure_path): the first 100 bytes, lowercased the
    way PHP's strtolower does (ASCII letters only), each run of a bad
    character made "-". A character cut in half at byte 100 is dropped.
    """
    cut = name.encode("utf-8")[:100].decode("utf-8", errors="ignore")
    lowered = "".join(c.lower() if "A" <= c <= "Z" else c for c in cut)
    return _GITSYNC_BAD_CHARACTERS.sub("-", lowered)


def quizzes_folder(layout: str = "native") -> str:
    """The folder of every quiz in a bank of this layout: quizzes/ at the root, in both (see the module docstring)."""
    question_bank._layout_for(layout)  # refuses an unknown layout, as every bank read does
    return QUIZZES_FOLDER


def quiz_folder(stem: str, layout: str = "native") -> str:
    """quizzes/<stem>: the folder gitsync's importquiztomoodle takes with -d."""
    if not stem or stem in (".", "..") or "/" in stem or "\\" in stem:
        raise ValueError(f"'{stem}' is not a quiz's file name.")
    return f"{quizzes_folder(layout)}/{stem}"


def quiz_file_path(stem: str, layout: str = "native") -> str:
    return f"{quiz_folder(stem, layout)}/{stem}{QUIZ_FILE_SUFFIX}"


def settings_file_path(stem: str, layout: str = "native") -> str:
    return f"{quiz_folder(stem, layout)}/{stem}{SETTINGS_FILE_SUFFIX}"


def draft_branch(stem: str) -> str:
    """
    The quiz's one draft branch. Only plain characters, so git takes it
    whatever the quiz is called; and one branch per stem (C2 of the review
    of 2026-10-22: "Verifica unità 1" and "Verifica unit 1" shared one).
    When the plain name isn't the stem itself, or is cut short, a short hash
    of the stem follows it.
    """
    slug = re.sub(r"[^a-z0-9_-]+", "-", stem).lstrip("-")
    if slug != stem or len(slug) > 80:
        tag = hashlib.sha1(stem.encode("utf-8")).hexdigest()[:8]
        slug = f"{slug[:70].rstrip('-') or 'quiz'}-{tag}"
    return DRAFT_BRANCH_PREFIX + slug


def gitsync_question_path(relative_path: str, layout: str = "native") -> str:
    """A question as gitsync's manifest names it: from the repo root, with a leading "/" ("/top/algebra/q1.xml")."""
    root_folder = question_bank._layout_for(layout).root_folder
    return f"/{root_folder}/{question_bank._validate_relative_path(relative_path, layout=layout)}"


def _from_gitsync_question_path(path: str, layout: str) -> str:
    root_folder = question_bank._layout_for(layout).root_folder
    normalized = str(path).replace("\\", "/").strip("/")
    if not normalized.startswith(root_folder + "/"):
        raise ValueError(f"'{path}' is not a question of this bank (it should start with /{root_folder}/).")
    return normalized[len(root_folder) + 1:]


def bank_category(relative_path: str, layout: str = "native") -> str:
    """
    The question's category as a folder path, "algebra/linear" ("" at the
    top). The same rule as agents/app_service.py's question_category: in a
    native bank, the question's own folder is not a category.
    """
    folders = relative_path.replace("\\", "/").strip("/").split("/")[:-1]
    stem = os.path.splitext(os.path.basename(relative_path.replace("\\", "/")))[0]
    if layout == "native" and folders and folders[-1] == stem:
        folders = folders[:-1]
    return "/".join(folders)


def _norm_category(category: str) -> str:
    return "/".join(part.strip() for part in str(category or "").replace("\\", "/").split("/") if part.strip())


def in_category(relative_path: str, category: str, include_subcategories: bool, layout: str = "native") -> bool:
    own = bank_category(relative_path, layout)
    category = _norm_category(category)
    if own == category:
        return True
    return include_subcategories and (category == "" or own.startswith(category + "/"))


# --- The two files --------------------------------------------------------------------------


def _number_text(value: float, places: int) -> str:
    """A number as Moodle's export writes a decimal column (grade "10.00000", maxmark "1.0000000")."""
    return f"{float(value):.{places}f}"


def gitsync_file(quiz: Quiz, layout: str = "native") -> dict:
    """`<stem>_quiz.json`'s content, in gitsync's schema and value types (strings where Moodle's export has them)."""
    questions = []
    for q in sorted(quiz.questions, key=lambda q: q.slot):
        path_key = "quizfilepath" if q.in_quiz_folder else "nonquizfilepath"
        path = "/" + q.question.strip("/") if q.in_quiz_folder else gitsync_question_path(q.question, layout)
        questions.append({path_key: path, "slot": str(q.slot), "page": str(q.page),
                          "requireprevious": int(bool(q.requireprevious)), "maxmark": _number_text(q.maxmark, 7)})
    return {
        "quiz": {"name": quiz.name, "intro": quiz.intro, "introformat": str(quiz.introformat),
                 "questionsperpage": str(quiz.questionsperpage), "grade": _number_text(quiz.grade, 5),
                 "navmethod": quiz.navmethod},
        "sections": [{"firstslot": str(s.firstslot), "heading": s.heading, "shufflequestions": int(bool(s.shufflequestions))}
                     for s in quiz.sections],
        "questions": questions,
        "feedback": [{"feedbacktext": b.feedbacktext, "feedbacktextformat": str(b.feedbacktextformat),
                      "mingrade": _number_text(b.mingrade, 5), "maxgrade": _number_text(b.maxgrade, 5)}
                     for b in quiz.feedback],
    }


def settings_file(quiz: Quiz) -> dict:
    """`<stem>_quiz_settings.json`'s content: Moodle's field names, the review options as named boxes, the random slots."""
    content = {key: quiz.settings[key] for key in SETTINGS_DEFAULTS}
    for key in REVIEW_FIELDS:
        content[key] = {time: bool(quiz.settings[key].get(time)) for time in REVIEW_TIMES}
    content["randomslots"] = [{"slot": r.slot, "page": r.page, "maxmark": r.maxmark, "category": r.category,
                               "includesubcategories": r.includesubcategories, "randomcount": r.randomcount}
                              for r in sorted(quiz.randomslots, key=lambda r: r.slot)]
    return content


def _as_json_text(content: dict) -> str:
    # Four spaces, like PHP's JSON_PRETTY_PRINT; real characters rather than \u escapes, so a PR diff reads.
    return json.dumps(content, indent=4, ensure_ascii=False) + "\n"


def gitsync_schema_problems(content) -> list:
    """
    Everything in `content` (a parsed `_quiz.json`) that gitsync's schema
    doesn't have, or that it needs and is missing. Empty when it matches.
    """
    if not isinstance(content, dict):
        return ["The quiz file isn't a JSON object."]
    problems = []
    if sorted(content) != sorted(GITSYNC_TOP_KEYS):
        problems.append(f"The quiz file must have exactly the blocks {', '.join(GITSYNC_TOP_KEYS)}; it has "
                        f"{', '.join(sorted(content)) or 'none'}.")
    quiz = content.get("quiz")
    if not isinstance(quiz, dict) or sorted(quiz) != sorted(GITSYNC_QUIZ_KEYS):
        problems.append(f"Its 'quiz' block must have exactly {', '.join(GITSYNC_QUIZ_KEYS)}.")

    def each(block, keys, optional_path=False):
        items = content.get(block)
        if not isinstance(items, list):
            problems.append(f"Its '{block}' block must be a list.")
            return
        for number, item in enumerate(items, 1):
            if not isinstance(item, dict):
                problems.append(f"'{block}' item {number} isn't an object.")
                continue
            keys_here = set(item)
            if optional_path:
                paths = keys_here & set(GITSYNC_QUESTION_PATH_KEYS)
                if len(paths) != 1:
                    problems.append(f"'{block}' item {number} needs exactly one of quizfilepath or nonquizfilepath.")
                keys_here -= paths
            if sorted(keys_here) != sorted(keys):
                problems.append(f"'{block}' item {number} must have exactly {', '.join(keys)}.")

    each("sections", GITSYNC_SECTION_KEYS)
    each("questions", GITSYNC_QUESTION_KEYS, optional_path=True)
    each("feedback", GITSYNC_FEEDBACK_KEYS)
    return problems


def _int(value, what: str) -> int:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{what} must be a whole number, not {value!r}.")
    if number != int(number):
        raise ValueError(f"{what} must be a whole number, not {value!r}.")
    return int(number)


def _float(value, what: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{what} must be a number, not {value!r}.")


def _bool(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes")
    return bool(value)


def quiz_from_files(quiz_text: str, settings_text: Optional[str], stem: str, layout: str = "native") -> Quiz:
    """
    Read a quiz's two files back. ValueError when the quiz file isn't
    gitsync's schema or a value can't be read; a missing settings file means
    Moodle's defaults (a quiz gitsync exported has none).
    """
    try:
        content = json.loads(quiz_text)
    except json.JSONDecodeError as e:
        raise ValueError(f"The quiz file isn't valid JSON: {e}")
    problems = gitsync_schema_problems(content)
    if problems:
        raise QuizProblems(problems)
    head = content["quiz"]
    questions = []
    for item in content["questions"]:
        in_quiz_folder = "quizfilepath" in item
        path = (str(item["quizfilepath"]).replace("\\", "/").strip("/") if in_quiz_folder
                else _from_gitsync_question_path(item["nonquizfilepath"], layout))
        questions.append(QuizQuestion(
            question=path, slot=_int(item["slot"], "A slot"), page=_int(item["page"], "A page"),
            maxmark=_float(item["maxmark"], "A mark"), requireprevious=_bool(item["requireprevious"]),
            in_quiz_folder=in_quiz_folder))
    settings, randomslots = {}, []
    if settings_text and settings_text.strip():
        try:
            stored = json.loads(settings_text)
        except json.JSONDecodeError as e:
            raise ValueError(f"The quiz's settings file isn't valid JSON: {e}")
        if not isinstance(stored, dict):
            raise ValueError("The quiz's settings file isn't a JSON object.")
        settings, randomslots = settings_from_input(stored)
    return Quiz(
        name=str(head["name"]), intro=str(head["intro"] or ""), introformat=_int(head["introformat"] or 0, "introformat"),
        questionsperpage=_int(head["questionsperpage"] or 0, "questionsperpage"),
        grade=_float(head["grade"], "The maximum grade"), navmethod=str(head["navmethod"]),
        sections=[QuizSection(firstslot=_int(s["firstslot"], "A section's first slot"), heading=str(s["heading"] or ""),
                              shufflequestions=_bool(s["shufflequestions"])) for s in content["sections"]],
        questions=questions, randomslots=randomslots,
        feedback=[FeedbackBand(feedbacktext=str(b.get("feedbacktext", "")), mingrade=_float(b.get("mingrade", 0), "A band's minimum"),
                               maxgrade=_float(b.get("maxgrade", 0), "A band's maximum"),
                               feedbacktextformat=_int(b.get("feedbacktextformat", 0) or 0, "feedbacktextformat"))
                  for b in content["feedback"]],
        settings=settings, stem=stem,
    )


def settings_from_input(given: dict) -> tuple:
    """
    (settings, random slots) from a settings dict in our file's shape (or a
    tool's). Unknown keys are refused, so a typo can't silently do nothing;
    a review row may name only the boxes that change.
    """
    unknown = sorted(set(given) - set(SETTINGS_KEYS))
    if unknown:
        raise QuizProblems([f"'{key}' is not a quiz setting here. The settings are: {', '.join(SETTINGS_KEYS)}."
                            for key in unknown])
    settings = {}
    for key in SETTINGS_DEFAULTS:
        if key in given:
            default = SETTINGS_DEFAULTS[key]
            value = given[key]
            if isinstance(default, bool):
                settings[key] = _bool(value)
            elif isinstance(default, int):
                settings[key] = _int(value, f"'{key}'") if key != "gradepass" else _float(value, "'gradepass'")
            else:
                settings[key] = str(value)
    for key in REVIEW_FIELDS:
        if key in given:
            row = given[key]
            if not isinstance(row, dict) or set(row) - set(REVIEW_TIMES):
                raise QuizProblems([f"'{key}' takes boxes named {', '.join(REVIEW_TIMES)}, each true or false."])
            base = _default_review()[key]
            settings[key] = {time: _bool(row.get(time, base[time])) for time in REVIEW_TIMES}
    randomslots = []
    for number, item in enumerate(given.get("randomslots") or [], 1):
        if not isinstance(item, dict) or set(item) - set(RANDOM_SLOT_KEYS) or "slot" not in item:
            raise QuizProblems([f"Random slot {number} needs a slot, and only {', '.join(RANDOM_SLOT_KEYS)}."])
        randomslots.append(RandomSlot(
            slot=_int(item["slot"], "A random slot's slot"), category=_norm_category(item.get("category", "")),
            randomcount=_int(item.get("randomcount", 1), "randomcount"), page=_int(item.get("page", 1), "A page"),
            maxmark=_float(item.get("maxmark", 1), "A mark"),
            includesubcategories=_bool(item.get("includesubcategories", False))))
    return settings, randomslots


# --- The check: a quiz in, problems out ------------------------------------------------------


def quiz_problems(quiz: Quiz, bank_questions, layout: str = "native", quiz_folder_questions=()) -> list:
    """
    Everything that keeps `quiz` from being a quiz Moodle can build, in plain
    words; empty when there's nothing. `bank_questions` is every question
    path on the bank's main (list_question_files); `quiz_folder_questions`
    the questions in the quiz's own folder (rare: a file gitsync exported).
    A block, as issue #27 shapes checks: a draft in, problems out.
    """
    problems = []
    bank_questions = set(bank_questions)
    if not quiz.name.strip():
        problems.append("The quiz has no name.")
    if quiz.navmethod not in NAVIGATION_METHODS:
        problems.append(f"Navigation must be 'free' or 'sequential', not '{quiz.navmethod}'.")
    if quiz.grade <= 0:
        problems.append("The maximum grade must be more than 0.")
    if quiz.questionsperpage < 0:
        problems.append("'questionsperpage' can't be negative.")

    # Slots: the fixed ones and each random pick's run, 1..N once each.
    taken = {}
    for q in quiz.questions:
        taken.setdefault(q.slot, []).append(f"'{q.question}'")
    for r in quiz.randomslots:
        if r.randomcount < 1:
            problems.append(f"The random pick at slot {r.slot} must pick at least 1 question.")
        for slot in range(r.slot, r.slot + max(r.randomcount, 1)):
            taken.setdefault(slot, []).append(f"a random question from '{r.category or 'the whole bank'}'")
    total = quiz.slot_count()
    if total == 0:
        problems.append("The quiz has no questions.")
    for slot, holders in sorted(taken.items()):
        if len(holders) > 1:
            problems.append(f"Slot {slot} is taken twice: {' and '.join(holders)}.")
        if slot < 1 or slot > total:
            problems.append(f"Slot {slot} is outside 1 to {total}: the slots must be numbered 1, 2, 3... with no gap.")
    missing = [slot for slot in range(1, total + 1) if slot not in taken]
    if missing:
        problems.append(f"No question in slot {', '.join(map(str, missing))}: the slots must be numbered with no gap.")

    # Pages follow the slots: page 1 first, then the same page or the next one.
    pages = [(s.slot, s.page) for s in quiz.slots_in_order()]
    previous = 0
    for slot, page in pages:
        if page < 1 or page < previous or page > previous + 1:
            problems.append(f"Slot {slot} is on page {page}: pages start at 1 and go up by one at most, in slot order.")
            break
        previous = page
    for s in quiz.slots_in_order():
        if s.maxmark < 0:
            problems.append(f"Slot {s.slot} has a negative mark.")
    for q in quiz.questions:
        if q.requireprevious and q.slot == 1:
            problems.append("The first slot can't require a previous question.")

    # Sections: the first starts at slot 1, then each later than the one before.
    if not quiz.sections:
        problems.append("The quiz needs at least one section (the first starts at slot 1).")
    else:
        if quiz.sections[0].firstslot != 1:
            problems.append("The first section must start at slot 1.")
        for before, after in zip(quiz.sections, quiz.sections[1:]):
            if after.firstslot <= before.firstslot:
                problems.append(f"Section '{after.heading}' must start after slot {before.firstslot}.")
        for s in quiz.sections:
            if total and s.firstslot > total:
                problems.append(f"Section '{s.heading}' starts at slot {s.firstslot}, past the last slot ({total}).")

    # Questions: each in the bank, each once.
    seen = set()
    for q in quiz.questions:
        known = set(quiz_folder_questions) if q.in_quiz_folder else bank_questions
        if q.question not in known:
            where = "the quiz's own folder" if q.in_quiz_folder else "the bank (on its main branch)"
            problems.append(f"'{q.question}' (slot {q.slot}) isn't in {where}.")
        if q.question in seen:
            problems.append(f"'{q.question}' is in the quiz twice; Moodle allows a question once per quiz.")
        seen.add(q.question)

    # Random picks: enough questions to pick from, besides the quiz's fixed ones.
    fixed = {q.question for q in quiz.questions if not q.in_quiz_folder}
    wanted = {}
    for r in quiz.randomslots:
        wanted[(r.category, r.includesubcategories)] = wanted.get((r.category, r.includesubcategories), 0) + r.randomcount
    for (category, subcategories), count in wanted.items():
        pool = {p for p in bank_questions if in_category(p, category, subcategories, layout)}
        label = f"Category '{category}'" if category else "The whole bank" if subcategories else "The bank's top, outside any category,"
        if not pool:
            problems.append(f"{label} has no question to pick from.")
        elif len(pool - fixed) < count:
            problems.append(f"{label} has {len(pool - fixed)} question(s) not already in the quiz, "
                            f"fewer than the {count} random one(s) asked for.")

    # Settings: values Moodle's form offers.
    s = quiz.settings
    if s["preferredbehaviour"] not in BEHAVIOURS:
        problems.append(f"'{s['preferredbehaviour']}' is not a question behaviour. One of: {', '.join(BEHAVIOURS)}.")
    if s["grademethod"] not in GRADE_METHODS:
        problems.append("'grademethod' is 1 (highest), 2 (average), 3 (first attempt) or 4 (last attempt).")
    if s["overduehandling"] not in OVERDUE_HANDLING:
        problems.append(f"'overduehandling' is one of {', '.join(OVERDUE_HANDLING)}.")
    for key in ("attempts", "timelimit", "graceperiod", "timeopen", "timeclose"):
        if s[key] < 0:
            problems.append(f"'{key}' can't be negative.")
    if s["timeopen"] and s["timeclose"] and s["timeclose"] <= s["timeopen"]:
        problems.append("The quiz closes before it opens.")
    if not 0 <= s["decimalpoints"] <= 5:
        problems.append("'decimalpoints' is 0 to 5.")
    if not -1 <= s["questiondecimalpoints"] <= 7:
        problems.append("'questiondecimalpoints' is -1 (same as overall) to 7.")
    if not 0 <= s["gradepass"] <= quiz.grade:
        problems.append("'gradepass' must be between 0 and the maximum grade.")
    for band in quiz.feedback:
        if band.mingrade >= band.maxgrade:
            problems.append(f"A feedback band runs from {band.mingrade} to {band.maxgrade}: its start must be below its end.")
    bands = sorted(quiz.feedback, key=lambda b: b.mingrade)
    for low, high in zip(bands, bands[1:]):
        if high.mingrade < low.maxgrade:
            problems.append(f"Feedback bands overlap between {high.mingrade} and {low.maxgrade}.")
    return problems


# --- Building a quiz from what a person (or an agent) asked for -----------------------------


def quiz_from_request(name: str, slots: list, sections: Optional[list] = None, settings: Optional[dict] = None,
                      intro: str = "", grade: Optional[float] = None, navmethod: str = "free",
                      questionsperpage: Optional[int] = None, feedback: Optional[list] = None,
                      stem: str = "", introformat=0) -> Quiz:
    """
    A Quiz from the slots in order: each {"question": path} or
    {"category": ..., "randomcount": n, "includesubcategories": bool}, with
    optional "page", "maxmark", "requireprevious". The code numbers the
    slots; a slot with no page goes on the page before it, or on a new one
    once that page holds `questionsperpage` slots (Moodle's "New page":
    1 = every question, 0 = all on one page). A random pick's slots share
    one page, as Moodle adds them. A question with "in_quiz_folder" is one
    of the quiz's own folder (gitsync's quizfilepath), as read_quiz shows it.
    """
    settings, given_random = settings_from_input(dict(settings or {}))
    if given_random:
        raise QuizProblems(["Give random picks as slots (with 'category' and 'randomcount'), not in settings."])
    per_page = 1 if questionsperpage is None else _int(questionsperpage, "questionsperpage")
    questions, randomslots, slot = [], [], 1
    page_now, on_page = 0, 0  # the page the last slot went on, and how many slots it holds
    for number, item in enumerate(slots or [], 1):
        if not isinstance(item, dict):
            raise QuizProblems([f"Slot {number} isn't an object."])
        allowed = {"question", "category", "randomcount", "includesubcategories", "page", "maxmark", "requireprevious",
                   "in_quiz_folder"}
        unknown = sorted(set(item) - allowed)
        if unknown:
            raise QuizProblems([f"Slot {number} has {', '.join(unknown)}; a slot takes {', '.join(sorted(allowed))}."])
        is_random = "randomcount" in item or ("category" in item and not item.get("question"))
        if is_random == bool(item.get("question")):
            raise QuizProblems([f"Slot {number} needs either a question or a category with randomcount."])
        count = _int(item.get("randomcount", 1), "randomcount") if is_random else 1
        page = item.get("page")
        if page not in (None, ""):
            page = _int(page, "A page")
        elif page_now == 0 or (per_page and on_page >= per_page):
            page = page_now + 1
        else:
            page = page_now
        on_page = on_page + max(count, 1) if page == page_now else max(count, 1)
        page_now = page
        maxmark = _float(item.get("maxmark", 1), "A mark")
        if is_random:
            randomslots.append(RandomSlot(slot=slot, category=_norm_category(item.get("category", "")), randomcount=count,
                                          page=page, maxmark=maxmark,
                                          includesubcategories=_bool(item.get("includesubcategories", False))))
            slot += max(count, 1)
        else:
            questions.append(QuizQuestion(question=str(item["question"]).replace("\\", "/").strip("/"), slot=slot,
                                          page=page, maxmark=maxmark, requireprevious=_bool(item.get("requireprevious")),
                                          in_quiz_folder=_bool(item.get("in_quiz_folder", False))))
            slot += 1
    quiz_sections = [QuizSection(firstslot=_int(s.get("firstslot", 1), "A section's first slot"),
                                 heading=str(s.get("heading", "") or ""),
                                 shufflequestions=_bool(s.get("shufflequestions", False)))
                     for s in (sections or [])] or [QuizSection()]
    bands = [FeedbackBand(feedbacktext=str(b.get("feedbacktext", "")), mingrade=_float(b.get("mingrade", 0), "A band's minimum"),
                          maxgrade=_float(b.get("maxgrade", 0), "A band's maximum"),
                          feedbacktextformat=_int(b.get("feedbacktextformat", 0) or 0, "feedbacktextformat"))
             for b in (feedback or [])]
    return Quiz(name=name.strip(), intro=intro or "", introformat=_int(introformat or 0, "introformat"),
                questions=questions, randomslots=randomslots,
                sections=quiz_sections, feedback=bands, questionsperpage=per_page,
                grade=_float(grade, "The maximum grade") if grade not in (None, "") else 10.0,
                navmethod=navmethod or "free", settings=settings, stem=stem)


def quiz_as_request(quiz: Quiz) -> dict:
    """The inverse of quiz_from_request: what read_quiz shows an agent, so a change is the same shape back."""
    slots = []
    for s in quiz.slots_in_order():
        if isinstance(s, QuizQuestion):
            slot = {"question": s.question, "page": s.page, "maxmark": s.maxmark}
            if s.requireprevious:
                slot["requireprevious"] = True
            if s.in_quiz_folder:
                slot["in_quiz_folder"] = True
        else:
            slot = {"category": s.category, "randomcount": s.randomcount, "page": s.page, "maxmark": s.maxmark}
            if s.includesubcategories:
                slot["includesubcategories"] = True
        slots.append(slot)
    changed = {k: v for k, v in settings_file(quiz).items()
               if k != "randomslots" and v != {**SETTINGS_DEFAULTS, **_default_review()}.get(k)}
    # The text formats only when they aren't Moodle's 0, so a plain quiz reads as before (C3, 2026-10-22).
    bands = []
    for b in quiz.feedback:
        band = {"feedbacktext": b.feedbacktext, "mingrade": b.mingrade, "maxgrade": b.maxgrade}
        if b.feedbacktextformat:
            band["feedbacktextformat"] = b.feedbacktextformat
        bands.append(band)
    request = {
        "name": quiz.name, "intro": quiz.intro, "grade": quiz.grade, "navmethod": quiz.navmethod,
        "questionsperpage": quiz.questionsperpage, "slots": slots,
        "sections": [{"firstslot": s.firstslot, "heading": s.heading, "shufflequestions": s.shufflequestions}
                     for s in quiz.sections],
        "feedback": bands,
        "settings": changed,
    }
    if quiz.introformat:
        request["introformat"] = quiz.introformat
    return request


# --- Reading and writing them in a bank ------------------------------------------------------


@dataclass
class QuizListing:
    """One quiz as a list shows it: on main, in an open draft (`draft`: {"number", "url", "branch"}), or both."""
    stem: str
    name: str
    on_main: bool
    draft: Optional[dict] = None


def _quiz_stems_on_ref(ref: str, root: str, layout: str) -> list:
    """The stems of every quizzes/<stem>/<stem>_quiz.json on `ref`."""
    folder = quizzes_folder(layout)
    try:
        listing = question_bank._run(["git", "ls-tree", "-r", "--name-only", ref, "--", folder], cwd=root)
    except RuntimeError:
        return []
    stems = []
    for path in listing.splitlines():
        parts = path.split("/")
        if len(parts) == 3 and parts[0] == folder and parts[2] == parts[1] + QUIZ_FILE_SUFFIX:
            stems.append(parts[1])
    return sorted(stems)


def open_quiz_drafts(bank_root: Optional[str] = None) -> dict:
    """{stem's branch: {"number", "url", "branch"}} for every open pull request on a quiz-edit/ branch."""
    root = question_bank._resolve_bank_root(bank_root)
    listed = json.loads(question_bank._run(
        ["gh", "pr", "list", "--state", "open", "--limit", "1000", "--json", "number,url,headRefName"], cwd=root) or "[]")
    return {pr["headRefName"]: {"number": pr["number"], "url": pr["url"], "branch": pr["headRefName"]}
            for pr in listed if str(pr.get("headRefName", "")).startswith(DRAFT_BRANCH_PREFIX)}


def _read_on_ref(ref: str, path: str, root: str) -> Optional[str]:
    try:
        return question_bank._read_blob_at_rev(ref, path, root)
    except RuntimeError:
        return None


def read_quiz_at(stem: str, ref: str, bank_root: Optional[str] = None, layout: str = "native") -> Quiz:
    """The quiz as it is on `ref` (origin/main, or origin/<draft branch>). ValueError when it isn't there."""
    root = question_bank._resolve_bank_root(bank_root)
    text = _read_on_ref(ref, quiz_file_path(stem, layout), root)
    if text is None:
        raise QuizNotFound(f"There's no quiz '{stem}' on {ref.replace('origin/', '')}.")
    return quiz_from_files(text, _read_on_ref(ref, settings_file_path(stem, layout), root), stem, layout)


def list_quizzes(bank_root: Optional[str] = None, layout: str = "native", fetch: bool = True) -> list:
    """Every quiz in the bank's main and in its open quiz drafts, by name. [QuizListing]"""
    root = question_bank._resolve_bank_root(bank_root)
    if fetch:
        question_bank._run(["git", "fetch", "origin"], cwd=root)
    drafts = open_quiz_drafts(root)
    listings = {}
    for stem in _quiz_stems_on_ref("origin/main", root, layout):
        try:
            name = read_quiz_at(stem, "origin/main", root, layout).name
        except ValueError:
            name = stem
        draft = drafts.get(draft_branch(stem))
        if draft and stem not in _quiz_stems_on_ref(f"origin/{draft['branch']}", root, layout):
            draft = None
        listings[stem] = QuizListing(stem=stem, name=name, on_main=True, draft=draft)
    for branch, draft in drafts.items():
        for stem in _quiz_stems_on_ref(f"origin/{branch}", root, layout):
            if draft_branch(stem) != branch:
                continue
            listing = listings.get(stem)
            if listing is None:
                try:
                    name = read_quiz_at(stem, f"origin/{branch}", root, layout).name
                except ValueError:
                    name = stem
                listings[stem] = QuizListing(stem=stem, name=name, on_main=False, draft=draft)
            else:
                listing.draft = draft
    return sorted(listings.values(), key=lambda q: q.name.lower())


def resolve_quiz_stem(given: str, bank_root: Optional[str] = None, layout: str = "native", fetch: bool = True) -> str:
    """
    The stem of the quiz the agent means, however it named it: the stem
    itself, a file name ("<stem>.xml", "<stem>_quiz.json"), a path under
    quizzes/, or the quiz's name ("Differentiation check"). On 2026-10-30 the
    Concierge passed "differentiation-check.xml" to export_quiz, was told the
    quiz didn't exist, and reported a bug that wasn't there. Whatever matches
    no quiz in the bank comes back cleaned, for the caller's own "not found".
    """
    cleaned = given.strip().replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    known = list_quizzes(bank_root=bank_root, layout=layout, fetch=fetch)
    stems = {q.stem for q in known}
    by_name = [q.stem for q in known if q.name.strip().casefold() == given.strip().casefold()]
    if len(by_name) == 1:
        return by_name[0]
    for suffix in (SETTINGS_FILE_SUFFIX, QUIZ_FILE_SUFFIX):
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)]
            break
    # A stem never holds a "." (quiz_stem makes it "-"), so anything from a dot on is an extension
    # the agent guessed: ".xml" in the first live test of 2026-10-30, ".md" in the second.
    cleaned = cleaned.split(".", 1)[0]
    if cleaned in stems:
        return cleaned
    if quiz_stem(cleaned) in stems:
        return quiz_stem(cleaned)
    return cleaned


def read_quiz(stem: str, bank_root: Optional[str] = None, layout: str = "native", fetch: bool = True) -> tuple:
    """
    (quiz, draft): the quiz as its open draft has it when there is one (the
    newest version, which a change builds on), else as on main. `draft` is
    {"number", "url", "branch"} or None. ValueError when there's no such quiz.
    """
    root = question_bank._resolve_bank_root(bank_root)
    if fetch:
        question_bank._run(["git", "fetch", "origin"], cwd=root)
    draft = open_quiz_drafts(root).get(draft_branch(stem))
    if draft and stem not in _quiz_stems_on_ref(f"origin/{draft['branch']}", root, layout):
        draft = None  # a branch of that name holding another quiz is not this quiz's draft
    if draft:
        try:
            return read_quiz_at(stem, f"origin/{draft['branch']}", root, layout), draft
        except QuizNotFound:
            pass
    return read_quiz_at(stem, "origin/main", root, layout), None


def _quiz_folder_questions(stem: str, ref: str, root: str, layout: str) -> list:
    """Questions in the quiz's own folder (gitsync's quizfilepath), as paths under quizzes/<stem>/."""
    folder = quiz_folder(stem, layout)
    try:
        listing = question_bank._run(["git", "ls-tree", "-r", "--name-only", ref, "--", folder], cwd=root)
    except RuntimeError:
        return []
    return [p[len(folder) + 1:] for p in listing.splitlines() if p.endswith(".xml")]


def check_quiz(quiz: Quiz, bank_root: Optional[str] = None, layout: str = "native", ref: str = "origin/main") -> list:
    """quiz_problems against the bank as it is on its main (fetched first by the caller)."""
    root = question_bank._resolve_bank_root(bank_root)
    bank_questions = question_bank.list_question_files(bank_root=root, layout=layout, fetch=False)
    return quiz_problems(quiz, bank_questions, layout, _quiz_folder_questions(quiz.stem, ref, root, layout))


def save_quiz_draft(quiz: Quiz, bank_root: Optional[str] = None, layout: str = "native",
                    is_new: bool = True, message: str = "") -> dict:
    """
    Save the quiz's two files on its draft branch and open its pull request
    (or add a commit to the one already open). Only when the person asked
    for this quiz (CLAUDE.md's standing rule). Returns {"number", "url",
    "branch", "changed"}.

    `is_new`: a new quiz is refused when one with the same file name already
    exists (on main or in a draft), so a change is never made by accident;
    a change is refused when there's no such quiz. QuizProblems when the quiz
    isn't one Moodle can build; RuntimeError when git or gh fails.
    """
    root = question_bank._resolve_bank_root(bank_root)
    question_bank._run(["git", "fetch", "origin"], cwd=root)
    drafts = open_quiz_drafts(root)
    branch = draft_branch(quiz.stem)
    draft = drafts.get(branch)
    if draft and quiz.stem not in _quiz_stems_on_ref(f"origin/{branch}", root, layout):
        raise QuizProblems([f"The draft branch {branch} holds another quiz, not '{quiz.stem}'. "
                            f"Merge or close its review request first."])
    exists = quiz.stem in _quiz_stems_on_ref("origin/main", root, layout) or bool(draft)
    if is_new and exists:
        raise QuizProblems([f"A quiz with the file name '{quiz.stem}' already exists. Read it, then change it, "
                            f"or give the new quiz another name."])
    if not is_new and not exists:
        raise QuizProblems([f"There's no quiz '{quiz.stem}' to change."])
    problems = check_quiz(quiz, root, layout, ref=f"origin/{branch}" if draft else "origin/main")
    if problems:
        raise QuizProblems(problems)

    scratch = question_bank._scratch_clone(root)
    changed = False
    try:
        question_bank._commit_as_the_person(scratch)
        if draft:
            question_bank._run(["git", "fetch", "origin", branch], cwd=scratch)
            question_bank._run(["git", "checkout", "-B", branch, f"origin/{branch}"], cwd=scratch)
        else:
            question_bank._run(["git", "checkout", "-B", branch, "origin/main"], cwd=scratch)
        for path, content in ((quiz_file_path(quiz.stem, layout), gitsync_file(quiz, layout)),
                              (settings_file_path(quiz.stem, layout), settings_file(quiz))):
            full = question_bank._safe_repo_filesystem_path(path, scratch)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8", newline="\n") as f:
                f.write(_as_json_text(content))
            question_bank._run(["git", "add", "--", path], cwd=scratch)
        if question_bank._run(["git", "status", "--porcelain"], cwd=scratch):
            changed = True
            question_bank._run(["git", "commit", "-m", message or f"{'Add' if is_new else 'Change'} the quiz '{quiz.name}'"],
                               cwd=scratch)
            # A new draft starts from main: --force replaces what a closed earlier draft of the same
            # quiz left on its branch (its pull request is closed, so nobody is working on it).
            question_bank._run(["git", "push", *([] if draft else ["--force"]), "origin", branch], cwd=scratch)
    finally:
        question_bank._cleanup_scratch_clone(scratch)
    if not draft:
        if not changed:
            raise QuizProblems(["Nothing changed: the quiz is already exactly this on the bank's main."])
        question_bank._run(["gh", "pr", "create", "--base", "main", "--head", branch,
                            "--title", f"Quiz: {quiz.name}",
                            "--body", (f"The quiz '{quiz.name}', proposed from the {APP_NAME} app: "
                                       f"`{quiz_file_path(quiz.stem, layout)}` (qbank_gitsync's quiz file) and "
                                       f"`{settings_file_path(quiz.stem, layout)}` (its Moodle settings). "
                                       f"It is in the bank once this is merged.")], cwd=root)
        draft = open_quiz_drafts(root).get(branch) or {"number": None, "url": "", "branch": branch}
    question_bank._run(["git", "fetch", "origin"], cwd=root)
    return {**draft, "changed": changed}


# --- Export: one import-safe XML and a checklist ---------------------------------------------

_QUESTION_BLOCK = re.compile(r"<question\b[^>]*>.*?</question>", re.DOTALL)
_CATEGORY_BLOCK = re.compile(r"""^<question\s+type\s*=\s*["']category["']""")


def _moodle_category(quiz: Quiz, category: str) -> str:
    """Where the export puts a question in Moodle: a category named after the quiz, then the bank's own folders."""
    top = quiz.name.replace("/", "-").strip() or quiz.stem
    parts = [part.replace("/", "-") for part in category.split("/") if part]
    return "$course$/top/" + "/".join([top, *parts])


def _category_block(path: str) -> str:
    """A category question for `path`, escaped: a quiz named "Algebra & Geometry" broke the file (C1, 2026-10-22)."""
    return (f"  <question type=\"category\">\n    <category>\n      <text>{xml_escape(path)}</text>\n"
            f"    </category>\n  </question>")


@dataclass
class QuizExport:
    """The two hand-over files: names and contents. `question_names` maps each exported path to its Moodle name."""
    xml_filename: str
    xml: str
    checklist_filename: str
    checklist: str
    question_names: dict


def build_quiz_export(quiz: Quiz, question_xml: dict, layout: str = "native") -> QuizExport:
    """
    The export from the quiz and `question_xml` ({path: XML} for every
    question on main, plus the quiz folder's own as "quiz:<path>"). Each
    question goes into the Moodle category for its bank category, under one
    named after the quiz, so each random pick has its own category to draw
    from. Made import-safe (agents/moodle_import_defaults.py): the bank's
    rule, never compact.
    """
    from agents.preview_service import question_title  # light, but keeps this module's imports to the bank

    bank_questions = [p for p in question_xml if not p.startswith("quiz:")]
    wanted = []  # (path, key in question_xml)
    for q in sorted(quiz.questions, key=lambda q: q.slot):
        wanted.append((q.question, ("quiz:" if q.in_quiz_folder else "") + q.question))
    for r in quiz.randomslots:
        for path in sorted(bank_questions):
            if in_category(path, r.category, r.includesubcategories, layout):
                wanted.append((path, path))
    by_category, names, done = {}, {}, set()
    for path, key in wanted:
        if key in done:
            continue
        done.add(key)
        xml = question_xml.get(key)
        if xml is None:
            raise QuizProblems([f"'{path}' isn't in the bank, so it can't be exported."])
        blocks = [b for b in _QUESTION_BLOCK.findall(xml) if not _CATEGORY_BLOCK.match(b)]
        if not blocks:
            raise QuizProblems([f"'{path}' has no question in it yet, so it can't be exported."])
        category = "" if key.startswith("quiz:") else bank_category(path, layout)
        by_category.setdefault(category, []).extend(blocks)
        # The first real question's name: a file's own category line, if any, has none.
        names[path] = question_title(blocks[0]) or os.path.splitext(os.path.basename(path))[0]
    parts = ['<?xml version="1.0" encoding="UTF-8"?>', "<quiz>"]
    for category in sorted(by_category):
        parts.append(_category_block(_moodle_category(quiz, category)))
        parts.extend("  " + block for block in by_category[category])
    parts.append("</quiz>")
    from agents.bank_settings import with_a_version
    xml = with_a_version(make_import_safe("\n".join(parts) + "\n"))
    # Plain characters only: the name travels in a download's header, which takes no others.
    plain = re.sub(r"[^A-Za-z0-9_.-]+", "-", quiz.stem).strip("-.") or "quiz"
    xml_filename = f"{plain}_questions.xml"
    return QuizExport(xml_filename=xml_filename, xml=xml, checklist_filename=f"{plain}_moodle_steps.txt",
                      checklist=quiz_checklist(quiz, xml_filename, names, layout), question_names=names)


def _seconds_text(seconds: int) -> str:
    if seconds % 3600 == 0:
        return f"{seconds // 3600} hour(s)"
    if seconds % 60 == 0:
        return f"{seconds // 60} minute(s)"
    return f"{seconds} second(s)"


def _time_text(stamp: int) -> str:
    from datetime import datetime, timezone
    return datetime.fromtimestamp(stamp, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _yes(value) -> str:
    return "Yes" if value else "No"


def quiz_checklist(quiz: Quiz, xml_filename: str, names: dict, layout: str = "native") -> str:
    """
    The steps to build the quiz in Moodle by hand, in the order Moodle's
    pages ask for them: import the questions, make the quiz, its settings
    form section by section, then the Questions page slot by slot (random
    picks as steps too), the section headings, and a check. Moodle's own
    labels throughout. Notes at the end for the STACK-specific traps the
    research found (docs/webapp/research_quizzes.md, section 2).
    """
    s = quiz.settings
    lines = [f"Building the quiz \"{quiz.name}\" in Moodle", "=" * 40, "",
             "Nothing here was sent to Moodle: these are the steps to do it yourself.", ""]
    step = [0]

    def heading(text):
        step[0] += 1
        lines.extend(["", f"{step[0]}. {text}"])

    def item(text):
        lines.append(f"   - {text}")

    heading("Import the questions")
    item("In your course: More > Question bank > Import.")
    item(f"File format: Moodle XML format. Upload {xml_filename}. Keep \"Get category from file\" ticked.")
    item(f"The questions arrive in a category named \"{_moodle_category(quiz, '').split('/top/', 1)[1]}\"" +
         (" and its subcategories." if quiz.randomslots or any(bank_category(q.question, layout) for q in quiz.questions) else "."))
    item("Each import makes new copies of the questions: import this file once per course.")

    heading("Make the quiz")
    item("Turn editing on, then Add an activity or resource > Quiz.")
    item(f"Name: {quiz.name}")
    if quiz.intro.strip():
        item(f"Description: {quiz.intro.strip()}")

    heading("Set the quiz's settings (the same form, section by section)")
    lines.append("   Timing:")
    item(f"Open the quiz: {_time_text(s['timeopen']) if s['timeopen'] else 'leave unticked'}")
    item(f"Close the quiz: {_time_text(s['timeclose']) if s['timeclose'] else 'leave unticked'}")
    item(f"Time limit: {_seconds_text(s['timelimit']) if s['timelimit'] else 'leave unticked'}")
    if s["timelimit"] or s["timeclose"]:
        item(f"When time expires: {OVERDUE_HANDLING.get(s['overduehandling'], s['overduehandling'])}")
        if s["overduehandling"] == "graceperiod":
            item(f"Submission grace period: {_seconds_text(s['graceperiod'])}")
    lines.append("   Grade:")
    item(f"Grade to pass: {s['gradepass'] if s['gradepass'] else 'leave empty'}")
    item(f"Attempts allowed: {s['attempts'] if s['attempts'] else 'Unlimited'}")
    item(f"Grading method: {GRADE_METHODS.get(s['grademethod'], s['grademethod'])}")
    lines.append("   Layout:")
    item("New page: " + ("Never, all questions on one page" if quiz.questionsperpage == 0 else
                         "Every question" if quiz.questionsperpage == 1 else f"Every {quiz.questionsperpage} questions"))
    item(f"Navigation method (under Show more...): {'Free' if quiz.navmethod == 'free' else 'Sequential'}")
    lines.append("   Question behaviour:")
    item(f"Shuffle within questions: {_yes(s['shuffleanswers'])}")
    item(f"How questions behave: {BEHAVIOURS.get(s['preferredbehaviour'], s['preferredbehaviour'])}")
    item(f"Allow redo within an attempt (under Show more...): {_yes(s['canredoquestions'])}")
    item(f"Each attempt builds on the last (under Show more...): {_yes(s['attemptonlast'])}")
    lines.append("   Review options (tick exactly these boxes):")
    for time, label in REVIEW_TIMES.items():
        ticked = [REVIEW_FIELDS[key] for key in REVIEW_FIELDS if s[key].get(time)]
        item(f"{label}: {', '.join(ticked) if ticked else 'none'}")
    lines.append("   Appearance:")
    item(f"Decimal places in grades: {s['decimalpoints']}")
    item("Decimal places in marks for questions: " +
         ("Same as for overall grades" if s["questiondecimalpoints"] == -1 else str(s["questiondecimalpoints"])))
    if quiz.feedback:
        lines.append("   Overall feedback (Grade boundary, then Feedback, highest first):")
        for band in sorted(quiz.feedback, key=lambda b: -b.maxgrade):
            item(f"From {band.mingrade:g} up to (not including) {band.maxgrade:g}: {band.feedbacktext}")
    lines.append("   Then: Save and display.")

    heading("Add the questions, in this order (Questions page)")
    item(f"Maximum grade: {quiz.grade:g}. Save.")
    for s_ in quiz.slots_in_order():
        if isinstance(s_, QuizQuestion):
            category = _moodle_category(quiz, "" if s_.in_quiz_folder else bank_category(s_.question, layout)).split("/top/", 1)[1]
            item(f"Slot {s_.slot} (page {s_.page}): Add > from question bank > category \"{category}\" > "
                 f"\"{names.get(s_.question, s_.question)}\". Mark: {s_.maxmark:g}.")
        else:
            category = _moodle_category(quiz, s_.category).split("/top/", 1)[1]
            last = s_.slot + s_.randomcount - 1
            where = f"Slot {s_.slot}" if last == s_.slot else f"Slots {s_.slot} to {last}"
            item(f"{where} (page {s_.page}): Add > a random question > category \"{category}\", "
                 f"include subcategories: {_yes(s_.includesubcategories)}, number of random questions: "
                 f"{s_.randomcount}. Mark: {s_.maxmark:g} each.")
    item("Pages: make the page breaks match the pages above (the page-break icon between two slots adds or "
         "removes one).")
    required = [q.slot for q in quiz.questions if q.requireprevious]
    if required:
        item("Require the previous question first: click the padlock between slot "
             + ", ".join(f"{n - 1} and {n}" for n in required) + ".")
    for section in quiz.sections:
        if section.firstslot == 1:
            if section.heading or section.shufflequestions:
                item(f"First section: heading \"{section.heading}\" (pencil icon at the top); "
                     f"Shuffle: {_yes(section.shufflequestions)}.")
        else:
            item(f"Add a section heading before slot {section.firstslot}: \"{section.heading}\"; "
                 f"Shuffle: {_yes(section.shufflequestions)}.")

    heading("Check it")
    item("Preview the quiz and make one attempt, as a student would.")
    item("Then check the quiz's visibility on the course page before students need it.")

    notes = []
    if s["preferredbehaviour"] in ("adaptive", "adaptivenopenalty", "interactive") and not s["reviewcorrectness"].get("during"):
        notes.append("This behaviour gives feedback during the attempt, but 'Whether correct' during the attempt is "
                     "not ticked: Moodle's documentation says adaptive mode needs it.")
    if required and (s["preferredbehaviour"] not in ("interactive", "immediatefeedback", "immediatecbm")
                     or quiz.navmethod != "free"):
        notes.append("'Require previous' works only with Interactive with multiple tries or Immediate feedback, "
                     "and Free navigation.")
    if s["attemptonlast"]:
        notes.append("Each attempt builds on the last keeps a student on the same random variant in every attempt.")
    if quiz.randomslots:
        notes.append(RANDOM_PICKS_NEVER_REPEAT)
    if s["preferredbehaviour"] in ("adaptive", "interactive"):
        notes.append("Extra tries cost each question's penalty; this bank's questions are made with penalty 0 "
                     "unless their author set one.")
    if layout == "gitsync":
        notes.append("With gitsync's importquiztomoodle instead of these steps: it makes the quiz with deferred "
                     "feedback and its own review options, visible to students at once, so set the settings above by "
                     "hand straight after.")
        if quiz.randomslots:
            notes.append("gitsync's import adds only the fixed questions: with random picks, build this quiz by "
                         "these steps rather than with importquiztomoodle.")
    if notes:
        lines.extend(["", "Notes"])
        lines.extend(f"   - {note}" for note in notes)
    return "\n".join(lines).rstrip() + "\n"


def export_quiz(quiz: Quiz, bank_root: Optional[str] = None, layout: str = "native", ref: str = "origin/main") -> QuizExport:
    """The quiz's export from the bank's main (call after a fetch). QuizProblems when it can't be built."""
    root = question_bank._resolve_bank_root(bank_root)
    problems = check_quiz(quiz, root, layout, ref=ref)
    if problems:
        raise QuizProblems(problems)
    question_xml = dict(question_bank.read_all_question_files(bank_root=root, layout=layout))
    folder = quiz_folder(quiz.stem, layout)
    for q in quiz.questions:
        if q.in_quiz_folder:
            text = _read_on_ref(ref, f"{folder}/{q.question}", root)
            if text is not None:
                question_xml["quiz:" + q.question] = text
    return build_quiz_export(quiz, question_xml, layout)


def write_quiz_export(export: QuizExport, export_dir: Optional[str] = None) -> tuple:
    """Write both files where the Moodle exports go (agents/moodle_export.py's EXPORT_DIR). Returns their paths."""
    from agents import moodle_export
    folder = export_dir or moodle_export.EXPORT_DIR
    os.makedirs(folder, exist_ok=True)
    paths = []
    for name, content in ((export.xml_filename, export.xml), (export.checklist_filename, export.checklist)):
        path = os.path.join(folder, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        paths.append(path)
    return tuple(paths)


def settings_rows(quiz: Quiz) -> list:
    """[(Moodle's label, the value in words)] for the settings a page shows, in the order of Moodle's form."""
    s = quiz.settings
    rows = [
        ("Maximum grade", f"{quiz.grade:g}"),
        ("How questions behave", BEHAVIOURS.get(s["preferredbehaviour"], s["preferredbehaviour"])),
        ("Attempts allowed", str(s["attempts"]) if s["attempts"] else "Unlimited"),
        ("Grading method", GRADE_METHODS.get(s["grademethod"], str(s["grademethod"]))),
        ("Grade to pass", f"{s['gradepass']:g}" if s["gradepass"] else "Not set"),
        ("Time limit", _seconds_text(s["timelimit"]) if s["timelimit"] else "None"),
        ("Open the quiz", _time_text(s["timeopen"]) if s["timeopen"] else "Not set"),
        ("Close the quiz", _time_text(s["timeclose"]) if s["timeclose"] else "Not set"),
        ("New page", "Never" if quiz.questionsperpage == 0 else
         "Every question" if quiz.questionsperpage == 1 else f"Every {quiz.questionsperpage} questions"),
        ("Navigation method", "Free" if quiz.navmethod == "free" else "Sequential"),
        ("Shuffle within questions", _yes(s["shuffleanswers"])),
        ("Allow redo within an attempt", _yes(s["canredoquestions"])),
        ("Each attempt builds on the last", _yes(s["attemptonlast"])),
    ]
    for key, label in REVIEW_FIELDS.items():
        ticked = [REVIEW_TIMES[time].split(",")[0] for time in REVIEW_TIMES if s[key].get(time)]
        rows.append((f"Review: {label}", "; ".join(ticked) if ticked else "Never"))
    return rows


def describe_quiz(quiz: Quiz, draft: Optional[dict] = None, names: Optional[dict] = None) -> str:
    """The quiz in a few readable lines, for an agent or a person."""
    names = names or {}
    lines = [f"Quiz \"{quiz.name}\" (file name '{quiz.stem}')"
             + (f", draft #{draft['number']} {draft['url']}" if draft else ", in the bank"),
             f"{quiz.slot_count()} slot(s), maximum grade {quiz.grade:g}, "
             f"{BEHAVIOURS.get(quiz.settings['preferredbehaviour'], quiz.settings['preferredbehaviour'])}."]
    for s in quiz.slots_in_order():
        if isinstance(s, QuizQuestion):
            label = names.get(s.question, "")
            lines.append(f"- slot {s.slot}, page {s.page}: {s.question}{f' ({label})' if label else ''}, mark {s.maxmark:g}")
        else:
            lines.append(f"- slot {s.slot}, page {s.page}: {s.randomcount} random from '{s.category or '(whole bank)'}'"
                         f"{' and subcategories' if s.includesubcategories else ''}, mark {s.maxmark:g} each")
    if quiz.randomslots:
        lines.append(RANDOM_PICKS_NEVER_REPEAT)
    return "\n".join(lines)
