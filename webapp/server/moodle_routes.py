"""
Moodle, the routes (the UI restructure, 2026-10-30, docs/ui_restructure.md
§8.4): getting questions into the person's Moodle course, by download.

- GET /api/moodle: the person's Moodles, each a name and its import page
  (Settings › Moodle, agents/moodle_sites.py; several since 2026-11-09), the
  first one's page as `import_url` (null when none is set), and whether they
  can be set here (only the desktop app has Settings).
- POST /api/banks/{bank}/moodle-export: ticked questions, a category or the
  whole bank as ONE Moodle XML file the browser downloads (one name for the
  act everywhere: Download for Moodle). The bank's categories are kept and
  every question is made import-safe (agents/moodle_export.py's
  bank_export), then given the bank's settings (agents/bank_settings.py: its
  STACK version stamped, its feedback where the bank puts it). Nothing is sent to Moodle: this codebase makes no call to
  Moodle (CLAUDE.md, "No Moodle connection, by design").
- POST .../moodle-export/compared: the same questions against what came in from a
  Moodle file, for the dialog after the download (agents/since_moodle.py).

A real sync with Moodle (the qbank_gitsync plugin route, issue #25) lands
here later, as another kind of hand-over beside the download.
"""

import os
from typing import Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel

from agents import bank_settings, question_bank
from agents import moodle_sites, since_moodle
from agents.moodle_export import (bank_export, bank_export_file_name, category_text_of, moodle_import_url,
                                  plain_file_name)


class MoodleExportBody(BaseModel):
    """
    Which questions: `paths` (the ticked ones), or `category` (a category of
    the bank as its list names it, "algebra / linear", its subcategories
    included; "" for every question). `branch`: a draft's branch, to download
    the questions as that draft has them instead of as the bank does.
    `drafts`: other drafts, each read for the questions changed in it (a set
    where one question has a draft of its own). With `paths`, a question in
    none of them is the bank's.
    """

    paths: Optional[list[str]] = None
    category: Optional[str] = None
    branch: Optional[str] = None
    drafts: list[str] = []


def _norm_category(category: str) -> str:
    """ "algebra / linear" or "algebra/linear" -> "algebra/linear" (agents/quiz.py's bank_category form)."""
    return "/".join(part.strip() for part in category.replace("\\", "/").split("/") if part.strip())


