# Per-user git workspaces and concurrency: research and plan

Topic: where each user's copy of a question bank lives on the server, how runs and tabs share it safely, how two users share one bank, how it is cleaned up, and how one user's token and files are kept away from another's. Also the Windows-dev versus Linux-server differences.

Written 2026-10-03. Repo read at `C:/Users/ACER/stack-agents-michele`, master `460e403`. I modified nothing in the repo, ran no pipeline and made no paid model call. The only commands I ran were read-only: `git rev-list`, `git ls-tree` and `du` on the local bank clones, to measure their size.

Labels used below:
- **Fact (code)**: read in the code, with file:line.
- **Fact (doc)**: from official documentation, with the URL. Every page was accessed on 2026-10-03; the page's own version or date is given where it shows one.
- **Measured**: measured on this machine today.
- **ESTIMATE**: reasoned, not measured.
- **UNVERIFIED**: not checked in this session.

Grounding files used: `ground_single_user.md` (findings B1-B9, C9) and `ground_parity.md` (findings 4, 14, 27) in this folder.

---

## 0. Bottom line

1. **One clone per user per bank, one worktree per editing session.** This is today's shape (`agents/question_bank.py:902-1050`), moved under a per-user folder. No clone is shared between users, not even for an organisation bank. Two users' edits meet only on the remote, where a clash shows up as a PR that can't merge. It does not show up as a broken folder on our server.
2. **Treat every folder on the server as a cache, never the record.** The pipeline already pushes every passing round (`question_bank.py:1915-1916`), and can rebuild a worktree from a branch that exists only on the remote (`question_bank.py:1046-1050`). So any worktree or clone can be deleted at any time without losing committed work. Cleanup and eviction become simple, and a "lost" folder costs a re-clone and nothing else.
3. **Full clones, not shallow or partial, for v1.** The banks are tiny: 2.4-8.7 MB of git data, 28-481 commits (measured). The Version dropdown needs each question's full history (`git log -- <path>`, `question_bank.py:1239-1262`), which a shallow clone would cut off. A blobless partial clone would make every old-version preview a network fetch that needs the user's token at read time. Keep a size check, and use `--filter=blob:none` only for a repo above a threshold. Keep sparse-checkout for later.
4. **Three layers of locking** fix the races that exist today (two tabs already collide; see §3.4):
   - a **lease row in the database** per (user, bank, branch), owned by a run and kept alive by a heartbeat. It is the rule "one run per worktree", and the thing the stale-worktree sweep must respect;
   - a **per-clone lock** around the git commands that change the shared `.git` folder: fetch, worktree add/remove/prune, branch delete. That is a thread lock inside a worker process plus an OS file lock (`flock`) between processes;
   - git's own lock files and the existing retry (`question_bank.py:563-645`), kept as the last line.
5. **Tokens are passed to git per command, through a fresh environment.** Use a `GIT_ASKPASS` helper (or `GIT_CONFIG_COUNT` pairs) that reads the token from that one subprocess's environment. Never put a token in a remote URL, in `.git/config`, on the command line, or in `os.environ`. Start from an empty environment, not a copy of the server's, so the server's own git/gh login and config can never be used by a user's run.
6. **Use GitHub *user* access tokens for a user's repo work, not installation tokens.** A user access token can only reach what that user can reach, and GitHub attributes the actions to the user. An installation token covers every repo the installation was granted, so in an organisation it could reach repos the teacher personally cannot. That is a cross-user leak inside one org. D7 (a GitHub App) is unchanged by this; it is a choice of which of the App's tokens to use. **Flagged for Michele: a decision.**
7. **Isolation for v1: one service OS user, per-user folders with tight permissions, a per-call environment, git kept patched, submodules never followed.** This is enough because the agents never run user-supplied code (ground_single_user §3). Hardening step 2, before letting users connect *any* repo: run each git subprocess in a bubblewrap sandbox that can see only that user's folder. Per-user OS users or containers only if a later feature runs user code.
8. **Never trust a path from the browser.** Today a hand-edit save rebuilds the git session from the record it is given, including `bank_root` and `worktree_path` (`agents/human_edit.py:330-343`; ground_parity finding 4). In the web app that would let one user's browser point a commit at another user's folder. The server must look up the folder from (logged-in user, bank, branch) and check it sits under that user's root.
9. **Windows dev versus Linux server:** the 156-character budget is a Windows-only limit. A short, configurable workspace root (`WORKSPACE_ROOT` in `.env`) with short ids gives *more* room on Windows than today, and on Linux the limit is about 4096 bytes. Other differences that matter: case-insensitive file names on Windows, line-ending settings, `sh`/`xargs` for the pre-commit hook on a slim Linux image, `SystemRoot` in a hand-built environment on Windows, and killing git's child processes on Stop.

---

## 1. What the code does today (facts)

