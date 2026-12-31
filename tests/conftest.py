"""
Shared fixtures — and, more importantly, the guardrails that make this
suite safe to run without thinking about it.

WHY THE ISOLATION FIXTURES BELOW ARE autouse:
Three things in this project are genuinely dangerous to touch from a test,
and all three are reachable by simply importing a module and calling a
function that looks pure:

1. THE REAL QUESTION BANK. Nearly every git helper resolves its target from
   QUESTION_BANK_ROOT in .env (agents/question_bank.py's
   _resolve_bank_root) — so a test that forgets to pass bank_root doesn't
   fail, it quietly operates on Michele's actual question repo, creating
   branches or commits in it.
2. THE REAL EXPERIMENT LOGS. agents/progress_log.py and the three CSV logs
   append to experiments/ at call time. This is not hypothetical: while
   building the Concierge hub and the preview panel (2026-07-16), two
   throwaway verification scripts appended synthetic records to the real
   experiments/progress_log.jsonl and both had to be manually removed
   before committing. A permanent test suite runs far more often than a
   throwaway script, so it must be impossible by construction. (The two
   halves of this are isolated_session, for the progress log, and
   no_real_logs, for the CSVs — see each for why they're separate.)
3. REAL, BILLED API CALLS. Every agent call costs money, and this project's
   standing rule is that a run never happens without an explicit go-ahead
   (see PROJECT_LOG.md). A test suite that could bill anything at all would
   violate that on every single run, so no_api_calls below makes the
   Anthropic client raise rather than trusting every future test author to
   remember to mock it.

Making these opt-out (a fixture you must remember to request) would mean
the safe path depends on remembering; autouse makes the safe path the only
path, and a test that genuinely wants the real thing has to say so loudly.

WHAT THIS SUITE DELIBERATELY DOESN'T COVER:
Nothing here calls a model or the STACK API, so it can't tell you whether
Author writes good STACK, whether Planner asks sensible questions, or
whether a question renders. Those are what live-testing is for (see
.claude/commands/live-test.md). This suite covers the deterministic
machinery underneath: parsing, formatting, path handling, git plumbing, and
orchestration control flow — the parts where a silent regression is both
most likely and least visible, and which until now were only ever
re-verified by hand.
"""

import os
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents import api_check_log, pipeline_usage_log, search_choices, usage_log
from agents.session import new_session, use_session


@pytest.fixture(autouse=True)
def no_real_question_bank(monkeypatch, tmp_path):
    """
    Point QUESTION_BANK_ROOT at an empty temp dir for every test, so a
    helper called without an explicit bank_root can't reach the real repo.

    Deliberately set to a real (empty, non-git) directory rather than
    unset: unset makes _resolve_bank_root raise a "not configured" error,
    which would mask a test that IS wrongly relying on the ambient default
    by making it look like a config problem. An empty dir lets it fail as
    what it is — git complaining there's no repo.
    """
    sandbox = tmp_path / "not-the-real-bank"
    sandbox.mkdir()
    monkeypatch.setenv("QUESTION_BANK_ROOT", str(sandbox))


@pytest.fixture(autouse=True)
def no_real_private_materials(monkeypatch, tmp_path):
    """
    Point MATERIALS_DIR (agents/materials.py: the person's private materials)
    at an empty temp dir for every test, so no test reads or writes the real
    folder (materials_private/ in the project, or the desktop app's).
    """
    monkeypatch.setenv("MATERIALS_DIR", str(tmp_path / "private-materials"))
    # The same for the kept transcriptions of images in GitHub issues (agents/issue_images.py).
    monkeypatch.setenv("ISSUE_IMAGES_DIR", str(tmp_path / "issue-images"))
    # And for the conductor's runs (agents/conductor.py): their state and the questions they write.
    monkeypatch.setenv("CONDUCTOR_DIR", str(tmp_path / "conductor"))


