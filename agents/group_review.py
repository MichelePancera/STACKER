"""
The sequence review (2026-12-01): a group of questions read in the order a student meets them, to judge the
SEQUENCE, not each question alone. Michele: "if we have a smaller set of questions we need to check the sequence of
questions and properties of those sequences".

Where it sits in an analysis run (agents/bank_analysis.py):
- the bank organizer saves the groups in run/groups.json: a list of
  {"id": "G1" or "G1.2", "title", "goal", "paths": [the run's question paths, in order], "source"};
- `group_brief` writes, for every group of 2 or more questions, a block a reviewer reads: the group's goal, the
  code's own facts about the sequence (`group_properties`, no model), then each question in order;
- the sequence reviewer (definitions/agents/group_reviewer/) answers each block in the format below, one
  reply_NN.md beside each batch_NN.md: by the person's subagents (the skill) or by the app (`group_in_app`);
- `group_apply` reads the replies, turns positions back into question paths, and saves run/group_review.json.

The reply format, one block a group:
    === G1
    ISSUE | order | 3,4 | q4 is easier than q3 and needs nothing q3 teaches | swap 3 and 4
    ISSUE | goal |  | nothing asks the student to choose a method | add one at the end
    OK | builds from one-step to two-step equations
An issue about the whole group (goal, length, variety...) may leave its positions empty.

Groups are read straight from run/groups.json, not through agents/review_groups.py: the file is the contract.
"""

import contextvars
import json
import os
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from agents import bank_analysis

SEQUENCE_AGENT = "group_reviewer"

# What the reviewer may say is wrong with a sequence (its instructions explain each one).
# The first two only for a sequence; "coverage" (what the group is for, covered evenly) mostly for a set.
KINDS = ("order", "prerequisite", "notation", "repetition", "variety", "goal", "length", "coverage")

# A batch is kept under this many characters, so one reader is never handed more than it reads well. A single group
# larger than this still goes whole into a batch of its own: a group is never split, its positions would break.
BATCH_CHARACTERS = 60_000

# Box types in a row from which the facts point the run out ("5 algebraic in a row").
SAME_BOXES_RUN = 3

# Maxima names left out of "uses": they draw the numbers or hold the code together, they don't say what maths it is.
_NOT_MATHS = {"block", "if", "ev", "lambda", "makelist", "first", "second", "third", "last", "length", "append",
              "sublist", "map", "apply", "string", "sconcat", "is", "not", "and", "or", "return"}