| # | What | Where |
|---|---|---|
| T1 | One "registered" clone per bank, path from `question_banks.json` or `QUESTION_BANK_ROOT` | `agents/question_banks.py:62-112`; `question_bank.py:93-110` (`_resolve_bank_root` falls back to `.env`) |
| T2 | **Reads never use a working tree.** Every read does `git fetch origin main` in the registered clone, then reads the file out of `origin/main` with `ls-tree` and `cat-file` | `question_bank.py:730-748` (`read_question_file`), `:647-680` (`_read_blob_at_rev`) |
| T3 | **Writes happen only in a worktree per editing session**, created off `origin/main` or off an existing branch | `question_bank.py:972-1050` (`_ensure_worktree`), `:1113` (start), `:1740` (resume) |
| T4 | Worktrees live in a sibling folder `<clone>-worktrees/`, each named `<16-char prefix>-<16-hex hash of branch>` (about 33 characters) so the path stays short | `question_bank.py:902-950` |
| T5 | Crash recovery: if git already has the branch checked out and the folder exists, **the existing worktree is reused as it is** | `question_bank.py:1035-1040` |
| T6 | Every passing round is committed **and pushed**. The PR is opened on the first push | `question_bank.py:1913-1926` |
| T7 | Branch names carry a timestamp and a uuid, so two sessions never get the same branch | `question_bank.py:1100-1112` |
| T8 | `_run()` retries five times on lock contention and network errors (`index.lock`, `cannot lock ref`, HTTP 50x, ...). It passes **no `env=` and no `timeout=`** | `question_bank.py:563-645` |
| T9 | Stale-worktree sweep: removes (`--force`) every worktree whose branch has no open PR. Called from the Concierge on every listing | `question_bank.py:1338-1385`; `concierge.py:739` (ground_single_user B6) |
| T10 | Merge, close and delete remove the session's worktree first | `question_bank.py:2058, 2084, 2113` |
| T11 | `core.longpaths=true` is set on every worktree creation; `_long_path()` adds the `\\?\` prefix for Python file calls on Windows | `question_bank.py:1012-1022`, `:170-185` |
| T12 | The import-safe pre-commit hook is installed into the clone's hooks folder, which every worktree of it uses | `question_bank.py:1024-1033`; `bank_hooks.py:142-180` |
| T13 | Admin tools (write, delete or merge straight to main) use a throwaway full clone in the system temp folder, with the identity hardcoded to "Concierge" | `question_bank.py:2160-2187` |
| T14 | The Version dropdown is `git log` on one file over main plus the open branch, so it needs history | `question_bank.py:1239-1262` |
| T15 | The 156-character figure is the room left for `questions/<folder>/<file>` inside a worktree path on this Windows machine, after the 2026-07-21 fix. The longest Linear Algebra path is 148 | `log/2026-07.md:1045`; `TODO.md:92`; `PROJECT_LOG.md:277` |

**Measured sizes** (this machine, read-only):

| Bank | Commits on main | Files on main | `.git` | Whole clone |
|---|---|---|---|---|
| test-stack-questions | 481 | 127 | 8.7 MB | 10 MB |
| linear-algebra-stack-test | 101 | 73 | 4.9 MB | 6.7 MB |
| mooc-stack-test | 28 | 40 | 2.4 MB | 3.7 MB |
| Ghana Text Books | - | - | 4.6 MB | - |
| srm-STACK-question-bank | - | - | 2.5 MB | - |

Worktree folders: `linear-algebra-stack-test-worktrees` is 2.9 MB for 5 worktrees, about 0.6 MB each. `mooc-stack-test-worktrees` is 1.8 MB.

---

## 2. What the official documentation says (the features this plan uses)

| # | Fact | Source (accessed 2026-10-03) |
|---|---|---|
| G1 | `git worktree add --lock` keeps the new worktree locked, "without a race condition". `lock` stops its admin files from being pruned, moved or deleted. Removing a locked worktree needs `--force` twice | https://git-scm.com/docs/git-worktree (page: "last updated in 2.56.0", 2026-09-28) |
| G2 | `git worktree prune` removes admin records for worktrees whose folders are missing. `git gc` runs it automatically with `--expire 3.months.ago` (`gc.worktreePruneExpire`) | same page; https://raw.githubusercontent.com/git/git/master/Documentation/config/gc.adoc |
| G3 | `remove` refuses an unclean worktree unless `--force` is given | git-worktree page |
| G4 | By default a branch can't be checked out in two worktrees at once (`add` refuses; `--force` overrides) | git-worktree page |
| G5 | `git worktree repair` reconnects worktrees if the main repo is moved | git-worktree page |
| G6 | `--depth` makes a shallow clone with "history truncated to the specified number of commits" and implies `--single-branch` | https://git-scm.com/docs/git-clone ("last updated in 2.54.0", 2026-04-20) |
| G7 | `--filter=blob:none` leaves file contents out "until needed by Git" | git-clone page |
| G8 | `--shared` and `--reference` (borrowing another clone's objects) are "a possibly dangerous operation": if the source drops objects, "the cloned repository will become corrupt" | git-clone page |
| G9 | Submodules are **not** cloned unless `--recurse-submodules` is given | git-clone page |
| G10 | Partial clone "requires that the user be online and the origin remote ... be available for on-demand fetching of missing objects". Listed limitation: lazy fetching runs a fetch once per missing object | https://git-scm.com/docs/partial-clone (2.56.0, 2026-09-28) |
| G11 | `GIT_NO_LAZY_FETCH=true` stops lazy fetching | https://git-scm.com/docs/git (2.56.0, 2026-09-28) |
| G12 | Sparse-checkout cone mode is the default. `git sparse-checkout set DIR` keeps that folder plus the top-level files | https://git-scm.com/docs/git-sparse-checkout (2.55.0) |
| G13 | `GIT_TERMINAL_PROMPT=false`: git never prompts on the terminal. `GIT_ASKPASS`: git runs that program to get a password and reads it from stdout | https://git-scm.com/docs/git |
| G14 | `GIT_CONFIG_GLOBAL` / `GIT_CONFIG_SYSTEM` replace the global and system config files ("can be set to `/dev/null`"). `GIT_CONFIG_NOSYSTEM` skips the system file | https://git-scm.com/docs/git |
| G15 | `GIT_CONFIG_COUNT` with `GIT_CONFIG_KEY_<n>`/`GIT_CONFIG_VALUE_<n>` adds config from the environment "without depending on a configuration file". `git -c` overrides these | https://git-scm.com/docs/git-config (2.56.0) |
| G16 | `--config-env` exists because "other processes might be able to read your command line (e.g. `/proc/self/cmdline`), but not your environment (e.g. `/proc/self/environ`). That behavior is the default on Linux". So **no secret goes in `-c` or argv** | https://git-scm.com/docs/git |
| G17 | `GIT_AUTHOR_NAME/EMAIL` and `GIT_COMMITTER_NAME/EMAIL` override `user.name`/`user.email` | https://git-scm.com/docs/git |
| G18 | `GIT_ALLOW_PROTOCOL`: a colon-separated list; git behaves as if every other protocol is `never` | https://git-scm.com/docs/git |
| G19 | An empty `credential.helper` "resets the helper list to empty". Without helpers git asks, in order: `GIT_ASKPASS`, `core.askPass`, `SSH_ASKPASS`, then the terminal | https://git-scm.com/docs/gitcredentials (2.51.1) |
| G20 | `http.extraHeader`: "an empty value will reset the extra headers" | https://raw.githubusercontent.com/git/git/master/Documentation/config/http.adoc |
| G21 | `safe.directory`: directories "considered safe even if they are owned by someone other than the current user". It can only be set in protected config | https://raw.githubusercontent.com/git/git/master/Documentation/config/safe.adoc |
| G22 | Hooks live in `$GIT_DIR/hooks` (or `core.hooksPath`), are **not shared by clone**, and are ignored if not executable | https://git-scm.com/docs/githooks (2.54.0, 2026-04-20) |
| G23 | `gc.auto` defaults to 6700 loose objects. `gc.autoDetach` (default true) makes `gc --auto` run in the background | gc.adoc (G2) |
| G24 | Installation access tokens "expire after 1 hour". Use as the HTTP password: `https://x-access-token:TOKEN@github.com/owner/repo.git`. Actions "are attributed to the app". They can be narrowed to listed repos (up to 500) and listed permissions. A token "cannot be granted access to repositories that the installation was not granted access to" | https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-as-a-github-app-installation ; https://docs.github.com/en/rest/apps/apps#create-an-installation-access-token-for-an-app (API version header 2026-03-10). No page date shown |
| G25 | User access tokens act "on behalf of a user". Actions are "attributed to that user", shown with the app's badge. "The app can only access resources that the user has access to" | https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-with-a-github-app-on-behalf-of-a-user |
| G26 | User access tokens expire after eight hours, refresh tokens after six months, and a refresh token is single-use. Expiry can be turned off in the App settings | https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/refreshing-user-access-tokens |
| G27 | Rate limits: an installation gets at least 5,000 requests/hour, scaling to at most 12,500 (15,000 on Enterprise Cloud). A user access token shares the user's own limit | https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api |
| G28 | `gh` reads `GH_TOKEN`/`GITHUB_TOKEN` and `GH_CONFIG_DIR`. `GH_PROMPT_DISABLED` turns off prompts | https://cli.github.com/manual/gh_help_environment |
| G29 | Forgejo OAuth2 tokens can be used for git over HTTPS. **"Scopes are not implemented for OAuth2 tokens and they can be used to execute any actions on behalf of the user."** The example shows `expires_in: 3600` | https://forgejo.org/docs/latest/user/oauth2-provider/ (Forgejo v16.0) |
| G30 | Forgejo access tokens do have scopes (`repository` read/write, ...) and can be limited to specific repositories | https://forgejo.org/docs/latest/user/token-scope/ (v16.0) |
| G31 | Python `subprocess`: `env=` replaces the inherited environment; on Windows it "must include a valid `%SystemRoot%`". `timeout` kills the child and raises `TimeoutExpired`. `start_new_session` / `process_group` (POSIX) start a new process group. `user=`/`group=` (POSIX, 3.9+) | https://docs.python.org/3/library/subprocess.html (3.14 docs) |
| G32 | `fcntl.flock` is Unix-only; `LOCK_NB` makes it non-blocking | https://docs.python.org/3/library/fcntl.html |
| G33 | `flock` locks belong to an open file description and are released when all its descriptors close, which includes the process dying. On NFS they are emulated with `fcntl` byte-range locks | https://man7.org/linux/man-pages/man2/flock.2.html (man-pages 6.19, 2026-02-08) |
| G34 | Postgres advisory locks: session-level ones are held until released or the session ends, and ignore transaction rollback | https://www.postgresql.org/docs/current/explicit-locking.html (v18) |
| G35 | Windows `MAX_PATH` is 260 including the drive and the closing NUL. The `\\?\` prefix allows about 32,767. Since Windows 10 1607, lifting the limit needs **both** the `LongPathsEnabled` registry value **and** a `longPathAware` app manifest | https://learn.microsoft.com/en-us/windows/win32/fileio/maximum-file-path-limitation (ms.date 2024-07-15, updated 2025-04-15) |
| G36 | Git for Windows: long paths are "disabled by default"; `core.longpaths true` enables them for the C-based git commands; "Scripted git commands may still fail" | https://gitforwindows.org/git-cannot-create-a-file-or-directory-with-a-long-path |
| G37 | Linux: `PATH_MAX` "need not be a defined constant"; 4096 is the usual fallback | https://man7.org/linux/man-pages/man3/realpath.3.html (man-pages 6.19) |
| G38 | CVE-2025-48384: a crafted repo with a submodule path ending in a carriage return could lead to arbitrary code execution on clone. Fixed in the July 2025 releases (blog published 2025-07-08, updated 2025-07-28). Advisory GHSA-vwqx-4fm8-6qc9 | https://github.blog/open-source/git/git-security-vulnerabilities-announced-6/ ; https://github.com/git/git/security/advisories/GHSA-vwqx-4fm8-6qc9 |
| G39 | bubblewrap: an unprivileged sandbox built on Linux user namespaces. It starts from an empty root and mounts only the folders you choose. Its security "depends entirely on how bubblewrap is invoked" | https://github.com/containers/bubblewrap |
| G40 | GitHub sends webhooks `github_app_authorization` (action `revoked`) and `installation_repositories` (action `removed`) | https://docs.github.com/en/webhooks/webhook-events-and-payloads (the fetched text garbled some action descriptions; only the event and action names are relied on here) |

The local git is `git version 2.53.0.windows.1` (measured), which is newer than the CVE-2025-48384 fixes.

---

## 3. Design

### 3.1 Folder layout

```
<WORKSPACE_ROOT>/                  # from .env; short on Windows dev, e.g. C:\sw  ; on Linux e.g. /srv/sa/ws
  u/<user12>/                      # 12-char id of the user (DB id or a hash), never a login name or e-mail
    b/<bank12>/                    # 12-char id of the (host, repo) pair, from the DB
      clone/                       # the user's own clone (today's "registered clone")
      clone-worktrees/             # today's _worktrees_container() rule: clone path + "-worktrees"
        <prefix16>-<hash16>/       # today's _worktree_dir_for(): one per editing session (branch)
      scratch/                     # replaces the system-temp admin clones (T13)
      clone.lock                   # flock target for the per-clone lock (3.4)
    tmp/                           # per-user temp, the empty HOME / GH_CONFIG_DIR for subprocesses
