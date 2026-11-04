# Attack review: cost per user (web-app plan)

Reviewer lens: **what one active teacher costs us per month, and which behaviour breaks the budget.**
Reviewed: `tech_plan.md`, `tech_sync_addendum.md`, `ui_synthesis.md` / `ui_sync_addendum.md` (skimmed for cost-relevant flows),
`checklist.md`, `research_keys_metering.md`, `research_usage_billing.md`, `research_hosting.md`,
plus repo files and the project's own usage logs. Nothing in the repo was modified; no model call was made.

Every number carries a tag:
- **[M]** measured (this repo's logs or a file I read today),
- **[P]** from an official price page fetched **2026-10-03** (URL given),
- **[N]** from one of the plan's research notes (which cite their own sources, dated 2026-10-03), not re-fetched by me,
- **[E]** my estimate (the arithmetic is shown so it can be redone).

---

## 0. Bottom line

1. **The plan has a ledger but no budget.** It never says how much a question, a sitting, a day or a free trial may
   cost. `quota_policy` has scopes `run|day|period` (`tech_plan.md:823`) but the customer unit is a **question credit**
   (decision 40, `tech_plan.md:1070`). Nothing caps what one credit can cost us, and the measured spread per question is
   about 1 to 65 (from $0.08 to $5.20 [M]).
2. **The Grok figures the cheap option is priced on are probably low.** A measured probe shows `completion_tokens`
   leaving out Grok's reasoning (finding F3). The headline "$0.36-0.62 per question" may hide a further 10-60% [E].
3. **The Sonnet 5 price is now settled.** Anthropic's page, fetched today, says $2/$10 is the standard price. So the
   brief's "~$2 median on Sonnet" is really about **$1.50** at today's price [M tokens, P price]. `agents/pricing.py:51`
   is 50% high (decision 6 can be closed).
4. **Price floors (ESTIMATE, before any profit or Michele's time):**
   - metered, Grok: about **$1.40-1.80 per question**; metered, Sonnet 5: about **$3.30**. A typical teacher (20
     questions a month) would pay **$30-65 a month**.
   - BYOK subscription: about **€4-5 a month at 100 users**, but **€8-17 a month at 10 users**, because fixed hosting
     dominates.
   - The biggest hidden term may be **tax on gross revenue, if the seller's regime taxes revenue: it includes
     the model cost passed through** (the rate is the accountant's). The second is the **MoR's 50¢ fixed fee** on small
     top-ups.
5. **Single behaviours that blow the budget:**
   - attaching a big book and letting the agent read many pages: Grok **doubles every rate above 200K input** [P], and
     the pages ride along in every later call;
   - "redo it" loops inside one question credit;
   - Stop after a passing draft has been pushed;
   - six retries of a 64K-token output;
   - choosing Opus or Fable in metered mode at a flat credit price;
   - a vision re-read of a 500-page book.

---

## 1. Inputs

### 1.1 Model prices (official pages, fetched 2026-10-03)

| Model | Input $/M | Cache write | Cache read | Output $/M | Source |
|---|---|---|---|---|---|
| Claude Sonnet 5 | 2 | 2.50 (5m) / 4 (1h) | 0.20 | 10 | [P] https://platform.claude.com/docs/en/about-claude/pricing, footnote 3: "The $2/$10 … pricing for Claude Sonnet 5 … is now the standard price. The previously scheduled increase to $3/$15 … on September 1, 2026 will not occur." |
| Claude Sonnet 5.5 | 2 | 2.50 / 4 | 0.20 | 10 | [P] same page (not in `pricing.py`) |
| Claude Haiku 4.5 | 1 | 1.25 / 2 | 0.10 | 5 | [P] same page |
| Claude Opus 4.8 | 5 | 6.25 / 10 | 0.50 | 25 | [P] same page |
| Claude Opus 5.5 | 4 | 5 / 8 | 0.20 (0.05x) | 20 | [P] same page (not in `pricing.py`) |
| Claude Fable 5.1 | 10 | 12.50 / 20 | 0.25 | 50 | [P] same page |
| Claude 4.6+ long context | "full 1M token context window at standard pricing" | | | | [P] same page. No long-context tier on Anthropic. |
| Claude `inference_geo: "us"` | 1.1x on everything | | | | [P] same page |
| Grok 4.6 | 2 (<200K) / **4 (≥200K)** | n/a (automatic) | 0.50 / 1.00 | 6 / **12** | [P] https://docs.x.ai/docs/models |
| xAI reasoning tokens | "billed as part of your total consumption" | | | | [P] https://docs.x.ai/docs/guides/reasoning |
| OpenAI text-embedding-3-small / -large | 0.02 / 0.13 | | | | [P] https://developers.openai.com/api/docs/pricing |
| OpenRouter credit purchase fee | 5.5% (Standard plan) | | | | [P] https://openrouter.ai/pricing |

### 1.2 Measured cost per question (this repo)

Source: `experiments/pipeline_usage_log.csv`, grouped by `run_id` (my aggregation, today). Runs since 2026-08-01:
n = 15, median **$0.62**, p90 **$2.33**, max $2.46 [M]. Completed questions by model:

| Model mix | Runs (date: cost, calls) | Median | Note |
|---|---|---|---|
| Grok 4.6 + Haiku Retriever | 09-03: $0.461/17, $0.623/17; 10-01: $0.575/18; 10-02: $0.476/17, $0.604/23 | **$0.575** [M] | `PROJECT_LOG.md:305,315`. Projection after session 2: $0.36-0.44 (`PROJECT_LOG.md:352`) [E, the project's own] |
| Sonnet 5 + Haiku, Sept (journal priced at $3/$15) | 09-01: $1.58/21; 09-03: $2.46/20, $2.28/20; 09-16: $2.33/42 | $2.30 logged → **≈$1.53 at today's $2/$10** | Repricing ×2/3 is [E]: the small Haiku share is not scaled. Sept runs also used the 1h cache TTL (2x writes, `log/2026-09.md:557`) |
| Sonnet 5, July (old topology with Reviewer, $2/$10) | 21 runs, $0.04-$5.20 | ≈$1.3 [M] | Outlier 20260724_105725: **$5.20 in 7 calls, 465,448-token input** (the reference-cache bug, `log/2026-07.md:667`) |
| Overhead for crashes and redos | 2026-10-02: crashed attempt $0.297 + completed $0.476 = $0.773 for one question (1.62x) | — | `PROJECT_LOG.md:305` [M]. I use **1.3x** as the typical overhead [E] |

Calls per question: 17-18 [M] (`PROJECT_LOG.md:305,315`), up to 42 (09-16) [M].

### 1.3 Infrastructure prices

| Item | Figure | Tag |
|---|---|---|
| Hetzner CX23/CX33/CX43 | page shows **"currently unavailable"** and no prices today | [P] https://www.hetzner.com/cloud/cost-optimized (fetched 2026-10-03) |
| Hetzner CX33 €8.49, CX43 €15.99 (June 2026 prices) | from the note | [N] `research_hosting.md:50` |
| Scaleway BASIC2-A2C-4G €16.79, PRO2-XXS (2 vCPU/8 GB) €40.95 | from the note | [N] `research_hosting.md:58` |
| Phase-2 infra total | €25-75/month + €0-35 monitoring | [N] `tech_plan.md:861`; `research_hosting.md:188` |
| ~100 users | €45-150/month | [N] `research_hosting.md:121` |
| Sentry Developer (free): 5k errors, 1 user; Team $26/month (annual), 50k errors | | [P] https://sentry.io/pricing/ |
| UptimeRobot Solo ~€9/month | | [N] `research_hosting.md:151` |
| Resend free: 3,000/month, **100/day**; Pro $20/month for 50k, $0.90 per 1k over | | [P] https://resend.com/pricing |
| Paddle 5% + 50¢; "under 10$ … contact us for bespoke pricing" | | [P] https://www.paddle.com/pricing |
| Lemon Squeezy 5% + 50¢, "small additional fees" outside the US | | [P] https://www.lemonsqueezy.com/pricing |
| Stripe Managed Payments 3.5% + processing (EEA 1.5% + €0.25) + Billing 0.7% | | [N] |
| STACK-API check | 0.14-0.47 s per check, $0 | [M] `log/2026-07.md:3160`; render of the minimal question ~63 ms [N] `tech_plan.md:769` |
| Goemaxima capacity | ~145 trivial / ~7 heavy Parsons renders/s on Michele's 20-CPU machine | [N] `tech_plan.md:770` |
| Transcript volume | `experiments/progress_log.jsonl` is 12.4 MB; `question_preview` events (full XML) are 3.9 MB of it, `thinking` 2.7 MB; ≈ 0.25-0.7 MB a day per question-day | [M] my aggregation |

---

## 2. Cost per active user per month

Usage tiers [E]: **light** = 5 questions a month, **typical** = 20, **heavy** = 80 (one course unit or a textbook
section: the Ghana Section 2 build was 18 questions in one day, per memory).

### Metered (we pay the model)

Per-question cost = measured median × 1.3 overhead:
- Grok: $0.575 × 1.3 = **$0.75**. If reasoning tokens are uncounted (F3): ×1.1-1.4 → $0.82-1.05 [E].
- Sonnet 5: $1.53 × 1.3 = **$2.00** [E].

| Item | Light (5 q) | Typical (20 q) | Heavy (80 q) | Tag |
|---|---|---|---|---|
| Model calls, Grok 4.6 | $3.7 (up to $5.2) | $15 (up to $21) | $60 (up to $84) | M × E |
| Model calls, Sonnet 5 | $10 | $40 | $160 | M (repriced P) × E |
| Model calls, Opus 4.8 (≈2.5x Sonnet: $5/$25 vs $2/$10) | $25 | $100 | $400 | P × E |
| Embeddings (OpenAI 3-small; ~700 tokens/page; one 300-page book ≈ 210K tokens ≈ $0.004) | <$0.01 | ~$0.02 | ~$0.40 (filling the 1 GB quota once) | P × E |
| Embeddings self-hosted (TEI on CPU) | €0 marginal; a fixed 2-4 GB RAM slice (UNVERIFIED) | | | E |
| STACK-API compute (~30 agent checks + ~50 previews per question ≈ 20 CPU-s; a vCPU-month ≈ €2 at CX33 prices) | ≈€0.0001 | ≈€0.0003 | ≈€0.001 | M × N × E |
| Hosting share (fixed ÷ users) | €2.5-11 at 10 users; €0.8-1.9 at 100; €0.4-0.9 at 1,000 | same | same | N × E |
| Storage (transcripts ~0.5 MB/q + uploads ≤1 GB quota, object storage ~€0.01-0.02/GB-month UNVERIFIED) | <€0.01 | ~€0.02 | ~€0.05 | M × E |
| Backups (nightly `pg_dump` 30 daily + 12 monthly = 42 full copies, plus pgBackRest) | <€0.01 | ~€0.02 | ~€0.05, growing every month | E |
| Monitoring (€0-35 fixed ÷ users) | €0-3.5 at 10 users; €0-0.35 at 100 | same | same | P/N × E |
| E-mail | €0 inside Resend's free tier (but see F14) | €0 | €0 | P |
| MoR fee (Paddle/LS 5% + $0.50 per purchase) | $0.75 on a $5 pack (15%) | $1.50 on a $20 pack (7.5%) | $5.50 on a $100 pack (5.5%) | P |
| Tax on gross revenue, if the seller's regime taxes revenue | the accountant's | | | UNVERIFIED |

**Typical metered Grok teacher:** ≈ $15-21 model + ≈ $1-2 everything else, *before* MoR and tax [E].
**Typical metered Sonnet teacher:** ≈ $40 + ≈ $1-2 [E]. Model calls are 90-98% of the cost of every metered user
above "light". Infrastructure matters only for BYOK and at small N.

### BYOK (the teacher pays the model)

Our cost per user is the hosting share + monitoring share + storage + STACK compute:
- 10 users: **≈ €3-15**;
- 100 users: **≈ €1-2.5**;
- 1,000 users: **≈ €0.5-1** [E].

On top come the MoR fee on the subscription and the tax on its revenue.

---

## 3. Findings

### F1. CRITICAL: a "question credit" has no money ceiling, so a single question can cost us many times its price

- **Attack.** A metered teacher buys question credits (decision 40). In one sitting on one question they keep saying
  "no, change the scenario again" or "make it harder", or they reject at review. This can go on indefinitely:
  - `planning_session.py:491,678` are `while True:` loops;
  - each Plan→Build→Review cycle runs up to 3 build rounds (`authoring_loop.py:114`, `MAX_ROUNDS = 3`);
  - the Concierge may take **100 tool rounds in one turn** (`concierge.py:96`);
  - the project's own design says "the loop cap is a diagnostic, not a budget" (`PROJECT_LOG.md:465`).

  Every extra cycle costs about $0.3-0.6 on Grok and $0.8-1.5 on Sonnet [E from M]. The measured per-question range is
  already $0.08 → $5.20 [M]. At any credit price near the floor (§4), 3-4 extra cycles turn a question into a loss.
  "A few redo cycles" is ordinary teacher behaviour, not abuse, so the loss is systematic.
- **Evidence.**
  - `tech_plan.md:823`: `quota_policy(… scope run|day|period …)` has **no question scope**.
  - `tech_plan.md:836-841`: the checks are per-run, per-day, per-period and balance.
  - Decision 40 (`tech_plan.md:1070`): the customer unit is "question credits".
  - No numeric cap value appears anywhere in `tech_plan.md` §9.4 or `checklist.md` ABU-8. Decision 35 says only *how*
    to stop, not *when*.
  - `research_keys_metering.md:246` recommends per-question pricing.
- **Fix.**
  - Add `scope = question` to `quota_policy`, keyed on `question_ref`, which is already on `usage_event`
    (`tech_plan.md:816`).
  - Define a credit as "one question **up to $X of model use**". Start X at ~2x the per-question median for that model
    class [E: Grok $1.20, Sonnet $3.00].
  - When the ceiling is reached, the sitting stops with a plain sentence and an offer: "This question needs more work
    than one credit covers. Use a second credit to keep going?" This is not a running cost display.
  - Write the cap numbers into decision 35's row so they exist before phase 3.

### F2. HIGH: Stop after a passing round gives the question away free if credits are charged at completion

- **Attack.** Every passing build round is committed **and pushed** to the question's branch:
  - `agents/question_bank.py:1913-1917`: `git commit` then `git push -u origin <branch>`;
  - `tech_plan.md:213` relies on exactly this for "Continue this question".

  The plan absorbs Stop and crash tokens (decision 42, `tech_plan.md:1072`). It never says *when* a question credit is
  consumed. If the credit is consumed at APPROVE or merge, which is the natural reading of "per question authored", a
  teacher can:
  1. watch the visible thinking until the draft passes;
  2. press **Stop** (always available, a standing rule);
  3. take the XML from their own branch.

  Every run then costs us its full model bill ($0.6-2 [M]) and earns nothing. The same holds for "Continue this
  question" after a self-provoked interruption.
- **Evidence.**
  - Decision 42 (absorb Stop/crash tokens in year one).
  - `research_usage_billing.md:365-366` (Q5).
  - No charging point is defined in `tech_plan.md` §9.4/§9.5 or decisions 40-42.
- **Fix.**
  - State that a question credit is **consumed at the first billed model request on a new question** (reserved), not at
    approval.
  - Absorb only the **partial** stopped request (the L2 row), never the earlier completed ones.
  - Optionally refund the credit automatically if no draft ever passed: a pushed passing draft = the credit is spent.

### F3. HIGH: Grok's reasoning tokens are very probably missing from every logged Grok cost, so the cheap option's floor is built on an undercount

- **Attack (on the plan's arithmetic, not by a user).**
  - Michele prices the metered tier from "$0.36-0.62 per question on Grok".
  - xAI bills reasoning tokens "as part of your total consumption" [P].
  - `_map_usage` reads only `completion_tokens` (`agents/openai_backend.py:185-198`).
  - The repo's own probe shows `completion_tokens` leaving reasoning out:
    - in `experiments/grok_cache_probe_20260903_114123.json`, every row has `had_reasoning_content: true`, yet
      `completion_tokens` is 5-8 for replies of 27-37 characters;
    - arm D recorded 80 characters of reasoning (≈20 tokens) on a call reporting `completion_tokens: 8` [M].
  - Third-party docs (LiteLLM, via search) also describe `completion_tokens_details.reasoning_tokens` as reported
    separately (UNVERIFIED on an xAI page).
  - `log/2026-09.md:584` says the opposite ("journaled inside output tokens, which is what's billed") without a check.
  - The tech plan lists it as L8 UNVERIFIED (`tech_plan.md:800`).

  If the agents reason ~1-3K tokens per call at their configured efforts, the missing amount is 17 calls × 1-3K × $6/M
  ≈ **$0.10-0.30 per question, +17-50%** [E].

  A metered price set at a thin markup on $0.58 would then lose money on every Grok question. The 09-03 Grok-vs-Sonnet
  comparison ($0.62 vs $2.26, `log/2026-09.md:557`) would also be biased toward Grok.
- **Fix (no billed call needed).**
  - Compare the xAI console's spend for 2026-10-01/02 with the journal's Grok sum for the same days: it is free, and
    Michele can read it.
  - If they differ, read `completion_tokens_details.reasoning_tokens` and xAI's `cost_in_usd_ticks` in `_map_usage`
    (L8 + L10), with a test in the same change.
  - Correct the 2026-09 log line.
  - Until settled, set metered Grok prices with a +50% reasoning allowance.

### F4. HIGH: the plan never computes a price floor, and two pass-through costs make a naive markup unsustainable

- **Attack.** A metered credit priced at "model cost + 30%" looks safe, but it is not:
  1. The MoR takes **5% + 50¢** per purchase [P Paddle, LS]. A $5 top-up loses 15%; Paddle itself asks sellers under
     $10 to negotiate.
  2. If the seller's tax regime taxes **gross revenue**, it taxes the model cost passed through too (the rate
     is the accountant's).
  3. Crashes, retries and redos add ~1.3x (§1.2) [M/E].

  So net revenue is ≈ R × (1 − 0.075 − 0.25) = 0.675R on a $20 pack. Floor per question:

  | | Grok 4.6 | Sonnet 5 | Opus 4.8 |
  |---|---|---|---|
  | Model ×1.3 (+reasoning allowance on Grok) | $0.75-1.05 | $2.00 | ~$5.00 |
  | + infra share (€1 ÷ 20 q) + 10% for trial/support/refunds | ≈ ×1.1 + $0.05 | | |
  | **Floor R** | **≈ $1.30-1.80** | **≈ $3.30** | **≈ $8.20** |

  At 20 questions a month that is $26-36 (Grok) or ~$66 (Sonnet) per teacher per month **with zero profit** [E]. For
  "sold worldwide to teachers" (the Ghana pilot is in the memory) that is a hard sell. BYOK, by contrast, costs the
  teacher only the provider bill (~$12-30) plus our subscription.
- **Evidence.**
  - `tech_plan.md` §5.4 and §9.5 discuss holds and MoRs but contain no unit economics.
  - `checklist.md` TAX-4 states the revenue-tax issue qualitatively only.
  - Decision 45 recommends Stripe Managed Payments, whose metered support is UNVERIFIED (`tech_plan.md:1179`).
- **Fix.**
  - Add a "unit economics" table to §9.5 (this one, re-checked by the accountant) and a CI check that each
    `price_book_version` stays above `provider_cost × 1.3 / 0.675` per model class.
  - Sell packs of **≥ $20** only, no $1-5 top-ups.
  - Price credits **per model class** (decision 43 already keeps Opus and Fable separate in spirit; make it explicit),
    or restrict metered mode to Grok/Sonnet-class models.
  - Prefer BYOK as the default commercial offer and metered as a premium.

### F5. HIGH: uploads can multiply a question's cost 3-6x, with no cap on pages per call or tokens per sitting

- **Attack.** A teacher uploads a 400-page textbook (inside the 500-page limit, decision 28) and says "base it on
  chapter 3, read it all". The agent calls `read_my_file_pages(file, pages)` (`tech_plan.md:664`), which has **no page
  or token limit**; only `search_my_files` has `limit≤10`. 300 dense maths pages ≈ 200-300K tokens [E: ~700-1,000
  tokens/page]. The result then stays in that agent's conversation for every later call. What it costs:
  - **Grok:** above 200K input, **every** rate doubles for that request: input $4, cached $1, output $12 [P].
    10 later calls × 300K × $1/M ≈ $3 extra, plus the first uncached read at $1.20, ≈ **$4+ per question vs $0.58**
    (7x) [E].
  - **Sonnet:** one 300K cache write ($0.75) + ~10 reads × 300K × $0.20/M ($0.60) ≈ +$1.35 [E].
  - **Precedent:** the July reference-cache bug did exactly this, **$5.20 for 7 calls with 465K-token input** (run
    20260724_105725, `log/2026-07.md:667`) [M].
  - The hold maths in §9.4 assumes 260K input (`tech_plan.md:841`). Sonnet 5 now takes 1M at standard price [P], so the
    true worst-case hold is 1M × $2 + 64K × $10 = **$2.64 per request**, and on Grok ≥200K about 1M × $4 + 32K × $12
    ≈ $4.38 [E].
  - **Vision re-read** (decision 27, "billed to the user's key") has no meaning for a metered user who has no key. If
    it falls to us: 500 pages × ~1.6K image tokens × $2/M + ~800 output tokens/page × $10/M ≈ **$5.60 per book**
    [E, image-token rate UNVERIFIED].
- **Fix.**
  - `read_my_file_pages` returns at most N pages or ~20K tokens per call, and a sitting may hold at most ~60K tokens of
    file text in context. Above that the agent must search, not read.
  - A pre-request guard keeps Grok requests under 200K input, or prices them on the doubled tier in the hold.
  - Recompute the worst-case hold from the model registry's real context limit.
  - Decision 27: vision re-read is BYOK-only, or a priced add-on in metered mode.

### F6. HIGH: the free tier has no money amount and contradicts the anti-abuse rule; each fake account costs real dollars

- **Attack.** Decision 36 offers a "free tier: small, cheap models only, 1 concurrent sitting, account-age signal"
  (`tech_plan.md:1061`), while ABU-5 says "no free metered credit" (`checklist.md:887-888`). Neither gives a money cap.
  - "Cheap models only" (Haiku) is below the project's settled **Sonnet-class floor** (memory: docs+retrieval v1
    direction), so the trial would show a weaker product.
  - Grok at $0.75/question [E] is the cheapest model at the floor: a 3-question trial costs **≈ $2.25-3.15**; on Sonnet,
    ≈ $6 [E].
  - Login is GitHub-only, and GitHub accounts are free. Account-age checks are UNVERIFIED (`checklist.md:1124`).
  - A script farming 100 accounts costs us **$225-600** in model calls. One heavy upload question (F5) can cost $4+ on
    its own.
- **Fix.**
  - Pick one rule and write it down.
  - REC: a **BYOK-only trial** (our cost ≈ hosting share, €0.3-1 per trial user [E]) plus a guided "get a key" step.
    Or, if a metered trial is wanted, a **money cap** (e.g. $2 total, Grok only, uploads off) enforced by the same F1
    question-scope cap, a global daily free-tier budget in the circuit breaker, and per-IP signup limits from day one,
    not "only if abuse appears".

### F7. MEDIUM: the price table is wrong today, and the plan treats it as open

- **Attack.** The plan sizes holds, caps and the free tier from `agents/pricing.py`, but:
  - Sonnet 5 is listed at $3/$15 (`pricing.py:11-13,51`), while today's page says $2/$10 is standard and the rise "will
    not occur" [P]. Every Sonnet cost since 2026-09-01 is 50% high, including the brief's "~$2 median".
  - Sonnet 5.5 ($2/$10) and Opus 5.5 ($4/$20, cache read 0.05x) are on the page but not in the table.
  - The single `CACHE_READ_MULTIPLIER = 0.1` (`pricing.py:104`) cannot express Opus 5.5's 0.05x.
  - `inference_geo: "us"` adds 1.1x [P]. If an EU/US data-residency option is ever offered, it must be priced.
  - Claude 4.7+ uses a tokenizer producing "approximately 30% more tokens for the same text" [P]. A model switch moves
    per-question cost even at equal list prices.
- **Evidence.** `tech_plan.md:529-537` (§5.5) and decision 6 leave this UNVERIFIED. I fetched the page today and it is
  verified.
- **Fix.**
  - Close decision 6: fix `pricing.py` (Sonnet 5 to $2/$10; per-model cache-read rate) with its test, in one change.
  - Re-baseline the README's "about $0.50 per question" and the plan's hold figures.
  - Make the monthly price re-check (`tech_plan.md:831`) a dated CI warning, not a reminder.

### F8. MEDIUM: retries and night-time deploys bill us for platform failures, with no cap

- **Attack 1, retries.**
  - `DEFAULT_MAX_RETRY_ATTEMPTS = 6` (`agents/backend.py:314`) with `max_tokens: 64000` (`backend.py:833`). A stream
    that drops late, repeatedly, during a provider incident costs up to 6 × (input + up to 64K × $10/M ≈ $0.64) ≈ **$4
    for one logical Sonnet call** [E].
  - L3 only *records* these attempts (`tech_plan.md:795`). Decision 42 absorbs failed calls, so in metered mode they are
    pure loss, and nothing caps the total per logical call.
- **Attack 2, deploys.**
  - Runners restart "at night CET" (`tech_plan.md:213,876`). That is the US afternoon and the Asian morning for a
    "sold worldwide" product. Each interrupted sitting loses its in-memory conversation, and "Continue this question"
    rebuilds context, i.e. re-pays the prefix: cache writes again, since the cache has expired.
  - Who pays for a resume our deploy caused is undefined.
- **Fix.**
  - A per-logical-call retry budget (e.g. stop after 2 attempts that each returned ≥ 50% of `max_tokens`).
  - A provider-incident circuit breaker that pauses new sittings instead of retrying.
  - State that resumes caused by us are free to the user and capped by the F1 question cap.
  - Deploy runners by draining (UP-4), at the measured lowest-traffic hour, not a fixed CET time.

### F9. MEDIUM: BYOK has no money limit at all, so bill shock lands on us as support, refunds and chargebacks

- **Attack.** `ByokAccess.before_request` "enforces only abuse limits … never money" (`tech_plan.md:466-467`). Combined
  with the standing rule "no running cost during a run", a BYOK teacher who:
  - selects Opus or Fable,
  - uploads a book (F5),
  - and redoes a question 10 times,

  can spend $20-50 of their own credit in one evening and learn it only from their provider's e-mail. They then ask
  **us** for a refund of the subscription, or charge it back (the MoR handles the dispute, but the sale is lost and
  repeated disputes put the MoR account at risk; MoR chargeback terms UNVERIFIED). Anthropic, xAI and OpenRouter also
  stop a run with a credit error mid-sitting. OpenRouter is the only provider whose key shows remaining credit
  (`tech_plan.md:487`).
- **Fix.**
  - A user-set per-sitting **budget** in Settings (default e.g. $5), enforced by the same `check_budget()` hook using
    the BYOK list-price estimate the ledger already computes (`tech_plan.md:779-780`).
  - When it is hit: "This sitting reached the limit you set." That message is not a running cost display (ABU-8
    reading, `checklist.md:1396`).
  - Decision 34 "cost after a run" should be a yes for BYOK too.

### F10. MEDIUM: the Moodle sync worker is a serial, unthrottled, heavy resource

- **Attack.**
  - The sync worker runs **one sync at a time per container** with a **15-minute** overall timeout
    (`tech_sync_addendum.md:154-158`).
  - Every "from Moodle" preview **is a full export run** into a real clone (`tech_sync_addendum.md:317-322`), and each
    sync uses "a real clone, not a worktree" on **tmpfs**, i.e. in RAM (`tech_sync_addendum.md:144-150`).
  - Syncs are recorded as a `usage_event` that "can be rate-limited … later" (`tech_sync_addendum.md:588`): no limit
    now.

  A teacher with a 1,000-question course who clicks "Check Moodle for changes" five times in an afternoon:
  - holds the only worker for up to 75 minutes;
  - puts five bank clones in RAM, if any linger past `finally`;
  - queues every other teacher's sync behind it.

  "In most cases a bank is synced" means this happens daily at worldwide scale. The fix is more worker containers,
  i.e. RAM and money, the cost the plan does not size.
- **Fix.**
  - Per-user and per-bank sync rate limits from day one (e.g. 1 export-preview per bank per 10 minutes; cache the last
    export's tree for that period).
  - A tmpfs size cap with fallback to disk for clones over N MB.
  - Size workers from a load test.
  - Show the queue position in plain words.

### F11. MEDIUM: at small scale, hosting per user exceeds a light user's model cost, and the RAM budget does not fit the VM the plan names

- **Attack.**
  - Phase 2 names a 4 vCPU/8 GB VM (Hetzner CX33; the page today shows all CX plans **"currently unavailable"** [P],
    so Scaleway PRO2-XXS €40.95 is the realistic fallback [N]).
  - On it the plan puts:
    - **ClamAV "~3-4 GB RAM, the biggest item"** (`tech_plan.md:637-638`);
    - goemaxima with up to 32 Maxima processes (`tech_plan.md:764-766`);
    - Postgres;
    - runner processes (10-20 MB per sitting, 20-40 sittings per runner, ESTIMATE `tech_plan.md:1144`);
    - a sync worker with tmpfs clones;
    - in phase 3, a CPU embedding server (TEI) if self-hosted.

    That is very likely more than 8 GB [E], so production needs a 16-32 GB VM. At Hetzner's CX43 €15.99 that would be
    cheap. At Scaleway, PRO2 at 16 GB costs roughly twice PRO2-XXS (price UNVERIFIED; I did not fetch it).
  - At 10 invited users that is **€5-15 per user per month**, more than a light Grok user's model cost ($3.7). BYOK at a
    low flat price loses money until ~50-100 users [E].
- **Fix.**
  - Write a RAM budget per container into §10.1 (measured during the phase-2 load test).
  - Put ClamAV on demand, or on the ingestion worker only (phase 3, not phase 2).
  - Set the BYOK subscription floor from the 10-user cost, not the 100-user cost, or offer annual billing so the MoR's
    50¢ is paid once a year.

### F12. LOW: STACK-API compute is cheap in money but its capacity is sized per process, not per user

- **Attack.** Per-user limits allow **3 calls in flight** with up to 30 s read timeouts. The global cap is ~24 per
  32-process container, and **~8 for all runners' `/test`** (`tech_plan.md:736-738`).
  - Eight users previewing a heavy question can occupy every preview slot. Previews are 503 for everyone else.
  - Twenty concurrent sittings share 8 `/test` slots, so build rounds wait, sittings last longer, and idle runner
    memory grows.

  In money this is ~€0.001 per user per month (§2), but the only fix is more goemaxima containers. The plan has
  "load test decides" and no per-user CPU-second budget.
- **Fix.** Count Maxima CPU-seconds per user per day as a `stack_check` usage dimension (already a `usage_event`
  kind), with a soft daily cap (e.g. 600 CPU-s). Size `/test` slots per runner from the load test, not a fixed 8.

### F13. LOW: transcript and backup storage grow faster than the plan suggests

- **Attack.** The durable transcript holds a `question_preview` event with the **full XML** every round. That is 31%
  of today's progress-log bytes, and thinking text is another 22% [M]. At ~0.5 MB per question [M/E], a heavy user
  adds ~40 MB a month. Nightly `pg_dump` keeps 30 daily + 12 monthly **full** copies (`tech_plan.md:895-896`), so each
  MB of transcript is stored ~42 times, plus pgBackRest fulls. Still cents per user, but it grows every month for the
  12-month retention (decision 33), and restore drills slow down with it.
- **Fix.** Store a preview event as a hash plus the XML only when it changed from the previous round. Keep thinking
  text out of durable events (the plan already sends live thinking without `id`; confirm it is never persisted).
  Prune `run_events` older than the retention period inside the dump.

### F14. LOW: the e-mail free tier's 100/day cap will be hit during an incident

- **Attack.** "All alerts to Michele's e-mail" (`tech_plan.md:885`), plus user notifications (sync finished, key
  failed, top-up). Resend's free tier allows **100 e-mails a day** [P]. A provider outage firing per-sitting alerts
  exhausts it, and the next alerts, including password-less notices to users, are dropped silently.
- **Fix.** Alerts are rate-limited and deduplicated (one per incident). Budget the $20/month Pro plan [P] from phase 3,
  or separate alert e-mail from user e-mail.

---

## 4. Price floors (summary, all [E] built on the [M]/[P] inputs above)

| Offer | Our cost per typical user (20 q/month) | Floor price (zero profit) | What breaks it |
|---|---|---|---|
| Metered, Grok 4.6 | $15-21 model + ~$1-2 other | **≈ $1.30-1.80 per question**, $26-36 a month | Reasoning undercount (F3), uploads >200K (F5), redo loops (F1) |
| Metered, Sonnet 5 | ~$40 + ~$1-2 | **≈ $3.30 per question**, ~$66 a month | Same, minus the 200K doubling |
| Metered, Opus 4.8 | ~$100 | **≈ $8 per question** | Must not share a price with Sonnet |
| BYOK subscription | €1-2.5 (100 users) / €3-15 (10 users) | **≈ €4-5/month at 100 users; €8-17 at 10 users**, monthly through a MoR | Fixed hosting at small N (F11); MoR 50¢ per charge |
| Free trial, BYOK | €0.3-1 per trial user | — | Teachers without a key won't start |
| Free trial, metered (3 questions) | $2.25-3.15 Grok, ~$6 Sonnet | — | Fake GitHub accounts (F6) |

**Sustainability rule of thumb:** metered is sustainable only if the credit price is ≥ provider cost × 1.3 ÷ 0.675,
about **2x the raw measured cost**, per model class, **and** a per-question money cap (F1) bounds the tail. Below that,
offer BYOK only.

---

## 5. Things I could not verify

- Whether xAI's `completion_tokens` excludes reasoning. The repo probe says yes; there is no xAI page saying either way.
- The seller's tax rate on revenue (accountant).
- Hetzner CX prices today: the page shows the plans unavailable and no prices.
- Scaleway 16 GB instance price, object storage price per GB.
- MoR chargeback and fraud liability on consumed prepaid credits (Paddle bundles "chargebacks" in 5% + 50¢; Lemon
  Squeezy and Stripe MP not checked).
- Image-token cost per PDF page for a vision re-read.
- Grok reasoning volume per call at the pipeline's configured efforts (needs one stored response, or the free console
  comparison in F3).

## 6. Sources (all fetched 2026-10-03)

- Anthropic pricing: https://platform.claude.com/docs/en/about-claude/pricing
- xAI models and pricing: https://docs.x.ai/docs/models ; reasoning: https://docs.x.ai/docs/guides/reasoning ;
  rate limits page: https://docs.x.ai/docs/key-information/consumption-and-rate-limits
- Third-party on xAI reasoning tokens (UNVERIFIED): https://docs.litellm.ai/docs/providers/xai
- OpenAI pricing: https://developers.openai.com/api/docs/pricing
- OpenRouter pricing: https://openrouter.ai/pricing
- Paddle: https://www.paddle.com/pricing ; Lemon Squeezy: https://www.lemonsqueezy.com/pricing
- Resend: https://resend.com/pricing ; Sentry: https://sentry.io/pricing/
- Hetzner cost-optimized: https://www.hetzner.com/cloud/cost-optimized
- Repo:
  - `agents/pricing.py:11-13,51,104`
  - `agents/openai_backend.py:185-198`
  - `agents/backend.py:314,833`
  - `agents/authoring_loop.py:114`
  - `agents/concierge.py:96`
  - `agents/planning_session.py:491,678`
  - `agents/question_bank.py:1913-1917`
  - `experiments/pipeline_usage_log.csv`, `experiments/grok_cache_probe_20260903_114123.json`,
    `experiments/progress_log.jsonl`
  - `PROJECT_LOG.md:305,315,352,465`
  - `log/2026-07.md:667,3160`
  - `log/2026-09.md:557,584`
