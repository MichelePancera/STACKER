"""
A bank's requests and drafts, as the web app shows them (issue #5, 2026-10-12).

A REQUEST is one of the bank repo's GitHub issues ("We need 5 questions on
eigenvalues"); a DRAFT is an open pull request: a branch with work on a
question that isn't in the bank yet. Michele (2026-10-12): the issue side of
GitHub, inside our interface, conveniently, so the interface itself enables
teamwork: who is assigned, sub-issues, and issues tied to the questions and
branches made for them. Plan: docs/webapp_plan.md §3.1 and "Shared work".

THE TIE BETWEEN A REQUEST AND ITS DRAFTS is the line every draft's PR body
ends with, "Closes #N." or "Part of #N." (agents/question_bank.py's
push_and_open_pr), the same tie view_issue() reads. A draft started from a
request here goes through the same code as one the Concierge starts
(agents/planned_authoring.py's reserve_branch_for_issue), so the two are
the same thing. Once a draft is merged, the question's own metadata still
names its request (parse_issue_ref).

"WHO IS WORKING ON IT" is GitHub's own assignee field, a soft flag, never a
lock. A draft with no assignee falls back to whoever opened its PR: every
draft made before this module existed has none.

Every call goes through question_bank._run, the one door to git and gh, so
the stand-in server and the tests can answer in GitHub's place. Nothing here
creates, assigns or closes anything unless the person pressed the button
that says so (standing rule, 2026-09-29).
"""

import copy
import json
import re
import threading
from typing import Optional

from agents import question_bank
from agents.question_metadata import parse_issue_ref

_ISSUE_FIELDS = ("number,title,url,state,stateReason,author,assignees,createdAt,updatedAt,closedAt,"
                 "parent,subIssuesSummary")
_PR_FIELDS = "number,title,url,headRefName,body,author,assignees,createdAt,updatedAt"
# The closing line push_and_open_pr() writes, with the request's number.
_TIE = re.compile(r"\b(Closes|Part of) #(\d+)\.")
_LIST_LIMIT = "200"


def _gh(bank, args: list) -> str:
    return question_bank._run(["gh", *args], cwd=bank.path)


def _login(person: Optional[dict]) -> str:
    return (person or {}).get("login") or ""


def _logins(people: Optional[list]) -> list:
    return [login for login in (_login(p) for p in people or []) if login]


def request_ties(pr_body: str) -> list:
    """[(request number, closes on merge)] a draft's PR body names, in order, each once."""
    seen, ties = set(), []
    for word, number in _TIE.findall(pr_body or ""):
        if int(number) not in seen:
            seen.add(int(number))
            ties.append((int(number), word == "Closes"))
    return ties


def draft_from_pr(pr: dict, questions: list) -> dict:
    """One open PR as the Drafts tab lists it. `questions`: the question paths its branch changes."""
    assignees = _logins(pr.get("assignees"))
    return {
        "branch": pr.get("headRefName", ""),
        "number": pr.get("number"),
        "title": pr.get("title", ""),
        "url": pr.get("url", ""),
        "opened_by": _login(pr.get("author")),
        # Who opened the draft, by the name the UI restructure's contract gives it (2026-10-30):
        # "yours" is a draft you opened or are on (docs/ui_restructure.md §2.2).
        "author": _login(pr.get("author")),
        "assignees": assignees,
        # The soft "who is working on it": the assignees, else whoever opened it.
        "working": assignees or ([_login(pr.get("author"))] if _login(pr.get("author")) else []),
        # Whose assistant is writing it right now, on whichever computer (agents/draft_mark.py), "" for nobody's.
        "writing": _writing(pr.get("body", "")),
        "since": pr.get("createdAt", ""),
        "updated": pr.get("updatedAt", ""),
        "questions": list(questions),
        "requests": [{"number": n, "closes": closes} for n, closes in request_ties(pr.get("body", ""))],
    }


def _writing(body: str) -> str:
    from agents.draft_mark import holder
    held = holder(body or "")
    return held[0] if held else ""


