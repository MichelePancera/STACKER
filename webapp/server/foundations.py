"""
The four foundations of docs/webapp_plan.md section 5.1, minimal for one
user (phase 0, Michele 2026-10-07: "one local account and one workspace in
code, one permission check that says yes to members, runs as jobs with an
id, a login model with GitHub as a linked identity. Nothing more until
hosting.").

1. EVERYTHING BELONGS TO A WORKSPACE, never directly to a person: a
   sitting, a bank. On this machine there is one workspace, of one person.
2. ONE PERMISSION CHECK, may(): "may this person do this to this thing?".
   Every route asks it through webapp/server/app.py's guard(); none
   decides access on its own, and tests/test_webapp_server.py fails any
   route that skips it. Today it knows one rule: members of the thing's
   workspace may do everything. Roles (author, reviewer, editor, admin)
   are learnt here later, in this one place.
3. RUNS ARE JOBS: see webapp/server/run_host.py.
4. A PERSON'S ACCOUNT IS OURS, with GitHub as one linked identity; access
   to repos is a separate connection. On this machine the connections are
   the local `gh` login and `.env`, and there is no login screen:
   current_account() is the local account. Hosting replaces
   current_account() with real sign-in and the Directory with the
   database (phase 1-2), and no route changes.

Kept in code, not in a file or database (plan section 5.1: "Phase 0 keeps
these records in code or a file").
"""

import os
from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class LinkedIdentity:
    """A way a person proves who they are: GitHub at launch, an institution's login or e-mail later."""

    provider: str             # "github"
    subject: Optional[str]    # the person's name there (their GitHub login), None while unknown


@dataclass(frozen=True)
class Connection:
    """Access to something outside on the person's behalf: repos, model keys. Separate from identity (section 5.1 point 4)."""

    kind: str     # "repos" | "model_keys"
    source: str   # where it comes from, in words: "the local gh login", ".env"


@dataclass(frozen=True)
class Account:
    id: str
    name: str
    identities: tuple = ()
    connections: tuple = ()


@dataclass(frozen=True)
class Workspace:
    """An institution, a team or one person. Every author gets a workspace of one; the screens never mention it."""

    id: str
    name: str
    member_ids: frozenset = field(default_factory=frozenset)


@dataclass(frozen=True)
class Thing:
    """What a permission is asked about: its kind ("workspace", "sitting", "bank"), its id, and the workspace it belongs to."""

    kind: str
    id: str
    workspace_id: str


# --- The one local account and workspace (phases 0-1) -------------------------

LOCAL_ACCOUNT_ID = "local"
LOCAL_WORKSPACE_ID = "local"


def local_account() -> Account:
    """
    The built-in account on this machine. Its GitHub identity's name is
    GITHUB_LOGIN in .env when set; otherwise unknown, and nothing asks
    GitHub for it (no network call to find out who you are).
    """
    return Account(
        id=LOCAL_ACCOUNT_ID,
        name="You",
        identities=(LinkedIdentity(provider="github", subject=os.environ.get("GITHUB_LOGIN") or None),),
        connections=(Connection(kind="repos", source="the local gh login"),
                     Connection(kind="model_keys", source=".env")),
    )


def local_workspace() -> Workspace:
    return Workspace(id=LOCAL_WORKSPACE_ID, name="My workspace", member_ids=frozenset({LOCAL_ACCOUNT_ID}))


class Directory:
    """Who exists and which workspaces they are in. In code for now; a table from phase 1."""

    def __init__(self, accounts: list, workspaces: list):
        self._accounts = {account.id: account for account in accounts}
        self._workspaces = {workspace.id: workspace for workspace in workspaces}

    def account(self, account_id: str) -> Optional[Account]:
        return self._accounts.get(account_id)

    def workspace(self, workspace_id: str) -> Optional[Workspace]:
        return self._workspaces.get(workspace_id)

    def workspaces_of(self, account: Account) -> list:
        return [w for w in self._workspaces.values() if account.id in w.member_ids]


def local_directory() -> Directory:
    return Directory(accounts=[local_account()], workspaces=[local_workspace()])


# --- The one permission check --------------------------------------------------


def may(directory: Directory, account: Account, action: str, thing: Thing) -> bool:
    """
    May `account` do `action` (e.g. "sitting.command", "bank.read") to
    `thing`? The one rule today: a member of the thing's workspace may do
    everything. `action` is unused until roles exist; every caller passes
    it already, so roles need no caller to change.
    """
    workspace = directory.workspace(thing.workspace_id)
    return workspace is not None and account.id in workspace.member_ids