def moodle_routes(guard: Callable, browser_for: Callable) -> APIRouter:
    """`browser_for(request, workspace)`: the workspace's BankBrowser (the bank as the list shows it)."""
    router = APIRouter()

    @router.get("/api/moodle")
    def moodle(request: Request, allowed=Depends(guard("account.read", "workspace"))):
        """
        The Moodles whose import pages the Download for Moodle menu and dialog
        link to (`moodles`, the first used first; `import_url` the first one's,
        None when none is set), and `can_set`: whether this app can set them
        (the desktop app's Settings › Moodle); elsewhere the dialog shows only
        the plain line.
        """
        url = moodle_import_url()   # loads .env first, so a developer's MOODLE_IMPORT_URL counts
        return {"import_url": url, "moodles": moodle_sites.list_moodles(),
                "can_set": getattr(request.app.state, "desktop_settings", None) is not None}

    def chosen(bank_name: str, body: MoodleExportBody, request: Request, allowed) -> tuple:
        """({path: the ref it is read from}, the bank's folder, its layout) of what is asked for; refused in words."""
        if body.paths is None and body.category is None:
            raise HTTPException(422, "Say which questions to download: tick some, or pick a category.")
        if body.paths is not None and body.category is not None:
            raise HTTPException(422, "Download ticked questions or a category, not both at once.")
        browser = browser_for(request, allowed.workspace)
        root, layout = request.app.state.bank_root(bank_name), browser.layout(bank_name)
        from agents.quiz import in_category

        try:
            refs = {} if body.branch and body.paths is None else dict.fromkeys(browser.questions(bank_name), "origin/main")
            if body.branch:
                ref, held = _draft_questions(browser, bank_name, body.branch, root, layout)
                refs.update(dict.fromkeys(held, ref))
            for draft in body.drafts:
                ref, _ = _draft_questions(browser, bank_name, draft, root, layout)
                refs.update(dict.fromkeys(question_bank.questions_changed_on_branch(draft, bank_root=root, layout=layout), ref))
            available = list(refs)
        except _NotADraft as exc:
            raise HTTPException(422, f"{exc}, so nothing was downloaded. Open the question again.") from exc
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(502, f"Couldn't read the bank, so nothing was downloaded: {exc}") from exc
        where = "this draft" if body.branch else "the bank"
        if body.paths is not None:
            wanted = list(dict.fromkeys(body.paths))
            if not wanted:
                raise HTTPException(422, "Tick at least one question to download.")
            missing = [path for path in wanted if path not in available]
            if missing:
                raise HTTPException(422, f"'{missing[0]}' isn't in {where}, so nothing was downloaded. "
                                         "Reload the list and tick it again.")
        else:
            category = _norm_category(body.category)
            wanted = [path for path in available if in_category(path, category, True, layout)]
            if not wanted and not category:
                # The whole bank asked for, and it has none: said so, not "no question in the category ''".
                raise HTTPException(422, f"{'This draft' if body.branch else 'This bank'} has no questions yet, "
                                         "so nothing was downloaded.")
            if not wanted:
                raise HTTPException(422, f"There's no question in the category '{body.category}', so nothing was downloaded.")
        return {path: refs[path] for path in wanted}, root, layout

    @router.post("/api/banks/{bank_name}/moodle-export")
    def moodle_export(bank_name: str, body: MoodleExportBody, request: Request,
                      allowed=Depends(guard("bank.read", "bank"))):
        """
        The questions asked for, as one Moodle XML file to import (a download).
        Refused, with nothing downloaded, for a path the bank (or the draft)
        doesn't hold, a category with no question, or a question not written
        yet. `X-Question-Count` says how many questions the file holds.
        """
        refs, root, layout = chosen(bank_name, body, request, allowed)
        try:
            questions = _read_questions(root, layout, refs)
            gitsync_categories = _gitsync_categories(root, layout, refs) if layout == "gitsync" else None
            content = bank_export(bank_name, questions, layout, gitsync_categories)
            content = bank_settings.apply(content, bank_settings.settings_for(root))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(502, f"Couldn't read the bank, so nothing was downloaded: {exc}") from exc
        filename = bank_export_file_name(bank_name, list(refs), body.category if body.paths is None else None)
        return Response(content, media_type="application/xml",
                        headers={"Content-Disposition": f'attachment; filename="{plain_file_name(filename)}"',
                                 "X-Question-Count": str(len(refs))})

    @router.post("/api/banks/{bank_name}/moodle-export/compared")
    def compared(bank_name: str, body: MoodleExportBody, request: Request, allowed=Depends(guard("bank.read", "bank"))):
        """
        The same questions, each against the one that came in from a Moodle file: {"same": [paths], "changed": [{"path",
        "parts", "others"}], "made_here": how many never did} (agents/since_moodle.py). The bank's settings count, as in the file.
        """
        refs, root, layout = chosen(bank_name, body, request, allowed)
        try:
            settings = bank_settings.settings_for(root)
            found = since_moodle.compared(root, layout, {path: bank_settings.apply(xml, settings)
                                                         for path, xml in _read_questions(root, layout, refs).items()})
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(502, f"Couldn't compare them with what came in: {exc}") from exc
        return found

    return router


class _NotADraft(ValueError):
    """A branch no open draft of the bank names."""


def _draft_questions(browser, bank_name: str, branch: str, root: str, layout: str) -> tuple:
    """
    (ref, question paths) of an open draft: only a branch the bank's open
    drafts name is read (so a name like "--upload-pack=…" never reaches git),
    and every question on it, as a list read from it.
    """
    open_branches = {b for branches in browser.open_session_branches(bank_name).values() for b in branches}
    if branch not in open_branches:
        raise _NotADraft(f"That draft isn't open any more (it was added to the bank or discarded)")
    return f"origin/{branch}", question_bank._list_xml_files_on_ref(f"origin/{branch}", root, layout=layout)


def _read_questions(root: str, layout: str, refs: dict) -> dict:
    """{path: XML}, each from its ref: the bank's main in two git calls, a draft's one question at a time."""
    everything = question_bank.read_all_question_files(bank_root=root, layout=layout) if "origin/main" in refs.values() else {}
    return {path: everything.get(path, "") if ref == "origin/main" else
            question_bank.read_question_file_at_commit(ref, path, bank_root=root, layout=layout) for path, ref in refs.items()}


def _gitsync_categories(root: str, layout: str, refs: dict) -> dict:
    """{folder: the Moodle category its gitsync_category.xml names}, for each folder the questions sit in."""
    top = question_bank._layout_for(layout).root_folder
    named = {}
    for folder, ref in sorted({os.path.dirname(path.replace("\\", "/")): ref for path, ref in refs.items()}.items()):
        category_file = "/".join(part for part in (top, folder, "gitsync_category.xml") if part)
        try:
            text = category_text_of(question_bank._read_blob_at_rev(ref, category_file, root))
        except RuntimeError:
            text = None  # no category file there: moodle_category_for names the folder itself
        if text:
            named[folder] = text
    return named
