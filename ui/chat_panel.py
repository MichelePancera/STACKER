"""
The chat panel of the dev UI: the transcript (agents' replies, thinking,
status lines), the thinking in flight, the reply box, and the run's state
in plain words — the start buttons, Stop, Continue, a crash, the end of a
sitting. The run itself is agents/app_service.py's AgentRun; this module
only draws it. Laid out by ui/app.py.
"""

import html

import streamlit as st

from agents import agent_registry
from agents.app_service import ReplyRefused
from agents.concierge_session import describe_concierge_intro
from agents.question_editor import human_readable_part_of_change
from ui.navigation_row import _planner_request_for_selection, _selection_note, _send_navigation
from agents.run_status import activity_line, describe_crash, describe_session_ending
from ui.session_watch import POKE_KEYS


# Thinking blocks can be very long (Author's especially, since it reasons
# about the STACK XML directly) — truncated rather than shown in full, per
# Michele's own request to see thinking but not the full XML it sometimes
# contains. Not real XML-detection, just a length cap; simplest thing that
# keeps a giant thinking block from dominating the page.
_THINKING_TRUNCATE_CHARS = 800

# agent_label values that ever appear on a "message" event (see
# agents/backend.py) — used only to pick a sane fallback chat-bubble role
# if something unexpected shows up; every real message event already uses
# one of these.
_CHAT_AGENTS = set(agent_registry.names())

# st.chat_message(role) shows a real name/icon only for a few roles it
# knows by convention ("user", "assistant"); for anything else — every one
# of our own agent names — it falls back to a single capital letter (the
# "C"/"P"/"A"/"R" Michele actually saw). This is what fixes that: a real
# label written into the bubble, plus an emoji avatar so the letter never
# renders at all. "user"/"assistant" get real names too, for the same
# reason (the transcript's own fallback role — see _render_transcript).
_AGENT_DISPLAY_NAMES = {
    **{agent.name: agent.title for agent in agent_registry.AGENTS},
    "user": "You",
    "assistant": "Assistant",
    # Non-chat-bubble emitters (agents/progress_log.py) that still land in
    # the transcript's status-line fallback below — .capitalize() alone
    # would show "Pipeline"/"Stack_api", so they get the same treatment.
    "pipeline": "Pipeline",
    "stack_api": "STACK-API",
}

_AGENT_AVATARS = {
    "concierge": "🧭",
    "planner": "🗂️",
    "retriever": "🔍",
    "author": "✍️",
}


def _display_name(role: str) -> str:
    return _AGENT_DISPLAY_NAMES.get(role, role.capitalize())


def _human_readable_part(agent: str, text: str) -> str:
    """
    The part of an agent's reply actually meant for a human — "" if the
    whole thing is a machine-readable control block.

    CONFIRMED REAL, LIVE (2026-07-16): Michele's own session showed him a
    chat bubble reading "MODE: EDIT SAVE_PATH: (not applicable)
    RELATIVE_PATH: algebra/... RESUME_BRANCH: (not applicable)
    STOP_AFTER_CREATION: (not applicable)". Blocks like that were how an
    agent signalled a decision to its orchestration loop — never
    conversation, but this file rendered every `message` event as a bubble
    regardless, because agents/backend.py logs one for every call it makes
    and cannot know which are signals. Measured across this project's whole
    history: 54 of 294 bubbles (18%) were this, from all three agents — not
    a Concierge-only quirk.

    CONCIERGE NO LONGER NEEDS HANDLING HERE (2026-07-31): its four
    decisions became typed tool calls, so a decision no longer travels in
    the message text at all and there is nothing left to hide — the reply
    that accompanies one is ordinary prose meant for the user. That's the
    same failure this function exists for, fixed at the source rather than
    filtered downstream. Planner still writes its decision as text, so its
    case stays.

    WHY THIS RETURNS TEXT RATHER THAN A YES/NO:
    Hiding the whole message is the obvious fix and is wrong. An agent can
    write real prose and then append machine output — so a boolean "is this
    a signal" would silently throw away exactly the most valuable messages
    in the transcript.

    Nothing is lost by dropping a pure block: it is immediately followed by
    a status line saying the same thing in human terms ("User approved the
    result after round N"), which _render_transcript renders as a muted
    caption.

    PLANNER NEEDS NO FILTER SINCE 2026-08-10: its decisions are tool calls
    now (see agents/planner.py's signal tools), so a Planner reply's text
    is only ever conversation — there is no DECISION block left to strip.
    The looks_like/strip pair this used to call is gone with the format.
    """
    if agent == "retriever":
        # The Retriever's whole reply is a machine-readable SELECTED: list
        # of sheet paths (see agents/retriever.py). What it chose is already
        # shown as a status line by agents/retrieved_authoring.py's own
        # emit(), in human terms, so the raw block adds nothing.
        return ""
    if agent == "author":
        # Author never writes prose to the user — every reply is a diff or a
        # full rewrite, sometimes with a DEVIATIONS note appended, which is
        # the only part worth showing. See human_readable_part_of_change().
        return human_readable_part_of_change(text)
    return text


