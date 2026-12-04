# STACKER

The code lives on IDEMS's Forgejo: <https://git.idems.international/IDEMSInternational/STACKER>.
[github.com/MichelePancera/STACKER](https://github.com/MichelePancera/STACKER) is a mirror of it:
the tests run there, and the problems the app reports arrive there as issues. Every change is made
on Forgejo. (STACKER is a working name.)

A question-bank management system for STACK (Moodle math question type) questions, built around a multi-agent authoring loop (Concierge/Planner/Retriever/Author). This is also a vehicle for Michele to learn how multi-agent systems work, so it's being built incrementally, with small, disposable experiments before anything becomes "the real pipeline."

For the full history of decisions and the reasoning behind them, see [`PROJECT_LOG.md`](PROJECT_LOG.md) (earlier months in [`log/`](log/)). For a visual overview of the current architecture and where it's headed, see [`docs/architecture.html`](docs/architecture.html). What's left to do is in [`TODO.md`](TODO.md), and the rules for changing the code (tests, the bank's import-safe XML, no Moodle connection) are in [`CLAUDE.md`](CLAUDE.md).

## The web app: what hosting it will need (for IDEMS)

*Written 2026-10-07 for IDEMS, who will run the servers. The full plan is [`docs/webapp_plan.md`](docs/webapp_plan.md) (§5 architecture, §7 data, §8 hosting); the technical detail is [`docs/webapp/tech_plan.md`](docs/webapp/tech_plan.md) §10.*

**What it is.** An IDEMS web service where maths authors write, check and manage STACK questions, by hand or with AI agents, or a mix. Their questions live in a **bank**, a git repository on the author's own GitHub (Forgejo later). No AI key is needed to start; opening or previewing anything never bills or writes anything.

**Where it stands.** It runs on Michele's machine only, for one user: browse a bank, student preview, edit by hand, check with STACK, add to the bank, download for Moodle, and the agents (plan, build, review). There is no login, no database and no hosted deployment yet. Nothing below is built for hosting yet; it is what the code is being shaped for, so the choices are cheap to make now.

**What runs (phase 2: a few invited authors).**

```
 Browser: React pages + a STACK preview box (separate address, no app cookies)
    ▼  HTTPS requests + a live event feed (numbered events, reconnect resumes)
 FastAPI server (Python, webapp/server/) ──▶ STACK-API (STACK_API_URL)
    │ agent conversations as background     ──▶ GitHub (each author's own access)
    │ jobs, threads inside this one process ──▶ AI providers (each author's own key)
    ▼                                       ──▶ Moodle (optional, later; fixed outgoing IP)
 Postgres · bank working copies on disk · uploaded files (storage bucket)
```

| Piece | Requirement |
|-------|-------------|
| **Web server** | One FastAPI process, **one worker**: agent conversations run as threads inside it and hold state in memory. Separate run workers come later, at about 5 conversations at once or a second machine (estimate). A crash ends every live conversation, so deploys go at a quiet hour. |
| **Pages** | Static files built by Vite (`webapp/web/`, Node.js 20+ to build). Served by anything; no Node at runtime. |
| **STACK-API** | The validator/preview engine, Docker (`stack-api/docker-compose.yml`). **Intel/AMD only**: its images are built for nothing else (measured). ~225 MB idle. Could be IDEMS's existing Cloud Run instance instead, if it can take build traffic (each build makes several checks) and stay awake (it took 5.8 s on a cold call). |
| **Database** | Postgres in the EU, encrypted at rest, restore to any minute preferred. Arrives in phase 1 (local Docker first); every table carries a workspace column from the first migration. |
| **Disk** | Each author's working copy of each bank: 1-5 MB fresh, ~10 MB active (measured). 1,000 authors × 3 banks ≈ 30 GB before idle copies are evicted (bank copies after 60 days idle, work folders after 14). |
| **Memory** | Server ~95 MB, each git command 8-28 MB for under 2 s, each open conversation 10-20 MB (estimate), the planned virus scanner for uploads 3-4 GB (the biggest). 10 users fit easily on 8 GB; 100 fit tightly with the scanner on the same machine. A load test comes before inviting anyone: concurrent conversations aren't measured yet. |
| **Uploads** | A private storage bucket (authors' course material the agents can search; phase 3). |
| **Outbound network** | GitHub API and git over HTTPS; the AI providers the authors pick (xAI, Anthropic, DeepSeek, OpenRouter, more later); the STACK-API. For the optional Moodle sync: **one fixed outgoing IP, kept across rebuilds**, because Moodle admins will allow only that address; https only, internal addresses refused. |
| **Moodle sync (optional, later)** | The server runs Moodle's `qbank_gitsync` CLI scripts (PHP) as a sealed package under its own OS account, one sync at a time, with each author's own Moodle token. Not every bank uses it: banks also feed PreTeXt textbooks. |
| **Location** | Everything in the EU (GDPR; no student data is ever stored). |

**Secrets.** Authors' AI keys, GitHub access and Moodle tokens are stored encrypted in Postgres, and encrypted a second time with a **master key kept outside the database and its backups**; never sent back to the browser, never in logs. On the server the fallback to a local `.env` is switched off: the server refuses to start next to one, and stops rather than guess whose key to use. Error reports go out without request bodies.

**Users kept apart.** Everything belongs to a workspace (at first, one per author). One permission check on the server guards every route, and a test fails any route that skips it. The browser never sends file paths, only ids the server checks. Automated tests log in as user A and try to reach user B's things.

**Login.** GitHub through a GitHub App at launch; the account model already treats GitHub as one linked identity, so an institution's login or e-mail can be added later without a rewrite. Sessions last 7 days idle, 30 at most.

**Operations wanted.** Deploys only of versions whose tests passed (Claude Code gets a limited account, never the deploy one); error reports (Sentry EU or self-hosted, to decide); an uptime check; an encrypted nightly backup elsewhere plus a restore drill; alerts to Michele's e-mail. Expected effort once hosted: about half a day to a day a week (estimate).

**Questions for IDEMS** (plan §8.1):
1. Which cloud, and can we have a managed EU Postgres with point-in-time restore?
2. The STACK server: which STACK version, how much test traffic it can take, and can it stay awake?
3. A fixed outgoing IP for Moodle traffic, kept across rebuilds?
4. Error reports: Sentry EU (account data in the US) or self-hosted?
5. Where the restore drill runs, and who holds the master key's offline copy (rec: Michele and IDEMS)?
6. How deploys are gated on passing tests, and what limited access Claude Code gets.

**A desktop app first (2026-10-08).** Before hosting, the same pages and server are being packaged as a Windows app (Electron) that uses IDEMS's STACK server; the web app stays the goal. Plan and the questions for IDEMS about the STACK server: [`docs/desktop_plan.md`](docs/desktop_plan.md).

**To try it now** (one machine, no hosting): see step 7 below, "The web app"; `python -m webapp.server.standin --port 8000` runs it with a made-up bank and no keys, Docker or GitHub.

## Setup — running this yourself from scratch

This section is for anyone setting the pipeline up on their own machine, from nothing. There are four separate things to set up: this repo's Python code, a question-bank git repo (where questions actually get read and written), a running STACK-API instance (the validator), and API credentials. None of them are optional — the pipeline touches all four on a normal run.

Step 3 covers both cases: joining an existing bank as a collaborator (the normal case if you're working alongside others on the same question set), or creating your own separate one (if you want full independence).

Each collaborator uses **their own** AI-provider API keys (step 5, `.env`, gitignored, never shared or committed) — sharing a question bank doesn't mean sharing billing.

> **Not tied to Anthropic.** The agents are model-agnostic (see *Design principles* below): each agent's model is its own setting, changeable in the UI dropdown or with `/model`. Today the pipeline can run on four hosted providers, or on an open model on your own server:
>
> | Provider | Models | Key in `.env` |
> |----------|--------|---------------|
> | **xAI** | Grok 4.6 — the current default for Concierge, Planner and Author | `XAI_API_KEY` |
> | **Anthropic** | Claude (Haiku, Sonnet, Opus) — the default for the Retriever | `ANTHROPIC_API_KEY` |
> | **DeepSeek** | DeepSeek V4 Pro | `DEEPSEEK_API_KEY` (optional) |
> | **Your own server** (open weights) | Qwen3 30B-A3B, Apache-2.0, see [Running the open Qwen model](#running-the-open-qwen-model) | `QWEN_BASE_URL` (no key needed) |
> | **Your own computer** (open weights) | Gemma 4 E2B and Gemma 4 12B, Apache-2.0, see [Small models on your own computer](#small-models-on-your-own-computer) | `LOCAL_MODEL_BASE_URL` (no key needed) |
> | **OpenRouter** (hosted) | Open weights: Qwen3.8 27B, Qwen3.5 27B, GLM-5.3, DeepSeek V4.1 Flash, gpt-oss-120b. Also Kimi K3.1 Pro. See [Open models through OpenRouter](#open-models-through-openrouter) | `OPENROUTER_API_KEY` (optional) |
>
> More providers are planned. Any OpenAI-compatible API is the easiest to add (`agents/openai_backend.py`). With the default settings you need an xAI key **and** an Anthropic key. You only need the key for each provider you actually use.

Budget about 20 minutes, most of which is Docker pulling images.

### 1. Prerequisites

Install these first — the pipeline shells out to all of them, so it can't work around a missing one.

| What | Why | Check it's working |
|------|-----|--------------------|
| **Python 3.11+** | Runs everything here. | `python --version` |
| **git** | Every question read/write is a real git operation. | `git --version` |
| **[GitHub CLI (`gh`)](https://cli.github.com/)** | Opens, updates and merges the PRs the pipeline works through. | `gh --version` |
| **Docker Desktop** (or any Docker engine) | Runs the STACK-API validation service. | `docker ps` |
| **API keys for the AI providers you'll use**, billing enabled (defaults: xAI + Anthropic; see the table above) | Every run makes real, billed API calls. | [console.x.ai](https://console.x.ai), [console.anthropic.com](https://console.anthropic.com/), [platform.deepseek.com](https://platform.deepseek.com) |

Then authenticate `gh` against your own GitHub account:

```
gh auth login
gh auth status     # should show your account, with no warnings
```

All git/GitHub operations in this codebase shell out to `git`/`gh` directly (see `agents/question_bank.py`) rather than using a Python library — deliberately, so every operation is one you could also run by hand. That does mean both tools genuinely have to be installed and authenticated; there's no fallback path.

> **On cost:** every pipeline run makes real, billed API calls to whichever providers your agents are set to, and there is no mock, dry-run or offline mode for a full run. Measured in October 2026, one question end to end cost **about $0.50 on the default models**, and roughly $0.75–2.50 with Claude Sonnet in their place. The number of Author↔STACK-API build rounds drives most of the variation. Each run's cost is written to your local `experiments/pipeline_usage_log.csv`. Set a spend limit on your API key before your first run if that matters to you.

### 2. Clone this repo and install Python dependencies

```
git clone https://git.idems.international/IDEMSInternational/STACKER.git
cd STACKER
```

A virtual environment is recommended (both `venv/` and `.venv/` are already gitignored):

```
python -m venv .venv

# macOS/Linux:
source .venv/bin/activate
# Windows PowerShell:
.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

(`requirements.txt` is intentionally minimal, with a comment saying why each package is there. The two AI SDKs, `anthropic` and `openai`, are pinned to exact versions, because the backends depend on their exact streaming and tool-call formats.)

### 3. Set up the question bank (a separate GitHub repo)

The pipeline reads and writes STACK questions in a **separate** git repo, not this one. This repo holds the pipeline; the bank holds its output. Keeping them apart is the whole design: a session's work lives on a real branch and is committed back to it (`agents/question_bank.py`), so GitHub — not in-process state — is where a question's history actually lives.

Each question is a set of files in its own folder under `questions/` — this project's own convention (a bank already managed by Moodle's `qbank_gitsync` plugin uses a different layout instead; see Option C below):

```
questions/<category>/<question_name>/
    <question_name>.xml               ← the STACK question itself (Moodle XML)
    <question_name>_logs.md           ← append-only record of what each agent did and why
    <question_name>_description.md    ← living description of the question's current state
```

Three ways to get a bank — pick one:

#### Option A: join an existing bank as a collaborator

The normal case if you're working alongside others on the same question set. Someone with admin rights on the bank repo adds you as a collaborator (`gh api --method PUT repos/<owner>/<repo>/collaborators/<your-username> -f permission=push`, or the GitHub web UI — Settings → Collaborators). You'll get an email invite; accept it, then clone:

```
git clone <bank-repo-url>
cd <bank-repo-name>
```

Everyone with push access shares the same `main` and works through the same PR flow (see "What the pipeline will do to it" below) — nothing about the pipeline changes based on how many people are using a bank.

#### Option B: create your own, separate bank

If you want full independence instead — your own bank nobody else touches. From a directory **outside** this repo (a sibling folder is ideal — never nest it inside `STACKER`, which would leave it inside the wrong git repo):

```
gh repo create my-stack-questions --private --add-readme --clone
cd my-stack-questions
```

That's already a working bank — you can stop here. The pipeline creates `questions/` and everything under it on its first commit (verified directly against a fresh, empty repo), so nothing else is strictly required.

Optionally, add the `questions/` folder up front so the repo shows its intended shape from day one rather than looking empty. Git can't track an empty folder, so it needs a placeholder file:

```
mkdir questions

# macOS/Linux:
touch questions/.gitkeep
# Windows PowerShell:
New-Item -ItemType File questions/.gitkeep

git add questions/.gitkeep
git commit -m "Add empty questions/ folder"
git push
```

#### Option C: point at a bank Moodle's `qbank_gitsync` plugin already manages

If you (or your team) already sync a Moodle question bank to a git repo via Moodle's [`qbank_gitsync`](https://github.com/maths/moodle-qbank_gitsync) plugin, this pipeline can read and write questions in that same repo directly — no separate bank needed. Its layout is different from the folder-per-question convention above: each question is a single flat XML file, in folders that mirror your Moodle category tree (e.g. `top/<category>/<question_name>.xml`), alongside gitsync's own category-marker files and a local, gitignored manifest linking each file to its real Moodle question. Nothing here creates or converts a gitsync repo — you set that up the normal gitsync way first, then just clone it and tell the pipeline about it (step 5 covers the one extra setting this needs).

Worth knowing about this option specifically:

- **Actually syncing with Moodle stays entirely gitsync's own job.** This pipeline reads and commits questions to the repo like any other bank — branches, PRs, the same review flow — but never runs gitsync's own `importrepotomoodle.php`/`exportrepofrommoodle.php` scripts itself. You still run those yourself, the same way you already do, to move real changes to and from Moodle.
- **A gitsync question is never auto-reorganized.** The folder-per-question tidying this pipeline does for its own convention (moving an older, flat question into its own folder the first time it's edited) is switched off entirely for a gitsync bank — moving a file would leave gitsync's own manifest pointing at the wrong place.
- **Deleting or renaming an existing gitsync-tracked question is refused.** Same reason as above — do that through gitsync/Moodle directly, not through this pipeline.

#### Either way

Note the clone's full local path (`pwd`, or `Get-Location` on PowerShell) — you'll need it in step 5.

**Want more than one bank?** Repeat step 3 for each one, note every local path, then list them all in `question_banks.json` (step 5 covers this) — Concierge reads from and works in every bank you list, by name, and every action it takes on a bank names one of them. A single, ordinary-layout bank needs nothing beyond `QUESTION_BANK_ROOT` in step 5; `question_banks.json` is needed once there's more than one bank, or the one bank is a gitsync bank (Option C above).

Two hard requirements any bank must satisfy, worth knowing whether you joined one or made your own:

1. **Its default branch must be named `main`.** `agents/question_bank.py` references `origin/main` directly throughout, so a repo whose default branch is `master` will fail. `gh repo create` uses `main` by default; confirm any repo with `gh repo view --json defaultBranchRef`.
2. **Your `gh` account needs push access**, and the repo must allow merge commits (GitHub's default) — approved work is merged with `gh pr merge --merge`.

Private or public is entirely your call; the pipeline doesn't care.

#### What the pipeline will do to it

Worth knowing before you point real work at it — same behavior regardless of whether the bank is shared or yours alone. On a normal session it: creates a `question-edit/...` branch, commits to that branch and pushes it, opens a PR, updates that PR as the work progresses, and then — **only** at the moment a user personally approves the result in that same session — merges the PR into `main` and deletes the branch. If a session is abandoned instead, the PR is closed unmerged.

That's the normal authoring flow (Planner → Retriever → Author). It never pushes to `main` directly there — the single merge into `main` is the one deliberate, user-gated exception, and it's reversible through GitHub's own history — see the docstring at the top of `agents/question_bank.py` for the full reasoning. On a shared bank, this means two collaborators' sessions are just two ordinary parallel branches/PRs — nothing pipeline-side coordinates between them beyond what GitHub itself already does.

**Separately, Concierge itself has full admin power over a bank's repo** (2026-07-23) — it can read, write, or delete any file in it, and create, delete, or merge branches straight into `main`, no PR, on top of the flow above. This is real, immediate power with no code-level gate behind it: the only thing standing between a user's message and Concierge actually doing one of these is its own read of whether that message is an explicit, current request for that exact action (see `agents/concierge.py`'s "Full repo admin power" prompt section, and PROJECT_LOG.md for the full reasoning behind not adding a stricter check).

#### The open bank (every STACKER reads it)

Besides your own banks, the app reads the **open bank**: a shared bank of STACK questions with their plans, seeded from STACK's own question library (HELM left out), which the Planner's similar questions search and the AI author's examples come from. Its search indexes are committed in it (`index/plan_library.json`, `index/examples_catalog.json`), so nothing needs building. It is public on GitHub, `IDEMSInternational/STACKER-open-bank`; a community question you send arrives there as a pull request.

**The app copies it by itself**: when the server starts, or the first time it is needed, it clones it in the background into its own folder (`~/.stacker/open-bank/`, or the desktop app's data folder; `OPEN_BANK_HOME` puts it elsewhere), and pulls it, fast-forward only, at most once a day. Its address is `OPEN_BANK_URL` (blank: IDEMS's repo). No login is needed. If it can't copy it, it says why (the Planner, the desktop app's Setup and Settings › Banks, `status()` below).

*Optional: a clone of your own.* If you work on the open bank itself (`tools/build_open_bank.py`), clone it by hand with `git clone <address>` and put its full local path in `OPEN_BANK_DIR` in step 5: the app then reads that folder and never pulls or changes it, so `git pull` it yourself now and then. Your own banks are indexed on your computer, by the app, without being asked (`reference/plans/private_index.json`, untracked): their questions never go into the open bank. Without the open bank the app still works, and says it is missing (the Planner, the desktop app's Setup).

#### The community banks (read beside it)

The app also reads the **community banks**: STACK banks their communities shared (statistics, calculus, linear algebra and others), each checked by STACKER, with only the questions that passed and one copy of each, in a public repo of its own on GitHub (`IDEMSInternational/STACKER-bank-<name>`; their authors state no licence). The list is `definitions/banks/community_banks.json`; `COMMUNITY_BANKS` replaces it (addresses separated by commas, or `off`), and Settings › Banks edits it. The app copies and updates them as it does the open bank, into `community/` beside its copy, with git's long paths on (some plans' paths pass Windows' 260 characters). A bank it can't copy is simply not read, and Settings › Banks says why. `COMMUNITY_BANK_DIRS` names clones of your own instead (`;` between folders; a folder holding several counts as each), never pulled or changed. Each bank is built with `tools/check_open_bank.py --bank`, `tools/community_duplicates.py` and `tools/build_community_bank.py`.

### 4. Start the STACK-API validation service

This is a standalone Docker service (NOT a full Moodle install) that actually renders questions and runs their test cases — it's what the Author↔STACK-API build loop calls to check a draft really works, not just that it looks right.

```
cd stack-api
docker compose up -d
```

This brings up two containers (`stackmaths/stackapi` + `mathinstitut/goemaxima`) and exposes the API on `http://localhost:3080`. The first run pulls both images, which takes a few minutes. The `stack` one is STACK's own image with one addition we build on top of it (`stack-api/Dockerfile`): it keeps each question's compiled form between calls, as Moodle does, so a large question previews in about 0.35 s instead of 3.7 s. After a change in `stack-api/`, rebuild it with `docker compose up -d --build`. Give it a minute to finish starting, then confirm:

```
docker ps                                                          # both containers running
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:3080     # prints 301
```

`301` is the healthy answer here — the service redirects on its root URL. Anything that *responds* means it's up; a connection-refused (or a hang) means it isn't ready yet.

If port 3080 is already taken on your machine, change the host side of the port mapping in `stack-api/docker-compose.yml` (e.g. `'3081:80'`) and set `STACK_API_URL` to match in step 5.

The same Docker also runs the Python sandbox of the `variant_lists` code tool (off by default), where an assistant's Python, which makes a question's variants as a list, runs with no network and no disk (`sandbox/python/`, `agents/python_sandbox.py`). Nothing to start: the app builds its image the first time a build needs it (about half a minute) and starts one short-lived container per script. Without Docker the list is written by hand instead, and the review says so.

No Moodle course or category setup is needed — the API is self-contained. *(A full local Moodle instance is a separate, optional thing some people also run, purely to eyeball imported questions in a real course. Nothing in this codebase requires or talks to one.)*

### 5. Configure `.env`

From the repo root:

```
# macOS/Linux:
cp .env.example .env
# Windows PowerShell:
Copy-Item .env.example .env
```

Then fill in the values:

| Variable | What to put |
|----------|-------------|
| `XAI_API_KEY` | Your own key from [console.x.ai](https://console.x.ai). Needed with the default settings (Concierge, Planner and Author run on Grok). You can skip it if you switch all three to another provider. |
| `ANTHROPIC_API_KEY` | Your own key from [console.anthropic.com](https://console.anthropic.com/). Needed with the default settings (the Retriever runs on Claude Haiku), and for any agent you switch to a Claude model. |
| `DEEPSEEK_API_KEY` | **Optional.** Only needed if you switch an agent to a DeepSeek model. Key from [platform.deepseek.com](https://platform.deepseek.com). |
| `QWEN_BASE_URL`, `QWEN_API_KEY`, `QWEN_MODEL_NAME` | **Optional.** Only for the open, self-hosted Qwen model. See [Running the open Qwen model](#running-the-open-qwen-model). |
| `LOCAL_MODEL_BASE_URL`, `LOCAL_MODEL_API_KEY`, `GEMMA_4_E2B_MODEL_NAME`, `GEMMA_4_12B_MODEL_NAME` | **Optional.** Only for the small models that run on your own computer. See [Small models on your own computer](#small-models-on-your-own-computer). |
| `OPENROUTER_API_KEY` | **Optional.** Only for the open models reached through OpenRouter. Key from [openrouter.ai/keys](https://openrouter.ai/keys). See [Open models through OpenRouter](#open-models-through-openrouter). |
| `STACK_API_URL` | Leave **blank** unless you changed the port in step 4 — blank means the default `http://localhost:3080`. |
| `QUESTION_BANK_ROOT` | The **local filesystem path** to your bank clone from step 3 — not a URL. An absolute path is safest (e.g. `/home/you/my-stack-questions` or `C:\Users\you\my-stack-questions`); a relative one is resolved from wherever you launch Python, so it only works if you always run from this repo's root. Only needed if you're working with a single bank — see `question_banks.json` below if you have more than one. |
| `OPEN_BANK_URL` | **Optional.** Where the app copies the open bank from (step 3). Blank means IDEMS's repo, `https://github.com/IDEMSInternational/STACKER-open-bank.git`. A different address gets a copy of its own; `off` means it is never copied. |
| `OPEN_BANK_DIR` | **Optional.** The **local path** to a clone of the open bank of your own (step 3), e.g. `C:\Users\you\question-banks\STACKER-open-bank`. Blank: the app keeps its own copy and updates it. Set: the app reads that folder and never changes it. |
| `OPEN_BANK_HOME` | **Optional.** The folder the app keeps its copies of the open bank in. Blank: `~/.stacker/open-bank`. |
| `COMMUNITY_BANKS` | **Optional.** The community banks the app reads (step 3), their addresses separated by commas. Blank: ours (`definitions/banks/community_banks.json`); `off`: none. |
| `COMMUNITY_BANK_DIRS` | **Optional.** Local clones of community banks of your own, `;` between folders (a folder holding several counts as each). Set: the app reads those and never changes them. |
| `MOODLE_IMPORT_URL` | **Optional.** The full URL of your course's question-import page, copied from your browser's address bar. Only used to give you a clickable link when exporting a question for Moodle — leave blank if you don't use Moodle. Not a credential: this project never logs in to Moodle. |

`.env` is gitignored and never committed — only `.env.example` (which holds no real values) is tracked.

### Running the open Qwen model

**Optional.** Skip this unless you want an agent on an open-weight model that runs on your own hardware. (The other open models in the dropdown run in a host's cloud through OpenRouter; see the next section.) `qwen3-30b-a3b` (Qwen3 30B-A3B, Apache-2.0) was picked because the [FarmHack Ethical Tech Assessment registry](https://farmhack.github.io/Ethical-Tech-Assesment-V2/explorer.html) rates it eligible **when self-hosted**. So nothing here points it at a vendor's cloud: you run it on your own GPU server, and no company bills it or sees the data. The cost log shows $0 for it, because the real cost is your hardware.

It needs one GPU with roughly 24 GB of memory for a 4-bit version, or more for full precision. Any server that speaks the OpenAI Chat Completions format works. With **vLLM**:

```bash
vllm serve Qwen/Qwen3-30B-A3B --served-model-name qwen3-30b-a3b \
  --enable-auto-tool-choice --tool-call-parser hermes --reasoning-parser qwen3 \
  --rope-scaling '{"rope_type":"yarn","factor":4.0,"original_max_position_embeddings":32768}' \
  --max-model-len 131072
```

then set `QWEN_BASE_URL=http://localhost:8000/v1` (or the server's address on your network). With **Ollama**, run `ollama pull qwen3:30b-a3b` and give it a long context (e.g. `OLLAMA_CONTEXT_LENGTH=131072`), then set `QWEN_BASE_URL=http://localhost:11434/v1` and `QWEN_MODEL_NAME=qwen3:30b-a3b`.

Why those flags: the agents work entirely through tool calls, so tool calling must be switched on. The reasoning parser shows the model's thinking separately from its answer. The long context is needed because each call asks for up to 32,768 output tokens on top of a long prompt, and Qwen3's native 32K window would reject that.

A caveat: this is a much smaller model than the defaults. It is fine for trying the pipeline without any API key, but it hasn't been live-tested here, and expect the Author to struggle on harder questions.

### Small models on your own computer

**Optional.** Two models in the dropdown are small enough for a laptop: `gemma-4-e2b` (Gemma 4 E2B; LM Studio asks 4 GB of memory for it) and `gemma-4-12b` (Gemma 4 12B; 7 GB). Both are Google's, Apache-2.0, and trained for tool calls. They run in a local server on your own computer, so nothing leaves it and the cost log shows $0.

With **[LM Studio](https://lmstudio.ai)** (the desktop app, or its headless server, which brings the `lms` command):

```
lms get google/gemma-4-e2b
lms get google/gemma-4-12b
lms load google/gemma-4-e2b --context-length 32768 --gpu max
lms server start
```

then set `LOCAL_MODEL_BASE_URL=http://localhost:1234/v1` in `.env`. Both models share that one address; the server tells them apart by name. Load a model with a long context, as above: the agents' prompts are long, and a server's default context is short. With another server (Ollama, llama.cpp), set its address the same way and put its own names for the two models in `GEMMA_4_E2B_MODEL_NAME` and `GEMMA_4_12B_MODEL_NAME`.

A caveat: these are far smaller than every other model in the list. They are there to measure how small a model the Small steps pipeline can run on (`docs/small_steps_pipeline.md`, section 4), not as a recommendation.

### Open models through OpenRouter

**Optional.** Five more open-weight models are in the dropdown, all reached with one key from [OpenRouter](https://openrouter.ai/keys) (`OPENROUTER_API_KEY` in `.env`): Qwen3.8 27B (Apache-2.0), Qwen3.5 27B (Apache-2.0, the generation before; no effort setting), GLM-5.3 (public weights under Z.ai's own licence), DeepSeek V4.1 Flash (MIT) and gpt-oss-120b (Apache-2.0). They run in a hosting company's cloud, so unlike the self-hosted Qwen your prompts do leave your network. Costs in the log are estimates from OpenRouter's listed prices, because OpenRouter picks among several hosts that charge differently; its dashboard has the real figure. The same key also reaches Kimi K3.1 Pro (Moonshot AI; $2/$10 per million tokens on 2026-10-27), which is not open yet: its weights are only promised. None of them has been live-tested on this pipeline yet.

You can pick any model in the dropdown even without its key. The UI then shows a warning under it naming the missing `.env` line, `/model` prints the same warning, and an agent on that model stops with that message when it runs.

**More than one bank, or a gitsync bank (Option C above)?** Either one needs `question_banks.json` in the repo root (copy `question_banks.json.example`) listing every bank by name and local path:

```json
[
  {"name": "My main bank", "path": "/absolute/path/to/my-main-bank"},
  {"name": "Another bank", "path": "/absolute/path/to/another-bank"},
  {"name": "My gitsync bank", "path": "/absolute/path/to/my-gitsync-bank", "layout": "gitsync"}
]
```

This is what Concierge reads to know the full list — it's gitignored too, same reasoning as `.env` (every path in it is local and machine-specific). If this file doesn't exist, the pipeline falls back to treating `QUESTION_BANK_ROOT` alone as a single, ordinary-layout bank, so a plain one-bank setup needs nothing here at all — but a single **gitsync** bank still needs this file, since `"layout": "gitsync"` has nowhere else to go. `"layout"` defaults to this project's own convention when left out, so every existing entry (and every bank from Option A/B above) needs no change.

### 6. Check your setup before the first run

Each of these fails loudly and specifically if something's wrong, and none of them cost anything:

```
docker ps                                        # 2 STACK-API containers running (step 4)
gh auth status                                   # authenticated, no warnings (step 1)
python -c "import anthropic, openai, dotenv, requests"   # dependencies installed (step 2)
```

Then confirm this repo can actually see your bank — this reads it exactly the way the pipeline does, and returns an empty list for a fresh bank (which is correct, not a failure):

```
python -c "from agents.question_bank import list_question_files; print(list_question_files())"
```

If that raises instead, the message tells you which of the above is wrong — most often `QUESTION_BANK_ROOT` pointing somewhere that isn't a git clone of your bank.

If you set up `question_banks.json`, also confirm the list itself resolves correctly:

```
python -c "from agents.question_banks import list_known_banks; print(list_known_banks())"
```

For a specific bank in that list — a gitsync one especially, since it's the one case `list_question_files()` above can't check on its own (it always assumes this project's own convention) — resolve it by name and pass its real layout through:

```
python -c "
from agents.question_banks import resolve_bank
from agents.question_bank import verify_bank_layout, list_question_files
bank = resolve_bank('My gitsync bank')
verify_bank_layout(bank.path, layout=bank.layout)
print(list_question_files(bank_root=bank.path, layout=bank.layout))
"
```

`verify_bank_layout` fails loudly if the bank's actual folder structure doesn't match its `layout` tag (e.g. no `top/` folder for one tagged `"gitsync"`) — a mislabeled bank or a typo'd path, caught here rather than silently looking in the wrong place later.

Confirm the open bank is found (it prints what is missing and how to fix it, or an empty `problem`; on a first run it may still be copying it: run it again a minute later):

```
python -c "from agents.open_bank import status; print(status())"
```

Then install the bank's pre-commit hook, which refuses to commit a question Moodle would import wrongly (see `bank_tools/README.md`). The pipeline also installs it by itself the first time it edits a bank, but doing it now covers any hand edits made before that:

```
python -m agents.bank_hooks
```

You can also run the whole test suite once, which is a good check that the Python side is wired up correctly (`-n auto` runs it in parallel: about 75 s instead of 3 min):

```
pytest -n auto
```

It needs no API key, no Docker, and no question bank — it never makes a billed call, never touches your real bank, and never writes to `experiments/`. See `tests/conftest.py` for how that's enforced rather than left to good intentions.

Day to day, after changing code, run only the tests your change can affect: `python tools/affected_tests.py --run` works them out from `git diff` (see CLAUDE.md, "Keeping the test suite honest").

### 7. Run it

The preferred way is now the web app, started from PowerShell: see [Running it from Windows PowerShell](#running-it-from-windows-powershell) below.

```
python run_planned_experiment.py
```

This starts an interactive terminal session: Concierge (decide new-vs-edit question) → Planner (agree a plan with you) → Retriever/Author/STACK-API build loop (automatic) → Planner review (you approve or ask for changes) → merge or abandon → back to the Concierge, which is where you start *and* where you land afterwards. One sitting can cover as many questions as you like; it ends when you tell the Concierge you're done.

There's also a chat UI over the same pipeline:

```
streamlit run ui/app.py
```

The page opens straight into the workspace, with no agent running and nothing billed: pick a bank and a question at the top, and turn on **💬 Agent chat**, **✏️ Edit by hand** and **👁 Live preview** as you like. The editor has one box or form per section of the question (the same sections the Author writes), with **Validate** (the STACK-API check a build round runs), **Save locally** (a Moodle-importable file) and **Save as commit** (a `Human edit:` commit on the question's open session branch, or a new branch with its PR). The chat panel starts with a choice: **Start with Concierge** (free until your first message) or **Start with Planner** on the picked question (its opening reply is a billed call). While you talk to the Planner, **⬅ Save & tell Planner** commits your edit and tells it which fields you changed (it also gets the full diff); before any agent runs, the same button reads **⬅ Save & start Planner**. The boxes are read-only while the Author builds, and saving otherwise waits until it's your turn to reply, when the branch is free.

This is a throwaway UI — built to test and prove out functionality as the pipeline develops, not a polished or supported front end. Expect it to change shape (or be replaced) as the project's real interface needs become clearer.

**The web app** (`docs/webapp_plan.md`, being built: so far you can browse a bank, try any version of a question as a student, edit by hand, check with STACK, add to the bank, download for Moodle, and write a new question with the agents). Two parts, each in its own terminal. The server (`webapp/server/`) is an API over the same pipeline; its interactive API docs are at `http://localhost:8000/api/docs`. On this machine there is no login: one built-in account and workspace, and the server answers this machine only.

```
python -m uvicorn webapp.server.app:create_app --factory --port 8000
```

Run it with one worker (the default): sittings live in the server's own process. Like the dev UI, nothing is billed until a sitting is started and sent a message. The student preview needs the STACK-API (step 4).

The pages (`webapp/web/`, React + TypeScript built with Vite; needs Node.js 20 or later). The first time, `npm install` in that folder; then:

```
cd webapp/web
npm run dev
```

and open `http://127.0.0.1:5173`. Keep it on this machine: `npm run dev -- --host` would let other computers on your network reach the pages and, through them, the server. The pages ask the server on port 8000 (`WEBAPP_API=http://127.0.0.1:<port>` points them elsewhere). To try them with no bank, STACK-API or Docker, run the stand-in server instead of the real one: `python -m webapp.server.standin --port 8000` (a small made-up bank, a fake STACK-API and a stand-in GitHub, so Save draft and Add to bank work on that made-up bank; all deleted when you stop it with Ctrl+C). On the stand-in, **+ New question → Write it with the AI author** plays a scripted conversation through the real pipeline (plan, Build it, a build, a review with one mark to confirm, Add to bank): no model is called and nothing is billed. On the real server the same button starts the real Planner, which is billed. The browser test, `python webapp/web/e2e/browser_test.py`, starts both on its own ports; `python webapp/web/tools/contrast_check.py` checks the colours in both themes.

**Desktop mode** (the server the desktop app will start, `docs/desktop_plan.md`): `python -m webapp.server.desktop` serves the built pages (`npm run build` in `webapp/web` first) and the API on a free port, with settings, banks list and logs in `%APPDATA%\STACK Authoring` (`settings.env`, `question_banks.json`, `logs\`) instead of this folder's `.env`, and IDEMS's STACK server unless `settings.env` names another. To build the server the desktop app carries (no Python, git or gh needed on the computer that runs it): `python packaging/fetch_tools.py` once, `npm run build` in `webapp/web`, then `python packaging/build_server.py` (needs `pip install -r packaging/requirements.txt`; it refuses while anything it would carry is uncommitted or gitignored, such as your own banks' descriptions in `reference/plans/`, so build from a clean checkout); `python packaging/check_build.py --with-stack` checks the result. It prints one line, `STACK_DESKTOP_READY {"port": ..., "open": "..."}`: open that address in a browser to use it by hand. The API answers only a window opened through that address. The whole app, installer included, is one command on the system it is for: `python packaging/build_app.py` (Windows' installer, a Mac's `.dmg`, or on Linux the folder `packaging/build/app/linux-unpacked/` and an AppImage, which needs FUSE 2 to run: `libfuse2t64` on Debian 13 and Ubuntu 24.04+; git is the system's own, as on a Mac).

#### Running it from Windows PowerShell

**This is now the preferred way to run the app**: the web app, started from PowerShell. The terminal pipeline and the Streamlit dev UI above still work, as developers' tools.

The same steps as above, typed into PowerShell from the repo root (`cd C:\path\to\STACKER`). Steps 1–6 must be done first.

Once per computer: Windows refuses to run downloaded scripts by default, and both the virtual environment's `Activate.ps1` and `npm` are such scripts ("running scripts is disabled on this system"). Allow them for your own user:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

**Terminal 1: the STACK-API and the server.**

```powershell
docker compose -f stack-api\docker-compose.yml up -d    # once per boot; Docker Desktop must be running
curl.exe -s -o NUL -w "%{http_code}`n" http://localhost:3080    # prints 301 when it is ready
.venv\Scripts\Activate.ps1
python -m uvicorn webapp.server.app:create_app --factory --port 8000
```

Write `curl.exe`, not `curl`: in Windows PowerShell `curl` is a different command (`Invoke-WebRequest`) that does not take these options.

**Terminal 2: the pages.**

```powershell
cd webapp\web
npm install        # the first time only
npm run dev
```

Then open `http://127.0.0.1:5173`. Stop either one with Ctrl+C.

To try the pages with no bank, Docker or STACK-API, start the stand-in server in Terminal 1 instead of the real one (Terminal 2 stays the same):

```powershell
.venv\Scripts\Activate.ps1
python -m webapp.server.standin --port 8000
```

To point the pages at a server on another port, set the variable in Terminal 2 before `npm run dev` (PowerShell has no `NAME=value command` form):

```powershell
$env:WEBAPP_API = "http://127.0.0.1:8001"
npm run dev
```

The terminal pipeline and the dev UI work the same way: activate the environment, then `python run_planned_experiment.py` or `streamlit run ui/app.py`.

Other entry points, once the above works: `scripts/run_experiment.py` exercises the Author agent in isolation, cold (the `scripts/` folder holds one-off, billed experiments like this one); `run_live_test.py` is the same full pipeline driven by an external process instead of a person typing at the terminal (see that file's own docstring, and `.claude/commands/live-test.md`, for how Claude Code uses it). Both `run_planned_experiment.py` and `run_live_test.py` accept `--record <cassette>` to save a whole sitting's model responses for later free replay (see `agents/replay_backend.py`).

### From your own Claude Code (your subscription)

STACKER is also a Claude Code plugin (`plugin/stacker/`, made by `tools/build_plugin.py`). Its `stacker`
skill runs a sitting of STACKER's own agents, the web app's whole road (plan, build, blind students,
review, Add to bank, the PR and the merge, and batches with their Coordinator), with your Claude Code doing every model call: the Planner and
the Guide in your conversation, the AI author, the docs desk and the students as subagents
(`agents/cli_sitting.py`, `agents/client_models.py`). No AI provider's API is called, so no API key is
needed. Its `build-question` skill builds a question to a file, with no bank; `check-question` checks one;
`analyze` reports on a bank or a set of questions, writes description files if asked, and guides the fixes.
`analyze` also works in this repo with no plugin (`.claude/skills/analyze/`, steps as `python -m agents.bank_analysis`).

For the `stacker` skill: Python, git, `gh` logged in and Docker from step 1 (not the API keys), then steps 2,
3 and 4. For the others, steps 2 and 4 are enough. Then open your clone in Claude Code: its committed
`.claude/settings.json` offers the plugin, and you accept it once. The repo's own skills (`analyze`,
`live-test`, `stackify-textbook`, in `.claude/`) come with the clone. To use the plugin from any other folder:

```
/plugin marketplace add <the folder you cloned STACKER into>
/plugin install stacker@stacker
```

Then ask for a STACK question, or to check a question file. `plugin/stacker/README.md` says what it does
and doesn't do yet. To try it for one session without installing it: `claude --plugin-dir plugin/stacker`.

The skills are files in `definitions/skills/`, one folder each: to change one or add one, edit or add the
folder, run `python tools/build_plugin.py`, and open a pull request.

### Getting a question into Moodle

Ask the Concierge ("push the parallel-lines question to Moodle"), or press **⬇ Save locally** in the chat UI's "Edit by hand" panel. Either one writes the question to `moodle_exports/` as a Moodle-importable file and tells you where to upload it — linking straight to your import page if you set `MOODLE_IMPORT_URL`.

**The upload itself is yours to do**, and that's deliberate rather than an unfinished edge: Moodle has no web service for importing questions, so the only ways to automate the final click are installing a third-party plugin on your Moodle or driving its import form with a headless browser — both of which would put real Moodle credentials in `.env` and break when Moodle changes. See `agents/moodle_export.py` for the full reasoning.

## Scope

**The system today** is a question-bank *management* assistant, not just a question generator. A **Concierge** agent is the entry point to every session: bank navigation (what exists, what's unfinished, what's in a specific question), shaping and filing the GitHub issue the work belongs to ("more questions like this", "fold in this feedback"; a broad issue can have sub-issues, each closed by its own PR), and reserving the branches that will close it. Everything it decides travels as a **typed tool call**: `create_or_use_issue`, `edit_issue`, `start_work_on_question`, `finish_session`. The write itself happens in the orchestration layer, which those tools call back into. Its `bank_name` argument is an enum of the real configured banks, so a wrong or truncated bank name can't be expressed. Once it lands a session on a branch, three things happen in order:

1. **Planner** talks the plan through with the user, and owns every gate around the build — approve, reject with feedback, pause, abandon.
2. **Retriever** (`agents/retriever.py`) reads that plan and picks which STACK cheat-sheets this particular question's constructs need. It selects paths only; a deterministic step pastes those sheets, verbatim, in front of the Author. On a build failure it runs again, this time seeing the fields that failed and the engine's own complaint, and re-picks for THAT failure.
3. **Author** writes the whole question — content fields, every input's PRT, and the qtest cases proving them — and iterates against the real STACK/Maxima engine until it passes or a bounded number of attempts runs out (`agents/retrieved_authoring.py`, `agents/authoring_loop.py`).

There is no separate reviewing agent: the critic is the Planner together with the user, in the review conversation that follows every build, plus the UI preview for anything visual. (A Reviewer agent existed until 2026-07-31; `PROJECT_LOG.md`, "Retired the Reviewer; the Author owns the whole question", has the reasoning.)

**Where git sits.** The build phase works in memory: it takes the question's fields and returns new ones, and `agents/planned_authoring.py` reads the branch before a build and commits the result after it (via `agents/session_draft.py`). In Michele's words, **the log is a trace, not a transport.** Resumability lives at the session level: the branch, the PR, the plan and the metadata log all survive the process.

Every question has three files: the `.xml` (the single source of truth — the fields the Author reads are rendered from it on demand), an append-only `.md` metadata log (`agents/question_metadata.py`) recording what happened behind every change, and a current-state plan (`agents/question_plan.py`, rewritten by the Planner from the finished result right before merge).

**On repo hosts.** The pipeline drives GitHub today, but nothing in an agent's own prompt assumes it: Concierge talks about issues, branches and review requests, which GitLab and Forgejo/Codeberg have too, and `agents/question_bank.py` is the single module that knows which host's CLI is actually being run. The one concept without a clean equivalent everywhere is parent/child issues, so that's the piece to revisit first if this ever moves host.

**Long-term direction:** a web app where each person logs in with GitHub, brings their own API keys, and can upload course material for the agents to search (decided 2026-10-01; the steps are in `TODO.md`), hosted by IDEMS; what hosting it needs is in [The web app: what hosting it will need](#the-web-app-what-hosting-it-will-need-for-ian). The current Streamlit UI stays as the developers' tool until then.

## Design principles

**1. Model-agnostic.** This system should be able to swap which AI company/model powers its agents (Claude, GPT, an open model, etc.) without rewriting every agent. In practice: every agent talks to the general `AgentBackend` interface (`agents/backend.py`), never to a provider's SDK directly. Whenever a choice risks working only with one provider (a provider-specific feature, a convenience API), that gets flagged explicitly and decided deliberately — not assumed.

**2. Modular enough to retrofit an orchestration tool later.** Michele's team (IDEMS) is likely to move toward a dedicated multi-agent orchestration tool (e.g. LangGraph) at some point. This project currently hand-rolls its own orchestration (plain Python — see `PROJECT_LOG.md`'s "why not LangGraph" entry, 2026-07-02, and its 2026-07-30 revisit, which is the current reasoning), but that choice should be *replaceable*, not load-bearing everywhere. Concretely: the layer that decides which agent runs after which, how state/results flow between agents, and where human-approval gates sit, must stay in its own clearly bounded module — separate from individual agents' logic, the model backend, and the UI — so that layer specifically (and only that layer) can be swapped out for an orchestration tool later without touching the rest of the codebase.

*Note: not every loop in this codebase is "orchestration" in this sense. A single agent making a tool call mid-task (e.g. fetching an on-demand reference doc) is internal to that one agent's call and lives in the model backend, not in the orchestration layer — it isn't what an orchestration tool like LangGraph would replace.*

## How the Author agent gets its reference material

Three layers, each answering a different question. See `reference/stack-docs/` and `reference/examples/`.

1. **Cheat-sheets** (`reference/stack-docs/cheat-sheets/`, ~60 of them) — one per STACK construct, distilling its practical rules and above all its *silent-failure gotchas*. The Retriever picks the few this question needs and a deterministic step pastes them, verbatim, in front of the Author. The Planner can suggest sheets too, since it knows what the question is pedagogically *for*; the Retriever still decides. Selecting none is a valid answer.
2. **On-demand docs** (`reference/stack-docs/on-demand/`, the full STACK documentation) — fetched one file at a time with the `read_reference_file(path)` tool, by both Author and Planner. A short menu of paths, listing what a cheat-sheet doesn't already cover, is in the Author's system prompt; the Planner reads the same menu on request (`read_reference_file("menu")`). The rest is reachable by exact path without being advertised.
3. **Nothing always-injected.** There used to be a `core/` layer sent whole on every call. It was retired on 2026-07-31: fourteen of its seventeen documents already existed as cheat-sheets at the identical path, so it was an older generation of the same idea running alongside its replacement, costing ~14,000 tokens per call to duplicate material the Retriever was already choosing between. See `PROJECT_LOG.md`, "Retired the always-injected reference block".

## ⚠️ Known limitation: prompt caching works differently per provider

Large, stable blocks sit at the front of every prompt (the Retriever's whole cheat-sheet corpus, each agent's system prompt). They stay affordable only because providers bill a repeated prompt prefix at a cheaper cached rate. How that works is provider-specific, so it is not part of the model-agnostic `AgentBackend` interface (`agents/backend.py`). A deliberate, flagged trade-off (`PROJECT_LOG.md`, "Reference documentation strategy", 2026-07-03):

- **Anthropic (Claude):** caching only happens where the request marks it (`cache_control`). `agents/backend.py` places those markers, and `/cache 1h` or `/cache 5m` chooses how long an entry lives.
- **xAI (Grok) and DeepSeek:** caching is automatic, with nothing to mark and no lifetime to choose, so the `/cache` dial does nothing for them. xAI's cache lives on individual servers, so every Grok call carries an `x-grok-conv-id` header (declared in `agents/model_registry.py`) to keep an agent on the server that holds its entries (`PROJECT_LOG.md`, "Grok's caching explored", 2026-09-03).
- **Any other provider, including the OpenRouter models:** check how it caches before assuming the cost profile carries over, and read `experiments/pipeline_usage_journal.csv` after a first sitting.
