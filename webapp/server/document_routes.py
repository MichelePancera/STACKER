"""
Questions made from a document of the teacher's, on their page (agents/document_run.py; Michele, 2026-12-29):

  GET  /api/banks/{bank}/documents                 the documents read for this bank, newest first
  POST /api/banks/{bank}/documents {material, wish, pages}   read one; answers what its page shows
  GET  /api/banks/{bank}/documents/{run}           what the page shows now
  POST .../{run}/go   .../{run}/stop               read what is left; stop reading
  POST .../{run}/more {wish, pages}                ask the same document for more questions
  POST .../{run}/question {id, picked, name, text, student}   the teacher's tick or correction ("*": all of them)
  POST .../{run}/settle {vary, category}           new numbers for each student or as printed; the folder they go in
  POST .../{run}/make   .../{run}/make-stop        write the ticked ones, in one draft

Reading and writing are billed to the person: never without a key. Nothing goes into the bank.
"""

from typing import Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from agents import document_run, materials
from agents.app_service import new_user_session
from agents.new_question import NO_AI_KEY
from agents.question_banks import resolve_bank
from agents.session import use_session


class ReadBody(BaseModel):
    material: str
    wish: str = ""
    pages: str = ""


class MoreBody(BaseModel):
    wish: str
    pages: str = ""


class QuestionBody(BaseModel):
    id: str
    picked: Optional[bool] = None
    name: Optional[str] = None
    text: Optional[str] = None
    student: Optional[str] = None
    answer: Optional[str] = None


class SettleBody(BaseModel):
    vary: Optional[bool] = None
    category: Optional[str] = None


def document_routes(guard: Callable) -> APIRouter:
    router = APIRouter()
    base = "/api/banks/{bank_name}/documents"
    read, write = guard("bank.read", "bank"), guard("bank.write", "bank")

    def of_bank(bank_name: str, run: str) -> str:
        """The run, when it is this bank's: its name alone would open another bank's."""
        try:
            if document_run.of_bank(run, bank_name):
                return run
        except document_run.DocumentError:
            pass
        raise HTTPException(404, "There's no such document read for this bank.")

    def needs_key(request: Request) -> None:
        if not request.app.state.has_ai_key():
            raise HTTPException(422, NO_AI_KEY)

    def in_words(act: Callable):
        try:
            return act()
        except (materials.MaterialRefused, ValueError, RuntimeError) as problem:
            raise HTTPException(422, str(problem)) from problem

    def with_ai(act: Callable):
        with use_session(new_user_session()):   # the models of Settings, and a log of its own
            return in_words(act)

    @router.get(base)
    def documents(bank_name: str, request: Request, allowed=Depends(read)):
        return {"documents": document_run.listing(bank_name)}

    @router.post(base, status_code=201)
    def begin(bank_name: str, body: ReadBody, request: Request, allowed=Depends(read)):
        needs_key(request)
        return document_run.view(with_ai(lambda: document_run.begin(resolve_bank(bank_name), body.material, body.wish, body.pages)))

    @router.get(base + "/{run}")
    def shown(bank_name: str, run: str, request: Request, allowed=Depends(read)):
        return document_run.view(of_bank(bank_name, run))

    @router.post(base + "/{run}/go")
    def go(bank_name: str, run: str, request: Request, allowed=Depends(read)):
        needs_key(request)
        of_bank(bank_name, run)
        with_ai(lambda: document_run.go(run, resolve_bank(bank_name)))
        return document_run.view(run)

    @router.post(base + "/{run}/stop")
    def stop(bank_name: str, run: str, request: Request, allowed=Depends(read)):
        document_run.stop(of_bank(bank_name, run))
        return document_run.view(run)

    @router.post(base + "/{run}/more")
    def more(bank_name: str, run: str, body: MoreBody, request: Request, allowed=Depends(read)):
        needs_key(request)
        of_bank(bank_name, run)
        with_ai(lambda: document_run.more(run, resolve_bank(bank_name), body.wish, body.pages))
        return document_run.view(run)

    @router.post(base + "/{run}/question")
    def question(bank_name: str, run: str, body: QuestionBody, request: Request, allowed=Depends(read)):
        of_bank(bank_name, run)
        in_words(lambda: document_run.keep_question(run, body.id, picked=body.picked, name=body.name, text=body.text, student=body.student))
        return document_run.view(run)

    @router.post(base + "/{run}/settle")
    def settle(bank_name: str, run: str, body: SettleBody, request: Request, allowed=Depends(read)):
        of_bank(bank_name, run)
        in_words(lambda: document_run.settle(run, body.vary, body.category))
        return document_run.view(run)

    @router.post(base + "/{run}/make")
    def make(bank_name: str, run: str, request: Request, allowed=Depends(write)):
        needs_key(request)
        of_bank(bank_name, run)
        with_ai(lambda: document_run.make(run, resolve_bank(bank_name)))
        return document_run.view(run)

    @router.post(base + "/{run}/make-stop")
    def make_stop(bank_name: str, run: str, request: Request, allowed=Depends(write)):
        document_run.make_stop(of_bank(bank_name, run))
        return document_run.view(run)

    return router