@pytest.fixture(autouse=True)
def no_real_open_bank(monkeypatch, tmp_path):
    """
    The open bank (agents/open_bank.py) is the developer's clone of a shared repo, and the private index
    of the plan library (agents/plan_library.py) is built from their real banks: no test reads either.
    OPEN_BANK_DIR is blank (no open bank, as on a computer that hasn't cloned it), the private index is a
    file of this test's own, and the Planner's library index kept between searches starts empty. A test
    of the open bank makes its own in tmp_path and sets OPEN_BANK_DIR to it.

    STACKER also copies and updates the open bank by itself (open_bank.refresh): no test may reach the
    network or the developer's own copy. Copying is switched off in the environment (OPEN_BANK_URL=off),
    which a server a test starts as a program of its own inherits too (test_webapp_desktop's real launch
    tried a real copy before it was); the copies are kept in this test's folder (OPEN_BANK_HOME); the
    automatic wake-up does nothing; git refuses; and a copy or update a test starts runs in place, with no
    thread to outlive it. A test of the copy sets the address back and passes its own fake runner.
    """
    from agents import open_bank, similar_questions
    monkeypatch.setenv("OPEN_BANK_DIR", "")
    monkeypatch.setenv("OPEN_BANK_HOME", str(tmp_path / "open-bank-copies"))
    # The banks of this computer only (agents/computer_banks.py): the desktop app sets their folder, undone here.
    monkeypatch.setenv("COMPUTER_BANKS_DIR", "")
    monkeypatch.setenv("OPEN_BANK_URL", open_bank.OFF)

    def _no_git(command, cwd, env, timeout):
        raise AssertionError(f"A test tried to run git for the open bank: {command}")

    monkeypatch.setattr(open_bank, "_runner", _no_git)
    monkeypatch.setattr(open_bank, "refresh_in_background", lambda: None)
    monkeypatch.setattr(open_bank, "_start", lambda work: work())
    # The community banks (agents/community_banks.py) are copied with the same code: off, and no folder of the
    # developer's own. A test of them sets COMMUNITY_BANKS or COMMUNITY_BANK_DIRS itself.
    from agents import community_banks
    monkeypatch.setenv("COMMUNITY_BANKS", community_banks.OFF)
    monkeypatch.setenv("COMMUNITY_BANK_DIRS", "")
    monkeypatch.setattr(community_banks, "refresh_in_background", lambda: None)
    # Sending a Community question to the open bank (agents/open_bank_contributions.py): never from a test by itself.
    from agents import open_bank_contributions
    monkeypatch.setattr(open_bank_contributions, "send_in_background", lambda bank_name, relative_path: None)
    monkeypatch.setattr(open_bank, "_busy", {})
    monkeypatch.setattr(open_bank, "_not_before", {})
    monkeypatch.setenv("PRIVATE_PLAN_INDEX", str(tmp_path / "private_index.json"))
    monkeypatch.setattr(similar_questions, "_index_cache", {})
    monkeypatch.setattr(similar_questions, "_start_watch", lambda work: None)   # no watcher thread
    monkeypatch.setattr(similar_questions, "_watching", [])


@pytest.fixture(autouse=True)
def no_real_reports(monkeypatch):
    """
    agents/reporting.py files issues on GitHub through gh: no test may. A test
    that wants a report passes its own stand-in for reporting._gh. Its settings
    start at their defaults, and a route's change ends with the test.
    """
    from agents import reporting

    for name in ("WEB_ACCESS", "REPORT_ISSUES", "REPORT_UPSTREAM", "REPORT_FIXES", "REPORT_REPO"):
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)

    def _forbidden(args):
        raise AssertionError(f"A test tried to run gh for a report: {args}")

    monkeypatch.setattr(reporting, "_gh", _forbidden)
    monkeypatch.setattr(reporting, "_shown", set())
    monkeypatch.setattr(reporting, "_made", {})


