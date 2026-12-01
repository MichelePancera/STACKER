"""
From an analysis to a batch (Michele: "we want another planner (question planner) to plan how the fixes
are implemented. at that point we want an author per question acting on the plan just like our usual question
creation/editing pipeline").

An analysis (agents/bank_analysis.py) ends with the person's decision on each finding and each suggested gap. The
ones decided "batch" ("fix it in the batch") are handed over to the batch the app already has (agents/batch.py): one
request (an issue of the bank), one question each in it, a Planner per question, a build per question, the person's
review, Add to bank. Nothing new is built for the fixes themselves: this module only turns the decisions into the
batch's list.

WHAT IS MADE, AND WHEN (Michele approved: only when the person says "Start fixing"):
- `fix_items` and `batch_preview` read the run's files and write nothing: what the batch would do, and the words the
  person reads before saying yes.
- `hand_over`, on "Start fixing": the request issue on the bank (its text is the preview's), then the batch, in
  draft, with its questions set. That is all. The sub-issues, the drafts and the Planners are made by the batch's own
  Start (agents/batch.py's start()), on the batch's page or the stacker skill's `batch` start: the person sees the
  list there, can agree a batch plan with the Coordinator, and starts it. Filing the sub-issues here would repeat
  start()'s code, and starting the batch here would start billed Planners without a second look.
- Nothing here makes a branch or a pull request.

The bank must be a configured one (`can_hand_over`): a batch's issues and drafts live in a bank's own repo. A folder,
a Moodle export, the open bank or a community bank has none: the preview's text is for copying instead.

A RUN'S FILES READ HERE (in the run's folder, agents.bank_analysis._run_dir):
- run.json: the source ("name", "kind", "dir", "layout") and its questions [{"path", "xml"}].
- findings.json: [{"id": "F1", "kind", "track", "real", "paths", "details": {path: text}}].
- decisions.jsonl: one decision a line {"finding" ("F1", or a gap's "M1"), "kind", "path" (a question's, "*" for
  all the finding's questions, "" for a gap), "choice", "note"}; the latest per (finding, path) wins.
- gaps.json: {"gaps": [{"id": "M1", "group", "what", "why", "request": {...}, "found": [{"title", ...}]}], ...}.
- groups.json, when there is one: [{"id": "G1", "title", "goal", "paths"}].
And writes one: handover.json, what `hand_over` made, so a second "Start fixing" never files a second issue.
"""

import datetime
import json
import os
import re
from typing import Callable, Optional
from urllib.parse import quote

from agents.bank_analysis import AnalyzeError, _jsonl, _load

# The decision that sends a finding or a gap to the batch (bank_analysis's decide; the lead adds it to its CHOICES).
BATCH_CHOICE = "batch"
HANDOVER_FILE = "handover.json"

# How long a finding's detail may be where. Each question's own text (its sub-issue, what its Planner reads first)
# keeps the detail almost whole; the request's text, which lists every question, keeps a line of each. The request's
# text goes to GitHub on the command line (agents/question_bank.py's create_issue), which Windows cuts at about
# 32,000 characters: REQUEST_MOST keeps it well under.
DETAIL_IN_QUESTION = 1500
DETAIL_IN_REQUEST = 240
REQUEST_MOST = 24000

_NAME = re.compile(r"<name>\s*<text>(.*?)</text>", re.S)


# --- reading the run -------------------------------------------------------------------------------------------