def _render_live_thinking(agent: str, thinking_so_far: str) -> None:
    """
    The thinking an agent is producing RIGHT NOW, rendered as the newest
    bubble in the transcript (Michele, 2026-09-01: the terminal streamed the
    Author's thinking live while the UI sat on the status line for the whole
    multi-minute call — he wanted the same view here). Fed by the thinking
    in flight in the session's event stream (agents/live_thinking.py), which
    the chat fragment re-reads each time the page's watcher sees it change;
    once the call finishes, it is cleared and the complete thinking arrives
    as a normal logged record, so this bubble is seamlessly replaced by the
    durable one below.

    Shown in a fixed-height scrollbox pinned to the NEWEST line, holding the
    whole thinking-so-far. The first version showed an 800-char tail as a
    plain blockquote instead — Michele, on its first real run (2026-09-01):
    "I can only see a few lines of the thinking at a time." A plain block
    can't simply be made bigger, because it has no scrollbar of its own: a
    tail long enough to be worth reading would grow taller than the chat
    panel's 650px viewport and push its own newest lines out of sight. So:
    a box of fixed height, full text inside, and `column-reverse` on the
    box — the standard chat-log CSS trick that anchors a scrollable
    element's origin to its bottom — so the newest lines are always in
    view with no scrolling, and everything earlier is one scroll-up away.
    Streamlit leaves the DOM alone on a tick whose content didn't change,
    so scrolling back isn't fought by the 1s refresh while the stream is
    quiet; when new tokens do arrive the box snaps back to the newest line,
    which is exactly what a live view should do.

    Built as one single-line HTML string, escaped: markdown's own HTML-block
    parsing ends at the first blank line, so raw newlines inside the div
    (and thinking is full of paragraph breaks) would dump the rest of the
    text outside the box as ordinary markdown — hence <br> instead of
    newlines, with pre-wrap keeping any indentation runs intact.
    """
    # Not a reading window like _THINKING_TRUNCATE_CHARS — the box shows
    # everything and scrolls. This only bounds the DOM re-sent each tick if
    # a truly enormous thinking stream comes through.
    if len(thinking_so_far) > 20000:
        thinking_so_far = "(…) " + thinking_so_far[-20000:]
    role = agent if agent in _CHAT_AGENTS else "assistant"
    body = html.escape(thinking_so_far).replace("\n", "<br>")
    with st.chat_message(role, avatar=_AGENT_AVATARS.get(role)):
        st.markdown(f"**💭 {_display_name(role)} thinking (live)…**")
        st.markdown(
            '<div style="display:flex; flex-direction:column-reverse; overflow-y:auto;'
            " max-height:340px; border-left:3px solid rgba(128,128,128,0.4);"
            ' padding-left:0.8em; opacity:0.85;">'
            f'<div style="white-space:pre-wrap;">{body}</div>'
            "</div>",
            unsafe_allow_html=True,
        )


