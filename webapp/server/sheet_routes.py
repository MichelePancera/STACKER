"""
Questions as a sheet of paper: GET /api/banks/{bank}/sheet, one page to print or
save as a PDF (2026-12-28; a tester asked for the exercises "on paper for the ones without a
laptop", and the app had no way).

STACK renders each question, as for the student preview and through the same memory
(preview.py's _kept_render), so the numbers on paper are a variant a student could get. The
page then draws each answer box as a line to write on (webapp/web/public/preview/sheet.js). The
answers, with the worked solution, are a part of their own on a new page, shown when asked.

The question's HTML is written by teachers, so the page is sandboxed as the preview's frame
is: it has no origin of its own and runs only this app's own scripts.

A question STACK can't show is a line on the sheet that says so; the others are printed.
"""

import ast
import html
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse

from agents import quiz as quizzes
from webapp.server.moodle_routes import _draft_questions, _NotADraft, _read_questions
from webapp.server.preview import _kept_render, _memory_of, _store, from_this_machine, prepared_answer, shown_language

MOST_QUESTIONS = 60
RENDERS_AT_ONCE = 4

POLICY = ("sandbox allow-scripts allow-modals; default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
          "font-src 'self'; img-src 'self' data: https:; connect-src 'none'; form-action 'none'; base-uri 'none'")

_PAGE = """<!doctype html>
<html lang="{language}">
<head>
<meta charset="utf-8">
<title>{title}</title>
<link rel="stylesheet" href="/preview/sheet.css">
<script src="/preview/frame-config.js"></script>
<script src="/mathjax/MathJax.js?config=TeX-MML-AM_CHTML"></script>
</head>
<body{shows_answers}>
<header><h1 contenteditable="plaintext-only" spellcheck="false" title="Click to change the title">{title}</h1><p class="who">{name} <span></span> {date} <span></span></p></header>
<main>{questions}</main>
<section class="answers"><p class="new-page">On a new page when printed</p><h2>{answers_title}</h2>{answers}</section>
<script src="/preview/sheet.js"></script>
</body>
</html>
"""


# The sheet's own words (blind test, 2026-12-28: "Name" and "Date" over French questions). Others read English.
_WORDS = {"en": ("Exercises", "Name", "Date", "Answers"), "fr": ("Exercices", "Nom", "Date", "Réponses"),
          "it": ("Esercizi", "Nome", "Data", "Risposte"), "de": ("Aufgaben", "Name", "Datum", "Lösungen"),
          "es": ("Ejercicios", "Nombre", "Fecha", "Respuestas"), "pt": ("Exercícios", "Nome", "Data", "Respostas"),
          "nl": ("Oefeningen", "Naam", "Datum", "Antwoorden")}


def _with_assets(text: str, reply: dict) -> str:
    assets = reply.get("questionassets")
    for name, url in (assets.items() if isinstance(assets, dict) else ()):
        text = text.replace(name, url)
    return re.sub(r"\[\[(?:feedback|validation):\w+\]\]", "", text)


def _the_question(reply: dict) -> str:
    text = str(reply.get("questionrender") or "")
    for name, box in (reply.get("questioninputs") or {}).items():
        text = text.replace(f"[[input:{name}]]", str(box.get("render") or ""))
    return _with_assets(text, reply)


def _python_or_json(value) -> dict:
    """STACK's API sends these as objects; an empty one comes as a list."""
    if isinstance(value, str):
        try:
            value = ast.literal_eval(value)
        except (ValueError, SyntaxError):
            return {}
    return value if isinstance(value, dict) else {}


def _the_answer(reply: dict) -> str:
    """Each box's right answer: STACK's own formula of it, or the words of the options to tick."""
    lines = []
    for box in (reply.get("questioninputs") or {}).values():
        formula = str(box.get("samplesolutionrender") or "").strip()
        if formula:
            lines.append(formula if formula.startswith("<") else f"\\({formula}\\)")
            continue
        options = _python_or_json(_python_or_json(box.get("configuration")).get("options"))
        right = _python_or_json(box.get("samplesolution")).values()
        lines += [str(options.get(str(v), v)) for v in right if str(v)]
    return _with_assets("".join(f"<li>{line}</li>" for line in lines), reply)


