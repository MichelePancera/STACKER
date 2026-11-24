"""
A bank's Overview page, the routes (Michele, 2026-11-09). The work is
agents/bank_overview.py's; this file says who may ask and puts GitHub's
refusals in plain words.

    GET /api/banks/{bank}/overview
        The bank's description (its README.md on main), its address on
        GitHub, and its activity: changes per day over the last year, who
        made them, the latest ones. Reads the clone only, no network call.
        The questions themselves come from GET /api/banks/{bank}/questions,
        which the page already reads.
    PUT /api/banks/{bank}/description   {text, opened_as}
        The description saved: one commit to main, as the person. 409 when
        it changed since the page opened it, 502 when GitHub refused.
    GET /api/banks/{bank}/settings
        The bank's settings (its bank_settings.json on main, agents/
        bank_settings.py): {settings, releases, suggested}. `releases` the
        STACK releases the page offers, newest first; `suggested` the newest
        STACK version found in the bank's own questions, with how many carry
        it, or null. Reads the clone only, no network call.
    PUT /api/banks/{bank}/settings      {settings, opened_as}
        The settings saved: one commit to main, as the person; {settings}
        as now on main. 409 when they changed since the page opened them,
        422 for a value that isn't one, 502 when GitHub refused.

Saving is a button the person pressed (standing rule, 2026-09-29).
"""

from typing import Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from agents import bank_overview, bank_settings


class DescriptionBody(BaseModel):
    text: str
    opened_as: str = ""   # the README the page showed, to refuse a save over someone else's


class SettingsBody(BaseModel):
    settings: dict
    opened_as: dict = {}   # the settings the page showed, to refuse a save over someone else's


def overview_routes(guard: Callable) -> APIRouter:
    router = APIRouter()

    def view(root: str) -> dict:
        return {"description": bank_overview.read_description(root),
                "web_address": bank_overview.web_address(root),
                "activity": bank_overview.activity(root)}

    def root_of(request: Request, bank_name: str) -> str:
        try:
            return request.app.state.bank_root(bank_name)
        except (RuntimeError, ValueError, KeyError):
            raise HTTPException(404, f"There's no bank called {bank_name!r} in the app.") from None

    @router.get("/api/banks/{bank_name}/overview")
    def overview(bank_name: str, request: Request, allowed=Depends(guard("bank.read", "bank"))):
        return view(root_of(request, bank_name))

    @router.put("/api/banks/{bank_name}/description")
    def save_description(bank_name: str, body: DescriptionBody, request: Request,
                         allowed=Depends(guard("bank.write", "bank"))):
        root = root_of(request, bank_name)
        try:
            bank_overview.save_description(body.text, root, body.opened_as)
        except bank_overview.DescriptionChanged:
            raise HTTPException(409, "Someone changed this bank's description since you opened it, so yours wasn't saved. "
                                     "Copy your text, reload the page to see theirs, then add yours again.") from None
        except RuntimeError as error:
            raise HTTPException(502, "GitHub didn't accept the change, so the description is as it was. "
                                     "Check your connection and that you may write to this bank, then try again.") from error
        return view(root)

    @router.get("/api/banks/{bank_name}/settings")
    def settings(bank_name: str, request: Request, allowed=Depends(guard("bank.read", "bank"))):
        root = root_of(request, bank_name)
        return {"settings": bank_settings.read_settings(root),
                "releases": [{"release": name, "stack_version": number}
                             for name, number in reversed(bank_settings.STACK_RELEASES)],
                "suggested": bank_settings.suggested_stack_version(root)}

    @router.put("/api/banks/{bank_name}/settings")
    def save_settings(bank_name: str, body: SettingsBody, request: Request,
                      allowed=Depends(guard("bank.write", "bank"))):
        root = root_of(request, bank_name)
        try:
            saved = bank_settings.save_settings(body.settings, root, body.opened_as)
        except bank_settings.SettingsChanged:
            raise HTTPException(409, "Someone changed this bank's settings since you opened them, so yours weren't saved. "
                                     "Reload the page to see theirs, then choose again.") from None
        except ValueError as error:
            raise HTTPException(422, f"{error} Nothing was saved.") from None
        except RuntimeError as error:
            raise HTTPException(502, "GitHub didn't accept the change, so the settings are as they were. "
                                     "Check your connection and that you may write to this bank, then try again.") from error
        return {"settings": saved}

    return router
