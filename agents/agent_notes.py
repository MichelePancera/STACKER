"""
Notes to an agent while it works: the person's word to the Author (or the
Planner) during a build, without waiting for the build to end (batch work
plan, session 2; Michele's decisions 5 and 6, 2026-10-22).

WHY A QUEUE OF ITS OWN, NOT A REPLY: a reply answers an open prompt, and only
an open one (agents/app_service.py's _hand_over, the queued-reply fix of
2026-10-07). A note answers nothing: it is posted while the agents work and
waits until the agent it is for takes its next step. Keeping the two apart is
what lets a note never be taken by the build-round pause or a yes/no question.

WHEN THE AGENT READS IT (decision 5): at its next step, nothing cancelled.
- In the middle of a call: after the results of its tool calls
  (agents/backend.py, agents/openai_backend.py), so the model reads the note
  before it goes on.
- At the start of a call: added to the end of the call's message. That covers
  a note sent while the STACK checks run (the Author's next attempt) or after
  its last step (the next round).

A NOTE ONCE READ STAYS READ: each Author attempt is a fresh call that keeps no
history (agents/authoring_loop.py), so a note read in attempt 1 would be gone
by attempt 2. A note is therefore repeated at the start of every later call
of the same agent, until the next review closes the build round
(for_review()).

A CONVERSATION KEEPS ITS NOTES INSTEAD (session 5, 2026-10-22): a call made
with a conversation history (the Planner, planning or reviewing) is not given
its earlier notes again. The backend says which notes a call read
(AgentResponse.notes_read), and the conversation keeps them in its history,
with the message they came with (agents/planning_session.py), so the Planner
reads each note once, where it arrived, on every later turn. Before, a note
to a planning Planner was repeated at the end of every later message, as if
just sent, until a build's review closed it.

THE REVIEW SEES THEM ALL: for_review() gives the Planner every note of the
round (to the Author, read or not, and to the Planner itself), and counts the
Planner's own as read there. A note to the Author it hasn't read yet stays
waiting: the Author reads it at the start of its next round, if there is one.

A NOTE BELONGS TO ITS QUESTION (fix session, 2026-10-22, B4): the box lasts
the whole sitting, which can hold several questions. So a round's start
closes the notes already read (a Planner note read while planning: its
conversation keeps it, and the review must not list it again); the end of a
question's session closes them all, so the next question's agents never read
them; and the translation pass starts with them all closed, so its Author
reads only notes sent during the pass (close_notes(), begin_round()).

WHOSE BOX: a context variable, like agents/run_control.py's Stop, entered on
the run's own thread (agents/app_service.py's AgentRun._run). A run with no
box (every terminal run) reads no notes, and take_notes() costs nothing.

REUSED BY THE ORCHESTRATOR (session 5): it posts to a busy Planner with
sender="orchestrator"; the same delivery applies. The words the agent reads
name the sender (_SENDERS).
"""

import contextlib
import contextvars
import threading
from dataclasses import dataclass
from typing import Iterator, Optional

from agents.progress_log import emit

# Who a note can go to from the interface (decision 6). The box itself takes any agent name.
NOTE_RECIPIENTS = ("author", "planner")

# A note's states.
WAITING, READ = "waiting", "read"

# --- The lines the agents read (settled with Michele, 2026-10-22) ---------------------
# How the sender is named to the agent.
_SENDERS = {"person": "the person", "orchestrator": "the orchestrator"}
# One note, as the agent reads it in its input.
NOTE_LINE = "Note from {sender}, sent while you work{rule}:\n{text}"
# What the Author is told with each note: here, not in its prompt, so it costs nothing
# when there is no note (the prompt's size cap, tests/test_author.py, was 12 characters away).
_NOTE_RULE = {"author": " (it comes before the plan; report what it changed in DEVIATIONS)"}
# The review's section (agents/retrieved_authoring.py's summarize_build_result).
REVIEW_HEADING = "Notes sent during this build:"
REVIEW_LINE = {
    ("author", READ): "- To the Author, read: {text}",
    ("author", WAITING): "- To the Author, not read yet (it gets it next round): {text}",
    ("planner", READ): "- To you: {text}",
}


@dataclass
class Note:
    """One note: who it is for, its words, who sent it, and where it stands."""

    number: int
    to: str
    text: str
    sender: str = "person"
    state: str = WAITING
    # Read, and then shown to a review: its round is over, so it isn't repeated
    # in the agent's later calls, nor listed by a later review.
    closed: bool = False


def note_text(note: Note) -> str:
    """The note as the agent reads it."""
    return NOTE_LINE.format(sender=_SENDERS.get(note.sender, note.sender), rule=_NOTE_RULE.get(note.to, ""),
                            text=note.text.strip())