_CALL = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(")
_DEFINED = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\([^()]*\)\s*:=")


# --- the code's own facts about a group, no model ---------------------------------------------------------------

def _parse(xml: str):
    """The question's model, or None when it can't be read (empty, not XML, not a STACK question)."""
    from agents.question_model import parse_question_xml
    if not (xml or "").strip():
        return None
    try:
        return parse_question_xml(xml if "<quiz" in xml else f"<quiz>{xml}</quiz>")
    except Exception:  # noqa: BLE001 - any question the parser refuses is reported as unreadable, never a crash
        return None


def _maxima_used(model) -> list:
    """The Maxima functions a question calls (variables, marking, model answers): a rough idea of its maths."""
    code = [model.question_variables.content if model.question_variables else ""]
    code += [item.tans or "" for item in model.inputs]
    for prt in model.prts:
        code.append(prt.feedback_variables or "")
        code += [f"{node.sans} {node.tans}" for node in prt.nodes]
    text = re.sub(r"/\*.*?\*/", " ", "\n".join(code), flags=re.S)   # a comment's "(...)" is not a call
    own = set(_DEFINED.findall(text))   # functions the question defines itself, e.g. f(x) := ...
    used = []
    for name in _CALL.findall(text):
        if (name not in used and name not in own and name.lower() not in _NOT_MATHS
                and not name.lower().startswith("rand") and len(name) > 1):
            used.append(name)
    return used


def _facts(model) -> dict:
    """One question's facts, the same tests as bank_analysis.bank_view so the two views never disagree."""
    variables = model.question_variables.content if model.question_variables else ""
    text = re.sub(r"\[\[[^\]]*\]\]", " ", bank_analysis._plain(model.question_text))   # [[input:ans1]] is not a word
    boxes = [item.type or "?" for item in model.inputs]
    return {
        "boxes": boxes,
        "box_kinds": sorted(set(boxes)),   # what a run of "the same boxes" compares: two algebraic = one algebraic
        "randomised": "rand" in variables,
        "parts": len(model.inputs),
        "nodes": sum(len(prt.nodes) for prt in model.prts),
        "words": len(text.split()),
        "maxima": _maxima_used(model),
        "solution": bool(bank_analysis._plain(model.general_feedback)),
        "fingerprint": bank_analysis._fingerprint(model),
    }


def _name(path: str) -> str:
    return path.rstrip("/").rsplit("/", 1)[-1] or path


def _trend(numbers: list) -> str:
    if len(set(numbers)) == 1:
        return "the same throughout"
    pairs = list(zip(numbers, numbers[1:]))
    if all(b >= a for a, b in pairs):
        return "going up"
    if all(b <= a for a, b in pairs):
        return "going down"
    return "up and down"


def group_properties(items: list) -> str:
    """
    The code's own facts about an ordered group, no model. `items`: [(path, xml)] in order, where `xml` is the
    question's XML TEXT (not a file path; run.json's "xml" is a file path: read it first). A short plain-text block a
    reviewer reads: per position, the answer box types, whether randomised, the number of parts (inputs) and of
    marking nodes, the question text's length in words, the Maxima functions it uses, whether it has a worked
    solution; then over the group: near-duplicates, a run of the same box types, the parts count going up or down.
    A question that can't be read is said so, and keeps its position.
    """
    lines, read = [], []   # read: (position, facts) of the questions that could be read
    for position, (path, xml) in enumerate(items, 1):
        model = _parse(xml)
        if model is None:
            lines.append(f"{position}. {_name(path)}: couldn't be read")
            continue
        facts = _facts(model)
        read.append((position, facts))
        lines.append(
            f"{position}. {_name(path)}: boxes {', '.join(facts['boxes']) or 'none'}; "
            f"{'randomised' if facts['randomised'] else 'not randomised'}; "
            f"{facts['parts']} part{'s' if facts['parts'] != 1 else ''}, "
            f"{facts['nodes']} marking node{'s' if facts['nodes'] != 1 else ''}; "
            f"{facts['words']} words; uses {', '.join(facts['maxima'][:8]) or 'no Maxima function'}; "
            f"{'a worked solution' if facts['solution'] else 'no worked solution'}")
    said = []
    # Near-duplicates: the same text and variables but for numbers (bank_analysis._fingerprint).
    alike = {}
    for position, facts in read:
        alike.setdefault(facts["fingerprint"], []).append(position)
    for positions in alike.values():
        if len(positions) > 1:
            said.append("near-duplicates (the same but for numbers): " + " = ".join(map(str, positions)))
    # The longest run of questions with the same box types, when it is long enough to notice.
    best, start = (0, 0), 0
    for i in range(1, len(read) + 1):
        if i == len(read) or read[i][1]["box_kinds"] != read[start][1]["box_kinds"] \
                or read[i][0] != read[i - 1][0] + 1:   # an unreadable question in between breaks the run
            if i - start > best[1] - best[0]:
                best = (start, i)
            start = i
    if best[1] - best[0] >= SAME_BOXES_RUN:
        kind = " + ".join(read[best[0]][1]["box_kinds"]) or "no box"
        said.append(f"positions {read[best[0]][0]}-{read[best[1] - 1][0]}: {best[1] - best[0]} in a row with the same "
                    f"boxes ({kind})")
    if len(read) > 1:
        parts = [facts["parts"] for _, facts in read]
        said.append(f"parts: {', '.join(map(str, parts))} ({_trend(parts)})")
        randomised = sum(1 for _, facts in read if facts["randomised"])
        said.append(f"randomised: {randomised} of {len(read)}")
    unread = len(items) - len(read)
    if unread:
        said.append(f"couldn't be read: {unread} of {len(items)}")
    return "\n".join(lines + ([""] + ["Over the group:"] + [f"- {s}" for s in said] if said else []))


# --- the groups, and the brief the reviewers read -----------------------------------------------------------------

def _groups(folder: str) -> list:
    """
    The saved groups with 2 or more questions, as saved (position N is paths[N-1]). Both the brief and the apply
    read them through here, so a position always means the same question. No groups.json: [].
    """
    path = os.path.join(folder, "groups.json")
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        saved = json.load(f)
    if isinstance(saved, dict):   # tolerate {"groups": [...]}
        saved = saved.get("groups", [])
    groups = [g for g in saved if isinstance(g, dict) and g.get("id") and len(g.get("paths") or []) >= 2]

    # A parent whose every question is in its subgroups is read there, in order: reading it again would only double
    # the cost (the lead's decision, 2026-12-01). A parent with questions of its own is read as a sequence too.
    def covered(group) -> bool:
        children = [g for g in groups if g["id"].startswith(group["id"] + ".")]
        inside = {p for g in children for p in g["paths"]}
        return bool(children) and set(group["paths"]) <= inside
    return [g for g in groups if not covered(g)]


def _read_xml(question: Optional[dict]) -> str:
    """A run question's XML text, "" when it isn't in the run or its file won't open (then: couldn't be read)."""
    if not question:
        return ""
    try:
        with open(question["xml"], encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _block(group: dict, by_path: dict, names: dict) -> str:
    """One group as the reviewer reads it: its id, title and goal, the code's facts, each question in order."""
    items = [(path, _read_xml(by_path.get(path))) for path in group["paths"]]
    parts = [f"=== {group['id']}",
             f"TITLE: {group.get('title') or '(none)'}",
             # A sequence is reviewed in its order; a set (no order: a pool, the questions left over) as a whole.
             f"KIND: {group.get('kind') or 'sequence'}",
             f"GOAL: {group.get('goal') or '(none given)'}",
             f"WHAT THE CODE SEES ({len(items)} questions, in order):",
             group_properties(items)]
    for position, (path, xml) in enumerate(items, 1):
        shown = names.get(path, path)
        parts.append(f"\n--- {position}. {shown}\n"
                     + (bank_analysis._as_model_reads(xml) if _parse(xml) is not None else "(couldn't be read)"))
    return "\n".join(parts)


def _out(folder: str) -> str:
    return os.path.join(folder, "group_review")


def _reply_of(batch: str) -> str:
    """batch_NN.md's reply file beside it. Only the file name changes: a folder may have "batch_" in its name."""
    folder, name = os.path.split(batch)
    return os.path.join(folder, name.replace("batch_", "reply_", 1))


def group_brief(run: str, home: Optional[str] = None, size: int = 0) -> str:
    """
    Write the sequence reviewer's instructions and the groups, in batches, for the readers: each reads
    `instructions.md` and its `batch_NN.md` and writes `reply_NN.md` beside it. Every saved group with 2 or more
    questions is one block; a group is never split. `size`: groups a batch (0: split so up to readers_at_once
    readers work at once, as review_batches does), and a batch is kept under BATCH_CHARACTERS.
    A new brief is a new round: the earlier round's batches and replies are removed, because a regrouping changes
    what "G1, position 3" means and an old reply would land on the wrong question.
    """
    folder, info = bank_analysis._load(run, home)
    out = _out(folder)
    os.makedirs(out, exist_ok=True)
    # A new round: the last round's batches, replies, keys and result go first, even when no group is left.
    for name in os.listdir(out):
        if re.match(r"(batch|reply)_\w+\.md$", name) or name in ("retry.md", "keys.json"):
            os.remove(os.path.join(out, name))
    if os.path.isfile(os.path.join(folder, "group_review.json")):
        os.remove(os.path.join(folder, "group_review.json"))
    groups = _groups(folder)
    if not groups:
        return ("No groups of 2 or more questions are saved for this run (run/groups.json): organise the questions "
                "into groups first.")
    with open(os.path.join(out, "instructions.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(bank_analysis.agent_words(SEQUENCE_AGENT))
    # The groups this round asks about, with the paths each position stands for: what group_apply maps back.
    with open(os.path.join(out, "keys.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({g["id"]: list(g["paths"]) for g in groups}, f, ensure_ascii=False, indent=1)
    readers = bank_analysis.pipeline_settings().get("readers_at_once") or bank_analysis.READERS_AT_ONCE
    size = size or max(1, -(-len(groups) // readers))
    by_path = {q["path"]: q for q in info["questions"]}
    names = bank_analysis.short_names(info)
    batches, current, length = [], [], 0
    for group in groups:
        block = _block(group, by_path, names)
        if current and (len(current) >= size or length + len(block) > BATCH_CHARACTERS):
            batches.append(current)
            current, length = [], 0
        current.append(block)
        length += len(block) + 2
    if current:
        batches.append(current)
    files = []
    for number, blocks in enumerate(batches, 1):
        name = os.path.join(out, f"batch_{number:02d}.md")
        with open(name, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n\n".join(blocks) + "\n")
        files.append(name)
    return (f"{len(groups)} groups in {len(files)} batches, in {out}.\n"
            f"Instructions: {os.path.join(out, 'instructions.md')}\n"
            + "\n".join(f"- {b} -> {_reply_of(b)}" for b in files))


# --- the replies ------------------------------------------------------------------------------------------------

# A group's first line: `=== G1` (anything after the id on that line, e.g. a title, is ignored).
_HEAD = re.compile(r"^===[ \t]*(\S+)[^\n]*$", re.M)
_LINE = re.compile(r"^(ISSUE|OK)\b[ \t]*\|?(.*)$", re.M | re.I)


def _positions(cell: str) -> list:
    """ "3,4" or "3, 4" or "2-4" -> [3, 4] / [2, 3, 4]; "" -> [] (an issue about the whole group). "none: no question asks it"
    too: what a group never asks has no place, and the study stopped there with this file's own words (T52, 2026-12-31)."""
    if re.match(r"\W*(none|no|all|whole|every|group|n/?a|any)\b|^\W+$", cell.strip(), re.I):
        return []
    found = []
    for piece in [p.strip() for p in cell.replace(";", ",").split(",") if p.strip()]:
        ends = [e.strip() for e in piece.split("-")]
        if not all(e.isdigit() for e in ends) or len(ends) > 2:
            raise ValueError(f"the positions `{cell.strip()}` aren't numbers like `3,4`")
        first, last = int(ends[0]), int(ends[-1])
        found += [n for n in range(first, last + 1) if n not in found]
    return found


def read_group_reply(text: str, group_ids: set) -> dict:
    """
    A reply's group blocks as data: {group id: {"issues": [{"kind", "positions": [int], "what", "change"}],
    "ok": str}}. ValueError saying what to fix (the reviewer is asked again): a group id not asked about, a kind
    outside KINDS, positions that aren't numbers, an ISSUE line without what and change, a block with neither an
    ISSUE nor an OK line, no `=== <group id>` line at all. Text before the first block is ignored.
    """
    marks = list(_HEAD.finditer(text or ""))
    if not marks:
        raise ValueError("no `=== <group id>` line: start each group's answer with its `=== G1` line")
    found = {}
    for mark, after in zip(marks, marks[1:] + [None]):
        group = mark.group(1)
        if group not in group_ids:
            raise ValueError(f"`=== {group}` isn't one of the groups asked about ({', '.join(sorted(group_ids))})")
        body = text[mark.end():after.start() if after else len(text)]
        issues, ok, said_ok = [], "", False
        for tag, rest in _LINE.findall(body):
            if tag.upper() == "OK":
                ok, said_ok = rest.strip(" |"), True
                continue
            # ISSUE | kind | positions | what | change ; a "|" inside the change stays in the change.
            cells = [c.strip() for c in rest.split("|", 3)]
            if len(cells) < 4 or not cells[2] or not cells[3]:
                raise ValueError(f"in {group}, an ISSUE line is `ISSUE | <kind> | <positions> | <what> | <change>`")
            kind = cells[0].lower()
            if kind not in KINDS:
                raise ValueError(f"in {group}, `{cells[0]}` isn't a kind: one of {', '.join(KINDS)}")
            try:
                positions = _positions(cells[1])
            except ValueError as why:
                raise ValueError(f"in {group}, {why}") from None
            issues.append({"kind": kind, "positions": positions, "what": cells[2], "change": cells[3]})
        if not issues and not said_ok:
            raise ValueError(f"{group} has neither an ISSUE nor an OK line")
        found[group] = {"issues": issues, "ok": ok}
    return found


def _reply_blocks(out: str) -> list:
    """Every group block in the reply files, in file order: [(group id as written, block text)]."""
    blocks = []
    for name in sorted(os.listdir(out)):
        if name.startswith("reply_") and name.endswith(".md"):
            with open(os.path.join(out, name), encoding="utf-8") as f:
                text = f.read()
            marks = list(_HEAD.finditer(text))
            for mark, after in zip(marks, marks[1:] + [None]):
                blocks.append((mark.group(1), text[mark.start():after.start() if after else len(text)]))
    return blocks


def group_apply(run: str, home: Optional[str] = None) -> str:
    """
    Read every reply, each group block on its own (one bad block doesn't sink the others), turn positions back into
    the group's question paths, and save run/group_review.json: {group id: {"issues": [{"kind", "positions", "paths",
    "what", "change"}], "ok"}}. Blocks that didn't read, positions outside the group, and groups no reply answered go
    to run/sequence/retry.md with why. Returns a short summary for the chat.
    """
    folder, _ = bank_analysis._load(run, home)
    out = _out(folder)
    keys_path = os.path.join(out, "keys.json")
    if not os.path.isfile(keys_path):
        raise bank_analysis.AnalyzeError("No sequence batches were written for this run: `group_brief` first.")
    with open(keys_path, encoding="utf-8") as f:
        keys = json.load(f)
    saved_path = os.path.join(folder, "group_review.json")
    # Built afresh from this round's replies every time (they are all re-read, the retry's included), so nothing
    # from an earlier grouping survives.
    saved, refused, read_now = {}, {}, set()
    for group, block in _reply_blocks(out):
        try:
            reading = read_group_reply(block, set(keys))[group]
        except ValueError as why:
            refused[group] = str(why)
            continue
        paths = keys[group]
        outside = sorted({n for issue in reading["issues"] for n in issue["positions"]
                          if not 1 <= n <= len(paths)})
        if outside:
            refused[group] = (f"position {', '.join(map(str, outside))} is outside the group "
                              f"(its questions are 1 to {len(paths)})")
            continue
        for issue in reading["issues"]:
            issue["paths"] = [paths[n - 1] for n in issue["positions"]]
        saved[group] = {"issues": [{k: i[k] for k in ("kind", "positions", "paths", "what", "change")}
                                   for i in reading["issues"]], "ok": reading["ok"]}
        read_now.add(group)
        refused.pop(group, None)   # a later block (a retry) that reads wins over an earlier one that didn't
    for group in keys:
        if group not in saved and group not in refused:
            refused[group] = "no reply answered this group"
    for group in read_now:
        refused.pop(group, None)
    with open(saved_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(saved, f, ensure_ascii=False, indent=1)
    retry_path = os.path.join(out, "retry.md")
    with open(retry_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(f"{g}: {why}" for g, why in sorted(refused.items())) + ("\n" if refused else ""))
    kinds = Counter(issue["kind"] for g in saved.values() for issue in g["issues"])
    said = [f"{len(saved)} of {len(keys)} groups read; {sum(kinds.values())} issues"
            + (": " + ", ".join(f"{k} {n}" for k, n in kinds.most_common()) if kinds else "") + "."]
    if refused:
        said.append(f"{len(refused)} groups to ask again ({retry_path}): {', '.join(sorted(refused))}.")
    said.append(f"Saved: {saved_path}")
    return "\n".join(said)


# --- the same with the app making the calls ---------------------------------------------------------------------

def group_in_app(run: str, ask=None, at_once: int = 4, home: Optional[str] = None) -> str:
    """
    The sequence review made by the app: group_brief, one call a batch (`at_once` at a time), each reply written
    where a reader would write it, then group_apply. Groups whose answer didn't read are asked once more, with
    what to fix. `ask(agent, instructions, message) -> reply text`: by default the app's backend
    (bank_analysis.ask_agent: the person's model for this agent, their key, the cost log).
    """
    ask = ask or bank_analysis.ask_agent
    said = group_brief(run, home=home)
    folder, _ = bank_analysis._load(run, home)
    out = _out(folder)
    if not os.path.isfile(os.path.join(out, "keys.json")) or not _groups(folder):
        return said   # no groups: the brief said so
    with open(os.path.join(out, "instructions.md"), encoding="utf-8") as f:
        instructions = f.read()
    batches = sorted(os.path.join(out, n) for n in os.listdir(out) if re.match(r"batch_\d+\.md$", n))

    def one(batch: str) -> None:
        with open(batch, encoding="utf-8") as f:
            text = ask(SEQUENCE_AGENT, instructions, f.read())
        with open(_reply_of(batch), "w", encoding="utf-8", newline="\n") as f:
            f.write(text or "")

    # Each call carries this chat's session, so it uses the person's model for the agent, as docs_reader and
    # students do; a bare pool thread would see the default session and its default model (tester D, 2026-12-04).
    with ThreadPoolExecutor(max_workers=max(1, at_once)) as pool:
        for future in [pool.submit(contextvars.copy_context().run, one, batch) for batch in batches]:
            future.result()
    said = group_apply(run, home=home)
    with open(os.path.join(out, "retry.md"), encoding="utf-8") as f:
        problems = f.read().strip()
    if problems:
        wanted = {line.split(":", 1)[0].strip() for line in problems.splitlines() if line.strip()}
        blocks = []
        for batch in batches:
            with open(batch, encoding="utf-8") as f:
                text = f.read()
            for block in re.split(r"(?=^=== )", text, flags=re.M):
                head = _HEAD.match(block)
                if head and head.group(1) in wanted:
                    blocks.append(block.strip())
        if blocks:
            again = ask(SEQUENCE_AGENT, instructions, "\n\n".join(blocks) + "\n\nYOUR LAST ANSWER TO THESE DIDN'T READ:\n"
                        + problems + "\nAnswer again, in the format asked.")
            with open(os.path.join(out, "reply_retry.md"), "w", encoding="utf-8", newline="\n") as f:
                f.write(again or "")
            said = group_apply(run, home=home)
    return said