def request_from_issue(issue: dict, drafts: list) -> dict:
    """One issue as the Requests tab lists it, with the drafts that name it."""
    summary = issue.get("subIssuesSummary") or {}
    parent = issue.get("parent") or None
    number = issue.get("number")
    return {
        "number": number,
        "title": issue.get("title", ""),
        "url": issue.get("url", ""),
        "state": (issue.get("state") or "OPEN").upper(),
        "state_reason": issue.get("stateReason") or "",
        "opened_by": _login(issue.get("author")),
        "opened": issue.get("createdAt", ""),
        "updated": issue.get("updatedAt", ""),
        "closed": issue.get("closedAt") or "",
        "assignees": _logins(issue.get("assignees")),
        "parent": {"number": parent.get("number"), "title": parent.get("title", "")} if parent else None,
        "sub_total": summary.get("total", 0) or 0,
        "sub_done": summary.get("completed", 0) or 0,
        # Each draft with who opened it, the issues it names, what it holds and its quiz, as the drafts list
        # has them: the issue's page offers Add to bank only on a draft with something to add (saying which
        # issue it closes), and opens a quiz draft's own page.
        "drafts": [{"branch": d["branch"], "number": d["number"], "url": d["url"], "questions": d["questions"],
                    "titles": d.get("titles", {}), "working": d["working"], "writing": d.get("writing", ""),
                    "stage": d.get("stage", ""),
                    "author": d.get("author", ""),
                    "requests": d["requests"], "holds": d.get("holds", []), "quiz": d.get("quiz", "")}
                   for d in drafts if any(r["number"] == number for r in d["requests"])],
    }


# --- Reading ----------------------------------------------------------------------------------


def open_prs(bank) -> list:
    """The bank's open pull requests, as gh gives them (one call)."""
    raw = _gh(bank, ["pr", "list", "--state", "open", "--limit", _LIST_LIMIT, "--json", _PR_FIELDS])
    return json.loads(raw) if raw else []


def list_drafts(bank, questions_by_branch: dict) -> list:
    """
    Every open draft, newest first. `questions_by_branch`: {branch: [question
    paths it changes]}, which the caller has already worked out locally
    (agents/app_service.py's BankBrowser), so this costs one GitHub call.
    Each draft also carries `titles`, {path: the question's name as the draft
    has it}: a new question isn't in the bank's list yet, so the page would
    otherwise show only its file name. And `holds` (draft_holds): what it
    would add to the bank; and `quiz` (draft_quiz): the file name (stem) of
    the quiz a quiz draft changes, "" on any other draft, so "Finish it" and
    "Open the quiz" go straight to the quiz's page. All read from the local
    copy, no GitHub (_draft_details).

    SPEED (2026-11-10, Michele: a question's preview took 70 s, In progress
    and Issues "load each time"): those details cost 5-8 git calls a draft,
    about 19 s for a bank with 30 open drafts, on every read, and several
    pages read the list at once (Questions, In progress, Issues, each
    question's page twice), each slowing the others down and holding one of
    the browser's few connections meanwhile. Now each draft's details are
    kept under its commit and main's, and one reading at a time works them
    out per bank, so after the first read the list costs the GitHub call.
    """
    prs = open_prs(bank)
    with _reading_lock(bank.path):
        commits = question_bank.remote_branch_commits(bank.path) if prs else {}

        def read(pr: dict) -> dict:
            draft = draft_from_pr(pr, questions_by_branch.get(pr.get("headRefName", ""), []))
            draft.update(_draft_details(bank, draft["branch"], draft["questions"], commits))
            return draft
        drafts = question_bank.at_once(read, prs)
    return sorted(drafts, key=lambda d: d["since"], reverse=True)


# A draft's details (_draft_details), kept by what they are read from: the bank's copy, its layout, the
# branch, the questions it changes, and the commits of the branch and of main. Any change to the draft
# or to main is a new commit, so a kept answer is never out of date. Shared by every page and person
# on this server; past the limit, all are forgotten at once (they are cheap to read again one by one).
_KEPT_DETAILS = 2000
_details_kept: dict = {}
_details_lock = threading.Lock()   # guards _details_kept and _reading_locks
_reading_locks: dict = {}          # bank path -> the lock one reading of its drafts holds


def _reading_lock(bank_path: str) -> threading.Lock:
    """The lock for reading one bank's drafts: a second reading waits, then finds the details kept."""
    with _details_lock:
        return _reading_locks.setdefault(bank_path, threading.Lock())


