"""
The thinking an agent is producing RIGHT NOW, readable by the UI mid-call.

WHY THIS EXISTS (Michele, 2026-09-01, watching a live Author round):
The terminal streams an agent's thinking token-by-token as it arrives (see
agents/backend.py's call_model), but the UI only learns about thinking from
the session's progress log — and the complete-thinking record is only
appended there AFTER the whole API call finishes. An Author turn can run for
minutes, so the browser sat on "Working… ⏳" while the terminal next to it
was showing exactly what the Author was reasoning about. Michele asked for
the same live view in the UI.

WHY NOT JUST EMIT PARTIAL "thinking" RECORDS TO THE PROGRESS LOG:
The progress log is this project's durable, replayable transcript (see
agents/progress_log.py and ui/chat_panel.py's _render_transcript) — appending a
growing-prefix snapshot every second would bury it in hundreds of
near-duplicate records that mean nothing after the run, and every reader of
the log (the UI's transcript, the experiments/ record) would have
to learn to skip them. In-flight thinking is transient state, not history —
so it lives apart, and the one durable "thinking" record per call keeps
landing in the log exactly as before.

WHERE IT LIVES: in the session's live event stream (agents/event_stream.py),
as a slot each new piece overwrites. Until 2026-10-02 it was a side file
beside the session's log, which the page re-read every second; the stream
(cleanup review D5) put it in memory, beside everything else a front end
reads. Belonging to the session, it inherits agents/session.py's
per-session isolation, the test suite's included (tests/conftest.py's
isolated_session).

HOW IT WORKS: while a call streams, the backend hands over the full
thinking-so-far (throttled — the page only looks once a second); when the
call ends, the backend clears it just before emitting the durable record,
so the UI swaps the live bubble for the logged one instead of briefly
showing both.
"""

import contextlib
import contextvars
import html
import re
import time
import weakref

from agents.session import current_session

# The page looks once a second (ui/session_watch.py) — handing over more
# often than twice that buys nothing and just churns the page's redraws.
_MIN_SECONDS_BETWEEN_WRITES = 0.5

# Last hand-over time per stream (not one shared value: two sessions in one
# process — the web-service case agents/session.py exists for — must not
# throttle each other's updates). Weak, so a finished session's stream goes.
_last_write_times = weakref.WeakKeyDictionary()


def update_live_thinking(agent: str, thinking_so_far: str) -> None:
    """
    Put everything the agent has thought so far in this call where the
    current session's front end can read it. Called once per streamed
    thinking token (see agents/backend.py) — the throttle below is what
    makes that cheap.
    """
    stream = current_session().events
    if stream in _questions and _questions[stream]:
        return  # the question itself is on show (showing_the_question)
    now = time.monotonic()
    if now - _last_write_times.get(stream, 0.0) < _MIN_SECONDS_BETWEEN_WRITES:
        return
    _last_write_times[stream] = now
    stream.set_live_thinking(agent, thinking_so_far)


# The question being written, per stream, while the Guide has one written at once: "" until its text begins.
_questions = weakref.WeakKeyDictionary()
QUESTION = "question"  # the "agent" of a live piece that is the question's own text, not anybody's thinking
_QUESTION_TEXT = re.compile(r"^QUESTIONTEXT:[ \t]*\n(.*?)(?=^[A-Z][A-Z ]*(?: \w+)?:|\Z)", re.S | re.M)


@contextlib.contextmanager
def showing_the_question():
    """
    While this is open, the text of the question the Author writes is on show as it comes: it is the first
    thing it writes, a few seconds in, and a blind tester in a hurry gave up at 35 seconds of "Writing the
    question…" with nothing to read (2026-12-28). Read from the Author's streamed answer by update_live_answer.
    When the call ends the text goes into the transcript (`question_so_far`), so that a repair's thinking shows in
    its turn: kept on show, the text hid four minutes of work from Michele (2026-12-29).
    """
    stream = current_session().events
    _questions[stream] = ""
    try:
        yield
    finally:
        _questions.pop(stream, None)
        stream.clear_live_thinking()


