# Web app architecture: FastAPI on the service layer, live channel, run workers, database, storage

Research for the STACK question web app (D6-D11). Written 2026-10-03 against the repo at master `460e403`.
Nothing in the repo was modified or run; no paid API was called.

Labels: **Fact (code)** = read in the repo, with `file:line`. **Fact (doc)** = from an official page, cited as
[n] in the source list at the end, with the date I read it (2026-10-03) and the page's own date when it shows one.
**RECOMMENDATION** = my judgement. **UNVERIFIED** = not checked; listed again in section 11.

---

## 0. Bottom line

1. **Live channel: Server-Sent Events (SSE) for everything the server pushes, plain HTTP POSTs for everything the
   user does** (reply, Continue, Switch, Stop). The run's event stream already numbers every event from 1
   (`agents/event_stream.py:57-63, 100`) and can answer "everything after event N" (`:133-136`). SSE's built-in
   reconnect sends the last event number back to the server by itself (`Last-Event-ID`) [1], so "resume after a
   dropped connection or a refresh" is almost free. FastAPI has native SSE since 0.135.0, with a keep-alive every
   15 s and the anti-buffering header set for you [2]. WebSocket is the alternative; it would make us write our
   own resume protocol, our own Origin check and our own pings for no gain, since the user's actions are rare,
   ordinary requests.
2. **Where runs execute: keep today's model (one thread per run) but put it behind a small `RunHost` interface,
   so phase 1 runs threads inside the FastAPI process and phase 2 moves the same code into separate "runner"
   processes, without changing the API or the front end.** Generic job queues (Celery, RQ, arq, Dramatiq) are a
   poor fit: our "job" is an interactive sitting that lives for hours, mostly waiting for the user, and their
   defaults re-run or kill such a job (section 4).
