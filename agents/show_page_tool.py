"""
An agent moves the person's screen to a page of the app, or back and forward,
when the person asks for it in the chat (issue #6, point 2; Michele,
2026-10-22: "any page of the app, also go back and similar").

One tool, show_page, for the agents that talk with the person: the Concierge,
the Planner and the orchestrator (since 2026-10-28). It only moves the view, never changes anything: the record
it writes ("show_page") is what the page follows (webapp/web/src/shell/
agentNavigation.ts builds the address from it, from the same routes the app
itself has), and its answer tells the agent what is now on screen.

The names an agent gives are checked here before the screen moves: the bank
is a configured one, a question is one the bank has held (on main or a
draft), a quiz is one the bank has (on main or its draft), a Settings
section or an assistant exists. A wrong name comes back as
an error the agent can correct, instead of a page saying "not found" while
the agent believes it is showing something.

Rules (issue #6, Michele 2026-10-12): the screen moves only when the person
asks; a direct command needs no confirmation.
"""

from typing import Optional

SHOW_PAGE = "show_page"

# Every page an agent can open, with what it needs. Each one has its address in
# webapp/web/src/shell/agentNavigation.ts (tests/test_show_page_tool.py checks the two agree).
# Each says where it sits in the app's top bar (Overview, Questions, In progress, Issues, Assistants,
# Settings: the UI restructure of 2026-10-30; To do split in two, the Moodle place taken away and
# Overview added on 2026-11-09), so the assistants use the person's words for the places;
# tests/test_show_page_descriptions.py checks each names its page's place.
# Agent-facing wording: DRAFT for Michele (applied 2026-10-30 on his yes, reviewed afterwards).
PAGES = {
    "overview": "a bank's Overview, opened by the bank's name in the top bar: its description (editable), its questions per "
                "category, its activity over the year, who works on it, its latest changes",
    "questions": "a bank's Questions page: its list of questions, and Download for Moodle for all or one category "
                 "(search: words to search for)",
    "question": "one question under Questions, with its preview (relative_path; version: Moodle's number, "
                "draft: its draft, else the current one)",
    "editor": "one question under Questions, in the hand editor (relative_path; version)",
    "plan": "one question's plan, under Questions (relative_path; branch_name: its draft)",
    "new_question": "+ New question, under Questions: write it by hand or with the AI author",
    "blank_question": "a blank question form under Questions, to write by hand",
    "conversation": "Questions › Writing with the AI: the page of the question being written with the AI author "
                    "in this chat",
    "requests": "a bank's Issues page (closed: true for the closed ones)",
    "request": "one issue, under Issues (number)",
    "batch": "an issue run as a batch, under Issues: its questions, their stages, its plans to approve "
             "(number: the issue's)",
    "drafts": "a bank's In progress page: what waits for the person, and drafts not in the bank yet",
    "analysis": "one analysis of a bank's questions, under Questions: what is wrong, what is missing, what to fix (run; left out, the newest)",
    "materials": "a bank's materials, under Questions: the person's notes and files",
    "document": "the questions found in one of the person's documents, under Questions, to choose from and make (run; left out, the newest)",
    "set": "a set of questions being made together, under Questions: each one, and the box to change them (run; left out, the newest)",
    "quizzes": "a bank's quizzes, under Questions",
    "quiz": "one quiz, under Questions › Quizzes: its questions, settings and downloads for Moodle (quiz: its name or file name)",
    "quiz_editor": "the quiz editor, under Questions › Quizzes (quiz: its name or file name; leave out for a new quiz)",
    "rules": "Assistants › Rules: the rules the assistants follow (layer: mine or bank)",
    "agents": "Assistants › Instructions: what each assistant is told (agent; part: e.g. planner/3_talk.md)",
    "pipeline": "the Assistants page: the assistants as boxes and arrows, each one on or off, its model and effort: "
                "the one place to change them",
    "documentation": "Assistants › Reference pages: the assistants' reference pages "
                     "(doc_page: e.g. stack-docs/cheat-sheets/CAS/Numbers.md)",
    "settings": "Settings (section)",
    "design": "the design system page",
    "back": "the page before, as the back link at the top of the page",
    "forward": "the page after, as the browser's forward",
}
CHANGE_DISPLAY = "change_display"
THEMES = ("system", "light", "dark")
TEXT_SIZES = {"normal": "100", "large": "112.5", "larger": "125"}  # webapp/web/src/settings/theme.ts's


def change_display_tool() -> dict:
    return {
        "name": CHANGE_DISPLAY,
        "description": "Change how the app looks on the person's screen, when they ask: bigger text, dark or light. At once, "
                       "for them only.",
        "input_schema": {"type": "object", "properties": {
            "text_size": {"type": "string", "enum": list(TEXT_SIZES)},
            "theme": {"type": "string", "enum": list(THEMES), "description": "system: as their computer is set."}}},
    }


