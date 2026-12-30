"""
Several new questions asked of the Guide in a chat: write_several starts a set (agents/question_set.py) and opens its
page, where each is written and changed; change_set says there what the person says here, so the chat and the page are
one thing. Until 2026-12-29 the Guide wrote them itself and waited, and a long set went to the Coordinator.

take_out() leaves one new question out of a draft that holds others.
"""

import os

WRITE_SEVERAL, CHANGE_SET = "write_several", "change_set"
MOST_TOGETHER = 30


def tools(bank: dict, user_language: dict) -> list:
    return [{
        "name": WRITE_SEVERAL,
        "description": "Make several new questions together: opens their page, where each is written at once, checked by STACK, and can "
                       "be tried, changed and added. All in ONE draft; nothing goes into the bank.",
        "input_schema": {"type": "object", "required": ["bank_name", "name", "questions"], "properties": {
            "bank_name": bank,
            "name": {"type": "string", "description": "The set's name, 2 to 6 words."},
            "category": {"type": "string", "description": "An existing category, as the bank writes it."},
            "shared": {"type": "string", "description": "What all of them follow: the level, the notation, how they are marked, "
                       "everything the user said of the set, in their words. Not how to work (a plan first, wait for a yes): the page does that."},
            "questions": {"type": "array", "items": {"type": "object", "required": ["name", "request"], "properties": {
                "name": {"type": "string", "description": "A short title a teacher would give it."},
                "request": {"type": "string", "description": "What this one asks, and how it differs from the others. Not its number on a sheet."},
                "given": {"type": "string", "description": "The exercise word for word, with its own numbers, when it comes from a sheet or a text of "
                          "theirs: its data are kept. Not its number, nor the printed answer. Leave out when they want the numbers to change."},
                "like": {"type": "string", "description": "The relative_path of a question to start from, when they want it again with "
                         "something changed (in French, with fractions): a copy, with only what `request` says changed. The original stays."}}}},
            "quiz": {"type": "object", "description": "When they asked for a quiz or an exam these complete: the page then makes it with one press, once "
                     "these are in the bank.", "required": ["name", "questions"], "properties": {
                "name": {"type": "string"},
                "questions": {"type": "array", "items": {"type": "string"}, "description": "All its questions, in order: the relative_path of one in the "
                              "bank, or the name of a new one above."},
                "marks": {"type": "array", "items": {"type": "number"}, "description": "Each one's marks, in the same order."},
                "grade": {"type": "number", "description": "The whole quiz's."}}},
            "user_language": user_language}}},
        {"name": CHANGE_SET,
         "description": "Say something about the set of questions on their screen, or the last one made: change one or all, add, leave out, "
                        "reorder. Its page does it and answers there.",
         "input_schema": {"type": "object", "required": ["bank_name", "words"], "properties": {
             "bank_name": bank, "set": {"type": "string", "description": "The set's id, as the note on their screen gives it. Leave out for the last one made."},
             "words": {"type": "string", "description": "What they said, in their words, with which question they mean."}}}}]


def _asked(tool_input: dict) -> list:
    """[(name, request, the question it starts from, the exercise as they gave it; "" for none)], each name once."""
    asked, names = [], set()
    for one in tool_input.get("questions") or []:
        name, request = (str((one or {}).get(key) or "").strip().replace("_", " ") for key in ("name", "request"))
        if not name or not request:
            raise ValueError("each question needs a name and a request.")
        while name.lower() in names:
            name += " again"
        names.add(name.lower())
        asked.append((name[0].upper() + name[1:], request, str(one.get("like") or "").strip(), str(one.get("given") or "").strip()))
    if not asked:
        raise ValueError("questions is needed: a name and a request for each.")
    if len(asked) > MOST_TOGETHER:
        raise ValueError(f"up to {MOST_TOGETHER} in one call.")
    return asked


