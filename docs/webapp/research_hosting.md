# Hosting, deployment, monitoring and backups for the STACK question web app

Research for the web-app plan. Written 2026-10-03. Nothing in the repo was changed. No pipeline, live test or paid model API was run. The only commands run were read-only: `docker stats` on the already-running local STACK-API containers and `docker manifest inspect` on the two STACK images.

**Labels.** **Fact** = read in an official page (URL and access date given) or measured here. **ESTIMATE** = my arithmetic or judgement, not measured. **UNVERIFIED** = I could not confirm it from an official source in this session. All web pages were accessed on **2026-10-03**. Where a page showed its own last-updated date I give it. Prices exclude VAT unless stated.

---

## 0. Key findings first

1. **Hetzner, the usual "cheap EU VM" answer, changed a lot in 2026.** Cloud prices rose twice (1 April and 15 June 2026). The shared "Cost-Optimized" plans rose about 30-38%; the "Regular Performance" (CPX) and dedicated (CCX) lines more than doubled. Example (Germany/Finland): CX33 (4 vCPU, 8 GB) €6.49 → €8.49; CPX32 (4 vCPU, 8 GB) €13.99 → €35.49 a month. Source: Hetzner's own price-adjustment page (last change 2026-07-08). On top of that, **every Hetzner cloud plan page I fetched today shows "currently unavailable"** in the EU locations (CX, CAX, CPX and CCX). Whether that is real stock-out or text the page shows before its script loads is **UNVERIFIED**; a third-party digest reported all Cost-Optimized plans "not available" on 4 September 2026. **Michele must try to create a server in the Hetzner console before we bet on Hetzner.**
2. **The STACK-API images are amd64 only (fact, measured).** `mathinstitut/goemaxima:2026042200-latest` is a single-architecture amd64 image; `stackmaths/stackapi:2026042200-latest` is amd64 plus an attestation entry. So the cheap ARM plans (Hetzner CAX, Scaleway COPARM) cannot run STACK-API without rebuilding the images ourselves.
3. **The STACK-API is small at rest (fact, measured here):** `stack` 119.5 MiB, `maxima` 68.9 MiB idle. Goemaxima's own README says about 50 MB idle and up to 250 MB "on heavy use", and at most 32 Maxima processes at once (`GOEMAXIMA_NUSER`). Capacity under real load is still **UNVERIFIED**: a load test is needed (also flagged in `ground_single_user.md` E1).
4. **Correction to the grounding file.** `ground_single_user.md` E1 reads `GOEMAXIMA_QUEUE_LEN: 32` (`stack-api/docker-compose.yml`) as a capacity number. Per goemaxima's README, `GOEMAXIMA_QUEUE_LEN` is "the target number of processes that are idle and ready to accept a request" (default 3), and the concurrency cap is `GOEMAXIMA_NUSER` (max 32). Our compose file keeps 32 idle Maxima processes ready, which costs memory, not capacity. Worth revisiting before production sizing.
5. **Managed Postgres with real point-in-time recovery (PITR) is documented at OVHcloud, Render, Fly.io and Railway; I could not find it documented at Scaleway; Hetzner has no managed Postgres at all** (its "What's New" for 2026 lists none). Scaleway's docs describe automatic logical backups and volume snapshots only.
6. **The US PaaS options (Render, Fly.io, Railway) all offer an EU region and a DPA, but they are US companies.** Their EU region keeps data in the EU; whether that is enough for a given school or university customer is a legal question I cannot settle (see §6). EU-owned options: Hetzner (DE), Scaleway (FR), OVHcloud (FR), Scalingo (FR).
7. **The biggest data flow is not the hosting.** Every agent run sends the teacher's plan, files and question text to a model provider (Anthropic, xAI, DeepSeek, OpenRouter, ...), most of them outside the EU. EU hosting does not change that. In BYOK the user has their own contract with the provider; in "we provide the model" mode we become the one sending data to them and must list them as sub-processors. This matters more for GDPR than the choice of VM.
8. **Recommendation (§5):** phase 1 on **EU VMs with Docker Compose** (Hetzner if Michele can actually order servers; otherwise Scaleway Instances), with **Postgres in a container backed up by pgBackRest to object storage at a different provider**, Sentry's EU region for errors, an external uptime monitor emailing Michele, and GitHub Actions building images. Move Postgres to a managed service with documented PITR (OVHcloud, or Scaleway once PITR is confirmed) when paid metering starts, because then the database holds billing records. A PaaS (Render Frankfurt, Fly.io Frankfurt/Amsterdam) is the "least to operate" alternative at roughly 3-5× the infrastructure bill.

---

## 1. What has to run (from the code and the grounding files)