@pytest.fixture(autouse=True)
def no_real_personal_rules(monkeypatch, tmp_path):
    """
    Point MY_RULES_FILE (agents/rules.py: the person's own rules) at a file
    that doesn't exist yet, so no test reads a developer's my_rules.md or the
    desktop app's, and every agent prompt in a test is the agent's own.
    """
    monkeypatch.setenv("MY_RULES_FILE", str(tmp_path / "my_rules.md"))
    # The same for the person's own copies of the agents' instructions (agents/definitions.py).
    monkeypatch.setenv("MY_AGENTS_DIR", str(tmp_path / "my_agents"))
    # And of the pipelines (agents/pipelines.py); the one in use is ours unless a test picks one.
    monkeypatch.setenv("MY_PIPELINES_DIR", str(tmp_path / "my_pipelines"))
    # And of the lists the checks know (agents/check_lists.py, issue #66).
    monkeypatch.setenv("MY_CHECKS_DIR", str(tmp_path / "my_checks"))
    # A person's own code for a check runs only where MY_CODE_DIR is set (agents/my_code.py): off unless a test sets it.
    monkeypatch.delenv("MY_CODE_DIR", raising=False)
    monkeypatch.delenv("PIPELINE", raising=False)
    # And of the reference pages (agents/reference_files.py).
    monkeypatch.setenv("MY_REFERENCE_DIR", str(tmp_path / "my_reference"))


@pytest.fixture(autouse=True)
def no_real_draft_marks(monkeypatch):
    """
    The mark that an assistant is writing a draft lives in its pull request
    (agents/draft_mark.py): no test reads or writes one on GitHub unless it
    puts back draft_mark's own `_gh` (the stand-in's GitHub answers it then).
    Nothing held carries from one test to the next.
    """
    from agents import draft_mark

    def _no_github(args, root):
        raise RuntimeError("Tests don't mark drafts on GitHub.")

    monkeypatch.setattr(draft_mark, "_gh", _no_github)
    monkeypatch.setattr(draft_mark, "_held", {})
    monkeypatch.setattr(draft_mark, "_logins", {})


@pytest.fixture(autouse=True)
def no_real_batches(monkeypatch, tmp_path):
    """
    Batches (agents/batch.py, session 5) are kept in a folder of this test's
    own, never experiments/batches; no Planner host is set unless a test sets
    one (the web app's server sets its own when a test makes one); the
    batches' limits are the defaults, whatever this machine's settings say.
    """
    from agents import batch
    monkeypatch.setenv("BATCHES_DIR", str(tmp_path / "batches"))
    monkeypatch.setenv("BATCH_MAX_RUNS", "")
    monkeypatch.setattr(batch, "_host", None)
    # The Coordinator's check of the plans makes a model call (or a turn in its chat) by itself: off unless a
    # test switches it on (tests/test_batch_plan.py), as the scheduler's thread is stubbed below.
    monkeypatch.setattr(batch, "AUTOMATIC_CHECKS", False)
    monkeypatch.setattr(batch, "_check_runner", None)
    monkeypatch.setattr(batch, "_runner_context", None)


class StubBatchRunner:
    """Stands in for agents/batch.py's BatchRunner: counts the wake-ups, runs no thread."""

    def __init__(self):
        self.woken = 0

    def ensure_running(self):
        self.woken += 1

    def stop(self, timeout=5.0):
        pass


@pytest.fixture(autouse=True)
def no_batch_runner_unless_asked(request, monkeypatch):
    """
    The batch scheduler's thread (agents/batch.py's BatchRunner) is a stand-in
    in every test unless the test asks for `real_batch_runner`. A real one
    outlived its test: it read the next test's BATCHES_DIR and ticked its
    batches with that test's stand-in host, a flaky test waiting to happen,
    worse under -n (review of 2026-10-22, T2). A test steps a batch itself
    with batches.tick().
    """
    if "real_batch_runner" in request.fixturenames:
        return
    from agents import batch
    monkeypatch.setattr(batch, "_runner", StubBatchRunner())


@pytest.fixture
def real_batch_runner(monkeypatch, isolated_session):
    """
    The real scheduler's thread, for a test of the whole road; stopped and
    joined when the test ends. Its thread works in the test's own session:
    a new thread starts in the process-default one, whose progress log is
    the real experiments/ file (see isolated_session).
    """
    from agents import batch

    class RunnerInTheTestsSession(batch.BatchRunner):
        def _loop(self):
            with use_session(isolated_session):
                super()._loop()

    runner = RunnerInTheTestsSession(interval=0.2)
    monkeypatch.setattr(batch, "_runner", runner)
    yield runner
    runner.stop()


