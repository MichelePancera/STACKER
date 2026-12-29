"""
What GitHub does for a bank, done on this computer (2026-12-29): the pull requests, issues and merges of a bank
that has no GitHub.

WHY. A bank's drafts are branches with a pull request, its wishes are issues: that is GitHub's work, so until now
nobody could even look at a question before making a GitHub account and signing in. A bank ON THIS COMPUTER
(agents/computer_banks.py) is an ordinary git copy whose `origin` is a bare repository beside it, on this disk; git
does everything as it does with GitHub (commits, pushes, the merge into main), and LocalGitHub answers the `gh`
commands agents/question_bank.py, bank_requests.py, quiz.py, rules.py and the others run, with what it knows kept in
one file beside that repository. No other code knows the difference: question_bank._run is the one door every gh
call goes through, and it asks for_bank() first.

The class was the browser tests' stand-in GitHub (webapp/server/standin.py, 2026-10-07), which has carried every
page of the app for months: moved here, and the stand-in is now one use of it.

Other options considered: a bank with no pull requests at all, each caller asking "is there a GitHub?" (some forty
places, and drafts would need a second design); a small forge as a program of its own (Forgejo: another 100 MB and
another thing that can fail to start).
"""

import contextlib
import json
import os
import re
import shutil
import stat
import tempfile
import threading
import time
from typing import Callable, Optional

# The folder holding the banks kept on this computer only (webapp/server/desktop.py sets it). Unset: there are none,
# and nothing here is asked.
HOME_ENV = "COMPUTER_BANKS_DIR"
ORIGIN_FOLDER = "origin.git"     # <home>/<bank>/origin.git: the bare repository the bank's copy pushes to
STATE_FILE = "github.json"       # beside it: the bank's pull requests and issues

_CLOSES = re.compile(r"\bCloses #(\d+)")   # agents/bank_requests.py's _TIE, the half that closes

_forges: dict = {}               # the origin's folder -> its LocalGitHub, one per bank in this process
_forges_lock = threading.Lock()


def home() -> str:
    folder = (os.environ.get(HOME_ENV) or "").strip()
    return os.path.normcase(os.path.normpath(folder)) if folder else ""


def is_ours(origin: str) -> bool:
    """Whether a git address is one of the repositories kept here."""
    here = home()
    return bool(here and origin) and os.path.normcase(os.path.normpath(origin)).startswith(here + os.sep)


def for_bank(cwd: str, real: Callable) -> "Optional[LocalGitHub]":
    """The GitHub of the bank whose copy (or draft's folder) `cwd` is, when that bank is on this computer only; else None."""
    if not home():
        return None
    try:
        origin = LocalGitHub._origin(cwd, real)
    except RuntimeError:
        return None
    if not is_ours(origin):
        return None
    with _forges_lock:
        if origin not in _forges:
            folder = os.path.dirname(origin)
            _forges[origin] = LocalGitHub(folder, shared_file=os.path.join(folder, STATE_FILE))
        return _forges[origin]


def _remove(folder: str) -> None:
    """Delete a folder, git's read-only files included."""
    def writable_then_again(function, path, _error):
        os.chmod(path, stat.S_IWRITE)
        function(path)

    with contextlib.suppress(OSError):
        shutil.rmtree(folder, onexc=writable_then_again)


def _flag(args: list, name: str) -> str:
    """The value after `name` in a command's arguments, or ""."""
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else ""


# --- A file several servers share (the team stand-in, 2026-10-31) ------------------------------------


@contextlib.contextmanager
def held_file_lock(path: str, timeout_seconds: float = 60.0):
    """
    Hold `path` locked until the block ends, against every other process and every other
    open of it in this one. It is the system's own lock on the file's first byte, not "the
    file exists": the system lets go of it when the process holding it ends, so a server
    killed in the middle of a command never leaves the others locked out. Still held by
    someone else after `timeout_seconds`: RuntimeError.
    """
    deadline = time.monotonic() + timeout_seconds
    with open(path, "a+b") as handle:
        while not _try_lock(handle):
            if time.monotonic() >= deadline:
                raise RuntimeError(f"{path} is locked by another server (waited {timeout_seconds:.0f} s).")
            time.sleep(0.02)
        try:
            yield
        finally:
            _unlock(handle)