```

Why this shape:
- It is today's clone-plus-worktrees layout (T1, T4) with one more level for the user. `_ensure_worktree`, `_worktree_dir_for` and the worktree code are unchanged; only `bank_root` comes from the user's workspace instead of `question_banks.json`.
- Ids, not names, so a login, an e-mail or a repo name with odd characters never becomes a path. That also keeps paths short and predictable (3.8).
- Permissions: `0700` on `u/<user12>` for the service user, so other local accounts can't read it. That doesn't separate users *from each other* inside the service (3.7).
- In hosted mode, `_resolve_bank_root(None)` must **raise** instead of reading `QUESTION_BANK_ROOT` (`question_bank.py:100-110`). That fallback is the operator's bank. Keep it for terminal and tests (CLAUDE.md: `tests/conftest.py` relies on it).

### 3.2 Clone per user, per run, or shared? (options)

| | A. One clone per (user, bank); a worktree per editing session **(recommended)** | B. A fresh clone per run | C. One clone per repo shared by all users; worktrees per user |
|---|---|---|---|
| Matches today's code | Yes (T1-T5) | Partly: worktree reuse on crash is lost, and the Concierge's reads need a clone before any run | Yes, structurally |
| Credentials | One user's tokens only, ever | One user's | **Whose token fetches?** A fetch with A's token fills refs that B then reads |
| Different access in an org | Each clone holds only what its owner could fetch | Same | A user removed from the org still reads the cached clone until eviction |
| Disk | ~3-10 MB per bank per user, plus ~0.6 MB per open session (measured) | Same while running, nothing at rest | Smallest |
| Speed | Fetch only, ~1-2 s (ESTIMATE from the 1.7 s measured for a full bank listing, ground_parity B3) | Full clone every run (UNVERIFIED time, likely a few seconds for these sizes) | Fetch only |
| Concurrency | Only the user's own tabs and runs share a clone | None | Every user's runs share one `.git`: the retry in T8 becomes load-bearing |
| Cleanup | Evict whole clones when idle (3.6) | Trivial | Hard: who owns what |

**Recommendation: A.** C trades a few MB for a cross-user boundary that never needs to exist. Its object sharing would need `--shared`/`--reference`, which git itself calls dangerous (G8). B is a reasonable fallback for admin actions only, which already do it (T13).

### 3.3 Clone shape: full, shallow, partial or sparse (options)

| Shape | Effect here | Verdict |
|---|---|---|
| **Full clone** | 2.4-8.7 MB of `.git` per bank (measured). Every read is local after one fetch | **v1 default** |
| Shallow (`--depth`) | Cuts history (G6). The Version dropdown is `git log` on one file (T14), so old versions would vanish. It also implies one branch, and the code fetches session branches by name | **Don't** |
| Blobless partial (`--filter=blob:none`) | Old file contents are fetched on demand (G7, G10), one fetch per missing object, and need the network and the user's token at **read** time (preview of v1 of a question). Works only if *every* git call, reads included, carries credentials, which is the plan anyway (3.5) | **Fallback for big repos only**, chosen by size at connect time |
| Sparse checkout (cone, G12) | Worktrees could hold only `questions/` (or `top/` for gitsync). Useful for a textbook repo where questions are a small subfolder | **Later.** UNVERIFIED how `git add` in `commit_progress` behaves for a path outside the cone; test before use |
| `--no-checkout` main clone | The registered clone's own working tree is never read (T2) or written (T3); only worktrees are. Saves ~1-3 MB per bank | **Later, optional.** Bare clones would need `remote.origin.fetch` set by hand, because the code reads `origin/main` (T2). UNVERIFIED that nothing else uses the main checkout |

Size check: GitHub's "Get a repository" response has a `size` field and a `permissions` object (https://docs.github.com/en/rest/repos/repos#get-a-repository). The fetched page **does not state the unit** of `size` (UNVERIFIED: commonly said to be KB). Use it only as a rough gate, for example "above ~200 MB, use the blobless clone and warn the user".

Also set in every workspace clone (as per-call config, 3.5): `gc.auto=0`, so commits never start a background gc (G23, `gc.autoDetach`) that races with eviction. Instead the sweeper runs `git gc` / `git worktree prune` under the clone lock.

### 3.4 Concurrency: the cases, and the locks

**Cases**, from the code as it is:

| # | Situation | Today | With this plan |
|---|---|---|---|
| K1 | Same user, two tabs, same bank, different questions | Separate branches and worktrees (T7). Fetches in the shared clone can collide; the retry absorbs it (T8) | Same, plus the per-clone lock makes the fetch and worktree-admin steps take turns |
| K2 | Same user, a second tab's Concierge listing runs while the first tab is creating its session | **A real race today:** the sweep (T9) removes any worktree whose branch has no open PR yet. A new session's worktree exists for a few git/gh calls before its PR does (ground_single_user B6) | The sweep skips any worktree with a **live lease**. It also takes the clone lock, so it can't run in the middle of a `worktree add` |
| K3 | Same user resumes the **same branch** in two tabs | **A real collision today:** `_ensure_worktree` hands the *same existing folder* to both (T5). git's one-branch-one-worktree rule (G4) doesn't help, because nobody calls `add` a second time. Two runs then checkout, write and commit in one folder | The lease is **exclusive per (user, bank, branch)**. The second tab gets a plain message: "This question is already open in another tab. Go to that tab, or stop it there first." UI wording is for Michele |
| K4 | Same user starts two *new* sessions on the same question | Allowed: two branches, two PRs, and the second merge may clash | Lease per (user, bank, question) as well, with the same message. **Open question 2** |
| K5 | Two users, one org bank, different questions | Not possible today (one machine login) | Separate clones and separate branches. Merges into main are independent; the existing merge retry covers GitHub's transient "base branch was modified" (`question_bank.py:2020-2068`) |
| K6 | Two users, one org bank, **same question** | - | Two PRs touching the same file. The second merge fails as a **real conflict**. `merge_pr` re-raises anything that isn't a known transient error (`question_bank.py:2061-2066`), so this needs a plain-words message and a way out (start again from the new main, or merge by hand on the host). Better: warn at start ("Ana has this question open: PR #12"). The open-PR-per-question listing already exists (`BankBrowser.open_session_branches`, ground_parity §B) |
| K7 | Refresh, or a run surviving a refresh (D11) | A refresh starts a new session (ground_parity, `ui/tab_state.py:30-32`) | The **run** owns the lease, not the browser tab. A reconnect reattaches to the run and doesn't take a new lease |
| K8 | A worker process dies mid-run | Daemon thread dies; the worktree is left behind (ground_single_user D10) | The heartbeat stops and the lease expires. The worktree is kept (resume reuses it, T5) until the sweep's age rule removes it. Committed work is on the remote (T6) |

**Lock options:**

| | L1. git's lock files + retry only (today) | L2. Lease rows + a per-clone lock **(recommended)** | L3. One "git actor" thread per clone that runs every command in turn |
|---|---|---|---|
| Fixes K2 and K3 | No: these are races between *steps*, not inside one git command | Yes | K2 yes; K3 still needs a lease |
| Across worker processes | Yes (files) | Yes: leases in the database, `flock` on `clone.lock` (G32, G33) | Only if every user's work is pinned to one process |
| Cost | None | One DB row per session, a heartbeat every ~30 s (ESTIMATE), one `flock` per git admin call | Every fetch for a user queues behind their other tabs' fetches (~1-2 s each, ESTIMATE) |
| Survives a crash | n/a | A `flock` is released when the process dies (G33). A lease expires when the heartbeat stops | Thread dies with the process |

**L2 in detail:**
- **What takes the per-clone lock:** every git command whose working folder is the clone itself (`cwd=root`): fetch, `worktree add/remove/prune/list`, branch delete, the sweep, eviction, gc. Commands run *inside* a worktree (`cwd=worktree_path`: checkout, add, commit, push) don't need it. Each worktree has its own index and HEAD, the branch is unique (T7), and git writes objects and refs safely with its own lock files (T8's markers are those lock files). This split matches the code: every call already says whether it runs in `root` or the worktree (`question_bank.py:458, 1868` versus `:744, 1099`).
- **Lock implementation:** a `threading.Lock` per clone path inside a process, plus `fcntl.flock(LOCK_EX)` on `clone.lock` across processes (G32). On Windows dev, `fcntl` doesn't exist (G32): use `msvcrt.locking` or a small maintained library. UNVERIFIED which library; pick one at build time. Keep `flock` on local disk; on NFS it is emulated (G33), so don't put workspaces on NFS in v1.
- **Lease table:** `(user_id, bank_id, branch, question_path, run_id, worker_id, heartbeat_at)`, unique on `(user_id, bank_id, branch)` and on `(user_id, bank_id, question_path)` if K4 is chosen. A Postgres session-level advisory lock (G34) would also work, but it lives only as long as one DB connection: a connection pool or a reconnect silently drops it. A row with a heartbeat is visible, survives reconnects, and the sweep can read it. That is why rows are recommended.
- **git's own worktree lock:** `git worktree add --lock --reason "run <id>"` (G1) protects a worktree's admin files from *git's* prune, including the automatic one inside `gc` (G2). It's a cheap second guard for long runs, but it must then be `unlock`ed (or removed with `--force --force`, G1) on every exit path. **Optional;** the lease is the real rule.

### 3.5 Getting the user's token to git and gh, and to nothing else

Today every git/gh call inherits the server's environment and login (T8; ground_single_user B1). All of them go through `_run()`, plus the two `subprocess.run` calls in `bank_hooks.py:118,131`. So there is one place to change: `_run(args, cwd)` becomes `run_git(args, cwd, creds)` with a **fresh environment built per call**:

| Variable | Value | Why |
|---|---|---|
| start from `{}` | plus `PATH`, `LANG`; on Windows also `SystemRoot` (G31) | Nothing from the server's environment leaks in, and nothing from one call leaks to the next |
| `HOME`, `XDG_CONFIG_HOME` | the user's empty `tmp/` | No `~/.gitconfig`, no saved credentials |
| `GIT_CONFIG_GLOBAL=/dev/null`, `GIT_CONFIG_NOSYSTEM=1` | (G14) | The machine's credential helper (Windows GCM here) and identity are never read |
| `GIT_TERMINAL_PROMPT=0`, `GH_PROMPT_DISABLED=1` | (G13, G28) | A missing or expired token fails at once instead of hanging the run's thread |
| `GIT_CONFIG_COUNT` pairs | `credential.helper=` (empty: reset, G19), `core.longpaths=true`, `gc.auto=0`, `protocol.allow=never`, `protocol.https.allow=always` | Per-call config with no file and nothing on the command line (G15, G16). Or use `GIT_ALLOW_PROTOCOL=https` (G18) |
| `GIT_ASKPASS` | a tiny script that answers `x-access-token` for "Username" and `$SA_GIT_TOKEN` for "Password" | GitHub's documented way: the token as the HTTP password (G24). Git asks `GIT_ASKPASS` first (G19) |
| `SA_GIT_TOKEN` | the user's token for this host | Only in this subprocess's environment; not in argv (G16), not in `.git/config`, not in the remote URL |
| `GIT_AUTHOR_NAME/EMAIL`, `GIT_COMMITTER_NAME/EMAIL` | from the logged-in identity (G17) | Commits say who made them (ground_single_user B3). Replaces the hardcoded "Concierge" identity (T13) |
| `GH_TOKEN`, `GH_CONFIG_DIR` | the token, and the empty `tmp/` (G28) | Only while `gh` remains. D7's repo-host interface replaces `gh` with REST calls (ground_single_user B2) |

Options compared for passing the token:

| | Token in the remote URL | `-c http.extraHeader=...` on the command line | `GIT_ASKPASS` or `GIT_CONFIG_COUNT` from the environment **(recommended)** |
|---|---|---|---|
| Where the secret ends up | `.git/config` on disk, for as long as the clone lives; breaks hourly when the token expires | Process list: other processes can read argv (G16) | Only in that process's environment, which Linux shows only to the same user (G16) |
| Matches GitHub docs | It's GitHub's example (G24) | UNVERIFIED for GitHub (works in practice, not documented on the pages read) | Uses the documented "token as the HTTP password" (G24) |

Remote URLs stay plain (`https://github.com/<owner>/<repo>.git`). On first connect, clean any credentials found in an existing remote URL.