@pytest.fixture(autouse=True)
def no_real_question_banks_config(monkeypatch, tmp_path):
    """
    Point agents/question_banks.py's config lookup at an empty tmp path for
    every test, so a test that calls list_known_banks()/resolve_bank_path()
    without writing its own question_banks.json can't accidentally read the
    real one at the project root (a list of Michele's actual local bank
    paths) — same "no test may reach real, machine-specific config" rail as
    no_real_question_bank above, for the newer multi-bank list instead of
    the single QUESTION_BANK_ROOT path.

    Falls through to no_real_question_bank's own sandboxed QUESTION_BANK_ROOT
    (list_known_banks()'s documented fallback when no question_banks.json
    exists) unless a test writes its own file to this path first.
    """
    import agents.question_banks as question_banks
    monkeypatch.setattr(question_banks, "_config_path", lambda: str(tmp_path / "question_banks.json"))
    # The same for the person's Moodles (agents/moodle_sites.py): never the developer's own moodles.json.
    monkeypatch.setenv("MOODLES_FILE", str(tmp_path / "moodles.json"))
    # The newer-version check (webapp/server/update_check.py, #57): "" never asks the Releases page, so no test
    # reaches the network through the top bar or Settings; its own tests pass a fake page.
    monkeypatch.setenv("STACKER_RELEASES_URL", "")
    # Nor the makers' lists of models and prices (agents/live_prices.py), and no check of a question is remembered from another test.
    monkeypatch.setenv("STACKER_MODEL_LISTS", "off")
    monkeypatch.setenv("CHECKED_MARKS_FILE", "off")   # nor a tick in this computer's list: tests/test_checked_marks.py has its own
    monkeypatch.setenv("STACK_ANSWERS_FILE", "off")   # a test that counts what STACK is asked; its own: tests/test_stack_answers.py
    from agents import checked_already, pricing
    checked_already.forget()
    pricing.LIVE.clear()


# Every variable that holds an AI key (agents/model_registry.py's api_key_env names).
_KEY_VARIABLES = ("ANTHROPIC_API_KEY", "XAI_API_KEY", "DEEPSEEK_API_KEY", "QWEN_API_KEY", "OPENROUTER_API_KEY")


@pytest.fixture(autouse=True)
def no_real_keys(monkeypatch):
    """
    No test sees this machine's real keys or .env. Every agent module calls
    load_dotenv() when it needs a value, and new_session() does at once
    (agent_settings.recommended_for_keys), so without this the developer's
    keys sat in os.environ for the whole run and the recommended setup
    depended on which keys the machine had (review, 2026-10-08).
    PYTHON_DOTENV_DISABLED turns every load_dotenv() into a no-op; a test
    of .env loading itself removes it, as test_webapp_desktop does.

    setenv before delenv on purpose: delenv alone records nothing for a
    name that isn't set, so a key a test then sets would outlive the test.
    """
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    for name in _KEY_VARIABLES:
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)


@pytest.fixture(autouse=True)
def isolated_session(tmp_path, no_real_keys):
    """
    Run every test inside its own session (agents/session.py), with its own
    progress log in tmp and its own per-agent settings.

    THIS IS THE PROGRESS-LOG RAIL. emit() appends to whatever session is
    running (that's what makes a future web service able to give each user
    their own transcript) — so the way to stop a test reaching the real
    experiments/progress_log.jsonl is to make sure a test is never the
    process-default session. Giving each test its own is that, and it is
    also stricter than the old rail it replaces: this one cannot be defeated
    by code that reads the path some other way, because there is no shared
    path left to read.

    IT IS ALSO THE SETTINGS RAIL, FOR FREE. Settings belong to a session
    now, so a fresh session per test means a test that turns Author down to
    "low" cannot leak into whatever runs next — which used to need its own
    explicit teardown fixture in tests/test_agent_settings.py.

    api_key is None deliberately: a test must not carry a real key even as
    far as constructing a client. tests/conftest.py's no_api_calls below is
    the rail that actually enforces that; this just doesn't hand it one.
    """
    logs = tmp_path / "logs"
    logs.mkdir()
    session = new_session(
        api_key=None,
        log_path=str(logs / "progress_log.jsonl"),
        session_id="test",
    )
    with use_session(session):
        yield session


