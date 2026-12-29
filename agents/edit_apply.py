"""
Applying a list of targeted edits to existing text.

WHAT THIS DOES:
Given a piece of text (an existing STACK question's XML) and a list of
proposed edits (each an "old_string" to find and a "new_string" to replace
it with), produces the resulting text — or a precise report of what went
wrong, if it can't.

WHY THIS EXISTS:
Author currently always writes/rewrites a COMPLETE question, even for a
small change to a question that already exists in the question bank. This
module is the foundation for a cheaper, more targeted alternative: Author
proposes only the specific changes, and this module applies them.

WHY EXACT-SUBSTRING MATCHING, NOT LINE-NUMBER DIFFS:
A unified diff (the "---"/"+++"/"@@" format `git diff`/`patch` use) relies
on line numbers staying correct — a model that gets one line number wrong
produces a patch that fails to apply, or worse, applies to the wrong place.
Exact-substring matching instead fails loudly and specifically (the exact
snippet either exists uniquely in the text, or it doesn't) — the same
approach Claude Code's own file-editing tool uses, for the same reason.

WHY "ALL EDITS MUST APPLY, OR NONE DO":
If some edits in a batch apply and others don't, the result is a document
in an unknown, partially-changed state — not safe to validate or save.
Every edit in a batch is checked BEFORE any of them are applied, and if any
one fails, nothing is changed at all. Every failure is reported at once
(not just the first one found), so a single retry round has everything it
needs to fix every problem, rather than discovering them one at a time.

Edits apply SEQUENTIALLY: edit 2 is checked/applied against the text AFTER
edit 1 has already been applied, not against the original — so a later
edit can target text a earlier edit just introduced.
"""

import difflib
from dataclasses import dataclass, field


@dataclass
class Edit:
    """One proposed change: replace the (unique) occurrence of old_string with new_string."""
    old_string: str
    new_string: str


@dataclass
class EditFailure:
    """
    Why one specific edit (identified by its position in the list Author
    proposed) couldn't be applied.

    reason is "not_found" (old_string doesn't appear in the text at all —
    at that point in the sequence of edits) or "ambiguous" (old_string
    appears more than once, so which occurrence was meant is unknowable).
    match_count is only meaningful for "ambiguous" (how many times it
    matched).
    """
    index: int
    old_string: str
    reason: str
    match_count: int = 0


@dataclass
class EditApplyResult:
    """
    succeeded is True only if EVERY edit applied cleanly — resulting_text
    is the fully-edited text in that case, and None otherwise (a
    partially-applied result is never returned, see module docstring).
    failures lists every edit that couldn't be applied, in order.
    """
    succeeded: bool
    resulting_text: str = None
    failures: list = field(default_factory=list)


def closest_excerpt(document: str, old_string: str) -> str:
    """
    The stretch of `document` that most nearly matches `old_string`, or ""
    when nothing comes close (similarity below 0.5 — an excerpt that
    different would misdirect more than it helps).

    WHY (2026-08-10, defect 3 of the 08-01 live sittings): a not-found
    old_string is almost never invented from nothing — live, the Author had
    the right diagnosis and lost the round to a near-miss (whitespace, one
    reworded phrase, an escaped character). Telling it only "not found"
    makes it re-guess from memory; quoting the closest real text lets it
    re-anchor on what is actually there. Compared window-by-window over
    lines, same line-count as the target, scored with difflib — the corpus
    here is a fields document of a few hundred lines, so brute force is
    milliseconds.
    """
    target_lines = old_string.splitlines() or [""]
    doc_lines = document.splitlines()
    window = len(target_lines)
    if not doc_lines or window > len(doc_lines):
        return ""
    best_score, best_text = 0.0, ""
    for start in range(len(doc_lines) - window + 1):
        candidate = "\n".join(doc_lines[start:start + window])
        # quick_ratio is a cheap upper bound — skip windows that can't win.
        matcher = difflib.SequenceMatcher(None, candidate, old_string)
        if matcher.quick_ratio() <= best_score:
            continue
        score = matcher.ratio()
        if score > best_score:
            best_score, best_text = score, candidate
    return best_text if best_score >= 0.5 else ""


def describe_apply_failures(failures: list, document: str = "") -> str:
    """
    Turn a list of EditFailure into specific, actionable feedback text for
    a retry — one place for this formatting rather than every diff-applying
    caller (agents/authoring_loop.py) duplicating it.

    `document`, when given, is the text the edits were tried against: a
    not-found failure then also quotes the closest text that IS there (see
    closest_excerpt above), so the retry can re-anchor instead of
    re-guessing.
    """
    lines = []
    for f in failures:
        if f.reason == "ambiguous":
            lines.append(
                f"Edit {f.index}: old_string matched {f.match_count} times, not uniquely — "
                f"add more surrounding context so it matches exactly once: {f.old_string!r}"
            )
        else:
            lines.append(
                f"Edit {f.index}: old_string was not found in the document at all — "
                f"it must be an exact, character-for-character excerpt: {f.old_string!r}"
            )
            near_miss = closest_excerpt(document, f.old_string) if document else ""
            if near_miss:
                lines.append(
                    f"  The closest text actually in the document is:\n{near_miss}\n"
                    f"  Diff against THAT, exactly as shown (check whitespace and JSON escaping)."
                )
    return "\n".join(lines)


def apply_edits(original_text: str, edits: list) -> EditApplyResult:
    """
    Apply every edit in `edits`, in order, each against the result of the
    previous one. Returns a result with resulting_text set only if every
    edit applied cleanly; otherwise resulting_text is None and every
    failure (not just the first) is listed in `failures`.
    """
    current_text = original_text
    failures = []

    for index, edit in enumerate(edits):
        old, new = edit.old_string, edit.new_string
        match_count = current_text.count(old)
        if match_count == 0 and "\\\\" in old:
            # Every backslash escaped once more than JSON asks, `\\\\(x\\\\)` for `\\(x\\)`: Haiku lost a round to it (T05,
            # 2026-12-29). Read so only when that is what the text holds; the new text was escaped the same way.
            halved = old.replace("\\\\", "\\")
            if current_text.count(halved):
                old, new, match_count = halved, new.replace("\\\\", "\\"), current_text.count(halved)

        if match_count == 0:
            failures.append(EditFailure(index=index, old_string=edit.old_string, reason="not_found"))
            continue
        if match_count > 1:
            failures.append(EditFailure(
                index=index, old_string=edit.old_string, reason="ambiguous", match_count=match_count,
            ))
            continue

        current_text = current_text.replace(old, new, 1)

    if failures:
        return EditApplyResult(succeeded=False, resulting_text=None, failures=failures)
    return EditApplyResult(succeeded=True, resulting_text=current_text, failures=[])
