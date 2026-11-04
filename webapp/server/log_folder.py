"""
Every file the agents write as a record, moved into one folder.

Out of the box the agents write their records inside this project, under
experiments/: the CSV usage logs, a copy of each finished draft, and one
transcript per sitting. That is right for a developer's clone and wrong for
two servers:

- the desktop app (webapp/server/desktop.py): installed, this project's
  folder may not be writable, and a person's records belong in their own
  folder (%APPDATA%);
- the stand-in server (webapp/server/standin.py): a throwaway server must
  never touch the real logs (memory: UI test server, separate log).

use_log_folder() is the one list of those files, so a new log added to
the agents is moved for both servers by adding it here. It changes module
settings for the whole process, as tests/conftest.py does per test: each
of these servers is the only thing running in its process.
"""

import os
import uuid
from typing import Callable

from agents import api_check_log, pipeline_runner, pipeline_usage_log, usage_log
from agents.session import Session, new_session, session_log_path


def use_log_folder(folder: str) -> Callable[[], Session]:
    """
    Point the agents' CSV logs and draft copies at `folder` (made if
    missing), and answer what makes each sitting's session, with its
    transcript in `folder`/sessions (pass it to InProcessRunHost).
    """
    os.makedirs(folder, exist_ok=True)
    usage_log.LOG_PATH = os.path.join(folder, "usage_log.csv")
    api_check_log.LOG_PATH = os.path.join(folder, "api_check_log.csv")
    pipeline_usage_log.LOG_PATH = os.path.join(folder, "pipeline_usage_log.csv")
    # Derived from LOG_PATH when the module is imported, so it moves on its own line.
    pipeline_usage_log.JOURNAL_PATH = os.path.join(folder, "pipeline_usage_journal.csv")
    pipeline_runner.DRAFTS_DIR = os.path.join(folder, "drafts")
    sessions = os.path.join(folder, "sessions")

    def new_sitting_session() -> Session:
        session_id = uuid.uuid4().hex[:8]
        return new_session(session_id=session_id, log_path=session_log_path(session_id, logs_dir=sessions))

    return new_sitting_session