@pytest.fixture(autouse=True)
def no_real_logs(monkeypatch, tmp_path):
    """
    Redirect the three append-only CSV logs this project writes into tmp, so
    tests can call the log_* helpers freely without polluting the real
    experiments/ files, which are this machine's own record of what
    happened (local, untracked since 2026-10-01).

    (The fifth log, the progress JSONL, is handled by isolated_session above
    rather than here — it is no longer a module-level path that can be
    patched, it belongs to whichever session is running.)

    Each is patched on the module that owns it, since all three read their
    path at call time rather than caching a handle.
    """
    logs = tmp_path / "logs"
    logs.mkdir(exist_ok=True)
    monkeypatch.setattr(pipeline_usage_log, "LOG_PATH", str(logs / "pipeline_usage_log.csv"))
    monkeypatch.setattr(api_check_log, "LOG_PATH", str(logs / "api_check_log.csv"))
    monkeypatch.setattr(usage_log, "LOG_PATH", str(logs / "usage_log.csv"))
    # The similar-questions choices (agents/search_choices.py, 2026-11-28), this machine's own record too.
    monkeypatch.setattr(search_choices, "LOG_PATH", str(logs / "similar_choices.jsonl"))
    # JOURNAL_PATH needs its own line: it is derived from LOG_PATH at IMPORT
    # time, so patching LOG_PATH above does not move it, and every call
    # through RoutingBackend writes to it (agents/backend_router.py).
    monkeypatch.setattr(pipeline_usage_log, "JOURNAL_PATH", str(logs / "pipeline_usage_journal.csv"))
    # The default session's progress log is put back after each test: a stand-in made in a test points it
    # into its own folder for the whole process (webapp/server/standin.py's _isolate, as a server of its
    # own must), and the test after it on that worker then saw the stand-in's path (2026-10-31).
    from agents import session as sessions
    monkeypatch.setattr(sessions, "DEFAULT_LOG_PATH", sessions.DEFAULT_LOG_PATH)


@pytest.fixture(autouse=True)
def no_students_unless_asked(monkeypatch):
    """
    The two students (agents/students.py) are on by default and run after
    every passing build. In a test they get no backend, so they don't run:
    a test of the build loop stays about the build loop, and nothing tries
    a model. A test of the students passes its own fake backends.
    """
    from agents import students
    monkeypatch.setattr(students, "build_backends", lambda: {})


@pytest.fixture(autouse=True)
def no_api_calls(monkeypatch):
    """
    Make any attempt to construct a real model client explode — Anthropic's
    (Claude) and the OpenAI SDK's (used for DeepSeek, see
    agents/openai_backend.py).

    A test that needs an agent should use a fake backend (see fake_backend
    below) — this exists so that a test which accidentally reaches for the real
    thing fails loudly and instantly, rather than quietly costing money and,
    worse, passing. Both providers are covered because either could bill.
    """
    def _forbidden(*args, **kwargs):
        raise AssertionError(
            "A test tried to construct a real model client. Tests must never make "
            "billed API calls — use a fake backend instead (see tests/conftest.py)."
        )

    import anthropic
    monkeypatch.setattr(anthropic, "Anthropic", _forbidden)

    # openai is an optional-at-import dependency (agents/openai_backend.py
    # imports it lazily, only on a real DeepSeek call), so guard it only if
    # it's installed — a machine without it simply can't make the call this
    # would block anyway.
    try:
        import openai
        monkeypatch.setattr(openai, "OpenAI", _forbidden)
    except ImportError:
        pass


def _git(args, cwd):
    """Run git in `cwd`, raising with real stderr on failure — mirrors question_bank.py's own _run."""
    result = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8",
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{result.stderr}")
    return result.stdout.strip()