def _draft_details(bank, branch: str, questions: list, commits: dict) -> dict:
    """
    What the drafts list says about one draft beyond its pull request:
    `titles`, `holds`, `quiz` and `stage` (see list_drafts), read from the
    local copy. Kept under the draft's commit and main's (see _details_kept);
    a branch this copy hasn't downloaded yet is read every time, never kept.
    """
    main, head = commits.get("main"), commits.get(branch)
    key = (bank.path, bank.layout, branch, tuple(questions), main, head) if main and head else None
    if key is not None:
        with _details_lock:
            kept = _details_kept.get(key)
        if kept is not None:
            return copy.deepcopy(kept)
    changed = _changed_on_branch(bank, branch)
    details = {
        "titles": {path: _title_on_branch(bank, branch, path) for path in questions},
        "holds": draft_holds(bank, branch, questions, changed=changed),
        "quiz": draft_quiz(bank, branch, changed=changed),
        "stage": draft_stage(bank, branch, questions, changed=changed),
    }
    if key is not None and changed is not None:   # a diff that couldn't be read is never kept
        with _details_lock:
            if len(_details_kept) >= _KEPT_DETAILS:
                _details_kept.clear()
            _details_kept[key] = copy.deepcopy(details)
    return details


# Where a draft stands, from its questions' history on the branch (team run 4, 2026-11-01: "'…'s assistant
# is writing it' gave no clear signal of when a draft was truly ready to review"; and a fix asked for was
# lost when the old version was added). The worst of its questions':
#   "changes_asked": a review sent it back after its newest build, and the new version isn't built yet;
#   "failed": its newest build didn't pass STACK's checks;
#   "ready": its newest build passed, ready for a review;
#   "": not built yet (only a plan, or nothing), or its history can't be read here.
STAGES = ("changes_asked", "failed", "ready")


def stage_from_history(metadata: str) -> str:
    """The stage one question's history says (see STAGES)."""
    from agents.question_metadata import _split_entries
    built, sent_back = -1, -1
    passed = False
    for index, entry in enumerate(_split_entries(metadata or "")):
        if "STACK API check: PASSED" in entry:
            built, passed = index, True
        elif "STACK API check: did NOT pass" in entry:
            built, passed = index, False
        elif "Review decision: REJECT" in entry:
            sent_back = index
    if sent_back > built:  # sent back after its newest build (or before any build)
        return "changes_asked"
    if built < 0:
        return ""
    return "ready" if passed else "failed"


def draft_stage(bank, branch: str, questions: list, changed: Optional[set] = None) -> str:
    """The draft's stage (STAGES): the worst of its questions' that the branch changes."""
    if changed is None:
        changed = _changed_on_branch(bank, branch)
    if not changed:
        return ""
    root = question_bank._layout_for(bank.layout).root_folder
    found = []
    for path in questions:
        log = f"{root}/{question_bank._logs_path_for(path)}"
        if log not in changed:
            continue
        try:
            found.append(stage_from_history(question_bank._read_blob_at_rev(f"origin/{branch}", log, bank.path)))
        except (RuntimeError, ValueError):
            continue
    return next((stage for stage in STAGES if stage in found), "")


# What a draft can hold, in the order `holds` lists them (the UI restructure's contract, 2026-10-30).
HOLDS = ("questions", "plan", "quiz", "rules")


def _changed_on_branch(bank, branch: str) -> Optional[set]:
    """The files the draft on `branch` changes against the bank's main (one local git diff); None when it can't be read here."""
    try:
        return set(question_bank._run(
            ["git", "diff", "--name-only", f"origin/main...origin/{branch}"], cwd=bank.path).splitlines())
    except RuntimeError:
        return None


def draft_quiz(bank, branch: str, changed: Optional[set] = None) -> str:
    """
    The file name (stem) of the quiz the draft on `branch` changes, "" when it
    changes none. A quiz's own draft branch is named after its stem
    (agents/quiz.py's draft_branch), so that stem wins when the branch changes
    several; else the first by name. `changed`: the branch's changed files,
    when the caller already has them (list_drafts reads them once per draft).
    """
    from agents.quiz import draft_branch, quizzes_folder

    if changed is None:
        changed = _changed_on_branch(bank, branch)
    folder = quizzes_folder(bank.layout) + "/"
    # quizzes/<stem>/<stem>_quiz.json and its settings file: the stem is the folder.
    stems = sorted({file[len(folder):].split("/", 1)[0] for file in changed or ()
                    if file.startswith(folder) and "/" in file[len(folder):]})
    own = [stem for stem in stems if draft_branch(stem) == branch]
    return (own or stems or [""])[0]