class NoteBox:
    """
    One run's notes, in the order they were posted. Thread-safe: the
    interface posts from its own thread while the run's thread takes them.
    """

    def __init__(self):
        self._notes: list = []
        self._lock = threading.Lock()

    def post(self, to: str, text: str, sender: str = "person") -> Note:
        """A new note for `to`, waiting for that agent's next step."""
        with self._lock:
            note = Note(number=len(self._notes) + 1, to=to, text=text, sender=sender)
            self._notes.append(note)
            return note

    def notes(self) -> list:
        """Every note so far (copies), oldest first."""
        with self._lock:
            return [Note(**vars(note)) for note in self._notes]

    def take(self, agent: str, repeat_read: bool) -> tuple:
        """
        (to show, newly read): the notes for `agent` it reads now. Its waiting
        notes become read; with `repeat_read`, the ones it read earlier in this
        round come first (the start of a call: see A NOTE ONCE READ STAYS READ).
        """
        with self._lock:
            mine = [n for n in self._notes if n.to == agent and not n.closed]
            fresh = [n for n in mine if n.state == WAITING]
            earlier = [n for n in mine if n.state == READ] if repeat_read else []
            for note in fresh:
                note.state = READ
            return earlier + fresh, fresh

    def for_review(self) -> tuple:
        """
        (shown, newly read): the round's notes for the Planner's review
        (copies), and those of the Planner's it reads here for the first
        time. Shown: every note not closed. The Planner's own count as read
        here. Each read note is closed; a note to the Author not read yet
        stays waiting for its next call, and the next review lists it again,
        read by then.
        """
        with self._lock:
            shown = [n for n in self._notes if not n.closed]
            fresh = [n.number for n in shown if n.to == "planner" and n.state == WAITING]
            for note in shown:
                if note.to == "planner":
                    note.state = READ
                note.closed = note.state == READ
            return [Note(**vars(note)) for note in shown], fresh

    def begin_round(self) -> None:
        """A build round starts: every note already read is closed (its own round, or the planning conversation, had it)."""
        with self._lock:
            for note in self._notes:
                if note.state == READ:
                    note.closed = True

    def close_all(self) -> None:
        """Every note so far is closed: read or not, no later call reads it and no later review lists it."""
        with self._lock:
            for note in self._notes:
                note.closed = True


# The box of the run the code calling this belongs to; None for a run that has none.
_NOTE_BOX: contextvars.ContextVar = contextvars.ContextVar("run_note_box", default=None)


@contextlib.contextmanager
def listening_for_notes(box: NoteBox) -> Iterator[None]:
    """
    Make every agent call inside this block read `box`'s notes. Enter it on
    the run's own thread, as agents/run_control.py's stoppable(): a new
    thread doesn't inherit it.
    """
    token = _NOTE_BOX.set(box)
    try:
        yield
    finally:
        _NOTE_BOX.reset(token)


def current_box() -> Optional[NoteBox]:
    """This run's box, None outside a run that has one."""
    return _NOTE_BOX.get()


def begin_round() -> None:
    """A build round starts (see A NOTE BELONGS TO ITS QUESTION); nothing without a box."""
    box = _NOTE_BOX.get()
    if box is not None:
        box.begin_round()


def close_notes() -> None:
    """The notes so far are over: a question's session ended, or the translation pass starts."""
    box = _NOTE_BOX.get()
    if box is not None:
        box.close_all()


def take_notes(agent: str, start_of_call: bool, repeat_read: Optional[bool] = None) -> str:
    """
    The text to add to `agent`'s input now, "" when there is none: at the
    start of a call, its waiting notes and the ones it read earlier this
    round; in the middle of one, its waiting notes only. `repeat_read`
    False: the waiting ones only, at the start of a call too (a call with a
    conversation history, which keeps the notes it read: see A CONVERSATION
    KEEPS ITS NOTES). Each note read for the first time goes on the
    transcript ("note_read"), so the build card can say so.
    """
    box = _NOTE_BOX.get()
    if box is None:
        return ""
    shown, fresh = box.take(agent, repeat_read=start_of_call if repeat_read is None else repeat_read)
    for note in fresh:
        emit(agent, "note_read", f"Read note {note.number}.", console=False, number=note.number)
    return "\n\n".join(note_text(note) for note in shown)


def with_notes(message: str, agent: str, repeat_read: bool = True) -> str:
    """`message` with `agent`'s notes added at its end (the start of a call), unchanged when there are none."""
    notes = take_notes(agent, start_of_call=True, repeat_read=repeat_read)
    return f"{message}\n\n{notes}" if notes else message


def as_kept(message: str, notes_read: str) -> str:
    """
    What a conversation keeps in its history for one turn: the message, then
    the notes the call read (AgentResponse.notes_read), as the agent read them.
    """
    return f"{message}\n\n{notes_read}" if notes_read else message


def review_notes_text() -> str:
    """
    The review's section on this round's notes, "" when there were none
    (agents/retrieved_authoring.py's summarize_build_result shows it). The
    Planner's own notes are read here: each goes on the transcript too.
    """
    box = _NOTE_BOX.get()
    if box is None:
        return ""
    notes, unread = box.for_review()
    lines = []
    for note in notes:
        template = REVIEW_LINE.get((note.to, note.state))
        if template is None:
            continue  # a note to an agent other than the two the interface offers
        if note.number in unread:
            emit("planner", "note_read", f"Read note {note.number}.", console=False, number=note.number)
        line = template.format(text=note.text.strip())
        if note.sender != "person":
            line += f" (from {_SENDERS.get(note.sender, note.sender)})"
        lines.append(line)
    return "\n".join([REVIEW_HEADING, *lines]) if lines else ""