def _build_bank(root):
    """
    Lay out one throwaway bank under `root`: a real clone at root/bank with a
    real bare `origin` at root/origin.git, shaped like the real thing
    (questions/ at the top, default branch `main`).

    `origin` is a real bare repo so fetch/push work locally: several helpers
    (read_question_file, session_baseline_sequence) fetch origin/main and
    would otherwise fail for a reason unrelated to what's being tested.
    """
    origin = root / "origin.git"
    origin.mkdir()
    _git(["init", "--bare", "--initial-branch=main"], cwd=origin)

    clone = root / "bank"
    clone.mkdir()
    _git(["init", "--initial-branch=main"], cwd=clone)
    _git(["remote", "add", "origin", str(origin)], cwd=clone)
    # Identity is repo-local so this never depends on (or touches) the
    # machine's real global git config.
    _git(["config", "user.email", "test@example.com"], cwd=clone)
    _git(["config", "user.name", "Test"], cwd=clone)

    (clone / "questions").mkdir()
    (clone / "questions" / ".gitkeep").write_text("")
    _git(["add", "."], cwd=clone)
    _git(["commit", "-m", "initial"], cwd=clone)
    _git(["push", "-u", "origin", "main"], cwd=clone)
    return clone


@pytest.fixture(scope="session")
def _bank_template(tmp_path_factory):
    """
    ONE pristine bank, built once for the whole session and never handed to a
    test — `bank` below copies it instead of rebuilding it.

    WHY: building it costs nine `git` subprocess spawns, ~410ms on Windows,
    and 49 tests take the `bank` fixture — about 20 seconds of a 74-second
    suite spent constructing byte-identical empty repositories. Copying the
    finished directory tree costs a few milliseconds.

    This trades no fidelity at all. Every test still gets its OWN real repo
    with its own real origin, still runs real git against it, and still
    throws it away — the only thing that changed is that the repo arrives by
    file copy rather than by re-running the same nine commands. Nothing is
    shared once `bank` returns, so tests still cannot see each other's
    commits, branches or worktrees.
    """
    return _build_bank(tmp_path_factory.mktemp("bank-template"))


@pytest.fixture
def bank(tmp_path, _bank_template):
    """
    A throwaway question bank: a real local clone with a real `origin`
    remote, laid out exactly like the real thing (questions/ at the root,
    default branch `main`).

    WHY A REAL GIT REPO RATHER THAN MOCKING subprocess:
    The whole point of testing agents/question_bank.py is that its
    behaviour lives in git's actual semantics — what `ls-tree` returns for
    a missing path, what a branch forked from main can see, whether
    metadata survives a round-trip through a commit. Mocking git would only
    assert that we call the commands we already know we call, and would
    have caught none of the real git bugs this project has actually hit
    (the Windows `git show "rev:path"` filename-length crash, the cp1252
    mangling of em-dashes through subprocess). A real repo is cheap here —
    no network, purely local, gone with tmp_path.

    Copied from the session-wide template rather than rebuilt (see
    _bank_template). The copy carries the template's own absolute path in
    .git/config's remote URL, so that is repointed at THIS test's origin —
    one subprocess instead of nine. Getting that wrong would be quiet rather
    than loud: every test would push to a single shared origin and only
    fail once two of them happened to touch the same branch name.
    """
    shutil.copytree(_bank_template.parent, tmp_path, dirs_exist_ok=True)
    clone = tmp_path / "bank"
    _git(["remote", "set-url", "origin", str(tmp_path / "origin.git")], cwd=clone)
    return str(clone)


@pytest.fixture
def standin_github(tmp_path, monkeypatch):
    """
    The browser test's stand-in GitHub (webapp/server/standin.py) answering
    every `gh` call on this test's banks (anything under tmp_path; any other
    folder is refused), with pull requests kept in memory and merges made as
    real merge commits on the bank's local origin. git itself runs for real.
    """
    from agents import question_bank
    from webapp.server.standin import StandinGitHub
    standin = StandinGitHub(str(tmp_path))
    real_run = question_bank._run
    monkeypatch.setattr(question_bank, "_run", lambda args, cwd: (
        standin.answer(list(args[1:]), cwd, real_run) if args and args[0] == "gh" else real_run(args, cwd)))
    return standin


