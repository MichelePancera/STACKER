"""
Fetching and formatting GitHub issue content for agent context — the
"other agents able to read it" half of the 2026-07-18 issue-linked-branch
feature (see PROJECT_LOG.md for the full design conversation).

WHO SEES WHAT, AND WHY:
Every question's branch now belongs to a GitHub issue (see
agents/question_metadata.py's MetadataEntry.issue_ref) — but not every
agent needs the same depth of access to it. Michele's own explicit
delegation (2026-07-18, "on one, you choose") landed here:
- Planner MUST see it — fetch_issue_context_block() below is injected
  directly into Planner's own prompt (see agents/planning_session.py),
  not offered as a tool it could skip. Reasoning: this project already
  learned, live, that relying on an agent to remember to go re-derive
  something important is fragile (the metadata log's KEY_FACTS field exists
  for exactly that reason) — injected text is structurally impossible to
  miss, a "always call this tool first" instruction isn't.
- The Author gets it only via READ_ISSUE_TOOL, on demand — not
  forced. Reasoning: they already never see the user's raw request
  directly today, only Planner's plan (the single translation layer the
  negotiability model depends on) — forcing a second, independent copy of
  the raw issue text into their context risks exactly the "two people not
  looking at the same instruction" drift that architecture exists to
  prevent. The tool exists for the rare case one of them hits something
  confusing mid-build and wants to sanity-check against original intent.
- Everyone gets a one-line POINTER (just the issue number, via
  agents/reference_cache.py's ReferenceCache.issue_ref / preamble()) even
  without the full content — cheap, and it's what lets the Author
  know there's something to look up at all if they want to.

WHY THE ISSUE IS FETCHED FRESH, NEVER CACHED IN METADATA:
Same "stateless, fetch from the source of truth" principle this project
already applies to a question's own XML/metadata (see
agents/question_bank.py's module docstring) — an issue can be edited
after creation, and copying its text into our own metadata would let that
copy silently go stale. Only the REFERENCE (the issue number) is ever
stored; the content itself is always a live `gh issue view` call away.

WHY ONLY THE IMMEDIATE PARENT, NOT EVERY SIBLING:
Left as a real trade-off by Michele rather than a settled requirement —
injecting every sibling sub-issue's full content into every single
question's Planner call would add real, per-call cost for a large batch,
for content that's usually irrelevant to THIS question. The parent's own
title/body (the batch's overall intent) is cheap and directly useful;
seeing individual siblings is left to Planner's own judgment, not forced.

COMMENTS AND IMAGES, FOR EVERY AGENT (Michele, 2026-10-23):
an issue as an agent reads it is its text, then its comments, each with the
images attached on GitHub read into text (agents/issue_images.py). Before,
only the text went: a photo the person attached to an existing request is
a comment (agents/concierge.py's _post_sources_on), so no agent saw it.
Every reader goes through readable_text() below: the Planner's forced block,
the read_issue tool (Planner, Author), the Concierge's view_issue and the
orchestrator's opening.
"""

from typing import Callable, Optional

from agents import issue_images
from agents.question_bank import view_issue

# The newest comments an agent reads; older ones are counted, not shown. A
# request carries a few; the cap only keeps a very long thread from filling
# every Planner call (the forced block is sent with each one).
MAX_COMMENTS = 20


def _comment_parts(comment: dict) -> tuple:
    """(who, when, text) of a comment, as `gh issue view` gives it or as agents/bank_requests.py's read_request does."""
    who = comment.get("by") or (comment.get("author") or {}).get("login") or "someone"
    when = (comment.get("at") or comment.get("createdAt") or "")[:10]
    return who, when, comment.get("body") or ""


def readable_text(issue: dict, bank_root: Optional[str] = None, html_texts: Optional[Callable] = None) -> str:
    """
    An issue's text, then its comments (the newest MAX_COMMENTS), each with
    its images read into text: what an agent reads of an issue. `issue` has
    "number", "body" and, optionally, "comments". `html_texts` is for tests
    (agents/issue_images.py's issue_html_texts otherwise).
    """
    comments = issue.get("comments") or []
    parts = [_comment_parts(c) for c in comments]
    texts = [issue.get("body") or ""] + [text for _, _, text in parts]
    loader = html_texts or (lambda: issue_images.issue_html_texts(int(issue["number"]), bank_root))
    texts = issue_images.with_images(texts, loader)
    out = texts[0] or "(no text)"
    if parts:
        shown = list(zip(parts, texts[1:]))[-MAX_COMMENTS:]
        heading = f"Comments ({len(parts)}{f', the newest {len(shown)} shown' if len(shown) < len(parts) else ''}):"
        out += f"\n\n{heading}\n" + "\n\n".join(f"- {who}, {when}:\n{text.strip()}" for (who, when, _), text in shown)
    return out


def _format_issue(issue: dict, label: str, bank_root: Optional[str] = None) -> str:
    return f"{label} (#{issue['number']} — {issue['title']}, {issue['state']}):\n\n{readable_text(issue, bank_root)}"


def fetch_issue_context_block(issue_ref: str, bank_root: Optional[str] = None) -> str:
    """
    Given a question's recorded issue_ref (e.g. "#46"), fetch that issue's
    LIVE content plus its immediate parent's, if it has one, and format
    both as a single, clearly-labeled block — meant to be injected
    directly into Planner's prompt (see module docstring).

    Returns "" if issue_ref is empty (a question predating this feature,
    or never re-linked — not retroactive) or if the referenced issue can
    no longer be fetched (e.g. deleted) — a missing/broken reference
    shouldn't crash a planning session, it should just mean no issue
    context this time.
    """
    number = _parse_issue_number(issue_ref)
    if number is None:
        return ""
    try:
        issue = view_issue(number, bank_root=bank_root)
    except RuntimeError:
        return ""

    parts = [_format_issue(issue, "THIS QUESTION'S ISSUE", bank_root)]
    parent = issue.get("parent") or {}
    parent_number = parent.get("number")
    if parent_number:
        try:
            parent_issue = view_issue(parent_number, bank_root=bank_root)
            parts.append(_format_issue(parent_issue, "ITS PARENT ISSUE", bank_root))
        except RuntimeError:
            pass

    return (
        "WHY THIS QUESTION EXISTS — READ THIS FIRST. Every question's branch belongs to a "
        "GitHub issue; here it is, fetched live just now, not a cached copy. Factor its intent "
        "into your plan the same way you would anything the user told you directly:\n\n"
        + "\n\n".join(parts)
    )


def _parse_issue_number(issue_ref: str) -> Optional[int]:
    text = issue_ref.lstrip("#").strip()
    if not text.isdigit():
        return None
    return int(text)


READ_ISSUE_TOOL = {
    "name": "read_issue",
    "description": (
        "Read a GitHub issue's current title, body, state and comments by number — including this "
        "question's own linked issue, mentioned above, or a related one (its parent, a "
        "sibling sub-issue) if you have a reason to check it. Use this if something about the "
        "plan or request seems unclear and you want to sanity-check against the original "
        "issue text, not as a routine first step."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "number": {"type": "integer", "description": "The issue number, e.g. 46 for '#46'."},
        },
        "required": ["number"],
    },
}


def execute_read_issue_tool(tool_input: dict, bank_root: Optional[str] = None) -> str:
    """Shared executor for READ_ISSUE_TOOL — wired into the Author's and Planner's own tool dispatch."""
    try:
        issue = view_issue(int(tool_input["number"]), bank_root=bank_root)
    except (RuntimeError, ValueError, KeyError) as e:
        return f"Error: {e}"
    return _format_issue(issue, "ISSUE", bank_root)
