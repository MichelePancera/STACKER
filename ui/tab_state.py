"""
What this browser tab keeps between Streamlit's reruns: its agents'
session and its view of the banks. Part of the dev UI (ui/app.py lays the
page out; agents/app_service.py does the work).
"""

import streamlit as st

from agents.app_service import BankBrowser, new_user_session


def _ui_session():
    """
    This browser tab's session — its own settings and its own progress log.

    Built once per Streamlit session and kept in st.session_state, so every
    rerun (and there is one per keystroke-ish) gets the same one back rather
    than a fresh one that would reset the sliders.

    WHY THE UI OWNS A SESSION AT ALL: this file is the closest thing this
    project has to a web service already — a browser talking to a
    server-side pipeline — so it creates a session per tab rather than
    leaning on the process-wide default. A web service would also pass the
    user's own API key here; nothing downstream would need to change. See
    agents/session.py.

    ITS OWN LOG AND STREAM (cleanup review D1 and D5, 2026-10-02): the tab's
    transcript and preview are read back from the session's event stream,
    so it must be the tab's alone — see agents/session.py's
    session_log_path() for what sharing a log file did. A
    page reload is a new tab here: it starts a new file, and the chat starts
    empty, as it did before. See agents/app_service.py's new_user_session.
    """
    if "agent_session" not in st.session_state:
        st.session_state.agent_session = new_user_session()
    return st.session_state.agent_session


def _bank_browser() -> BankBrowser:
    """
    This tab's view of the banks (agents/app_service.py): each bank
    downloaded once, then read locally (see SPEED above), kept for the
    whole tab, across sittings, until the row's refresh button. A download
    shows Streamlit's spinner.
    """
    if "bank_browser" not in st.session_state:
        st.session_state.bank_browser = BankBrowser(show_wait=st.spinner)
    return st.session_state.bank_browser