| Piece | What it is | Size today | Source |
|---|---|---|---|
| Web + API | FastAPI over `agents/app_service.py` and the per-session `EventStream`, serving the React app and Server-Sent Events (SSE) | small; one Python process ~95 MB after imports | `ground_single_user.md` §3 (measured) |
| Run workers | Separate processes, each hosting many runs as threads (the grounding file's recommendation) | ~95 MB per process + ~10-20 MB per active run (ESTIMATE) | `ground_single_user.md` §3 |
| STACK-API | Two containers: `stackmaths/stackapi` and `mathinstitut/goemaxima`; goemaxima needs `CAP_SETUID`/`CAP_SETGID` unless `GOEMAXIMA_PROCESS_ISOLATION=none` | 120 MiB + 69 MiB idle (measured), Maxima up to ~250 MB under load (README) | `stack-api/docker-compose.yml`; goemaxima README |
| Postgres | Users, encrypted API keys (D8), usage/metering rows, run registry and events (D9/D11), saved settings, per-user bank registry | small at first (ESTIMATE: well under 10 GB in year one) | `ground_single_user.md` §2 item 4 |
| Object storage | Uploaded files (D9), database backups, maybe Moodle export downloads | small at first | D9, backups |
| Local disk on workers | Per-tenant git clones and worktrees of the users' banks | bank clones 3.3-10 MB, worktrees 0.5-3 MB each (measured) | `ground_single_user.md` B4-B7 |
| Redis | **Optional.** Only needed if API and workers pass events through it. Postgres `LISTEN/NOTIFY` plus a table-based job queue can do the same job in phase 1 (ESTIMATE, a design choice to confirm in the architecture plan) | - | - |

Two consequences for hosting:

- **The git clones are a cache, not data.** The questions live in the user's GitHub or Forgejo repo, and the pipeline commits progress to a branch (`commit_progress`, defined at `agents/question_bank.py:1788`). So the worker's disk can be thrown away and re-cloned. That matters on PaaS: on Render, "Adding a disk to a service prevents zero-downtime deploys" and a service with a disk cannot scale to more than one instance (https://render.com/docs/disks, accessed 2026-10-03). Treating clones as disposable avoids needing a persistent disk at all.
- **Run workers can't be "drained" quickly.** A sitting's thread lives for hours while it waits for the teacher's reply (`app_service.py:252`, `ui_bridge.py:95`, cited in `ground_single_user.md` D10). A deploy that restarts workers ends every open sitting. "Zero-downtime" therefore applies to the web/API layer only; for workers, the plan should be: stop sending new runs to the old worker, give running build loops a few minutes, then restart, and rely on the branch-based resume (`resume_editing_session`, `question_bank.py:1706`). Deploy workers outside teaching hours.

---

## 2. Options compared

Four realistic shapes for a two-person team (Michele + Claude Code). Costs are **ESTIMATES** from list prices accessed 2026-10-03, infrastructure only (no model API spend, no VAT). "Phase 1" = private beta, up to ~20 users, 1-3 runs at once. "~100 active users" = I assume 10-20 runs at once at peak (ESTIMATE, not measured anywhere).

### Option A: EU VMs + Docker Compose, Postgres self-run (Hetzner, or Scaleway Instances)

**What runs where.** One production VM runs everything in Docker Compose: reverse proxy (Caddy or kamal-proxy) with TLS, FastAPI, 1-2 run-worker processes, the two STACK-API containers on an internal network only, and Postgres with pgBackRest. A second small VM is staging. At ~100 users, Postgres moves to its own VM and the app VM grows.

**Hetzner facts** (all accessed 2026-10-03):
- Prices from 15 June 2026, Germany/Finland, per month: CX23 (2 vCPU/4 GB/40 GB) €5.49; CX33 (4/8/80) €8.49; CX43 (8/16/160) €15.99; CX53 (16/32/320) €29.49; CAX21 (ARM 4/8) €10.49; CPX22 (2/4) €19.49; CPX32 (4/8) €35.49; CPX42 (8/16) €69.49. Specs from https://www.hetzner.com/cloud/cost-optimized and https://www.hetzner.com/cloud/regular-performance; prices from https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/ (last change 2026-07-08, created 2026-06-15). Applies to new orders and rescales.
- All plan pages show "currently unavailable" for FSN1/NBG1/HEL1 as fetched today (https://www.hetzner.com/cloud/cost-optimized, /regular-performance, /general-purpose). **UNVERIFIED** whether that reflects real stock. Third-party report: https://agentdeals.dev/digest/2026-w25 and a user thread of 1-2 August 2026 saying cheap CX servers come and go (https://meta.discourse.org/t/any-cheaper-alternatives-to-hetzner/409037).
- Hetzner's "What's New" lists for 2026 a CPX12 launch in EU (July), the price adjustment (May notice, June effective), and an experimental inference platform (August); no managed database (https://docs.hetzner.cloud/whats-new).
- Primary IPv4: €0.50/month (https://docs.hetzner.com/general/infrastructure-and-availability/ipv4-pricing, last change 2023-04-13).
- Server backups: 7 daily backup slots, volumes excluded (https://docs.hetzner.com/cloud/servers/backups-snapshots/overview/, last change 2026-09-03). The price of backups as **20% of the server price** comes from third-party pages only (**UNVERIFIED** on an official page today).
- Object Storage: S3-compatible, FSN1/NBG1/HEL1, versioning, object lock, expiry, server-side encryption (https://www.hetzner.com/storage/object-storage/ and https://docs.hetzner.com/storage/object-storage/overview). Base fee includes 1 TB storage + 1 TB egress; €6.49/month base is from a third-party summary dated July 2026 (**UNVERIFIED** on the official page today).
- DPA: concluded in the customer account (https://accounts.hetzner.com/account/dpa), template at https://www.hetzner.com/AV/DPA_en.pdf; EU cloud locations keep data in the EU; customer master data always in the EU (https://docs.hetzner.com/general/company-and-policy/data-protection-at-hetzner, last change 2026-07-20).

**Scaleway Instances as the fallback for Option A** (https://www.scaleway.com/en/pricing/virtual-instances/, Paris, accessed 2026-10-03, no date on page): DEV1-S (2 vCPU/2 GB) €6.55; BASIC2-A2C-4G (2/4) €16.79; PRO2-XXS (2/8) €40.95 per month. "List prices include egress and IPv6 addresses. Storage (local, block) and attached public IPv4 addresses are excluded."

| Cost (ESTIMATE) | Hetzner if CX is orderable | Hetzner if only CPX | Scaleway Instances |
|---|---|---|---|
| Phase 1 | prod CX33 €8.49 + backups ~€1.70 + staging CX23 €5.49 + 2 IPv4 €1.00 + object storage ~€6.49 ≈ **€23/month** | prod CPX32 €35.49 + staging CPX22 €19.49 + backups + IPv4 + storage ≈ **€70/month** | prod BASIC2-A2C-4G €16.79 + staging DEV1-S €6.55 + block storage ~€4 + IPv4 (price UNVERIFIED) + object storage ~€1 ≈ **€35-45/month** |
| ~100 active users | app CX43 €15.99 + db CX33 €8.49 + backups ~€4.90 + staging €5.49 + IPv4 €1.50 + storage €6.49 ≈ **€45/month** | CPX42 + CPX32 + CPX22 ≈ **€135/month** | PRO2-XXS ×2 (app, db) ≈ €82 + staging + storage ≈ **€100-120/month** |

**PITR:** self-run with pgBackRest (§4). **Operated by:** Michele + Claude Code entirely (OS updates, Postgres, backups, restore drills).

### Option B: EU VMs + managed Postgres in the same provider (Scaleway or OVHcloud)

Same as A, but Postgres is the provider's managed service, so we never patch or back up the database server ourselves.

**Scaleway Managed PostgreSQL** (https://www.scaleway.com/en/pricing/managed-databases/, accessed 2026-10-03, no date on page): DB-DEV-S (2 vCPU/2 GB) €0.0156/h ≈ €11.39/month; DB-PLAY2-NANO (2/4) €0.0432/h ≈ €31.54; DB-POP2-2C-8G (2/8) €0.1434/h ≈ €104.68; block storage 5K €0.0993/GB-month; backups €0.03/GB-month. Regions Paris, Amsterdam, Warsaw (https://scaleway.com/en/docs/account/reference-content/products-availability, via search result). HA = a hot standby "in the same data center but in two separate racks", failover IP announced "within 10s" (https://www.scaleway.com/en/docs/managed-databases-for-postgresql-and-mysql/faq.md, validated 2025-12-19). Backups: "a complete dated export of a logical database stored on a backup backend"; snapshots of the block volume; **PITR is not mentioned** (https://www.scaleway.com/en/docs/managed-databases-for-postgresql-and-mysql/concepts.md, last updated 2025-10-29). So with Scaleway the realistic recovery point is the last daily backup or snapshot (**UNVERIFIED**: ask Scaleway support whether PITR exists). Object Storage: Standard multi-AZ €0.01606/GB-month, one-zone €0.00803, 75 GB egress free then €0.01/GB, requests included (https://www.scaleway.com/en/pricing/storage/). DPA: Scaleway publishes a GDPR Art. 28 DPA, downloadable from the console (https://www.scaleway.com/en/docs/account/how-to/download-scaleway-contracts.md, via search; DPA text quoted from a mirrored PDF, so **UNVERIFIED** that it is the current version).

**OVHcloud Managed PostgreSQL** (https://www.ovhcloud.com/en/public-cloud/postgresql/, accessed 2026-10-03; prices shown in USD on that page): Discovery from $64.24/node/month, 1 node, 48-hour backup retention, no SLA; Production from $81.76/node/month, 2 nodes with multi-AZ failover, 14-day retention, 99.95% SLA; Advanced from $83.074/node/month, 3 nodes, 30-day retention. "Point in time recovery" on all plans. Backups: "PITR on object storage", continuous, RPO "a few minutes", replicated to another region (https://docs.ovhcloud.com/en/guides/public-cloud/databases/backups.md, via search). OVHcloud compute instance prices: **UNVERIFIED** (the prices page did not render). OVHcloud DPA: **UNVERIFIED** (not fetched).

| Cost (ESTIMATE) | Scaleway (VM + managed PG) | OVHcloud (VM + managed PG) |
|---|---|---|
| Phase 1 | BASIC2-A2C-4G €16.79 + DB-DEV-S ~€11.39 + 10 GB storage ~€1 + staging DEV1-S €6.55 (staging DB in a container) + object storage ~€1 + IPv4 ≈ **€40-50/month** | Discovery ~$64 + one small instance (UNVERIFIED, perhaps $15-30) ≈ **$80-100/month** |
| ~100 active users | PRO2-XXS €40.95 + DB-PLAY2-NANO with HA (≈ 2 × €31.54, HA price UNVERIFIED) + staging + storage ≈ **€120-150/month** | Production 2 nodes ~$164 + instances (UNVERIFIED) ≈ **$200-250/month** |

**PITR:** OVHcloud documented (48 h on Discovery, 14 days on Production); Scaleway not documented. **Operated by:** Michele + Claude Code for the VM; provider for the database.

### Option C: Managed PaaS in an EU region (Render Frankfurt, Fly.io Frankfurt/Amsterdam, Railway Amsterdam)

No servers to patch. Each piece is a "service": web/API, worker, two STACK-API private services, managed Postgres.

**Render** (Frankfurt is its only EU region; region can't be changed after creation: https://render.com/docs/regions, accessed 2026-10-03, no date shown).
- Prices: the official pricing page did not render for me. A third-party review citing render.com/pricing gives: Starter $7 (512 MB/0.5 CPU), Standard $25 (2 GB/1 CPU), Pro $85 (4 GB/2 CPU); Postgres Basic-256mb $6, Basic-1gb $19, Pro-4gb $55, storage $0.30/GB-month; and a plan change on 1 August 2026: workspaces Hobby free, Pro $25 flat, Scale $499 flat, included bandwidth cut to 5 GB (Hobby) / 25 GB (Pro), $0.15/GB over (https://jwatte.com/blog/render-com-platform-review.md). **UNVERIFIED** on Render's own page.
- PITR: "Past 3 days" on Hobby, "Past 7 days" on Pro or higher; logical exports kept 7 days; not for free databases (https://render.com/docs/postgresql-backups, accessed 2026-10-03).
- Disks: block zero-downtime deploys and multi-instance scaling (https://render.com/docs/disks). Fine for us if clones stay disposable (§1).
- DPA at https://render.com/dpa; EU-US Data Privacy Framework certified as of 6 January 2025 (https://render.com/changelog/render-achieves-certification-under-the-eu-us-data-privacy-framework, via search).
- **UNVERIFIED:** whether Render lets goemaxima keep `CAP_SETUID`/`CAP_SETGID`; if not, `GOEMAXIMA_PROCESS_ISOLATION=none` is the fallback (goemaxima README), which weakens isolation between Maxima evaluations.

**Fly.io** (https://docs.fly.io/reference/regions and https://docs.fly.io/about/pricing, accessed 2026-10-03).
- EU regions: ams, arn, cdg, fra, lhr; Managed Postgres (MPG) in ams, fra and lhr among others.
- Machines (base rates, Ashburn): shared-cpu-1x/1 GB $6.70; shared-cpu-2x/2 GB $13.39; shared-cpu-2x/4 GB $20.77; shared-cpu-4x/8 GB $41.55; Frankfurt applies a 1.154× multiplier. Volumes $0.15/GB; dedicated IPv4 $2/month; EU egress $0.02/GB. Pricing page references the July 2024 pricing change; no page date.
- MPG (https://fly.io/mpg): Basic (shared-2x, 1 GB) $38; Starter (2 GB) $72; Launch (performance-2x, 8 GB) $282; storage $0.28/GB; HA (primary + replica with failover) on all tiers; backups with 10-day retention and point-in-time restore into a new cluster. The MPG docs page lists "security patches and version upgrades" as "under development" (https://docs.fly.io/mpg).
- DPA: downloadable from the dashboard's Compliance page, SCCs for transfers (from https://community.fly.io/t/request-for-gdpr-data-processing-agreement-dpa/25461 and third-party pages; **UNVERIFIED** on an official Fly page).

**Railway** (https://railway.com/pricing and https://docs.railway.com/reference/deployment-regions, accessed 2026-10-03).
- EU region: "EU West Metal", Amsterdam.
- Hobby $5/month, Pro $20/month per workspace, each including that much usage; RAM $10/GB-month, CPU $20/vCPU-month, volumes $0.15/GB, egress $0.05/GB.
- Postgres runs on a volume; volume backups plus PITR through pgBackRest WAL archiving to a Railway bucket (https://docs.railway.com/guides/postgres-backups-restores, https://docs.railway.com/volumes/point-in-time-recovery, via search).
- DPA at https://railway.com/legal/dpa with SCCs (via search).

| Cost (ESTIMATE) | Render Frankfurt | Fly.io fra | Railway ams |
|---|---|---|---|
| Phase 1 | Pro workspace $25 + API Standard $25 + worker Standard $25 + stackapi Starter $7 + maxima Standard $25 + Postgres Basic-1gb $19 + storage ~$3 ≈ **$130**; staging ≈ +$40 → **~$170/month** | API 1x/1 GB ~$7.73 + worker 2x/2 GB ~$15.45 + stackapi ~$7.73 + maxima 2x/2 GB ~$15.45 + MPG Basic $38 + 10 GB $2.80 + IPv4 $2 ≈ **$90**; staging ≈ +$15 → **~$105/month** | Pro $20 incl. $20 usage; ~1.5 GB average RAM + small CPU ≈ $20-35 total → **~$35-50/month** with staging |
| ~100 active users | 2 × API Standard, worker Pro $85, maxima Pro $85, stackapi Standard, Postgres Pro-4gb $55 + storage + bandwidth overage ≈ **$350-400/month** | worker 4x/8 GB ~$48, 2 × maxima 2x/4 GB ~$48, 2 × API ~$15, stackapi ~$15, MPG Starter $72 + storage ≈ **$210-240/month** | ~4 GB average RAM ($40) + ~1 vCPU ($20) + PITR bucket ≈ **$70-100/month** |

### Option D (named for completeness): EU-owned PaaS, Scalingo or Clever Cloud

Scalingo (France) says all its database plans include daily backups and PITR for PostgreSQL; Starter is single-node (98% SLA), Business multi-node (99.96%) (https://scalingo.com/pricing, accessed 2026-10-03). Containers go from S (256 MB) to 3XL (8 GB) (https://doc.scalingo.com/platform/internals/container-sizes). Prices did not render (**UNVERIFIED**). It is buildpack-based; running the two STACK-API Docker images there is **UNVERIFIED**, and goemaxima's root/capability needs make it doubtful. Clever Cloud: not researched (**UNVERIFIED**). Worth a look only if a customer demands an EU-owned PaaS.

---

## 3. Side-by-side summary

| | A: EU VM + Compose, self-run PG | B: EU VM + managed PG | C: US-owned PaaS, EU region |
|---|---|---|---|
| Phase 1 cost (ESTIMATE) | €23 (Hetzner CX) to €70 (Hetzner CPX); €35-45 Scaleway | €40-50 (Scaleway) / $80-100 (OVHcloud) | $35-50 (Railway), ~$105 (Fly), ~$170 (Render) |
| ~100 users (ESTIMATE) | €45-135 | €120-150 / $200-250 | $70-100 / $210-240 / $350-400 |
| PITR | Ours (pgBackRest), RPO ~1 min if configured (ESTIMATE) | OVH: yes (48 h-30 days); Scaleway: not documented | Render 3/7 days; Fly 10 days; Railway yes (pgBackRest) |
| EU residency | Yes (DE/FI or FR/NL/PL) | Yes (FR/NL/PL or FR/DE/PL) | Data in EU region; companies are US |
| DPA | Hetzner in-account; Scaleway console | Scaleway; OVH (UNVERIFIED) | Render, Railway public; Fly in dashboard (UNVERIFIED) |
| STACK-API fits | Yes (amd64 VM, full Docker caps) | Yes | UNVERIFIED (capabilities); `PROCESS_ISOLATION=none` fallback |
| Who operates | Michele + Claude Code: OS, Docker, Postgres, backups | Same minus Postgres | Provider runs the platform; we run deploys |
| Lock-in | Lowest (plain Docker Compose) | Low | Medium (platform configs; Fly/Render specifics) |
| Main risk | Self-run DB discipline; Hetzner stock and prices | Scaleway PITR gap; OVH price | Cost; capabilities; US jurisdiction questions |

---

## 4. Deployment, monitoring, backups (independent of the option)

### 4.1 Deployment

- **Build:** GitHub Actions builds the API/worker image (and the frontend bundle) on every push to `master`, tags it with the commit SHA and pushes it to GitHub Container Registry. Run the unit tests first (`FULL_SUITE=1 python -m pytest -n auto -q` is the project's own full-suite command, CLAUDE.md). STACK-API images are pulled pinned by tag (today `2026042200-latest`); better to pin by digest so a re-tag upstream can't change production silently.
- **GitHub plan limits (fact):** "If you are using GitHub Free, environment secrets are only available in public repositories"; required reviewers on private repos need Enterprise (https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments, accessed 2026-10-03). For a private repo on Free, use repository secrets plus a manual `workflow_dispatch` "deploy to production" job as the approval gate. Michele's GitHub plan: **UNVERIFIED**.
- **Ship to the VM (Options A/B):** two choices.
  - *Plain Compose over SSH:* `docker compose pull && docker compose up -d`. Simple; each restarted container has a few seconds of downtime.
  - *Kamal:* kamal-proxy health-checks the new container ("hit `/up` once every second until we hit the deploy timeout") and switches traffic only when it's healthy, with Let's Encrypt TLS (https://kamal-deploy.org/docs/configuration/proxy/, accessed 2026-10-03). Its response timeout "defaults to 30 seconds" and buffering is on by default. **UNVERIFIED** how that interacts with our long SSE streams: if Kamal is chosen, raise the timeout and turn response buffering off for the SSE route, then test. Caddy is the alternative proxy.
  - Recommendation: Kamal for the stateless web/API; workers restarted deliberately (§1).
- **Staging:** its own small VM (or PaaS environment), its own database, its own GitHub App registration (D7), its own Sentry environment, never real customer keys. Smoke tests on staging should use the existing record-and-replay backend (`agents/replay_backend.py:1-3`: "re-run it for free against the saved responses") so a deploy check never bills a model (CLAUDE.md memory: "Ask before running the agent"). A real-model smoke run is Michele's call each time.
- **Secrets:** on the VM, one `.env` file per environment, readable only by the deploy user, written by the deploy job from GitHub secrets (or kept encrypted in the repo with SOPS + age, ESTIMATE of fit). The **key-encryption key for users' API keys (D8)** must not live in the database or in the database backups; keep it in the server environment plus an offline copy in Michele's password manager. Without it, a restored database has unreadable keys, so every restore drill must test decrypting one test key.
- **Repo-agnosticism note:** using GitHub Actions and GHCR for *our* CI is separate from the users' banks, so it does not weaken repo-agnosticism. Keep the deploy steps as a plain script so they can also run from a laptop or Forgejo Actions.

### 4.2 Monitoring and alerting (all alerts to Michele's email)

| Need | Option 1 (recommended phase 1) | Option 2 | Facts |
|---|---|---|---|
| Errors | **Sentry SaaS, EU region** | Self-hosted GlitchTip | Sentry EU = Frankfurt (`de.sentry.io`); events, logs, replays stay in region, but "user accounts, notification settings, and 2FA authenticators", org metadata and audit logs are US-only; an existing org can't change region, only a new org (https://docs.sentry.io/organization/data-storage-location/). Developer plan free, 1 user, 5,000 errors; Team $26/month annual (https://sentry.io/pricing/). GlitchTip: 512 MB RAM recommended, Postgres 14+, Valkey/Redis optional, ~30 GB per 1M events/month (https://glitchtip.com/documentation/install). All accessed 2026-10-03. |
| Uptime | **UptimeRobot Solo** (€9/month) or Better Stack | Better Stack free | UptimeRobot free: 50 monitors, 5-minute interval, "Good for hobby and non-profit projects"; Solo from €108/year (https://uptimerobot.com/pricing/). Better Stack free: 10 monitors "for personal projects", 30-second checks (https://betterstack.com/pricing). The monitor must live outside our own infrastructure. |
| Backup/cron heartbeat | The uptime tool's heartbeat monitor (Better Stack lists "monitors & heartbeats") | - | A missed backup or restore-drill heartbeat emails Michele. |
| Logs | Docker's local logs with rotation on the VM; errors go to Sentry | Better Stack Logs (EU ingest $0.10/GB) or Grafana Cloud (free 50 GB logs, 14 days) | https://betterstack.com/pricing; https://grafana.com/pricing/. Grafana Cloud EU region availability **UNVERIFIED**. |
| Metrics | Phase 1: none beyond uptime + Sentry | Grafana Cloud free (10k series) scraping goemaxima's `/metrics` | goemaxima exposes `/metrics` for Grafana (https://projects.academiccloud.de/projects/netzwerk-mathe-digital/wiki/performance-measurement-goemaxima-container.markdown?version=1). |

**Scrubbing secrets and personal data (required, from the code):**
- Today every token of agent thinking and replies is `print()`ed to stdout (`backend.py:876-902`, `openai_backend.py:510-540`, per `ground_single_user.md` D4). On a server that puts every teacher's content into the logs. Hosted runs must turn console output off before any log shipping is set up.
- Sentry: set `send_default_pii=False`, keep the default event scrubber, add a `before_send` that drops prompt/plan text and anything that looks like an API key, and turn on server-side scrubbing. The docs say to "scrub any data before it is sent" and that stack-trace local variables "can be scrubbed, or this behavior can be disabled altogether" (https://docs.sentry.io/platforms/python/data-management/sensitive-data/, accessed 2026-10-03). Local variables matter here: `Session` holds `api_key` and its repr doesn't exclude it (`session.py:112`, per `ground_single_user.md` §3). Turn local-variable capture off.
- Log ids and metadata only: user id, run id, model, token counts, durations, error class. Never prompts, files, question XML or keys.

### 4.3 Backups and restore drills

| What | How | Where | Retention (proposal) |
|---|---|---|---|
| Postgres (Options A, or C on Railway) | pgBackRest: weekly full, daily differential, continuous WAL archive; `archive_timeout` ~60 s gives an RPO of about a minute (ESTIMATE). pgBackRest 2.59.2 (27 Sept 2026) supports S3-compatible repositories, built-in encryption, retention policies, and reading a versioned bucket "as it was at a point-in-time" (https://pgbackrest.org/). PITR needs a base backup plus archived WAL plus a recovery target (https://www.postgresql.org/docs/current/continuous-archiving.html, PostgreSQL 18 docs). | Object storage at a **different provider or location** from the database (e.g. DB on Hetzner, backups on Scaleway or another Hetzner location) | 30 days PITR window |
| Postgres (managed, Options B/C) | Provider PITR | Provider | Plan's window |
| Postgres, second copy (all options) | Nightly `pg_dump`, encrypted, to a separate bucket | Other provider | 30 daily + 12 monthly |
| Uploaded files (D9) | Object storage with **versioning** and an expiry rule for old versions; object lock on the backup bucket | Hetzner supports versioning, object lock, expiry (https://www.hetzner.com/storage/object-storage/); Scaleway versioning **UNVERIFIED** in what I read | 30 days of old versions |
| Search index for uploads | Rebuildable from the files | - | none |
| Users' question banks | Not ours to back up: they live on the user's GitHub/Forgejo. Worker clones are a disposable cache. | - | - |
| VM | Provider backups (Hetzner: 7 daily slots) plus everything needed to rebuild a VM kept as code (compose file, setup script) | Provider | 7 days |
| Encryption key for user API keys | Offline copy in Michele's password manager | Not in any backup bucket | Permanent |

**Restore drills.**
- *Weekly, automatic:* a scheduled job (on staging) restores the latest production backup into a throwaway Postgres container, checks row counts and that the newest usage row is recent, decrypts one test key, then pings a heartbeat. No ping = email to Michele.
- *Quarterly, by hand:* rebuild production from nothing on a fresh VM by following the runbook, and time it (that is our real recovery time). Claude Code can drive this; Michele watches and approves.

---

## 5. Recommendation

**Phase 1 (private beta, until paid metering starts): Option A.**
- Two EU VMs (production + staging) with Docker Compose, Kamal for the web/API, STACK-API on the internal network only (never port 3080 public: `ground_single_user.md` E2).
- Provider: **Hetzner** if Michele can actually create a CX33 (or CPX32) in FSN1/NBG1/HEL1 today; otherwise **Scaleway Instances** in Paris. x86 only, because of the STACK images.
- Postgres in a container with pgBackRest to object storage at the other provider, plus nightly `pg_dump`.
- Sentry EU (free Developer plan while Michele is the only user; Team when someone else joins), UptimeRobot Solo or Better Stack for uptime and heartbeats, all emailing Michele.
- GitHub Actions → GHCR → deploy job with a manual "production" trigger.
- Cost: ESTIMATE €25-75/month for infrastructure, plus €0-35 for monitoring.

**Phase 2 (when paid metering is live, or past ~50 paying users): move Postgres to managed PITR.** Once the database holds billing records, losing a day of it is no longer acceptable, and patching a database server is the hardest routine job for a two-person team. Pick **OVHcloud Production** (documented PITR, 14 days, two nodes), or Scaleway HA if Scaleway confirms PITR. Compute stays on VMs.

**Why not a PaaS from day one?** It is the least work to operate, and Fly.io (~$105/month) or Railway (~$35-50/month) could be cheaper in phase 1 than Hetzner CPX. Against it: whether goemaxima's capabilities work there is unverified; Render needs no disk only if clones stay disposable; the US-company question will come up with EU schools; and at ~100 users Render costs about 3-5× Option A. **If Michele prefers not to own any server at all, choose Fly.io (fra) with MPG**, after one test that the STACK-API containers run there.

**What Michele can run himself with Claude Code, and what needs a managed service:**

| Job | Who | Notes |
|---|---|---|
| Deploys | Michele (presses "deploy" in GitHub) | Claude Code writes and maintains the workflow |
| Reading alerts and errors | Michele (email), Claude Code diagnoses | Sentry links in the email |
| OS security updates | Automatic (unattended upgrades) | Claude Code checks monthly; reboots in a quiet hour |
| Resizing a VM | Michele in the provider console, or Claude Code via the provider CLI | A few minutes of downtime |
| Postgres minor updates | Claude Code, scheduled | Changing the image tag + restart |
| Postgres major upgrades | Claude Code, planned, with a fresh backup and a rehearsal on staging | The riskiest routine job: the main reason to go managed in phase 2 |
| Restore drills | Automatic weekly; quarterly by hand with Claude Code | |
| Night and weekend incidents | Nobody on call | State it honestly in the terms: best-effort support, no SLA |
| Error tracking, uptime checks, object storage, DNS | **Managed services** | Must sit outside our own servers |

---

## 6. Flags (problems with decided items, risks to the rules)

1. **D10 and Maxima load:** sending every preview through our server is the right call, but every teacher's preview, "Show new example" and validation now costs our Maxima CPU. A per-user rate limit and the load test are needed before launch (`ground_single_user.md` E1/E2).
2. **D11 "runs surviving a page refresh"** is fine; **runs surviving a deploy** is not possible with in-memory sittings. Plan deploy windows and branch-based resume (§1).
3. **D8 key encryption:** a database backup without its encryption key is useless, and a backup stored together with the key is a leak. The key needs its own custody (§4.1).
4. **Model-agnostic:** hosting doesn't weaken it. But "EU hosting" can mislead customers: model calls leave the EU unless the user picks an EU-hosted model endpoint. Supporting a user's own endpoint keeps both model-agnosticism and an EU-only path, and needs the SSRF protections in `ground_single_user.md` A6.
5. **Repo-agnostic:** using GitHub for our CI/CD is fine; keep the deploy steps runnable without GitHub Actions (§4.1).
6. **Sentry EU still stores account data in the US** (fact, Sentry docs). If that's unacceptable, self-host GlitchTip (about 512 MB RAM plus Postgres).
7. **GDPR is a legal question.** Whether a US-owned PaaS with an EU region plus DPA/SCCs/DPF is enough for a given school or university is for a lawyer or DPO, not this report. Third-party blogs argue the US CLOUD Act still applies (e.g. https://sota.io/blog/railway-render-flyio-frankfurt-gdpr-cloud-act-eu-alternative-2026); that is an argument, not a ruling.
8. **Hetzner volatility:** two price rises in 2026 and possible stock-outs. Keep the setup provider-neutral (plain Docker Compose, S3-compatible storage) so moving takes an afternoon, not a project.

---

## 7. Open questions for Michele

1. Can you create a CX33 (or CPX32) at Hetzner in Falkenstein, Nuremberg or Helsinki today? If not, are you happy with Scaleway Paris?
2. Is your GitHub account Free, Pro or Team? (It decides whether environment secrets work in a private repo.)
3. Phase 1 database: self-run with automatic backups (cheapest, Claude Code operates it), or managed from day one (€10-65/month more, less to go wrong)?
4. Is an EU-owned provider a selling point you want to claim, or is "data stored in the EU" enough? It decides whether a US PaaS is acceptable at all.
5. What recovery point is acceptable before metering (lose the last minute, hour or day)? And after?
6. Deploy windows: is "workers restart at night CET, open sittings resume from their branch" acceptable to users?
7. Is "no SLA, best-effort support" acceptable for paying customers in the first year?

---

## 8. UNVERIFIED list

- Whether Hetzner cloud plans are actually orderable today in EU locations (all pages show "currently unavailable" as fetched).
- Hetzner backups at 20% of server price (third-party pages only); Hetzner Object Storage base price €6.49 (third-party, July 2026).
- Scaleway Managed PostgreSQL PITR (not found in docs); Scaleway HA node pricing; Scaleway IPv4 price; Scaleway Object Storage versioning (not read); current version of the Scaleway DPA.
- OVHcloud compute instance prices; OVHcloud DPA; EUR prices for OVHcloud managed PostgreSQL (page showed USD).
- Render prices and the 1 August 2026 plan change (third-party summary only; official pricing page did not render).
- Fly.io DPA location (community and third-party sources); Fly regional multiplier for ams.
- Whether Render, Fly.io or Railway allow goemaxima's `CAP_SETUID`/`CAP_SETGID`.
- SSE through kamal-proxy, Render, Fly.io or Railway proxies without buffering or timeouts.
- Scalingo prices and whether it can run the STACK-API Docker images; Clever Cloud not researched.
- Grafana Cloud EU region; whether Better Stack's free tier allows commercial use.
- STACK-API throughput under load (no load test run); Postgres size in year one; the "10-20 concurrent runs at ~100 users" assumption.
- Every monthly cost figure in this report (ESTIMATES from list prices accessed 2026-10-03; prices change, and Hetzner's changed twice this year).