_hearing: contextvars.ContextVar = contextvars.ContextVar("hearing_the_answer", default=None)


@contextlib.contextmanager
def hearing_the_answer(heard):
    """`heard(answer so far)` for each piece of the answers streamed in here: a list shown as it is written."""
    token = _hearing.set(heard)
    try:
        yield
    finally:
        _hearing.reset(token)


def update_live_answer(answer_so_far: str) -> None:
    """The answer a call has streamed so far (the backends call it for each piece): shown only inside showing_the_question."""
    from agents import draft_parts, first_look
    first_look.look(answer_so_far)
    draft_parts.follow(answer_so_far)
    if _hearing.get() is not None:
        _hearing.get()(answer_so_far)
    stream = current_session().events
    if stream not in _questions:
        return
    text = question_so_far(answer_so_far)
    if len(text) <= len(_questions[stream]):
        return  # nothing new
    _questions[stream] = text
    stream.set_live_thinking(QUESTION, text)


def _with_boxes(text: str) -> str:
    """A box for each value STACK will put in, "[graph]" for a drawing: the command is for a formula only, and a plot stood as "\\square" (T50, 2026-12-30)."""
    text = re.sub(r"\{@\s*(?:plot|draw)\w*\(.*?@\}", "[graph]", text, flags=re.S)
    parts = re.split(r"(\\\(.*?(?:\\\)|\Z)|\\\[.*?(?:\\\]|\Z))", text, flags=re.S)
    return "".join(re.sub(r"\{[@#].*?[@#]\}", r"\\square " if at % 2 else "□", part, flags=re.S) for at, part in enumerate(parts))


def question_so_far(answer: str) -> str:
    """The question's text in an Author's answer, as words and formulas: a box where STACK will put a random value."""
    found = _QUESTION_TEXT.search(answer)
    if found is None:
        return ""
    text = _with_boxes(found.group(1))
    text = re.sub(r"\n[A-Z]+[A-Z ]*\Z", "", text)  # the next field's label, half written
    text = re.sub(r"\{[@#][^}]*\Z|<[^>]*\Z|\[\[[^\]]*\]?\Z", "", text)  # a piece cut in the middle
    text = re.sub(r"\[\[input:\w+\]\]", " ____ ", text)
    text = re.sub(r"\[\[[^\]]*\]\]", "", text)
    text = re.sub(r"</(p|div|li|h\d|tr)>|<br\s*/?>", "\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    if text.count("\\(") > text.count("\\)"):
        text = text[:text.rindex("\\(")]
    if text.count("\\[") > text.count("\\]"):
        text = text[:text.rindex("\\[")]
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def clear_live_thinking() -> None:
    """
    Nothing in flight any more — called when a call's streaming is over,
    just BEFORE the durable "thinking" record is emitted to the progress
    log (order matters: cleared-then-emitted means a page look landing
    between the two shows neither for under a second, where emitted-then-
    cleared would show the same thinking twice, as a live bubble AND a
    logged one).
    """
    stream = current_session().events
    stream.set_live_draft([])
    written = _questions.get(stream)
    if written:
        from agents.progress_log import emit
        _questions[stream] = ""
        emit("author", "question_so_far", written, console=False)
    stream.clear_live_thinking()
    # Forget the throttle stamp so the next call's very first token shows
    # immediately instead of waiting out a stale half-second window.
    _last_write_times.pop(stream, None)


def read_live_thinking(session=None):
    """
    What `session` (by default the current one) is thinking right now:
    (agent_label, thinking_so_far), or None when nothing is in flight —
    or when a call has started thinking but has no text yet.

    Takes the session explicitly because the reader is usually the UI's
    own thread, which isn't inside the pipeline's use_session() block but
    holds the session object directly.
    """
    return (session or current_session()).events.live_thinking()
