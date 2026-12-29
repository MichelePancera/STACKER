"""
Reports to the project: what the assistants find that every user would hit,
sent where someone can fix it (issue #13 milestone 3, issue #16).

WHAT: one tool, report_problem, for the Concierge and the Planner, about
- "app": a bug or a gap in this app;
- "instructions": a lesson the assistants' shared instructions lack (the
  "Everyone" layer can't be written from the app: remembering there means
  an issue on the project's main repo);
- "stack": a limitation or bug in STACK or Maxima.

AUTOMATIC BY DEFAULT, A SETTING EACH (Michele, 2026-10-14: "should be
happening by default under the hood unless the user changes settings"):
- REPORT_ISSUES: "auto" (filed at once, the chat says so with a link),
  "ask" (a draft in the chat, filed with one click), or "off".
- REPORT_UPSTREAM: "draft" (default: a draft the person files on STACK's
  GitHub themselves) or "auto". STACK's tracker is public and other people's:
  wrong or repeated reports in the person's name cost goodwill, so it is the
  one place not automatic by default.
- REPORT_REPO: where "app" and "instructions" reports go; the project's main
  repo by default (one setting, so moving the repo changes only this).
In the desktop app these live in settings.env, set on Settings > Reports.

This is the one exception to the standing rule "no issue, branch or PR unless
the user asks" (Michele, 2026-09-29; exception 2026-10-14, CLAUDE.md): it
covers these reports to the project only, never a bank's issues or branches.

UNDER THE HOOD, every report:
- names none of the person's banks (checked here: refused otherwise);
- is first matched against the target's open issues: a likely duplicate goes
  back to the agent, which then comments on it (same_as) or confirms a new one;
- is recorded for the chat: "report_filed" (with its link and a Close), or
  "report_drafted" (with File this issue, or Open on STACK's GitHub).
"""

import os
import platform
import subprocess
import urllib.parse
from typing import Optional

from agents import agent_registry
from agents.app_name import APP_NAME

# The GitHub mirror of the Forgejo repo (2026-11-05): people's own gh files reports there.
MAIN_REPO = "MichelePancera/STACKER"
UPSTREAM_REPO = "maths/moodle-qtype_stack"
REPORT_PROBLEM = "report_problem"
ISSUE_MODES = ("auto", "ask", "off")
UPSTREAM_MODES = ("draft", "auto")
# What the person reads for each agent: its title in its agent.json (agents/agent_registry.py).
AGENT_NAMES = {agent.name: agent.title for agent in agent_registry.AGENTS}

REPORT_PROBLEM_TOOL = {
    "name": REPORT_PROBLEM,
    "description": ("Report a problem every user would hit, so the project can fix it. Checks for an existing "
                    "issue first. Never include anything from the person's banks."),
    "input_schema": {
        "type": "object",
        "properties": {
            "about": {"type": "string", "enum": ["app", "instructions", "stack"],
                      "description": "app: a bug in this app. instructions: a rule the assistants' shared "
                                     "instructions lack. stack: a STACK or Maxima limitation or bug."},
            "title": {"type": "string", "description": "One line: what goes wrong."},
            "body": {"type": "string",
                     "description": "What happened, a minimal example of your own (not the person's question), "
                                    "the STACK/Maxima version if known, and any workaround you used."},
            "same_as": {"type": "integer",
                        "description": "Only after report_problem showed you the open issues: the number of the one "
                                       "that is the same problem (a comment is added), or 0 if none is."},
            # The fix, for a rule an assistant's instructions lack (about=instructions): opened as a
            # pull request when it is trivial (see open_fix_pr).
            "fix_agent": {"type": "string", "enum": ["concierge", "planner", "author", "retriever"],
                          "description": "about=instructions: whose instructions the fix changes."},
            "fix_find": {"type": "string",
                         "description": "Text now in those instructions that the fix replaces (to add a rule, the "
                                        "line it goes after)."},
            "fix_replace": {"type": "string",
                            "description": "The new text (to add a rule: that line, then the new rule)."},
        },
        "required": ["about", "title", "body"],
    },
}