def draft_holds(bank, branch: str, questions: list, changed: Optional[set] = None) -> list:
    """
    What the draft on `branch` would change in the bank, among HOLDS:
    "questions" when a question's text differs from the bank's and isn't
    empty; "plan" when a question's plan was written on it (not the
    placeholder a new question starts with); "quiz" when it changes a quiz;
    "rules" when it changes the bank's rules (agents/rules.py's proposal).
    So ["plan"] alone is a draft with only a plan so far: the question isn't
    written yet, and there is nothing to add to the bank (the walk of
    2026-10-30). One local git diff, then a read of each changed file; [] when
    the branch can't be read here (not downloaded yet). `changed`: the
    branch's changed files, when the caller already has them.
    """
    from agents.question_plan import is_placeholder_plan
    from agents.quiz import quizzes_folder
    from agents.rules import BANK_RULES_FILE

    if changed is None:
        changed = _changed_on_branch(bank, branch)
    if changed is None:
        return []
    root = question_bank._layout_for(bank.layout).root_folder
    holds = set()
    for path in questions:
        for kind, file in (("questions", path), ("plan", question_bank._description_path_for(path))):
            if f"{root}/{file}" not in changed:
                continue
            try:
                text = question_bank._read_blob_at_rev(f"origin/{branch}", f"{root}/{file}", bank.path)
            except RuntimeError:
                continue  # deleted on the branch: nothing of it to add
            if text.strip() and not (kind == "plan" and is_placeholder_plan(text)):
                holds.add(kind)
    if any(file.startswith(quizzes_folder(bank.layout) + "/") for file in changed):
        holds.add("quiz")
    if BANK_RULES_FILE in changed:
        holds.add("rules")
    return [kind for kind in HOLDS if kind in holds]


def _title_on_branch(bank, branch: str, path: str) -> str:
    """The question's <name> on the draft's branch, "" when it has none yet (an empty new question) or can't be read."""
    from agents.preview_service import question_title

    try:
        xml = question_bank.read_question_file_at_commit(f"origin/{branch}", path, bank_root=bank.path, layout=bank.layout)
        return question_title(xml) if xml.strip() else ""
    except (ValueError, RuntimeError):
        return ""


def list_requests(bank, drafts: list, state: str = "open") -> list:
    """The bank's requests ("open" or "closed"), newest first, each with the drafts that name it."""
    if state not in ("open", "closed"):
        raise ValueError(f"An issue is open or closed, not {state!r}.")
    raw = _gh(bank, ["issue", "list", "--state", state, "--limit", _LIST_LIMIT, "--json", _ISSUE_FIELDS])
    issues = json.loads(raw) if raw else []
    requests = [request_from_issue(issue, drafts) for issue in issues]
    return sorted(requests, key=lambda r: r["opened"], reverse=True)


def read_request(bank, number: int, drafts: list) -> dict:
    """One request in full: its text, sub-requests, comments, and the drafts that name it."""
    raw = _gh(bank, ["issue", "view", str(number), "--json", _ISSUE_FIELDS + ",body,subIssues,comments"])
    issue = json.loads(raw)
    request = request_from_issue(issue, drafts)
    request["body"] = issue.get("body") or ""
    request["sub_requests"] = [
        {"number": node.get("number"), "title": node.get("title", ""), "state": (node.get("state") or "").upper()}
        for node in ((issue.get("subIssues") or {}).get("nodes") or [])
    ]
    request["comments"] = [
        {"by": _login(c.get("author")), "at": c.get("createdAt", ""), "body": c.get("body") or ""}
        for c in issue.get("comments") or []
    ]
    return request


def question_requests(bank, relative_path: str, drafts: list) -> list:
    """
    The request numbers a question belongs to: the one its metadata on main
    names (work already in the bank), then those its open drafts name.
    """
    numbers = []
    ref = parse_issue_ref(question_bank.read_question_metadata(relative_path, bank_root=bank.path, layout=bank.layout))
    if ref.lstrip("#").isdigit():
        numbers.append(int(ref.lstrip("#")))
    for draft in drafts:
        if relative_path in draft["questions"]:
            numbers += [r["number"] for r in draft["requests"] if r["number"] not in numbers]
    return numbers


def who_am_i(bank) -> str:
    """The GitHub login this app acts as (the person's own gh login)."""
    return _gh(bank, ["api", "user", "--jq", ".login"]).strip()


def assignable_people(bank) -> list:
    """Everyone GitHub lets this bank's issues be assigned to, by login."""
    raw = _gh(bank, ["api", "repos/{owner}/{repo}/assignees", "--paginate", "--jq", ".[].login"])
    return sorted({line.strip() for line in raw.splitlines() if line.strip()}, key=str.lower)


# --- Writing: each only when the person pressed the button that says so -----------------------


def create_request(bank, title: str, body: str, parent: Optional[int] = None) -> int:
    """A new request (a sub-request of `parent` when given). Returns its number."""
    if not title.strip():
        raise ValueError("Say what's needed in a line first.")
    return question_bank.create_issue(title.strip(), body.strip(), parent=parent, bank_root=bank.path)