def _read_json(path: str, empty):
    """A JSON file of the run, or `empty` when it isn't there."""
    if not os.path.isfile(path):
        return empty
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _cut(text: str, most: int) -> str:
    """The text on one line, at most `most` characters (an ellipsis says it was cut)."""
    text = " ".join(str(text or "").split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def _gap_list(folder: str) -> list:
    """The suggested gaps, each with its id (M1, M2... in order when an older run's file has none) and group."""
    data = _read_json(os.path.join(folder, "gaps.json"), {})
    gaps = []
    for number, gap in enumerate(data.get("gaps") or [], 1):
        gaps.append({**gap, "id": gap.get("id") or f"M{number}", "group": gap.get("group") or ""})
    return gaps


def _groups(folder: str) -> list:
    """The run's groups of questions (groups.json, a list or the organizer's {"groups": [...], "note"}), or none."""
    from agents.bank_analysis import run_groups
    return [g for g in run_groups(folder) if isinstance(g, dict) and g.get("id")]


def _batch_decisions(folder: str, findings: list, gap_ids: set) -> dict:
    """
    (finding id, path) -> the decision row, for every pair whose latest decision is "batch". A row with path "*"
    stands for every question of its finding; a gap's decision has path "". A decision names its finding by id and
    kind: when the run's findings were listed again since and the id now names another kind, the kind finds it.
    """
    by_id = {f["id"]: f for f in findings}
    by_kind = {f["kind"]: f for f in findings}
    latest = {}
    for row in _jsonl(os.path.join(folder, "decisions.jsonl")):
        named = str(row.get("finding") or "").strip()
        if named in gap_ids and named not in by_id:
            latest[(named, "")] = row
            continue
        finding = by_id.get(named)
        if row.get("kind") and (finding is None or row["kind"] != finding["kind"]):
            finding = by_kind.get(row["kind"])   # the id now names another kind: the decision's own kind finds it
        if finding is None:
            continue   # a finding this run no longer has
        path = str(row.get("path") or "").strip()
        for p in (finding["paths"] if path == "*" else [path]):
            if p in finding["paths"]:
                latest[(finding["id"], p)] = row
    return {key: row for key, row in latest.items() if row.get("choice") == BATCH_CHOICE}


def _question_name(info: dict, path: str) -> str:
    """The question's name in its XML (the run's copy), or "" when it can't be read."""
    for q in info.get("questions") or []:
        if q.get("path") == path and q.get("xml"):
            try:
                with open(q["xml"], encoding="utf-8", errors="replace") as f:
                    found = _NAME.search(f.read())
            except OSError:
                return ""
            return " ".join(found.group(1).split()) if found else ""
    return ""


def _request_words(request: dict) -> str:
    """A gap's request as one labelled line a field (the same words bank_analysis's `finish` gaps gives)."""
    from agents.similar_questions import request_text
    return request_text({k: v for k, v in (request or {}).items() if v})


def _group_order(groups: list) -> Callable[[str], tuple]:
    """Sorts by group: the groups in groups.json's order, then any other id, then "" (no group, or the whole set)."""
    place = {g["id"]: n for n, g in enumerate(groups)}
    return lambda gid: (0, place[gid], "") if gid in place else ((1, 0, gid) if gid else (2, 0, ""))


# --- what the batch would do ----------------------------------------------------------------------------------

def fix_items(run: str, home: Optional[str] = None) -> list:
    """
    What the batch would do, writing nothing. One item per question with at least one finding decided "batch":
    {"kind": "change", "path" (the run's path), "title", "what": [one line per finding: its kind, its detail for
    this question, and the person's note if any], "group"}; then one per gap decided "batch": {"kind": "new", "id",
    "title", "request" (plain text from the gap's request), "why", "similar": [titles of the questions found like
    it], "group"}. The changes by group, then path; the new ones by group, then their order in gaps.json.
    """
    folder, info = _load(run, home)
    findings = _read_json(os.path.join(folder, "findings.json"), [])
    gaps = _gap_list(folder)
    groups = _groups(folder)
    chosen = _batch_decisions(folder, findings, {g["id"] for g in gaps})
    order = _group_order(groups)

    def group_of(path: str) -> str:
        return next((g["id"] for g in groups if path in (g.get("paths") or [])), "")

    changes = {}
    for finding in findings:   # in the findings' order: the worst first, as the report lists them
        for path in finding["paths"]:
            row = chosen.get((finding["id"], path))
            if row is None:
                continue
            detail = (finding.get("details") or {}).get(path) or finding.get("detail") or ""
            line = f"{finding['kind']}: {_cut(detail, DETAIL_IN_QUESTION)}" if detail.strip() else finding["kind"]
            if str(row.get("note") or "").strip():
                line += f" (the person's note: {_cut(row['note'], 400)})"
            changes.setdefault(path, []).append(line)
    items = []
    for path in sorted(changes, key=lambda p: (order(group_of(p)), p)):
        name = _question_name(info, path)
        # The path in the title keeps every title different: the batch matches a question to a sub-issue by title.
        items.append({"kind": "change", "path": path, "title": f"Fix: {name} ({path})" if name else f"Fix: {path}",
                      "what": changes[path], "group": group_of(path)})
    titles = set()
    for position, gap in sorted(enumerate(gaps), key=lambda pair: (order(pair[1]["group"]), pair[0])):
        if (gap["id"], "") not in chosen:
            continue
        what = " ".join(str(gap.get("what") or "").split()) or "a question the set is missing"
        title = f"New: {what[:1].upper() + what[1:]}"
        if title.lower() in titles:
            title += f" ({gap['id']})"
        titles.add(title.lower())
        items.append({"kind": "new", "id": gap["id"], "title": title, "request": _request_words(gap.get("request")),
                      "why": " ".join(str(gap.get("why") or "").split()),
                      "similar": [f["title"] for f in gap.get("found") or [] if f.get("title")],
                      "group": gap["group"]})
    return items


def _request(run: str, home: Optional[str] = None) -> tuple:
    """(the request's title, its text, the items, the run's info): what the preview shows and the issue says."""
    folder, info = _load(run, home)
    items = fix_items(run, home)
    groups = {g["id"]: g for g in _groups(folder)}
    changes = sum(1 for i in items if i["kind"] == "change")
    new = len(items) - changes
    counts = ", ".join(part for part in (f"{changes} to change" if changes else "",
                                         f"{new} to write" if new else "") if part)
    title = f"Fixes from the analysis of {info.get('name') or run}: {counts or 'nothing to do'}"
    analysed = len(info.get("questions") or [])
    when = str(info.get("created") or "")[:10]
    lines = [f"What the analysis `{run}` of {info.get('name') or run}"
             + (f" ({when})" if when else "") + f" found, and the person chose to fix in a batch: "
             f"{analysed} questions analysed, {counts or 'nothing chosen yet'}.",
             "",
             "Each item below is one question of the batch: its Planner plans the fix with the person, its Author "
             "builds it, and nothing reaches the bank until the person adds it."]
    touched = [gid for gid in dict.fromkeys(i["group"] for i in items) if gid]
    if touched:
        lines += ["", "**Groups touched**"]
        for gid in touched:
            g = groups.get(gid) or {}
            lines.append(f"- {gid} {g.get('title') or ''}".rstrip() + (f": {g['goal']}" if g.get("goal") else ""))
    lines += ["", "**The questions**"]
    for number, item in enumerate(items, 1):
        group = f" [{item['group']}]" if item["group"] else ""
        if item["kind"] == "change":
            lines.append(f"{number}. Change `{item['path']}`{group}:")
            lines += [f"   - {_cut(w, DETAIL_IN_REQUEST)}" for w in item["what"]]
        else:
            lines.append(f"{number}. New{group}: {item['title'][len('New: '):]}")
            lines += [f"   - {line}" for line in item["request"].splitlines() if line.strip()]
            if item["why"]:
                lines.append(f"   - Why: {item['why']}")
            if item["similar"]:
                lines.append(f"   - Similar questions already in a bank: {'; '.join(item['similar'])}")
    return title, "\n".join(lines), items, info


def _fits(text: str, more: str) -> str:
    """The text as it can be filed on GitHub (at most REQUEST_MOST characters, cut at a line), `more` saying the rest."""
    if len(text) <= REQUEST_MOST:
        return text
    return text[:REQUEST_MOST].rsplit("\n", 1)[0] + f"\n\n({more})"


def batch_preview(run: str, home: Optional[str] = None) -> str:
    """The batch as the person reads it before saying yes: the request's title, then its text. Writes nothing."""
    title, body, items, info = _request(run, home)
    if not items:
        return ("Nothing is chosen for the batch yet: decide \"batch\" on a finding (for one question, or \"*\" for "
                "all of its questions) or on a gap first.")
    why_not = can_hand_over(info)
    after = ("\n\nSay \"Start fixing\" to file this request on the bank and make its batch." if not why_not
             else f"\n\n{why_not}")
    return f"Issue: {title}\n\n{body}{after}"


def can_hand_over(info: dict) -> str:
    """
    "" when the run's questions come from a configured bank (question_banks.json): a batch's issues and drafts live
    in a bank's own repo. Otherwise why not, in one sentence, with what to do instead.
    """
    kind = info.get("kind")
    if kind == "configured":
        return ""
    instead = "copy the preview's text into a message or an issue of your own, and `finish` with export gives the fixed copies as one file."
    if kind == "open":
        return f"The open bank is STACKER's shared copy, with no issues or drafts of yours: {instead}"
    if kind == "community":
        return f"A community bank is STACKER's copy of someone else's bank, with no issues or drafts of yours: {instead}"
    if info.get("layout") == "loose" and os.path.isfile(str(info.get("dir") or "")):
        return f"These questions come from a Moodle export, not a bank with issues and drafts: {instead}"
    return (f"These questions come from a folder, not a bank configured in question_banks.json (a batch works on a "
            f"bank's issues and drafts): {instead}")


# --- the handover, on "Start fixing" ------------------------------------------------------------------------------

def _default_seams() -> dict:
    """The real functions, each one the app already uses: the tests pass their own stand-ins."""
    def resolve_bank(name):
        from agents.question_banks import resolve_bank as resolve
        return resolve(name)

    def list_files(bank):
        from agents.question_bank import list_question_files
        return list_question_files(bank_root=bank.path, layout=bank.layout, fetch=True)

    def create_request(bank, title, body):
        from agents.bank_requests import create_request as create
        return create(bank, title, body)

    def create_batch(bank_name, issue):
        from agents import batch as batches
        return batches.create(bank_name, issue)

    def set_questions(batch_id, questions):
        from agents import batch as batches
        return batches.set_questions(batch_id, questions)

    return {"resolve_bank": resolve_bank, "list_files": list_files, "create_request": create_request,
            "create_batch": create_batch, "set_questions": set_questions}


def bank_file(path: str, layout: str, files: list) -> str:
    """
    The question's file in the bank (relative to its root folder, as the batch's EDIT path takes it) for the run's
    path, or "" when main has none. The run's path drops ".xml", and in the native layout a question in its own
    folder ("Unit/q/q.xml") and a lone file ("Unit/q.xml") both read "Unit/q": main's list says which it is.
    """
    on_main = {f.replace("\\", "/") for f in files}
    leaf = path.rsplit("/", 1)[-1]
    candidates = [f"{path}/{leaf}.xml", f"{path}.xml"] if layout != "gitsync" else [f"{path}.xml"]
    return next((c for c in candidates if c in on_main), "")


def _question_entry(item: dict, run: str, file: str = "") -> dict:
    """One question of the batch, in agents/batch.py's set_questions shape; its body is the sub-issue's text."""
    if item["kind"] == "change":
        body = "\n".join([f"Change the question `{file}`. The analysis `{run}` found, and the person chose to fix:",
                          *[f"- {w}" for w in item["what"]]])
        return {"title": item["title"], "body": _fits(body, f"More in the analysis `{run}`."), "mode": "EDIT",
                "path": file}
    lines = [f"A new question the set is missing (from the analysis `{run}`):", "", item["request"]]
    if item["why"]:
        lines += ["", f"Why: {item['why']}"]
    if item["similar"]:
        lines += ["", "Similar questions already in a bank, to start from if one fits: " + "; ".join(item["similar"])]
    return {"title": item["title"], "body": "\n".join(lines), "mode": "NEW", "path": ""}


def _said(bank_name: str, issue: int, count: int, again: bool = False) -> str:
    """What to tell the person next: where the batch is, and that its Start makes the rest."""
    first = (f"Already handed over: request #{issue} on {bank_name}." if again else
             f"Request #{issue} is on {bank_name}, with its batch of {count} questions, not started yet.")
    return (f"{first} Pressing Start on the batch files a sub-issue for each question and starts its Planner. "
            f"In the app: the batch's page, /banks/{quote(bank_name)}/requests/{issue}/batch. "
            f"In Claude Code: the stacker skill's `batch` with action open, bank \"{bank_name}\", issue {issue}.")


def _save(folder: str, record: dict) -> None:
    with open(os.path.join(folder, HANDOVER_FILE), "w", encoding="utf-8", newline="\n") as f:
        json.dump(record, f, ensure_ascii=False, indent=1)


def hand_over(run: str, home: Optional[str] = None, **seams) -> dict:
    """
    ONLY when the person said "Start fixing". Files the request issue on the bank with the preview's text, makes its
    batch and sets the batch's questions from fix_items (a change names its question's file; a new one carries the
    request as its text). The batch stays in draft: its Start makes the sub-issues, the drafts and the Planners.
    Returns {"issue", "batch", "said"}. Refused (AnalyzeError, a ValueError) when can_hand_over says no, when nothing
    is chosen, or when a question to change isn't on the bank's main branch, all checked before anything is filed.
    Kept in handover.json as it goes (the issue the moment it exists), so a second call, or one after a failure,
    never files a second issue. `seams`: resolve_bank, list_files, create_request, create_batch, set_questions.
    """
    calls = {**_default_seams(), **seams}
    folder, info = _load(run, home)
    record = _read_json(os.path.join(folder, HANDOVER_FILE), {})
    if record.get("done"):
        return {"issue": record["issue"], "batch": record["batch"],
                "said": _said(record["bank"], record["issue"], record.get("count", 0), again=True)}
    why_not = can_hand_over(info)
    if why_not:
        raise AnalyzeError(why_not)
    title, body, items, _ = _request(run, home)
    if not items:
        raise AnalyzeError("Nothing is chosen for the batch: decide \"batch\" on a finding or a gap first.")
    bank = calls["resolve_bank"](info["name"])
    # Every question to change is found on the bank's main before anything is filed: a question moved or deleted
    # since the analysis would otherwise fail the batch's list after the request is already on GitHub.
    files, missing = {}, []
    if any(i["kind"] == "change" for i in items):
        on_main = list(calls["list_files"](bank))
        for item in items:
            if item["kind"] == "change":
                files[item["path"]] = bank_file(item["path"], bank.layout, on_main)
                if not files[item["path"]]:
                    missing.append(item["path"])
    if missing:
        raise AnalyzeError(f"Not on {bank.name}'s main branch any more: {', '.join(missing)}. Analyse again, or "
                           f"decide something else for them.")
    if not record.get("issue"):
        # The preview showed the list whole; the issue keeps what fits, and every question's own text is whole.
        filed = _fits(body, f"The list goes on: {len(items)} questions in all, each in the batch with its own text.")
        issue = int(calls["create_request"](bank, title, filed))
        record = {"bank": bank.name, "issue": issue, "at": datetime.datetime.now().isoformat(timespec="seconds")}
        _save(folder, record)
    if not record.get("batch"):
        record["batch"] = calls["create_batch"](bank.name, record["issue"]).id
        _save(folder, record)
    questions = [_question_entry(item, run, files.get(item.get("path", ""), "")) for item in items]
    calls["set_questions"](record["batch"], questions)
    record.update({"done": True, "count": len(questions)})
    _save(folder, record)
    return {"issue": record["issue"], "batch": record["batch"], "said": _said(bank.name, record["issue"], len(questions))}