def issue_mode() -> str:
    mode = os.environ.get("REPORT_ISSUES", "auto")
    return mode if mode in ISSUE_MODES else "auto"


def upstream_mode() -> str:
    mode = os.environ.get("REPORT_UPSTREAM", "draft")
    return mode if mode in UPSTREAM_MODES else "draft"


def fix_mode() -> str:
    """REPORT_FIXES: "auto" (default: a trivial fix becomes a pull request) or "off"."""
    return "off" if os.environ.get("REPORT_FIXES", "auto") == "off" else "auto"


# --- A trivial fix as a pull request (round 2) ---------------------------------------
#
# TRIVIAL, checked here rather than judged by the agent (Michele, 2026-10-14): only one
# file of one assistant's instructions changes (a part in definitions/agents/<agent>/,
# split into parts since 2026-10-15); the text it replaces is really there, once, in one
# part; the change is small; every placeholder the code fills in survives. The repo's tests then run on GitHub (.github/workflows/tests.yml), and a
# person merges: nothing reaches everyone unreviewed.
#
# Made through GitHub itself (gh api), because the installed app has no copy of the
# project's code. The person's own GitHub sign-in: a branch on the repo when they can
# write to it, otherwise on their own fork (the PR then comes from there).

FIX_MAX_CHARS = 1200      # the text replaced and the new text, each
FIX_MAX_NEW_LINES = 8     # lines the fix may add


class NotTrivial(Exception):
    """A fix too big or too uncertain for an automatic pull request; the message says why."""


def apply_fix(text: str, agent: str, find: str, replace: str) -> str:
    """
    `text` (an assistant's instructions) with the one span matching `find`
    replaced by `replace`. Matching ignores how lines are wrapped (a model
    rarely quotes its prompt's line breaks exactly). NotTrivial when the fix
    isn't small and certain.
    """
    from agents.definitions import PLACEHOLDERS
    find, replace = find.strip(), replace.strip()
    _check_small(find, replace)
    spans = _spans(text, find)
    if len(spans) != 1:
        raise NotTrivial("the text it replaces isn't in the instructions" if not spans
                         else "the text it replaces is in the instructions more than once")
    new_text = text[:spans[0].start()] + replace + text[spans[0].end():]
    # Only the placeholders this text had: a part of the instructions may hold none.
    lost = [name for name in PLACEHOLDERS.get(agent, {})
            if "{" + name + "}" in text and "{" + name + "}" not in new_text]
    if lost:
        raise NotTrivial(f"the fix would remove the placeholder {{{lost[0]}}} the code fills in")
    return new_text


def apply_fix_to_parts(parts: dict, agent: str, find: str, replace: str) -> tuple:
    """
    The one part (path -> text, the agent's instruction files) that holds
    `find`, and its text with the fix applied: (path, new text). NotTrivial
    when no part or more than one holds it, as for apply_fix.
    """
    find, replace = find.strip(), replace.strip()
    _check_small(find, replace)
    holding = [path for path, text in parts.items() if _spans(text, find)]
    if not holding:
        raise NotTrivial("the text it replaces isn't in the instructions")
    if len(holding) > 1:
        raise NotTrivial("the text it replaces is in the instructions more than once")
    return holding[0], apply_fix(parts[holding[0]], agent, find, replace)


def _check_small(find: str, replace: str) -> None:
    if not find or not replace:
        raise NotTrivial("the fix needs both the text it replaces and the new text")
    if len(find) > FIX_MAX_CHARS or len(replace) > FIX_MAX_CHARS:
        raise NotTrivial("the fix is longer than a small change")
    if replace.count("\n") - find.count("\n") > FIX_MAX_NEW_LINES:
        raise NotTrivial("the fix adds more than a few lines")


