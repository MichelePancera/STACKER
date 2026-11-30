"""
Community or private, the routes (Michele, 2026-11-29). The work is agents/question_sharing.py's; this file says
who may ask and puts git's refusals in plain words.

    GET /api/banks/{bank}/sharing?path=...
        The question's choice as on the bank's main ({sharing: "community" | "private"}), the bank's default at
        Add to bank ({default: "ask" | "private" | "community"}), and its contribution waiting on this computer
        ({contribution: {state, words, queued, target, has_description}} or null). Reads the clone as last
        fetched: no network call.
    PUT /api/banks/{bank}/sharing     {path, sharing}
        The choice made: its mark written to (or taken off) main in one commit, as the person, and its
        contribution to the open bank queued (or taken out of the queue). Called by the question's page, and by
        Add to bank's dialog once the question is in the bank. 422 for a question not in the bank or a choice
        that isn't one, 502 when git refused. Answers the same view as GET.

Changing it is a button the person pressed (standing rule, 2026-09-29): Community is their agreement that the
question goes to the open bank (CLAUDE.md).
"""

from typing import Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from agents import question_sharing
from agents.question_banks import resolve_bank


class SharingBody(BaseModel):
    path: str
    sharing: str


def sharing_routes(guard: Callable, browser_for: Callable) -> APIRouter:
    router = APIRouter()

    def bank_of(bank_name: str):
        try:
            return resolve_bank(bank_name)
        except (RuntimeError, ValueError, KeyError):
            raise HTTPException(404, f"There's no bank called {bank_name!r} in the app.") from None

    @router.get("/api/banks/{bank_name}/sharing")
    def sharing(bank_name: str, path: str, request: Request, allowed=Depends(guard("bank.read", "bank"))):
        bank = bank_of(bank_name)
        try:
            return question_sharing.view(bank.name, path, bank.path)
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(502, f"Whether this question is shared couldn't be read. Nothing was changed. ({exc})") from exc

    @router.put("/api/banks/{bank_name}/sharing")
    def set_sharing(bank_name: str, body: SharingBody, request: Request, allowed=Depends(guard("bank.write", "bank"))):
        bank = bank_of(bank_name)
        try:
            done = question_sharing.set_sharing(bank.name, body.path, body.sharing, bank.path, layout=bank.layout)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(502, "GitHub didn't take the change, so the question is as it was. Check your "
                                     f"connection and that you can work on this bank, then try again. ({exc})") from exc
        browser_for(request, allowed.workspace).forget()   # the bank's main moved on
        return done

    @router.post("/api/banks/{bank_name}/sharing/send")
    def send_again(bank_name: str, body: SharingBody, request: Request, allowed=Depends(guard("bank.write", "bank"))):
        """Send Again: a community question's current version sent to the open bank once more (in the background)."""
        bank = bank_of(bank_name)
        try:
            return question_sharing.send_again(bank.name, body.path, bank.path, layout=bank.layout)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(502, f"The bank couldn't be read, so nothing was sent. Try again. ({exc})") from exc

    return router
