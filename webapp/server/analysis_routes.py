"""
An analysis of a bank's questions, on its page (agents/analysis_run.py; Michele, 2026-12-29):

  GET  /api/banks/{bank}/analyses                  the bank's analyses, newest first
  POST /api/banks/{bank}/analyses {only, ai, outline}   start one; answers what its page shows
  POST /api/banks/{bank}/analyses/improve {questions}   the same on these questions, as they stand now (agents/improve.py)
  GET  /api/banks/{bank}/analyses/{run}            what the page shows now
  POST .../{run}/go {ai}   .../{run}/stop          carry it on (with the AI's parts, or as it was); stop it
  POST .../{run}/choose {finding, path, on}        fix this (a finding's question, "*" for all of them; a missing question)
  POST .../{run}/fix-now   .../{run}/fix-stop      what is chosen, put right at once in one draft (agents/analysis_fix.py)
  GET  .../{run}/question?path=&now=               a question's XML as it was analysed, or as it stands now (its draft), for its preview
  POST .../{run}/fix                               the person pressed "Fix them": an issue and its batch, in draft
  GET  .../{run}/report                            the report as a page to keep

The check is free. The AI's parts are billed to the person: they run only when asked for (`ai`), and never without a key.
"""

from typing import Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from agents import analysis_fix, analysis_handover, analysis_report, analysis_run, bank_analysis, improve
from agents.app_service import new_user_session
from agents.human_edit import save_targets_for_questions
from agents.new_question import NO_AI_KEY
from agents.question_banks import resolve_bank
from agents.session import use_session


class BeginBody(BaseModel):
    only: list[str] = []
    ai: bool = False
    outline: str = ""


class ImproveBody(BaseModel):
    questions: list[str]


class GoBody(BaseModel):
    ai: Optional[bool] = None
    every: bool = False


class ChooseBody(BaseModel):
    finding: str
    path: str = ""
    on: bool = True
    fine: bool = False   # "It's fine": the person judged it, and it leaves the list


def analysis_routes(guard: Callable) -> APIRouter:
    router = APIRouter()
    base = "/api/banks/{bank_name}/analyses"
    read, write = guard("bank.read", "bank"), guard("bank.write", "bank")

    def of_bank(bank_name: str, run: str) -> str:
        """The run, when it is this bank's: a run's name alone would open another bank's to whoever guesses it."""
        try:
            _, info = bank_analysis._load(run)
        except bank_analysis.AnalyzeError as problem:
            raise HTTPException(404, str(problem)) from problem
        if info.get("kind") != "configured" or info.get("name") != bank_name:
            raise HTTPException(404, "There's no such analysis of this bank.")
        return run

    def needs_key(request: Request, ai: Optional[bool]) -> None:
        if ai and not request.app.state.has_ai_key():
            raise HTTPException(422, NO_AI_KEY)

    def in_words(act: Callable):
        try:
            return act()
        except (bank_analysis.AnalyzeError, ValueError, RuntimeError) as problem:
            raise HTTPException(422, str(problem)) from problem

    @router.get(base)
    def analyses(bank_name: str, request: Request, allowed=Depends(read)):
        return {"analyses": analysis_run.listing(bank_name)}

    @router.post(base, status_code=201)
    def begin(bank_name: str, body: BeginBody, request: Request, allowed=Depends(read)):
        needs_key(request, body.ai)
        with use_session(new_user_session()):   # the models of Settings, and a log of its own
            run = in_words(lambda: analysis_run.begin(bank_name, body.only, body.ai, body.outline))
        return analysis_run.view(run)

    @router.post(base + "/improve", status_code=201)
    def begin_improve(bank_name: str, body: ImproveBody, request: Request, allowed=Depends(write)):
        needs_key(request, True)
        with use_session(new_user_session()):
            run = in_words(lambda: improve.begin(bank_name, body.questions))
        return analysis_run.view(run)

    @router.get(base + "/{run}")
    def shown(bank_name: str, run: str, request: Request, allowed=Depends(read)):
        return analysis_run.view(of_bank(bank_name, run))

    @router.post(base + "/{run}/go")
    def go(bank_name: str, run: str, body: GoBody, request: Request, allowed=Depends(read)):
        needs_key(request, body.ai)
        of_bank(bank_name, run)
        with use_session(new_user_session()):
            in_words(lambda: analysis_run.go(run, body.ai, body.every))
        return analysis_run.view(run)

    @router.post(base + "/{run}/stop")
    def stop(bank_name: str, run: str, request: Request, allowed=Depends(read)):
        analysis_run.stop(of_bank(bank_name, run))
        return analysis_run.view(run)

    @router.post(base + "/{run}/choose")
    def choose(bank_name: str, run: str, body: ChooseBody, request: Request, allowed=Depends(read)):
        of_bank(bank_name, run)
        if body.finding == improve.PLAN:
            in_words(lambda: improve.choose_plan(run, body.path, body.on))
            return analysis_run.view(run)
        in_words(lambda: bank_analysis.decide(run, body.finding, body.path, ("skipped" if body.on else "later") if body.fine else "batch" if body.on else "later"))
        return analysis_run.view(run)

    @router.post(base + "/{run}/fix-now")
    def fix_now(bank_name: str, run: str, request: Request, allowed=Depends(write)):
        needs_key(request, True)
        of_bank(bank_name, run)
        with use_session(new_user_session()):
            in_words(lambda: analysis_fix.fix(run, resolve_bank(bank_name)))
        return analysis_run.view(run)

    @router.post(base + "/{run}/fix-stop")
    def fix_stop(bank_name: str, run: str, request: Request, allowed=Depends(write)):
        analysis_fix.stop(of_bank(bank_name, run))
        return analysis_run.view(run)

    @router.get(base + "/{run}/question")
    def question(bank_name: str, run: str, path: str, request: Request, now: bool = False, allowed=Depends(read)):
        _, info = bank_analysis._load(of_bank(bank_name, run))
        found = next((q for q in info["questions"] if q["path"] == path), None)
        if found is None:
            raise HTTPException(404, "That question isn't in this analysis.")
        if now:
            bank, file = resolve_bank(bank_name), analysis_run.question_file(path, info)
            return {"xml": save_targets_for_questions([file], bank_root=bank.path, layout=bank.layout)[file][0].current_xml}
        with open(found["xml"], encoding="utf-8", errors="replace") as f:
            return {"xml": f.read()}

    @router.post(base + "/{run}/fix", status_code=201)
    def fix(bank_name: str, run: str, request: Request, allowed=Depends(write)):
        of_bank(bank_name, run)
        made = in_words(lambda: analysis_handover.hand_over(run))
        return {"number": made["issue"]}

    @router.get(base + "/{run}/report", response_class=HTMLResponse)
    def report(bank_name: str, run: str, request: Request, allowed=Depends(read)):
        page = analysis_report.page(analysis_run.view(of_bank(bank_name, run)))
        return HTMLResponse(page, headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
                                           "Content-Disposition": f'attachment; filename="{run}.html"'})

    return router