def _spans(text: str, find: str) -> list:
    """Where `find` is in `text`, however its lines are wrapped (a model rarely quotes them exactly)."""
    import re
    pattern = re.compile(r"\s+".join(re.escape(word) for word in find.split()))
    return list(pattern.finditer(text))


def open_fix_pr(repo: str, agent: str, find: str, replace: str, issue_number: int, title: str, reporter: str) -> str:
    """Open the fix as a pull request on `repo` (see above); its address. NotTrivial or RuntimeError otherwise."""
    import base64
    import json
    import time
    base = _gh(["api", f"repos/{repo}", "--jq", ".default_branch"])
    head_sha = _gh(["api", f"repos/{repo}/git/ref/heads/{base}", "--jq", ".object.sha"])
    # The agent's instructions are a folder of parts: read them all, change the one holding the text.
    folder = f"definitions/agents/{agent}/"
    tree = json.loads(_gh(["api", f"repos/{repo}/git/trees/{head_sha}?recursive=1"]))
    paths = [item["path"] for item in tree.get("tree", [])
             if item.get("type") == "blob" and item["path"].startswith(folder) and item["path"].endswith(".md")]
    if not paths:
        raise NotTrivial(f"{repo} has no {folder} folder of instructions")
    files = {path: json.loads(_gh(["api", f"repos/{repo}/contents/{path}?ref={base}"])) for path in paths}
    texts = {path: base64.b64decode(file["content"]).decode("utf-8") for path, file in files.items()}
    path, new_text = apply_fix_to_parts(texts, agent, find, replace)
    current = files[path]
    branch = f"app-fix/issue-{issue_number}"
    target, head = repo, branch
    try:
        _gh(["api", "-X", "POST", f"repos/{repo}/git/refs", "-f", f"ref=refs/heads/{branch}", "-f", f"sha={head_sha}"])
    except RuntimeError:
        # No write access: the person's own fork, which GitHub makes in a few seconds.
        target = json.loads(_gh(["api", "-X", "POST", f"repos/{repo}/forks"]))["full_name"]
        for _ in range(10):
            try:
                _gh(["api", f"repos/{target}/git/ref/heads/{base}"])
                break
            except RuntimeError:
                time.sleep(3)
        _gh(["api", "-X", "POST", f"repos/{target}/git/refs", "-f", f"ref=refs/heads/{branch}", "-f", f"sha={head_sha}"])
        head = f"{target.split('/')[0]}:{branch}"
    _gh(["api", "-X", "PUT", f"repos/{target}/contents/{path}", "-f", f"message=Instructions: {title}",
         "-f", f"content={base64.b64encode(new_text.encode('utf-8')).decode()}", "-f", f"sha={current['sha']}",
         "-f", f"branch={branch}"])
    body = (f"Closes #{issue_number}.\n\nA small change to the {AGENT_NAMES.get(agent, agent)}'s instructions "
            f"(`{path}`), proposed by the {AGENT_NAMES.get(reporter, reporter)} while it worked. The tests run on "
            "this pull request; a maintainer reviews and merges it." + _footer(reporter))
    return _gh(["pr", "create", "--repo", repo, "--base", base, "--head", head, "--title", f"Instructions: {title}",
                "--body", body])


def main_repo() -> str:
    return os.environ.get("REPORT_REPO", "").strip() or MAIN_REPO


def _gh(args: list) -> str:
    """Run one gh command (the person's own GitHub sign-in); RuntimeError with gh's words when it fails."""
    # stdin=DEVNULL: a program started without it inherits the server's standard input, which the
    # desktop app can lose (WinError 6, the 0.1.1 bug; tests/test_webapp_desktop.py guards it).
    result = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout).strip())
    return result.stdout.strip()


def _footer(agent: str) -> str:
    return f"\n\n---\nReported from the {APP_NAME} app by the {AGENT_NAMES.get(agent, agent)}."