def sheet_routes(guard: Callable, browser_for: Callable) -> APIRouter:
    """`browser_for(request, workspace)`: the workspace's BankBrowser."""
    router = APIRouter()

    @router.get("/api/banks/{bank_name}/sheet")
    def sheet(bank_name: str, request: Request, allowed=Depends(guard("bank.read", "bank"))):
        """
        ?q=<path> (repeated) or ?quiz=<its file name>; &branch= a draft, or * for each question's own draft where it has one; &title=; &language= the version to show of a question in several;
        &sheet_language= the language the questions are in, for the sheet's own words;
        &variant= 1, 2, ...: each question's variant of that number, going round; &answers=1.
        """
        from_this_machine(request)
        asked = request.query_params
        browser = browser_for(request, allowed.workspace)
        root, layout = request.app.state.bank_root(bank_name), browser.layout(bank_name)
        title, paths, left_out, marks = asked.get("title") or "", asked.getlist("q"), 0, {}
        try:
            if asked.get("quiz"):
                quiz, _ = quizzes.read_quiz(asked["quiz"], bank_root=root, layout=layout, fetch=False)
                title, paths = title or quiz.name, [q.question for q in quiz.questions if not q.in_quiz_folder]
                marks = {q.question: f"{q.maxmark:g}" for q in quiz.questions}   # as on a paper exam: [2] (T45, 2026-12-30)
                left_out = sum(r.randomcount for r in quiz.randomslots)
                paths = list(dict.fromkeys(paths))
                ref = "origin/main"  # a quiz's draft holds the quiz; its questions are the bank's
            elif asked.get("branch") not in (None, "", "*"):
                ref, available = _draft_questions(browser, bank_name, asked["branch"], root, layout)
                paths = [p for p in dict.fromkeys(paths) if p in available]
            else:
                ref, paths = "origin/main", list(dict.fromkeys(paths))
            if not paths:
                raise HTTPException(422, "There is no question to print here.")
            if len(paths) > MOST_QUESTIONS:
                raise HTTPException(422, f"A sheet holds up to {MOST_QUESTIONS} questions: {len(paths)} were asked for.")
            questions = _read_questions(root, layout, dict.fromkeys(paths, ref))
            if ref == "origin/main" and not asked.get("quiz"):
                # A question not in the bank yet is printed from its draft: three new ones are three drafts, and
                # had no sheet in common (blind test, 2026-12-28).
                drafts = browser.open_session_branches(bank_name)
                for path in paths:
                    if drafts.get(path) and (asked.get("branch") == "*" or not questions[path].strip()):
                        questions[path] = _read_questions(root, layout, {path: f"origin/{drafts[path][0]}"})[path] or questions[path]
        except _NotADraft as exc:
            raise HTTPException(422, f"{exc}.") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(502, f"Couldn't read the bank: {exc}") from exc
        variant = max(1, int(asked["variant"])) if str(asked.get("variant") or "").isdigit() else 1

        app, memory = request.app, _memory_of(request.app, allowed.workspace.id)

        def rendered(path: str) -> tuple:
            """(title, language, STACK's reply or None, why not)"""
            name: Optional[str] = path.rsplit("/", 1)[-1].removesuffix(".xml").replace("_", " ")
            try:
                xml = questions[path]
                if not xml.strip():
                    return name, None, None, "it isn't written yet"
                prepared = prepared_answer(memory, xml)
                seeds = prepared["seeds"]
                language = shown_language(prepared["languages"], asked.get("language"))
                with memory.lock:
                    kept = memory.questions.get(prepared["preview_id"]) or xml
                return prepared["title"] or name, language, _kept_render(
                    app.state.stack_api, memory, prepared["preview_id"], kept, seeds[(variant - 1) % len(seeds)], language, _store(app)), ""
            except HTTPException as failure:
                if failure.status_code == 503:
                    raise
                return name, None, None, str(failure.detail)

        with ThreadPoolExecutor(RENDERS_AT_ONCE) as pool:
            drawn = list(pool.map(rendered, paths))
        shown, answers = [], []
        for number, (path, (name, language, reply, why_not)) in enumerate(zip(paths, drawn), start=1):
            if reply is None:
                shown.append(f'<section class="question left-out"><p>{number}. “{html.escape(name)}” isn\'t on this sheet: {html.escape(why_not)}</p></section>')
                continue
            shown.append(f'<section class="question"{f' lang="{html.escape(language)}"' if language else ""}><b class="number">{number}.</b><div>{_the_question(reply)}</div>'
                         + (f'<span class="marks">[{marks[path]}]</span>' if path in marks else "") + "</section>")
            worked = _with_assets(str(reply.get("questionsamplesolutiontext") or ""), reply)
            answers.append(f'<section class="question"><b class="number">{number}.</b><div><p class="name">{html.escape(name)}</p>'
                           f"<ul>{_the_answer(reply)}</ul>{worked}</div></section>")
        if left_out:
            shown.append(f'<section class="question left-out"><p>{left_out} random question{"s" if left_out != 1 else ""} of this quiz '
                         "not on this sheet: Moodle picks them for each student.</p></section>")
        # What the questions are written in: said by who asked for the sheet, else the version shown of a question in several.
        written_in = asked.get("sheet_language") or drawn[0][1] or "en"
        exercises, name, date, answers_title = _WORDS.get(written_in[:2].lower(), _WORDS["en"])
        page = _PAGE.format(title=html.escape(title or exercises), language=html.escape(written_in), name=name, date=date, answers_title=answers_title,
                            shows_answers=' class="with-answers"' if asked.get("answers") else "",
                            questions="".join(shown), answers="".join(answers))
        return HTMLResponse(page, headers={"Content-Security-Policy": POLICY, "Cache-Control": "no-store"})

    return router
