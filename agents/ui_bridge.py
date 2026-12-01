"""
Lets a UI thread answer this project's interactive "You:" prompts
(Concierge, Planner, and planned_authoring.py's own delete-branch prompt),
in-process, without a person typing at a real terminal.

WHY THIS EXISTS, AND WHY IT'S NOT JUST agents/turn_bridge.py:
turn_bridge.py already solves an equivalent problem for the live-test
skill — an outside PROCESS (Claude Code) answers input() prompts by
polling two small files, since it genuinely has no other way to reach
into this project's Python process. ui/app.py doesn't have that
constraint: it runs the pipeline in a background THREAD of the same
Streamlit process, so an in-memory queue.Queue is simpler and faster than
file polling, with no disk I/O or latency. Kept as its own module rather
than folding into turn_bridge.py — the two have genuinely different
constraints (cross-process vs. same-process), and turn_bridge.py's own
docstring is written specifically around the live-test use case;
conflating the two would make both harder to read later.

HOW IT WORKS: every "You:" prompt in the pipeline calls input(), so no
pipeline file needs to know a UI exists. This module replaces the builtin
input() once, for the whole process, with a dispatcher. Each run of the
pipeline brings its own channel: a queue the UI puts the user's replies
on, and an event that says "this run is waiting for a reply". The
dispatcher looks up which run is asking (a context variable, the same
mechanism agents/session.py uses to know whose run it is) and serves that
run from its own channel.

WHY ONE CHANNEL PER RUN (cleanup review D1, 2026-10-02): this used to
replace input() with a function tied to ONE run's queue, for the whole
process. A second browser tab that started its agents replaced it again,
so from then on the first tab's agents waited on the second tab's queue:
the first tab's replies reached nobody, and the second tab's could reach
the first tab's agents. Now a second tab only adds its own channel.

A thread with no channel (anything not started as a UI run) gets whatever
input() was before the dispatcher went in, so nothing else changes.

WAITING IS ALSO AN EVENT: the run's `awaiting_event` is set while it waits,
and the session's live stream gets a "waiting" event at both ends of the
wait (agents/event_stream.py), so a front end that is pushed to needs no
flag of its own.

WHICH PROMPT IS OPEN (web app phase 0, tech plan section 2.2 item 6): the
"waiting" event also says what kind of prompt it is, so a front end draws
the right control instead of guessing from the last status line: "chat"
(a Concierge or Planner turn), "build_pause" (the pause before a build
round, answered with Continue) or "yes_no". Read off the prompt text the
pipeline passes to input() (prompt_kind_of); tests/test_ui_bridge.py pins
the call sites' texts so a reworded prompt can't silently become "chat".

A STOP WHILE WAITING FOR A REPLY: the dispatcher checks the run's Stop
(agents/run_control.py) before it waits and after it wakes. The UI's Stop
also calls wake(), so a run blocked waiting for a reply notices the Stop
at once instead of at the next message.
"""

import builtins
import contextlib
import contextvars
import queue
import threading
from dataclasses import dataclass, field
from typing import Iterator, Optional

from agents.event_stream import WAITING
from agents.progress_log import emit_run_event
from agents.run_control import check_stop

# The kinds of prompt a run can be waiting at (see WHICH PROMPT IS OPEN above).
CHAT_PROMPT = "chat"
BUILD_PAUSE_PROMPT = "build_pause"
YES_NO_PROMPT = "yes_no"


def prompt_kind_of(prompt: str) -> str:
    """
    Which kind of prompt an input() call is, from the text the pipeline
    passes it: agents/planned_authoring.py's build-round pause ("Press Enter
    to continue...") and its delete-branch question ("... (yes/no): "); every
    other prompt is a chat turn ("You: ").
    """
    text = (prompt or "").strip().lower()
    if text.startswith("press enter to continue"):
        return BUILD_PAUSE_PROMPT
    if text.endswith("(yes/no):"):
        return YES_NO_PROMPT
    return CHAT_PROMPT


# Put on a run's queue by wake(): it wakes a run waiting for a reply without
# giving it one, so the waiting input() can notice a Stop.
_WAKE_UP = None


