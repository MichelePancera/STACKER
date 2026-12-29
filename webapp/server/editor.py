"""
The hand editor's server side (docs/webapp_plan.md section 3.3, "Edit by
hand"; built 2026-10-07, phase 1 step 2): the PRT and INPUT/QTEST forms,
answered from the SAME parsers the agents and the dev UI use, and what the
editor shows of a question beyond its editable sections.

WHY THE FORMS ARE ANSWERED HERE, NOT IN THE BROWSER (tech plan section 11,
"PRT editor served from the server's parser"): a PRT is kept as its spec
text, the text the Author reads and writes (agents/prt_qtest_format.py). A
TypeScript copy of that parser would drift from the Python one, and a form
that reads a PRT differently from the agents would put a silent edit into
every save. So the page sends a section's text (and one change), and gets
back the new text plus everything to draw: agents/prt_form.py and
agents/keyed_form.py do the work.

THE ROUTES (POST, JSON):
- /api/forms/prt {name, body, change?}: one PRT's form (prt_form()).
- /api/forms/keyed {kind, body, change?, input_names, prt_names}: one
  INPUT or QTEST section's form (keyed_form()).
- /api/forms/short {text, values, only_if, boxes, solution}: a new question's
  short form, made into the editor's sections by code (agents/short_form.py).
The first two answer 422 with plain words when the text doesn't read as that kind of
section; the page then shows the plain text box so it can be repaired.

ALSO HERE: question_settings(), the question's own settings as the file has
them. The name, default mark, penalty, options and standard feedback are
changed through the fields view (its SETTINGS section,
agents/question_settings.py). The ID number, specific feedback, tags and
deployed variants are shown read-only: the fields view doesn't carry them, and
a second, XML-shaped write path would be its own source of data-loss bugs.
"""

from typing import Callable, Optional
from xml.etree import ElementTree

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from agents import editor_store, short_form
from agents.keyed_form import keyed_form
from agents.prt_form import prt_form
from agents.prt_qtest_format import effective_question_penalty
from agents.question_settings import NONE, OPTIONS, STANDARD_FEEDBACK

# A section's text is a few KB; this is generous and stops a runaway body.
_MAX_BODY = 200_000


class PrtFormBody(BaseModel):
    name: str = Field(max_length=200)
    body: str = Field(max_length=_MAX_BODY)
    change: Optional[dict] = None


class KeyedFormBody(BaseModel):
    kind: str = Field(max_length=10)
    body: str = Field(max_length=_MAX_BODY)
    change: Optional[dict] = None
    input_names: list[str] = []
    prt_names: list[str] = []


class ShortFormBody(BaseModel):
    text: str = Field(max_length=20_000)
    values: dict[str, str] = {}
    only_if: str = Field(default="", max_length=2_000)
    boxes: list[dict] = Field(default=[], max_length=short_form.MOST_BOXES)
    solution: str = Field(default="", max_length=20_000)


def form_routes(guard: Callable) -> APIRouter:
    router = APIRouter()

    @router.post("/api/forms/prt")
    def prt(body: PrtFormBody, allowed=Depends(guard("question.edit", "workspace"))):
        try:
            return prt_form(body.name, body.body, body.change)
        except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            raise HTTPException(422, f"This tree can't be shown as a form: {exc}") from exc

    @router.post("/api/forms/keyed")
    def keyed(body: KeyedFormBody, allowed=Depends(guard("question.edit", "workspace"))):
        try:
            return keyed_form(body.kind, body.body, body.change, body.input_names, body.prt_names)
        except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            raise HTTPException(422, f"This section can't be shown as a form: {exc}") from exc

    @router.post("/api/forms/short")
    def short(body: ShortFormBody, allowed=Depends(guard("question.edit", "workspace"))):
        """The short form of a new question (agents/short_form.py): the sections it makes, or what to change. No AI."""
        form = body.model_dump()
        return {"names": short_form.names(form), **short_form.build(form, editor_store.StackApiClient())}

    return router


# --- What the editor shows read-only ---------------------------------------------------

def _question(xml: str):
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError:
        return None
    return root if root.tag == "question" else root.find("question")


def question_settings(xml: str) -> dict:
    """
    What the editor shows read-only, from the question's XML: each value as
    written, None when the file leaves it out (STACK's default then applies).
    `penalty` is what STACK charges (agents/prt_qtest_format.py's
    effective_question_penalty): a node penalty left empty charges this.
    """
    question = _question(xml)
    if question is None:
        return {}

    def text(tag: str) -> Optional[str]:
        element = question.find(tag)
        if element is None:
            return None
        inner = element.find("text")
        return (inner.text if inner is not None else element.text) or ""

    declared_penalty = text("penalty")
    try:
        # Written short ("0", "0.1"), not in the 7-decimal style question tests use.
        penalty = f"{float(effective_question_penalty(declared_penalty)):g}"
    except ValueError:
        penalty = declared_penalty or ""
    return {
        "name": text("name") or "",
        "idnumber": text("idnumber") or "",
        "defaultmark": text("defaultgrade"),
        "penalty": penalty,
        "penalty_declared": declared_penalty is not None,
        "specificfeedback": text("specificfeedback"),
        "questiondescription": text("questiondescription"),
        "tags": [t.findtext("text", "") for t in question.findall("tags/tag")],
        # `value`: as written (None: left out); `default`, `choices`: what the form offers. Changed as the
        # SETTINGS section (agents/question_settings.py).
        "options": [{"key": key, "label": label, "value": NONE if key == "matrixparens" and text(key) == "" else text(key),
                     "default": default, "choices": choices} for key, label, default, choices in OPTIONS],
        "standard_feedback": [{"key": key, "label": label, "value": text(key)} for key, label in STANDARD_FEEDBACK],
        "hints": [h.findtext("text", "") for h in question.findall("hint")],
        "deployed_seeds": [s.text.strip() for s in question.findall("deployedseed") if (s.text or "").strip()],
    }