**Expiry:** installation tokens last 1 hour (G24), user tokens 8 hours (G26). A run can last hours (ground_single_user D10), so the token is fetched **per git call** from a server-side token service, which renews it before it expires. The token never lives on the `Session` for the whole run. A single-use refresh token (G26) means two workers refreshing at once would lock the user out, so serialise refreshes per user (one DB row lock). UNVERIFIED how GitHub handles two refreshes racing; designing them out is cheaper than finding out.

**Timeout and Stop:** add `timeout=` to every call (G31: kills the child). Run git in its own process group (`start_new_session=True`, G31) and kill the **group** on Stop or timeout. git starts helpers such as `git-remote-https`, and killing only the parent can leave them running (UNVERIFIED for this exact case; it is the usual reason for process groups). Check `check_stop()` before each git call. Today Stop can't interrupt a git step (ground_parity C9: "A STACK check or git step finishes before the stop takes").

### 3.6 Which GitHub token for a user's work (decision for Michele, inside D7)

| | Installation token | User access token **(recommended for anything done for a user)** |
|---|---|---|
| Reach | Every repo the App was installed on, in that account or org (G24) | Only what **this user** can reach *and* the App was given (G25) |
| Org bank risk | A teacher in a 200-repo org could, through a bug or a prompt injection (ground_single_user B8), reach a repo they personally can't see, unless we check their permission before *every* use | None of that kind: GitHub enforces it |
| Attribution | "The app" (G24): every PR and commit push looks like the bot | The user, with the App's badge (G25): history says who did it |
| Lifetime | 1 hour; minted with the App's private key whenever needed | 8 h, plus a 6-month single-use refresh token (G26) to store encrypted, the same way as D8's keys |
| Rate limit | 5,000-12,500/hour **shared by the whole org** (G27) | The user's own limit (G27) |
| git over HTTPS | Documented (G24) | **UNVERIFIED** on the pages read. The pages show the `x-access-token` form only for installation tokens. Prototype before committing to it |

