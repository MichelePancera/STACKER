# STACKER

STACKER is an application for managing banks of [STACK](https://stack-assessment.org/) questions for Moodle, and for writing, testing and improving those questions, on your own or with colleagues. AI assistants can help at every step, and you decide: what a question asks, how it marks, what feedback it gives, and what goes into your bank.

STACK marks mathematics answers with a computer algebra system, gives each student their own version of a question, and can respond to the mistake they made. Writing a question that does this well takes time and expertise. STACKER is there to make it quicker, for people who know STACK and for people who don't yet.

(STACKER is a working name.)

## What it does

- **Keeps your questions in a bank.** A bank is a git repository: every version is kept, drafts stay apart until you add them, and colleagues share the work through issues. You don't need to know git to use it.
- **Plans before it writes.** You say what you want in your own words. The Planner looks for similar questions to start from, then agrees a plan with you: what the question asks, what varies between students, how each answer is marked, which mistakes get their own feedback.
- **Tests what it writes.** The AI author writes the question from the plan. STACK's own engine and STACKER's checks run on every attempt, and what fails goes back to be fixed. Two simulated students then try the question without seeing how it is built, and you review the result with the Planner.
- **Works on sets of questions too.** A batch plans and builds several questions together, and questions can be grouped into quizzes.
- **Hands over ordinary STACK questions.** You download a file that Moodle imports. The questions work in Moodle with or without STACKER.
- **Shares questions, if you want.** The Planner also looks for similar questions in an open bank, which began with STACK's own question library. A question of yours goes there only if you choose to share it.

The AI is optional. Browsing a bank, previewing a question as a student, editing by hand, checking with STACK and downloading for Moodle all work without it and cost nothing.

## The ideas behind it

- **The person decides, the AI assists.** The work stops where judgment matters: the plan, a mark that differs from the plan, adding to the bank.
- **What code can check is not left to the AI.** This makes the questions more reliable, and lets smaller, cheaper models do more of the work.
- **No single AI company.** Each assistant has its own model, from any of several providers, including open models.
- **Open to change from inside.** You can change the assistants' instructions, the reference pages they read, the rules and the code of many of the checks in the app itself. The sequence of steps, the *pipeline*, is replaceable too: STACKER comes with several, and you can add your own. The aim is for everything to be editable this way.
- **It learns from use.** When an assistant meets a fault, or a lesson its instructions lack, it reports it to the project and can propose a small fix, which a maintainer reviews. Reports are public and include nothing from your banks. You can turn this off.

## Where to start

| You want to | Go to |
|---|---|
| Use STACKER | [Install the app](https://michelepancera.github.io/STACKER/start/install/) (Windows or Mac), then [First steps](https://michelepancera.github.io/STACKER/start/first-steps/) |
| Know what a page or a button does | [The documentation](https://michelepancera.github.io/STACKER/) |
| Use it from Claude Code, with your own subscription | [From your own Claude Code](#from-your-own-claude-code-your-subscription) |
| Run it from the code, or work on it | [Setup](#setup-running-this-yourself-from-scratch) |

STACKER is at an early stage and changes often. If something doesn't work, [open an issue](https://git.idems.international/IDEMSInternational/STACKER/issues).

## For developers

The code lives on IDEMS's Forgejo: <https://git.idems.international/IDEMSInternational/STACKER>. [github.com/MichelePancera/STACKER](https://github.com/MichelePancera/STACKER) is a mirror of it: the tests run there, and the problems the app reports arrive there as issues. Every change is made on Forgejo.

- [`docs/pipeline/`](docs/pipeline/): how the pipeline, the server and the app work today, read from the code. [`docs/architecture.html`](docs/architecture.html) shows how the pieces fit together.
- [`PROJECT_LOG.md`](PROJECT_LOG.md): every decision and the reasoning behind it (earlier months in [`log/`](log/)).
- [Issues](https://git.idems.international/IDEMSInternational/STACKER/issues): what's left to do.
- [`CLAUDE.md`](CLAUDE.md): the rules for changing the code (tests, the bank's import-safe XML, no Moodle connection).

## Setup: running this yourself from scratch

This section is for running STACKER from its code. To just use it, [install the app](https://michelepancera.github.io/STACKER/start/install/) instead: it needs no Python or Docker.

There are four separate things to set up: this repo's Python code, a question-bank git repo (where questions actually get read and written), a running STACK-API instance (the validator), and API credentials. A run with the AI assistants uses all four; working by hand needs no API credentials.

Step 3 covers both cases: joining an existing bank as a collaborator (the normal case if you're working alongside others on the same question set), or creating your own separate one (if you want full independence).

Each collaborator uses **their own** AI-provider API keys (step 5, `.env`, gitignored, never shared or committed) — sharing a question bank doesn't mean sharing billing.

> **Not tied to one AI company.** Each assistant's model is its own setting: on the **Assistants** page of the desktop app, or with `/model` in the terminal pipeline. One key is enough: every assistant then runs on that provider. With several, the recommended models are those of the first one you have, in the order of this table.
>
> | Provider | Models | Key in `.env` |
> |----------|--------|---------------|
> | **Anthropic** | Claude: Sonnet 5.6 for most assistants, Haiku 5.5 for the small jobs; Opus 5.6 and Fable 5.2 to choose | `ANTHROPIC_API_KEY` |
> | **xAI** | Grok 4.6, and Grok 4.20 (no reasoning) for the small jobs; Grok 4.7 to choose | `XAI_API_KEY` |
> | **OpenAI** | GPT-6.2 Sol; GPT-6.3 Astra to choose | `OPENAI_API_KEY` |
> | **OpenRouter** (hosted) | GPT-6.2 Sol, with GLM-5.3 Flash for the Reference picker; many others to choose, open models among them. See [Open models through OpenRouter](#open-models-through-openrouter) | `OPENROUTER_API_KEY` |
> | **DeepSeek** | DeepSeek V4 Pro, only if you choose it for an assistant | `DEEPSEEK_API_KEY` |
> | **Your own server** (open weights) | Qwen3 30B-A3B, Apache-2.0, see [Running the open Qwen model](#running-the-open-qwen-model) | `QWEN_BASE_URL` (no key needed) |
> | **Your own computer** (open weights) | Gemma 4 E2B and Gemma 4 12B, Apache-2.0, see [Small models on your own computer](#small-models-on-your-own-computer) | `LOCAL_MODEL_BASE_URL` (no key needed) |
>
> The list in the code is `agents/model_registry.py`; each assistant's recommended model is in its `definitions/agents/<agent>/agent.json`. Any OpenAI-compatible API is the easiest to add (`agents/openai_backend.py`).

Budget about 20 minutes, most of which is Docker pulling images.

### 1. Prerequisites

Install these first — the pipeline shells out to all of them, so it can't work around a missing one.

| What | Why | Check it's working |
|------|-----|--------------------|
| **Python 3.11+** | Runs everything here. On a Mac its command is `python3`, and `python` once the virtual environment of step 2 is on. | `python --version` |
| **git** | Every question read/write is a real git operation. | `git --version` |
| **[GitHub CLI (`gh`)](https://cli.github.com/)** | Opens, updates and merges the PRs the pipeline works through. | `gh --version` |
| **Docker Desktop** (or any Docker engine) | Runs the STACK-API validation service (step 4 has a way without). | `docker ps` |
| **An AI provider's API key**, billing enabled (one is enough; see the table above). Not needed to work by hand | Every message to an assistant is a real, billed API call. | [console.anthropic.com](https://console.anthropic.com/), [console.x.ai](https://console.x.ai), [platform.openai.com](https://platform.openai.com/api-keys), [openrouter.ai](https://openrouter.ai/keys) |

Then authenticate `gh` against your own GitHub account:

```
gh auth login
gh auth status     # should show your account, with no warnings
```

All git/GitHub operations in this codebase shell out to `git`/`gh` directly (see `agents/question_bank.py`) rather than using a Python library — deliberately, so every operation is one you could also run by hand. That does mean both tools genuinely have to be installed and authenticated; there's no fallback path.

> **On cost:** every message to an assistant is billed by the provider it runs on. To try the pages without any of that, use the stand-in server (step 7). Measured in November 2026, one question from plan to first review (the build, the checks and the two simulated students included) cost about 3–5 cents with every assistant on Claude Haiku 5.5, and 30 to 50 cents with Claude Sonnet 5.6 as Planner and author (eight questions, December 2026; in Quick, without a plan or a review, 10 to 30 cents). Fixing and building again after the review adds to it, so take it as an order of magnitude. Each run's cost is written to your local `experiments/pipeline_usage_log.csv`. Set a spend limit on your API key before your first run if that matters to you.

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
- **Moving or renaming a gitsync-tracked question is refused**, for the same reason. Deleting one works: Moodle keeps it until your next gitsync sync, which offers to delete it there.

#### Either way

Note the clone's full local path (`pwd`, or `Get-Location` on PowerShell) — you'll need it in step 5.

**Want more than one bank?** Repeat step 3 for each one, note every local path, then list them all in `question_banks.json` (step 5 covers this) — the Guide reads from and works in every bank you list, by name, and every action it takes on a bank names one of them. A single, ordinary-layout bank needs nothing beyond `QUESTION_BANK_ROOT` in step 5; `question_banks.json` is needed once there's more than one bank, or the one bank is a gitsync bank (Option C above).

Two hard requirements any bank must satisfy, worth knowing whether you joined one or made your own:

1. **Its default branch must be named `main`.** `agents/question_bank.py` references `origin/main` directly throughout, so a repo whose default branch is `master` will fail. `gh repo create` uses `main` by default; confirm any repo with `gh repo view --json defaultBranchRef`.
2. **Your `gh` account needs push access**, and the repo must allow merge commits (GitHub's default) — approved work is merged with `gh pr merge --merge`.

Private or public is entirely your call; the pipeline doesn't care.

#### What the pipeline will do to it

Worth knowing before you point real work at it — same behavior regardless of whether the bank is shared or yours alone. On a normal session it: creates a `question-edit/...` branch, commits to that branch and pushes it, opens a PR, updates that PR as the work progresses, and then — **only** at the moment a user personally approves the result in that same session — merges the PR into `main` and deletes the branch. If a session is abandoned instead, the PR is closed unmerged.

That's the normal authoring flow (plan, build, review). It never pushes to `main` directly there — the single merge into `main` is the one deliberate, user-gated exception, and it's reversible through GitHub's own history — see the docstring at the top of `agents/question_bank.py` for the full reasoning. On a shared bank, this means two collaborators' sessions are just two ordinary parallel branches/PRs — nothing pipeline-side coordinates between them beyond what GitHub itself already does.

**Separately, the Guide has full admin power over a bank's repo**: it can read, write or delete any file in it, and create, delete or merge branches straight into `main`, with no PR, on top of the flow above. Its instructions (`definitions/agents/concierge/1_job.md`, "Full repo admin power") let it do so only when your current message explicitly asks for that exact thing. Before it merges a branch, code runs the checks of **Add to bank** on each question the branch changes. The rest has no check in code, so it rests on the assistant reading your message rightly.

#### The open bank (every STACKER reads it)

Besides your own banks, the app reads the **open bank**: a shared bank of STACK questions with their plans, seeded from STACK's own question library (HELM left out), which the Planner's similar questions search and the AI author's examples come from. Its search indexes are committed in it (`index/plan_library.json`, `index/examples_catalog.json`), so nothing needs building. It is public on GitHub, `IDEMSInternational/STACKER-open-bank`; a community question you send arrives there as a pull request.

**The app copies it by itself**: when the server starts, or the first time it is needed, it clones it in the background into its own folder (`~/.stacker/open-bank/`, or the desktop app's data folder; `OPEN_BANK_HOME` puts it elsewhere), and pulls it, fast-forward only, at most once a day. Its address is `OPEN_BANK_URL` (blank: IDEMS's repo). No login is needed. If it can't copy it, it says why (the Planner, the desktop app's Setup and Settings › Banks, `status()` below).

*Optional: a clone of your own.* If you work on the open bank itself (`tools/build_open_bank.py`), clone it by hand with `git clone <address>` and put its full local path in `OPEN_BANK_DIR` in step 5: the app then reads that folder and never pulls or changes it, so `git pull` it yourself now and then. Your own banks are indexed on your computer, by the app, without being asked (`reference/plans/private_index.json`, untracked): their questions never go into the open bank. Without the open bank the app still works, and says it is missing (the Planner, the desktop app's Setup).

#### The community banks (read beside it)

The app also reads the **community banks**: STACK banks their communities shared (statistics, calculus, linear algebra and others), each checked by STACKER, with only the questions that passed and one copy of each, in a public repo of its own on GitHub (`IDEMSInternational/STACKER-bank-<name>`; their authors state no licence). The list is `definitions/banks/community_banks.json`; `COMMUNITY_BANKS` replaces it (addresses separated by commas, or `off`), and Settings › Banks edits it. The app copies and updates them as it does the open bank, into `community/` beside its copy, with git's long paths on (some plans' paths pass Windows' 260 characters). A bank it can't copy is simply not read, and Settings › Banks says why. `COMMUNITY_BANK_DIRS` names clones of your own instead (`;` between folders; a folder holding several counts as each), never pulled or changed. Each bank is built with `tools/check_open_bank.py --bank`, `tools/community_duplicates.py` and `tools/build_community_bank.py`.

### 4. Start the STACK-API validation service

**Without Docker**, on Windows or on a Mac with an Apple chip: `python -m agents.local_stack` puts STACK on your computer and says what to write in `.env` (from the first version of the app that offers it; until then it says so). Or write the address of a STACK-API you may use in `STACK_API_URL`, and skip to step 5.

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
| `ANTHROPIC_API_KEY`, `XAI_API_KEY`, `OPENAI_API_KEY` or `OPENROUTER_API_KEY` | Your own key, from [console.anthropic.com](https://console.anthropic.com/), [console.x.ai](https://console.x.ai), [platform.openai.com](https://platform.openai.com/api-keys) or [openrouter.ai/keys](https://openrouter.ai/keys). One is enough for every assistant; more than one lets you mix models. None is needed to work by hand. |
| `DEEPSEEK_API_KEY` | **Optional.** Only needed if you switch an agent to a DeepSeek model. Key from [platform.deepseek.com](https://platform.deepseek.com). |
| `QWEN_BASE_URL`, `QWEN_API_KEY`, `QWEN_MODEL_NAME` | **Optional.** Only for the open, self-hosted Qwen model. See [Running the open Qwen model](#running-the-open-qwen-model). |
| `LOCAL_MODEL_BASE_URL`, `LOCAL_MODEL_API_KEY`, `GEMMA_4_E2B_MODEL_NAME`, `GEMMA_4_12B_MODEL_NAME` | **Optional.** Only for the small models that run on your own computer. See [Small models on your own computer](#small-models-on-your-own-computer). |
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

This is what the Guide reads to know the full list — it's gitignored too, same reasoning as `.env` (every path in it is local and machine-specific). If this file doesn't exist, the pipeline falls back to treating `QUESTION_BANK_ROOT` alone as a single, ordinary-layout bank, so a plain one-bank setup needs nothing here at all — but a single **gitsync** bank still needs this file, since `"layout": "gitsync"` has nowhere else to go. `"layout"` defaults to this project's own convention when left out, so every existing entry (and every bank from Option A/B above) needs no change.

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

STACKER's app has two parts, each in its own terminal, started from the repo root. The server (`webapp/server/`) is an API over the pipeline; its interactive API docs are at `http://localhost:8000/api/docs`:

```
python -m uvicorn webapp.server.app:create_app --factory --port 8000
```

The pages (`webapp/web/`, React + TypeScript built with Vite) need Node.js 20 or later:

```
cd webapp/web
npm install        # the first time only
npm run dev
```

Then open `http://127.0.0.1:5173`. Nothing is billed until you send a message to an assistant. The student preview needs the STACK-API (step 4).

- **One worker.** Run the server with the default single worker: conversations live in its own process.
- **This computer only.** There is no login, so keep it on this machine: `npm run dev -- --host` would let other computers on your network reach the pages and, through them, the server.
- **Another port.** The pages ask the server on port 8000; `WEBAPP_API=http://127.0.0.1:<port>` points them elsewhere.

**To try it with no bank, key, Docker or GitHub** (step 2 is enough), start the stand-in server instead of the real one:

```
python -m webapp.server.standin --port 8000
```

It has a small made-up bank, a fake STACK-API and a stand-in GitHub, all deleted when you stop it with Ctrl+C. Writing a question with the AI there plays a scripted conversation through the real pipeline: no model is called and nothing is billed.

Two checks of the pages: `python webapp/web/e2e/browser_test.py --axe --parts`, the browser test (without `--parts` one check after the other, 25 minutes), starts both parts on its own ports; `python webapp/web/tools/contrast_check.py` checks the colours in both themes.

#### On Windows PowerShell

The same steps, typed into PowerShell from the repo root (`cd C:\path\to\STACKER`). Steps 1–6 must be done first.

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

#### The desktop app, from the code

The desktop app starts its own server (`docs/desktop_plan.md`): `python -m webapp.server.desktop` serves the built pages (`npm run build` in `webapp/web` first) and the API on a free port, with settings, banks list and logs in `%APPDATA%\STACK Authoring` (`settings.env`, `question_banks.json`, `logs\`) instead of this folder's `.env`, and IDEMS's STACK server unless `settings.env` names another. To build the server the desktop app carries (no Python, git or gh needed on the computer that runs it): `python packaging/fetch_tools.py` once, `npm run build` in `webapp/web`, then `python packaging/build_server.py` (needs `pip install -r packaging/requirements.txt`; it refuses while anything it would carry is uncommitted or gitignored, such as your own banks' descriptions in `reference/plans/`, so build from a clean checkout); `python packaging/check_build.py --with-stack` checks the result. It prints one line, `STACK_DESKTOP_READY {"port": ..., "open": "..."}`: open that address in a browser to use it by hand. The API answers only a window opened through that address. The whole app, installer included, is one command on the system it is for: `python packaging/build_app.py` (Windows' installer, a Mac's `.dmg`, or on Linux the folder `packaging/build/app/linux-unpacked/` and an AppImage, which needs FUSE 2 to run: `libfuse2t64` on Debian 13 and Ubuntu 24.04+; git is the system's own, as on a Mac).

#### Developers' tools

Older ways into the same pipeline, kept for development:

- `python run_planned_experiment.py`: the whole pipeline in the terminal.
- `streamlit run ui/app.py`: a plain test interface, with the chat, an editor and a preview.
- `run_live_test.py`: the same pipeline driven by another process instead of a person typing (see its docstring, and `.claude/commands/live-test.md` for how Claude Code uses it).
- `scripts/`: one-off, billed experiments; `scripts/run_experiment.py` runs the AI author on its own.

`run_planned_experiment.py` and `run_live_test.py` accept `--record <cassette>`, which saves a whole sitting's model responses to replay later for free (see `agents/replay_backend.py`).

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

Press **Download for Moodle** on a question, a category or the whole bank, or ask the Guide ("export the parallel-lines question for Moodle"). Either gives you a file Moodle can import, and a link to your own import page if you set its address (Settings › Moodle, or `MOODLE_IMPORT_URL`).

**The upload itself is yours to do**, and that's deliberate rather than an unfinished edge: Moodle has no web service for importing questions, so the only ways to automate the final click are installing a third-party plugin on your Moodle or driving its import form with a headless browser — both of which would put real Moodle credentials in `.env` and break when Moodle changes. See `agents/moodle_export.py` for the full reasoning.

## How it works

A question goes through the same steps whichever way you start it: **request, plan, build, review, bank**. [`docs/pipeline/pipeline_map.md`](docs/pipeline/pipeline_map.md) describes each one in detail, from the code.

The assistants, with the names the app shows and the names the code uses (`definitions/agents/<name>/`):

| Assistant | In the code | What it does |
|---|---|---|
| **Guide** | `concierge` | Finds your way around the banks, files issues when you ask, and hands the work on. |
| **Coordinator** | `orchestrator` | Runs a batch: one Planner for each question, and checks the plans against each other. |
| **Planner** | `planner` | Agrees the plan with you, and reviews every build with you. |
| **Docs finder**, **Docs reader** | `docs_finder`, `docs_reader` | Find and quote the lines of STACK's documentation and the solved examples that a question needs. |
| **AI author** | `author` | Writes the whole question: text, variables, inputs, marking and question tests. |
| **Tricky student**, **Typical student** | `breaker`, `student` | Try the question as a student sees it, without seeing how it is built. |

**The build.** The AI author writes, then code checks: first STACKER's own checks on what it wrote, then STACK's engine, which renders the question, tries answers and runs the question tests on several variants. A failure goes back to the AI author with the reason, up to three rounds. The build works in memory; the draft's branch is read before it and written after it.

**The review.** There is no reviewing agent: the Planner and the person review together, with the students' findings, the answers tried and the preview in front of them. Nothing goes into the bank unless the person presses **Add to bank** or asks for it in the chat.

**Pipelines.** The steps above are `standard`, the default. Others are in `definitions/pipelines/`, and your own go in `my_pipelines/`; `PIPELINE` in `.env`, or the Assistants page, chooses the one in use. A pipeline is a file that names its assistants, how it plans and builds, and which checks and tools it turns on (`agents/pipelines.py`).

**What the bank keeps.** Each question has its `.xml`, the only source of truth; its description, which is the plan brought up to date when the question goes in; and a log of what happened and why. The log is a record: nothing depends on it to pass work along.

**Repo hosts.** Banks are on GitHub today. The assistants speak of issues, branches and review requests, which GitLab and Forgejo have too, and `agents/question_bank.py` is where most of the host's own commands are.

**Where it is going.** The aim is that everything in the app can be seen and edited in the app, the pipeline first. A web version hosted by IDEMS is planned, so that nothing needs installing: [what hosting it will need](docs/webapp/hosting.md). Open work is in the [issues](https://git.idems.international/IDEMSInternational/STACKER/issues).

## Design principles

**1. Model-agnostic.** This system should be able to swap which AI company/model powers its agents (Claude, GPT, an open model, etc.) without rewriting every agent. In practice: every agent talks to the general `AgentBackend` interface (`agents/backend.py`), never to a provider's SDK directly. Whenever a choice risks working only with one provider (a provider-specific feature, a convenience API), that gets flagged explicitly and decided deliberately — not assumed.

**2. Modular enough to retrofit an orchestration tool later.** IDEMS may move toward a dedicated multi-agent orchestration tool (e.g. LangGraph) at some point. This project currently hand-rolls its own orchestration (plain Python — see `PROJECT_LOG.md`'s "why not LangGraph" entry, 2026-07-02, and its 2026-07-30 revisit, which is the current reasoning), but that choice should be *replaceable*, not load-bearing everywhere. Concretely: the layer that decides which agent runs after which, how state/results flow between agents, and where human-approval gates sit, must stay in its own clearly bounded module — separate from individual agents' logic, the model backend, and the UI — so that layer specifically (and only that layer) can be swapped out for an orchestration tool later without touching the rest of the codebase.

*Note: not every loop in this codebase is "orchestration" in this sense. A single agent making a tool call mid-task (e.g. fetching an on-demand reference doc) is internal to that one agent's call and lives in the model backend, not in the orchestration layer — it isn't what an orchestration tool like LangGraph would replace.*

## How the AI author gets its reference material

It reads only what the question needs, chosen again after each failure.

1. **Sheets** (`reference/stack-docs/cheat-sheets/`): one per STACK topic, with its practical rules and above all the mistakes STACK doesn't report. In the default pipeline the docs finder names sheets from their index, docs readers copy out the lines that matter, and code keeps only lines that are really there. In a pipeline without the `docs_reader` tool, the Reference picker (`retriever`) chooses whole sheets instead. The Planner can suggest sheets either way.
2. **Solved examples**, from the open bank: quoted in the same way, or proposed whole as a starting point.
3. **STACK's full documentation** (`reference/stack-docs/on-demand/`): read one page at a time, by the Planner, and by the AI author in pipelines without `docs_reader`.

## ⚠️ Known limitation: prompt caching works differently per provider

Large, stable blocks sit at the front of every prompt (each assistant's instructions, the reference material). They stay affordable only because providers bill a repeated prompt prefix at a cheaper cached rate. How that works is provider-specific, so it is not part of the model-agnostic `AgentBackend` interface (`agents/backend.py`). A deliberate, flagged trade-off (`PROJECT_LOG.md`, "Reference documentation strategy", 2026-07-03):

- **Anthropic (Claude):** caching only happens where the request marks it (`cache_control`). `agents/backend.py` places those markers, and `/cache 1h` or `/cache 5m` chooses how long an entry lives.
- **xAI (Grok), OpenAI and DeepSeek:** caching is automatic, with nothing to mark and no lifetime to choose, so the `/cache` dial does nothing for them. xAI's cache lives on individual servers, so every Grok call carries an `x-grok-conv-id` header (declared in `agents/model_registry.py`) to keep an agent on the server that holds its entries (`PROJECT_LOG.md`, "Grok's caching explored", 2026-09-03).
- **Any other provider, including the models through OpenRouter:** check how it caches before assuming the cost profile carries over, and read `experiments/pipeline_usage_journal.csv` after a first sitting.
