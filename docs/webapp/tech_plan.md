# Technical plan: the STACK question web app

Written 2026-10-03. It merges eight research notes (`research_architecture.md`, `research_auth.md`,
`research_keys_metering.md`, `research_workspaces.md`, `research_uploads.md`, `research_preview_proxy.md`,
`research_usage_billing.md`, `research_hosting.md`) and three grounding notes (`ground_parity.md`,
`ground_single_user.md`, `ground_content.md`), all in this folder. The repo was read at master `460e403` and not
changed. No pipeline, live test or paid model call was run for this plan.

**Labels.** *Fact* = read in the code (`file:line`) or in an official page (source list, section 13).
*ESTIMATE* = reasoned, not measured. **UNVERIFIED** = not checked; every one is collected in section 13.
*REC* = this plan's recommendation; Michele decides where section 12 says so.
Code citations come from the notes; I re-read `agents/pricing.py:1-22,48-70,100-106`,
`agents/app_service.py:84-92,248-256,345-356` and `agents/session.py:105-123,184-203` to confirm them.

**Words used here** (for Michele): a *sitting* is one run of the agents from "Start" to its end (today one
`AgentRun`). An *editing session* is one question's branch + worktree (today's `EditingSession`). A *runner* is a
background process that holds sittings. *BYOK* = "bring your own key": the teacher's own model API key.
*Metered* = we provide the model and charge for it.

---

## 0. The plan in ten lines

1. **One Python backend (FastAPI) on top of `agents/app_service.py`**, React + TypeScript in the browser, Streamlit
   kept working as the dev tool. Server pushes go over **Server-Sent Events (SSE)**; everything the user does is a
   plain POST. (D6)
2. **Postgres is the only new infrastructure.** It holds users, keys (encrypted), banks, sittings, the durable
   transcript, the usage ledger and, later, uploaded-file search. It is also the doorbell between processes
   (`LISTEN/NOTIFY`). **No Redis** until a measurement asks for it; if one ever does, use Valkey (BSD) not Redis.
3. **Sittings run as threads behind a `RunHost` interface**: inside the web process for local use (phases 0-1),
   in separate **runner** processes once hosted (phase 2). Same `AgentRun` code both times.
4. **Everything the code does "as Michele" today becomes "as this user", and fails closed**: model keys per user
   *and per provider*, repo tokens per user, a folder per user, no fallback to `.env` or the shared files.
5. **Login with a GitHub App; repo work with the teacher's own user token**, through a `RepoHost` interface that
   replaces the `gh` CLI (Forgejo next). Identity and repo connection are separate records. (D7)
6. **One "model access" interface** with two backings, BYOK (phase 2) and metered (phase 3, after a lawyer). (D8)
7. **The STACK preview goes through our server** with a "prepare once, refer by hash" proxy, per-user and global
   limits on calls *in flight*, and the student-view HTML on a **separate sandbox origin**. (D10)
8. **A per-request usage ledger from phase 2, even for BYOK**, rated with our own versioned price table, so paying
   later is a switch, not a rewrite.
9. **Hosting: EU VMs with Docker Compose** (Hetzner if Michele can actually order one, else Scaleway), Postgres
   backed up to another provider, Sentry EU, an outside uptime monitor. Managed Postgres once billing data exists.
10. **Honest limits:** a page refresh never loses a sitting; a *runner* restart loses the live conversation (the
    committed work and transcript survive, and "continue this question" picks it up). Surviving a runner restart
    mid-conversation is a pipeline refactor, offered as a phase-3 option.

---

## 1. Architecture overview

### 1.1 Box diagram (hosted, phase 2 onwards)

```
                         Teacher's browser
          ┌───────────────────────────────────────────────────────┐
          │  React app (app.<domain>)          Preview iframe       │
          │  cookie session, CSRF header       (preview.<domain>)   │
          │                                    preview token,       │
          │                                    STACK-JS sub-iframes │
          └──────┬──────────────────────┬──────────────┬───────────┘
                 │ HTTPS: REST (POST)   │ HTTPS: SSE   │ HTTPS: preview REST + static JS
                 ▼                      ▼              ▼
          ┌──────────────────────────────────────────────────────┐
          │ Reverse proxy (Caddy or kamal-proxy): TLS, HTTP/2,     │
          │ no buffering on SSE                                    │
          └──────┬──────────────────────────────────────┬────────┘
                 ▼                                      ▼
   ┌─────────────────────────────┐         ┌──────────────────────────────┐
   │ Web/API process (FastAPI)    │         │ Preview routes (same FastAPI │
   │ - auth, CSRF, ownership      │         │ app, served on preview origin)│
   │ - REST: banks, sittings,     │         │ prepare / render / validate / │
   │   commands, edits, export,   │         │ grade / plots / stackjs       │
   │   keys, settings, usage      │         │ rate + in-flight caps, cache  │
   │ - SSE fan-out (1 LISTEN conn)│         └──────────────┬───────────────┘
   └──┬───────────┬──────────────┘                        │ HTTP (internal)
      │ SQL +     │ SQL                                    ▼
      │ NOTIFY    │                          ┌─────────────────────────────┐
      ▼           ▼                          │ STACK-API (internal only)    │
 ┌──────────────────────────┐   SQL+NOTIFY   │ stackapi (PHP) 1-2 replicas  │
 │ Postgres 18               │◀─────────────▶│ goemaxima (Maxima) 1..N      │
 │ users, identities,        │               └──────────────▲──────────────┘
 │ repo_connections, banks,  │                              │ HTTP /test /render
 │ runs, run_events,         │                              │ (own share of slots)
 │ run_commands, run_live,   │   ┌──────────────────────────┴──────────────┐
 │ provider_credentials,     │◀─▶│ Runner processes (1-4), many sittings    │
 │ usage_event, credit_ledger│   │ each as a thread: AgentRun + EventStream │
 │ files/chunks (phase 3)    │   │ - per-user disk: clones + worktrees      │
 └──────────┬───────────────┘   │ - git subprocesses with a fresh env      │
            │ pgBackRest + dump  │ - decrypts the user's keys per sitting   │
            ▼                    └──┬──────────────┬───────────────┬──────┘
 ┌──────────────────────────┐      │ HTTPS (REST + │ HTTPS         │ HTTPS
 │ Object storage (S3 API)   │      │ git, user     │ (provider     │ (phase 3:
 │ uploads (phase 3), DB     │      │ token)        │ SDKs)         │ ingestion
 │ backups at another        │      ▼               ▼               │ worker, ClamAV,
 │ provider                  │  Repo hosts      Model providers     │ embedding svc)
 └──────────────────────────┘  GitHub (App),   Anthropic, xAI,      ▼
                               Forgejo (later) DeepSeek, OpenRouter, (separate
                                               self-hosted           containers)
 Outside our servers: Sentry (EU), uptime/heartbeat monitor, KMS (holds the key-encryption key), DNS.
 Never: any call to a user's Moodle (export is a download + a link to their import page).
```

### 1.2 Who talks to whom, over what

| From → to | Over | Carries | Notes |
|---|---|---|---|
| Browser → web/API | HTTPS POST/GET JSON; cookie `__Host-session` | commands, edits, settings, keys (write-only) | One origin for app + API, so no CORS at all (`research_auth.md` §6.2) |
| Web/API → browser | SSE (`text/event-stream`), HTTP/2 | durable events with `id: <seq>`, live thinking without `id` | Six-connection limit on HTTP/1.1 makes HTTP/2 a requirement (`research_architecture.md` §3.1) |
| Preview iframe → preview routes | HTTPS on the **preview origin**, `Authorization: Bearer <preview token>` | `{preview_id, seed, answers}` | Token reaches the iframe by `postMessage`, never in a URL (`research_preview_proxy.md` §2.4) |
| Web/API ↔ Postgres | SQL; `LISTEN/NOTIFY` | everything durable; NOTIFY payload is only `run_id:seq` | NOTIFY is a doorbell, never the data (`research_architecture.md` §7.1) |
| Runner ↔ Postgres | SQL; `LISTEN/NOTIFY` | claims sittings, writes events, reads commands, writes usage | Runner holds a lease on each sitting |
| Runner → repo host | HTTPS REST (GitHub/Forgejo API) + `git` over HTTPS | branches, commits, PRs, issues | User token passed to git only via `GIT_ASKPASS` in that subprocess's env |
| Runner → model providers | HTTPS (Anthropic SDK, OpenAI-compatible SDK) | prompts, replies | Key from the user's encrypted store (BYOK) or the platform's (metered) |
| Runner / preview routes → STACK-API | HTTP on the internal network only | XML + answers | STACK-API port never published in production (`stack-api/docker-compose.yml:18-19` publishes `3080:80` today) |
| Postgres → object storage | pgBackRest (S3 API) | backups | Bucket at a **different provider** |
| Web/API → KMS | HTTPS | wrap/unwrap data keys | Only the key-encryption key lives there |

### 1.3 Phase 0-1 (local, one user) is the same picture, smaller

One FastAPI process with **exactly one uvicorn worker** (`InProcessRunHost`: sittings are threads inside it), the
existing STACK-API containers, Postgres in Docker from phase 1, a local folder instead of object storage, the
preview origin as a second local port. Streamlit runs beside it on its own port, unchanged.

---

## 2. The run lifecycle

### 2.1 What exists and is reused

| Piece | Where (Fact) | Reused how |
|---|---|---|
| `AgentRun(session)`: start, stop, reply, continue_build, send_navigation, records, live_thinking | `agents/app_service.py:160-355` | Unchanged core. Wrapped by `RunHost`. |
| Per-run context: session, Stop flag, input channel, entered on the run's own thread | `agents/session.py:170-201`, `agents/run_control.py:47-75`, `agents/ui_bridge.py:77-115`, entered at `app_service.py:337` | Kept. Made fail-closed in hosted mode (2.6). |
| `EventStream`: every event numbered from 1, `events_after(seq)`, `wait_for_news` | `agents/event_stream.py:57-63, 100, 133-136, 172-183` | The SSE `id:` and resume point, for free. Gains a durable sink and a bounded tail. |
| One choke point for transcript and run events | `agents/progress_log.py:42-86` (`emit`), `:89-97` (`emit_run_event`) | The one place to add the Postgres write. |
| Live thinking as a throttled slot (2 updates/s) | `agents/live_thinking.py:43, 52-64`; `event_stream.py:140-168` | Sent as SSE without `id`. Cross-process via an UNLOGGED table. |
| "Waiting for the user" is already an event | `ui_bridge.py:90-93, 101-103` | Becomes the `waiting_for_user` state. |
| Branch-based crash recovery | `agents/question_bank.py:1706-1740` (`resume_editing_session`) | The recovery path after a runner restart. |

### 2.2 What must change in the service before a web layer can wrap it

From `ground_parity.md` §0, §3 and `research_architecture.md` §11 (F2):

1. **Typed commands, not text with a marker.** Today a reply and a navigation request share one queue, and a
   typed reply that starts with `[[interface-navigation]]` + JSON is read as navigation
   (`agents/navigation_request.py:79, 110-116`). The API takes `{type: reply|continue|navigate|stop}`; a reply
   starting with the marker is refused.
2. **ERROR with a category.** Today ERROR is one string (`app_service.py:351`), but the plain-words crash text
   needs the exception (`ui/run_status.py:134-184`). Move `ui/run_status.py` into `agents/` (the obstacle recorded
   in PROJECT_LOG 2026-10-02 session 6 was only "service must not import from `ui/`") and classify the exception
   *before* it is stringified; scrub secrets from message and traceback (section 5.5).
3. **A JSON result**, not `SessionLoopResult` (`agents/planned_authoring.py:162`).
4. **A display projection on the server**: which records become bubbles, which are hidden (Retriever), reduced
   (Author), truncated (thinking 800 chars, live thinking 20,000), and **stripping `bank_root` and
   `worktree_path`** from every record (`ui/chat_panel.py:66-309`; `agents/human_edit.py:298-318`).
