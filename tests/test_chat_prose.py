"""
How the chat reads an agent's words (webapp/web/src/chat/ChatPanel.tsx's Prose) and how the
question page shows its plan (pages/ConversationPage.tsx's PlanCard). Read from the source, as
tests/test_webapp_settings.py reads the pages: the front end has no test runner of its own.

Found by tester D on the installed 0.4.0, 2026-12-04, in a real Planner review.
"""
import re
from pathlib import Path

WEB_SRC = Path(__file__).resolve().parent.parent / "webapp" / "web" / "src"


def _code(path: str) -> str:
    """A front-end file without its comments."""
    text = (WEB_SRC / path).read_text(encoding="utf-8")
    return re.sub(r"^\s*//.*$", "", re.sub(r"/\*.*?\*/", "", text, flags=re.S), flags=re.M)


def _function(source: str, name: str) -> str:
    start = source.index(f"function {name}(")
    return source[start:source.index("\n}\n", start)]


def test_a_numbered_item_alone_in_its_block_keeps_its_own_number():
    # "1. …\n\n2. …\n\n3. …": each item is a block of its own, and each showed as "1.".
    prose = _function(_code("chat/ChatPanel.tsx"), "Prose")
    assert "<ol key={i} start={start}>" in prose
    assert "parseInt(lines[0]" in prose


def test_markdown_escapes_outside_code_lose_their_backslash_and_nothing_else_does():
    # "42\*x^5" showed with its backslash. Only \* \_ \# are read; LaTeX's \( \) stays as it is.
    source = _code("chat/ChatPanel.tsx")
    unescape = _function(source, "unescapeMarks")
    assert r"/\\([*_#])/g" in unescape
    inline = _function(source, "inline")
    # Plain text and bold are unescaped, `code` is shown exactly as written.
    # Since 2026-12-28 the words between the marks go through plain(), which also makes questions links.
    plain = _function(source, "plain")
    assert "...plain(text.slice(last, m.index)" in inline and "...plain(text.slice(last)" in inline
    assert plain.count("markTerms(unescapeMarks(") == plain.count("markTerms(") == 2, "no words reach the page unescaped"
    assert "{inline(t.slice(2, -2), line)}" in inline
    assert "const code = t.slice(1, -1);" in inline and "<code key={m.index}>{code}</code>" in inline
    assert "unescapeMarks" not in inline


def test_a_long_word_in_the_chat_s_plan_rows_breaks_instead_of_widening_the_chat():
    # A reference sheet's path in the plan card made the chat scroll sideways by 30 px.
    css = (WEB_SRC / "styles" / "components.css").read_text(encoding="utf-8")
    rule = re.search(r"^\.plan-rows dd \{([^}]*)\}", css, flags=re.M)
    assert rule and "overflow-wrap: anywhere" in rule.group(1)


def test_the_author_s_note_closes_its_writing_step_on_the_build_card():
    # A finished build card showed "Attempt 1 of 3 · writing the draft" still under way, above the
    # AI author's note: the note came without closing the step, and nothing closed it afterwards.
    source = _code("chat/transcript.ts")
    at = source.index('text: "The AI author\'s note"')
    before = source[at - 400:at]
    assert 'last.state === "current" && last.text.includes("writing the draft")) last.state = "done"' in before


def test_the_question_page_s_plan_reads_its_lists_as_the_chat_does():
    # Its "- " lines showed as raw dashes, under a blank line, while the chat's plan card drew a list.
    card = _function(_code("pages/ConversationPage.tsx"), "PlanCard")
    assert '<div className="plan-card__text"><Prose text={s.body} /></div>' in card
