"""
The live preview's "Technical information" — Moodle's own block of that
name under a question preview (Michele, 2026-09-30, after sending Moodle's
preview page as the model): for the variant on screen, the question note,
each input's teacher answer, and what the teacher's answers score — per PRT,
with STACK's response summary.

Two STACK-API calls, both from Python: /render (the note and the teacher
answers come back with the rendered question) and /grade with the teacher
answers filled in, the same way the preview's "Fill in correct responses"
button fills them (samplesolution per field; an empty field name means the
input itself). Cached per question text, so the preview's 3-second tick
doesn't repeat them, and only asked for while the section is open (see
ui/preview_panel.py's _render_technical_info).

A failed render is reported with the API's own message — the one place the
preview can say WHY a variant didn't render, since the browser can't read
the API's error replies (see stackapicalls.js's third edit).
"""

import functools
import re

from agents.stack_api_client import StackApiClient


def teacher_answers(render: dict) -> dict:
    """The teacher's answer for every input field, as /grade expects them."""
    answers = {}
    for name, spec in (render.get("questioninputs") or {}).items():
        for field, value in (spec.get("samplesolution") or {}).items():
            if "_val" in field:
                continue  # display-only entries
            answers[name if field == "" else field] = value
    return answers


def latex_for_markdown(text: str) -> str:
    """STACK's \\( \\) and \\[ \\] as the $ $ and $$ $$ Streamlit's markdown typesets."""
    text = re.sub(r"\\\((.*?)\\\)", lambda m: "$" + m.group(1).strip() + "$", text, flags=re.S)
    return re.sub(r"\\\[(.*?)\\\]", lambda m: "$$" + m.group(1).strip() + "$$", text, flags=re.S)


@functools.lru_cache(maxsize=32)
def technical_info(prepared_xml: str) -> dict:
    """
    For the question exactly as the preview renders it (one seed, one
    language): {"error": str} when it doesn't render, else {"seed", "note",
    "answers": {input: rendered teacher answer}, "grade": /grade's reply or
    None, "grade_error": str or None}.
    """
    client = StackApiClient()
    render, error = client.render(prepared_xml)
    if error:
        return {"error": error}
    answers = teacher_answers(render)
    grade, grade_error = client._post("grade", {
        "questionDefinition": prepared_xml, "answers": answers, "seed": render.get("questionseed"),
        "readOnly": False, "renderInputs": "",
    })
    return {
        "seed": render.get("questionseed"),
        "note": render.get("questionnote") or "",
        "answers": {
            name: spec.get("samplesolutionrender") or ""
            for name, spec in (render.get("questioninputs") or {}).items()
        },
        "grade": grade,
        "grade_error": grade_error,
    }