def write_question(bank_root, relative_path, content):
    """Commit a question to the bank's main branch and push it — the state a test usually needs to start from."""
    full = os.path.join(bank_root, "questions", relative_path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    _git(["add", "."], cwd=bank_root)
    _git(["commit", "-m", f"add {relative_path}"], cwd=bank_root)
    _git(["push", "origin", "main"], cwd=bank_root)


def write_gitsync_question(bank_root, relative_path, content):
    """Same as write_question(), but under top/ — the root folder a gitsync-shaped bank uses instead of questions/."""
    full = os.path.join(bank_root, "top", relative_path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    _git(["add", "."], cwd=bank_root)
    _git(["commit", "-m", f"add {relative_path}"], cwd=bank_root)
    _git(["push", "origin", "main"], cwd=bank_root)


class FakeResponse:
    """
    Stands in for agents/backend.py's AgentResponse — same attributes the
    cost accounting and orchestration read, with no API behind it.
    """

    def __init__(self, text="", agent_label="fake"):
        self.text = text
        self.agent_label = agent_label
        # A real, priced model name rather than a literal "fake-model":
        # agents/pricing.py's estimate_cost_usd() raises on anything it
        # can't price, and real cost-logging code (agents/usage_log.py,
        # agents/pipeline_usage_log.py) calls it on every response, fake or not.
        self.model = "claude-haiku-4-5"
        self.input_tokens = 10
        self.output_tokens = 5
        self.cache_creation_input_tokens = 0
        self.cache_read_input_tokens = 0
        # Matches AgentResponse's own default (agents/backend.py) — real
        # cost-logging code (agents/usage_log.py, agents/pipeline_usage_log.py)
        # now reads this on every response, fake or not, same reasoning as
        # `model` above.
        self.cache_ttl = "5m"
        # Matches AgentResponse's own default (agents/backend.py) — real
        # timing-reporting code (agents/pipeline_runner.py,
        # agents/pipeline_usage_log.py) now reads this on every response,
        # fake or not, same reasoning as `cache_ttl` above. 0.0 rather than
        # a real number: a FakeBackend makes no real call, so there is
        # nothing to time.
        self.duration_seconds = 0.0
        self.tool_calls = []
        self.tool_calls_detail = []
        self.hit_tool_round_limit = False
        self.deviations = ""


@pytest.fixture
def fake_backend():
    """
    A backend that returns scripted replies instead of calling a model.

    Scripted rather than a single canned string because the things worth
    testing here are conversations: an agent's Nth reply is what ends a
    loop, and a fixed reply would either never end one or end it
    immediately.
    """
    class FakeBackend:
        def __init__(self, replies=None):
            self.replies = list(replies or [])
            self.calls = []

        def generate(self, **kwargs):
            self.calls.append(kwargs)
            text = self.replies.pop(0) if self.replies else ""
            return FakeResponse(text=text, agent_label=kwargs.get("agent_label", "fake"))

    return FakeBackend


def pytest_collection_modifyitems(items):
    """
    Auto-mark every test that requests the `bank` fixture as `slow`.

    `bank` does real git init/branch/worktree/commit work in a temp repo,
    which is where most of the full suite's time goes (almost all of it
    in test_question_bank.py and test_session_loop.py — see the
    2026-07-23 conversation that added this). Marking by fixture
    use rather than by file means a new test anywhere that pulls in `bank`
    gets classed as slow automatically, instead of relying on whoever adds
    it to remember to tag it by hand.

    `pytest -m "not slow"` is the quick check. Plain `pytest` still runs
    everything, which is the exception, not the routine: day to day, run
    only what a change affects with `python tools/affected_tests.py --run`
    (CLAUDE.md, "Keeping the test suite honest").
    """
    for item in items:
        if "bank" in item.fixturenames:
            item.add_marker(pytest.mark.slow)
