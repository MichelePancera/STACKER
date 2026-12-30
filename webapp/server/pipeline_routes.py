"""
A person's own pipelines, on the Assistants page (agents/my_pipelines.py; Michele, 2026-12-29):

  POST   /api/pipelines {copy, title}    a copy of any pipeline, theirs to change; answers it as the page shows it
  POST   /api/pipelines/bring {text}     one saved as a file; answers it, and what was left out ("left_out")
  PATCH  /api/pipelines/{name}           title, description, plan, build, analyze, tools, steps_off, readers, assistants
  DELETE /api/pipelines/{name}
  GET    /api/pipelines/{name}/file      it as one file, to keep or give to somebody

  POST   /api/pipelines/try-reader/{bank} {path, name, looks_for}   one reader on one question, now (billed)

Their instructions are saved by PUT /api/agents/{agent}/part with ?pipeline=. Files on this computer: only from it.
"""

from typing import Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel

from agents import my_pipelines, pipelines
from webapp.server.preview import from_this_machine


class CopyBody(BaseModel):
    copy_of: str
    title: str = ""


class BringBody(BaseModel):
    text: str


class TryReaderBody(BaseModel):
    path: str
    name: str
    looks_for: str


class ChangeBody(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    plan: Optional[dict] = None
    build: Optional[dict] = None
    analyze: Optional[dict] = None
    tools: Optional[list] = None
    steps_off: Optional[list] = None
    readers: Optional[list] = None
    assistants: Optional[dict] = None


def pipeline_routes(guard: Callable) -> APIRouter:
    router = APIRouter(prefix="/api/pipelines")
    person = guard("account.read", "workspace")

    def view(pipeline) -> dict:
        return pipelines.view(pipeline, pipelines.in_use_name())

    def refused(problem: Exception) -> HTTPException:
        return HTTPException(422, str(problem))

    @router.post("")
    def copy_pipeline(body: CopyBody, request: Request, allowed=Depends(person)):
        from_this_machine(request)
        try:
            return view(my_pipelines.copy(body.copy_of, body.title))
        except pipelines.PipelineProblem as problem:
            raise refused(problem) from None

    @router.post("/bring")
    def bring_pipeline(body: BringBody, request: Request, allowed=Depends(person)):
        from_this_machine(request)
        try:
            pipeline, left_out = my_pipelines.bring_in(body.text)
        except pipelines.PipelineProblem as problem:
            raise refused(problem) from None
        return {**view(pipeline), "left_out": left_out}

    @router.post("/try-reader/{bank_name}")
    def try_reader(bank_name: str, body: TryReaderBody, request: Request, allowed=Depends(guard("bank.read", "bank"))):
        """A tester wrote one and had to build a whole question to see it work (T12, 2026-12-30)."""
        from agents import students
        from agents.agent_settings import live_settings
        from agents.api_keys import missing_key_message
        from agents.backend_router import build_backend
        from agents.pipelines import OWN_READER
        from agents.question_bank import read_question_file
        from agents.question_banks import resolve_bank
        from agents.session import use_session
        from agents.stack_api_client import StackApiClient
        from webapp.server.description_routes import _session
        from_this_machine(request)
        reader = {"name": body.name.strip(), "looks_for": body.looks_for.strip()}
        if not all(reader.values()):
            raise HTTPException(422, "Give it a name and say what it looks for first.")
        try:
            bank = resolve_bank(bank_name)
            xml = read_question_file(body.path, bank_root=bank.path, layout=bank.layout)
        except (RuntimeError, ValueError) as problem:
            raise HTTPException(404, str(problem)) from None
        with use_session(_session(request.app.state)):
            missing = missing_key_message(live_settings().get(OWN_READER).model)
            if missing:
                raise HTTPException(422, missing)
            client = StackApiClient()
            if not client.is_reachable(timeout_seconds=20):
                raise HTTPException(503, "STACK isn't answering, so nothing was tried. Try again later.")
            return students.try_reader(reader, xml, client, build_backend(agent_name=OWN_READER))

    @router.patch("/{name}")
    def change_pipeline(name: str, body: ChangeBody, request: Request, allowed=Depends(person)):
        from_this_machine(request)
        try:
            return view(my_pipelines.change(name, body.model_dump(exclude_none=True)))
        except pipelines.PipelineProblem as problem:
            raise refused(problem) from None

    @router.delete("/{name}")
    def remove_pipeline(name: str, request: Request, allowed=Depends(person)):
        from_this_machine(request)
        try:
            my_pipelines.remove(name)
        except pipelines.PipelineProblem as problem:
            raise refused(problem) from None
        return {"removed": name}

    @router.get("/{name}/file")
    def pipeline_file(name: str, request: Request, allowed=Depends(person)):
        from_this_machine(request)
        try:
            text = my_pipelines.to_file(name)
        except pipelines.PipelineProblem as problem:
            raise HTTPException(404, str(problem)) from None
        return Response(text, media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{name}.pipeline.json"'})

    return router
