"""
What a browser is sent for each event of a sitting: the display
projection (web-app tech plan section 2.2 item 4, built 2026-10-07 for
phase 0). The dev UI's chat panel (ui/chat_panel.py) decides the same
things while it draws; a web page must not have to, and must never see
what only the server should.

WHAT IT DECIDES, per event:
- Hidden (None): COST events (standing rule: no running cost during a
  run), a Retriever reply (its choice is already a status line), and any
  reply with nothing for a person in it.
- Reduced: an Author reply to its DEVIATIONS note
  (agents/question_editor.py's human_readable_part_of_change); the
  Planner's approving call without its final description.
- Truncated: thinking to 800 characters (the dev UI's reading window);
  the thinking in flight to its last 20,000 (live_thinking_for_browser).
- Stripped: `bank_root` and `worktree_path`, server folders, from every
  record; and the question's XML, which can be large, replaced by
  `has_xml: true` (the page asks for it by the event's seq).
- Added: a plan's sections in plain words (agents/question_plan.py's
  plan_sections), on the Planner's finalize_plan call and on every
  "plan_saved" record (issue #6 part B: the plan file written on a branch,
  by the Planner or by a hand save), so the page labels nothing itself.
  A plan_saved record keeps its whole plan: the plan editor reloads from it.

`show` says how a record is drawn: "bubble" (someone's message),
"thinking", "pause" (the build-round pause, with its Continue), or
"status" (a muted line). `text` is what the line says.
"""

from typing import Optional

from agents.event_stream import COST, ERROR, FINISHED, MESSAGE, THINKING, TOOL_CALL, WAITING, Event
from agents.question_editor import human_readable_part_of_change
from agents.question_plan import plan_sections

# The dev UI's reading window for a finished thinking block (ui/chat_panel.py).
THINKING_CHARS = 800
# The thinking in flight: the last this many characters (ui/chat_panel.py's live box).
LIVE_THINKING_CHARS = 20000

# Never sent to a browser: folders on the server (the save path looks them
# up itself, agents/app_service.py's _verified_session), and git's own
# messages and a crash's technical text, which can name them (kept in the
# session's log for whoever reads it on the server).
SERVER_ONLY_FIELDS = ("bank_root", "worktree_path", "tidy_up_errors", "error", "traceback")
# Fields every record has, sent as their own keys rather than in `details`.
_RECORD_FIELDS = ("timestamp", "agent", "event", "message", "xml")

# Status lines worded for a person, by record event (ui/chat_panel.py's own wording).
_STATUS_TEXT = {
    "draft_ready": "Draft ready for review: see the preview.",
    "final_description": "Final description written for the merge record.",
}


# The plan_saved record's status line, by who saved it (the contract of issue #6 part B).
PLAN_SAVED_TEXT = {"planner": "The Planner saved the plan.", "user": "You saved the plan."}


def _visible_text(agent: str, text: str) -> str:
    """The part of a reply meant for a person ("" when none is): see ui/chat_panel.py's _human_readable_part."""
    if agent == "retriever":
        return ""
    if agent == "author":
        return human_readable_part_of_change(text)
    return text


def _details(record: dict) -> dict:
    """The record's own extra fields (relative_path, bank_name, branch_name, pr_url...), minus the server's folders."""
    return {key: value for key, value in record.items()
            if key not in _RECORD_FIELDS and key not in SERVER_ONLY_FIELDS}


def project_record(record: dict) -> Optional[dict]:
    """One transcript record as a browser gets it, or None when nothing of it is for a person."""
    agent, event, message = record.get("agent", ""), record.get("event", ""), record.get("message", "")
    if event == "crashed":
        return None  # for the session's log only: the run's own error event tells the browser, in plain words
    details = _details(record)
    show, text = "status", message
    if event == MESSAGE:
        text = _visible_text(agent, message)
        if not text.strip():
            return None
        show = "bubble"
    elif event == THINKING:
        show = "thinking"
        if len(message) > THINKING_CHARS:
            text = message[:THINKING_CHARS] + "… (truncated)"
    elif event == "build_round_pause":
        show = "pause"
    elif event in _STATUS_TEXT:
        text = _STATUS_TEXT[event]
    elif event == "plan_saved":
        text = PLAN_SAVED_TEXT.get(agent, "The plan was saved.")
        details["sections"] = plan_sections(str(details.get("plan") or ""))
    elif event == TOOL_CALL and (details.get("tool_input") or {}).get("final_description"):
        details["tool_input"] = {key: value for key, value in details["tool_input"].items()
                                 if key != "final_description"}
    if event == TOOL_CALL and details.get("tool_name") == "finalize_plan" \
            and isinstance((details.get("tool_input") or {}).get("plan"), str):
        details["plan_sections"] = plan_sections(details["tool_input"]["plan"])
    return {
        "agent": agent, "event": event, "show": show, "text": text,
        "timestamp": record.get("timestamp"), "has_xml": bool(record.get("xml")),
        "details": details,
    }


def project_event(event: Event, crash_text: str = "") -> Optional[dict]:
    """
    One event of the stream as a browser gets it: {"seq", "kind", ...},
    or None for an event a browser never sees. `crash_text` is the crash in
    plain words (agents/run_status.py's describe_crash), which needs the
    exception itself and so comes from whoever holds the run.

    An ERROR carries the plain words only: its technical text and
    traceback can hold a key or a server path, and stay on the server
    until they are scrubbed (tech plan section 2.2 item 2, not built yet).
    """
    head = {"seq": event.seq, "kind": event.kind}
    data = event.data
    if event.kind == COST:
        return None
    if event.kind == WAITING:
        return {**head, "waiting": bool(data.get("waiting")), "prompt_kind": data.get("prompt_kind")}
    if event.kind == ERROR:
        return {**head, "message": crash_text or "The assistant stopped because of an unexpected error."}
    if event.kind == FINISHED:
        return {**head, "outcome": data.get("outcome")}
    record = project_record(data)
    return None if record is None else {**head, **record}


def live_thinking_for_browser(live: Optional[tuple]) -> Optional[dict]:
    """The thinking in flight, (agent, text) or None, as a browser gets it: {"agent", "text"} with the last 20,000 characters."""
    if live is None:
        return None
    agent, text = live
    if len(text) > LIVE_THINKING_CHARS:
        text = "(…) " + text[-LIVE_THINKING_CHARS:]
    return {"agent": agent, "text": text}
