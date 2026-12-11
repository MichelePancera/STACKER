# The web app: what hosting it will need (for IDEMS)

*Written 2026-10-07 for IDEMS, who will run the servers. The full plan is [`docs/webapp_plan.md`](../webapp_plan.md) (§5 architecture, §7 data, §8 hosting); the technical detail is [`tech_plan.md`](tech_plan.md) §10.*

**What it is.** An IDEMS web service where maths authors write, check and manage STACK questions, by hand or with AI agents, or a mix. Their questions live in a **bank**, a git repository on the author's own GitHub (Forgejo later). No AI key is needed to start; opening or previewing anything never bills or writes anything.

**Where it stands.** The same pages and server run today as a desktop app, for one person on their own computer. There is no login, no database and no hosted deployment yet. Nothing below is built for hosting yet; it is what the code is being shaped for, so the choices are cheap to make now.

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

**A desktop app first (2026-10-08).** Before hosting, the same pages and server are packaged as a desktop app (Electron) that uses IDEMS's STACK server; the web app stays the goal. Plan and the questions for IDEMS about the STACK server: [`docs/desktop_plan.md`](../desktop_plan.md).

**To try it now** (one machine, no hosting): see the [README](../../README.md#7-run-it), step 7; `python -m webapp.server.standin --port 8000` runs it with a made-up bank and no keys, Docker or GitHub.