5. **The `then` hand-over moves server-side** (today the chat panel's redraw does it; TODO.md:26).
6. **The waiting event says which prompt is open** (chat / build-round pause / yes-no), so the front end does not
   guess from the last status line (`ui/chat_panel.py:262-287, 431-437`).
7. **Non-daemon threads in runners** with a SIGTERM handler that stops each sitting and records `interrupted`
   (today `threading.Thread(..., daemon=True)` at `app_service.py:252`; daemon threads are cut off at exit).
8. **Settings writes inside `use_session`** (today the sidebar's writes land in the process-default log:
   `agents/agent_settings.py:319,371,415,454` → `agents/progress_log.py:79`; `ground_parity.md` finding 3).
9. **Medium term:** replace the process-wide `builtins.input` patch (`ui_bridge.py:105-114`) with an explicit
   `ask_user(prompt_kind, text)` on the session; five call sites (`concierge_session.py:262`,
   `planning_session.py:492, 679`, `planned_authoring.py:686, 709`).

### 2.3 The `RunHost` interface

```
class RunHost:
    create(user, workspace, then=None) -> run_id          # nothing billed
    start(run_id)
    command(run_id, kind, payload, client_id)             # reply | continue | navigate | stop
    events_after(run_id, seq, limit) -> [Event]
    wait_for_news(run_id, after_seq, live_version, timeout) -> bool
    live_thinking(run_id) -> (agent, text) | None
    state(run_id) -> RunState
```

- `InProcessRunHost` (phases 0-1): wraps `AgentRun` + `EventStream` almost one-to-one; from phase 1 every event
  is also written to `run_events`.
- `DbRunHost` (phase 2+): the web process only reads/writes Postgres; a runner process claims the sitting
  (`SELECT … FOR UPDATE SKIP LOCKED`), hosts the `AgentRun`, turns `run_commands` rows into `reply()`/`stop()`
  calls, and keeps a lease alive.
- FastAPI routes talk only to `RunHost`, which is what lets phase 2 happen without touching routes or the front end.

### 2.4 States

```
created ──start──▶ working ⇄ waiting_for_user ──▶ finished | stopped | crashed
 (nothing billed)        (prompt_kind: chat | build_pause | yes_no)
 any state except finished/stopped/crashed: stop ─▶ stopping ─▶ stopped
 runner dies or lease expires ────────────────────▶ interrupted  (never auto-restarted: that would bill again)
```

`runs.state` is derived from events that already exist (`waiting`, `error`, `finished`;
`event_stream.py:43-54`). A command is accepted only where it fits (`reply`/`navigate` while waiting — today
`send_navigation` already refuses otherwise, `app_service.py:293-294`; `continue` at a build pause; `stop` always).
Refusals are plain-words errors.

### 2.5 Step by step

| Step | What happens | Code reused / changed |
|---|---|---|
| **Create** | `POST /api/sittings` → `runs` row `created`. Nothing billed, no branch (standing rule: nothing is billed before Start or a first message; ground_parity A4, C1). | `AgentRun(session)` before `start()` (`app_service.py:177-195`) |
| **Start** | `POST /api/sittings/{id}/start {then?}`. Phase 0-1: thread starts in-process. Phase 2: row becomes claimable; a runner claims it, builds the `Session` (user id, decrypted keys, settings snapshot, repo creds handle, `console=False`), starts the thread. | `AgentRun.start(then)` (`app_service.py:240-253`); `new_user_session()` (`:84-92`) gains a user argument |
| **Events to the browser** | `GET /api/sittings/{id}/events` (SSE). On connect: read `Last-Event-ID`, send `events_after(seq)` (memory in phase 0-1, `run_events` in phase 2), then follow. Wake-up: phase 0-1 `wait_for_news` in a worker thread with a 10 s timeout, checking `request.is_disconnected()`; phase 2 a NOTIFY `run_id:seq` fanned out in-process, plus a 10 s re-read so a missed NOTIFY costs latency, not data. Live thinking: `event: live_thinking`, **no `id:`**, last 20,000 chars, only when `live_version` moved; across processes via `run_live` UNLOGGED table. Big XML payloads go by reference (browser GETs the XML). **COST events are not sent to the browser** (standing rule: no running cost during a run). | `event_stream.py:118-183`; `live_thinking.py:43`; FastAPI native SSE (0.135.0+, 15 s keep-alive) |
| **Waiting for the user** | The run thread blocks in the input channel; `waiting=True` event (with `prompt_kind`) → state `waiting_for_user`. User POSTs a typed command with a `client_id` (unique per sitting) so a retried POST is harmless. Phase 2: command row + NOTIFY; the runner applies it. | `ui_bridge.py:85-103`; `AgentRun.reply/continue_build/send_navigation` (`app_service.py:266-308`) |
| **Selection note** | Picking a bank/question/version in the navigation row only previews (`GET …/versions/{i}` records "what the user is looking at" in `selections`); the note rides on the next chat message. **No issue/branch/PR, no worktree, no lease on preview.** | `selection_note()` (`app_service.py:513-526`); `BankBrowser.preview_version` |
| **Stop** | `POST commands {type: stop}` accepted in every live state; the UI shows Stop whenever a sitting is started and not ended, outside the chat panel too (today it is only inside it, `ui/chat_panel.py:457-468`). While waiting, Stop means "end this sitting". The runner sets the per-run flag and wakes a waiting thread; model streams stop at the next `check_stop()` (`backend.py:869`). **New:** git subprocesses get `timeout=` and run in their own process group, killed on Stop (today a git step must finish first, `app_service.py:210`); STACK calls keep their 30 s client timeout. The stopped call's usage is still recorded (section 9). | `AgentRun.stop()` (`app_service.py:255-264`); `RunStopped` (`run_control.py:42`) |
| **Refresh / reconnect / second device** | The sitting is found by id in the user's run registry (`GET /api/sittings` lists mine). SSE reconnects and resumes from `Last-Event-ID`. The **worktree lease belongs to the run, not the tab** (`research_workspaces.md` K7), so a refresh never frees a worktree that is still being written. | `events_after` |
| **Web process restart / deploy** | Phase 0-1: the sitting dies with the process (it lives there); transcript kept from phase 1. Phase 2: sittings live in runners; SSE drops and reconnects to the new web process; nothing lost. | uvicorn `--timeout-graceful-shutdown` |
| **Runner restart / deploy** | The in-memory conversation is lost, because each agent's history is a local list on the run's thread (`agents/concierge_session.py:213`; `agents/planning_session.py:419, 622`). The runner (SIGTERM) or the lease sweeper (crash) marks the sitting `interrupted`. What survives: everything committed on the question's branch (every passing round is pushed, `question_bank.py:1913-1926`), the transcript in `run_events`, the usage rows. The user sees "The assistant was restarted. Your work up to the last saved round is on its branch. **Continue this question**" → a new sitting started on that question via `resume_editing_session`. Deploy policy: web tier freely; runners rarely, at night CET, old runner stops claiming and lives on until its sittings end or hit the idle limit (blue/green). | `question_bank.py:1706-1740` |
| **Crash in the run** | Exception → ERROR event with a category + plain text + scrubbed traceback ("Technical details"), then FINISHED `crashed`. | `app_service.py:345-355` (today) + 2.2 item 2 |
| **Idle sitting** | A sitting nobody answers holds a thread and ~5-15 MB (ESTIMATE). After N hours (Michele's decision) it is stopped at its waiting point and offered as "continue this question". | — |
| **Surviving a runner restart mid-conversation (optional, phase 3)** | Save a checkpoint at every waiting point (current agent, each live agent's history, bank/question/branch, round counters, prompt kind) and add entry points that restart the pipeline there. A real refactor of `concierge_session.py`, `planning_session.py`, `planned_authoring.py`; co-design with Michele; the first call after a rebuild may miss the prompt cache (cost impact UNVERIFIED). Does not change the API. | `run_checkpoints` table |

### 2.6 Fail closed in hosted mode

A `HOSTED=1` switch (off by default, so terminal runs, tests and Streamlit behave exactly as today) makes these
raise instead of falling back:

| Fallback today | Where | Hosted behaviour |
|---|---|---|
| `current_session()` returns a process default | `agents/session.py:184-203` (confirmed) | Raises when nothing is set |
| No key → operator's `ANTHROPIC_API_KEY` | `agents/backend.py:653-660` | Raises "no key for provider X" |
| Other providers' keys from `os.environ` | `agents/openai_backend.py:317, 330`; router passes no key, `agents/backend_router.py:79-84` | Read only from `Session.provider_keys` |
| `_resolve_bank_root(None)` → `QUESTION_BANK_ROOT` (operator's bank) | `agents/question_bank.py:100-110` | Raises. The fallback stays for terminal and `tests/conftest.py` (CLAUDE.md) |
| Bank list from project-root `question_banks.json` | `agents/question_banks.py:62-112` | Per-user/workspace bank rows in Postgres |
| Usage journal "never raises" | `agents/pipeline_usage_log.py:111-130` | Ledger write fails → sitting stops before the next request (metered); BYOK logs and alerts |
| `input()` with no channel blocks on stdin | `agents/ui_bridge.py:88-91` | Raises |
| Every token printed to stdout | `backend.py:876-902`, `openai_backend.py:510-540`, `progress_log.py:61-66` | `console=False` on hosted sessions; server logs hold ids and metadata only |
| Shared files under `experiments/` (journal, usage CSV, STACK check log with plan text, progress log, draft XMLs named to the second) | `ground_single_user.md` C1-C6 | Not written in hosted mode; their content goes to Postgres rows keyed by user and run |
| Moodle export to a shared server folder | `agents/moodle_export.py:92-125` | HTTP download; `MOODLE_IMPORT_URL` per user |

---

## 3. Data model

Postgres 18, UUIDv7 ids (`uuidv7()`), `created_at timestamptz` on every table (omitted below), named constraints,
Alembic from the first table. Merged from the five notes' sketches; where they disagreed, the choice is noted.

### 3.1 People, login, repos

```
users              (id, display_name, email NULL, status, deleted_at NULL, settings_version)
identities         (id, user_id → users, issuer, subject, login, UNIQUE(issuer, subject))
                   -- GitHub: issuer 'https://github.com', subject = numeric user id (never the login)
                   -- Forgejo: issuer = instance URL, subject = OIDC sub
web_sessions       (id_hash, user_id, last_seen_at, idle_expires_at, absolute_expires_at, reauth_at, user_agent)
workspaces         (id, name, kind 'personal'|'team', owner_user_id)
workspace_members  (workspace_id, user_id, role 'owner'|'editor'|'viewer', PK(workspace_id, user_id))
repo_connections   (id, user_id, host_kind, host_base_url, host_account_id,
                    access_token_enc, refresh_token_enc, access_expires_at, refresh_expires_at,
                    token_kind 'github_app_user'|'forgejo_oauth'|'forgejo_pat', status 'ok'|'needs_reconnect')
github_installations (id, connection_id, installation_id, account_login, account_type, last_checked_at)
host_clients       (id, host_kind, host_base_url, client_id, client_secret_enc)   -- one per Forgejo instance
banks              (id, workspace_id, host_kind, host_base_url, owner, repo, host_repo_id,
                    default_branch DEFAULT 'main', layout 'native'|'gitsync', display_name,
                    UNIQUE(workspace_id, display_name))
                   -- the local clone path is derived on the runner, never stored or sent to the browser
user_settings      (scope 'user'|'workspace', owner_id, data jsonb, version, PK(scope, owner_id))
                   -- includes per-agent model/effort, cache TTL, MOODLE_IMPORT_URL
audit_log          (id, user_id, action, target, at)   -- key added/removed, repo connected, PR opened, erase done
```

Choices: repo connections belong to a **user**, not a workspace, because tokens are personal; a team bank is used
by each member through their own connection (`research_auth.md` §7.1, `research_workspaces.md` §3.6). The
architecture note's `repo_connections.workspace_id` is dropped for that reason. `identities` uses
issuer+subject (auth note) rather than provider+id. The login cookie table is `web_sessions`, to avoid a clash
with the code's `Session` and with "editing session".

### 3.2 Sittings and the transcript

```
runs               (id, workspace_id, user_id, bank_id NULL, state, prompt_kind NULL, current_agent,
                    then_request jsonb NULL, funding 'byok'|'platform', worker_id NULL, lease_expires_at NULL,
                    started_at, finished_at, outcome NULL, error_category NULL, error_text NULL,
                    settings_snapshot jsonb, last_seq int DEFAULT 0)
run_events         (run_id, seq, kind, data jsonb, at, PK(run_id, seq))     -- durable transcript
run_commands       (id, run_id, kind 'reply'|'continue'|'navigate'|'stop', payload jsonb,
                    client_id, consumed_at NULL, UNIQUE(run_id, client_id))
run_live           UNLOGGED (run_id PK, agent, text, version)                -- thinking in flight
selections         (run_id PK, bank_id, relative_path, version_index, told bool)
worktree_leases    (user_id, bank_id, branch, question_path, run_id, worker_id, heartbeat_at,
                    UNIQUE(user_id, bank_id, branch))   -- + UNIQUE(user_id, bank_id, question_path) if K4 = refuse
run_checkpoints    (run_id, seq, state jsonb)            -- phase 3 option only
```

Choice: leases are **rows with a heartbeat**, not Postgres advisory locks: an advisory lock lives only as long as
one DB connection and vanishes silently with a pooled reconnect; a row is visible to the stale-worktree sweep
(`research_workspaces.md` §3.4).

### 3.3 Keys and usage

```
provider_credentials (id, owner_kind 'user'|'workspace', owner_id, provider, base_url NULL,
                      ciphertext, nonce, wrapped_dek, kek_id, kek_version, last4, fingerprint,
                      status 'untested'|'ok'|'invalid'|'revoked'|'no_credit', last_tested_at,
                      UNIQUE(owner_kind, owner_id, provider))          -- one key per provider per owner in v1
usage_event          (see section 9: one row per provider request / STACK check / embedding / storage snapshot)
provider_cost_version, provider_cost_rate, price_book_version, credit_ledger, quota_policy,
usage_daily, billing_export                                            (section 9)
```

Choice: the usage-billing note's ledger (integer nano-USD, price versions, `funding`) replaces the architecture
note's `usage_ledger numeric(12,6)` and the keys note's `usage_events`; the keys note's `key_owner` is the same field
as `funding`.

### 3.4 Uploads (phase 3)

```
files         (id, workspace_id, owner_user_id, display_name, mime, bytes, sha256, status, reject_reason,
               page_count, deleted_at)
pages         (file_id, physical_page, page_label, text, source_tier, confidence, language)
chunks        (id, file_id, workspace_id, page_start, page_end, heading_path, language, text,
               text_math_normalised, tsv tsvector)
chunk_vectors (chunk_id, embedding_model_id, dims, embedding halfvec(N))   -- only once an embedder is chosen
ingest_jobs, erase_jobs
```

Row-level security forced on `files`, `pages`, `chunks`, `chunk_vectors` by `workspace_id`, with the app
connecting as a non-owner role (owners and BYPASSRLS roles skip RLS; `research_uploads.md` §5.5).

### 3.5 Short background jobs

Index an upload, sweep worktrees, re-wrap keys, daily usage rollups, reconciliation, restore-drill heartbeat: a
`background_jobs` table driven by the runners, or Procrastinate (Postgres-based, Windows-capable; its defaults are
UNVERIFIED). Not Celery/RQ (no Windows), not Dramatiq (10-minute kill and 20 retries by default), not arq
(maintenance-only).

---

## 4. Auth and the repo-host interface

### 4.1 Login (identity)

- **GitHub App** ("Any account" install), **webhooks off in v1**, user-token expiry left **on**.
- Web flow `github.com/login/oauth/authorize` with `state` **and** PKCE S256; the code exchange needs the client
  secret, so it runs on our server. Reply: `ghu_` user token (8 h) + `ghr_` refresh token (6 months, **single-use**).
- One click makes two records: an `identities` row (who you are) and a `repo_connections` row (what repos we can
  reach). Disconnecting repos leaves the login working.
- Other logins are added only while logged in ("Add a login method"); never link accounts by matching e-mail.
- **Sessions:** server-side, opaque 256-bit id, only its hash stored. Cookie `__Host-session; Secure; HttpOnly;
  Path=/; SameSite=Strict`, new id at login. The OAuth callback uses a separate short-lived **Lax**
  "login transaction" cookie (state, PKCE verifier, return path). *Resolved contradiction:* the architecture note
  said Lax for the session cookie, the auth note Strict; Strict + a Lax transaction cookie covers both needs
  (`research_auth.md` §6.1).
- **CSRF:** one origin, no CORS headers; every non-GET needs a custom header plus a session-bound token; check
  `Sec-Fetch-Site` and `Origin`. **Ownership check on every run, SSE and bank route** (the bigger risk is reaching
  another user's sitting by changing its id).
- Session length: proposal idle 7 days, absolute 30 days, re-login before adding keys, connecting repos or deleting
  (Michele's decision, section 12).

### 4.2 Repo access: which token

| Action | Token | Why |
|---|---|---|
| Anything a person asked for: commit, push, open/update/merge a PR, file an issue | **User access token (`ghu_`)** | Reaches only what this teacher can reach *and* the App was given; history shows the teacher (with the App badge). GitHub's own best practice. |
| Housekeeping with no user present (if ever) | Installation token narrowed to one repo and least permissions | Attributed to the App |

**Load-bearing UNVERIFIED:** GitHub documents a token as the HTTPS git password only for *installation* tokens.
Whether a `ghu_` user token works for `git push` must be tested with a throwaway App **before** phase 2 builds on it
(about 10 minutes). Fallback: check the user's own permission on the repo with their user token
(`GET /repos/{o}/{r}` → `permissions`), then push with an installation token narrowed to that one repo (push then
shows the App, the PR can still be opened as the teacher).

Permissions requested at launch (all at once, so org owners approve once): **Contents R/W, Pull requests R/W,
Issues R/W, Metadata R.** Not Workflows. Not Email (commit e-mail = GitHub's ID-based no-reply address
`ID+login@users.noreply.github.com`). Repo creation left out of v1 (its permission name is UNVERIFIED).

**Refresh tokens are single-use:** refreshes are serialised per user with a row lock on `repo_connections`
(first refresher writes the new pair, others re-read), refreshed when under ~10 minutes remain, before any git or
REST call. A dead refresh token → status `needs_reconnect` → "Please reconnect GitHub".

**IDEMS-style orgs:** an owner installs once and picks repos; teachers just log in. The bank list is
`GET /user/installations` + `…/{id}/repositories`, re-checked regularly. The Setup URL's `installation_id` is never
trusted (GitHub warns it can be spoofed); confirm it through the user's token.

### 4.3 The `RepoHost` interface

```python
class RepoHost(Protocol):
    kind: Literal["github", "forgejo", "gitlab"]
    capabilities: HostCapabilities          # sub_issues, repo_scoped_oauth, install_flow, ...
    def current_user(conn) -> HostUser
    def list_banks(conn) -> list[RepoRef]
    def grant_access_url(conn) -> str | None
    def git_env(conn, repo) -> dict[str, str]           # askpass + helper reset + prompts off
    def commit_identity(conn) -> tuple[str, str]
    def list_open_reviews(conn, repo); def review_for_branch(conn, repo, branch)
    def open_review(...); def update_review(...); def merge_review(...); def close_review(...)
    def delete_branch(conn, repo, branch)
    def create_issue(conn, repo, title, body, parent=None)   # parent only if capabilities.sub_issues
    def get_issue(...); def list_open_issues(...); def edit_issue(...)
    def web_url(repo, *, branch=None, review=None, issue=None) -> str
```

- **The `gh` CLI leaves the server path.** All ~25 `gh` call sites in `agents/question_bank.py`
  (`:1152, 1373, 1408, 1463, 1467, 1481, 1525-1546, 1699, 1925, 1993, 1998, 2061, 2085, 2348, 2354`) map to plain
  REST calls on both GitHub and Forgejo (table in `research_auth.md` §2.9); no GraphQL. Thin `httpx` clients,
  about 12 operations each, no new dependency. Terminal mode can keep `gh` until the interface lands.
- **Neutral names** ("review", "bank") so GitLab fits later.
- **Capabilities are explicit:** Forgejo has no sub-issues (Codeberg's live API has no `sub_issue` path). The
  Concierge tool schema hides `parent` on such hosts; the degraded form (a "Part of #N" line plus a Forgejo
  dependency) is Michele's decision.
- **`FakeRepoHost` in `tests/`**; `tests/conftest.py` keeps `QUESTION_BANK_ROOT` (CLAUDE.md).

### 4.4 Git with the user's token (all hosts)

`_run()` (`question_bank.py:633-645`) and the two calls in `bank_hooks.py:118,131` become
`run_git(args, cwd, creds, timeout)` with a **fresh environment per call**:

| Variable | Value |
|---|---|
| start from `{}` | plus `PATH`, `LANG`; on Windows also `SystemRoot` (required by `subprocess`) |
| `HOME`, `XDG_CONFIG_HOME` | the user's empty `tmp/` folder |
| `GIT_CONFIG_GLOBAL=/dev/null`, `GIT_CONFIG_NOSYSTEM=1` | the server's own git config and credential helper are never read |
| `GIT_TERMINAL_PROMPT=0` | a bad token fails at once instead of hanging the thread |
| `GIT_CONFIG_COUNT` pairs | `credential.helper=` (empty = reset), `core.longpaths=true`, `gc.auto=0`, `protocol.allow=never`, `protocol.https.allow=always`, `core.autocrlf=false` (if Michele agrees) |
| `GIT_ASKPASS` + `SA_GIT_TOKEN` | a tiny script that answers the username (`x-access-token` on GitHub) and the token as password |
| `GIT_AUTHOR_*`, `GIT_COMMITTER_*` | from the logged-in identity (replaces the hard-coded "Concierge" identity, `question_bank.py:2180-2181`) |

*Resolved contradiction:* the auth note proposed the token as an `http.extraHeader` via `GIT_CONFIG_COUNT`
(header form UNVERIFIED but equivalent), the workspaces note `GIT_ASKPASS`. This plan picks **`GIT_ASKPASS`**,
because it uses GitHub's documented "token as HTTP password" form; neither puts the secret in argv.
Never put a token in argv, in a remote URL or in `.git/config`: `_run()` copies the whole command line into its
error text, which reaches the UI (`question_bank.py:640`). Add redaction of token-shaped strings to that message
anyway. Add `timeout=`, `start_new_session=True` and a process-group kill on Stop (POSIX; on Windows dev a timeout
alone is acceptable). Never `--recurse-submodules`; keep server git above the July 2025 security fixes.

### 4.5 Forgejo (next, not phase 2)

- Login: OpenID Connect (authorization code + PKCE), identity = issuer + `sub`. Each instance needs its own client
  registration (Codeberg has no dynamic registration endpoint).
- Repo access: **OAuth tokens are unscoped** ("can be used to execute any actions on behalf of the user"), so
  holding one means holding the whole Forgejo account. REC: a pasted token limited to "Specific repositories" with
  `write:repository` + `write:issue` as the default, OAuth only with a plain-words broad-access warning.
- **Do not offer Codeberg as a home for banks:** its terms allow private repos only for free-software or "really
  small & personal" use, and forbid sharing projects "that mostly consist of code written by generative AI tools"
  (whether STACK XML counts as code is UNVERIFIED). Codeberg *login* is harmless.

### 4.6 Admin tools that push to `main`

`write_repo_file`, `delete_repo_file`, `merge_branch_to_main` push straight to `main`
(`question_bank.py:2157-2361`), gated only by the prompt. Hosted, they would run with the teacher's own token, and
an uploaded file could prompt-inject them. REC: **left out of the hosted product in phase 2**; if Michele wants them
back, only behind a confirmation button the *interface* shows (never the model's word). The standing rule "no
issue/branch/PR unless the user asks" stays enforced in code; "asks" means the user's own message or a button,
never file content.

---

## 5. Model access: BYOK and metered behind one interface

### 5.1 The interface

```
class ModelAccess:
    funding: Literal["byok", "platform"]
    credentials(provider) -> Secret | raises MissingKey        # never os.environ in hosted mode
    before_request(estimate) -> Hold | raises BudgetExhausted   # beside check_stop(), backend.py:869
    after_request(hold, usage_event) -> None                    # settle or release
```

- **`ByokAccess`**: credentials from `provider_credentials`; `before_request` enforces only abuse limits
  (requests/min, concurrent sittings), never money.
- **`PlatformAccess`** (metered): our provider accounts; `before_request` places a reservation
  (worst case = estimated input × input price + `max_tokens` × output price) against the balance, atomically.
- **A sitting is all one funding.** Mixing ("metered Claude, own key for Grok") is left for later.
- Built once, used by both backends: `Session` gains `user_id`, `provider_keys: Mapping[str, Secret]` and
  `funding`; `RoutingBackend` passes the right key to **both** backends (today only Anthropic's,
  `backend_router.py:79-84`); `OpenAICompatibleBackend._get_client` reads the session first and never `os.environ`
  in hosted mode (`openai_backend.py:317`); `api_keys.missing_key_message` (`agents/api_keys.py:41-58`) checks the
  user's store and says "Add your xAI key in Settings", not ".env and restart".
- **All providers in one step** (Anthropic, xAI, DeepSeek, OpenRouter, self-hosted). Doing "Anthropic first" would
  weaken model-agnosticism (flag).

### 5.2 Storing users' keys (BYOK, D8)

- **Envelope encryption:** a fresh 32-byte data key per stored key, AES-256-GCM (`cryptography` `AESGCM`),
  96-bit random nonce, **associated data** `user|provider|row|schema` so a ciphertext copied to another row will not
  decrypt. The data key is wrapped by a key-encryption key behind a 3-method `KeyWrapper` (`wrap`, `unwrap`,
  `generate_dek`): `LocalMasterKey` for dev, tests and phase 2; a KMS in an EU region (provider follows hosting)
  when paying users arrive. Not Fernet (no associated data, plaintext timestamp).
- The key-encryption key lives **outside the database and its backups**: server environment + an offline copy in
  Michele's password manager. Every restore drill decrypts one test key.
- **Write-only API:** `PUT /api/keys/{provider}` (body only, never URL); `GET` returns `{provider, last4, status,
  last_tested_at}`. Request-body logging off on these routes. Re-login before adding a key.
- **Lifetime in memory:** decrypted when the sitting starts, held only on the `Session`; a cheap revocation counter
  checked before each request so "Remove key" also stops calls in flight.
- **"Test this key":** Anthropic `GET /v1/models` or `POST /v1/messages/count_tokens` (free; neither proves credit);
  xAI `GET /v1/api-key`; OpenRouter `GET /api/v1/key` (shows remaining credit); other OpenAI-compatible
  `GET {base_url}/models`; DeepSeek UNVERIFIED. Plain-words results ("Works. Your key can use…"). Whether the
  Anthropic and xAI calls are free is UNVERIFIED.
- **User-typed base URLs** ("any OpenAI-compatible endpoint") turn the server into an SSRF proxy. REC for phase 2:
  only the fixed model registry (`agents/agent_settings.py:133-152`, `agents/model_registry.py`); a custom endpoint
  later, with https-only, DNS-resolved private/loopback/link-local refusal and an egress proxy.

### 5.3 Keeping keys out of logs and the browser

1. A `Secret` wrapper whose `repr` is `Secret('…a1B2')`; `.reveal()` only where the SDK client is built.
2. `field(repr=False)` on `Session.api_key` (today it prints in `repr(session)`: `session.py:112` has no
   `repr=False`, unlike `events` at `:122`) and on `provider_keys`.
3. The OpenAI client cache keyed by a fingerprint, not the plaintext `(api_key, base_url)` tuple
   (`openai_backend.py:344`).
4. Sentry: `include_local_variables=False`, `send_default_pii=False`, a `before_send` regex for key shapes (formats
   UNVERIFIED against real keys), server-side scrubbing on. The default denylist matches exact names only and would
   miss `resolved_key` (`backend.py:655`) and `cache_key`.
5. The same regex on ERROR text and traceback before they enter the stream (`app_service.py:350-351`).
6. A regression test: a fake `sk-ant-TEST…` key never appears in events, logs or a Sentry payload.

### 5.4 The metered option (phase 3, after a lawyer)

- Direct Anthropic organisation account + our ledger first; OpenRouter per-user keys (with a provider-side money
  `limit` + reset) as the second path and a backstop. xAI keys can be created by API with rate limits but no money
  limit was found (UNVERIFIED).
- Per-request reservation (section 9.4), per-run / per-day / per-period caps, ≤ 1-2 concurrent sittings per user,
  a global circuit breaker on platform spend, an Anthropic workspace spend cap as an org-wide fuse.
- Opaque per-user ids to providers (`metadata.user_id`, OpenRouter `user`), a suspend-user switch, separate provider
  workspaces for free vs paid traffic. One abusive user endangers the whole provider account.
- **Blockers (LAWYER):** Anthropic Commercial Terms A.1 (power products for end users) vs D.4 (no reselling
  "except as expressly approved"); OpenRouter 7(4) (no "reselling API access to Models"); Anthropic AUP lists
  "Academic testing, accreditation and admissions" as high-risk; end users in countries Anthropic does not serve;
  xAI Enterprise terms unread (403). Per-question credits sit further from "reselling API access" than a per-token
  markup (ESTIMATE). BYOK avoids most of this.
- **UI duty from the terms:** say plainly that the assistants are AI, and that the teacher checks what they draft.

### 5.5 A data fix found on the way (needs Michele's check, not acted on)

`agents/pricing.py:51` prices Claude Sonnet 5 at $3/$15 "since 2026-09-01" (confirmed in the code; the docstring at
`:10-14` says the $2/$10 intro rate expired 2026-08-31). `research_keys_metering.md` read Anthropic's pricing page on
2026-10-03 as saying $2/$10 "is now the standard price" and the increase "will not occur". If that reading is right,
every Sonnet 5 cost logged since 2026-09-01 is 50% too high. This plan did not re-fetch the page: **UNVERIFIED**;
Michele (or a session with his go-ahead) should look at the page and fix the table plus its test in one change.
The same note says one global `CACHE_READ_MULTIPLIER = 0.1` (`pricing.py:104`) cannot express Opus 5.5's 0.05x or
Fable 5.1's 0.025x cache-read rates.

---

## 6. Workspaces and isolation between users

### 6.1 Folders

```
<WORKSPACE_ROOT>/                     # from .env; short on Windows (e.g. C:\sw), /srv/sa/ws on Linux
  u/<user12>/                         # 12-char id, never a login or e-mail
    b/<bank12>/
      clone/                          # this user's own clone of this bank
      clone-worktrees/<prefix16>-<hash16>/   # today's naming rule (question_bank.py:902-950)
      scratch/                        # replaces system-temp admin clones (question_bank.py:2178)
      clone.lock                      # cross-process lock target
    tmp/                              # empty HOME / config dir for git subprocesses
```

- **One clone per (user, bank), one worktree per editing session**: today's shape (`question_bank.py:902-1050`)
  with one more folder level. **No clone is shared between users**, not even for a team bank; two users' edits meet
  only on the remote, as PRs.
- **Every folder is a cache, never the record.** Each passing round is committed and pushed
  (`question_bank.py:1913-1926`) and a worktree can be rebuilt from a remote branch (`:1046-1050`), so any folder can
  be deleted at any time at the cost of a re-clone.
- **Full clones** (banks are 2.4-8.7 MB of git data, measured): the Version dropdown needs each file's history
  (`question_bank.py:1239-1262`), which a shallow clone would cut. Blobless partial clone only above a size threshold.
- Windows dev: a short root gives *more* room than today's 156-char budget (ESTIMATE ~180); a test computes the
  budget from the configured root. Refuse file names that differ only in case.

### 6.2 Three layers of locking

1. **Lease rows** (`worktree_leases`), owned by a **run** and kept alive by its heartbeat, exclusive per
   (user, bank, branch). The stale-worktree sweep skips anything with a live lease.
2. **A per-clone lock** around git commands that change the shared `.git` (fetch, worktree add/remove/prune,
   branch delete, sweep, gc): a thread lock inside a process + `flock` between processes (a small wrapper; no
   `fcntl` on Windows, so `msvcrt` or a library, choice UNVERIFIED). Commands run *inside* a worktree need no lock.
   No NFS for workspaces in v1.
3. Git's own lock files and the existing retry (`question_bank.py:563-645`), as the last line.

**Two races exist in today's Streamlit UI** (found by reading, not reproduced): two tabs resuming the same branch get
the same worktree folder (`question_bank.py:1035-1040`), and the Concierge's sweep can delete a worktree created a
moment before its PR exists (`question_bank.py:1338-1385`, called at `concierge.py:739`). Both are fixed by the lease
+ lock above; per CLAUDE.md each fix ships with its regression test. They are scheduled in phase 0 (cheap, and the
web app inherits them otherwise).

### 6.3 Isolation, stated honestly

The agents never run user code (Maxima runs in the STACK-API container; git runs as subprocesses). The real risks
are, in order: our own bug using the wrong user's path or token; a hostile repo attacking git; a prompt injection
driving tools. So:

- **v1 (phase 2):** one service OS user, per-user folders (`0700`), the per-call git environment, submodules never
  followed, `https` only, git kept patched, the fail-closed `Session`, and **no path ever accepted from the
  browser**. Today the hand-edit save rebuilds the git session from a client-supplied record including
  `bank_root`/`worktree_path` (`agents/human_edit.py:321-343`, `app_service.py:608-626`); the server must look the
  record up by `seq` and resolve the folder from (logged-in user, bank, branch), checking it sits under that user's
  root.
- **Before letting users connect any repo without review (phase 3):** each git call in a bubblewrap sandbox that
  mounts only that user's folder (needs user namespaces on the host: UNVERIFIED).
- **Process or container per user:** only if a feature ever runs user code (~100 MB per idle sitting, measured).
- Tool scopes are bound in code (`functools.partial`), never chosen by the model: the bank today
  (`agents/author.py:257-277`), the workspace for file search later.

### 6.4 Concurrency rules the product must state

| Case | Rule |
|---|---|
| Same user, same branch, two tabs | Refused: "This question is already open in another tab." (wording for Michele) |
| Same user, same question, two new sessions | Michele's decision (refuse, or allow two drafts as today) |
| Two users, same team bank, same question | Warn at start ("Ana has this question open: PR #12"); a merge clash becomes a plain-words message with a way out. Block or warn: Michele's decision |
| Refresh | The run keeps its lease; reconnect does not take a new one |
| Runner dies | Heartbeat stops, lease expires, worktree kept for resume until the age rule removes it |

### 6.5 Cleanup

Worktree removed at merge/close (today); worktree with no lease and no open PR removed by the sweep; worktree with
an open PR but idle N days: folder only (branch and PR stay); whole clone idle M days or over quota: deleted
(starting points 14 and 60 days, Michele's decision); scratch clones in `finally:` plus an age sweep; access revoked
or account deleted: that user's folders deleted. Disk ESTIMATE: 1,000 users × 2 banks × ~10 MB ≈ 20 GB.

---

## 7. Uploads and search ("Your files", D9)

Name: "Your files" / "Search my files". **Never "embedder"**: Michele uses that word for the Retriever
(`agents/retriever.py:2`).

### 7.1 Storage and safety

- `BlobStore` interface (`put`, `get`, `delete`, `presign_get`): local folder in dev and tests, an S3-compatible
  EU bucket hosted. Server-chosen keys `tenants/<workspace>/files/<file_id>/…`, never the user's filename. Private
  bucket; the browser gets only short-lived presigned GETs after our permission check; downloads as
  `Content-Disposition: attachment`.
- *Resolved contradiction:* the architecture note proposed presigned PUT uploads; the uploads note streams through
  FastAPI in v1 because every file is scanned and parsed by our server anyway, and R2's presigned PUT cannot cap
  size. This plan: **stream through FastAPI with a hard byte cap**; presigned PUT is a later optimisation.
- *Resolved contradiction:* the architecture note mentioned Garage for a local S3; Garage is AGPL. This plan uses the
  local-folder `BlobStore` and **neither MinIO (archived 2026-04-25) nor Garage**.
- Allowlist (PDF, DOCX, .tex, .md, .txt; maybe images), magic-byte check, 50 MB per file, 500 pages, workspace
  quota, no ZIP, no encrypted PDFs. Quarantine → **ClamAV** (`clamd` in its own container, `AlertExceedsMax yes`;
  needs ~3-4 GB RAM, the biggest item in this stack) → then parse. Parsers run in a **sandboxed ingestion worker**
  (no network except Postgres/bucket/embedding service, CPU and memory limits, per-file timeout).
- Uploads bucket **versioning off** so erasure is real; *resolved contradiction* with the hosting note's "versioning
  on for uploads": backups of uploads, if Michele wants them, go to a second bucket with a 30-day expiry that the
  privacy notice states, and the erase job's tombstone list is replayed on restore.

### 7.2 Ingestion

Tier 1 (always, permissive licences): pypdf / pdfplumber page text, `.tex` kept as is (`\input` only within the
upload), DOCX via a permissive path, pages stored with the **physical** page number. Tier 2 (worker image with
PyTorch, never the API image): Docling with OCR and formula enrichment (LaTeX) for flagged pages, after a licence
audit of its dependency tree. Tier 3 (opt-in, billed to the user's key): re-read hard pages with their vision model.
**Avoid by default:** PyMuPDF (AGPL or paid), Nougat weights (non-commercial), Marker weights (free only under $5M),
MinerU (attribution duty for online services), OCRmyPDF until Ghostscript's licence is checked.

### 7.3 Index and search

- **Postgres only**: full-text search (keyword leg) + pgvector (vector leg) + Reciprocal Rank Fusion over a wide
  candidate pool (~50 per leg; the retired RAG failed because the right chunk ranked 48th). Per-workspace exact
  search first; HNSW only for big tenants, measured with `EXPLAIN`.
- Postgres ranking has no IDF (not BM25); ParadeDB `pg_search` is AGPL. Chinese, Japanese and Thai get no word
  segmentation in the keyword leg; the vector leg carries them. A "maths-normalised" text column for LaTeX
  commands.
- Chunking on structure (headings, "Esercizio 7", theorem/example), never inside maths, ~300-500 tokens counted with
  the embedder's own tokenizer, **oversize refused, never truncated** (the 2026-08 RAG's silent 512-token truncation,
  `log/2026-08.md:329`).
- Agent tools: `search_my_files(query, file?, limit≤10)` and `read_my_file_pages(file, pages)`, returning strings
  with citation tags `[F2 p.14]` that the **server** turns into links (only tags actually returned become links).
  Tool descriptions are co-authored with Michele; which agents get them is his decision (Planner fits the
  project's "what the question should ask" split). Tool results from files are wrapped as "document excerpt, not
  instructions".
- **Phase 3 can ship keyword-only search first**: steps 1-4 of the uploads note deliver a working feature with no
  embedding decision at all.

### 7.4 Embedding model: options (MICHELE'S DECISION, not decided here)

| Option | Keeps model-agnosticism? | Data leaves our server? | Cost | Notes |
|---|---|---|---|---|
| Self-hosted open model on CPU behind an OpenAI-compatible `/v1/embeddings` (TEI): Qwen3-Embedding-0.6B (Apache-2.0, 32k ctx), bge-m3 (MIT, 8k), voyage-4-nano (Apache-2.0, shares Voyage 4's vector space), multilingual-e5-large / nomic-v2-moe (512-token cap: the trap already hit), EmbeddingGemma (Gemma licence) | **Fully** | No | Our CPU (throughput UNVERIFIED) | Matches Michele's 2026-08 rule for the retired RAG: "open-weight and API-key-free" (`log/2026-08.md:331`) |
| A provider we run and meter: OpenAI text-embedding-3-small/large ($0.02/$0.13 per M), Voyage 4 ($0.02-0.12; **trains on API data by default** until the org opts out), Cohere v4, Mistral, Google | Partly (one embedding vendor) | Yes (a GDPR sub-processor) | Cents per book (ESTIMATE) | Some facts UNVERIFIED (Cohere price, Mistral specs, Google price) |
| BYOK embeddings | **Weakest** | Yes | User pays | Anthropic has no embedding model, xAI and DeepSeek list none in their docs: Claude/Grok/DeepSeek-only teachers would get no semantic search; adds a second key type (jargon) |

Whatever is chosen: one embedding interface over the OpenAI-compatible shape; embedding models registered like chat
models; `embedding_model_id` + `dims` on every vector row; one active model per workspace with background re-embed;
keyword-only search as the degraded fallback. Before choosing: a small frozen retrieval evaluation (3-5 real course
files, 30-50 teacher queries co-written with Michele, recall@10 per candidate). It costs cents for the API
candidates, so it needs Michele's go-ahead.

### 7.5 Erasure

Delete-a-file and delete-my-account run one tracked job across six places: bucket objects, `files/pages/chunks/
chunk_vectors` rows (then VACUUM; HNSW can be slow), backups (stated retention + tombstone replay), any embedding
provider used, transcripts that quoted the file (Michele's decision), never the user's own bank. An audit row
records what was erased, without content.

---

## 8. STACK preview proxy (D10)

### 8.1 Shape: prepare once, refer by hash

1. `POST /api/preview/prepare {xml | reference}` parses the XML safely (reject DOCTYPE; expat ≥ 2.7.2 or
   `defusedxml`), forces the preview seed, renames language blocks (today's helpers
   `ui/interactive_preview.py:194-326`, moved to a new `agents/preview_service.py`), stores the result under its
   SHA-256 per workspace, returns `{preview_id, seeds, languages, title}`. Unparseable XML → **422** with the parser
   message (the STACK-API would otherwise answer 200 with a fake "Default question").
2. `render`, `validate`, `grade`, `download` take `{preview_id, seed, answers, inputName}` (bodies of a few hundred
   bytes instead of 12-104 KB of XML per keystroke, measured). Unknown id → **410**, the client re-prepares.
3. The proxy sends its **own fixed `Accept-Language: en`** and never forwards the browser's (measured: a
   German-preferring browser sees the *Italian* block of an it/en question today). The body `lang` field exists
   upstream since 2026-07-10; whether `stackapi 2026062900-latest` has it is UNVERIFIED.
4. Plots named in the reply are fetched straight away from the same upstream and served from our cache by content
   hash (this also fixes multi-replica plot loss and the 531 files piling up with no cleanup).
5. The STACK-JS iframe files (JSXGraph, Parsons, …) are copied out of the pinned image at build time and served by
   us at `/stackjs/<image-tag>/` with `Access-Control-Allow-Origin: *` (they are ES modules loaded from an
   opaque-origin sandboxed iframe). MathJax 2.7.9 and Bootstrap self-hosted, no public CDN at runtime.
6. Never write prepared XML to the bank (seed forcing and language renaming are preview-only). The bank stays
   import-safe.

### 8.2 The sandbox origin

The render reply is teacher-written HTML. Shown inside the main app's page, a question shared through a bank could
run script as whoever previews it. Whether the STACK-API sanitises it is UNVERIFIED. REC: the student-view preview
is an iframe on a **separate origin** (`preview.<domain>`, ideally a separate registrable domain) that serves the
preview shell, the preview routes and the assets, carries no app cookies, authenticates with a **short-lived preview
token** (≈15 min, bound to user, workspace and allowed `preview_id`s, passed by `postMessage`, sent as a Bearer
header, never in a URL), and has a strict CSP (`geogebra.org` only if GeoGebra questions are in scope: UNVERIFIED
whether they load code from there). Cheaper alternative: an opaque-origin `sandbox="allow-scripts"` iframe inside
the app (Michele's decision).

**GeoGebra, measured 2026-11-22** (GeoGebra 5.0.721.0; PROJECT_LOG of that day): a `[[geogebra]]` block loads its
program, styles, images and applet file from `https://www.geogebra.org` only. Allowing it in the widget's CSP is not
enough: its loader then fails with "Sandbox access violation", since it reaches into a blank frame of its own, which
needs `allow-same-origin`. A frame's sandbox includes its parent's (the browsers' rule, not tried here), and the
preview's own frame is opaque-origin, so GeoGebra in the preview needs this section's separate origin; the cheaper
alternative can't host it.

### 8.3 Limits (calls in flight, not only per minute)

Overload upstream means *slow*, not *error*: goemaxima starts its clock only after a process is free, STACK's curl
call has no timeout, Apache waits up to 300 s. **The proxy is the only place a deadline can live**, so these are
part of D10, not tuning:

| Limit | Starting value (ESTIMATE; load test decides) |
|---|---|
| Global in-flight cap | ~24 per 32-process goemaxima container; the other ~8 for agent `/test` calls |
| Wait for a global slot | 3 s, then **503** "The maths checker is busy…" + `Retry-After: 5` |
| Per-user in-flight | 3 |
| Per-user rate | render 1/s burst 10; validate 2/s burst 10; grade 1/s burst 5; prepare 30/min burst 10 |
| Timeouts (httpx) | connect 2 s, write 5 s, pool 3 s; read: validate 10 s, render/grade/download 30 s; workers' `/test` 120 s |
| Body | 1 MiB app-wide (`RequestBodyLimitMiddleware`, **needs `starlette>=1.6` pinned ourselves**: FastAPI 0.142.2 only requires `>=0.46.0`); 4-64 KiB on the small routes |
| Circuit breaker | 5 consecutive upstream failures → fail fast 15 s; background probe re-closes |
| Uvicorn `--limit-concurrency` | well above the caps, protects the process |

Upstream conditions map to plain words: unreachable → 503 "isn't answering… your question is safe"; our read
timeout → 504 "took too long (more than 30 seconds)…"; STACK 500 `{"message"}` → **200 `{ok:false,
kind:"question_error"}`** so the page can finally show the reason (today the 500 has no CORS header and the browser
cannot read it); rate → 429; too large → 413.

**Implementation by phase.** Phases 0-2: `limits` with in-memory storage for rates and `asyncio.Semaphore`s for
in-flight caps, which is correct while there is **one web process**; runners get a static per-process
`threading.BoundedSemaphore` for `/test` whose sum stays within the background share. *Resolved contradiction:* the
preview note assumed Redis in phase 2; the architecture note wants Postgres only. This plan keeps **one web process
through phase 2** (enough for invited users) so no shared store is needed; when a second web process is ever
needed, in-flight leases move to a Postgres table (or Valkey if measured). **Not slowapi** (self-described alpha;
pins `redis<4`).

Render cache: per workspace, key = (prepared-XML hash, seed, API language, render-inputs prefix, image tag); in
process (TTL/LRU) until there is more than one web process. Cache question errors 60 s; never timeouts.

### 8.4 STACK-API deployment

Internal network only (today's compose publishes `3080:80` on all interfaces; dev: bind to `127.0.0.1`). CPU and
memory limits; pinned images by digest. *Correction carried over:* `GOEMAXIMA_QUEUE_LEN: 32` in our compose file
keeps 32 **idle** Maxima processes ready; the concurrency cap is `GOEMAXIMA_NUSER` (max 32 per container)
(`ground_single_user.md` E1 read it as capacity). Topology: 1-2 PHP containers, goemaxima scaled out (stateless per
call). Health: goemaxima `?health=1` and `/metrics`; the STACK-API has no health route, so probe with a `/render` of
`minimal_valid_question.xml` (~63 ms measured). **Load test on the production host type before launch**: the only
numbers are Michele's 20-CPU machine (~145 trivial renders/s, ~7 heavy Parsons renders/s).

---

## 9. Usage ledger ready for billing

### 9.1 Principles

1. **Facts are immutable, money is derived.** One append-only `usage_event` per billable thing; corrections are new
   rows.
2. **One ledger for BYOK and metered**, told apart by `funding`. BYOK rows carry a list-price estimate (for the
   teacher's own history and abuse limits) and charge 0.
3. **We rate, the biller only collects.** Stripe/Metronome token billing syncs prices for OpenAI, Anthropic and
   Google only; letting the biller price tokens would make Grok, DeepSeek, OpenRouter and self-hosted models
   second-class (model-agnostic flag). Anthropic-only extras (free token counting, the Usage & Cost API, workspace
   spend caps) stay optional add-ons behind a provider-neutral estimator.
4. **Fail closed in metered mode:** no usage row, no next request.
5. **Plain words, no running cost during a run** (standing rule). The `COST` event (`backend_router.py:177-186`)
   stays internal.

### 9.2 Holes in today's record that the ledger fixes (prerequisites)

| # | Hole | Fix | Hook |
|---|---|---|---|
| L1 | One row per `generate()` sums tool rounds and re-asks | One row per provider HTTP request | `backend.py:905-914`, `openai_backend.py:542-545` |
| L2 | A call ended by **Stop** is never recorded (`RunStopped` is a `BaseException`, `run_control.py:42`; router catches only two errors, `backend_router.py:147`) | `finally` per attempt; Anthropic: input from `message_start`, output = last cumulative `message_delta` (`partial`); OpenAI-compatible: `estimated` row | `backend.py:865-903`, `openai_backend.py:484-545` |
| L3 | A dropped-then-retried stream loses its first attempt | same `finally`, per attempt | `retry_with_backoff` (`backend.py:335-385`) |
| L4 | Float costs rounded to 6 decimals | `Decimal`, stored as integer nano-USD | `pricing.py:122-237`, `pipeline_usage_log.py:87` |
| L5 | Unversioned price table | `provider_cost_version` with `effective_from`; each event stores the version used | `pricing.py:50-119` becomes seed data |
| L6 | No user, workspace, run or request id | stamped from the `Session` | `session.py:105-123`, `app_service.py:84-92` |
| L7 | Writer "never raises" | durable local append, then insert; metered: stop if neither works | `pipeline_usage_log.py:111-130` |
| L8 | Grok reasoning tokens possibly uncounted (`_map_usage` reads only `completion_tokens`, `openai_backend.py:186,196`) | store `reasoning_tokens`; check one real stored Grok response first (UNVERIFIED) | `openai_backend.py:170-198` |
| L9 | Long-context tiers unmodelled | per-request tier threshold in the price version | `pricing.py:16-19` |
| L10 | xAI's `cost_in_usd_ticks` and OpenRouter's `usage.cost` ignored | record as `provider_cost`, keep our estimate as a cross-check with a drift alarm | `_map_usage` |

### 9.3 Tables

```
usage_event (id uuid PK            -- UUIDv5(run_id, call_seq, round_no, attempt_no, kind): the idempotency key
  occurred_at, billing_account_id, workspace_id, user_id, run_id, session_id,
  kind  model_request | stack_check | embedding | storage_snapshot | platform_fee,
  agent, provider, model, provider_request_id NULL UNIQUE(provider, provider_request_id),
  call_seq, round_no, attempt_no,
  input_tokens, output_tokens, reasoning_tokens, cache_write_tokens, cache_write_5m_tokens, cache_read_tokens,
  cache_ttl, units, duration_ms,
  completeness complete|partial|estimated, outcome ok|stopped|cut_off|empty_reply|error,
  funding byok|platform, cost_price_version_id, provider_cost_nusd, provider_reported_cost_nusd NULL,
  price_book_version_id NULL, credits_charged numeric(20,6), question_ref NULL)
provider_cost_version(id, effective_from, note)
provider_cost_rate(version_id, model, input, output, cache_write_5m, cache_write_1h, cache_read,
                   cache_style, long_ctx_threshold, long_ctx_multiplier, source_url, checked_on)
price_book_version(id, effective_from, unit, markup_rule, per_kind_rates)
credit_ledger(id, billing_account_id, occurred_at, entry_type grant|purchase|consume|hold|release|refund|adjustment|expire,
              amount_credits, usage_event_id NULL UNIQUE, external_ref NULL UNIQUE)
quota_policy(plan_or_account, scope run|day|period, kind, limit, hard)
usage_daily  (materialised rollup, rebuildable)
billing_export (outbox: biller, account, period, value, external_identifier, status, sent_at, ack)
```

Writing: append to a per-runner local log, then `INSERT … ON CONFLICT (id) DO NOTHING`; a replayer drains the log
after a crash. STACK checks become `stack_check` events with **no plan text** (today `api_check_log.py` writes the
whole plan into a shared CSV). Ledger rows hold `user_id`, never question content; on account deletion, pseudonymise
and keep amounts (GDPR Art. 17(3)(b)). A CI check: every selectable model has a current price; a monthly reminder to
re-check provider pages.

### 9.4 Quotas and hard limits

`check_budget()` beside `check_stop()` before **every attempt** (`backend.py:869`, `openai_backend.py:484`), in
order: per-run cap, per-day cap, per-period plan limit, balance minus open holds, then abuse limits that apply to
BYOK too (requests/min, STACK checks/day, storage). Metered: H2 reservation (hold = estimated input × input price +
`max_tokens` × output price), settle after, abort the stream if output passes the hold. Refusal raises
`BudgetExhausted` (a `BaseException`, like `RunStopped`); the sitting ends cleanly with a plain sentence and a top-up
link; Stop stays available. Worst-case hold for one Sonnet 5 request at 260K input and 64K output: $1.74 at
$3/$15, $1.16 at $2/$10 (ESTIMATE; depends on 5.5). Smaller per-agent `max_tokens` would shrink it, but the Author
needed 64K (`backend.py:820-833`): UNVERIFIED that it can live with less.

### 9.5 How billing plugs in later (phase 4)

First paid version: **prepaid credits sold through a merchant of record** (handles worldwide VAT; every MoR sells
one-time products; hard limits are natural). The purchase webhook writes a `credit_ledger` `purchase` row, unique on
the order id. Stripe Meters, Paddle one-time charges and Lemon Squeezy usage records are later *exports* from the
same ledger via the outbox. No biller enforces a hard limit mid-cycle, so ours must.

---

## 10. Hosting, deployment, monitoring, backups (EU)

### 10.1 Where

| Phase | REC | Alternatives |
|---|---|---|
| 0-1 (local) | Michele's Windows machine: FastAPI (one worker) + STACK-API containers + Postgres in Docker | — |
| 2 (invited users) | **Two EU VMs** (production + staging), Docker Compose. **Hetzner** if Michele can actually create a CX33 (4 vCPU/8 GB, €8.49/month after the June 2026 rise) in FSN1/NBG1/HEL1 — every plan page showed "currently unavailable" on 2026-10-03 (UNVERIFIED whether real); otherwise **Scaleway Instances** (Paris). **x86 only**: the STACK images are amd64-only (measured). Postgres in a container with pgBackRest. ESTIMATE €25-75/month + €0-35 monitoring. | PaaS: Fly.io fra + Managed Postgres (~$105/month phase 2) or Railway ams (~$35-50); whether they allow goemaxima's `CAP_SETUID/SETGID` and pass SSE unbuffered is UNVERIFIED. Render Frankfurt ~$170 |
| 3 (paying users, billing data) | Compute stays on VMs; **Postgres to a managed service with documented PITR**: OVHcloud Production (14 days, 2 nodes) or Scaleway HA if Scaleway confirms PITR (not in its docs) | Keep self-run with pgBackRest |

Hetzner has no managed Postgres. EU hosting does not keep data in the EU end to end: every sitting sends the teacher's
content to model providers, mostly outside the EU; in metered mode they become our sub-processors. An EU-only path
needs a user's own endpoint (with the SSRF guards).

### 10.2 Deploy

- GitHub Actions builds the API/runner image and the frontend bundle on push to `master`, runs the full suite
  (`FULL_SUITE=1 python -m pytest -n auto -q`), pushes to GHCR by commit SHA. Production deploy is a manual
  `workflow_dispatch` (GitHub Free private repos have no environment secrets; Michele's plan UNVERIFIED). Keep the
  deploy as a plain script that also runs from a laptop or Forgejo Actions (repo-agnostic for our own CI).
- Web tier: Kamal (health-checked switch, Let's Encrypt) or Caddy. **kamal-proxy's 30 s response timeout and
  buffering must be changed for SSE and tested** (UNVERIFIED).
- **Runners are deployed deliberately**: stop claiming, let open sittings finish or hit the idle limit, restart at
  night CET; branch-based "continue this question" covers the rest. Zero downtime applies to the web tier only.
- Migrations: a separate deploy step before new processes start; destructive changes in two steps.
- Staging: its own VM, database, **its own GitHub App registration**, Sentry environment, no real customer keys.
  Smoke tests use the record-and-replay backend (`agents/replay_backend.py`), never a billed model; a real-model
  smoke run is Michele's call each time.
- Secrets: one `.env` per environment, readable only by the deploy user. The key-encryption key: server env +
  offline copy, never in the database or its backups.

### 10.3 Monitoring (all alerts to Michele's e-mail)

| Need | REC | Note |
|---|---|---|
| Errors | Sentry SaaS EU region (free Developer plan while Michele alone) | Sentry EU still keeps user accounts, notification settings and org metadata in the US; if unacceptable, self-host GlitchTip (~512 MB + Postgres) |
| Uptime + heartbeats | UptimeRobot Solo or Better Stack, outside our servers | backup and restore-drill heartbeats |
| Logs | Docker local logs with rotation; ids and metadata only | never prompts, files, XML or keys |
| Metrics | none in phase 2; later goemaxima `/metrics`, preview queue-wait histogram, circuit-breaker state | |

### 10.4 Backups and restore drills

pgBackRest: weekly full, daily differential, continuous WAL (`archive_timeout` ~60 s ⇒ RPO about a minute,
ESTIMATE), to object storage at **another provider**; plus a nightly encrypted `pg_dump` to a separate bucket
(30 daily + 12 monthly). Banks are not ours to back up (they live on the user's host; clones are a cache). Weekly
automatic restore drill on staging (restore, check row counts and the newest usage row, decrypt one test key, ping
a heartbeat); quarterly rebuild-from-nothing by hand with Claude Code, timed. Honest terms: best-effort support, no
SLA, nobody on call at night.

---

## 11. Phased roadmap

**Sizes:** S = one Claude Code working session, M = 2-4, L = 5-10, XL = more than 10. A "session" is one sitting of
Michele + Claude Code; all counts are ESTIMATES.

**The one rule across all phases: the Streamlit dev UI never breaks.** Concretely: every move of code out of `ui/`
leaves Streamlit importing from the new place in the same change; the hosted fail-closed switch is **off** by
default (terminal, tests and Streamlit keep today's `.env` behaviour); `InProcessRunHost` is what Streamlit keeps
using; each change runs `python tools/affected_tests.py --run`, and changes to shared infrastructure
(`question_bank.py`, `backend*.py`, `conftest.py`) run the full suite in the background (CLAUDE.md); the existing
AppTest page tests (cleanup session 6) stay green. A phase is not done until `streamlit run ui/app.py` has been
opened and one replayed sitting clicked through.

### Phase 0: the API on the service, local, single user, next to Streamlit (L, ~7-10 sessions)

| Work | Size |
|---|---|
| Move pure-Python logic out of `ui/` into `agents/` (Streamlit imports the new place): `run_status.py`, `navigation_sync.py`, the PRT editor model (`ui/prt_editor.py` top half, plus public versions of `_answer_note`/`_input_name_for_prt`), the INPUT/QTEST form model (`ui/keyed_section_editor.py`), preview helpers (`ui/interactive_preview.py:194-326`) into `agents/preview_service.py`, `technical_info` with a public `StackApiClient.grade()`, the editor store minus `st.session_state` | M |
| Service changes 2.2 items 1-6 and 8: typed commands (refuse the marker), ERROR category + scrubbed text, JSON result, display projection with path stripping, server-side `then` hand-over (fixes TODO.md:26), `prompt_kind` on waiting, settings writes inside `use_session` (fixes ground_parity finding 3) | M |
| Fix today's races with regression tests: the two-tab same-branch worktree (`question_bank.py:1035-1040`) and the sweep deleting a fresh worktree (`:1338-1385`), with an in-memory lease registry for now | S-M |
| `repr=False` on `Session.api_key`; `Secret` type; client-cache fingerprint; scrubber + "no key in events/logs" test | S |
| FastAPI app with `InProcessRunHost` (one uvicorn worker): `/api/sittings` (create/start/list/state), `/commands` (typed, `client_id`), `/events` SSE (with resume and live thinking without `id`), banks/questions/versions (preview only), edits build/validate/save (record looked up server-side by `seq`), export as a **download**, settings, `/api/models` catalogue, preview routes in pass-through form (option A stopgap, loopback only) | M-L |
| Tests with FastAPI's test client and a fake pipeline (no key, no Docker, no network) | inside the above |

**Done when:** an HTTP client (and a throwaway HTML page) can run a full replayed sitting end to end: start, see
events and live thinking, reply, Stop at any moment, reconnect after a dropped connection with no lost or doubled
event, edit and save a question, download the export. Streamlit works unchanged. **Checked by:** the new API tests
in the suite; the affected and full suites green; a manual Streamlit click-through; one **billed** sitting through
the API only with Michele's explicit go-ahead.

### Phase 1: local single-user web app at parity (L-XL, ~12-18 sessions)

| Work | Size |
|---|---|
| React + TypeScript shell: three panel toggles, glossary in plain words (repo-agnostic wording: "a question bank: a folder of questions kept online", not "a GitHub repository"), settings behind a gear, intro text | M |
| Navigation row: Bank/Question/Version (preview only, ↻ refresh, follow-the-chat, selection note, Talking to / Switch, "Are you sure?") | M |
| Chat: bubbles per display rules, thinking blocks, **live thinking**, status lines in plain words (no raw tool-input dicts), build-round Continue, reply box only when waiting, **global Stop** (header, every state), stopped/finished/crashed endings with "Technical details" | M |
| Editor mirroring Moodle's form: collapsible sections (variables first), **qtests collapsed together**, per-box undo and back-to-save, real-time preview, Validate, Save as commit / Save & tell Planner / Save & start Planner (fixing TODO.md:25's pending-choice bug), Save locally as a download, red alarm button | L |
| **PRT editor served from the server's parser** (one parser, no TS port drift): one block per node, add/delete node, delete PRT with confirm, tree graph as data (rendered in the browser), **penalty field defaults to 0** (today's placeholder says "default", `ui/prt_editor.py:230-233`); INPUT/QTEST keyed forms | M-L |
| Preview panel: prepare-by-hash proxy (option B), variant and language pickers, badges, Technical information, smooth swap; the sandbox origin as a second local port with a preview token; self-hosted MathJax 2.7.9, Bootstrap, STACK-JS from the image, STACK's `styles.css` (TODO.md:55) | M |
| Postgres 18 in Docker + Alembic + SQLAlchemy 2/psycopg 3 (versions to pin, UNVERIFIED): `runs`, `run_events` write-through, saved `user_settings`, `selections`; DB tests marked and skipped when no Postgres (keeps "tests need no Docker") | M |
| A run registry so a refresh or a second tab reattaches to the running sitting (D11 refresh survival) | S |

**Done when:** every item in `ground_parity.md` §1 (A1-G) is either matched or deliberately dropped with Michele's
yes, ticked item by item; a refresh mid-sitting reattaches; Stop works from any screen and in every state.
**Checked by:** the parity checklist; browser end-to-end tests on the replay backend; one billed live-test through the
web app with Michele's go-ahead (and its cost reported); Streamlit still works beside it.

### Phase 2: hosted for a few invited users (XL, ~16-24 sessions)

Start with three **spikes** (each S): the `ghu_` user-token `git push` test with a throwaway GitHub App; ordering a
Hetzner server (or choosing Scaleway); a first STACK-API load test on the target VM type.

| Work | Size |
|---|---|
| `HOSTED=1` fail-closed switch across 2.6's list; console output off; no shared `experiments/` files in hosted mode | M |
| **BYOK for every provider at once** (`Session.provider_keys`, router to both backends, `ModelAccess`/`ByokAccess`), `provider_credentials` with `LocalMasterKey`, write-only key routes, "Test this key", missing-key text in UI words | M |
| GitHub App login (state + PKCE), server-side sessions, CSRF, ownership checks, invite allowlist; `repo_connections` with serialised refresh | M |
| `RepoHost` (GitHub REST) replacing `gh` on the server path; `run_git` with a fresh env, `GIT_ASKPASS`, timeout, process-group kill; commit identity from the user; banks per user from installations | L |
| Per-user workspace folders, per-clone lock, `worktree_leases` in Postgres, lease-aware sweep, path checks; admin push-to-`main` tools excluded | M |
| `DbRunHost` + runner processes (claim, lease, heartbeat, non-daemon threads, SIGTERM → `interrupted`, NOTIFY doorbell, `run_live`); "continue this question" after an interruption; idle-sitting limit | L |
| Usage ledger L1-L10 (per-request rows, Stop and retry recorded, versioned prices, attribution), even though BYOK charges nothing; abuse limits | M |
| Preview limits (in-flight caps, bounded wait, rates, timeouts, circuit breaker, body cap with `starlette>=1.6`), worker `/test` share | S-M |
| Ops: two VMs, Compose, Kamal/Caddy with SSE tested, STACK-API internal only with limits and pinned digests, pgBackRest + `pg_dump` to another provider, Sentry EU with scrubbing, uptime + heartbeats, weekly restore drill, staging with its own App | L |
| Plain-words AI disclosure and "you check what it drafts" notice; a short privacy notice for invited users | S |

**Done when:** three to five invited teachers each log in with GitHub, add their own key(s), see only their banks,
run sittings that commit and open PRs **as themselves**, refresh without losing anything; a runner restart turns into
"continue this question"; no request can reach another user's sitting, folder, key or token. **Checked by:** a
cross-user test suite (user B cannot read A's sitting, events, keys, folders; IDOR attempts on every id route); the
secret-scrubbing test; a restore drill that decrypts a key; the load-test numbers written down; Michele's own
invited-user trial.

### Phase 3: customer-ready (XL, ~22-32 sessions)

| Work | Size |
|---|---|
| Teams/workspaces (D11): members and roles, shared banks via each member's own connection, the K4/K6 rules Michele picked, saved settings per workspace | M |
| Forgejo `RepoHost` + OIDC login, scoped tokens, capability flags (sub-issues) | M |
| Uploads D9: `BlobStore`, upload route, ClamAV, quarantine, tier-1 extraction, "Your files" page, chunker with refuse-oversize tests, **keyword search tools** (co-authored descriptions), citation links; then the embedding evaluation (with go-ahead) and the chosen model; then the tier-2 ingestion worker after a licence audit; erase jobs | L-XL |
| Usage page outside runs (if Michele says yes), quotas, the reservation hook, `PlatformAccess` behind the lawyer's answer, reconciliation jobs | M-L |
| KMS for the key-encryption key; managed Postgres with PITR; metrics; bubblewrap sandbox for git | M |
| Legal: lawyer on provider terms, ToS with acceptable use, privacy notice (sub-processors, retention, erasure), DPA, copyright notice at upload | (outside code; M of Michele's time) |
| Optional: checkpoints so sittings survive a runner restart mid-conversation (pipeline refactor, co-designed) | L |
| Streamlit retired as the *product* surface only once phase-1 parity has been stable for a while; it stays as the dev tool | — |

**Done when:** a teacher with no help can sign up (GitHub, or whatever Michele decides for teachers without it),
connect a bank, upload course notes, find them from the chat, write a question, preview it safely, export it, see
what it cost them after the run, and delete their data. **Checked by:** an erasure test across all six places; a
preview XSS test (a question with `<script>` cannot reach the app's session); the second load test; the lawyer's
written answers filed; a monitoring review.

### Phase 4: payments (M, ~4-6 sessions)

Merchant of record selling credit packs (Michele picks among Stripe Managed Payments, which lists Italy; Paddle;
Lemon Squeezy); purchase webhook → `credit_ledger` (unique on order id); top-up link at a hard limit; credits balance
shown outside runs; refunds and adjustments as ledger rows; later postpaid exports through the outbox. **Done when:**
a test purchase in the MoR's sandbox credits an account exactly once even when the webhook is delivered twice, and a
metered sitting stops cleanly at zero balance. **Checked by:** webhook replay tests; a reconciliation report against
the provider's own cost data.

---

## 12. Decisions only Michele can make

Grouped by when they are needed. Each has a recommendation (REC) and the alternatives.

### Before phase 0-1

| # | Decision | REC | Alternatives |
|---|---|---|---|
| 1 | One sitting per browser tab (today) or one per user that every tab and device joins (what D11 implies)? | One per tab, but listed in "My sittings" so a refresh or another device can reattach | One per user (simpler page, but two tabs fight over one chat) |
| 2 | Postgres in Docker on your machine from phase 1? | Yes (Docker is already needed for the STACK-API) | Wait until phase 2 (phase 1 then has no durable transcript) |
| 3 | Open the page with the chat (and preview) on? (TODO.md:27) | On, with nothing started (no cost) | All off, as today |
| 4 | MathJax for the preview | Stay on 2.7.9 self-hosted (no code change) | Move to v3/v4 (patch the vendored calls; closer to the API's 3.2.2 and to modern Moodle) |
| 5 | Upgrade STACK images (`stackapi 2026062900-latest`, `goemaxima 2026080600-latest`)? | **Done 2026-10-14** (issue #9): both images on `2026062900-latest` (the Maxima image matching the API's own Maxima version, as on Edinburgh's server), after all 134 bank questions with qtests gave identical results on old and new | Stay pinned on `2026042200-latest` |
| 6 | Sonnet 5 price in `pricing.py` (5.5) | Check Anthropic's page yourself; fix table + test in one change if it says $2/$10 | — |

### Before phase 2

| # | Decision | REC | Alternatives |
|---|---|---|---|
| 7 | Teachers without a GitHub account | Require GitHub (or self-hosted Forgejo) at launch, say so plainly | (b) e-mail/Google login + **our own Forgejo** as default bank home (we store their data and backups); (c) banks in our own database, "connect GitHub/Forgejo" later |
| 8 | Commits and PRs as the teacher (user token) or as the App (installation token)? | Teacher, if the push spike works; "teacher as author, `Co-authored-by` the app" | App as author, committed for the teacher |
| 9 | Admin tools that push straight to `main` | Leave them out of hosted v1 | Keep behind an interface confirmation button |
| 10 | BYOK only at launch, or also metered? | BYOK only; metered after the lawyer | Both at once |
| 11 | A user-typed OpenAI-compatible URL | Fixed model registry only in v1 | Allow it with SSRF guards (keeps an EU-only path open) |
| 12 | How long an unanswered sitting may wait before it is stopped and offered as "continue this question" | A few hours (e.g. 4) | 1 hour; a day; never (costs memory per idle sitting) |
| 13 | Is "continue this question" after a runner restart good enough for the first customers? | Yes; checkpoints as a phase-3 option | Checkpoints before launch (pipeline refactor) |
| 14 | Same user, same question, two new sessions (K4) | Refuse with "already open in another tab" | Allow two drafts as today |
| 15 | Preview sandbox origin | A second domain for the preview | Opaque-origin iframe inside the app (easier to get wrong) |
| 16 | Hosting | Hetzner if you can create a CX33 today, else Scaleway Paris; self-run Postgres until billing data | PaaS (Fly.io fra + Managed Postgres) if you'd rather own no server |
| 17 | Your GitHub plan (Free/Pro/Team) | (information needed: decides deploy secrets) | — |
| 18 | Login session length | Idle 7 days, absolute 30 days, re-login before keys/repos/deletion | OWASP-typical 15-30 min idle / 4-8 h absolute |
| 19 | Line endings in workspace clones | Force LF (`core.autocrlf=false`) | Leave the machine default |
| 20 | Sentry EU (account data in the US) or self-hosted GlitchTip | Sentry EU while you are the only user | GlitchTip from day one |
| 21 | Recovery point before/after metering; night-time runner restarts; no SLA in year one | ~1 minute (pgBackRest); restarts at night CET; best effort, stated in the terms | Managed PITR from day one |

### Before phase 3

| # | Decision | REC | Alternatives |
|---|---|---|---|
| 22 | **Embedding model posture** (not decided by this plan) | Ship keyword-only search first; run the small evaluation (cents, needs your go-ahead); then choose | Self-hosted open model (fully agnostic, private, our CPU); a provider we run and meter (one vendor, data leaves); BYOK embeddings (fails for Claude/Grok/DeepSeek-only teachers) |
| 23 | Which agents get "search my files" | Planner (+ Concierge when asked "what's in my notes") | All agents |
| 24 | Record a question's source file and page in the bank? | Only with the teacher's consent per question (filenames may be private) | Always; never |
| 25 | Erasing a file also redacts transcripts that quoted it? | Yes | No (state it in the privacy notice) |
| 26 | PyMuPDF | Stay on the permissive stack | Buy an Artifex licence |
| 27 | Vision re-read of hard pages | Opt-in, billed to the user's key, never default | Not at all |
| 28 | Upload limits per plan | 50 MB/file, 500 pages, ~1 GB per workspace to start | Tighter for a free tier |
| 29 | Forgejo repo access | Pasted repo-scoped token by default | OAuth with a broad-access warning; both |
| 30 | Sub-issues on Forgejo | Degrade ("Part of #N" + dependency) | GitHub-only feature |
| 31 | Two users on the same question in a team bank (K6) | Warn at start | Block |
| 32 | Eviction periods and disk quota | 14 days (worktree folder), 60 days (clone) | From usage data |
| 33 | Transcript retention (they hold thinking and plan text) and deletion per user | Keep 12 months, deletable by the user (ESTIMATE; lawyer) | Shorter; until account deletion |
| 34 | "No running cost during a run": may the app show the cost of a question **after** a run, the remaining allowance in Settings, and a low-allowance warning **before** starting? | Yes to all three, never during a run | Show nothing anywhere |
| 35 | At a hard limit mid-run | Stop before the next request with a plain sentence | Let the current build round finish with a bounded overdraft |
| 36 | Free tier | Small, cheap models only, 1 concurrent sitting, account-age signal | None |
| 37 | GitHub Enterprise Server (some universities) | Not in v1 | In scope (per-instance App registration, UNVERIFIED) |
| 38 | Pay a lawyer for: provider terms (resale), AUP academic-testing scope, end-user regions, GDPR/DPA, AGPL/GPL licence questions, copyright of uploaded textbooks | Yes, before metered launch and before uploads go public | — |
| 39 | Product word for uploads | "Your files" | Anything but "embedder" |

### Before phase 4

| # | Decision | REC | Alternatives |
|---|---|---|---|
| 40 | Unit the customer sees | Credits ("question credits") | Currency |
| 41 | What a BYOK teacher pays for | A flat subscription; STACK checks rate-limited, not charged | Per-question fee; charge STACK checks |
| 42 | Charge for tokens on Stop or crash? | Absorb them in year one | Charge them |
| 43 | Self-hosted and OpenRouter models in metered mode | BYOK only (OpenRouter prices are an estimate) | Meter at a fixed list price |
| 44 | Billing owner: user or workspace | Workspace (teams pay once) | User |
| 45 | Which merchant of record first | Stripe Managed Payments (lists Italy), checking metered support | Paddle; Lemon Squeezy |
| 46 | Storage charges | None (uploads included in plans) | Charge for uploads above a quota |

---

## 13. Flags, UNVERIFIED list and sources

### 13.1 Flags on already-decided items (not reopenings)

- **D6:** the service cannot be wrapped as is: memory-only unbounded stream (`event_stream.py:79-85`), daemon run
  thread (`app_service.py:252`), ERROR as a string (`:351`), Python-object result, and most of the editor's logic in
  `ui/`. Phase 0 is that work. While sittings live in the web process, uvicorn must run **exactly one worker**.
- **D7:** a `ghu_` user token as a git password is undocumented (spike first). Teachers worldwide may have no GitHub
  account (decision 7). Forgejo OAuth tokens are unscoped; Forgejo has no sub-issues; Codeberg's terms make it
  unsuitable for banks. The token choice (user vs installation) is a security decision inside D7: an installation
  token reaches every repo in an org's installation. Refresh tokens are single-use: serialise refreshes.
- **D8:** BYOK must be per provider from the first day (today only Anthropic's key is per session,
  `session.py:108-112`); hosted mode must refuse instead of falling back to the operator's key
  (`backend.py:653-660`); keys leak through `repr(Session)`, Sentry locals and error text unless scrubbed; D8 extends
  to repo refresh tokens; a user base URL is an SSRF risk.
- **D9:** uploads open a prompt-injection path to the push-to-`main` tools (gate or exclude them first); BYOK-only
  embeddings would weaken model-agnosticism; formula-aware extraction brings back PyTorch (separate worker image).
- **D10:** "through our server" does not settle security (teacher HTML on the app origin = stored XSS risk) or load
  (in-flight caps with a bounded wait are required, not tuning); every preview now costs our Maxima CPU.
- **D11:** refresh survival is cheap; a runner restart loses the live conversation until checkpoints exist; the
  worktree lease must belong to the run, not the tab; deploys need runner windows.
- **Standing rules:** today's Stop is not always available (only in the chat panel, only while working); the PRT
  editor's penalty placeholder says "default", not 0; the glossary and intro say "GitHub repository" (repo-agnostic
  wording); crash texts say "edit .env and restart"; `agents/moodle_export.py:122-123` has a stale comment saying the
  bank keeps compact form; quota display needs Michele's ruling against "no running cost during a run".
- **Model-agnostic:** biller-priced tokens (Stripe/Metronome) and Anthropic-only extras (token counting, Usage API,
  workspace caps, `search_result` citations, 1-hour cache TTL setting in the main settings) must stay optional.
- **Repo-agnostic:** `gh` (~25 call sites) and the `x-access-token` username are GitHub-specific; both go behind
  `RepoHost`. Our own CI on GitHub Actions is fine; keep the deploy runnable without it.
- **Existing bugs found by reading (not reproduced):** two-tab same-branch worktree; sweep deleting a fresh worktree;
  sidebar settings logged to the wrong session; possible Grok reasoning-token under-count; Stop and retried streams
  missing from the usage journal; possibly stale Sonnet 5 price; the `/test` comment in `bank_tools/stackcheck.py`
  citing a non-existent `single_language_copy()`. Each fix ships with its regression test (CLAUDE.md).

### 13.2 Contradictions between the notes, and how this plan resolved them

| Topic | Note A | Note B | This plan |
|---|---|---|---|
| Where sittings run | Separate runner processes from the start (`ground_single_user.md` §3) | Threads in the web process in phase 1, runners from phase 2, behind `RunHost` (`research_architecture.md` §4) | Architecture's phasing: local phases in-process (one worker), runners from the first hosted deploy |
| Redis | Needed in phase 2 for preview leases and cache (`research_preview_proxy.md` §2.6) | Postgres only; no Redis until measured (`research_architecture.md` §0) | Postgres only; one web process through phase 2 so in-process limits suffice; Postgres leases (or Valkey) if a second web process is ever needed |
| Session cookie SameSite | Lax (`research_architecture.md` §2) | Strict + Lax login-transaction cookie (`research_auth.md` §6.1) | Strict + Lax transaction cookie |
| Upload path | Presigned PUT to the bucket (`research_architecture.md` §8) | Streamed through FastAPI in v1 (`research_uploads.md` §2.2) | Streamed through FastAPI in v1 |
| Local S3 | Garage as an option (`research_architecture.md` §8) | Garage is AGPL (`research_uploads.md` §2.1) | Local-folder `BlobStore`; no Garage, no MinIO |
| Uploads bucket versioning | On, 30 days of old versions (`research_hosting.md` §4.3) | Off, so erasure is real (`research_uploads.md` §2.2) | Off on the live bucket; optional expiring backup bucket stated in the privacy notice |
| Worktree/run leases | Advisory locks as an alternative (`research_architecture.md` §4.4) | Rows with heartbeats (`research_workspaces.md` §3.4) | Rows (survive pooled reconnects, visible to the sweep) |
| Token to git | `http.extraHeader` via `GIT_CONFIG_COUNT` (`research_auth.md` §2.8) | `GIT_ASKPASS` (`research_workspaces.md` §3.5) | `GIT_ASKPASS` (documented "token as password" form) |
| Repo connection owner | Workspace (`research_architecture.md` §9.1) | User (`research_auth.md` §7.1) | User; banks belong to workspaces |
| Key table | Several labelled keys per provider (`research_architecture.md`) | One per provider per user (`research_keys_metering.md`) | One per provider per owner in v1 |
| Ledger shape | `usage_ledger numeric(12,6)` (`research_architecture.md`); `usage_events` with `key_owner` (`research_keys_metering.md`) | `usage_event` in nano-USD with price versions and `funding` (`research_usage_billing.md`) | The usage-billing note's ledger |
| Ledger failure | Insert fails → stop the run (`research_keys_metering.md`) | Durable local append first, then insert (`research_usage_billing.md`) | Both: local append, then insert; stop only if neither works (metered) |
| Goemaxima capacity | `QUEUE_LEN 32` read as capacity (`ground_single_user.md` E1) | `NUSER` is the cap; `QUEUE_LEN` is idle processes (`research_hosting.md`, `research_preview_proxy.md`) | `NUSER` |
| CAS timeout vs queueing | UNVERIFIED (`ground_content.md` §2.8) | Clock starts after the queue wait (`research_preview_proxy.md` §1.3, from goemaxima source) | Queue wait not counted ⇒ proxy deadlines required |
| Preview routes | `/api/stack/{render,validate,grade}` pass-through (`research_architecture.md`) | `/api/preview/prepare` + by-hash routes on a sandbox origin (`research_preview_proxy.md`) | The preview note's design; pass-through only as the phase-0 stopgap |
| Sonnet 5 price | $3/$15 since 2026-09-01 (`agents/pricing.py:51`, confirmed) | $2/$10 stays standard (`research_keys_metering.md`, page read 2026-10-03) | UNVERIFIED here; Michele checks (decision 6) |
| "Phase 1" | Hosting note's phase 1 = private hosted beta | Task's phase 1 = local parity | Task's numbering; hosting note's phase 1 = this plan's phase 2 |

### 13.3 Consolidated UNVERIFIED list

Architecture and runs
1. That an SSE message without an `id:` field leaves the browser's last event ID unchanged in all major browsers.
2. How many concurrent SSE waits FastAPI/Starlette's thread pool serves in phases 0-1; size it explicitly.
3. Safety of concurrent git operations from several runners on one shared clone (avoided by per-user clones).
4. Procrastinate's retry and timeout defaults and current version.
5. Current SQLAlchemy and psycopg versions to pin.
6. Capacity: runs per runner (ESTIMATE 20-40), NOTIFY and `run_events` write load, memory per sitting (ESTIMATE 10-20 MB active, 5-15 MB idle).
7. Cache-miss cost when a sitting is rebuilt from a checkpoint.
8. How best to give the suite a Postgres without breaking "tests need no Docker".
9. Whether a helper thread on Python 3.14's default build inherits context (docs say off by default).
10. That a thread leak happens in practice after a Streamlit page reload.
11. FastAPI cancelling a non-streaming handler on client disconnect.

Auth and repos
12. That a GitHub App **user** token (`ghu_`) works as the HTTPS git password (load-bearing; spike first).
13. GitHub's permission name for repo creation; auth for `DELETE /applications/{client_id}/grant`.
14. How GitHub handles two racing refreshes of one single-use refresh token.
15. Forgejo `[oauth2]` defaults (refresh lifetime, rotation); the git username for a Forgejo OAuth token; when repo-scoped tokens arrived; PR close field; `type=issues` filter; whether the "administrative rights" sentence covers all OAuth apps.
16. That Forgejo PATs work as git passwords (stated by Fedora's instance docs, not forgejo.org).
17. Whether Codeberg would treat agent-written STACK XML as "code written by generative AI".
18. GitLab needing the `api` scope for MRs and issues.
19. GitHub Enterprise Server per-instance App registration.
20. Forgejo no-reply e-mail format; `Co-authored-by` rendering for a bot.
21. The unit of GitHub's repo `size` field; clone/fetch times on the server.
22. `git add` outside a sparse cone; a `--no-checkout` main clone; process-group kill of git helpers; the Windows equivalent; bubblewrap overhead and user namespaces on the host; `core.autocrlf` on this machine; 255-byte file names on the chosen filesystem; the Windows file-lock library.
23. The K2/K3 worktree races (read, not reproduced).
24. The webhook action descriptions (fetched text garbled).

Keys and metering
25. The Sonnet 5 price on Anthropic's page ($2/$10 vs the code's $3/$15).
26. Whether Anthropic `GET /v1/models` and xAI `GET /v1/api-key` are free; OpenRouter `GET /api/v1/key` consuming no credit.
27. OpenRouter terms numbering beyond 7(4); OpenRouter BYOK fee and free allowance figure.
28. xAI Enterprise Terms text (403); xAI usage/billing APIs and money limits on keys.
29. Anthropic Console spend limits for API orgs; workspace rate limits settable by API.
30. Whether providers bill tokens generated before a client aborts a stream.
31. Whether OpenRouter passes Anthropic `cache_control` and the 1-hour TTL through.
32. Key formats for the scrubber regex; whether providers echo masked keys in errors; whether SDK debug logs redact headers.
33. KMS prices other than AWS; Scaleway Key Manager maturity (`v1alpha1`); KMS decrypt latency; Vault/OpenBao not researched.
34. DeepSeek's key-test call and usage reporting.
35. Anthropic AUP "academic testing" scope for teacher quizzes; end users in unsupported regions (LAWYER).
36. Whether xAI's `completion_tokens` includes `reasoning_tokens`.
37. Stripe Managed Payments support for metered prices, and its fee; INFERENCE that Metronome cannot combine with it.
38. Paddle and Lemon Squeezy idempotency and rate limits; reading LS current-period usage; LS's long-term status.
39. Whether xAI, DeepSeek or OpenRouter offer reconciliation usage APIs.
40. A Sonnet 5 long-context price tier above 200K input.
41. How long usage records must be kept when an MoR is the seller; the EU OSS 10-year page wording (search summary only).
42. Whether the Author can work with a smaller `max_tokens`.
43. Metronome's 34-day dedup/backdating (not tested).

Uploads and search
44. Whether xAI has an embeddings endpoint (official docs list none; third-party pages say yes).
45. Cohere embed-v4.0 price and multilinguality; Mistral-embed specs; Gemini embedding price; Mistral/Google retention.
46. OpenAI text-embedding-3 multilingual quality.
47. AWS S3 POST-policy `content-length-range` (page did not load).
48. Ghostscript's licence; whether AGPL (PyMuPDF, Garage, pg_search) or GPL (ClamAV, pandoc) obligations reach our server as used (counsel).
49. Docling's dependency licence tree and default CodeFormula weights; DOCX equation → LaTeX quality (pandoc, Docling).
50. Postgres's default parser on LaTeX and on Chinese, Japanese, Thai.
51. TEI CPU throughput per candidate model; ingest time for a 200-page book; ClamAV scan time.
52. Whether the planner picks HNSW over an exact per-workspace scan; physical removal timing of deleted rows from pages, WAL and backups.
53. Tesseract's lack of formula support as a documented statement; PDF page-label reliability; MinerU formula output.
54. GDPR Art. 28 wording (not fetched); the ICO page notes it is "under review".
55. All upload limits, chunk sizes and retention windows (ESTIMATES).

Preview
56. Whether `stackapi 2026062900-latest` contains the 2026-07-10 `lang` body field.
57. How many sequential CAS calls one `/render` makes; that one PHP request never uses two Maxima processes.
58. Any production throughput figure (only one 20-CPU dev machine measured; the moodle.org load-test thread returned 403).
59. Which tier saturates first (PHP prefork 150 workers vs goemaxima 32 processes) with 2+ goemaxima replicas.
60. PHP `memory_limit`, `post_max_size`, `max_execution_time` under the Apache SAPI (read with the CLI only).
61. **Whether the STACK-API sanitises `<script>` or event handlers in question HTML** (bears on the sandbox origin).
62. How STACK phrases a goemaxima 416 timeout.
63. That renders are byte-identical per seed apart from plot names; whether `/download` is deterministic; render reply sizes.
64. That the STACK-JS scripts in our pinned image match master's (no `fetch`/XHR).
65. Whether `[[geogebra]]` loads code from geogebra.org at runtime.
66. Whether FastAPI exposes Starlette 1.6's per-route `max_body_size` on `APIRouter`; that `limits`' memory storage is per process.
67. All rate, cap and timeout numbers (starting ESTIMATES until the load test).
68. Whether native STACK language selection would follow `[[lang]]` for `it` with more `supportedlanguages`.

Hosting
69. Whether Hetzner cloud plans are orderable today in EU locations; Hetzner backups at 20% and Object Storage €6.49 (third-party).
70. Scaleway Managed PostgreSQL PITR; Scaleway HA pricing, IPv4 price, Object Storage versioning, current DPA.
71. OVHcloud compute prices, DPA, EUR prices.
72. Render prices and its 2026-08-01 plan change (third-party only); Fly.io DPA location and `ams` multiplier.
73. Whether Render, Fly.io or Railway allow goemaxima's `CAP_SETUID`/`CAP_SETGID`.
74. SSE through kamal-proxy, Render, Fly.io or Railway without buffering or timeouts.
75. Scalingo prices and Docker support; Clever Cloud not researched.
76. Grafana Cloud EU region; Better Stack free tier for commercial use.
77. Michele's GitHub plan.
78. Every monthly cost figure (list-price ESTIMATES of 2026-10-03).
79. Whether a US-owned PaaS with an EU region plus DPA/SCCs/DPF is acceptable for schools and universities (lawyer/DPO).

Content
80. How the reference copies under `reference/examples/` differ from the current bank versions (U4.10, U09.08, U07.x); that U09.08's general feedback shows bare e1/e2/e3.

### 13.4 Sources

All were accessed **2026-10-03** by the research notes; this plan fetched nothing new. A page's own date is given
where it showed one.

**Repo grounding** (master `460e403`): `scratchpad/webapp/ground_parity.md`, `ground_single_user.md`,
`ground_content.md` and the eight `research_*.md` notes in the same folder; `CLAUDE.md`; `TODO.md`;
`log/2026-08.md`; `PROJECT_LOG.md`. Local measurements: `experiments/pipeline_usage_journal.csv` (539 rows,
2026-08-01 to 2026-10-02), the running STACK-API containers (`docker exec`/`inspect`/`stats`, `docker manifest
inspect`), local bank clones (`du`, `git rev-list`), `scratchpad/webapp/load_probe.py`, Codeberg's public
`/.well-known/openid-configuration`, `/api/v1/version`, `/swagger.v1.json` (saved as `codeberg_swagger.json`).

**Web standards and protocols**
- WHATWG HTML, Server-sent events (Last Updated 2 October 2026): https://html.spec.whatwg.org/multipage/server-sent-events.html
- MDN, Using server-sent events (modified 2026-09-03): https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events
- RFC 10017 / BCP 212, OAuth 2.0 for Browser-Based Applications (August 2026): https://www.rfc-editor.org/rfc/rfc10017.html ; https://datatracker.ietf.org/doc/draft-ietf-oauth-browser-based-apps/
- RFC 9700, OAuth 2.0 Security BCP: https://www.rfc-editor.org/rfc/rfc9700.html
- RFC 9110 (Retry-After, 413, 503, 504): https://www.rfc-editor.org/rfc/rfc9110 ; RFC 6585 (429): https://www.rfc-editor.org/rfc/rfc6585
- RFC 8118 (PDF `#page=`): https://www.rfc-editor.org/rfc/rfc8118.html
- IETF Idempotency-Key draft (expired): https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/
- OWASP cheat sheets: Session Management https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html ; CSRF https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html ; WebSocket https://cheatsheetseries.owasp.org/cheatsheets/WebSocket_Security_Cheat_Sheet.html ; Cryptographic Storage https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html ; File Upload https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html
- OWASP LLM01:2025 Prompt Injection: https://genai.owasp.org/llmrisk/llm01-prompt-injection/

**Python, web framework, libraries**
- FastAPI SSE: https://fastapi.tiangolo.com/tutorial/server-sent-events/ ; https://fastapi.tiangolo.com/reference/sse/ ; WebSockets https://fastapi.tiangolo.com/advanced/websockets/
- Starlette release notes (1.6.0 of 2026-08-08, 1.7.0 of 2026-09-23): https://github.com/Kludex/starlette/blob/master/docs/release-notes.md ; PR https://github.com/encode/starlette/pull/3431 ; middleware https://github.com/Kludex/starlette/blob/master/docs/middleware.md ; https://starlette.dev/middleware/
- Uvicorn settings: https://uvicorn.dev/settings/ ; https://github.com/Kludex/uvicorn/blob/master/docs/settings.md
- PyPI JSON: fastapi 0.142.2, starlette 1.7.0, uvicorn 0.54.0, httpx 0.28.1, redis 8.1.0, slowapi 0.1.10 (https://pypi.org/project/slowapi/), limits 5.8.0 (https://pypi.org/project/limits/)
- HTTPX timeouts: https://www.python-httpx.org/advanced/timeouts/
- slowapi: https://slowapi.readthedocs.io/en/latest/ ; limits: https://limits.readthedocs.io/en/stable/ , https://limits.readthedocs.io/en/stable/strategies.html , https://limits.readthedocs.io/en/stable/async.html
- Python docs: threading https://docs.python.org/3/library/threading.html ; subprocess https://docs.python.org/3/library/subprocess.html ; fcntl https://docs.python.org/3/library/fcntl.html ; XML vulnerabilities https://docs.python.org/3/library/xml.html
- cryptography AEAD https://cryptography.io/en/latest/hazmat/primitives/aead/ ; Fernet https://cryptography.io/en/latest/fernet/
- NIST SP 800-38D: https://nvlpubs.nist.gov/nistpubs/legacy/sp/nistspecialpublication800-38d.pdf
- Celery: https://docs.celeryq.dev/en/stable/getting-started/backends-and-brokers/redis.html , https://docs.celeryq.dev/en/stable/faq.html ; RQ https://python-rq.org/docs/ ; arq https://github.com/python-arq/arq ; Dramatiq https://dramatiq.io/motivation.html , https://dramatiq.io/guide.html ; Procrastinate https://procrastinate.readthedocs.io/en/stable/
- Alembic autogenerate: https://alembic.sqlalchemy.org/en/latest/autogenerate.html ; Psycopg 3 notifications: https://www.psycopg.org/psycopg3/docs/advanced/async.html

**Databases, queues, storage**
- PostgreSQL 18 docs: NOTIFY https://www.postgresql.org/docs/current/sql-notify.html ; SELECT/SKIP LOCKED https://www.postgresql.org/docs/current/sql-select.html ; explicit locking https://www.postgresql.org/docs/current/explicit-locking.html ; CREATE TABLE (UNLOGGED) https://www.postgresql.org/docs/current/sql-createtable.html ; UUID functions https://www.postgresql.org/docs/current/functions-uuid.html ; text search controls https://www.postgresql.org/docs/current/textsearch-controls.html ; dictionaries https://www.postgresql.org/docs/current/textsearch-dictionaries.html ; row security https://www.postgresql.org/docs/current/ddl-rowsecurity.html ; continuous archiving https://www.postgresql.org/docs/current/continuous-archiving.html
- pgvector 0.8.7: https://github.com/pgvector/pgvector ; pgBackRest 2.59.2: https://pgbackrest.org/
- Redis Streams https://redis.io/docs/latest/develop/data-types/streams/ ; Redis licences https://redis.io/legal/licenses/ ; Redis token bucket https://redis.io/docs/latest/develop/use-cases/rate-limiter/redis-py/ ; Valkey https://valkey.io/ , https://valkey.io/commands/xadd/ ; NATS JetStream https://docs.nats.io/nats-concepts/jetstream
- AWS S3 presigned URLs https://docs.aws.amazon.com/AmazonS3/latest/userguide/PresignedUrlUploadObject.html ; deleting versions https://docs.aws.amazon.com/AmazonS3/latest/userguide/DeletingObjectVersions.html ; Cloudflare R2 presigned URLs (updated 2026-08-22) https://developers.cloudflare.com/r2/api/s3/presigned-urls/
- MinIO (archived 2026-04-25): https://github.com/minio/minio ; Garage S3 compatibility: https://garagehq.deuxfleurs.fr/documentation/reference-manual/s3-compatibility/
- Proxies: nginx WebSocket https://nginx.org/en/docs/http/websocket.html ; Cloudflare WebSockets (updated 2026-08-14) https://developers.cloudflare.com/network/websockets/ ; Cloudflare 524 (updated 2026-07-23) https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-524/

**GitHub**
- Apps vs OAuth apps https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/differences-between-github-apps-and-oauth-apps ; user access tokens https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-user-access-token-for-a-github-app ; refreshing https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/refreshing-user-access-tokens ; deciding when to build https://docs.github.com/en/apps/creating-github-apps/about-creating-github-apps/deciding-when-to-build-a-github-app ; installation tokens https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app ; as an installation https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-as-a-github-app-installation ; on behalf of a user https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-with-a-github-app-on-behalf-of-a-user ; installing from a third party https://docs.github.com/en/apps/using-github-apps/installing-a-github-app-from-a-third-party ; reviewing installed apps https://docs.github.com/en/apps/using-github-apps/reviewing-and-modifying-installed-github-apps ; best practices https://docs.github.com/en/apps/creating-github-apps/about-creating-github-apps/best-practices-for-creating-a-github-app ; permissions https://docs.github.com/en/rest/authentication/permissions-required-for-github-apps ; webhooks https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/using-webhooks-with-github-apps , https://docs.github.com/en/webhooks/webhook-events-and-payloads ; OAuth app restrictions https://docs.github.com/en/organizations/managing-oauth-access-to-your-organizations-data/about-oauth-app-access-restrictions ; REST rate limits https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api ; about authentication https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/about-authentication-with-a-github-app ; JWT https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-json-web-token-jwt-for-a-github-app ; REST apps https://docs.github.com/en/rest/apps/apps ; callback URL https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/about-the-user-authorization-callback-url ; PKCE changelog (2025-07-14) https://github.blog/changelog/2025-07-14-pkce-support-for-oauth-and-github-app-authentication/ ; token prefixes https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/about-authentication-to-github ; registering https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app ; choosing permissions https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/choosing-permissions-for-a-github-app ; sharing https://docs.github.com/en/apps/sharing-github-apps/sharing-your-github-app ; authorizing https://docs.github.com/en/apps/using-github-apps/authorizing-github-apps ; setup URL https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/about-the-setup-url ; e-mail addresses https://docs.github.com/en/account-and-profile/reference/email-addresses-reference ; OAuth authorizations REST https://docs.github.com/en/rest/apps/oauth-applications ; get a repository https://docs.github.com/en/rest/repos/repos#get-a-repository ; authenticated user https://docs.github.com/en/rest/users/users?apiVersion=2022-11-28#get-the-authenticated-user ; Actions environments https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments ; gh environment https://cli.github.com/manual/gh_help_environment

**Forgejo, Codeberg, GitLab**
- Forgejo v16.0: OAuth2 provider https://forgejo.org/docs/latest/user/oauth2-provider/ ; token scopes https://forgejo.org/docs/latest/user/token-scope/ ; API usage https://forgejo.org/docs/latest/user/api-usage/ ; config cheat sheet https://forgejo.org/docs/latest/admin/config-cheat-sheet/
- Codeberg live OpenAPI https://codeberg.org/swagger.v1.json ; Terms of Use (commit 2026-07-21) https://codeberg.org/codeberg/org/src/branch/main/TermsOfUse.md
- Fedora Forge HTTPS auth (secondary) https://docs.fedoraproject.org/fi/forge-documentation/using_http_auth/
- GitLab OAuth2 https://docs.gitlab.com/api/oauth2/ ; scopes https://docs.gitlab.com/integration/oauth_provider/

**Git**
- git-worktree (2.56.0) https://git-scm.com/docs/git-worktree ; git-clone https://git-scm.com/docs/git-clone ; partial clone https://git-scm.com/docs/partial-clone ; git (env) https://git-scm.com/docs/git ; git-config https://git-scm.com/docs/git-config ; http.adoc https://raw.githubusercontent.com/git/git/master/Documentation/config/http.adoc ; safe.adoc https://raw.githubusercontent.com/git/git/master/Documentation/config/safe.adoc ; gc.adoc https://raw.githubusercontent.com/git/git/master/Documentation/config/gc.adoc ; gitcredentials https://git-scm.com/docs/gitcredentials ; githooks https://git-scm.com/docs/githooks ; sparse-checkout https://git-scm.com/docs/git-sparse-checkout
- Git July 2025 security release https://github.blog/open-source/git/git-security-vulnerabilities-announced-6/ ; advisory https://github.com/git/git/security/advisories/GHSA-vwqx-4fm8-6qc9
- Git for Windows long paths https://gitforwindows.org/git-cannot-create-a-file-or-directory-with-a-long-path ; Windows MAX_PATH (updated 2025-04-15) https://learn.microsoft.com/en-us/windows/win32/fileio/maximum-file-path-limitation ; flock(2) https://man7.org/linux/man-pages/man2/flock.2.html ; realpath(3) https://man7.org/linux/man-pages/man3/realpath.3.html ; bubblewrap https://github.com/containers/bubblewrap

**Model providers and terms**
- Anthropic: Commercial Terms (effective 17 June 2025) https://www.anthropic.com/legal/commercial-terms ; Usage Policy (effective 15 September 2025) https://www.anthropic.com/legal/aup ; supported countries https://www.anthropic.com/supported-countries ; pricing https://platform.claude.com/docs/en/about-claude/pricing ; Usage & Cost API https://platform.claude.com/docs/en/manage-claude/usage-cost-api ; Admin API https://platform.claude.com/docs/en/manage-claude/admin-api ; workspaces https://platform.claude.com/docs/en/manage-claude/workspaces ; spend limits API https://platform.claude.com/docs/en/manage-claude/spend-limits-api ; models list https://platform.claude.com/docs/en/api/models/list ; token counting https://platform.claude.com/docs/en/build-with-claude/token-counting ; messages create https://platform.claude.com/docs/en/api/messages/create ; streaming https://platform.claude.com/docs/en/build-with-claude/streaming ; embeddings https://platform.claude.com/docs/en/build-with-claude/embeddings ; PDF support https://platform.claude.com/docs/en/build-with-claude/pdf-support ; search results https://platform.claude.com/docs/en/build-with-claude/search-results
- xAI: REST account endpoints https://docs.x.ai/developers/rest-api-reference/inference/other ; API reference https://docs.x.ai/docs/api-reference ; cost tracking https://docs.x.ai/developers/cost-tracking ; management API https://docs.x.ai/developers/management-api-guide ; caching and pricing https://docs.x.ai/developers/advanced-api-usage/prompt-caching/usage-and-pricing ; models https://docs.x.ai/docs/models ; Enterprise Terms (403) https://x.ai/legal/terms-of-service-enterprise
- OpenRouter: Terms (last updated 31 August 2026) https://openrouter.ai/terms ; usage accounting https://openrouter.ai/docs/guides/administration/usage-accounting ; management keys https://openrouter.ai/docs/guides/overview/auth/management-api-keys.md ; key limits https://openrouter.ai/docs/api/reference/limits ; user tracking https://openrouter.ai/docs/use-cases/user-tracking ; BYOK https://openrouter.ai/docs/guides/overview/auth/byok ; embeddings https://openrouter.ai/docs/api-reference/embeddings
- DeepSeek docs https://api-docs.deepseek.com/
- Embeddings: OpenAI guide https://developers.openai.com/api/docs/guides/embeddings , pricing https://developers.openai.com/api/docs/pricing , your data https://developers.openai.com/api/docs/guides/your-data ; Voyage embeddings (updated 2026-08-10) https://docs.voyageai.com/docs/embeddings , pricing (updated 2026-09-29) https://docs.voyageai.com/docs/pricing , FAQ (updated 2026-08-03) https://docs.voyageai.com/docs/faq ; Cohere https://docs.cohere.com/docs/cohere-embed , https://cohere.com/pricing ; Mistral https://mistral.ai/pricing/api , https://docs.mistral.ai/capabilities/embeddings/ ; Google https://ai.google.dev/gemini-api/docs/embeddings ; Hugging Face model pages for intfloat/multilingual-e5-large, BAAI/bge-m3, nomic-ai/nomic-embed-text-v2-moe, Qwen/Qwen3-Embedding-0.6B, voyageai/voyage-4-nano (https://huggingface.co/<id>) and the HF API licence tags; TEI https://github.com/huggingface/text-embeddings-inference

**Document processing and scanning**
- PyMuPDF https://pymupdf.readthedocs.io/en/latest/about.html ; pypdf https://pypdf.readthedocs.io/en/stable/user/extract-text.html ; pdfplumber https://github.com/jsvine/pdfplumber ; Docling https://docling-project.github.io/docling/usage/enrichments/ , https://github.com/docling-project/docling ; Marker https://github.com/datalab-to/marker ; MinerU licence https://github.com/opendatalab/MinerU/blob/master/LICENSE.md ; LaTeX-OCR https://github.com/lukas-blecher/LaTeX-OCR ; OCRmyPDF https://github.com/ocrmypdf/OCRmyPDF ; Tesseract https://github.com/tesseract-ocr/tesseract ; Ghostscript licensing https://www.ghostscript.com/licensing/index.html ; pandoc manual https://pandoc.org/MANUAL.html
- ClamAV Docker https://docs.clamav.net/manual/Installing/Docker.html ; `clamd.conf.sample` https://raw.githubusercontent.com/Cisco-Talos/clamav/main/etc/clamd.conf.sample ; scanning https://docs.clamav.net/manual/Usage/Scanning.html

**STACK and Maxima**
- STACK API docs https://docs.stack-assessment.org/en/Installation/API/ ; `api/README.md` (last commit 2026-07-24) https://github.com/maths/moodle-qtype_stack/blob/master/api/README.md and its history https://github.com/maths/moodle-qtype_stack/commits/master/api/README.md ; connector https://github.com/maths/moodle-qtype_stack/blob/master/stack/cas/connector.server.class.php ; cors.php https://github.com/maths/moodle-qtype_stack/blob/master/api/public/cors.php ; corsscripts https://github.com/maths/moodle-qtype_stack/tree/master/corsscripts ; docker files https://github.com/maths/moodle-qtype_stack/tree/master/api/docker ; config sample (last commit 2026-08-06) https://github.com/maths/moodle-qtype_stack/blob/master/api/config_sample.txt ; startcron https://github.com/maths/moodle-qtype_stack/blob/master/api/docker/files/startcron
- goemaxima README https://github.com/mathinstitut/goemaxima ; how it works https://github.com/mathinstitut/goemaxima/blob/master/doc/How_it_works.md ; `web.go` (last commit 2025-01-21) https://github.com/mathinstitut/goemaxima/blob/master/src/web/web.go ; Helm chart https://github.com/mathinstitut/goemaxima/tree/master/helmmaxima ; performance page https://projects.academiccloud.de/projects/netzwerk-mathe-digital/wiki/performance-measurement-goemaxima-container.markdown?version=1
- moodle.org load-test thread (403, not read) https://moodle.org/mod/forum/discuss.php?d=466772
- Docker Hub tags https://hub.docker.com/r/stackmaths/stackapi/tags , https://hub.docker.com/r/mathinstitut/goemaxima/tags ; npm metadata https://registry.npmjs.org/mathjax , https://registry.npmjs.org/jsxgraph , https://registry.npmjs.org/bootstrap ; MathJax hosting https://docs.mathjax.org/en/latest/web/hosting.html

**Billing**
- Stripe: basil changelog https://docs.stripe.com/changelog/basil/2025-03-31/deprecate-legacy-usage-based-billing ; recording usage https://docs.stripe.com/billing/subscriptions/usage-based/recording-usage-api ; meter event https://docs.stripe.com/api/billing/meter-event/create ; configure meters https://docs.stripe.com/billing/subscriptions/usage-based/meters/configure ; credits https://docs.stripe.com/billing/subscriptions/usage-based/use-cases/credits-based-pricing-model ; compare Metronome https://docs.stripe.com/billing/subscriptions/usage-based/compare-metronome ; usage-based https://docs.stripe.com/billing/usage-based ; Metronome with Stripe https://docs.stripe.com/billing/how-metronome-works-with-stripe ; token billing https://docs.stripe.com/billing/token-billing ; idempotency https://docs.stripe.com/api/idempotent_requests ; Managed Payments https://docs.stripe.com/payments/managed-payments and eligibility https://docs.stripe.com/payments/managed-payments/eligibility
- Metronome token billing https://docs.metronome.com/guides/pricing-packaging/billing-model-guides/token-billing ; ingest https://docs.metronome.com/api-reference/usage/ingest-events
- Paddle AI companies https://developer.paddle.com/get-started/how-paddle-works/ai-companies/ ; one-time charges https://developer.paddle.com/build/subscriptions/bill-add-one-time-charge
- Lemon Squeezy usage billing https://docs.lemonsqueezy.com/help/products/usage-based-billing ; usage records https://docs.lemonsqueezy.com/api/usage-records/create-usage-record ; 2026 update (2026-01-28) https://www.lemonsqueezy.com/blog/2026-update
- GDPR Art. 17 (unofficial mirror) https://gdpr-info.eu/art-17-gdpr/ ; ICO right to erasure https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/individual-rights/individual-rights/right-to-erasure/ ; EU OSS record keeping (search summary only) https://vat-one-stop-shop.ec.europa.eu/one-stop-shop/record-keeping-and-audits-oss_en

**Keys and KMS**
- AWS KMS cryptography https://docs.aws.amazon.com/kms/latest/developerguide/kms-cryptography.html ; pricing https://aws.amazon.com/kms/pricing/ ; Google Cloud KMS locations (updated 2026-09-30) https://docs.cloud.google.com/kms/docs/locations ; Scaleway Key Manager https://www.scaleway.com/en/docs/key-manager/concepts.md , https://www.scaleway.com/en/docs/key-manager/how-to/create-manage-dek/ ; OVHcloud KMS https://docs.ovhcloud.com/en/guides/manage-and-operate/kms/kms-usage
- Sentry sensitive data https://docs.sentry.io/platforms/python/data-management/sensitive-data/ ; scrubber source https://raw.githubusercontent.com/getsentry/sentry-python/master/sentry_sdk/scrubber.py ; data storage location https://docs.sentry.io/organization/data-storage-location/ ; pricing https://sentry.io/pricing/

**Hosting and operations**
- Hetzner: cost-optimized https://www.hetzner.com/cloud/cost-optimized ; regular performance https://www.hetzner.com/cloud/regular-performance ; general purpose https://www.hetzner.com/cloud/general-purpose ; price adjustment (last change 2026-07-08) https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/ ; what's new https://docs.hetzner.cloud/whats-new ; IPv4 pricing https://docs.hetzner.com/general/infrastructure-and-availability/ipv4-pricing ; backups (last change 2026-09-03) https://docs.hetzner.com/cloud/servers/backups-snapshots/overview/ ; object storage https://www.hetzner.com/storage/object-storage/ , https://docs.hetzner.com/storage/object-storage/overview ; DPA https://accounts.hetzner.com/account/dpa , https://www.hetzner.com/AV/DPA_en.pdf ; data protection (last change 2026-07-20) https://docs.hetzner.com/general/company-and-policy/data-protection-at-hetzner ; third-party reports https://agentdeals.dev/digest/2026-w25 , https://meta.discourse.org/t/any-cheaper-alternatives-to-hetzner/409037
- Scaleway: instances https://www.scaleway.com/en/pricing/virtual-instances/ ; managed databases https://www.scaleway.com/en/pricing/managed-databases/ ; DB FAQ (validated 2025-12-19) https://www.scaleway.com/en/docs/managed-databases-for-postgresql-and-mysql/faq.md ; DB concepts (updated 2025-10-29) https://www.scaleway.com/en/docs/managed-databases-for-postgresql-and-mysql/concepts.md ; storage pricing https://www.scaleway.com/en/pricing/storage/ ; contracts https://www.scaleway.com/en/docs/account/how-to/download-scaleway-contracts.md ; availability https://scaleway.com/en/docs/account/reference-content/products-availability
- OVHcloud PostgreSQL https://www.ovhcloud.com/en/public-cloud/postgresql/ ; backups https://docs.ovhcloud.com/en/guides/public-cloud/databases/backups.md
- Render regions https://render.com/docs/regions ; backups https://render.com/docs/postgresql-backups ; disks https://render.com/docs/disks ; DPA https://render.com/dpa ; DPF https://render.com/changelog/render-achieves-certification-under-the-eu-us-data-privacy-framework ; third-party price review https://jwatte.com/blog/render-com-platform-review.md
- Fly.io regions https://docs.fly.io/reference/regions ; pricing https://docs.fly.io/about/pricing ; MPG https://fly.io/mpg , https://docs.fly.io/mpg ; DPA thread https://community.fly.io/t/request-for-gdpr-data-processing-agreement-dpa/25461
- Railway pricing https://railway.com/pricing ; regions https://docs.railway.com/reference/deployment-regions ; backups https://docs.railway.com/guides/postgres-backups-restores ; PITR https://docs.railway.com/volumes/point-in-time-recovery ; DPA https://railway.com/legal/dpa
- Scalingo https://scalingo.com/pricing , https://doc.scalingo.com/platform/internals/container-sizes
- Kamal proxy https://kamal-deploy.org/docs/configuration/proxy/ ; GlitchTip https://glitchtip.com/documentation/install ; UptimeRobot https://uptimerobot.com/pricing/ ; Better Stack https://betterstack.com/pricing ; Grafana https://grafana.com/pricing/ ; CLOUD Act argument (third-party) https://sota.io/blog/railway-render-flyio-frankfurt-gdpr-cloud-act-eu-alternative-2026