def comment_on_request(bank, number: int, body: str) -> None:
    if not body.strip():
        raise ValueError("Write the comment first.")
    question_bank.edit_issue(number, bank_root=bank.path, comment=body.strip())


def edit_request(bank, number: int, title: Optional[str] = None, body: Optional[str] = None) -> None:
    if title is not None and not title.strip():
        raise ValueError("An issue needs a title.")
    question_bank.edit_issue(number, bank_root=bank.path, title=title.strip() if title is not None else None,
                             body=body)


def set_request_state(bank, number: int, open_it: bool, reason: str = "completed") -> None:
    """Close (as "completed" or "not planned") or reopen a request."""
    if not open_it and reason not in ("completed", "not planned"):
        raise ValueError(f"An issue is closed as completed or not planned, not {reason!r}.")
    question_bank.edit_issue(number, bank_root=bank.path, state="OPEN" if open_it else "CLOSED",
                             close_reason=None if open_it else reason)


# GitHub's refusal when the person isn't one of the repo's admins (only they may delete an issue).
_NOT_ADMIN = re.compile(r"admin|permission|not authori[sz]ed|forbidden|must have", re.IGNORECASE)


def delete_request(bank, number: int) -> None:
    """
    Delete a request for good (Michele, 2026-12-03: from the Issues list, without opening it).
    GitHub lets only the repo's admins do it; anyone else is told, in words, to close it instead.
    """
    try:
        _gh(bank, ["issue", "delete", str(number), "--yes"])
    except RuntimeError as exc:
        if _NOT_ADMIN.search(str(exc)):
            raise ValueError(f"GitHub lets only the bank's admins delete an issue, so #{number} is still there. "
                             "Close it as not planned instead.") from exc
        raise


def discard_draft(bank, branch: str) -> list:
    """
    Throw a draft away (Michele, 2026-12-03: from In progress): its pull request closed
    unmerged, its branch deleted (question_bank.discard_draft). Answers what was left, in words.
    """
    return question_bank.discard_draft(branch, bank_root=bank.path)


def assign_request(bank, number: int, add: list = (), remove: list = ()) -> None:
    """Add and remove assignees on a request ("@me" is the person themselves)."""
    _assign(bank, ["issue", "edit", str(number)], add, remove)


def assign_work(bank, number: int, add: list = (), remove: list = ()) -> list:
    """
    Assign an issue and the open drafts that answer it (issue #39, the blind team: the coordinator
    split the work, and every draft still said she was on it, since her batch had opened them all).
    Answers the drafts' branches it assigned too. ("@me" is the person themselves.)
    """
    assign_request(bank, number, add, remove)
    branches = [pr.get("headRefName", "") for pr in open_prs(bank)
                if any(n == number for n, _ in request_ties(pr.get("body", "")))]
    for branch in branches:
        assign_draft(bank, branch, add, remove)
    return branches


def assign_draft(bank, branch: str, add: list = (), remove: list = ()) -> None:
    """Add and remove assignees on a draft's pull request."""
    _assign(bank, ["pr", "edit", branch], add, remove)


def _assign(bank, command: list, add, remove) -> None:
    args = list(command)
    if add:
        args += ["--add-assignee", ",".join(add)]
    if remove:
        args += ["--remove-assignee", ",".join(remove)]
    if len(args) > len(command):
        _gh(bank, args)


def start_working(bank, number: int, mode: str, path: str, closes: bool) -> dict:
    """
    "Start working on this" on a request: the person is assigned on GitHub,
    then the draft is made now, a branch and a PR whose body ties it to the
    request ("Closes #N." when `closes`, else "Part of #N."), and the person
    is assigned on that PR too, so the Drafts tab shows them. `mode` "NEW"
    makes an empty question at `path`; "EDIT" reserves the existing one.
    Returns {"branch", "path"}. Raises ValueError for a path that can't be
    used, RuntimeError when GitHub or git fails; assigning comes first, so a
    failed draft leaves the person assigned and says so.
    """
    from agents.planned_authoring import BranchSkipped, reserve_branch_for_issue

    if mode not in ("NEW", "EDIT"):
        raise ValueError(f"A draft is a new question or an edit, not {mode!r}.")
    assign_request(bank, number, add=["@me"])
    try:
        branch, path_used = reserve_branch_for_issue(bank, number, mode, path, closes)
    except BranchSkipped as exc:
        raise ValueError(f"Couldn't make the draft: {exc}. You're assigned to the issue.") from exc
    assign_draft(bank, branch, add=["@me"])
    return {"branch": branch, "path": path_used}
