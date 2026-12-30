"""
Moving and deleting a bank's questions by hand, the routes (Michele,
2026-10-23). The work is agents/bank_admin.py's; this file says who may ask,
and puts the refusals and GitHub's failures in plain words.

    POST /api/banks/{bank}/manage/check   {action, paths, category}
        What the change would do and every reason it can't (`refusals`),
        with the notes to show before the person confirms. Changes nothing.
    POST /api/banks/{bank}/manage/apply   {action, paths, category}
        Checked again, then made: one pull request for the whole change,
        merged at once. 409 {"detail": the refusals} when it can't be made.
        `merged` False (with `problem`) when GitHub didn't merge it: the
        pull request stays open, In progress.

    GET  /api/banks/{bank}/manage/deleted
        The questions taken out of the bank, the last first, to bring back (action "restore").

Every write is a button the person pressed (standing rule, 2026-09-29).
"""

from typing import Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from agents import bank_admin
from agents.question_banks import resolve_bank


class BankChangeBody(BaseModel):
    action: str                 # "move", "delete", "tag", "rename" or "restore"
    paths: list[str]
    category: str = ""          # move: where to ("algebra / linear"; "" is the top)
    add_tags: list[str] = []    # tag
    remove_tags: list[str] = []
    title: str = ""             # rename: one question's new name


def bank_admin_routes(guard: Callable, browser_of: Callable) -> APIRouter:
    """`browser_of(request, workspace)`: app.py's _browser (its lists of questions and open drafts)."""
    router = APIRouter()

    def bank_of(bank_name: str):
        try:
            return resolve_bank(bank_name)
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(404, f"There is no bank called '{bank_name}'.") from exc

    def held(request: Request, workspace, bank) -> tuple:
        """
        What is in progress, listed again (a draft made a moment ago counts): the questions with
        an open draft or a draft just started, and the open quiz drafts (bank_admin.in_progress).
        """
        browser = browser_of(request, workspace)
        try:
            if hasattr(browser, "forget_open_sessions"):
                browser.forget_open_sessions(bank.name)
            return bank_admin.in_progress(bank.path, bank.layout, browser.open_session_branches(bank.name))
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(502, f"Couldn't read the bank's drafts, so nothing was changed: {exc}") from exc

    @router.post("/api/banks/{bank_name}/manage/check")
    def check(bank_name: str, body: BankChangeBody, request: Request, allowed=Depends(guard("bank.read", "bank"))):
        bank = bank_of(bank_name)
        drafts, quiz_drafts = held(request, allowed.workspace, bank)
        try:
            change = bank_admin.check_change(bank.path, bank.layout, body.action, body.paths, body.category,
                                              held=drafts, quiz_drafts=quiz_drafts,
                                              add_tags=body.add_tags, remove_tags=body.remove_tags, title=body.title)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(502, f"Couldn't read the bank: {exc}") from exc
        return change.as_dict()

    @router.post("/api/banks/{bank_name}/manage/apply")
    def apply(bank_name: str, body: BankChangeBody, request: Request, allowed=Depends(guard("bank.write", "bank"))):
        bank = bank_of(bank_name)
        drafts, quiz_drafts = held(request, allowed.workspace, bank)
        try:
            done = bank_admin.apply_change(bank.path, bank.layout, body.action, body.paths, body.category,
                                              held=drafts, quiz_drafts=quiz_drafts,
                                              add_tags=body.add_tags, remove_tags=body.remove_tags, title=body.title)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(502, f"GitHub didn't take the change, so the bank is as it was. Check your "
                                     f"connection and that you can work on this bank, then try again. ({exc})") from exc
        finally:
            browser = browser_of(request, allowed.workspace)
            if hasattr(browser, "forget"):
                browser.forget()  # the next list is read again, with the change (or the open draft)
        return done

    @router.get("/api/banks/{bank_name}/manage/deleted")
    def deleted(bank_name: str, allowed=Depends(guard("bank.read", "bank"))):
        bank = bank_of(bank_name)
        try:
            return {"questions": bank_admin.deleted_questions(bank.path, bank.layout)}
        except RuntimeError as exc:
            raise HTTPException(502, f"Couldn't read the bank: {exc}") from exc

    return router