def _try_lock(handle) -> bool:
    """Lock the file's first byte if nobody holds it; False if somebody does."""
    handle.seek(0)
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _unlock(handle) -> None:
    handle.seek(0)
    if os.name == "nt":
        import msvcrt
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _write_whole(path: str, text: str) -> None:
    """
    Replace `path` with `text` in one step (written beside it, then swapped in), so a server
    stopped halfway leaves the old file, never half a file. Windows can refuse the swap for a
    moment while another program (an antivirus) has the file open: retried briefly.
    """
    beside = path + ".new"
    with open(beside, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    for _ in range(50):
        try:
            os.replace(beside, path)
            return
        except PermissionError:
            time.sleep(0.02)
    os.replace(beside, path)


class LocalGitHub:
    """
    Answers the `gh pr` commands agents/question_bank.py runs (create, list,
    view, edit, merge, close), the `gh issue` commands agents/bank_requests.py
    runs, and `gh api` for who you are and who can be assigned, per bank (its
    origin's folder). A merge is a real merge commit pushed to the bank's
    origin, the branch then deleted there, as `gh pr merge --merge
    --delete-branch` does on GitHub.

    KEPT, given `shared_file`, in that file: read before and written after
    every command under a lock that holds across processes (held_file_lock),
    so two windows, or the team stand-in's servers, see one GitHub. Without
    it, in memory. `me` is who this computer's person is (`gh api user`, the
    author of what they open, "@me"), `people` who can be assigned.
    """

    # Who the person is, and who can be assigned (an instance given `me` and `people` has its own instead).
    ME = "you"
    PEOPLE = ("you",)
    ADMIN = True  # may delete an issue; a test can say not
    # A pull request's or an issue's address ends in its number, which the code reads. It is no web address
    # (the pages draw no link for one that isn't: webapp/web/src/work/parts.tsx).
    PAGES = "this-computer:"

    def __init__(self, folder: str, shared_file: str = "", me: str = "", people: tuple = ()):
        # Only banks under the stand-in's own folder: anything else is refused, so it
        # can never act on a real bank, whatever calls it.
        self.folder = os.path.normcase(os.path.normpath(folder))
        self.prs = {}          # (origin folder, branch) -> the pull request's fields
        self.issues = {}       # (origin folder, number) -> the issue's fields (issue #5, 2026-10-12)
        self.lock = threading.Lock()
        self.count = 0         # issues and pull requests share their numbers, as on GitHub
        self.shared_file = shared_file
        if me:
            self.ME = me
        if people:
            self.PEOPLE = tuple(people)

    @contextlib.contextmanager
    def _held(self):
        """
        The issues and pull requests, held for one command: this process's lock; and when
        they are shared, also the file's lock across every server of the team, with the
        state read fresh before the command and written back after it if it changed, so no
        server works on a stale copy and no two writers lose each other's change.
        """
        with self.lock:
            if not self.shared_file:
                yield
                return
            with held_file_lock(self.shared_file + ".lock"):
                self._load_shared()
                before = self._shared_text()
                try:
                    yield
                finally:
                    # Written even after an error, as the in-memory state keeps what a failed command changed.
                    after = self._shared_text()
                    if after != before:
                        _write_whole(self.shared_file, after)

    def _load_shared(self) -> None:
        try:
            with open(self.shared_file, encoding="utf-8") as f:
                state = json.loads(f.read() or "{}")
        except FileNotFoundError:
            state = {}
        self.count = state.get("count", 0)
        self.issues = {(self._from_shared(e["origin"]), e["issue"]["number"]): e["issue"]
                       for e in state.get("issues", [])}
        self.prs = {(self._from_shared(e["origin"]), e["pr"]["headRefName"]): e["pr"] for e in state.get("prs", [])}

    def _shared_text(self) -> str:
        # Each origin relative to the folder: the shared file names no path outside it.
        return json.dumps({
            "count": self.count,
            "issues": [{"origin": self._to_shared(o), "issue": i} for (o, _), i in self.issues.items()],
            "prs": [{"origin": self._to_shared(o), "pr": p} for (o, _), p in self.prs.items()],
        }, indent=1, ensure_ascii=False)

    def _to_shared(self, origin: str) -> str:
        return os.path.relpath(origin, self.folder).replace(os.sep, "/")

    def _from_shared(self, relative: str) -> str:
        return os.path.normcase(os.path.normpath(os.path.join(self.folder, relative)))

    @staticmethod
    def _now() -> str:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def _person(self, login: str) -> dict:
        return {"login": self.ME if login == "@me" else login}

    def seed_issue(self, bank_path: str, title: str, body: str = "", parent: int = None, by: str = "anna-standin",
                   assignees: tuple = (), opened: str = "") -> int:
        """A request already on the stand-in bank at `bank_path` when the server starts. Returns its number."""
        from agents import question_bank

        origin = self._origin(bank_path, question_bank._run)
        with self._held():
            number = self._new_issue(origin, title, body, parent, by)
            issue = self.issues[(origin, number)]
            issue["assignees"] = [self._person(a) for a in assignees]
            if opened:
                issue["createdAt"] = issue["updatedAt"] = opened
            return number

    def seed_pr(self, bank_path: str, branch: str, title: str, body: str = "", by: str = "", opened: str = "") -> int:
        """
        A pull request already open on the stand-in bank at `bank_path` (its branch already pushed),
        opened by `by` (you when not given). Returns its number.
        """
        from agents import question_bank

        origin = self._origin(bank_path, question_bank._run)
        with self._held():
            self.count += 1
            when = opened or self._now()
            self.prs[(origin, branch)] = {"number": self.count, "headRefName": branch, "title": title, "body": body,
                                          "url": f"{self.PAGES}/pull/{self.count}", "state": "OPEN",
                                          "author": {"login": by or self.ME}, "assignees": [], "createdAt": when,
                                          "updatedAt": when}
            return self.count

    def _new_issue(self, origin: str, title: str, body: str, parent, by: str) -> int:
        if parent is not None and (origin, int(parent)) not in self.issues:
            raise RuntimeError(f"could not find issue #{parent}")
        self.count += 1
        now = self._now()
        self.issues[(origin, self.count)] = {
            "number": self.count, "title": title, "body": body, "state": "OPEN", "stateReason": "",
            "url": f"{self.PAGES}/issues/{self.count}", "author": {"login": by},
            "assignees": [], "createdAt": now, "updatedAt": now, "closedAt": None,
            "parent": int(parent) if parent is not None else None, "comments": [],
        }
        return self.count

    def _issue_fields(self, origin: str, issue: dict, fields: list) -> dict:
        """The issue as `gh issue ... --json fields` prints it: the parent and sub-issues worked out as GitHub does."""
        def brief(number):
            other = self.issues[(origin, number)]
            return {"number": number, "title": other["title"], "state": other["state"], "url": other["url"]}

        subs = [n for (o, n), i in self.issues.items() if o == origin and i["parent"] == issue["number"]]
        shown = dict(issue, parent=brief(issue["parent"]) if issue["parent"] else None,
                     subIssues={"nodes": [brief(n) for n in subs], "totalCount": len(subs)},
                     subIssuesSummary={"total": len(subs), "completed": sum(
                         self.issues[(origin, n)]["state"] == "CLOSED" for n in subs)})
        return {f: shown.get(f) for f in fields}

    def _issue_as_html(self, origin: str, path: str) -> str:
        """An issue, or its comments, as the API gives them with GitHub's HTML: here the text itself, which holds no picture."""
        number, _, rest = path.partition("/issues/")[2].partition("/")
        issue = self.issues.get((origin, int(number) if number.isdigit() else -1))
        if issue is None:
            raise RuntimeError(f"Not Found: {path}")
        if rest.startswith("comments"):
            return json.dumps([{"body_html": c["body"]} for c in issue["comments"]])
        return json.dumps({"body_html": issue["body"]})

    def _assignees(self, current: list, args: list) -> list:
        """The assignees after an edit's --add-assignee / --remove-assignee (comma-separated, "@me" allowed)."""
        logins = [p["login"] for p in current]
        for login in filter(None, _flag(args, "--add-assignee").split(",")):
            login = self._person(login)["login"]
            if login not in self.PEOPLE:
                raise RuntimeError(f"'{login}' not found")
            if login not in logins:
                logins.append(login)
        removed = {self._person(login)["login"] for login in _flag(args, "--remove-assignee").split(",") if login}
        return [{"login": login} for login in logins if login not in removed]

    def _answer_issue(self, args: list, origin: str, fields: list) -> str:
        """`gh issue <create|list|view|edit|comment|close|reopen|delete>` on the issues kept here."""
        what = args[1]
        if what == "create":
            parent = _flag(args, "--parent")
            number = self._new_issue(origin, _flag(args, "--title"), _flag(args, "--body"),
                                     int(parent) if parent else None, self.ME)
            return self.issues[(origin, number)]["url"]
        if what == "list":
            state = (_flag(args, "--state") or "open").upper()
            return json.dumps([self._issue_fields(origin, i, fields) for (o, _), i in self.issues.items()
                               if o == origin and (state == "ALL" or i["state"] == state)])
        number = int(args[2]) if len(args) > 2 and args[2].isdigit() else -1
        issue = self.issues.get((origin, number))
        if issue is None:
            raise RuntimeError(f"Could not resolve to an issue or pull request with the number of {number}.")
        if what == "view":
            return json.dumps(self._issue_fields(origin, issue, fields))
        if what == "delete":
            # GitHub lets only the repo's admins delete an issue (Issues' "⋯ › Delete", 2026-12-03).
            if not self.ADMIN:
                raise RuntimeError(f"GraphQL: {self.ME} does not have the correct permissions to execute "
                                   "`DeleteIssue` (deleteIssue)")
            del self.issues[(origin, number)]
            return ""
        issue["updatedAt"] = self._now()
        if what == "edit":
            for key in ("title", "body"):
                if f"--{key}" in args:
                    issue[key] = _flag(args, f"--{key}")
            if "--parent" in args:
                parent = int(_flag(args, "--parent"))
                if (origin, parent) not in self.issues:
                    raise RuntimeError(f"could not find issue #{parent}")
                issue["parent"] = parent
            if "--remove-parent" in args:
                issue["parent"] = None
            issue["assignees"] = self._assignees(issue["assignees"], args)
        elif what == "comment":
            issue["comments"].append({"author": {"login": self.ME}, "body": _flag(args, "--body"),
                                      "createdAt": self._now()})
        elif what == "close":
            reason = _flag(args, "--reason") or "completed"
            issue.update(state="CLOSED", stateReason="NOT_PLANNED" if reason == "not planned" else "COMPLETED",
                         closedAt=self._now())
        elif what == "reopen":
            issue.update(state="OPEN", stateReason="REOPENED", closedAt=None)
        else:
            raise RuntimeError(f"A bank on this computer can't do `gh issue {what}`.")
        return issue["url"]

    @staticmethod
    def _origin(cwd: str, real) -> str:
        return os.path.normcase(os.path.normpath(real(["git", "config", "--get", "remote.origin.url"], cwd)))

    def answer(self, args: list, cwd: str, real) -> str:
        """What `gh <args>` would print, run in `cwd`; RuntimeError where gh would fail."""
        origin = self._origin(cwd, real)
        if not origin.startswith(self.folder + os.sep):
            raise RuntimeError(f"This GitHub is of the banks on this computer only, not of {origin}.")
        what = args[:2]
        with self._held():
            if what == ["api", "user"]:
                return self.ME + "\n"
            if what[:1] == ["api"] and len(args) > 1 and "/issues/" in args[1]:
                return self._issue_as_html(origin, args[1])  # agents/issue_images.py looks for pictures in it
            if what[:1] == ["api"] and len(args) > 1 and args[1].endswith("/assignees"):
                return "".join(f"{login}\n" for login in self.PEOPLE)
            if what == ["pr", "create"]:
                head = _flag(args, "--head")
                existing = self.prs.get((origin, head))
                if existing and existing["state"] == "OPEN":
                    raise RuntimeError(f'a pull request for branch "{head}" already exists')
                self.count += 1
                url = f"{self.PAGES}/pull/{self.count}"
                now = self._now()
                self.prs[(origin, head)] = {"number": self.count, "headRefName": head, "title": _flag(args, "--title"),
                                            "body": _flag(args, "--body"), "url": url, "state": "OPEN",
                                            "author": {"login": self.ME}, "assignees": [],
                                            "createdAt": now, "updatedAt": now}
                self._branch_commit(origin, head, real)
                return url
            if what[0] in ("pr", "issue"):
                self._notice_pushed_merges(origin, real)
            fields = [f for f in _flag(args, "--json").split(",") if f]
            if what[:1] == ["issue"] and len(args) > 1:
                return self._answer_issue(args, origin, fields)
            if what == ["pr", "list"]:
                return json.dumps([{f: pr.get(f) for f in fields} for (o, _), pr in self.prs.items()
                                   if o == origin and pr["state"] == "OPEN"])
            if what in (["pr", "view"], ["pr", "edit"], ["pr", "merge"], ["pr", "close"]):
                branch = args[2] if len(args) > 2 else ""
                pr = self.prs.get((origin, branch))
                if pr is None:
                    raise RuntimeError(f'no pull requests found for branch "{branch}"')
                if what == ["pr", "view"]:
                    return json.dumps({f: pr.get(f) for f in fields})
                if pr["state"] != "OPEN" and what != ["pr", "edit"]:  # GitHub edits a merged PR's text too
                    raise RuntimeError(f"Pull request #{pr['number']} is not open.")
                if what == ["pr", "edit"]:
                    # A build round's push retitles the PR the empty stub opened (agents/question_bank.py);
                    # Start working on this assigns the person on it (agents/bank_requests.py).
                    pr.update({key: _flag(args, f"--{key}") for key in ("title", "body") if f"--{key}" in args})
                    pr["assignees"] = self._assignees(pr.get("assignees", []), args)
                    pr["updatedAt"] = self._now()
                    return pr["url"]
                if what == ["pr", "merge"]:
                    self._merge(origin, branch, pr["number"], cwd, real)
                    self._merged(origin, pr)
                else:
                    pr["state"] = "CLOSED"
                return ""
        raise RuntimeError(f"A bank on this computer can't do `gh {' '.join(what)}`.")

    def _branch_commit(self, origin: str, branch: str, real) -> str:
        """The branch's commit on origin ("" when origin hasn't got it), kept on its open PR as GitHub knows its head."""
        try:
            commit = real(["git", "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"], origin).strip()
        except RuntimeError:
            commit = ""
        pr = self.prs.get((origin, branch))
        if commit and pr is not None and pr["state"] == "OPEN":
            pr["headCommit"] = commit
        return commit

    def notice_pushed_merges(self, cwd: str) -> None:
        """What GitHub does within seconds of a push that merges a PR: for a test reading `prs` straight after."""
        from agents import question_bank
        with self._held():
            self._notice_pushed_merges(self._origin(cwd, question_bank._run), question_bank._run)

    def _notice_pushed_merges(self, origin: str, real) -> None:
        """
        As GitHub does: an open PR whose branch is gone from origin, and whose
        last known commit is in main, was merged by a push (the app's merge
        since 2026-11-30, agents/question_bank.py's _merge_by_push).
        """
        for (o, branch), pr in self.prs.items():
            if o != origin or pr["state"] != "OPEN" or self._branch_commit(origin, branch, real):
                continue
            try:
                real(["git", "merge-base", "--is-ancestor", pr.get("headCommit", ""), "main"], origin)
            except RuntimeError:
                continue
            self._merged(origin, pr)

    def _merged(self, origin: str, pr: dict) -> None:
        """The pull request is merged, and the issues its text says it closes are closed, as GitHub does."""
        pr["state"], pr["updatedAt"] = "MERGED", self._now()
        for number in _CLOSES.findall(pr.get("body") or ""):
            issue = self.issues.get((origin, int(number)))
            if issue and issue["state"] == "OPEN":
                issue.update(state="CLOSED", stateReason="COMPLETED", closedAt=self._now(), updatedAt=self._now())

    @staticmethod
    def _merge(origin: str, branch: str, number: int, cwd: str, real) -> None:
        """Merge `branch` into main on the bank's origin, delete it there and here, and update this clone."""
        scratch = tempfile.mkdtemp(prefix="stacker-merge-")
        try:
            real(["git", "clone", "--quiet", origin, scratch], cwd)
            real(["git", "-c", "user.email=stack-authoring@localhost", "-c", "user.name=STACKER", "merge", "--no-ff",
                  "-m", f"Merge pull request #{number} from {branch}", f"origin/{branch}"], scratch)
            real(["git", "push", "--quiet", "origin", "main"], scratch)
            real(["git", "push", "--quiet", "origin", "--delete", branch], scratch)
        finally:
            _remove(scratch)
        try:
            real(["git", "branch", "-D", branch], cwd)
        except RuntimeError:
            pass  # not checked out here: nothing to delete
        real(["git", "fetch", "--quiet", "--prune", "origin"], cwd)
