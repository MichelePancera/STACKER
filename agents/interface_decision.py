"""
A review decision made with the interface's buttons: Add to bank, Keep as
draft, Discard (plan section 3.3, "Review and Add to bank": "clear-cut
decisions are buttons our server checks"; decision 4). Built 2026-10-07,
web app phase 1 step 3.

WHY A BUTTON IS NOT A MESSAGE TO THE PLANNER: a clear-cut decision needs no
model to understand it. Sent as words ("add it to the bank"), the Planner
would have to recognise it and call submit_review_decision, a billed turn
whose outcome a model decides. As a button, the decision arrives at the
review conversation's prompt (agents/planning_session.py's
run_review_conversation) already made, and that loop returns it at once,
with no Planner call: the same shape as ParsedPlannerDecision, so
agents/planned_authoring.py acts on it exactly as on the Planner's own.
"Ask for changes" stays a chat message, read by the Planner as today.

HOW IT TRAVELS: on the one input channel every loop reads (agents/
ui_bridge.py), as a machine-written line the loop can tell apart
deterministically, the way agents/navigation_request.py's requests do: this
marker, then one JSON object. A person's typed reply that starts with the
marker is refused before it gets there (agents/app_service.py's
AgentRun.reply).

THE MARKS TO CONFIRM: an APPROVE carries a verdict for each qtest
observation the build listed (a test expecting less than full marks whose
mark differed). The web app's server checks that every one is confirmed
before it sends an APPROVE, and check_decision() below checks it again
where the decision is acted on: a decision about a merge into main is
never trusted on one check.
"""

import contextlib
import contextvars
import json
from dataclasses import dataclass, field
from typing import Optional

from agents.planner import ParsedPlannerDecision

DECISION_MARKER = "[[interface-decision]]"

# ON THE WEB APP'S ROAD ONLY THE BUTTON ADDS TO THE BANK (found by the review of
# 2026-10-07): a typed "looks good, add it" let the Planner approve with verdicts
# it filled in itself, past marks the person hadn't confirmed, or had sent back.
# While this is set (agents/new_question.py sets it for its run), a Planner's
# APPROVE is not acted on: the review loop says to press Add to bank and carries
# on. The terminal pipeline, the live-test skill and the dev UI don't set it, so
# for them the Planner's APPROVE works as before.
_BUTTONS_DECIDE: contextvars.ContextVar = contextvars.ContextVar("buttons_decide", default=False)
APPROVE_WITH_THE_BUTTON = ("To add it to your bank, confirm each mark (if any) and press Add to bank: "
                           "on this page that decision is yours, made with the button.")


@contextlib.contextmanager
def buttons_decide():
    """Within this block, only the interface's Add to bank approves a review (see above)."""
    token = _BUTTONS_DECIDE.set(True)
    try:
        yield
    finally:
        _BUTTONS_DECIDE.reset(token)


def only_buttons_approve() -> bool:
    return _BUTTONS_DECIDE.get()

# The buttons, and the decision each one is.
BUTTON_DECISIONS = {"add": "APPROVE", "keep": "PAUSE", "discard": "ABANDON"}


@dataclass
class InterfaceDecision:
    """
    `decision`: "APPROVE", "PAUSE" or "ABANDON". `qtest_verdicts`:
    (testcase, prt_name) -> "intended" | "bug", the marks the person
    confirmed (an APPROVE needs every one "intended"). `anyway`: Add
    anyway, pressed after the server listed the question's own tests that
    fail (agents/own_tests.py).
    """
    decision: str
    qtest_verdicts: dict = field(default_factory=dict)
    anyway: bool = False

    def __post_init__(self):
        if self.decision not in BUTTON_DECISIONS.values():
            raise ValueError(f"decision must be one of {sorted(BUTTON_DECISIONS.values())}, not {self.decision!r}")

    def as_planner_decision(self) -> ParsedPlannerDecision:
        """The same decision the Planner's submit_review_decision would have recorded."""
        return ParsedPlannerDecision(
            decision=self.decision, plan_changed=False, keep_draft=True, revised_plan="",
            feedback_to_author="", qtest_verdicts=dict(self.qtest_verdicts),
            add_anyway=self.anyway and self.decision == "APPROVE",
        )


def format_interface_decision(decision: InterfaceDecision) -> str:
    """The wire form put on the input channel: the marker, then JSON."""
    verdicts = [{"testcase": testcase, "prt": prt, "verdict": verdict}
                for (testcase, prt), verdict in decision.qtest_verdicts.items()]
    payload = {"decision": decision.decision, "qtest_verdicts": verdicts}
    if decision.anyway:
        payload["anyway"] = True
    return f"{DECISION_MARKER} {json.dumps(payload)}"


def parse_interface_decision(text: Optional[str]) -> Optional[InterfaceDecision]:
    """
    The decision a line carries, or None for anything else. Deterministic:
    only the exact marker followed by valid JSON parses; anything malformed
    is None (a chat channel must never crash on its input), and the review
    loop then treats it as a message, which it can't be, since a typed reply
    with the marker never reaches the loop.
    """
    if text is None:
        return None
    stripped = text.strip()
    if not stripped.startswith(DECISION_MARKER):
        return None
    try:
        payload = json.loads(stripped[len(DECISION_MARKER):])
        verdicts = {(str(v["testcase"]), str(v["prt"])): str(v["verdict"]) for v in payload.get("qtest_verdicts") or []}
        return InterfaceDecision(decision=str(payload["decision"]), qtest_verdicts=verdicts,
                                 anyway=payload.get("anyway") is True)
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def unconfirmed_marks(observations: list, verdicts: dict) -> list:
    """The observations an APPROVE can't go ahead with: not confirmed as intended, or with no outcome to adopt (invalid)."""
    return [o for o in observations or []
            if o.invalid or verdicts.get((o.testcase, o.prt_name)) != "intended"]


def check_decision(decision: InterfaceDecision, observations: list, build_passed: Optional[bool] = None,
                   findings=None) -> str:
    """
    Why `decision` can't be acted on: "" when it can. An APPROVE needs a
    draft that passed STACK's checks (`build_passed`, when known), every
    mark confirmed as intended and, with `findings` (the session's
    agents/finding_board.py), every student finding judged and none a
    defect; verdicts naming tests the build didn't list are refused, as the
    Planner's own executor refuses them.
    """
    if decision.decision == "APPROVE" and build_passed is False:
        return "This draft didn't pass STACK's checks, so it can't go into the bank."
    listed = {(o.testcase, o.prt_name) for o in observations or []}
    unknown = [key for key in decision.qtest_verdicts if key not in listed]
    if unknown:
        return "Some confirmed marks are about tests this build didn't list: " + ", ".join(
            f"test {testcase} / {prt}" for testcase, prt in unknown) + "."
    if decision.decision == "APPROVE":
        left = unconfirmed_marks(observations, decision.qtest_verdicts)
        if left:
            return (f"{len(left)} mark{'s' if len(left) != 1 else ''} still to confirm, so it can't go into the bank yet.")
        if findings is not None:
            return findings.approve_problem()
    return ""