3. **Postgres is the only piece of infrastructure to add, and it is also the broker.** A `runs` table (who runs
   which sitting, with a lease), a `run_events` table (the durable transcript, keyed by the same `seq`), a
   `run_commands` table (the user's replies, Stop, Switch), and `LISTEN/NOTIFY` as the doorbell between processes.
   No Redis, no NATS until a measurement says so.
4. **What survives what has to be said honestly.** A page refresh or a second device: yes, fully (phase 1). A
   restart of the web process: yes in phase 2 (runs live in the runner). A restart of the process that holds the
   run: the **conversation in memory is lost**, because each agent's history is a local Python list on the run's
   thread (`agents/concierge_session.py:213`, `agents/planning_session.py:419, 622`). What survives is everything
   already committed on the question's branch plus the transcript in Postgres; recovery is "continue this
   question", which the code already supports (`agents/question_bank.py:1706` `resume_editing_session`). Making the
   live conversation itself survive needs a refactor of the pipeline (section 6.3). This bears on D11 (flag F1).
5. **Uploads (D9) go to an S3-compatible bucket behind a `BlobStore` interface, local folder in phase 1.** Note:
   MinIO, the usual "local S3", is archived since 2026-04-25 [17]; do not build on it (section 8).
6. **Migrations with Alembic from the first table**; autogenerate is a draft to review, never trusted blind [16].

The phases, in one table:

| | Phase 1: local, one user | Phase 2: hosted, first customers | Phase 3: many users |
|---|---|---|---|
| Web | 1 FastAPI process, **exactly one uvicorn worker** | N FastAPI processes behind a proxy with HTTP/2 | same |
| Runs | threads inside the FastAPI process (`InProcessRunHost`) | 1-4 `runner` processes, many runs each as threads (`DbRunHost`) | more runners; per-tenant disks |
| Events | in memory **and** written through to `run_events` | `run_events` + NOTIFY | same; Redis/Valkey Streams only if measured |
| Commands | in-memory queue, as today (`app_service.py:183`) | `run_commands` + NOTIFY | same |
| Database | Postgres 18 in Docker next to the STACK-API | managed or self-run Postgres | same, plus read replica if needed |
| Files | local folder via `BlobStore` | S3-compatible bucket | same |
| Restart survives | refresh, reconnect | + web restart and deploys of the web tier | + runner restarts, if section 6.3 is built |

---

## 1. What the code gives us today (ground truth)

| What | Where | Why it matters here |
|---|---|---|
| Every event has `seq` from 1, kind, data | `agents/event_stream.py:57-63, 100, 111` | SSE `id:` field and resume point, for free |
| "Everything after N" and "wait until news" | `event_stream.py:133-136, 172-183` | the SSE generator's loop body |
| Transcript kinds vs run kinds (waiting, cost, error, finished) | `event_stream.py:43-54` | the run state machine can be derived from events |
| The stream is in memory, never trimmed, gone with the process | `event_stream.py:79-85` | must gain a durable sink (Postgres) and a bounded tail |
| Every transcript record passes through one function | `agents/progress_log.py:42-86` (`emit`) | one place to add the database write |
| Run events pass through one function | `progress_log.py:89-97` (`emit_run_event`) | same |
| Thinking-in-flight is a slot, throttled to 2 updates/s | `agents/live_thinking.py:43, 52-64`; `event_stream.py:140-168` | not an event: needs its own path across processes |
| One sitting = one daemon thread | `agents/app_service.py:252` | daemon threads "are abruptly stopped at shutdown" [12] |
| The user's reply reaches the run through a patched `input()` and a per-run queue | `agents/ui_bridge.py:85-115`; `app_service.py:183, 278` | maps to a "waiting for user" state (section 5) |
| Waiting is already an event, at both ends | `ui_bridge.py:90-93, 101-103` | the run's state is observable without new code |
| Stop is a per-run flag checked between model events and while waiting | `app_service.py:255-264`; `agents/run_control.py:47-75` | works across processes if the flag is set by a command |
| Navigation request is text with a marker on the same queue as replies | `app_service.py:296`; `agents/navigation_request.py:79, 110-116` | the API must send typed commands and refuse a reply starting with the marker |
| Session = id, Anthropic key, log path, settings, stream; falls back to a process default | `agents/session.py:105-122, 180-201` | hosted mode must fail closed (ground_single_user C6) |
| Each agent's conversation is a local list on the run's thread | `concierge_session.py:213, 240-241`; `planning_session.py:419, 622` | the reason a process restart loses the live conversation |
| The Planner commits only at the end of a conversation; the question's XML and metadata live on the branch | `planning_session.py:18-33` | what does survive a restart |
| Resume a branch after a crash | `question_bank.py:1706-1740` | the recovery path after a runner restart |
| Python 3.14.3 on this machine | measured (`python --version`) | `Thread(context=...)` exists since 3.14 [12] |

---

## 2. REST resources

**RECOMMENDATION.** JSON over HTTPS, cookie session (HttpOnly, Secure, SameSite=Lax) set at login (D7), CSRF token
on every state-changing request. Resource names below; the exact shapes belong to the parity work
(`ground_parity.md` section 3).

| Resource | Methods | Notes, tied to the rules |
|---|---|---|
| `/api/me`, `/api/auth/{github,forgejo}/…` | GET, login/callback/logout | identity only (D7: identity separate from repo connection) |
| `/api/repo-connections` | GET, POST, DELETE | a GitHub App installation or a Forgejo token; behind the repo-host interface |
| `/api/banks` | GET, POST, PATCH, DELETE | per user/workspace (replaces `question_banks.json`, `agents/question_banks.py:62-112`); `layout` native/gitsync kept |
| `/api/banks/{bank}/questions` | GET | list, with idnumber and tags (`app_service.py` `BankBrowser.questions/identities`) |
| `/api/banks/{bank}/questions/{path}/versions` | GET | `BankBrowser.versions` |
| `/api/banks/{bank}/questions/{path}/versions/{i}` | GET | **preview only**: returns the XML; records "what the user is looking at" on the sitting so the next message carries the selection note; never creates an issue, branch or PR (standing rule) |
| `/api/sittings` | POST (create, **not started**, nothing billed), GET (mine, with state) | today's `AgentRun(session)` before `start()` (`app_service.py:177-195`) |
| `/api/sittings/{id}` | GET | state, current agent, who is waiting, result summary; no server paths (`ground_parity.md` finding 4) |
| `/api/sittings/{id}/start` | POST `{then?: {bank, path, agent}}` | `AgentRun.start(then=…)` (`:240-253`); the hand-over of `then` moves server-side (parity C1, TODO.md:26) |
| `/api/sittings/{id}/commands` | POST `{type: reply\|continue\|navigate\|stop, …, client_id}` | **typed**, so a typed reply can never be read as a navigation request; `client_id` makes a retried POST harmless (a dropped connection must not send a reply twice) |
| `/api/sittings/{id}/events` | GET, `text/event-stream` | the live channel (section 3) |
| `/api/sittings/{id}/events?after=N&limit=…` | GET JSON | the same events as a page, for history and tests |
| `/api/questions/edits/build`, `/validate`, `/save` | POST | the hand editor (D13-D15); `save` looks the record up server-side by `seq`, never trusts one from the browser |
| `/api/questions/export` | POST → file download | "Save locally" becomes a download, not a server file (`agents/moodle_export.py:92-125`); plus the user's own Moodle import link; no call to Moodle |
| `/api/stack/{render,validate,grade}` | POST | D10 proxy to the internal STACK-API, authenticated and rate-limited |
| `/api/uploads` | POST (get an upload slot), GET, DELETE | D9; section 8 |
| `/api/settings` | GET, PUT | saved per user (D11); the write goes through `use_session` (parity finding 3) |
| `/api/keys` | GET (provider, label, last 4 chars, created), PUT, DELETE | D8: **write-only**, the key itself is never returned |
| `/api/models` | GET | the model catalogue (parity item 22), with "key present / missing" per provider |
| `/api/usage` | GET | from `usage_ledger`; no running cost during a run (standing rule), so the UI shows it only after |

**Stop always available** maps to: `POST commands {type: stop}` is accepted in every state except finished, and
the front end shows the Stop control whenever a sitting is started and not finished, not only while the chat
panel is open (`ground_parity.md` finding 2).

---

## 3. The live channel: SSE or WebSocket

### 3.1 Facts

- **SSE resume is in the standard.** On reconnect the browser sends the last received `id` as the `Last-Event-ID`
  header [1]. The server can set the reconnect delay with `retry:` [1]. The spec itself recommends a comment line
  "every 15 seconds or so" because some proxies drop idle connections [1]. (WHATWG HTML, "Last Updated 2 October
  2026".)
- **EventSource cannot send custom headers**: its constructor takes only `withCredentials` [1]. Authentication is
  therefore the cookie, which a same-origin request carries automatically.
- **FastAPI native SSE since 0.135.0** (`fastapi.sse.EventSourceResponse`, `ServerSentEvent`), with a `ping`
  comment every 15 s when idle, `Cache-Control: no-cache` and `X-Accel-Buffering: no` set automatically; its own
  example resumes from the `Last-Event-ID` header [2][3].
- **Six-connection limit without HTTP/2**: SSE over HTTP/1.1 is limited to 6 open connections per browser and
  domain, across all tabs; marked "won't fix" in Chrome and Firefox. Over HTTP/2 the limit is negotiated (default
  100) [4] (MDN, last modified 2026-09-03). Seven tabs on HTTP/1.1 would freeze the seventh.
- **WebSocket in FastAPI** supports `Depends`, `Cookie`, `Header`, `Query` like any route; the docs' own broadcast
  example "will only work with a single process" and point to `encode/broadcaster` for Redis/Postgres [5].
- **WebSocket security**: browsers send cookies on the WebSocket handshake, which allows Cross-Site WebSocket
  Hijacking unless the server checks the `Origin` header against an allowlist on every handshake; a token in the
  query string lands in access logs; re-validate long-lived sessions (OWASP) [6].
- **Proxies**: nginx closes a proxied connection that sends nothing for 60 s by default, and needs the `Upgrade`
  and `Connection` headers set explicitly for WebSocket [7]. Cloudflare closes idle WebSockets and **restarts its
  servers on releases, which terminates WebSocket connections**; it recommends a keep-alive and session affinity
  [8] (updated 2026-08-14). Its proxy read timeout before a response starts is 125 s, changeable only on
  Enterprise [9] (updated 2026-07-23).

### 3.2 Comparison

| | SSE + POST | WebSocket |
|---|---|---|
| Direction | server → browser; the user's actions are separate POSTs | both ways on one socket |
| Resume after a drop | built in: browser reconnects and sends `Last-Event-ID`; server sends `events_after(seq)` | ours to write: client remembers seq, sends it after reconnect, server replays |
| Auth | the session cookie, same origin; CSRF only matters for the POSTs | cookie + **mandatory Origin allowlist** (CSWSH), or a short-lived ticket in the URL |
| Keep-alive | FastAPI pings every 15 s by itself [2] | ours: ping frames |
| Proxies | plain HTTP; needs buffering off (header set by FastAPI) and HTTP/2 for many tabs | needs Upgrade handling at every hop; dropped by Cloudflare restarts [8] |
| Load balancing | any web process can serve any stream once events are in Postgres | same, but the connection is pinned for its lifetime |
| Fit for our traffic | events are server-born (thinking, replies, status); user acts a few times a minute | its advantage (low-latency client→server) is unused |
| Tests | an HTTP client reads the stream | needs a socket test client |

**RECOMMENDATION: SSE + POST.** Alternatives kept: WebSocket if a later feature needs fast client→server traffic
(collaborative editing of one question); a `fetch()`-based SSE reader if the API ever needs a header (e.g. a
bearer token for a non-browser client); UNVERIFIED which library, if any, to use for that.

### 3.3 How the stream maps onto SSE

- **Durable events** (transcript and run kinds) are sent with `id: <seq>`. On reconnect: read `Last-Event-ID`,
  send `events_after(seq)` from memory (phase 1) or from `run_events` (phase 2), then follow live.
- **Thinking in flight** is a snapshot, not an event (`event_stream.py:22-24`). Send it as `event: live_thinking`
  **without an `id:` line**, so it never moves the resume point. My reading of the spec's parsing rules is that a
  message with no `id` field leaves the last event ID unchanged [1]; mark this UNVERIFIED in browsers until tested.
  Send at most the last 20,000 characters (the cap the Streamlit page uses, `ground_parity.md` C5), and only when
  `live_version` moved.
- **Big payloads**: every draft carries its full XML in the stream (`ground_parity.md` E1). Send the event with a
  reference and let the browser GET the XML; keeps reconnect replays small.
- **Strip server paths** (`bank_root`, `worktree_path`) from every record before it leaves the server (parity
  finding 4). One "display projection" function on the server does this, plus the transcript display rules
  (parity item 8).
- **Wake-up**: `wait_for_news` blocks a thread (`event_stream.py:172-183`). In an async FastAPI route, run it via
  a thread pool (`anyio.to_thread`) with a short timeout (e.g. 10 s) and loop; check `request.is_disconnected()`
  between waits so a closed tab frees its thread. UNVERIFIED: how many concurrent SSE connections the default
  thread pool allows before they queue; size it explicitly. In phase 2 the wake-up is a NOTIFY instead (section 7).
- **Deploy**: give uvicorn a short `--timeout-graceful-shutdown` [13]; open SSE connections are cut, and the
  browser reconnects by itself and resumes from its last id. Nothing is lost because the events are in Postgres.

---

## 4. Where runs execute

### 4.1 The shape of our "job"

A sitting is not a background task. Measured in `ground_single_user.md` section 3: a model call takes a median
13.4 s and up to 310 s, the run is I/O-bound, and **most of a sitting's life is spent waiting for the user** inside
`input()` (`ui_bridge.py:95`), possibly for hours. It holds an in-memory conversation that cannot be rebuilt by
"retrying the task". Re-running it from the start would re-bill every model call. So the properties we need are:
exactly-once start, no automatic retry, no time limit, Stop at any moment, commands delivered to a live thread.

### 4.2 Options

| Option | What it is | Fit |
|---|---|---|
| **A. Threads in the FastAPI process** (today's model) | `AgentRun` thread per sitting, in the web process | Simplest. One process: a crash, a hung `git` subprocess with no timeout (`question_bank.py:636`), or a memory blow-up takes down every run and the web tier; a deploy of the web tier kills every run. Fine for phase 1, single user. **Requires exactly one uvicorn worker**: with `--workers 2` a sitting's SSE request can land in the process that does not hold the run. |
| **B. Own runner processes, many runs each as threads, Postgres as the broker** | same `AgentRun` code inside a `runner` process; it claims new sittings from `runs` with `SELECT … FOR UPDATE SKIP LOCKED` [11], renews a lease, listens for commands | Matches the job's shape exactly. No new infrastructure (Postgres is needed anyway). Web tier and runners deploy independently. We write a small supervisor (claim, lease, heartbeat, drain): a few hundred lines, ESTIMATE. |
| **C1. Celery** | the mainstream Python task queue | Redis broker: an unacknowledged task is **redelivered and executed again** after the visibility timeout, default 1 hour, "again and again in a loop" for long tasks [18]. Windows not supported since 4.x [19]: phase 1 is on Windows. |
| **C2. RQ** | Redis queue | workers need `fork()`: **no Windows** without WSL [20]. |
| **C3. arq** | asyncio Redis queue | README: "**In maintenance only mode**" [21]. Our code is synchronous threads anyway. |
| **C4. Dramatiq** | Redis/RabbitMQ queue, Windows supported [22] | default **10-minute time limit** (the actor is killed), default **20 retries** [23]: both must be switched off for a sitting, at which point it buys nothing over B. |
| **C5. Procrastinate** | Postgres-based task queue, sync and async, Windows how-to, Postgres 13+ [24] | Good for **short** jobs we will also have (indexing an upload for D9, sweeping old worktrees, recomputing usage). Not for the sitting itself, for the same reasons as C1-C4. UNVERIFIED: its retry and timeout defaults. |
| **D. A process or container per run** | one OS process per sitting | ~100 MB per idle sitting, measured (`ground_single_user.md` section 3); only worth it if a feature ever runs user code. |

**RECOMMENDATION: A in phase 1, B from the first hosted deploy, behind one interface so the switch is a config
line.** Use C5 (or B's own table) for the short background jobs D9 brings. Revisit C only if we add many kinds of
short jobs.

### 4.3 The `RunHost` interface

**RECOMMENDATION (design sketch, names illustrative):**

```
class RunHost:
    def create(user, workspace, then=None) -> run_id        # nothing billed
    def start(run_id)
    def command(run_id, kind, payload, client_id)          # reply / continue / navigate / stop
    def events_after(run_id, seq, limit) -> list[Event]
    def wait_for_news(run_id, after_seq, live_version, timeout) -> bool
    def live_thinking(run_id) -> (agent, text) | None
    def state(run_id) -> RunState
```

- `InProcessRunHost` (phase 1) wraps today's `AgentRun` and `EventStream` almost one to one
  (`app_service.py:160-355`), plus a write-through of every event to `run_events`.
- `DbRunHost` (phase 2) does the same through the database; the `runner` process hosts `AgentRun`s and turns
  `run_commands` rows into `reply()`, `continue_build()`, `send_navigation()`, `stop()` calls on them.
- The FastAPI routes only ever talk to `RunHost`. That is what lets phase 2 happen without a rewrite.

### 4.4 Runner details that matter

- **Non-daemon run threads in runners**, and a SIGTERM handler that sets every run's Stop and records the outcome
  `interrupted`. Python's docs: daemon threads "are abruptly stopped at shutdown" and resources such as
  database transactions "may not be released properly" [12]. Today's thread is a daemon (`app_service.py:252`).
- **Context**: `use_session`, `ui_input` and `stoppable` must keep being entered on the run's own thread
  (`app_service.py:337`). On Python 3.14's default (GIL) build a new `Thread` starts with an **empty** context
  unless `context=` is passed; on free-threaded builds it inherits by default [12]. Any helper thread a run starts
  must pass `context=contextvars.copy_context()`.
- **Fail closed**: in server mode `current_session()` must raise when nothing is set, instead of returning the
  process default (`session.py:180-201`; `ground_single_user.md` C6). Otherwise a forgotten `use_session` writes
  one user's lines into nobody's stream, or bills the operator's key.
- **Lease**: the runner sets `runs.worker_id` and `lease_expires_at` and renews it every ~10-30 s (ESTIMATE). A run
  whose lease expired belongs to a dead runner: mark it `interrupted` (never restart it automatically: that would
  bill again). A Postgres session-level advisory lock per run is an alternative: held "until explicitly released
  or the session ends", released automatically when the runner's connection dies [14]. It also fixes the
  worktree prune race (`ground_single_user.md` B6): prune only worktrees whose run holds no lease.
- **Capacity caps per runner** (ESTIMATE 20-40 runs per process, `ground_single_user.md` section 3): a runner
  stops claiming when full. Load-test before quoting a number.
- **Disk affinity**: clones and worktrees live on the runner's local disk (`question_bank.py:904`). With more than
  one runner, either every runner mounts the same persistent volume (simplest), or a sitting is routed to the
  runner that holds its bank's clone. **UNVERIFIED** whether concurrent git operations from two runners on one
  shared clone are safe; the current code retries on lock errors (`question_bank.py:591-593, 638-645`) but was
  written for one machine. Per-tenant clones (`ground_single_user.md` B4-B5) reduce the overlap.
- **Secrets**: the runner decrypts the user's API key itself, per run, from `api_keys`; the web tier never passes
  a plaintext key through the database or a NOTIFY. The key goes on the `Session` only (never `os.environ`,
  `ground_single_user.md` A7) and must be excluded from `repr(Session)` (`session.py:112` is not `repr=False`).

---

## 5. The `input()` dispatcher as a "waiting for user" state

Today a run that needs the user calls `input()`; the dispatcher sets `awaiting`, emits `waiting=True`, blocks on
the run's queue, and emits `waiting=False` when a reply arrives (`ui_bridge.py:85-103`). Three prompts exist: the
Concierge's and Planner's "You:" (`concierge_session.py:262`, `planning_session.py:492, 679`) and the build-round
pause (`planned_authoring.py:686`), plus a delete-branch question (`planned_authoring.py:709`).

**State machine (RECOMMENDATION):**

```
created ──start──▶ working ⇄ waiting_for_user ──▶ finished | stopped | crashed
   (nothing billed)        ▲   (prompt_kind: chat | build_pause | yes_no)
                           └── any state except finished: stop ─▶ stopping ─▶ stopped
runner dies / lease expires ──────────────────────────────────▶ interrupted
```

- `runs.state` is updated from the run events that already exist: `waiting` true/false, `error`, `finished`
  (`event_stream.py:50-53`). One new field is worth adding to the `waiting` event: **which prompt** is open
  (chat, build-round pause, yes/no), so the front end can show the reply box or the Continue button without
  inferring it from the last status line (today the page does, `ui/chat_panel.py:262-287, 431-437`).
- A command is accepted only in the state it fits: `reply` and `navigate` only while `waiting_for_user` (today
  `send_navigation` already refuses otherwise, `app_service.py:293-294`); `continue` only at a build pause;
  `stop` always. Refusals are plain-words errors, not silence.
- **Medium term (RECOMMENDATION, matches `ground_single_user.md` D1):** replace the process-wide `builtins.input`
  patch with an explicit `ask_user(prompt_kind, text)` on the session; there are five call sites. This makes the
  waiting state typed and removes the "a thread with no channel blocks on stdin" trap (`ui_bridge.py:88-89`).
- **Idle sittings** hold a thread and memory (ESTIMATE 5-15 MB, `ground_single_user.md` section 3) while waiting.
  A policy is needed for a sitting nobody answers for a day: e.g. after N hours, stop it at the waiting point
  (nothing is lost that is not already lost on a restart) and show "continue this question". The N is a product
  decision (open question Q3).

---

## 6. Runs that survive a refresh and a restart

### 6.1 What survives what

| Event | Phase 1 (threads in web process, events written to Postgres) | Phase 2 (runners) | Phase 3 (with checkpoints, 6.3) |
|---|---|---|---|
| Page refresh, closed tab, second device | **Survives**: reattach by sitting id, replay from `seq` | same | same |
| Network drop | **Survives**: SSE auto-reconnect + `Last-Event-ID` [1] | same | same |
| Web process restart / deploy | **Run lost** (it lives there); transcript kept in Postgres; branch work kept | **Survives**: runs live in runners; SSE reconnects to another web process | same |
| Runner restart / deploy | n/a | **Conversation lost**, run marked `interrupted`; transcript and committed branch work kept; user offered "continue this question" | **Survives at the last waiting point**: run rebuilt from its checkpoint |
| Machine crash | as web restart | as runner restart; in-flight model call lost (and billed) | same, back to the last checkpoint |
| Postgres lost | history and usage lost; bank (git) unaffected | same; backups are the answer | same |

The bank is the durable record of the work in all cases: questions and their metadata live on the branch and
GitHub (`planning_session.py:18-33`; `question_bank.py:1706-1720` "GitHub is the source of truth").

### 6.2 Deploys while users are mid-sitting

Because a sitting can wait for hours, a runner can never "drain until idle". The options: (a) interrupt waiting
runs at deploy (cheap only once 6.3 exists); (b) blue/green runners: the old runner stops claiming new sittings
and lives on until its sittings end or hit the idle limit; (c) deploy runners rarely, web tier freely.
**RECOMMENDATION:** (c) plus (b) in phase 2; (a) only after 6.3.

### 6.3 Surviving a runner restart for real (phase 3, a pipeline change)

The pipeline is written as one call stack (Concierge loop → Planner conversation → build rounds) whose state is
local variables. To rebuild a run after a restart, at every waiting point save: current agent, each live
agent's `conversation_history`, the bank/question/branch, the build-round counters, and the prompt kind; then
add entry points that start the pipeline **at** that point with that history. Because model prompts are cached
per provider, a rebuilt run's first call may be a full-price cache miss (UNVERIFIED cost impact). This is a real
refactor of `concierge_session.py`, `planning_session.py` and `planned_authoring.py`, and should be co-designed
with Michele; it does not change the API or the front end if `RunHost` is in place. Not needed for phase 1 or 2.

---

## 7. The event stream across processes

### 7.1 Options

| | Postgres table + LISTEN/NOTIFY | Redis / Valkey Streams | NATS JetStream |
|---|---|---|---|
| Durable history | `run_events` rows (we need them anyway for D11 and history) | stream entries, persisted via RDB/AOF [25]; trimmed by `MAXLEN ~` [25] | stream on the server; replay "from a specific sequence number" [27] |
| Wake-up across processes | `NOTIFY run_events, '<run_id>:<seq>'` | `XREAD BLOCK` from last id [25] | consumer push |
| Resume from seq | `WHERE run_id=… AND seq > …` | `XREAD … STREAMS key <last id>` [25] | deliver by start sequence [27] |
| Caveats | payload ≤ 8000 bytes by default; delivered **only on commit**; **not stored** for listeners not connected; queue 8 GB [10] | another server to run, back up and secure; Redis 8+ is RSALv2/SSPLv1/AGPLv3 tri-licensed [26]; Valkey is BSD and Linux Foundation-backed [28] and has stream commands [29] | another server; new operational knowledge |
| New infrastructure | none | Redis or Valkey | NATS |

**RECOMMENDATION: Postgres.** NOTIFY is only the doorbell, never the data: the payload is `run_id:seq`, the
listener then reads the rows. Because notifications are not stored for a listener that was not connected [10],
every SSE loop also re-reads `run_events` after `seq` on (re)connect and on a timer (e.g. every 10 s), so a missed
NOTIFY costs latency, not data. With psycopg 3, a listening connection must be in autocommit mode, and only one of
the two receive methods (generator or handler) should be used [15]. ESTIMATE: one listening connection per web
process, fanning out in memory to that process's SSE clients, is enough for our event rates (a few events per
second per active run). Switch to Valkey Streams only if a load test shows Postgres write or NOTIFY load matters.

### 7.2 The thinking in flight across processes

It updates up to twice a second per active run (`live_thinking.py:43`) and is thrown away at the end of the call,
so it should not go into `run_events`. **RECOMMENDATION:** an `UNLOGGED` table `run_live(run_id, agent, text,
version)`: not written to the WAL, "considerably faster", truncated after a crash, not replicated [30], which is
exactly the durability this data deserves. The runner upserts at the existing throttle and sends a NOTIFY with the
version; the SSE loop reads the row. Alternative: a Valkey key with a short expiry, if Valkey is ever added.

### 7.3 Commands (the other direction)

`POST /commands` inserts a `run_commands` row (with the client's `client_id` as a unique key so a retry is
harmless) and NOTIFYs; the runner holding the run's lease reads unconsumed commands for its runs, applies them to
the `AgentRun`, and marks them consumed. Stop gets the same path; in addition the runner should poll its runs'
commands every few seconds so a missed NOTIFY never delays a Stop for long.

---

## 8. Object storage

**Facts.** A presigned PUT URL lets a browser upload straight to a bucket without credentials, limited to the
creator's permissions; an existing object with the same key is replaced; SDK-made URLs can last up to 7 days [31].
MinIO's community repository was archived on 2026-04-25 ("THIS REPOSITORY IS NO LONGER MAINTAINED"), pointing users
to its commercial products [17]; third-party posts say maintenance mode began in December 2025 and the edition went
source-only (UNVERIFIED beyond the archived README). Garage (self-hosted, S3-compatible) implements presigned URLs,
multipart uploads, CORS and SSE-C, but **not object versioning** [32] (that page's own date reads 2022: UNVERIFIED
for the current release).

**RECOMMENDATION.**
- A `BlobStore` interface (`put`, `get`, `delete`, `presign_put`, `presign_get`). Phase 1: a local folder under a
  per-user data root. Phase 2: an S3-compatible bucket from a hosting provider (UNVERIFIED which one; compare
  price and region for EU users, since uploads may be course material).
- What goes in it: user uploads (D9) and nothing else at first. Exports are generated on request and streamed as a
  download (no need to store them). Question XML stays in git. Event payloads stay in Postgres (kilobytes).
- Uploads: browser asks `/api/uploads` for a short-lived presigned PUT with a server-chosen key
  (`<workspace>/<upload_id>`, never the user's file name), then confirms; the server checks size and type before
  indexing. Downloads are served with `Content-Disposition: attachment`, never inline from our own origin (an
  uploaded HTML file must not run as our page). These two are general web-security practice, not from a cited
  source.
- Do not adopt MinIO for local development; if a local S3 is wanted for tests, Garage is one option (UNVERIFIED
  Windows support), or keep the local-folder `BlobStore` for phase 1.

---

## 9. Database

**Facts.** PostgreSQL 18 is the current release (18.6 docs; 19 is in beta 4 as of 2026-09-24; 13 and earlier are
unsupported) [10][11]. Version 18 has `uuidv7()`, time-ordered UUIDs [33]. pgvector 0.8.7 supports Postgres 13+
with HNSW and IVFFlat indexes [34] (relevant to D9 `chunks`).

**RECOMMENDATION: Postgres 18 from phase 1**, in Docker beside the STACK-API container that phase 1 already runs
(`stack-api/docker-compose.yml`). SQLite for phase 1 was considered and rejected: no LISTEN/NOTIFY, no
`SKIP LOCKED`, no pgvector, and moving dialects later means rewriting migrations, the opposite of "no rewrite".
Use SQLAlchemy 2 Core or ORM with psycopg 3 (UNVERIFIED current versions; pin them as `requirements.txt` already
does for the SDKs).

### 9.1 Schema sketch

`id` columns are `uuid DEFAULT uuidv7()` unless noted. `created_at timestamptz DEFAULT now()` on every table,
omitted below. Constraints are named (Alembic needs that, section 10).

```
users            (id, display_name, email NULL, status, deleted_at NULL)
identities       (id, user_id → users, provider  -- 'github' | 'forgejo:<host>'
                  , provider_user_id, login, UNIQUE(provider, provider_user_id))
web_sessions     (id, user_id, token_hash, expires_at, last_seen_at, user_agent)  -- the login cookie
workspaces       (id, name, kind 'personal'|'team', owner_user_id)
workspace_members(workspace_id, user_id, role 'owner'|'editor'|'viewer', PRIMARY KEY(workspace_id, user_id))
repo_connections (id, workspace_id, host_kind 'github_app'|'forgejo', host_base_url,
                  installation_id NULL, account_login, secret_ref NULL  -- encrypted token row, never plaintext
                  , status)
banks            (id, workspace_id, repo_connection_id, owner, repo, default_branch DEFAULT 'main',
                  layout 'native'|'gitsync', display_name, UNIQUE(workspace_id, display_name))
                  -- local clone path is derived on the runner, never stored or sent to the browser
sittings / runs  (id, workspace_id, user_id, bank_id NULL, state, prompt_kind NULL, current_agent,
                  then_request jsonb NULL, worker_id NULL, lease_expires_at NULL,
                  started_at, finished_at, outcome NULL, error_category NULL, error_text NULL,
                  settings_snapshot jsonb, last_seq int DEFAULT 0)
run_events       (run_id → runs, seq int, kind text, data jsonb, at timestamptz,
                  PRIMARY KEY(run_id, seq))     -- the transcript; server paths stripped before display, not here
run_commands     (id, run_id, kind 'reply'|'continue'|'navigate'|'stop', payload jsonb,
                  client_id text, consumed_at NULL, UNIQUE(run_id, client_id))
run_live         UNLOGGED (run_id PRIMARY KEY, agent, text, version int)   -- thinking in flight
run_checkpoints  (run_id, seq, state jsonb)     -- phase 3 only (section 6.3)
selections       (run_id PRIMARY KEY, bank_id, relative_path, version_index, told boolean)
                  -- "what the user is looking at", sent with the next message (parity B5)
uploads          (id, workspace_id, user_id, object_key, original_name, mime, size_bytes, sha256,
                  status 'pending'|'ready'|'failed'|'deleted')
chunks           (id, upload_id, ordinal, text, tsv tsvector, embedding vector(<dim>) NULL)
                  -- D9; dimension and model belong to the retrieval design, not here
usage_ledger     (id, run_id NULL, user_id, workspace_id, agent, provider, model,
                  input_tokens, output_tokens, cache_read_tokens, cache_write_tokens,
                  cost_usd numeric(12,6), price_table_version, key_source 'byok'|'platform', at)
                  -- append-only; never updated
api_keys         (id, owner_kind 'user'|'workspace', owner_id, provider, label, base_url NULL,
                  ciphertext bytea, wrapped_dek bytea, key_version, last4, last_used_at,
                  UNIQUE(owner_kind, owner_id, provider, label))
settings         (scope 'user'|'workspace', owner_id, data jsonb, version int, PRIMARY KEY(scope, owner_id))
audit_log        (id, user_id, action, target, at)   -- key added/removed, bank connected, PR opened
background_jobs  (if Procrastinate is not used: id, kind, payload, state, attempts, run_after)
```

Notes tied to the code and the rules:
- `usage_ledger` replaces the shared CSV journal that has no user column (`agents/pipeline_usage_log.py:60-75`)
  and whose writer swallows every error (`:129, 170`). In metered mode a failed ledger write must stop the run,
  not be ignored (`ground_single_user.md` A8). The `cost` run event (`agents/backend_router.py:186`) is the hook.
- `api_keys` stores a map per provider, because BYOK must cover every provider, not only Anthropic (today only
  the Anthropic key is per session, `session.py:108-112`; others come from `os.environ`,
  `agents/openai_backend.py:317, 330`). `base_url` for a user's own OpenAI-compatible endpoint needs SSRF checks
  (`ground_single_user.md` A6). Keeping this per provider is what keeps the app model-agnostic.
- `banks.layout` keeps the gitsync layout first-class (CLAUDE.md: every bank read/write takes a `layout`).
- `runs.settings_snapshot` records which model and effort each agent used, for support and for usage disputes.
- Penalty 0, import-safe XML and "no Moodle call" are rules on the question content and the bank write path; the
  schema does not weaken them. The export endpoint returns a file and the user's own import link only.
- Retention (UNVERIFIED legal requirement; a question for whoever handles terms and privacy): `run_events` holds
  users' plan text and thinking; decide how long to keep it and allow deletion per user.

---

## 10. Migrations

**Facts.** Alembic 1.20 docs: autogenerate detects added/removed tables and columns, nullability, basic indexes,
unique and foreign keys; it cannot detect table or column renames (they come out as drop + add) nor anonymous
constraints, and "it is always necessary to manually review and correct the candidate migrations" [16].

**RECOMMENDATION.**
- Alembic from the very first table; a `naming_convention` on the SQLAlchemy `MetaData` so every constraint has a
  name autogenerate can follow.
- Each migration reviewed by a person (rename = edit by hand). A test that runs `upgrade head` on an empty
  database and `downgrade` one step, in the suite; it must not need Docker by default (CLAUDE.md: `tests/` needs
  no Docker), so mark it `slow` and run it where Postgres is available. UNVERIFIED how best to give CI a Postgres.
- Run migrations as a separate deploy step before starting the new web and runner processes, never on every app
  start (several processes would race). Changes that old code cannot read (drop or rename a column) go in two
  steps: add the new shape, deploy, then remove the old one. General practice, not from a cited source.

---

## 11. Flags on the decided items

- **F1 (D11, expectation):** "runs surviving a page refresh" is cheap and in phase 1. "Surviving a server
  restart" is true for the web tier from phase 2, but a restart of the process holding a run loses that run's
  live conversation until section 6.3 is built, because histories are local lists
  (`concierge_session.py:213`, `planning_session.py:419, 622`). The committed work and the transcript survive.
  Worth stating to Michele before the D11 design is written, so "survives a restart" is not promised loosely.
- **F2 (D6):** the service layer cannot be wrapped as is for a hosted server: its event stream is memory-only and
  unbounded (`event_stream.py:79-85`), its run thread is a daemon (`app_service.py:252`), its errors are a string
  (`app_service.py:351`), and its result is a Python object. None of this reopens D6; it is the work D6 implies.
- **F3 (D6, phase 1 constraint):** while runs live inside the web process, uvicorn must run with one worker
  (`--workers` defaults to `$WEB_CONCURRENCY` or 1 [13]); a second worker would split SSE from its run.
- **F4 (D7, repo-agnostic):** runners run `git` and `gh` as the server's OS user today
  (`question_bank.py:636`, about 25 `gh` call sites, `ground_single_user.md` B1-B2). The architecture above assumes
  the repo-host interface replaces `gh` on the server path; otherwise Forgejo users get no PRs and every user acts
  as the operator.
- **F5 (D8, model-agnostic):** BYOK must be per provider from the start (schema above). Building it Anthropic-only
  first would weaken model-agnosticism (`ground_single_user.md` A3-A5). Nothing in this architecture depends on a
  provider-specific feature; avoid adopting one (for example a vendor's own background-run API) for durability.
- **F6 (Windows phase 1):** Celery and RQ do not run on Windows [19][20]; this alone rules them out for phase 1.
- **F7 (navigation marker):** the reply path must be typed, or a user typing `[[interface-navigation]]` + JSON is
  read as a navigation request (`navigation_request.py:79, 110-116`; parity finding 5).
- **F8 (MinIO):** archived [17]; anything in the plans that says "MinIO for local S3" should be changed.
- **F9 (Stop always available):** the API accepts Stop in every state but finished; the front end must show it
  whenever a sitting is started, not only inside the chat panel (parity finding 2).

---

## 12. Open questions for Michele

1. Phase 1: is Postgres in Docker acceptable on your machine (Docker is already needed for the STACK-API)?
2. Should a sitting be one per browser tab (today, `ui/tab_state.py`) or one per user that every tab and device
   joins (what D11 implies)? The API above supports both; the front end has to pick.
3. How long may a sitting wait for an answer before it is stopped at its waiting point and offered as "continue
   this question" (section 5)? An hour, a day, never?
4. Is "continue this question" after a restart good enough for the first customers, or is surviving a restart
   mid-conversation (section 6.3, a pipeline refactor) a launch requirement?
5. Metered mode: if recording usage fails, stop the run (safe for billing) or continue and reconcile later?
6. How long to keep transcripts (they contain thinking and plan text), and must users be able to delete them?
7. Hosting region for the database and bucket (EU teachers' course material)?

---

## 13. UNVERIFIED list

1. That an SSE message without an `id:` field leaves the browser's last event ID unchanged in all major browsers
   (my reading of the spec [1]; test it).
2. How many concurrent SSE connections FastAPI/Starlette's default thread pool serves when each waits in
   `wait_for_news` via a worker thread; needs sizing and a test.
3. Which fetch-based SSE client to use if headers are ever needed.
4. Whether concurrent git operations from several runner processes on one shared clone are safe.
5. Procrastinate's default retry and timeout behaviour, and its current version.
6. Current versions of SQLAlchemy and psycopg to pin.
7. Garage's current S3 feature set (the page I read carries a 2022 date) and Windows support.
8. Which S3-compatible provider and region to use, and their prices.
9. Capacity numbers (runs per runner, NOTIFY and `run_events` write load, STACK-API throughput): estimates only,
   from `ground_single_user.md`; a load test is needed before any capacity is quoted.
10. The cost impact of a cache miss when a run is rebuilt from a checkpoint (section 6.3).
11. MinIO's maintenance-mode and source-only dates (only the archive on 2026-04-25 is from the official repo).
12. Legal retention requirements for transcripts and uploads.
13. How best to give the test suite a Postgres for the migration test without breaking the "no Docker" rule.

---

## Sources (all accessed 2026-10-03)

1. WHATWG HTML Living Standard, Server-sent events: https://html.spec.whatwg.org/multipage/server-sent-events.html (Last Updated 2 October 2026)
2. FastAPI tutorial, Server-Sent Events (added in 0.135.0): https://fastapi.tiangolo.com/tutorial/server-sent-events/
3. FastAPI reference, `fastapi.sse`: https://fastapi.tiangolo.com/reference/sse/
4. MDN, Using server-sent events: https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events (last modified 2026-09-03)
5. FastAPI, WebSockets: https://fastapi.tiangolo.com/advanced/websockets/
6. OWASP WebSocket Security Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/WebSocket_Security_Cheat_Sheet.html (no date shown)
7. nginx, WebSocket proxying: https://nginx.org/en/docs/http/websocket.html
8. Cloudflare, WebSockets: https://developers.cloudflare.com/network/websockets/ (updated 2026-08-14)
9. Cloudflare, Error 524: https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-524/ (updated 2026-07-23)
10. PostgreSQL 18 docs, NOTIFY: https://www.postgresql.org/docs/current/sql-notify.html (18.6)
11. PostgreSQL 18 docs, SELECT (locking clause, SKIP LOCKED): https://www.postgresql.org/docs/current/sql-select.html
12. Python 3 docs, threading (Thread `context`, daemon threads): https://docs.python.org/3/library/threading.html
13. Uvicorn settings: https://uvicorn.dev/settings/
14. PostgreSQL 18 docs, explicit locking (advisory locks): https://www.postgresql.org/docs/current/explicit-locking.html
15. Psycopg 3, asynchronous operations and notifications: https://www.psycopg.org/psycopg3/docs/advanced/async.html
16. Alembic 1.20, autogenerate: https://alembic.sqlalchemy.org/en/latest/autogenerate.html
17. MinIO GitHub repository (archived 2026-04-25): https://github.com/minio/minio
18. Celery 5.6.3, Redis broker (visibility timeout): https://docs.celeryq.dev/en/stable/getting-started/backends-and-brokers/redis.html
19. Celery FAQ (Windows): https://docs.celeryq.dev/en/stable/faq.html
20. RQ docs (fork, Windows; Redis >= 5, Valkey >= 7.2): https://python-rq.org/docs/
21. arq README (maintenance only mode): https://github.com/python-arq/arq
22. Dramatiq, motivation (comparison table incl. Windows): https://dramatiq.io/motivation.html
23. Dramatiq user guide (10-minute default time limit, 20 retries): https://dramatiq.io/guide.html
24. Procrastinate docs: https://procrastinate.readthedocs.io/en/stable/
25. Redis docs, Streams (as of Redis 8.6): https://redis.io/docs/latest/develop/data-types/streams/
26. Redis licenses: https://redis.io/legal/licenses/
27. NATS docs, JetStream: https://docs.nats.io/nats-concepts/jetstream
28. Valkey home (BSD, Linux Foundation, 9.1.2 of 2026-09-01): https://valkey.io/
29. Valkey, XADD: https://valkey.io/commands/xadd/
30. PostgreSQL 18 docs, CREATE TABLE (UNLOGGED): https://www.postgresql.org/docs/current/sql-createtable.html
31. AWS S3 user guide, uploading with presigned URLs: https://docs.aws.amazon.com/AmazonS3/latest/userguide/PresignedUrlUploadObject.html
32. Garage, S3 compatibility: https://garagehq.deuxfleurs.fr/documentation/reference-manual/s3-compatibility/
33. PostgreSQL 18 docs, UUID functions (`uuidv7`): https://www.postgresql.org/docs/current/functions-uuid.html
34. pgvector README (0.8.7): https://github.com/pgvector/pgvector