def _render_transcript(records: list) -> None:
    """
    Render this session's WHOLE transcript so far, reconstructed fresh
    from its records every time this is called (records is always
    "everything since this sitting started" — AgentRun.records — never
    just "what's new"). Streamlit clears and
    redraws the whole page on every rerun, so re-deriving from a moving
    "only the new bit" offset would only ever show the latest batch and
    lose everything shown on a previous rerun — that was a real bug in an
    earlier version of this file. Three kinds of record:
    - event == "message": a complete agent reply (or the user's own,
      logged by this file itself right when submitted — see below) -> a
      real chat bubble, tagged by `agent`.
    - event == "thinking": shown too (Michele wants to see it, unlike a
      normal terminal-only detail) but truncated — Author's especially
      can be very long and sometimes reasons in raw XML, which will get
      its own visualization elsewhere later, not dumped in full here.
    - anything else -> a small muted status line. Deliberately not an
      explicit allowlist of event names, so this file doesn't need
      updating every time a new emit() call is added elsewhere in the
      pipeline.

    Also synthesizes one message that never goes through progress_log at
    all: Concierge's own opening instructions (see
    agents/concierge_session.py's describe_concierge_intro()) — Concierge
    makes no real call of its own before the user's first message, so
    without showing this text the chat just looks idle/broken until you
    type something. Computed fresh on every render (not cached), same as
    the terminal's own call site, so a bank added to question_banks.json
    mid-session shows up here without a page reload. Planner doesn't need
    the same treatment: it always makes a real opening call now, on both
    an EDIT and a brand-new question (see agents/planning_session.py's
    NEW_QUESTION_CONTEXT_TEMPLATE), so its first reply already shows up as
    a normal "message" event below.
    """
    with st.chat_message("concierge", avatar=_AGENT_AVATARS["concierge"]):
        st.markdown(f"**{_display_name('concierge')}**")
        # interface_controls=True: this UI has the navigation row (see
        # _render_navigation_row); the terminal, which shares this text,
        # doesn't, and its intro stays exactly as before.
        st.write(describe_concierge_intro(interface_controls=True))

    for record in records:
        role = record["agent"] if record["agent"] in _CHAT_AGENTS or record["agent"] == "user" else "assistant"
        if record["event"] == "message":
            visible = _human_readable_part(record["agent"], record["message"])
            if not visible.strip():
                continue  # pure signal to the orchestration layer — nothing here for a human
            with st.chat_message(role, avatar=_AGENT_AVATARS.get(role)):
                st.markdown(f"**{_display_name(role)}**")
                st.write(visible)
        elif record["event"] == "thinking":
            text = record["message"]
            if len(text) > _THINKING_TRUNCATE_CHARS:
                text = text[:_THINKING_TRUNCATE_CHARS] + "… (truncated)"
            with st.chat_message(role, avatar=_AGENT_AVATARS.get(role)):
                # st.caption alone (tried first) renders as small, faint
                # gray text — much subtler than the terminal's own dimmed
                # -but-clearly-labeled thinking style, easy to miss among
                # real messages. Bold label + blockquote is still visually
                # distinct from a real reply without being that subtle.
                st.markdown(f"**💭 {_display_name(role)} thinking:**")
                # Every line needs its own "> ", not just the first: markdown
                # ends a blockquote at the first unprefixed line, and 114 of
                # the 274 thinking records logged so far are multi-line — so
                # `f"> {text}"` quoted the opening line and dumped the rest as
                # ordinary body text, making thinking read like a real reply.
                st.markdown("\n".join(f"> {line}" for line in text.splitlines()))
        elif record["event"] == "draft_ready":
            # The full interactive embed lives in the side-by-side preview
            # panel now (see _render_preview_panel), not inline here — a
            # short pointer is enough context in the transcript itself.
            st.caption("📄 Draft ready for review — see the live preview panel →")
        elif record["event"] == "final_description":
            # agents/planner.py's describe_final_question() — a real Planner
            # call, but a one-shot internal write for the question's plan
            # file (see agents/planned_authoring.py), not a chat turn: the
            # user already approved the result by the time this runs. Full
            # text goes straight into the merge commit, same as before —
            # this is just a pointer instead of a second, redundant plan
            # bubble in the transcript. See agents/backend.py's
            # emit_event docstring for the 2026-07-24 fix this is part of.
            st.caption("📝 Final description written for the merge record.")
        elif record["event"] == "human_edit":
            # The user's own hand edit, committed from the editor panel (see
            # _render_editor_fragment) — a status line, not a bubble: it
            # isn't something they said, and the Planner is told about it
            # separately, at their next message.
            st.caption(f"✏️ {record['message']} — the Planner is told at your next message; see the live preview →")
        elif record["event"] == "build_round_pause":
            # CONFIRMED REAL, LIVE (2026-07-19): agents/planned_authoring.py's
            # _confirm_before_build_round() blocks on a real input() call
            # here (bridged to the reply box below, like every other prompt
            # — see agents/ui_bridge.py), but before this branch existed the
            # transcript gave no sign anything was expected: it just went
            # quiet right after Planner's "plan is final" message, which
            # read exactly like the run having silently died rather than
            # like a pause waiting on the user. This makes the pause itself,
            # and what to do about it, visible instead of invisible.
            #
            # Only fires at all when Planner actually had a real settings
            # suggestion for the upcoming round (see that function's own
            # docstring on the 2026-07-19 redesign away from an unconditional
            # pause) — so by the time this branch is reached, something
            # genuinely just changed; the message always leads with what.
            with st.chat_message(role, avatar=_AGENT_AVATARS.get(role)):
                st.markdown(f"**{_display_name(role)}**")
                st.text(record["message"])
                # A Continue button since 2026-10-02 (cleanup review D3): the
                # reply box asked for text that no agent ever read.
                st.info(
                    "⏸️ A setting just changed for this round — reviewed above. "
                    "Change anything else in the ⚙️ settings if you want to, then "
                    "press Continue below."
                )
        elif record["event"] == "navigation":
            # The interface's own controls at work (see _render_navigation_row
            # and agents/navigation_request.py) — the router's account of
            # where the user is being taken, or the row's own "sent" line.
            st.caption(f"🧭➡️ {record['message']}")
        elif record["event"] == "left":
            st.caption(f"⏸️ {record['message']}")
        elif (
            record["event"] == "tool_call"
            and record.get("tool_name") == "submit_review_decision"
            and (record.get("tool_input") or {}).get("final_description")
        ):
            # Since 2026-10-01 the approving call carries the merged
            # question's description (agents/planner.py's final_description)
            # — the same internal write the "final_description" branch above
            # points at, not something to read in the chat. The decision
            # stays visible; the description gets that branch's pointer.
            shown = {key: value for key, value in record["tool_input"].items() if key != "final_description"}
            st.caption(f"[{_display_name(record['agent'])}] submit_review_decision({shown})")
            st.caption("📝 Final description written for the merge record.")
        else:
            st.caption(f"[{_display_name(record['agent'])}] {record['message']}")


