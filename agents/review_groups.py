"""
The review groups of an analysis run: the set's questions in groups and subgroups, each in the order a student meets
them (Michele, 2026-12-01: questions are reviewed as parts of a whole, a bank's units, the quizzes that use them, a
course outline). The Analysis pipeline starts here; the later steps (each group's sequence read as a whole, the gaps
of the whole and of each group, the fixes) take these groups.

THREE SOURCES, CHEAPEST FIRST:
1. `proposed_groups`: code's own proposal, no model. A group per top folder, a subgroup per folder below it, and a
   group per quiz of the app that uses the run's questions (`bank_quizzes`), in the quiz's order.
2. The bank organizer (definitions/agents/bank_organizer/): one subagent reads `organizer_brief`'s two files (the
   set, code's proposal, the quizzes, the course outline when the teacher gave one) and writes its groups in the
   format below; `organizer_apply` reads and keeps them.
3. The person: `groups_text` shows the groups in the same format, the person edits the text, and
   `set_groups_from_text` reads it back.

THE FORMAT (the organizer writes it, the person edits it, `groups_text` writes it, `read_groups` reads it):

    GROUP | G1 | sequence | Linear systems | Solve and classify small linear systems
    - Unit 3/Systems/q1
    - Unit 3/Systems/q2
    GROUP | G1.1 | sequence | Gaussian elimination | Row-reduce a 3x3 system by hand
    - Unit 3/Systems/q2
    NOTE | one sentence for the teacher (optional)

The id's dots name the parent: G1.1 is a subgroup of G1, G1.1.2 of G1.1. A question may sit in several groups (a
quiz and a unit). The groups are kept in the run's groups.json.
"""

import json
import os
import re
from dataclasses import asdict, dataclass, field
from typing import Optional

from agents import bank_analysis

ORGANIZER_AGENT = "bank_organizer"
NOT_GROUPED = "Not grouped"
GROUPS_FILE = "groups.json"
_ID = re.compile(r"^G\d+(\.\d+)*$")


@dataclass
class Group:
    id: str            # "G1", a subgroup "G1.2", a sub-subgroup "G1.2.1": the dots say the parent
    title: str
    goal: str          # one line: what a student should be able to do after this group
    paths: list = field(default_factory=list)   # the run's question paths, in the order a student meets them
    source: str = ""   # where it came from: "folder", "quiz", "outline", "organizer", "person"
    # "sequence": an order a student meets, reviewed as one (difficulty, what comes first); "set": no order (the
    # questions left over, a pool), reviewed as a whole (Michele, 2026-12-01: "not all groups of questions should be
    # sequences"). The organizer decides.
    kind: str = "sequence"

    @property
    def parent(self) -> str:
        """The id of the group this one sits in: "G1" for "G1.2", "" for a top group."""
        return self.id.rsplit(".", 1)[0] if "." in self.id else ""


GROUP_KINDS = ("sequence", "set")


def _natural(text: str) -> list:
    """A sort key that puts "Unit 2" before "Unit 10" and "q2" before "q10" (plain text order would not)."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part.lower()) for part in re.split(r"(\d+)", text)]


def _path_order(path: str) -> list:
    """A path's sort key, folder by folder: "Unit 2/q1" before "Unit 2 - Review/q1" and "Unit 10/q1"."""
    return [_natural(part) for part in path.split("/")]


def _one_line(text: str, bar: bool = False) -> str:
    """
    A title or goal as the format can hold it: one line, and no "|" in a title (it separates the cells). A goal is
    the last cell, so a "|" in it is read back as it is (`bar=True` keeps it).
    """
    text = str(text or "") if bar else str(text or "").replace("|", "/")
    return re.sub(r"\s+", " ", text).strip()