def _quiz(tool_input: dict, asked: list, bank) -> dict:
    """The quiz these questions are for, each of its questions a path of the bank's or the name of a new one; {} for none."""
    from agents import guide_work
    quiz = tool_input.get("quiz") or {}
    questions = [str(q).strip() for q in quiz.get("questions") or [] if str(q).strip()]
    if not questions:
        return {}
    new = {name.lower(): name for name, *_ in asked}
    for at, one in enumerate(questions):
        questions[at] = new.get(one.replace("_", " ").lower(), one)
        if questions[at] == one and one not in new.values():
            guide_work._question({"relative_path": one}, bank)   # one that isn't there is said before anything is paid
    # A new question left out of the order would be written and never asked: it goes last.
    questions += [name for name in new.values() if name not in questions]
    marks = [float(m) for m in quiz.get("marks") or []][:len(questions)]
    marks += [marks[-1] if marks else 1.0] * (len(questions) - len(marks))
    return {"name": " ".join(str(quiz.get("name") or "").split()), "questions": questions, "marks": marks,
            "grade": float(quiz.get("grade") or 0) or sum(marks)}


def write_several(tool_input: dict, bank) -> str:
    from agents import guide_work, modes, question_set
    from agents.show_page_tool import execute_show_page
    asked = _asked(tool_input)
    category = guide_work._category(tool_input.get("category"), bank)
    for _, _, like, _ in asked:
        if like:
            guide_work._question({"relative_path": like}, bank)   # one that isn't there is said before anything is paid
    deep = modes.plans_first()
    shared, language = (str(tool_input.get(key) or "").strip() for key in ("shared", "user_language"))
    name = " ".join(str(tool_input.get("name") or "").split()) or asked[0][0]
    quiz = _quiz(tool_input, asked, bank)
    run = question_set.begin_with(bank, name, asked, shared, language, category, deep, quiz)
    execute_show_page({"page": "set", "bank_name": bank.name, "run": run}, "concierge")
    return (f"The set's page is open, with {len(asked)} questions. " + ("They are listed, and wait for the user's yes there (Write the questions)." if deep else
            "They are being written there, about a minute and a half each, four at a time.") + (" Once they are in the bank, that page has Make the quiz: all " + str(len(quiz["questions"])) + " questions, in your order and with "
            "their marks. Tell them so." if quiz else "") + " Say so in a line, with any choice you made; don't "
            "describe the questions. What the user says of them next: change_set.")


def change_set(tool_input: dict, bank) -> str:
    from agents import question_set
    from agents.show_page_tool import execute_show_page
    words, kept = str(tool_input.get("words") or "").strip(), question_set.listing(bank.name)
    if not kept:
        raise ValueError("there is no set of questions in this bank yet: write_several makes one.")
    asked = str(tool_input.get("set") or "").strip()
    one = next((row for row in kept if row["run"] == asked), None if asked else kept[0])
    if one is None:
        raise ValueError(f"there is no set '{asked}' in this bank. Its sets: " + ", ".join(f"{row['run']} ({row['name']})" for row in kept[:8]))
    question_set.say(one["run"], bank, words)
    execute_show_page({"page": "set", "bank_name": bank.name, "run": one["run"]}, "concierge")
    return f"Said to the set “{one['name']}”: its page shows what it does. Say only that, in a line."


def take_out(branch: str, path: str, bank) -> list:
    """One new question left out of a draft that holds others, which stay; the questions left on it. ValueError in words."""
    from agents import question_bank
    held = question_bank.questions_changed_on_branch(branch, bank_root=bank.path, layout=bank.layout)
    if path not in held:
        raise ValueError(f"'{path}' is not on that draft.")
    if len(held) < 2:
        raise ValueError("it is the only question on that draft: discard the draft.")
    if path in question_bank.list_question_files(bank_root=bank.path, layout=bank.layout):
        raise ValueError("this one is in the bank already: put it back as the bank has it instead.")
    session, _ = question_bank.resume_editing_session(branch, bank_root=bank.path, layout=bank.layout)
    root = session.worktree_path
    question_bank._run(["git", "checkout", branch], cwd=root)
    file = os.path.relpath(question_bank._safe_questions_filesystem_path(path, root, layout=session.layout), root)
    question_bank._run(["git", "rm", "-q", "--", file], cwd=root)
    question_bank._run(["git", "commit", "-m", f"Left out: {path}"], cwd=root)
    question_bank._push_branch(branch, root)
    return [one for one in held if one != path]