def execute_change_display(tool_input: dict, agent_name: str) -> str:
    """The record the page follows (shell/agentNavigation.ts). The look is the browser's own to keep."""
    from agents.progress_log import emit
    size, theme = tool_input.get("text_size"), tool_input.get("theme")
    if (size and size not in TEXT_SIZES) or (theme and theme not in THEMES) or not (size or theme):
        return f"Error: give text_size ({', '.join(TEXT_SIZES)}) or theme ({', '.join(THEMES)})."
    said = "; ".join([f"text size: {size}"] * bool(size) + [f"theme: {theme}"] * bool(theme))
    emit(agent_name, "display_changed", said[0].upper() + said[1:], console=False,
         text_size=TEXT_SIZES.get(size, ""), theme=theme or "")
    return f"Done, on their screen now ({said}). They can change it again in Settings > Display. Say so in a few words."


QUESTION_PAGES = ("question", "editor", "plan")
# webapp/web/src/pages/SettingsPage.tsx's SECTIONS (the test checks they agree).
SETTINGS_SECTIONS = ("keys", "assistants", "defaults", "banks", "stack", "github", "reports", "moodle", "display",
                     "language", "internet", "computer")
RULE_LAYERS = ("mine", "bank")


def show_page_tool(bank_property: Optional[dict] = None) -> dict:
    """The tool definition; the Concierge passes its bank enum, the Planner a plain name."""
    from agents import definitions
    pages = "; ".join(f"{name}: {what}" for name, what in PAGES.items())
    return {
        "name": SHOW_PAGE,
        "description": "Move the person's screen to a page of the app, or back or forward. Only when they ask to "
                       f"see or go somewhere. It changes nothing. Pages: {pages}.",
        "input_schema": {
            "type": "object",
            "properties": {
                "page": {"type": "string", "enum": list(PAGES)},
                "bank_name": bank_property or {"type": "string",
                                               "description": "The bank; leave out for the one on screen."},
                "relative_path": {"type": "string", "description": "The question's path, as the bank lists it."},
                "quiz": {"type": "string", "description": "The quiz's name or file name, as list_quizzes gives it."},
                "version": {"type": "integer"},
                "draft": {"type": "boolean", "description": "question, editor: its draft, not the bank's version."},
                "branch_name": {"type": "string"},
                "number": {"type": "integer", "description": "The issue's number."},
                "search": {"type": "string"},
                "run": {"type": "string", "description": "analysis, document, set: its name."},
                "closed": {"type": "boolean"},
                "layer": {"type": "string", "enum": list(RULE_LAYERS)},
                "agent": {"type": "string", "enum": definitions.agent_names()},
                "part": {"type": "string"},
                "doc_page": {"type": "string"},
                "section": {"type": "string", "enum": list(SETTINGS_SECTIONS)},
            },
            "required": ["page"],
        },
    }


# What the answer (and the chat's "Showing …" line) calls a place or one of its tabs, in the top
# bar's words (the UI restructure, 2026-10-30). DRAFT for Michele, as PAGES above.
_PLACE_WORDS = {
    "overview": "the Overview page", "questions": "the Questions page", "drafts": "the In progress page", "requests": "the Issues page",
    "quizzes": "the Quizzes page", "rules": "Assistants › Rules", "documentation": "Assistants › Reference pages",
    "pipeline": "the Assistants page",
}


def _described(page: str, target: dict) -> str:
    """The page in words, for the agent's answer and the chat's line."""
    bank = f" of the bank '{target['bank_name']}'" if target.get("bank_name") else ""
    if page in QUESTION_PAGES:
        what = {"question": "the question", "editor": "the hand editor on", "plan": "the plan of"}[page]
        name = target["relative_path"].rsplit("/", 1)[-1].removesuffix(".xml").replace("_", " ")
        return f"{'the draft of ' if target.get('draft') else ''}{what} “{name}”" + bank
    if page == "quiz":
        return f"the quiz '{target['quiz']}'" + bank
    if page == "quiz_editor":
        return (f"the quiz editor on '{target['quiz']}'" if target.get("quiz") else "the quiz editor, for a new quiz") + bank
    if page == "request":
        return f"issue #{target['number']}" + bank
    if page == "analysis":
        return "the analysis" + bank
    if page == "document":
        return "the questions found in the document" + bank
    if page == "set":
        return "the set of questions" + bank
    if page == "batch":
        return f"the batch of issue #{target['number']}" + bank
    if page == "settings":
        return f"Settings > {target.get('section') or 'keys'}"
    if page == "agents":  # Pipeline › Instructions since the UI restructure (2026-10-30)
        return ("Assistants › Instructions" + (f", {target['agent']}" if target.get("agent") else "")
                + (f" ({target['part']})" if target.get("part") else ""))
    if page in _PLACE_WORDS:  # the top bar's words for the places and their tabs (2026-10-30)
        return _PLACE_WORDS[page] + bank
    if page in ("back", "forward"):
        return f"the page {'before' if page == 'back' else 'after'}"
    return f"the {page.replace('_', ' ')} page" + bank


