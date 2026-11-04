"""
The dev UI's session settings, in the sidebar behind the gear: each
agent's model, effort and (for the Author) on/off, and the cache
freshness. They write straight into this tab's session settings
(agents/agent_settings.py), which the agents read on every turn.
"""

import streamlit as st

from agents import api_keys, model_registry
from agents.agent_settings import (
    AGENT_NAMES,
    AVAILABLE_MODELS,
    CACHE_TTLS,
    DEFAULT_CACHE_TTL,
    RECOMMENDED,
    TOGGLABLE_AGENTS,
)
from ui.tab_state import _ui_session


def _effort_slider_key(agent_name: str) -> str:
    return f"effort_slider_{agent_name}"


def _model_select_key(agent_name: str) -> str:
    return f"model_select_{agent_name}"


def _enabled_toggle_key(agent_name: str) -> str:
    return f"enabled_toggle_{agent_name}"


def _cache_ttl_slider_key() -> str:
    # No agent_name argument, unlike the three above — this is one session-
    # wide dial, not one per agent. See agents/agent_settings.py's
    # set_cache_ttl.
    return "cache_ttl_slider"


def _apply_effort_change(agent_name: str) -> None:
    """
    Push a moved slider into the settings the pipeline actually reads.

    Runs as the slider's on_change callback, i.e. on Streamlit's own thread,
    while the pipeline may be mid-turn on the background thread — which is
    exactly why agents/agent_settings.py takes a lock rather than trusting
    a plain dict write.

    Writes to THIS browser session's settings, so it can only ever move this
    user's own agents — see _ui_session().
    """
    _ui_session().settings.set_effort(
        agent_name, st.session_state[_effort_slider_key(agent_name)]
    )


def _apply_model_change(agent_name: str) -> None:
    """
    Push a chosen model into the settings the pipeline actually reads — live,
    like effort — then re-seed the effort slider to match.

    WHY THE RE-SEED: effort is per-model now (agents/model_registry.py), and
    set_model may have snapped this agent's effort to one the new model
    actually accepts (a Planner at Claude's "low" moving to DeepSeek lands on
    "high"). The effort slider below is redrawn on the coming rerun with the
    NEW model's options; if session_state still held "low", it would be a
    value the redrawn slider's options don't contain, which Streamlit rejects.
    Writing the reconciled effort back here (legal in an on_change callback,
    which runs before that rerun) keeps the slider's value and its options in
    step. No-op for a switch that didn't force a snap.
    """
    settings = _ui_session().settings
    settings.set_model(agent_name, st.session_state[_model_select_key(agent_name)])
    st.session_state[_effort_slider_key(agent_name)] = settings.get(agent_name).effort


def _apply_enabled_change(agent_name: str) -> None:
    """Push a toggled checkbox into the settings — only ever called for TOGGLABLE_AGENTS (see below)."""
    _ui_session().settings.set_enabled(
        agent_name, st.session_state[_enabled_toggle_key(agent_name)]
    )


def _render_enabled_checkbox(agent_name: str) -> None:
    """
    The Author's on/off checkbox — re-synced from the live setting on
    every run, unlike the effort slider/model dropdown next to it (which
    are seeded once).

    WHY THIS ONE CONTROL IS SPLIT OUT AND RE-SYNCED EVERY TICK, LIVE
    (2026-07-23 bug): Michele agreed, through Planner in chat, to disable
    Author mid-session. The pipeline genuinely honored it (the progress log
    shows Author's own "enabled_changed"/"author_disabled" events firing
    right then) — but this checkbox kept showing "enabled" for the rest of
    the sitting. Cause: it's seeded via st.session_state.setdefault(...) the
    first time the sidebar renders and never touched again, but Planner's
    AGENT_SETTINGS_CHANGE path (agents/planned_authoring.py) flips the real
    setting directly, never through this checkbox. Nothing during a live
    session ever gave the sidebar a reason to re-read it either: every
    mid-session rerun is scoped to _render_active_session's OWN fragment
    (chat_input's st.rerun(scope="fragment"), the preview panel's "Another"
    button) — _render_settings_sidebar() sits outside that fragment on
    purpose (see its own docstring, to keep the effort sliders draggable),
    so it simply never runs again until a full-page rerun, which doesn't
    happen again until the NEXT session starts.

    So it re-reads the live setting, writes it into this widget's own
    session_state key, and only then draws the checkbox — the same
    "session_state as source of truth" pattern used everywhere else in this
    sidebar, just re-applied on every run instead of once.

    NO TIMER OF ITS OWN ANYMORE (2026-09-30): it used to be a fragment
    ticking every second, one of five timers that kept the page busy
    redrawing (see ui/session_watch.py). Now the page's one watcher
    (_watch_session) notices when the setting and this checkbox disagree
    and sends the full-page rerun that redraws it — once per change.
    """
    setting = _ui_session().settings.get(agent_name)
    st.session_state[_enabled_toggle_key(agent_name)] = setting.enabled
    st.checkbox(
        f"{agent_name.capitalize()} enabled",
        key=_enabled_toggle_key(agent_name),
        on_change=_apply_enabled_change,
        args=(agent_name,),
        help="Turn this agent off — the pipeline skips its step and works "
             "from the branch's current draft instead.",
    )


