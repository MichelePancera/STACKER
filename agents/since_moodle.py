"""
What is different between the questions being downloaded for Moodle and what came in from a Moodle file.

WHY. A lecturer with 200 questions of their own brings them in, changes a sentence, downloads them, and has to believe that
nothing else moved (evals T28, three testers in a row, 2026-12-29 and 30). "What you didn't change goes back as it came" is
a promise; this is the look that makes it a fact, taken on the very file they were given.

HOW. agents/bring_in.py adds a file's questions in one commit, with a subject of its own. The bank's history is read once,
newest first, following each question back through its moves to that commit; then the question as it came in is compared
with the question in the download (agents/version_changes.py: every element of it, not only what the form shows).
A value the file left out and the same value written out are the same question: the bank writes them all (CLAUDE.md, "import-safe").
"""

from concurrent.futures import ThreadPoolExecutor

from agents import question_bank
from agents.version_changes import changes

SUBJECT_START, SUBJECT_END = "Bring in ", " from a Moodle file"   # agents/bring_in.py's commit


def came_in(root: str, layout: str = "native") -> dict:
    """{question path on main now: (the commit that brought it in, its path then)}, for those that came from a Moodle file."""
    folder = question_bank._layout_for(layout).root_folder + "/"
    log = question_bank._run(["git", "-c", "core.quotepath=off", "log", "--first-parent", "-m", "--name-status", "-M100%",
                              "--format=%x1e%H%x1f%s", "origin/main", "--", folder], cwd=root)
    now, found, settled = {}, {}, set()   # `now`: a path as it was at that time -> the path today
    for commit in filter(str.strip, log.split("\x1e")):   # _run strips the first mark: to Python it is white space
        head, _, body = commit.partition("\n")
        sha, _, subject = head.partition("\x1f")
        brought = subject.startswith(SUBJECT_START) and subject.rstrip().endswith(SUBJECT_END)
        for line in body.splitlines():
            how, *paths = line.split("\t")
            paths = [p[len(folder):] if p.startswith(folder) else p for p in paths]
            if how.startswith("R") and len(paths) == 2:
                now[paths[0]] = now.pop(paths[1], paths[1])
            elif how == "M" and paths and brought:   # corrected in Moodle and brought in again
                today = now.get(paths[0], paths[0])
                if today not in settled:
                    found[today] = (sha, paths[0])
                    settled.add(today)
            elif how == "A" and paths:
                today = now.pop(paths[0], paths[0])
                if brought and today not in settled:
                    found[today] = (sha, paths[0])
                settled.add(today)   # whatever had this path before it is another question
    return found


def compared(root: str, layout: str, questions: dict) -> dict:
    """
    `questions`: {path: its XML as downloaded}. {"same": [paths], "changed": [{"path", "parts", "others"}], "made_here": how many
    never came from a Moodle file}. Reads the bank only.
    """
    came = came_in(root, layout)
    ours = [path for path in questions if path in came]

    def one(path: str) -> dict:
        commit, then = came[path]
        before = question_bank.read_question_file_at_commit(commit, then, bank_root=root, layout=layout)
        return {"path": path, **changes(before, questions[path])}
    with ThreadPoolExecutor(8) as pool:
        looked = list(pool.map(one, ours))
    same = [q["path"] for q in looked if not q["parts"] and not q["others"]]
    return {"same": same, "changed": [q for q in looked if q["parts"] or q["others"]], "made_here": len(questions) - len(ours)}
