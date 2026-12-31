"""
Check a built server folder the way the desktop shell will use it
(docs/desktop_plan.md, step 4; again in step 7 on a clean Windows):

    python packaging/check_build.py [--app packaging/build/dist/stack-authoring-server] [--with-stack]

1. Starts stack-authoring-server.exe with a new, empty folder for the person,
   reads its ready line, opens the app, and asks for the page, a script,
   MathJax and /api/me, then makes the server itself start git (look inside
   a folder) and gh (who is signed in); --with-stack also previews the tests' sample question
   through the STACK server (IDEMS's by default: a network call, no AI), and
   goes a lecturer's first road (check_road).
2. Runs the app's own git and gh (--version).
3. Makes a throwaway git repository, installs the hook the app installs, and
   commits with ONLY the app's git on PATH, as on a computer without Git for
   Windows: a compact question must be refused, an import-safe one accepted.
4. Closes the server's standard input, as a quitting shell does: it must stop
   within seconds, and its log must not hold the launch key.

Prints one line per check and exits non-zero at the first failure. Touches
no real bank, no AI provider and nothing outside a temporary folder.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from agents import bank_hooks  # noqa: E402
from agents.moodle_import_defaults import make_import_safe  # noqa: E402

READY_PREFIX = "STACK_DESKTOP_READY "


def ok(text):
    print(f"  ok  {text}", flush=True)


def fail(text):
    print(f"FAIL  {text}", flush=True)
    raise SystemExit(1)


def check_banks(window, base):
    """
    A person's first start: with an empty folder and no sign-in, the app copies the open bank and every
    community bank by itself (2026-12-01).
    """
    started = time.monotonic()
    while True:
        view = window.get(base + "/api/settings", timeout=60).json()
        open_bank, community = view["open_bank"], view["community_banks"]["banks"]
        waiting = [b["name"] for b in community if not b["found"]] + ([] if not open_bank["problem"] else ["open bank"])
        if community and not waiting:
            break
        if time.monotonic() - started > 600:
            fail(f"banks not copied after 10 minutes: {waiting}: {open_bank['problem']} "
                 f"{[b['problem'] for b in community if b['problem']]}")
        time.sleep(2)   # not 5: the server closes an idle connection then, and the next ask can meet it closing
    addresses = [open_bank["url"]] + [b["url"] for b in community]
    elsewhere = [a for a in addresses if "github.com/IDEMSInternational/" not in a]
    if elsewhere:
        fail(f"banks read from somewhere else: {elsewhere}")
    ok(f"the open bank and {len(community)} community banks copied from GitHub in {time.monotonic() - started:.0f} s")


def check_road(window, base):
    """
    What a lecturer does on the first day, with no AI and no GitHub (2026-12-31): a bank on this computer, a question written
    in the short form, saved as a draft, checked by STACK, added, and downloaded for Moodle. With a file of STACK at hand
    (LOCAL_STACK_FILE), STACK is put on this computer first, by the app, and the road goes through that one.
    """
    def ask(what, path, body=None, wanted=(200, 201), wait=180):
        answer = window.post(base + path, json=body if body is not None else {}, headers={"Origin": base}, timeout=wait)
        if answer.status_code not in wanted:
            fail(f"{what}: {answer.status_code} {answer.text[:500]}")
        return answer

    from agents import local_stack
    here = bool(os.environ.get(local_stack.FILE_ENV))
    if here:
        started = time.monotonic()
        job = ask("STACK on this computer", "/api/settings/stack/here", wanted=(200, 201, 202)).json()["job"]
        while (state := window.get(f"{base}/api/settings/jobs/{job}", timeout=30).json()).get("state") == "running":
            if time.monotonic() - started > 600:
                fail(f"STACK on this computer: still going after 10 minutes: {state}")
            time.sleep(1)
        if state.get("state") != "done" or not local_stack.answers():
            fail(f"STACK on this computer: {state}")
        ok(f"the app put STACK on this computer in {time.monotonic() - started:.0f} s, and it answers")
    bank = "First day"
    ask("a bank on this computer", "/api/settings/banks/here", {"name": bank})
    made = ask("the short form", "/api/forms/short", {"text": "Work out {a} + {b}", "boxes": [
        {"kind": "expression", "answer": "{a}+{b}"}]}).json()
    sitting = ask("a page to edit on", "/api/sittings").json()["id"]
    blank = ask("a blank question", f"/api/sittings/{sitting}/blank", {"bank_name": bank, "category": "", "name": "Add two numbers"}).json()
    sections = [*made["sections"], {"label": "DEPLOYED", "body": " ".join(made["seeds"])}]
    saved = ask("Save draft", f"/api/sittings/{sitting}/edits/save", {"seq": blank["seq"], "sections": sections}).json()
    if not saved.get("saved"):
        fail(f"Save draft: {saved}")
    ok("a question written in the short form is a draft, in a bank on this computer")
    started = time.monotonic()
    added = ask("Add to bank", f"/api/sittings/{sitting}/edits/add", {"seq": saved["seq"], "sections": sections}).json()
    ok(f"STACK checked it and it is in the bank, in {time.monotonic() - started:.1f} s ({', '.join(sorted(added))})")
    file = ask("Download for Moodle", f"/api/banks/{bank}/moodle-export", {"category": ""})
    if file.headers.get("x-question-count") != "1" or "Work out" not in file.text or "<deployedseed>" not in file.text:
        fail(f"Download for Moodle: {file.headers.get('x-question-count')} question(s), {file.text[:300]}")
    if make_import_safe(file.text) != file.text:
        fail("Download for Moodle: the file is not import-safe")
    ok("Download for Moodle: a file with the question, import-safe")
    if here:
        gone = window.delete(base + "/api/settings/stack/here", headers={"Origin": base}, timeout=120)
        if gone.status_code != 200 or local_stack.answers():
            fail(f"STACK taken away again: {gone.status_code} {gone.text[:200]}")
        ok("and STACK is taken away again when asked")


def check_server(exe, data, with_stack, with_banks=False):
    # gh with a folder of its own, empty: a person who has never signed in, whatever this computer's gh knows.
    signed_out = {**os.environ, "GH_CONFIG_DIR": os.path.join(os.path.dirname(data), "gh-config")}
    signed_out.pop("GH_TOKEN", None)
    signed_out.pop("GITHUB_TOKEN", None)
    process = subprocess.Popen([exe, "--data-dir", data, "--watch-stdin"], stdin=subprocess.PIPE, env=signed_out,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
    started = time.monotonic()
    lines = []
    reader = threading.Thread(target=lambda: lines.append(process.stdout.readline()), daemon=True)
    reader.start()
    reader.join(timeout=90)
    if not lines or not lines[0].startswith(READY_PREFIX):
        # The whole of what it printed, so a crash at start shows its cause, not only "Traceback ..." (2026-12-04:
        # the Linux build's server stopped at start on GitHub's machine and the log said no more).
        # Read what it wrote before stopping it: killed first, a server that had just crashed left nothing to read.
        try:
            rest = process.communicate(timeout=10)[0] or ""
        except subprocess.TimeoutExpired:   # still running, just not ready: stop it, then read the rest
            process.kill()
            rest = process.communicate()[0] or ""
        except Exception:  # noqa: BLE001 - nothing more to read
            process.kill()
            rest = ""
        fail("no ready line within 90 s:\n" + "".join(lines) + rest[-4000:])
    ok(f"ready after {time.monotonic() - started:.1f} s")
    details = json.loads(lines[0][len(READY_PREFIX):])
    base = f"http://127.0.0.1:{details['port']}"
    key = details["open"].split("key=", 1)[1]
    window = requests.Session()
    try:
        page = window.get(details["open"], timeout=20)
        if page.status_code != 200 or "STACKER" not in page.text:
            fail(f"the page: {page.status_code}")
        ok("the page opens with the key")
        script = page.text.split('src="', 1)[1].split('"', 1)[0]
        kind = window.get(base + script, timeout=20).headers.get("content-type", "")
        if not kind.startswith("text/javascript"):
            fail(f"the page's script is served as {kind}")
        ok("its script is JavaScript")
        if window.get(base + "/mathjax/MathJax.js", timeout=20).status_code != 200:
            fail("MathJax")
        ok("MathJax")
        if window.get(base + "/api/me", timeout=20).status_code != 200 or requests.get(base + "/api/me", timeout=20).status_code != 401:
            fail("/api/me with and without the key")
        ok("/api/me answers the app, refuses others")
        # The server itself starts git and gh, as the first run does (2026-10-12: the
        # packaged server couldn't, "[WinError 6] The handle is invalid", see
        # webapp/server/desktop.py replace_standard_stream).
        looked = window.post(base + "/api/settings/banks/inspect", json={"path": data}, headers={"Origin": base}, timeout=60)
        if looked.status_code != 200 or looked.json().get("state") != "notbank":
            fail(f"the server starting git (look inside a folder): {looked.status_code} {looked.text[:200]}")
        ok("the server starts git")
        github = window.get(base + "/api/settings/github", timeout=60)
        problem = (github.json().get("problem") or "") if github.status_code == 200 else github.text
        if github.status_code != 200 or "couldn't start gh" in problem or "WinError" in problem:
            fail(f"the server starting gh (who is signed in): {github.status_code} {problem[:200]}")
        ok(f"the server starts gh ({github.json().get('login') or problem or 'not signed in'})")
        # Setup's "Sign in with GitHub" (2026-12-01, Michele: "make sure the github login button works"): gh asks
        # GitHub for a one-time code, which the page shows with the address to type it at.
        signing = window.post(base + "/api/settings/github/login", headers={"Origin": base}, timeout=60)
        shown = signing.json() if signing.status_code == 200 else {}
        if not (shown.get("state") == "waiting" and re.fullmatch(r"[A-Z0-9]{4}-[A-Z0-9]{4}", shown.get("code") or "")
                and (shown.get("url") or "").startswith("https://github.com/login/device")):
            fail(f"Sign in with GitHub: {signing.status_code} {signing.text[:300]}")
        ok(f"Sign in with GitHub gives a one-time code ({shown['code'][:2]}..) and {shown['url']}")
        if with_banks:
            check_banks(window, base)
        if with_stack:
            from tests.test_session_draft import QUESTION_XML as xml

            headers = {"Origin": base}
            prepared = window.post(base + "/api/preview/prepare", json={"xml": xml}, headers=headers, timeout=60)
            if prepared.status_code != 200:
                fail(f"preview prepare: {prepared.status_code} {prepared.text[:200]}")
            rendered = window.post(base + "/api/preview/render", json={"preview_id": prepared.json()["preview_id"]},
                                   headers=headers, timeout=120)
            if rendered.status_code != 200 or not rendered.json().get("questionrender"):
                fail(f"preview render: {rendered.status_code} {rendered.text[:200]}")
            ok("a question previewed through STACK")
            check_road(window, base)
        stopped = time.monotonic()
        process.stdin.close()
        process.wait(timeout=30)
        ok(f"stopped {time.monotonic() - stopped:.1f} s after its input closed")
    finally:
        if process.poll() is None:
            process.kill()
    with open(os.path.join(data, "logs", "server.log"), encoding="utf-8") as f:
        if key in f.read():
            fail("the launch key is in server.log")
    ok("the key is not in server.log")


WINDOWS = sys.platform == "win32"
SERVER_PROGRAM = "stack-authoring-server" + (".exe" if WINDOWS else "")


def check_tools(app):
    # A Mac with an Apple chip has one for when the computer has none; Linux uses the system's.
    carried = os.path.join(app, "tools", "git", *(("cmd", "git.exe") if WINDOWS else ("bin", "git")))
    git = carried if WINDOWS or os.path.isfile(carried) else shutil.which("git")
    if git == carried and not WINDOWS:   # this Mac has a git of its own: the app's is tried all the same, as on a Mac without
        from webapp.server.desktop import where_its_parts_are
        os.environ.update(where_its_parts_are(os.path.dirname(git)))
        out = subprocess.run([git, "ls-remote", "https://github.com/desktop/dugite-native", "HEAD"], capture_output=True, text=True,
                             env={**os.environ, "PATH": f"{os.path.dirname(git)}:/usr/bin:/bin"})
        if out.returncode != 0:
            fail(f"the app's git over the internet: {out.stderr[:300]}")
        ok("the app's git reads a repository over the internet")
    gh = os.path.join(app, "tools", "gh", "bin", "gh.exe" if WINDOWS else "gh")
    for tool in (git, gh):
        out = subprocess.run([tool, "--version"], capture_output=True, text=True)
        if out.returncode != 0:
            fail(f"{tool} --version")
        ok(out.stdout.splitlines()[0])
    return git


def check_hook(exe, git, work):
    """The hook the app installs, run by the app's own git alone."""
    system = [os.environ.get("SystemRoot", r"C:\Windows") + r"\system32"] if WINDOWS else ["/bin", "/usr/bin"]
    env = {**os.environ, "PATH": os.pathsep.join([os.path.dirname(git), *system]),
           "GIT_AUTHOR_NAME": "check", "GIT_AUTHOR_EMAIL": "check@example.invalid",
           "GIT_COMMITTER_NAME": "check", "GIT_COMMITTER_EMAIL": "check@example.invalid"}
    repo = os.path.join(work, "bank")
    subprocess.run([git, "init", "-q", repo], check=True, env=env)
    sys.frozen, real = True, sys.executable   # write exactly the hook the app writes
    sys.executable = exe
    try:
        hook = bank_hooks.hook_text()
    finally:
        del sys.frozen
        sys.executable = real
    with open(os.path.join(repo, ".git", "hooks", "pre-commit"), "w", encoding="utf-8", newline="\n") as f:
        f.write(hook)
    os.chmod(os.path.join(repo, ".git", "hooks", "pre-commit"), 0o755)   # as install_hook does: a Mac's git needs it
    from tests.test_moodle_import_defaults import COMPACT

    question = os.path.join(repo, "questions", "q", "q.xml")
    os.makedirs(os.path.dirname(question))
    for content, should_pass in ((COMPACT, False), (make_import_safe(COMPACT), True)):
        with open(question, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        subprocess.run([git, "add", "."], cwd=repo, check=True, env=env)
        out = subprocess.run([git, "commit", "-q", "-m", "check"], cwd=repo, capture_output=True, text=True, env=env)
        if (out.returncode == 0) != should_pass:
            fail(f"hook: a {'n import-safe' if should_pass else ' compact'} question: {out.stdout}{out.stderr}")
    ok("the app's hook, with only the app's git: refuses a compact question, accepts an import-safe one")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--app", default=os.path.join(HERE, "build", "dist", "stack-authoring-server"))
    parser.add_argument("--with-stack", action="store_true", help="also preview a question through the STACK server")
    parser.add_argument("--with-banks", action="store_true",
                        help="also wait for the open bank and the community banks to be copied from GitHub")
    args = parser.parse_args()
    # Absolute: the hook check runs git in a temporary folder, where a relative path finds nothing (2026-12-04,
    # the Linux job passes one).
    exe = os.path.join(os.path.abspath(args.app), SERVER_PROGRAM)
    if not os.path.isfile(exe):
        fail(f"no {exe}: build it first (packaging/build_server.py)")
    with tempfile.TemporaryDirectory(prefix="stack-app-check-", ignore_cleanup_errors=True) as work:
        check_server(exe, os.path.join(work, "person"), args.with_stack, args.with_banks)
        git = check_tools(args.app)
        check_hook(exe, git, work)
        if not WINDOWS:   # on a developer's Windows it would write to their own Credential Manager
            kept = subprocess.run([exe, "check-key-store"], capture_output=True, text=True, timeout=120)
            if kept.returncode != 0:
                fail(f"the key store: {kept.stdout}{kept.stderr}")
            ok(kept.stdout.strip())
    print("All checks passed.")


if __name__ == "__main__":
    main()