So: user tokens for a user's own runs and saves; installation tokens only for server-side jobs with no user present (if any), each narrowed to one repo and the least permissions (G24). If user tokens turn out not to work for git push, the fallback is an installation token narrowed to the one repo, **after** checking the user's own permission on that repo with their user token (the `permissions` object of "Get a repository", https://docs.github.com/en/rest/repos/repos#get-a-repository).

**Forgejo (D7 keeps it possible):** OAuth2 tokens are unscoped and can do "any actions on behalf of the user" (G29). Storing one gives us the user's whole account. Forgejo's scoped access tokens (G30) can be limited to `repository` and to chosen repos. **Flag:** for Forgejo, prefer asking for a scoped access token, or accept and document the risk.

### 3.7 Keeping users apart on one server (options)

The threat model, stated honestly. The agents run no user code (ground_single_user §3). The remaining risks are:
1. a bug in our code that uses the wrong user's path or token (the biggest, by far);
2. a hostile repo that a user connects, attacking git itself (G38 is a real 2025 example);
3. a prompt injection driving the admin tools (ground_single_user B8).

| | I1. One service user + per-user folders + per-call env **(v1)** | I2. I1 + each git call in a bubblewrap sandbox **(before allowing arbitrary repos)** | I3. An OS user or container per customer |
|---|---|---|---|
| Stops the wrong token reaching git | Yes, if `run_git` takes the token from the run's own user and nowhere else (fail-closed) | Same | Same |
| Stops a git exploit reading other users' clones | No: same OS user | **Yes:** the sandbox mounts only `u/<user12>/` (G39) | Yes |
| Cost | None | One extra process per git call (UNVERIFIED ms). Needs user namespaces, which some container hosts disable (UNVERIFIED for our host) | Provisioning, per-user UIDs, `subprocess(user=...)` (G31) needs root or CAP_SETUID. Containers: ~100 MB per sitting (ground_single_user §3, measured process size) |
| Fits D6's worker model | Yes | Yes | Fights it |

**Recommendation: I1 now, I2 before any repo can be connected without review, I3 only if user code ever runs.**

I1 checklist:
- per-call env (3.5);
- never `--recurse-submodules` (G9), plus `protocol.allow` limited to https (G18), so a crafted `.gitmodules` or URL can't make git use `file://` or `ext::`;
- pin and update git: a minimum version in the server image, above the July 2025 fixes (G38);
- hooks: only ours (G22: clone never brings the remote's hooks);
- `safe.directory` doesn't come up, because every folder is owned by the service user (G21);
- the path checks the code already has (`_safe_questions_filesystem_path` / `commonpath`, `question_bank.py:160-167`) applied to every workspace path, plus a new check that each worktree path lies under the run's own user root;
- **never accept `bank_root`/`worktree_path` from a client** (§0 item 8; `human_edit.py:330-343`).

### 3.8 Cleanup and eviction

Because the remote holds everything committed (T6), every rule below can only lose an uncommitted, in-flight round. The same is true of a crash today.

| What | Rule | Code it builds on |
|---|---|---|
| Worktree, session ended (merged or closed) | Removed at once (today) | T10 |
| Worktree, no live lease and no open PR | Removed by the sweep, now under the clone lock and lease-aware | T9 |
| Worktree, no live lease, open PR, idle for N days | Remove the **folder only**. The branch and PR stay; resume rebuilds the folder from the remote | `question_bank.py:1046-1050` (branch only on origin) |
| Whole clone, idle for M days or over the user's disk quota | Delete it; re-clone on next use (seconds for these sizes, UNVERIFIED) | — |
| Scratch admin clones | Under `u/<user12>/b/<bank12>/scratch/`, removed in `finally:`, and swept by age | T13 |
| Access lost (App authorisation revoked, repo removed from the installation, user leaves) | Delete that user's clones for that repo at once. Webhooks exist for the first two (G40). For the rest, the next fetch with the user's token fails, and that failure also evicts | — |
| Account deleted | Delete `u/<user12>/` | — |

Disk ESTIMATE: 1,000 active users × 2 banks × ~10 MB = ~20 GB, plus ~0.6 MB per open session. Fine on one SSD. Quotas can be enforced in the app (measure with `du` in the sweeper) rather than with filesystem quotas, in v1.

### 3.9 Windows dev versus Linux server

| Topic | Windows (dev, this machine) | Linux (server) | What to do |
|---|---|---|---|
| Path length | 260 per path (G35). git needs `core.longpaths` (G36, T11); Python needs `\\?\` (T11). The real fix (registry *and* app manifest, G35) doesn't apply to python.exe/git.exe out of the box (UNVERIFIED for this machine's builds) | `PATH_MAX` usually 4096 (G37); 255 bytes per name is typical (UNVERIFIED for the chosen filesystem) | Keep T11 as it is. Make `WORKSPACE_ROOT` short. Today's worktree prefix `C:\Users\ACER\question-banks\linear-algebra-stack-test-worktrees\<33>\` is ~99 characters, which leaves the 156 (T15). `C:\sw\u\<12>\b\<12>\clone-worktrees\<33>\` is ~78 (ESTIMATE, counted by hand), which leaves ~180. Add a test that computes the budget from the configured root and fails below ~150 |
| File names differing only in case | Case-insensitive: `Q1.xml` and `q1.xml` collide | Distinct | A question file name check (refuse case-only duplicates) so a bank made on the server still checks out on a Windows clone |
| Line endings | Git for Windows installs often set `core.autocrlf=true` (UNVERIFIED for this machine) | No conversion | Per-call `core.autocrlf=false` in workspace clones, so dev and server write the same bytes. **Open question 4** |
| Subprocess env | Must include `SystemRoot` (G31) | — | `run_git` adds it on Windows |
| Pre-commit hook | Runs under Git for Windows' `sh` (`bank_hooks.py` writes `newline="\n"` for this) | Needs `sh` and `xargs` in the image (ground_single_user B9); exec bit set (`bank_hooks.py`, G22) | Put `git`, `sh`, `xargs` in the image; a test that runs the hook in the image |
| Locks | No `fcntl` (G32) | `flock` (G32, G33) | A small wrapper with one implementation per OS |
| Kill on Stop | `start_new_session` is POSIX (G31); Windows needs other flags (UNVERIFIED which) | Process group kill | A per-OS helper; on Windows, timeout alone is acceptable for dev |

---

## 4. What changes in the code (outline only; nothing built)

1. `run_git(args, cwd, creds, timeout)` replaces `_run` (`question_bank.py:633-645`) and the two calls in `bank_hooks.py:118,131`. It builds the environment from §3.5 and uses a process group plus timeout. It keeps today's retry markers.
2. A `Workspace` object (user, bank) gives `clone_path`, `worktrees_path`, `scratch_path`, `lock()`. In hosted mode, `resolve_bank()` returns it, and `_resolve_bank_root(None)` raises.
3. `clone_lock(clone)` is taken in the functions that run with `cwd=root` and change the clone (fetch, worktree add/remove/prune, branch delete).
4. `worktree_leases` table, with acquire/heartbeat/release in the run worker. `prune_stale_worktrees` (`question_bank.py:1338`) gets a `live_branches_with_lease` argument. `_ensure_worktree` refuses a branch leased by another run (K3).
5. Identity per commit from the session (`GIT_AUTHOR_*`). The hardcoded "Concierge" identity goes (`question_bank.py:2180-2181`).
6. The save path takes (bank id, branch) from the client and looks up the folder server-side (`human_edit.py:330-343`).
7. Tests: the new code needs regression tests in the same change (CLAUDE.md). `tests/conftest.py` already isolates banks, and the `bank` fixture uses a real local repo (T13's docstring), so lease and lock tests can run with no network.

Several of these touch `agents/question_bank.py`, which CLAUDE.md lists as shared infrastructure: run the full suite.

---

## 5. Flags (problems with decided items or standing rules)

1. **D7: which GitHub token matters for security, not only for login.** Installation tokens reach every repo in the installation (G24). For org banks, use user access tokens (G25), or check the user's permission before each use. Not a reopening of D7; it's a choice inside it.
2. **D7 and Forgejo: OAuth2 tokens are unscoped** (G29). Holding one is holding the user's whole Forgejo account. Prefer scoped access tokens (G30).
3. **D8 extends to repo tokens.** User refresh tokens (6 months, single-use, G26) need the same encrypted storage and never-to-the-browser rule as API keys, plus serialised refresh.
4. **D11 "runs survive a refresh"**: the worktree lease must belong to the run, not the tab (K7). Otherwise a refresh frees a worktree that is still being written.
5. **Repo-agnostic:** `gh` (about 25 call sites, ground_single_user B2) and `x-access-token` (GitHub-specific, G24) must sit behind the repo-host interface. The clone, worktree, lock and lease design here is host-neutral: plain git plus a token.
6. **An existing bug, independent of the web app:** two tabs resuming the same branch share one worktree (K3, `question_bank.py:1035-1040`), and the sweep can delete a just-created worktree (K2). Both can happen in today's Streamlit UI with two tabs. Under CLAUDE.md, fixing a confirmed bug means adding its regression test in the same change. I have **not** reproduced either; both come from reading the code.
7. **Standing rule "no issue/branch/PR unless asked":** nothing here creates a branch on preview. Reads use the clone only (T2). A worktree, and so a branch, is created only when a session starts. Keep the lease acquisition on that same path, not on preview.
8. **Standing rule "bank stores only import-safe XML":** unaffected. The hook moves with the clone (T12), and `commit_progress` still expands on write.

---

## 6. Open questions for Michele

1. User access tokens (attributed to the teacher) or installation tokens (attributed to the App) for commits, pushes and PRs? Recommendation: user tokens, if git push with them works (UNVERIFIED, prototype first).
2. One user, one question, two sessions at once (K4): refuse ("already open in another tab"), or allow two drafts as today?
3. Two users on the same question in an org bank (K6): only warn ("Ana has this open, PR #12"), or block?
4. Line endings: force LF in workspace clones (`core.autocrlf=false`)? It changes nothing on the server, but may change what a Windows dev clone writes.
5. Eviction periods N and M (worktree folder and whole clone) and the per-user disk quota. Suggested starting points: 14 days and 60 days. These are guesses, to be set from usage.
6. Should the admin tools that push straight to main (T13) exist in the hosted product at all (ground_single_user B8)?

---

## 7. UNVERIFIED (checked nowhere in this session)

- Whether GitHub App **user** access tokens (`ghu_`) work for `git push` over HTTPS with the `x-access-token` username. The docs read show this only for installation tokens.
- The unit of GitHub's repo `size` field (not stated on the page read).
- How GitHub handles two refreshes of the same single-use refresh token racing.
- Clone and fetch times on the server for these bank sizes. The 1.7 s figure is a measured full listing on this machine, from ground_parity, not a clone.
- `git add` behaviour for paths outside a sparse cone, in `commit_progress`.
- Whether a `--no-checkout` or bare main clone breaks anything in `question_bank.py` (T2 suggests not).
- Killing git's helper processes on Stop: needs a process-group kill (usual practice, not tested here). The Windows equivalent is not checked.
- bubblewrap per-call overhead, and whether user namespaces are available on the chosen host.
- Windows: whether this machine's python.exe and git.exe are long-path-aware via manifest. The code doesn't rely on it.
- Whether `core.autocrlf` is set on this machine.
- 255 bytes per file name on the chosen Linux filesystem.
- The K2 and K3 races: found by reading the code, not reproduced.
- The webhook action descriptions (G40): the fetched page text was garbled; only the event names are relied on.
- Which Windows file-lock library to use (`msvcrt` or a maintained package).

---

## 8. Sources (all accessed 2026-10-03)

- git-worktree: https://git-scm.com/docs/git-worktree (2.56.0, 2026-09-28)
- git-clone: https://git-scm.com/docs/git-clone (2.54.0, 2026-04-20)
- Partial clone: https://git-scm.com/docs/partial-clone (2.56.0)
- git (environment, `-c`, `--config-env`): https://git-scm.com/docs/git (2.56.0)
- git-config (`GIT_CONFIG_COUNT`): https://git-scm.com/docs/git-config (2.56.0)
- http.extraHeader: https://raw.githubusercontent.com/git/git/master/Documentation/config/http.adoc
- safe.directory: https://raw.githubusercontent.com/git/git/master/Documentation/config/safe.adoc
- gc settings: https://raw.githubusercontent.com/git/git/master/Documentation/config/gc.adoc
- gitcredentials: https://git-scm.com/docs/gitcredentials (2.51.1)
- githooks: https://git-scm.com/docs/githooks (2.54.0)
- git-sparse-checkout: https://git-scm.com/docs/git-sparse-checkout (2.55.0)
- GitHub App installation auth: https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-as-a-github-app-installation
- Installation token endpoint: https://docs.github.com/en/rest/apps/apps#create-an-installation-access-token-for-an-app
- On behalf of a user: https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-with-a-github-app-on-behalf-of-a-user
- Refreshing user tokens: https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/refreshing-user-access-tokens
- Get a repository: https://docs.github.com/en/rest/repos/repos#get-a-repository
- REST rate limits: https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
- Token prefixes: https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/about-authentication-to-github
- Webhook events: https://docs.github.com/en/webhooks/webhook-events-and-payloads
- gh environment: https://cli.github.com/manual/gh_help_environment
- Forgejo OAuth2 provider: https://forgejo.org/docs/latest/user/oauth2-provider/ (v16.0)
- Forgejo token scopes: https://forgejo.org/docs/latest/user/token-scope/ (v16.0)
- Python subprocess: https://docs.python.org/3/library/subprocess.html
- Python fcntl: https://docs.python.org/3/library/fcntl.html
- flock(2): https://man7.org/linux/man-pages/man2/flock.2.html (man-pages 6.19)
- realpath(3): https://man7.org/linux/man-pages/man3/realpath.3.html (man-pages 6.19)
- PostgreSQL explicit locking: https://www.postgresql.org/docs/current/explicit-locking.html (v18)
- Windows MAX_PATH: https://learn.microsoft.com/en-us/windows/win32/fileio/maximum-file-path-limitation (updated 2025-04-15)
- Git for Windows long paths: https://gitforwindows.org/git-cannot-create-a-file-or-directory-with-a-long-path
- Git security release July 2025: https://github.blog/open-source/git/git-security-vulnerabilities-announced-6/ and https://github.com/git/git/security/advisories/GHSA-vwqx-4fm8-6qc9
- bubblewrap: https://github.com/containers/bubblewrap