def execute_show_page(tool_input: dict, agent_name: str) -> str:
    """Check the target, write the record the page follows, and tell the agent what is now on screen."""
    from agents import definitions
    from agents.progress_log import emit
    from agents.question_bank import question_path_known
    from agents.question_banks import resolve_bank

    page = tool_input.get("page")
    if page not in PAGES:
        return f"Error: `page` is one of: {', '.join(PAGES)}."
    target = {"page": page}
    bank = None
    if tool_input.get("bank_name"):
        try:
            bank = resolve_bank(str(tool_input["bank_name"]))
        except ValueError as e:
            return f"Error: {e}"
        target["bank_name"] = bank.name

    if page in ("analysis", "document", "set"):
        from agents import analysis_run, document_run, question_set
        kept = [r["run"] for r in {"analysis": analysis_run, "document": document_run, "set": question_set}[page].listing(bank.name)] if bank else []
        run = str(tool_input.get("run") or "") or (kept[0] if kept else "")
        if run not in kept:
            return f"Error: {page} needs `bank_name`, and `run`: one that was made (none yet: there is nothing to show)."
        target["run"] = run

    if page in QUESTION_PAGES:
        path = str(tool_input.get("relative_path") or "").strip()
        if not path or bank is None:
            return f"Error: {page} needs `bank_name` and the question's `relative_path`."
        try:
            known = question_path_known(path, bank_root=bank.path, layout=bank.layout)
        except (ValueError, RuntimeError) as e:
            return f"Error: {e}"
        if not known:
            return f"Error: the bank '{bank.name}' has no question at '{path}', in the bank or a draft. Check its list."
        target["relative_path"] = path
        if page == "plan" and tool_input.get("branch_name"):
            target["branch_name"] = str(tool_input["branch_name"])
        if page in ("question", "editor") and isinstance(tool_input.get("version"), int) and tool_input["version"] > 0:
            target["version"] = tool_input["version"]
        elif page in ("question", "editor") and tool_input.get("draft") is True:
            target["draft"] = True
    elif page in ("quiz", "quiz_editor"):
        given = str(tool_input.get("quiz") or "").strip()
        if page == "quiz" and not given:
            return "Error: quiz needs the quiz's name or file name in `quiz`."
        if given:
            if bank is None:
                return f"Error: {page} needs `bank_name` with `quiz`."
            from agents.quiz import list_quizzes, resolve_quiz_stem
            try:
                stem = resolve_quiz_stem(given, bank_root=bank.path, layout=bank.layout)
                known = {q.stem: q.name for q in list_quizzes(bank_root=bank.path, layout=bank.layout, fetch=False)}
            except (ValueError, RuntimeError) as e:
                return f"Error: {e}"
            if stem not in known:
                return f"Error: the bank '{bank.name}' has no quiz '{given}', on main or a draft. Check list_quizzes."
            # The page's address takes the file name; the agent's answer says the name.
            target["quiz_stem"] = stem
            target["quiz"] = known[stem]
    elif page in ("request", "batch"):
        number = tool_input.get("number")
        if not isinstance(number, int) or number < 1:
            return f"Error: {page} needs the issue's `number`."
        target["number"] = number
    elif page == "settings":
        section = tool_input.get("section") or "keys"
        if section not in SETTINGS_SECTIONS:
            return f"Error: `section` is one of: {', '.join(SETTINGS_SECTIONS)}."
        target["section"] = section
    elif page == "agents":
        agent = tool_input.get("agent")
        if agent:
            if agent not in definitions.agent_names():
                return f"Error: `agent` is one of: {', '.join(definitions.agent_names())}."
            target["agent"] = agent
            part = str(tool_input.get("part") or "").strip()
            if part:
                if not part.startswith(agent + "/"):
                    return f"Error: a part of {agent} starts with '{agent}/', as in Assistants › Instructions."
                target["part"] = part
    elif page == "documentation" and tool_input.get("doc_page"):
        target["doc_page"] = str(tool_input["doc_page"]).strip()
    elif page == "questions" and tool_input.get("search"):
        target["search"] = str(tool_input["search"]).strip()
    elif page == "requests" and tool_input.get("closed") is True:
        target["closed"] = True
    elif page == "rules" and tool_input.get("layer") in RULE_LAYERS:
        target["layer"] = tool_input["layer"]

    words = _described(page, target)
    emit(agent_name, "show_page", f"Showing {words}", console=False, target=target)
    return (f"The person's screen now shows {words}. Don't describe the page to them: they see it. "
            f"Say nothing about it, or a few words if they asked a question about it.")
