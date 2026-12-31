"""
A set of questions made together, on its page (agents/question_set.py; Michele, 2026-12-29):

  GET  /api/banks/{bank}/sets                     the bank's sets, newest first
  POST /api/banks/{bank}/sets {wish, category, deep}   start one; answers what its page shows
  GET  /api/banks/{bank}/sets/{run}               what the page shows now (?fresh=true: after looking at its draft for changes made by hand)
  GET  .../{run}/question?id=&n=                  one question's XML (n: an earlier version)
  POST .../{run}/say {words, about}               the one box, of the set or of one question
  POST .../{run}/write   .../{run}/stop           write what is listed or failed; stop
  POST .../{run}/try {id}   .../{run}/mend {id}   the practice students ("*": all); what they found put right
  POST .../{run}/fine {id}   the teacher looked, and what was doubted is fine
  POST .../{run}/again {id}                        the change STACK refused, once more
  POST .../{run}/alone {id}                       one question moved to a draft of its own, to be added by itself
  POST .../{run}/added {id}                       the page added the draft to the bank, or that one question
  POST .../{run}/out {id, out}   .../{run}/order {ids}   .../{run}/describe {id, name, asks}   .../{run}/back {id, n}

What calls the AI is billed to the person: never without a key. Nothing goes into the bank.
"""

from typing import Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from agents import question_set
from agents.app_service import new_user_session
from agents.new_question import NO_AI_KEY
from agents.question_banks import resolve_bank
from agents.session import use_session


class BeginBody(BaseModel):
    wish: str
    category: str = ""
    deep: bool = False


class SayBody(BaseModel):
    words: str
    about: str = ""


class OneBody(BaseModel):
    id: str
    out: bool = True
    n: int = 0
    name: Optional[str] = None
    asks: Optional[str] = None


class OrderBody(BaseModel):
    ids: list[str]


def set_routes(guard: Callable) -> APIRouter:
    router = APIRouter()
    base = "/api/banks/{bank_name}/sets"
    read, write = guard("bank.read", "bank"), guard("bank.write", "bank")

    def of_bank(bank_name: str, run: str) -> str:
        try:
            if question_set.of_bank(run, bank_name):
                return run
        except question_set.SetError:
            pass
        raise HTTPException(404, "There's no such set of questions in this bank.")

    def act(bank_name: str, run: str, what: Callable, request: Optional[Request] = None) -> dict:
        """`request`: given when it calls the AI, which needs a key."""
        of_bank(bank_name, run)
        in_words(lambda: what(resolve_bank(bank_name)), request)
        return question_set.view(run)

    def in_words(what: Callable, request: Optional[Request] = None):
        if request is not None and not request.app.state.has_ai_key():
            raise HTTPException(422, NO_AI_KEY)
        try:
            with use_session(new_user_session()):   # the models of Settings, and a log of its own
                return what()
        except (ValueError, RuntimeError) as problem:
            raise HTTPException(422, str(problem)) from problem

    @router.get(base)
    def sets(bank_name: str, request: Request, allowed=Depends(read)):
        return {"sets": question_set.listing(bank_name)}

    @router.post(base, status_code=201)
    def begin(bank_name: str, body: BeginBody, request: Request, allowed=Depends(write)):
        return question_set.view(in_words(lambda: question_set.begin(resolve_bank(bank_name), body.wish, body.category, body.deep), request))

    @router.get(base + "/{run}")
    def shown(bank_name: str, run: str, request: Request, fresh: bool = False, allowed=Depends(read)):
        of_bank(bank_name, run)
        if fresh:
            question_set.read_again(run, resolve_bank(bank_name))
        return question_set.view(run)

    @router.get(base + "/{run}/question")
    def question(bank_name: str, run: str, request: Request, id: str, n: int = 0, allowed=Depends(read)):
        of_bank(bank_name, run)
        return {"xml": in_words(lambda: question_set.question(run, resolve_bank(bank_name), id, n))}

    @router.post(base + "/{run}/say")
    def say(bank_name: str, run: str, body: SayBody, request: Request, allowed=Depends(write)):
        return act(bank_name, run, lambda bank: question_set.say(run, bank, body.words, body.about), request)

    @router.post(base + "/{run}/write")
    def write_them(bank_name: str, run: str, request: Request, allowed=Depends(write)):
        return act(bank_name, run, lambda bank: question_set.write(run, bank), request)

    @router.post(base + "/{run}/stop")
    def stop(bank_name: str, run: str, request: Request, allowed=Depends(write)):
        return act(bank_name, run, lambda _: question_set.stop(run))

    @router.post(base + "/{run}/try")
    def try_them(bank_name: str, run: str, body: OneBody, request: Request, allowed=Depends(write)):
        return act(bank_name, run, lambda bank: question_set.try_them(run, bank, body.id), request)

    @router.post(base + "/{run}/mend")
    def mend(bank_name: str, run: str, body: OneBody, request: Request, allowed=Depends(write)):
        return act(bank_name, run, lambda bank: question_set.mend(run, bank, body.id), request)

    @router.post(base + "/{run}/fine")
    def fine(bank_name: str, run: str, body: OneBody, request: Request, allowed=Depends(write)):
        return act(bank_name, run, lambda _: question_set.fine(run, body.id))

    @router.post(base + "/{run}/again")
    def again(bank_name: str, run: str, body: OneBody, request: Request, allowed=Depends(write)):
        return act(bank_name, run, lambda bank: question_set.try_again(run, bank, body.id), request)

    @router.post(base + "/{run}/out")
    def out(bank_name: str, run: str, body: OneBody, request: Request, allowed=Depends(write)):
        return act(bank_name, run, lambda bank: question_set.leave_out(run, bank, body.id, body.out))

    @router.post(base + "/{run}/order")
    def order(bank_name: str, run: str, body: OrderBody, request: Request, allowed=Depends(write)):
        return act(bank_name, run, lambda _: question_set.order(run, body.ids))

    @router.post(base + "/{run}/describe")
    def describe(bank_name: str, run: str, body: OneBody, request: Request, allowed=Depends(write)):
        return act(bank_name, run, lambda _: question_set.describe(run, body.id, body.name, body.asks))

    @router.post(base + "/{run}/added")
    def added(bank_name: str, run: str, request: Request, body: Optional[OneBody] = None, allowed=Depends(write)):
        return act(bank_name, run, lambda _: question_set.added(run, body.id if body else ""))

    @router.post(base + "/{run}/alone")
    def alone(bank_name: str, run: str, body: OneBody, request: Request, allowed=Depends(write)):
        return act(bank_name, run, lambda bank: question_set.alone(run, bank, body.id))

    @router.post(base + "/{run}/back")
    def back(bank_name: str, run: str, body: OneBody, request: Request, allowed=Depends(write)):
        return act(bank_name, run, lambda bank: question_set.back_to(run, bank, body.id, body.n))

    return router
