"""
A person's own pipelines, on the Assistants page (agents/my_pipelines.py; Michele, 2026-12-29):

  POST   /api/pipelines {copy, title}    a copy of any pipeline, theirs to change; answers it as the page shows it
  POST   /api/pipelines/bring {text}     one saved as a file; answers it, and what was left out ("left_out")
  PATCH  /api/pipelines/{name}           title, description, plan, build, analyze, tools, steps_off, readers, assistants
  DELETE /api/pipelines/{name}
  GET    /api/pipelines/{name}/file      it as one file, to keep or give to somebody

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