def _render_start_choice(run: dict) -> None:
    """
    The chat panel before any agent runs (Michele, 2026-09-30): start with
    the Concierge (free until the first message) or straight with the
    Planner on the picked question (a billed opening call).
    """
    st.markdown("**No agent is running.** Pick, preview and edit questions freely — nothing is billed.")
    request = _planner_request_for_selection()
    concierge_col, planner_col = st.columns(2)
    if concierge_col.button(
        "💬 Start with Concierge", width="stretch",
        help="Free until you send a message. It hears which question you're looking at with that message.",
    ):
        run["agents"].start()
        st.rerun(scope="app")
    if planner_col.button(
        "📝 Start with Planner", width="stretch", disabled=request is None,
        help="Pick a question first — a Planner session is about one." if request is None else
             "Open the Planner on the picked question. Its opening reply is a real, billed call. If the "
             "question has no open session yet (or several), the Concierge asks first.",
    ):
        run["agents"].start(then=request)
        st.rerun(scope="app")


@st.fragment
def _render_chat_fragment(run: dict) -> None:
    """
    The chat half of an in-progress session — transcript, status
    (error/finished/working), and the reply box — as one fragment,
    redrawn by the page's watcher (_watch_session) whenever the log or
    the agent thread's state changes, rather than the plain
    time.sleep()+st.rerun() polling loop this replaced.

    WHY THE OLD LOOP WASN'T ENOUGH — CONFIRMED REAL BUG (2026-07-14 live
    run): it only auto-reran while NOT showing the chat_input box (i.e.
    only in the "still working" branch) — the branch that shows
    chat_input, once entered, only reran again when the user actually
    submitted something. Nothing enforces which side of the race wins: if
    a rerun happened to land on "the run is waiting for a reply" a moment before
    the backend had actually finished producing and displaying its next
    reply (a real race between the background pipeline thread and
    Streamlit's own script execution, not a hypothetical one), the UI got
    permanently stuck showing a stale transcript and an apparently-idle
    reply box — even though the backend had already moved on to a whole
    new turn. Confirmed directly: the terminal and progress_log.jsonl
    both already had Planner's real reply, while the browser never
    displayed it and never would have without a manual page refresh.

    The fix was a fixed 1s timer on this fragment, regardless of which
    branch below is showing. Since 2026-09-30 the page's watcher does that
    job instead (it ticks every second whichever branch shows, and redraws
    this fragment when the log OR the thread's state moves — so the race
    above still can't leave it stale), and a quiet second no longer
    redraws anything: see ui/session_watch.py. Either way only THIS
    fragment reruns, not the whole page, so nothing the user is typing
    into the chat_input below is disturbed.

    WHY THE PREVIEW PANEL ISN'T IN HERE (split out 2026-07-23): it used to
    share this fragment's timer, which meant every tick tore down and
    rebuilt the preview iframe too — reloading its MathJax and Bootstrap
    CDN scripts and re-hitting the STACK API from the browser, once a
    second, whether or not the question on screen had changed. Confirmed
    real, live: Michele saw the whole UI go slow and flash gray/white on a
    steady cadence. It is its own fragment — see _render_preview_fragment().
    """
    # The watcher's way in (ui/session_watch.py): a hidden button whose click reruns this fragment.
    st.button("refresh chat", key=POKE_KEYS["chat"])
    agents = run["agents"]
    if not agents.started:
        _render_start_choice(run)
        return
    records = agents.records()
    # "Start with Planner" / "Save & start Planner": the request waits for
    # the Concierge's first prompt, then goes the way the Switch button's
    # does (AgentRun.start). A full-page rerun, so "Talking to" follows.
    queued = agents.take_queued_navigation()
    if queued is not None:
        _send_navigation(run, queued)
        st.rerun(scope="app")

    # Only while an agent is mid-call (AgentRun.live_thinking): thinking
    # left behind by a crashed run never renders as if someone were still
    # thinking.
    live = agents.live_thinking()

    with st.container(height=650):
        _render_transcript(records)
        if live is not None:
            _render_live_thinking(*live)

    # Plain words for every state below (agents/run_status.py, cleanup review
    # D2): the raw exception, "succeeded=True, stopped_reason=approved" and a
    # bare "Working… ⏳" said nothing a user could act on.
    if agents.error is not None:
        _render_crash(agents)
    elif agents.stopped:
        st.info(
            "⏹️ Stopped. Nothing more runs or is billed. Anything already committed stays on "
            "its question's branch, so an unfinished session can be picked up again from the "
            "Concierge."
        )
        _render_new_session_button()
    elif agents.finished:
        # A sitting can now cover several questions (the Concierge is a
        # hub the user returns to — see agents/planned_authoring.py), so
        # this reports each one rather than "the" outcome. Finishing here
        # means the user told the Concierge they were done, not that one
        # question ended.
        result = agents.result
        if result.sessions:
            st.success("Finished. This sitting's questions:")
            st.markdown("\n".join(
                f"- {describe_session_ending(session.relative_path, session.stopped_reason)}"
                for session in result.sessions
            ))
        else:
            st.info("Finished without working on any question.")
        _render_new_session_button()
    elif agents.awaiting and records and records[-1]["event"] == "build_round_pause":
        # A build-round pause (see _render_transcript's own
        # "build_round_pause" branch) isn't a conversational turn: whatever
        # is typed is discarded by agents/planned_authoring.py's
        # _confirm_before_build_round(). So a button, not a reply box
        # asking for text nobody reads (cleanup review D3, 2026-10-02).
        st.button("▶️ Continue", type="primary", key="continue_build", on_click=_continue_build, args=(run,))
    elif agents.awaiting:
        # A message that wasn't sent, said where it stays until the next
        # send. Not st.toast (Michele, 2026-10-07: "no reply"): the
        # st.rerun() below wiped the toast before it could be seen.
        if st.session_state.get("chat_not_sent"):
            st.warning(st.session_state.chat_not_sent)
        user_message = st.chat_input("Your reply")
        if user_message:
            # What the user is previewing, if it changed since the agent
            # last heard (see _selection_note). AgentRun.reply logs both
            # (the note apart, as a muted status line) and hands them over.
            note = _selection_note()
            st.session_state.chat_not_sent = ""
            try:
                sent = agents.reply(user_message, note=note)
            except ReplyRefused as refusal:  # text that would pass as a navigation request
                st.session_state.chat_not_sent = f"Not sent: {refusal}"
                sent = None
            if sent is False:
                # The prompt closed between drawing the box and sending (a
                # double submit, or Stop): nothing was sent, so say so.
                st.session_state.chat_not_sent = (
                    "Not sent: the agents weren't waiting for a reply any more. Send it again when they ask."
                )
            elif sent and note:
                st.session_state.nav_told = st.session_state.get("nav_previewed")
            # Fragment-scoped, not a full-page rerun — shows the
            # user's own message immediately instead of waiting for
            # the watcher's next look, without re-running anything outside
            # this fragment.
            st.rerun(scope="fragment")
    elif agents.stopping:
        # Between the click and the run unwinding: a model reply stops at
        # once, but a STACK check or a git step in progress finishes first.
        st.caption("⏹️ Stopping…")
    else:
        # Who is working on what (agents/run_status.py), with the Stop button
        # beside it. Redrawn by the watcher whenever the log or the live
        # thinking moves, so the line follows each step.
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            # width="content": the line would otherwise stretch and push Stop to the far edge.
            st.caption(f"⏳ {activity_line(records, live[0] if live else None)}", width="content")
            st.button(
                "⏹️ Stop", key="stop_run", on_click=_request_stop, args=(run,),
                help="Stop the agents now. A reply being written stops at once and isn't billed "
                     "further; anything already committed stays on its branch.",
            )


def _request_stop(run: dict) -> None:
    """The Stop button (cleanup review D2, 2026-10-02) — see AgentRun.stop."""
    run["agents"].stop()


def _continue_build(run: dict) -> None:
    """The Continue button at a build-round pause — see AgentRun.continue_build."""
    run["agents"].continue_build()


def _render_crash(agents) -> None:
    """A crashed run: what it means and what to do (agents/run_status.py), the technical details folded away under it."""
    st.error(describe_crash(agents.error), icon="⚠️")
    with st.expander("Technical details"):
        st.code(agents.traceback or repr(agents.error), language=None)
    _render_new_session_button()


def _render_new_session_button() -> None:
    if st.button("Start a new session"):
        st.session_state.run = None
        st.rerun()