def _count(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


# --- code's own proposal --------------------------------------------------------------------------------------

def proposed_groups(info: dict, quizzes: Optional[list] = None) -> list:
    """
    Code's own first proposal, no model: one group per quiz given (`quizzes`: [(quiz title, [run paths in quiz
    order])]) holding the run's questions it uses, in the quiz's order; one group per top folder with a subgroup per
    folder below it (path order, numbers counted as numbers); the questions left in no group in a last group
    "Not grouped". A group holds its subgroups' questions too, so it reads as one sequence.
    """
    paths = sorted((q["path"] for q in info.get("questions", [])), key=_path_order)
    known = set(paths)
    groups = []

    # The quizzes first: a quiz is the teacher's own order, the folders only the bank's filing.
    for title, quiz_paths in quizzes or []:
        used = list(dict.fromkeys(p for p in quiz_paths if p in known))
        if used:
            groups.append(Group(id=f"G{len(groups) + 1}", title=_one_line(f"Quiz: {title}"), goal="", kind="sequence",
                                paths=used, source="quiz"))

    def add_folder(folder: str, members: list, group_id: str) -> None:
        """A group for `folder` (its questions in path order), then a subgroup for each folder inside it."""
        groups.append(Group(id=group_id, title=_one_line(folder.rsplit("/", 1)[-1]), goal="", paths=members, kind="set",
                            source="folder"))
        add_subfolders(folder, members, group_id)

    def add_subfolders(folder: str, members: list, group_id: str) -> None:
        inside = {}
        depth = folder.count("/") + 1
        for p in members:
            parts = p.split("/")
            if len(parts) > depth + 1:          # in a folder below this one (the last part is the question)
                inside.setdefault("/".join(parts[:depth + 1]), []).append(p)
        if len(inside) == 1 and next(iter(inside.values())) == members:
            # One folder holding all of it: a subgroup would only repeat the group, so look one level further down.
            add_subfolders(next(iter(inside)), members, group_id)
            return
        for number, (sub, sub_members) in enumerate(inside.items(), 1):
            add_folder(sub, sub_members, f"{group_id}.{number}")

    top_folders = {}
    for p in paths:
        if "/" in p:
            top_folders.setdefault(p.split("/", 1)[0], []).append(p)
    for folder, members in top_folders.items():
        add_folder(folder, members, f"G{len(_top(groups)) + 1}")

    grouped = {p for g in groups for p in g.paths}
    left = [p for p in paths if p not in grouped]
    if left:
        groups.append(Group(id=f"G{len(_top(groups)) + 1}", title=NOT_GROUPED, goal="", paths=left, source="folder", kind="set"))
    return groups


def _top(groups: list) -> list:
    return [g for g in groups if not g.parent]


def _run_path(question: str, layout: str) -> str:
    """
    A quiz's question (its file under the bank's root folder, "Unit 3/q1/q1.xml") as the run names it ("Unit 3/q1"):
    the same rule as bank_analysis.bank_snapshot, which made the run's paths.
    """
    path = question.replace("\\", "/").strip("/")
    path = path[:-4] if path.endswith(".xml") else path
    parts = path.split("/")
    if layout == "native" and len(parts) > 1 and parts[-1] == parts[-2]:
        path = "/".join(parts[:-1])
    return path


def bank_quizzes(info: dict) -> list:
    """
    (quiz title, [run paths in quiz order]) for each of the app's quizzes of this bank (quizzes/<stem>/ on the bank's
    main, the copy the run was taken from) that uses some of the run's questions. [] when the run isn't of a
    configured bank, or the bank has none. Read with git alone (no fetch, no `gh`). Never raises: quizzes are optional.
    Only fixed slots count: a random slot names a category, not a question, so it says nothing about order.
    """
    if info.get("kind") != "configured" or not info.get("dir"):
        return []
    from agents import quiz
    root, layout = info["dir"], info.get("layout") or "native"
    known = {q["path"] for q in info.get("questions", [])}
    try:
        stems = quiz._quiz_stems_on_ref("origin/main", root, layout)
    except Exception:  # noqa: BLE001 - no git, no clone, no quizzes folder: no quizzes
        return []
    found = []
    for stem in stems:
        try:
            one = quiz.read_quiz_at(stem, "origin/main", root, layout)
        except Exception:  # noqa: BLE001 - one quiz that doesn't read never loses the others
            continue
        ordered = sorted((s for s in one.questions if not s.in_quiz_folder), key=lambda s: s.slot)
        used = list(dict.fromkeys(p for p in (_run_path(s.question, layout) for s in ordered) if p in known))
        if used:
            found.append((one.name or stem, used))
    return found


# --- the format -----------------------------------------------------------------------------------------------

_FENCE = re.compile(r"^```")


def read_groups(text: str, known_paths: set) -> list:
    """
    The groups the text holds (the format in this module's docstring), or ValueError saying everything to fix at
    once: a line that isn't the format, a bad or duplicate id, an unknown path, a group with no questions, a
    subgroup whose parent is missing. A path written in other capitals than the run's is read as the run's.
    A question may be in several groups; the same one twice in a group counts once.
    """
    by_lower = {p.lower(): p for p in known_paths}
    groups, problems, unknown = [], [], []
    current = None
    for number, raw in enumerate((text or "").splitlines(), 1):
        line = raw.strip()
        if not line or _FENCE.match(line) or line.upper().startswith("NOTE |") or line.upper().startswith("NOTE|"):
            continue
        if line.upper().startswith("GROUP"):
            cells = [c.strip() for c in line.split("|", 2)]
            if len(cells) < 3 or cells[0].upper() != "GROUP":
                problems.append(f"line {number} isn't `GROUP | <id> | <sequence or set> | <title> | <goal>`: {line}")
                current = None
                continue
            group_id, rest = cells[1], cells[2]
            first, _, after = rest.partition("|")
            kind = "sequence"
            if first.strip().lower() in GROUP_KINDS:
                kind, rest = first.strip().lower(), after
            title, _, goal = (part.strip() for part in rest.partition("|"))
            if not _ID.match(group_id):
                problems.append(f"line {number}: `{group_id}` isn't an id like G1, G1.2 or G1.2.1")
            elif any(g.id == group_id for g in groups):
                problems.append(f"the id {group_id} is used twice")
            if not title:
                problems.append(f"line {number}: the group {group_id} has no title")
            current = Group(id=group_id, title=title, goal=goal, paths=[], kind=kind)
            groups.append(current)
            continue
        if line.startswith("-"):
            path = line[1:].strip()
            if current is None:
                problems.append(f"line {number}: the question `{path}` comes before any GROUP line")
                continue
            real = path if path in known_paths else by_lower.get(path.lower())
            if real is None:
                unknown.append(path)
            elif real not in current.paths:
                current.paths.append(real)
            continue
        problems.append(f"line {number} is neither a GROUP line, a `- <question path>` line nor a NOTE: {line}")
    if unknown:
        shown = ", ".join(f"`{p}`" for p in unknown[:5]) + (f" and {len(unknown) - 5} more" if len(unknown) > 5 else "")
        problems.append(f"not a question of this set (copy the paths exactly): {shown}")
    ids = {g.id for g in groups}
    for g in groups:
        if not g.paths:
            problems.append(f"the group {g.id} has no questions")
        if g.parent and g.parent not in ids:
            problems.append(f"the subgroup {g.id} has no group {g.parent}")
    if not groups and not problems:
        problems.append("there is no GROUP line")
    if problems:
        raise ValueError("; ".join(problems))
    return groups


def read_note(text: str) -> str:
    """The optional `NOTE | ...` line's sentence for the teacher ("" when there is none)."""
    found = re.search(r"^\s*NOTE\s*\|(.*)$", text or "", re.M | re.I)
    return found.group(1).strip() if found else ""


def groups_text(groups: list, shown: Optional[dict] = None) -> str:
    """
    The groups in the format read_groups reads, so the person can edit the text and it is read back as it is.
    Paths are written as they are. `shown` (path -> a short name) is accepted but not used yet: a short name in
    the text would either break the read-back or need a comment syntax the format doesn't have.
    """
    blocks = []
    for g in groups:
        lines = [f"GROUP | {g.id} | {g.kind} | {_one_line(g.title)} | {_one_line(g.goal, bar=True)}".rstrip()]
        lines += [f"- {p}" for p in g.paths]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + ("\n" if blocks else "")


# --- the organizer: its brief, its reply ----------------------------------------------------------------------

def organizer_brief(run: str, outline: str = "", home: Optional[str] = None) -> str:
    """
    Write what the bank organizer needs, in run/groups/: instructions.md (its words, as the app builds them) and
    overview.md (the set, code's proposal, the quizzes, the course's outline when the teacher gave one: a file's
    path, or the text itself). The skill gives both files to one subagent, which writes reply.md beside them.
    """
    folder, info = bank_analysis._load(run, home)
    out = os.path.join(folder, "groups")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "instructions.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(bank_analysis.agent_words(ORGANIZER_AGENT))
    quizzes = bank_quizzes(info)
    parts = [bank_analysis.overview(run, home)]
    if len(info["questions"]) > bank_analysis.OVERVIEW_LINES:
        parts.append("(A big set: each folder with its questions' titles. The exact paths are in code's proposal.)")
    parts.append("CODE'S PROPOSAL (from the folders and the quizzes; no goals yet):\n"
                 + groups_text(proposed_groups(info, quizzes)).rstrip())
    if quizzes:
        parts.append("THE QUIZZES (the teacher's own order):\n" + "\n".join(
            f"- {title}: {len(paths)} of the set's questions" for title, paths in quizzes))
    else:
        parts.append("THE QUIZZES: none.")
    if outline.strip():
        given = os.path.expanduser(outline.strip())
        if os.path.isfile(given):
            with open(given, encoding="utf-8", errors="replace") as f:
                given = f.read()
        parts.append("THE COURSE'S OUTLINE (from the teacher):\n" + given.strip())
    with open(os.path.join(out, "overview.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n\n".join(parts) + "\n")
    return (f"For one subagent: read {os.path.join(out, 'instructions.md')} and {os.path.join(out, 'overview.md')}; "
            f"write the answer to {os.path.join(out, 'reply.md')}. Then `organizer_apply`.")


def _summary(info: dict, groups: list, note: str = "", who: str = "The organizer's note") -> str:
    """How many groups and subgroups, and the questions in none, for the chat."""
    top = len(_top(groups))
    sub = len(groups) - top
    grouped = {p for g in groups for p in g.paths}
    left = [q["path"] for q in info["questions"] if q["path"] not in grouped]
    text = f"{_count(top, 'group')} and {_count(sub, 'subgroup')} saved"
    if left:
        names = bank_analysis.short_names(info)
        text += (f"; {_count(len(left), 'question')} in none: " + ", ".join(f"`{names.get(p, p)}`" for p in left[:5])
                 + (f" and {len(left) - 5} more" if len(left) > 5 else ""))
    else:
        text += "; every question is in a group"
    return text + "." + (f"\n{who}: {note}" if note else "")


def _read_and_save(run: str, info: dict, text: str, source: str, home: Optional[str]) -> tuple:
    """(groups, note) read from `text` and saved, each group marked `source`. ValueError when it doesn't read:
    nothing saved. (The run is loaded by the caller, so a wrong run's name is never taken for a bad text.)"""
    groups = read_groups(text, {q["path"] for q in info["questions"]})
    for g in groups:
        g.source = source
    note = read_note(text)
    save_groups(run, groups, home, note=note)
    return groups, note


def organizer_apply(run: str, home: Optional[str] = None) -> str:
    """
    Read the organizer's run/groups/reply.md and keep its groups (groups.json). Returns a short summary for the
    chat: how many groups and subgroups, the questions in none. A reply that doesn't read: what to fix, nothing saved.
    """
    folder, info = bank_analysis._load(run, home)
    reply_path = os.path.join(folder, "groups", "reply.md")
    if not os.path.isfile(reply_path):
        raise bank_analysis.AnalyzeError("No reply from the bank organizer yet: `organizer_brief`, then its subagent.")
    with open(reply_path, encoding="utf-8") as f:
        text = f.read()
    try:
        groups, note = _read_and_save(run, info, text, "organizer", home)
    except ValueError as why:
        return f"The bank organizer's reply doesn't read: {why}. Ask it once more."
    return _summary(info, groups, note)


def set_groups_from_text(run: str, text: str, home: Optional[str] = None) -> str:
    """The person's edited groups (groups_text's format): read and kept, or what to fix with nothing saved."""
    _, info = bank_analysis._load(run, home)
    try:
        groups, note = _read_and_save(run, info, text, "person", home)
    except ValueError as why:
        return f"The groups don't read: {why}. Nothing was saved."
    return _summary(info, groups, note, who="Your note")


# --- kept in the run ------------------------------------------------------------------------------------------

def save_groups(run: str, groups: list, home: Optional[str] = None, note: str = "") -> None:
    """Keep the groups in run/groups.json: {"groups": [{id, title, goal, paths, source}], "note": "..."}."""
    folder = bank_analysis._run_dir(run, home)
    data = {"groups": [asdict(g) for g in groups], "note": note}
    with open(os.path.join(folder, GROUPS_FILE), "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def load_groups(run: str, home: Optional[str] = None) -> list:
    """The run's kept groups, [] when none are saved."""
    path = os.path.join(bank_analysis._run_dir(run, home), GROUPS_FILE)
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    known = set(Group.__dataclass_fields__)
    return [Group(**{k: v for k, v in g.items() if k in known}) for g in data.get("groups", [])]
