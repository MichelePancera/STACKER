"""
STACK on a person's own computer, tried whole, the same on Windows and on a Mac: put there with the app's own code
(agents/local_stack.py), asked the questions of tools/same_answers.py, used by Analyze as from Claude Code, turned off, taken away.

    LOCAL_STACK_FILE=stack.tar.gz python tools/try_local_stack.py QUESTIONS_FOLDER [answers.json.gz]

QUESTIONS_FOLDER: samplequestions/stacklibrary of STACK's repo, at the same version. Exit 1 when anything of it is wrong.
It won't touch a STACK that is already on this computer. GitHub runs it on real Macs: .github/workflows/stack-on-mac.yml.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]

import same_answers  # noqa: E402
from agents import local_stack  # noqa: E402

EXPECTED = os.path.join(ROOT, "tests", "stack_answers_expected.json.gz")
IN_THE_BANK = 8   # questions Analyze checks


def analyze(questions: str, home: str) -> str:
    """Analyze's first step and its check, as the skill runs them. What it said; raises when a question couldn't be checked."""
    bank = os.path.join(home, "bank")
    os.makedirs(bank)
    for i, path in enumerate(same_answers.choose(questions, IN_THE_BANK)):
        shutil.copy(os.path.join(questions, path), os.path.join(bank, f"question {i + 1}.xml"))
    env = {**os.environ, "STACK_API_URL": local_stack.ADDRESS, "PYTHONIOENCODING": "utf-8", "STACKER_ANALYZE_HOME": os.path.join(home, "runs")}

    def run(*words: str) -> str:
        done = subprocess.run([sys.executable, "-m", "agents.bank_analysis", *words], cwd=ROOT, env=env, capture_output=True, text=True,
                              encoding="utf-8", timeout=600, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if done.returncode:
            raise RuntimeError(f"analyze {words[0]}: {(done.stdout + done.stderr)[-1500:]}")
        return done.stdout
    name = re.search(r"Run `([^`]+)`", run("start", "--path", bank)).group(1)
    for _ in range(5):
        said = run("check", "--run", name, "--wait", "60")
        if f"{IN_THE_BANK}/{IN_THE_BANK} checked" in said:
            break
    else:
        raise RuntimeError(f"Analyze didn't check them all: {said}")
    return said + "\n" + run("status", "--run", name)


def why() -> str:
    """The first errors STACK wrote for itself: what it answers is only "An Error occured while processing the question"."""
    if not local_stack._on_a_mac():
        return ""
    try:
        with open(os.path.join(local_stack.HOME, "data", "stack", "logs", "php.log"), encoding="utf-8", errors="replace") as f:
            said = [line.rstrip()[:300] for line in f if re.match(r"(Type|Message|File|Line): ", line) or "PHP Fatal" in line or "PHP Warning" in line]
    except OSError as problem:
        return str(problem)
    return "\n".join(dict.fromkeys(said[:200]))[:3000]


def main(questions: str, out: str) -> int:
    if local_stack.installed():
        sys.exit("There is a STACK on this computer already: this would take it away. Nothing done.")
    if not local_stack.offered():
        sys.exit(f"Not a computer it can be put on, or {local_stack.FILE_ENV} isn't set.")
    with tempfile.TemporaryDirectory(prefix="stacker-try-", ignore_cleanup_errors=True) as home:
        from_ = time.monotonic()
        try:
            local_stack.install(home)
            print(f"put there and answering in {time.monotonic() - from_:.1f} s")
            local_stack.stop()
            from_ = time.monotonic()
            local_stack.start()
            print(f"started again in {time.monotonic() - from_:.1f} s")
            for again in ("the first time", "again, as with a question somebody goes on working on"):
                print(again, end=": ", flush=True)
                same_answers.ask(local_stack.ADDRESS, questions, out)
            wrong = same_answers.compare(EXPECTED, out)
            if wrong:
                print(f"What STACK itself wrote:\n{why() or 'nothing'}")
            from_ = time.monotonic()
            print(analyze(questions, home))
            print(f"Analyze: {time.monotonic() - from_:.1f} s")
            local_stack.stop()
            time.sleep(1)
            if local_stack.answers():
                print("It went on answering after it was turned off.")
                wrong = 1
        finally:
            local_stack.remove()
    if local_stack.installed():
        print("It wasn't taken away.")
        wrong = 1
    return wrong


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2] if len(sys.argv) == 3 else "answers.json.gz"))
