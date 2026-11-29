"""
The description keeper's two routes (agents/description_keeper.py; Michele,
2026-11-29): after a question changed by hand goes into the bank, the page
asks whether its description should change a little, and applies the change
only if the person says so.

    POST /api/banks/{bank}/description-check   {path, before}
        `before`: main's commit before the Add to bank, as its answer gave it
        (`description_checks`). One cheap model call, or none: {"state": ...}
        "change" (with `why`, `description`: the new text, `changes`: the
        small before/after, `base`: a token of the description read),
        "fine" (with `why`), "unclear" (its answer couldn't be used), or,
        with no call, "no_description", "new_question", "no_change",
        "no_key" (with `message`); "failed" (with `message`) when git or
        the AI service didn't answer. Nothing is written.
    POST /api/banks/{bank}/description-apply   {path, base, description}
        Apply: the new description committed to the bank's main, in one
        commit. 409 when the description changed since `base`.

WHY A SECOND REQUEST, NOT A JOB THE SERVER RUNS AFTER THE MERGE: Add to bank
answers as fast as before (the call takes a few seconds, more on a slow
model), and the page asks only when it shows the result; nothing is kept on
the server, so a restart loses nothing, and a page left before it asks makes
no call at all.
"""

from typing import Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from agents import description_keeper
from agents.question_bank import read_plan_at
from agents.question_banks import resolve_bank
from agents.session import new_session, use_session
from webapp.server.plan_routes import plan_token

NO_KEY = "No AI key is set up, so its description wasn't checked against your changes."


class CheckBody(BaseModel):
    path: str
    before: str


class ApplyBody(BaseModel):
    path: str
    base: str
    description: str


def description_checks(bank_name, paths: list, branch, by_hand: bool) -> dict:
    """
    What an Add to bank answers besides its own result, worked out BEFORE
    its merge: {"description_checks": [{"path", "before"}, ...]} for each
    question in `paths` worth a check (agents/description_keeper.py's
    offer_check), else {} (the answer is then exactly as before). Never
    raises: Add to bank goes on whatever happens here.
    """
    try:
        bank = resolve_bank(bank_name)
    except (RuntimeError, ValueError, TypeError):
        return {}
    found = [offer for offer in (description_keeper.offer_check(bank.path, bank.layout, path, branch, by_hand)
                                 for path in paths) if offer]
    return {"description_checks": found} if found else {}


def _session(state):
    """A session of its own, with no log file (as /api/transcribe's), with the person's own model choices when they have them."""
    session = new_session(write_log_file=False)
    settings = getattr(state, "desktop_settings", None)
    if settings is not None:
        from webapp.server.settings import apply_assistants
        apply_assistants(session, settings)
    return session


def description_routes(guard: Callable) -> APIRouter:
    router = APIRouter()

    def bank_of(bank_name: str):
        try:
            return resolve_bank(bank_name)
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(404, f"There is no bank called '{bank_name}'.") from exc

    @router.post("/api/banks/{bank_name}/description-check")
    def check_description(bank_name: str, body: CheckBody, request: Request,
                          allowed=Depends(guard("bank.read", "bank"))):
        state = request.app.state
        bank = bank_of(bank_name)

        def ask(description: str, change: str):
            if not state.has_ai_key():
                raise description_keeper.NoKey(NO_KEY)
            return state.describe_check(description, change)

        try:
            with use_session(_session(state)):
                found = description_keeper.check(bank.path, bank.layout, body.path, body.before, ask)
        except description_keeper.NoKey as missing:
            return {"state": "no_key", "message": NO_KEY if str(missing) == NO_KEY else f"{NO_KEY} {missing}"}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except RuntimeError:  # git: no network, or GitHub didn't answer
            return {"state": "failed", "message": "GitHub didn't answer, so its description wasn't checked. Nothing changed."}
        except Exception:  # noqa: BLE001 - the AI service: a refused key, a timeout, an outage
            return {"state": "failed", "message": "The AI service didn't answer, so its description wasn't checked. "
                                                  "Nothing changed."}
        read = found.pop("description_read", "")
        return {**found, "base": plan_token(read)} if read else found

    @router.post("/api/banks/{bank_name}/description-apply")
    def apply_description(bank_name: str, body: ApplyBody, request: Request,
                          allowed=Depends(guard("bank.write", "bank"))):
        bank = bank_of(bank_name)
        if not body.description.strip():
            raise HTTPException(422, "The new description is empty. Nothing changed.")
        try:
            current = read_plan_at(bank.path, bank.layout, body.path, None)
            if plan_token(current) != body.base:
                raise description_keeper.DescriptionChanged()
            description_keeper.commit_description(bank.path, bank.layout, body.path, body.description, current)
        except description_keeper.DescriptionChanged as exc:
            raise HTTPException(409, "Its description changed since it was checked, so nothing was applied. "
                                     "Open its plan to see it.") from exc
        except (RuntimeError, OSError) as exc:
            raise HTTPException(502, "GitHub didn't take the change, so the description is as it was. Try again. "
                                     f"({exc})") from exc
        return {"applied": True}

    return router
