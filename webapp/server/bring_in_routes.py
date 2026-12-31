"""
Bringing questions in from a Moodle XML file, the routes (2026-12-28). The work is agents/bring_in.py's.

    POST /api/banks/{bank}/bring-in/read    {xml}
        What the file holds: {"questions": [{number, name, kind, category, problem, here, pictures}]}; `here`: the question of the
        bank it is, {path, category, same, what: [parts the file has otherwise], parts, others: how}, or null; `pictures`:
        {come: files it carries, missing: names its texts show and the file lacks}. Changes nothing.
        422, in words, for a file that can't be read.
    POST /api/banks/{bank}/bring-in/check   {xml, numbers}
        STACK's word on those questions: {"checked": [{number, tried, works, words}]}; `tried` is false
        when STACK didn't answer, which says nothing about the question. The page asks for a few at a
        time, so a long file shows its results as they come. Free; changes nothing.
    POST /api/banks/{bank}/bring-in/add     {xml, numbers, category, copies}
        Those questions into the bank, one commit on main as the person; `category` null keeps the file's own.
        One the bank already has becomes its next version, unless `copies` asks for a second question.
        {"paths": {number: path}, "updated": how many were here}. 422 in words, 502 when git refused.

The file travels with each call and nothing of it is kept here. Every write is a button the person pressed
(standing rule, 2026-09-29).
"""

from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from agents import bring_in, guide_work
from agents.app_service import question_category
from agents.question_banks import resolve_bank

MOST_CHECKED_AT_ONCE = 5


class FileBody(BaseModel):
    xml: str


class ChosenBody(FileBody):
    numbers: list[int]


class AddBody(ChosenBody):
    category: Optional[str] = None
    copies: bool = False


def bring_in_routes(guard: Callable, browser_of: Callable) -> APIRouter:
    router = APIRouter()

    def bank_of(bank_name: str):
        try:
            return resolve_bank(bank_name)
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(404, f"There is no bank called '{bank_name}'.") from exc

    def found_in(xml: str) -> list:
        try:
            return bring_in.found_in(xml)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post("/api/banks/{bank_name}/bring-in/read")
    def read(bank_name: str, body: FileBody, allowed=Depends(guard("bank.read", "bank"))):
        found, bank = found_in(body.xml), bank_of(bank_name)
        layout = bank.layout
        try:
            here = bring_in.already_here(found, bank)
        except RuntimeError:   # the bank can't be read now: the file can, and adding says what is wrong
            here = {}
        return {"questions": [{"number": q.number, "name": q.name, "kind": q.kind, "category": q.category, "problem": q.problem,
                               "here": {**here[q.number], "category": question_category(here[q.number]["path"], layout)} if q.number in here else None,
                               "pictures": bring_in.pictures_of(q.xml)} for q in found]}

    @router.post("/api/banks/{bank_name}/bring-in/check")
    def check(bank_name: str, body: ChosenBody, allowed=Depends(guard("bank.read", "bank"))):
        chosen = [q for q in found_in(body.xml) if q.number in body.numbers and not q.problem][:MOST_CHECKED_AT_ONCE]
        client = guide_work._client()

        def try_it(q):
            try:
                words = guide_work.check(q.xml, client)
                tried = not words.startswith(guide_work.NOT_TRIED)
            except Exception as problem:  # noqa: BLE001 - one broken question never ends the round for the others
                words, tried = f"It couldn't be checked: {problem}", False
            return {"number": q.number, "tried": tried, "works": words.startswith("It works"), "words": words}

        # At once, as the Guide's own check does: one after the other took 11 s a question (2026-12-29).
        with ThreadPoolExecutor(guide_work.CHECKS_AT_ONCE) as pool:
            checked = list(pool.map(try_it, chosen))
        return {"checked": checked}

    @router.post("/api/banks/{bank_name}/bring-in/add")
    def add(bank_name: str, body: AddBody, request: Request, allowed=Depends(guard("bank.write", "bank"))):
        bank = bank_of(bank_name)
        chosen = [q for q in found_in(body.xml) if q.number in body.numbers]
        try:
            here = {} if body.copies else {number: q["path"] for number, q in bring_in.already_here(chosen, bank).items()}
            paths = bring_in.add(chosen, bank, body.category, here)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(502, "GitHub didn't take the questions, so nothing was added. Check your connection and "
                                     f"that you can work on this bank, then try again. ({exc})") from exc
        browser = browser_of(request, allowed.workspace)
        if hasattr(browser, "forget"):
            browser.forget()
        return {"paths": {str(number): path for number, path in paths.items()}, "updated": len(set(here) & set(paths))}

    return router