def _apply_cache_ttl_change() -> None:
    """
    Push a moved cache-TTL slider into the settings agents/backend.py
    actually reads — live, like effort/model/enabled above, but session-wide
    rather than per-agent (no agent_name argument): one switch here reaches
    every agent's next call.
    """
    _ui_session().settings.set_cache_ttl(st.session_state[_cache_ttl_slider_key()])


def _reset_settings_to_recommended() -> None:
    _ui_session().settings.reset()
    # The widgets are keyed on session_state, so putting the values back
    # there is what actually moves the controls on screen. Legal here because
    # an on_click callback runs BEFORE the rerun that redraws them.
    for agent_name, setting in RECOMMENDED.items():
        st.session_state[_effort_slider_key(agent_name)] = setting.effort
        st.session_state[_model_select_key(agent_name)] = setting.model
        if agent_name in TOGGLABLE_AGENTS:
            st.session_state[_enabled_toggle_key(agent_name)] = setting.enabled
    st.session_state[_cache_ttl_slider_key()] = DEFAULT_CACHE_TTL


def _render_settings_sidebar() -> None:
    """
    One session-wide cache-freshness slider, then per-agent controls: an
    effort slider, a model dropdown, and (for the Author only) an
    on/off toggle — all changeable at any time, including mid-run.

    WHY THE SIDEBAR, AND WHY OUTSIDE THE AUTO-REFRESHING FRAGMENT:
    these have to be reachable both before a session starts and while one is
    running, and the main area is already a two-column chat/preview split
    with no room for them. The sidebar is always on screen in both states.
    Keeping them out of every redrawn fragment matters: a widget inside one
    is redrawn whenever it reruns, and a slider that redraws underneath the
    mouse is a slider you can't reliably drag.

    MODEL USED TO BE LOCKED THE MOMENT A SESSION EXISTED; NOT ANYMORE
    (2026-07-17, Michele's request): switching an agent's model mid-
    conversation still orphans its prompt cache for one call (see
    agents/agent_settings.py's module docstring for the full reasoning), but
    that's a one-time cost, not a correctness problem, and cost reporting
    already prices each call by the model that actually produced it. The
    backend already resolved model per turn exactly like effort even before
    this change — only the UI's own gate was stopping it from taking effect
    live, so removing the gate is the whole change here.

    WHY ENABLED IS A CHECKBOX, ONLY FOR TOGGLABLE_AGENTS:
    Planner and Concierge are structurally load-bearing and can't be turned
    off (agents/agent_settings.py) — no checkbox is drawn for them at all,
    rather than one that would just reject every click.
    """
    with st.sidebar:
        st.subheader("Session settings")
        settings = _ui_session().settings
        # The cache dial only means something while at least one agent is on a
        # model it applies to (Anthropic). DeepSeek caches automatically, with
        # no 5m/1h choice — so if every agent is on DeepSeek, this control is
        # disabled rather than left looking live but doing nothing (Michele's
        # call — see agents/model_registry.py's any_supports_cache_ttl).
        current_models = [settings.get(agent_name).model for agent_name in AGENT_NAMES]
        cache_dial_applies = model_registry.any_supports_cache_ttl(current_models)
        st.session_state.setdefault(_cache_ttl_slider_key(), settings.cache_ttl())
        cache_help = (
            f"Recommended: {DEFAULT_CACHE_TTL}. Applies to every agent's next call. "
            "1h costs more per cache write (2x vs 1.25x) but survives longer gaps "
            "between calls — worth it if you know you'll be working for a while "
            "with pauses longer than 5 minutes. See agents/pricing.py."
        ) if cache_dial_applies else (
            "This is an Anthropic-only setting — Claude prices a cache write per "
            "freshness window. Every agent is currently on a DeepSeek model, which "
            "caches automatically with no window to choose, so there's nothing to "
            "tune. Switch an agent back to a Claude model to re-enable this."
        )
        st.select_slider(
            "Cache freshness (Anthropic only)",
            options=CACHE_TTLS,
            key=_cache_ttl_slider_key(),
            on_change=_apply_cache_ttl_change,
            disabled=not cache_dial_applies,
            help=cache_help,
        )

        st.subheader("Per-agent settings")
        st.caption(
            "**Effort**, **model**, and (for the Author) **on/off** can all be "
            "changed at any time — each applies from that agent's next turn/step, "
            "and one already running finishes at what it started with."
        )
        for agent_name in AGENT_NAMES:
            setting = settings.get(agent_name)
            recommended = RECOMMENDED[agent_name]
            # Seed each widget's state once, from the live settings, rather
            # than passing value= on every run: with a keyed widget,
            # session_state is the source of truth after the first render,
            # and passing both makes Streamlit warn and fight itself.
            st.session_state.setdefault(_effort_slider_key(agent_name), setting.effort)
            st.session_state.setdefault(_model_select_key(agent_name), setting.model)

            label = agent_name.capitalize()
            if agent_name in TOGGLABLE_AGENTS:
                # Its own auto-refreshing fragment, not seeded/drawn inline
                # here like effort/model above — see
                # _render_enabled_checkbox's own docstring for why.
                _render_enabled_checkbox(agent_name)
            # Effort levels are per-model now (agents/model_registry.py): five
            # for a Claude model, two for DeepSeek, and NONE for a model like
            # Haiku that takes no effort parameter at all. Draw the slider only
            # for a model that actually has levels — with the current model's
            # own options, so its value can never be one the options don't
            # contain. For a no-effort model, name the agent and say so rather
            # than drawing a control that would do nothing (or, with empty
            # options, error).
            effort_options = model_registry.effort_levels(setting.model)
            if effort_options:
                st.select_slider(
                    label,
                    options=effort_options,
                    key=_effort_slider_key(agent_name),
                    on_change=_apply_effort_change,
                    args=(agent_name,),
                    help=f"How hard this agent thinks before it answers: higher is slower and costs "
                         f"more. Recommended: {recommended.effort}.",
                )
            else:
                st.caption(f"**{label}** — {setting.model} takes no effort setting.")
            st.selectbox(
                f"{agent_name} model",
                options=AVAILABLE_MODELS,
                # Readable names ("GLM-5.3 (open weights, via OpenRouter)")
                # instead of raw ids; the stored value is still the id.
                format_func=lambda model: model_registry.spec(model).display_name,
                key=_model_select_key(agent_name),
                on_change=_apply_model_change,
                args=(agent_name,),
                label_visibility="collapsed",  # the slider above already names the agent
                help=f"Recommended: {recommended.model}. Changing this costs one "
                     f"uncached call as the prompt cache re-keys to the new model.",
            )
            # Every model is offered whether or not its key is set up
            # (Michele, 2026-09-30), so say so right here while a keyless one
            # is selected, instead of letting the run find out later.
            missing_key = api_keys.missing_key_message(setting.model)
            if missing_key:
                st.warning(missing_key, icon="🔑")
            _render_agent_setting_note(setting, recommended)
        st.button("Reset to recommended", on_click=_reset_settings_to_recommended)


def _render_agent_setting_note(setting, recommended) -> None:
    """
    The small print under one agent's controls: what's off-recommendation.

    A model that ignores effort (Haiku) no longer needs a warning here — the
    effort slider isn't drawn for it at all now (see _render_settings_sidebar),
    replaced by a caption that says the model takes no effort setting, so there
    is no misleading control left to explain.
    """
    notes = []
    off_recommendation = [
        f"effort {recommended.effort}" if setting.effort != recommended.effort else "",
        f"model {recommended.model}" if setting.model != recommended.model else "",
    ]
    off_recommendation = [item for item in off_recommendation if item]
    if off_recommendation:
        notes.append(f"recommended: {', '.join(off_recommendation)}")
    for note in notes:
        st.caption(note)