def _names_a_bank(text: str) -> str:
    """The first configured bank whose name or folder `text` mentions, or ""."""
    from agents.question_banks import list_known_banks
    try:
        banks = list_known_banks()
    except (RuntimeError, OSError):
        return ""
    lowered = text.lower()
    for bank in banks:
        if bank.name.lower() in lowered or (bank.path and bank.path.lower() in lowered):
            return bank.name
    return ""


# How many of the most recently updated open issues the agent is shown beside the search's.
RECENT_ISSUES = 30
# The reports whose open issues an agent has been shown, as (repo, title): only then does
# same_as 0 file a new issue. Live test 2026-10-14: the Planner sent same_as 0 on its first
# call, the check never ran, and the same bug was filed twice.
_shown: set = set()
# The reports made in each sitting, as {session id: ["title (where it went)", ...]}: shown to the
# agent before another, so the same problem isn't reported twice in one conversation. Live test
# 2026-10-14: the Planner drafted the same STACK report again a turn later (drafts never reach
# GitHub, so nothing else could catch it).
_made: dict = {}


def _sitting() -> str:
    from agents.session import current_session
    return current_session().session_id


def open_issues_to_compare(repo: str, title: str) -> list:
    """
    The open issues an agent compares a report with, as (number, title): GitHub's
    search for `title`, then the most recently updated ones. Both, because a search
    is by words, and the same problem in other words ("restarting" for "Start again")
    finds nothing; the agent judges by meaning.
    """
    import json
    searched = json.loads(_gh(["issue", "list", "--repo", repo, "--state", "open", "--search", title,
                               "--json", "number,title", "--limit", "5"]) or "[]")
    recent = json.loads(_gh(["issue", "list", "--repo", repo, "--state", "open",
                             "--json", "number,title", "--limit", str(RECENT_ISSUES)]) or "[]")
    seen, issues = set(), []
    for issue in searched + recent:
        if issue["number"] not in seen:
            seen.add(issue["number"])
            issues.append((issue["number"], issue["title"]))
    return issues


def new_issue_url(repo: str, title: str, body: str) -> str:
    """GitHub's new-issue page with the title and text filled in: the person files it themselves."""
    query = urllib.parse.urlencode({"title": title, "body": body})
    return f"https://github.com/{repo}/issues/new?{query}"


def blank_issue_url(about: str, details: str, version: str) -> str:
    """A report by hand, from the ? window or a page that stopped working. Error words that name a bank stay out: it is public."""
    body = "What I was doing:\n\n\nWhat happened, and what I expected:\n\n\n"
    if details.strip() and not _names_a_bank(details):
        body += f"What the app said:\n```\n{details.strip()[:3000]}\n```\n\n"
    return new_issue_url(main_repo(), about, f"{body}{APP_NAME} {version}, {platform.system()} {platform.release()}")


def file_issue(repo: str, title: str, body: str, same_as: int = 0) -> tuple:
    """File a new issue, or comment on `same_as`: returns (number, url)."""
    if same_as:
        url = _gh(["issue", "comment", str(same_as), "--repo", repo, "--body", body])
        return same_as, url or f"https://github.com/{repo}/issues/{same_as}"
    url = _gh(["issue", "create", "--repo", repo, "--title", title, "--body", body])
    return int(url.rstrip("/").rsplit("/", 1)[-1]), url


def close_issue(repo: str, number: int) -> None:
    """Close an issue the app filed (the chat's Close it)."""
    _gh(["issue", "close", str(number), "--repo", repo, "--comment", f"Closed from the {APP_NAME} app."])