@dataclass(frozen=True)
class InputChannel:
    """One run's way of receiving the user's replies."""

    # Where the UI puts each reply the user sends.
    input_queue: "queue.Queue"
    # Set for exactly as long as this run is waiting for a reply.
    awaiting_event: threading.Event
    # {"kind": ...}: which kind of prompt is open, written BEFORE awaiting_event
    # is set, so whoever sees the run waiting can already read the kind.
    open_prompt: dict = field(default_factory=dict)
    # Set while a first message is on its way to this run's first chat prompt
    # (the web app's run host sends it as soon as one opens: a New question's
    # description, the Guide's hand-over, a batch's brief). None: never.
    first_message_coming: Optional[threading.Event] = None


# The channel of the run the code calling input() belongs to; None outside a UI run.
_CURRENT_CHANNEL: contextvars.ContextVar = contextvars.ContextVar("ui_input_channel", default=None)

# What input() was before the dispatcher replaced it: the answer for a
# thread with no channel.
_fallback_input = None
_install_lock = threading.Lock()


def _dispatching_input(prompt: str = "") -> str:
    """The replacement input(): the asking run's next reply, from its own channel."""
    channel = _CURRENT_CHANNEL.get()
    if channel is None:
        return _fallback_input(prompt)
    kind = prompt_kind_of(prompt)
    channel.open_prompt["kind"] = kind
    channel.awaiting_event.set()
    # The same fact as a typed event, for a front end that is pushed to
    # rather than asking (agents/event_stream.py).
    emit_run_event(WAITING, waiting=True, prompt_kind=kind)
    try:
        while True:
            check_stop()
            message = channel.input_queue.get()  # blocks until the UI supplies a reply (or wakes it)
            check_stop()
            if message is not _WAKE_UP:
                return message
    finally:
        channel.awaiting_event.clear()
        emit_run_event(WAITING, waiting=False)


def _install_dispatcher() -> None:
    """Put the dispatcher in place of input(), once per process; safe to call again."""
    global _fallback_input
    # Locked: two tabs starting their agents at the same moment must not
    # both save the other's dispatcher as "the input() from before".
    with _install_lock:
        if builtins.input is _dispatching_input:
            return
        _fallback_input = builtins.input
        builtins.input = _dispatching_input


@contextlib.contextmanager
def ui_input(
    input_queue: "queue.Queue[str]", awaiting_event: threading.Event, open_prompt: Optional[dict] = None,
    first_message_coming: Optional[threading.Event] = None,
) -> Iterator[InputChannel]:
    """
    Answer every input() made inside this block from `input_queue`, and set
    `awaiting_event` while one is waiting. `open_prompt`, when given, is
    the dict the dispatcher writes the open prompt's kind into ("kind").
    `first_message_coming`: see InputChannel and first_message_on_its_way().

    ENTER IT ON THE PIPELINE'S OWN THREAD, like agents/session.py's
    use_session: a channel belongs to the thread (strictly, the context)
    that set it, which is exactly what keeps two tabs' runs apart. Entered
    on the thread that STARTS the pipeline, the pipeline would see no
    channel and fall back to the real input(), which blocks on a terminal
    nobody is typing at.
    """
    _install_dispatcher()
    channel = InputChannel(
        input_queue=input_queue, awaiting_event=awaiting_event,
        open_prompt=open_prompt if open_prompt is not None else {},
        first_message_coming=first_message_coming,
    )
    token = _CURRENT_CHANNEL.set(channel)
    try:
        yield channel
    finally:
        _CURRENT_CHANNEL.reset(token)


def first_message_on_its_way() -> bool:
    """
    Whether a first message is on its way to the calling run's first chat
    prompt. An agent that would open with a call of its own lets its opening
    ride on that message instead (agents/planning_session.py): opening first,
    it answered twice, the first time knowing only the question's file name
    (Michele's chat of 2026-11-30). False outside a UI run.
    """
    channel = _CURRENT_CHANNEL.get()
    coming = channel.first_message_coming if channel is not None else None
    return coming is not None and coming.is_set()


def wake(input_queue: "queue.Queue[str]") -> None:
    """
    Wake the run reading from `input_queue` if it is waiting for a reply,
    without giving it one. Called after its Stop is set, so the waiting
    input() raises RunStopped now (see _dispatching_input).
    """
    input_queue.put(_WAKE_UP)