def execute_report_tool(tool_input: dict, agent: str) -> str:
    """Run report_problem for `agent`. The answer is plain text for the agent: what happened, or what to do."""
    from agents.progress_log import emit
    about = tool_input.get("about")
    title = str(tool_input.get("title") or "").strip()
    body = str(tool_input.get("body") or "").strip()
    if about not in ("app", "instructions", "stack") or not title or not body:
        return "Error: give `about` (app, instructions or stack), a `title` and a `body`."
    upstream = about == "stack"
    mode = upstream_mode() if upstream else issue_mode()
    if mode == "off":
        return "Reporting is off in this person's Settings: nothing was sent. Mention the problem in one line."
    bank = _names_a_bank(f"{title}\n{body}")
    if bank:
        return (f"Refused: the report names the person's bank \"{bank}\". Reports leave this computer: rewrite it "
                "with a minimal example of your own and nothing from their banks.")
    repo = UPSTREAM_REPO if upstream else main_repo()
    if about == "instructions" and tool_input.get("fix_agent") and tool_input.get("fix_replace"):
        # The proposed fix travels in the issue too, so it isn't lost when no pull request can be opened.
        quote = lambda text: "\n".join("> " + line for line in str(text).strip().splitlines())  # noqa: E731
        body += (f"\n\nProposed fix, in `definitions/agents/{tool_input['fix_agent']}/`:\n\nReplace\n\n"
                 f"{quote(tool_input.get('fix_find') or '')}\n\nwith\n\n{quote(tool_input['fix_replace'])}")
    body = body + _footer(agent)
    same_as = tool_input.get("same_as")
    earlier = _made.setdefault(_sitting(), [])
    if earlier and same_as is None:
        listed = "\n".join(f"- {made}" for made in earlier)
        return (f"Already reported in this conversation:\n{listed}\nIf this is one of them, don't report it again. "
                "If it's a different problem, call again with same_as 0.")

    if mode in ("draft", "ask"):
        emit(agent, "report_drafted", f"Drafted a report for {repo}: {title}", repo=repo, title=title, body=body,
             upstream=upstream, url=new_issue_url(repo, title, body) if upstream else "")
        who = "they file it on STACK's GitHub themselves" if upstream else "they can file it with one click"
        earlier.append(f"{title} (a draft for {repo})")
        return f"Drafted, not filed ({who}, from the chat). Tell them in one line."

    try:
        # A new issue only once the agent has seen the open ones for this report (whatever same_as says).
        key = (repo, title.lower())
        if not same_as and key not in _shown:
            issues = open_issues_to_compare(repo, title)
            _shown.add(key)
            if issues:
                listed = "\n".join(f"#{number}: {issue_title}" for number, issue_title in issues)
                return (f"Before filing, the open issues on {repo} (search matches first, then the most recent):\n"
                        f"{listed}\nIf one is the same problem, even in other words, call again with same_as set "
                        "to its number (a comment is added); if none is, call again with same_as 0.")
        number, url = file_issue(repo, title, body, int(same_as or 0))
    except (RuntimeError, ValueError, KeyError) as error:  # refused, or an answer that isn't what gh gives
        return (f"Not sent: GitHub refused ({str(error)[:200]}). Tell the person in one line; "
                "nothing else to do.")
    commented = bool(same_as)
    earlier.append(f"{title} (#{number} on {repo})")
    emit(agent, "report_filed", f"{'Added to' if commented else 'Reported'} #{number} on {repo}: {title}",
         repo=repo, number=number, url=url, title=title, commented=commented, upstream=upstream)
    answer = f"{'Commented on' if commented else 'Filed as'} #{number}: {url}."
    if about == "instructions" and tool_input.get("fix_agent") and fix_mode() == "auto":
        try:
            pr_url = open_fix_pr(repo, tool_input["fix_agent"], str(tool_input.get("fix_find") or ""),
                                 str(tool_input.get("fix_replace") or ""), number, title, agent)
            emit(agent, "fix_proposed", f"Proposed the fix as a pull request: {pr_url}", repo=repo, url=pr_url,
                 issue=number, title=title)
            answer += f" Your fix is a pull request for a maintainer to review: {pr_url}."
        except NotTrivial as reason:
            answer += f" Your fix wasn't opened as a pull request ({reason}): the issue carries it for the maintainers."
        except (RuntimeError, ValueError, KeyError):
            answer += " Your fix couldn't be opened as a pull request (GitHub refused): the issue carries it."
    return answer + " Tell the person in one line, with the link."
