# Usage tracking ready for billing (no payment system built)

Research for the hosted web app. Written 2026-10-03 against the repo at master `460e403`.
I read code and official docs only. I modified no repo file, ran no pipeline, and made no paid model call.
The only thing I ran was a read-only Python summary of `experiments/pipeline_usage_journal.csv`.

Labels: **Fact (code)** = read in the code, with file:line. **Fact (doc)** = from the cited official page.
**ESTIMATE** = reasoned, not measured. **UNVERIFIED** = not checked, or the official source did not say.
All web pages were accessed on **2026-10-03**. None of the Stripe, Metronome, Paddle or Lemon Squeezy pages I read
showed a "last updated" date, unless noted otherwise.

---

## 0. Key findings first

1. **The billing landscape moved in 2025-2026, and two assumptions in the brief are now out of date.**
   - Stripe removed the legacy Usage Records API in API version `2025-03-31.basil`. Billing **Meters** replace it
     (Fact (doc), [Stripe changelog][s-basil]).
   - Stripe's docs now call Meters **"basic usage-based billing"**. For *new* integrations they point to
     **Metronome** ("a Stripe product"; "Stripe's primary usage-based billing platform for all new integrations",
     [compare page][s-compare], [usage-based][s-ubb]). Stripe's "Bill for LLM tokens" page is now Metronome-based
     and in **public preview** ([token billing][s-token]).
2. **No biller enforces a hard limit for us mid-cycle, so the ledger must.** With basic Meters, "Credits are only
   reconciled at invoice time. Customers can exceed their balance during the cycle" ([compare][s-compare]).
   Paddle has **no native metering**: "Native usage based billing is coming soon" ([Paddle AI page][p-ai]).
   Lemon Squeezy only accepts usage records that are charged at renewal ([LS usage][ls-ubb]).
   Quotas and hard limits must therefore live in our own database and be checked **before each provider request**.
3. **Of the three merchants of record (MoR), only Lemon Squeezy has a native usage API.** Lemon Squeezy's own
   January 2026 post says the team is building toward **Stripe Managed Payments** ([LS 2026 update][ls-2026]).
   Paddle bills usage as one-time charges added to the next renewal ([Paddle one-time charges][p-charge]).
   Whether Stripe Managed Payments supports metered prices is **UNVERIFIED**: its docs don't say. They do say it
   doesn't support attaching invoice items or one-off invoices ([Managed Payments][s-mp]), and Metronome pushes
   usage to Stripe exactly that way ([how Metronome works][s-metro]). INFERENCE: Metronome + Managed Payments
   probably don't combine.
4. **The pricing model that works with every biller, and makes hard limits natural, is prepaid credits.** The
   customer buys credit packs as ordinary one-time products and our ledger burns them down per call. Every MoR
   sells one-time products. Paddle recommends exactly this for AI apps ("Sell prepaid credits as one-time products
   and track the balance in your application", [Paddle AI page][p-ai]). Postpaid metered overage can come later
   as an export from the same ledger.
5. **Today's cost record has six holes that matter for billing.** All six are in code that every call passes
   through (section 2):
   - **(a)** One row per `generate()`, not per provider request. Tool rounds and the re-ask are summed
     (`backend.py:395-397`).
   - **(b)** A call ended by **Stop** is never recorded. `RunStopped` is a `BaseException` (`run_control.py:42`)
     and the router catches only `EmptyFinalReplyError` and `ResponseCutOffError` (`backend_router.py:147`).
     Earlier tool rounds of that same call, already billed, are lost too.
   - **(c)** If a stream drops mid-way and is retried, the first attempt's tokens are never added. Usage is added
     only after `get_final_message()` (`backend.py:905-914`) or the final chunk (`openai_backend.py:542-545`).
   - **(d)** Costs are floats, written rounded to 6 decimals (`pipeline_usage_log.py:87`).
   - **(e)** The price table has **no version** (`pricing.py:50-69`). Prices are edited in place; the Sonnet 5
     intro-to-standard switch on 2026-09-03 is noted only in a docstring (`pricing.py:11-14`).
   - **(f)** No user, workspace, run or request id, and the writer "never raises" (`pipeline_usage_log.py:111-130`).
6. **One model-agnosticism flag.** Metronome/Stripe token-billing price sync covers "OpenAI, Anthropic, and Google
   models" ([token billing][s-token]). It doesn't cover xAI, DeepSeek, OpenRouter or self-hosted models, which this
   project offers (`pricing.py:50-69`). Letting the biller price tokens would make non-covered models second-class.
   **Recommendation: we rate usage ourselves, from our own versioned price table, and send the biller only
   money- or credit-denominated amounts.**

---

## 1. What exists today (code ground truth)

| What | Where | What it records | Billing-relevant gap |
|---|---|---|---|
| Per-call usage on the response | `AgentResponse`, `agents/backend.py:389-469` | `model`, `input_tokens`, `output_tokens`, `cache_creation_input_tokens`, `cache_creation_5m_input_tokens`, `cache_read_input_tokens`, `cache_ttl`, `duration_seconds`, `tool_calls`, `hit_tool_round_limit`, `agent_label` | Totals summed across every round-trip inside one `generate()` (`backend.py:395-397`). No provider request id. |
| Anthropic usage accumulation | `agents/backend.py:905-914` | Adds `response.usage.*` after `stream.get_final_message()` | Nothing is added if the stream is stopped or drops. `message_start` already carries the input usage ([Anthropic streaming][a-stream]: `message_start` has `usage.input_tokens`, and "The token counts shown in the `usage` field of the `message_delta` event are *cumulative*") but it isn't read. |
| OpenAI-compatible usage | `agents/openai_backend.py:170-198` (`_map_usage`), `:457-460` (`include_usage`), `:542-545` | Prompt minus cached → input; cached → cache read; `completion_tokens` → output | Usage arrives only on the final chunk, so a stopped stream has **no** usage at all. `reasoning_tokens` is not read (see 1.1). |
| Pricing | `agents/pricing.py:50-119` (tables), `:122-170` (`estimate_cost_usd`), `:173-185` (`response_cost_usd`) | USD per 1M tokens; Anthropic-style cache multipliers (1.25×/2×/0.1×) vs flat cache-hit rates | No version or effective dates. Float. xAI's 200K long-context tier is deliberately not modelled (`pricing.py:16-19`). |
| Durable journal | `agents/pipeline_usage_log.py:60-130` (`journal_call`), `:133-171` (`journal_failed_call`) | One CSV row per call: timestamp, agent, model, 4 token counts, cost, duration | Shared file, no user/run, header race, swallows every error (ground_single_user C1, A8). |
| End-of-sitting log | `pipeline_usage_log.py:203-245` (`log_pipeline_run`) | Per response, with `run_id` (timestamp) and `relative_path` | Written only at the end; `run_id` collides to the second (ground C3). |
| Reconciliation | `pipeline_usage_log.py:174-200` (`journal_totals_since`) | Sums all journal rows since a time | Counts other users' rows (ground C2). |
| The one choke point | `agents/backend_router.py:131-174` (`RoutingBackend.generate`) | Times the call, journals success and the two "billed failure" errors, emits a `cost` event | `except` covers only `EmptyFinalReplyError`, `ResponseCutOffError` (`:147`). Stop, other provider errors and tool-executor errors after billed rounds go unrecorded. |
| Live cost event | `backend_router.py:177-186` (`_report_cost` → `COST` on the stream) | `agent, model, cost_usd, seconds` | Exists; the UI hides it (Michele, cleanup review D2; `ui/run_status.py:15-18` per ground_parity). Keep hiding it. |
| STACK checks | `stack_api_client.check_question` called at `authoring_loop.py:473`, `retrieved_authoring.py:265`; logged by `api_check_log.py:24-33` | CSV: timestamp, **topic (whole plan text)**, round, passed, messages | Not a usage record. Privacy problem (ground C5). No user. |
| Embeddings | none (grep finds no embedding call in `agents/`) | — | D9 will add them. Design the row shape now. |
| Storage | none | — | Clones/worktrees measured at 0.5-12 MB per bank (ground B7). Uploads (D9) are the real future storage. |
| Per-session key | `agents/session.py:108-112` (`api_key`, Anthropic only) | — | No `user_id`, `workspace_id`, `funding` (BYOK vs metered) on `Session`. |

### 1.1 Provider usage facts that change what we must store

- **Anthropic.** Input usage is in `message_start`. `message_delta` usage is **cumulative**
  ([streaming][a-stream]). That lets us record a stopped call's input exactly and its output up to the last delta
  we saw. Every response carries a `request-id` header ([workspaces page][a-ws], "Identify the workspace behind an
  API response"), usable as the provider-side idempotency and reconciliation key.
- **Anthropic reconciliation source.** The Usage & Cost Admin API gives usage in 1m/1h/1d buckets, filterable by
  API key, workspace and model. Costs come in USD "as decimal strings in lowest units (cents)", with daily buckets
  only. Data "typically appears within 5 minutes" ([usage-cost API][a-usage]). It needs an Admin key, so it works
  only for **our** org (metered mode), never for a BYOK user's key.
- **Anthropic workspaces** can each get a monthly spend cap and alerts in the Console. Max 100 workspaces per org
  by default ([workspaces][a-ws]). So: a **backstop** for the whole metered product, not a per-customer limit. The
  programmatic Spend Limits API is "available to Claude Enterprise organizations only" ([spend limits][a-spend]).
- **Anthropic token counting** is free, rate-limited separately, and an **estimate** ([token counting][a-count]).
  It can size a pre-call hold, but it's Anthropic-only, so it can't be the only estimator (model-agnostic).
- **xAI (OpenAI-compatible).** Cached tokens are in `prompt_tokens_details.cached_tokens`. Reasoning tokens are in
  `completion_tokens_details.reasoning_tokens` and billed at the "Full completion token price". Long-context
  pricing applies when total prompt tokens exceed the model's threshold ([xAI caching & pricing][x-cache]).
  **UNVERIFIED and important:** whether xAI's `completion_tokens` already **includes** `reasoning_tokens`. The doc's
  example has `reasoning_tokens: 0`, so it can't tell. If they are separate, `_map_usage`
  (`openai_backend.py:186, 196`) under-counts Grok output. Check against one real stored Grok response
  (`total_tokens` vs `prompt + completion`) before metering Grok.
- **Measured locally (read-only):** the journal holds 539 calls from 2026-08-01 to 2026-10-02: Sonnet 5 337,
  Grok 4.6 127, Haiku 4.5 75; total $33.30. Six Sonnet 5 rows exceed 200K context tokens (max 259,868). Those are
  **sums over a call's rounds**, so whether any single request crossed a per-request price tier can't be told from
  this file. That is one more reason for per-request rows.

---

## 2. What the ledger must fix in the existing path (before any biller)

Each item names the hook point in today's code.

| # | Problem | Fix | Hook |
|---|---|---|---|
| L1 | One row per `generate()` hides per-request tiers and ids | Write **one usage event per provider HTTP request**: each tool round, each re-ask, each retried attempt. Keep `AgentResponse` totals for the agents. | Right where usage is added: `backend.py:905-914`, `openai_backend.py:542-545` |
| L2 | Stop loses the call (and earlier rounds) | Record in a `finally` around each attempt. Anthropic: input from `message_start`, output = last cumulative `message_delta` (mark `completeness='partial'`). OpenAI-compatible: no usage on a stopped stream, so record an **estimated** row (`completeness='estimated'`: prompt size from our own count, output from streamed characters) and reconcile later | `backend.py:865-903` (attempt), `openai_backend.py:484-545` |
| L3 | A mid-stream drop then retry loses the first attempt | Same `finally`, per attempt | `retry_with_backoff`'s attempt (`backend.py:335-385`) |
| L4 | Float cost, 6-decimal rounding | Tokens are the source of truth. Rate with `Decimal`, store as integer **nano-USD** (1e-9) or `NUMERIC(20,9)`. Round only on invoices. | `pricing.py:122-237` |
| L5 | Unversioned price table | `price_version` rows with `effective_from`, plus a per-model rate snapshot; each event stores the version id it was rated with. Never re-rate silently; corrections are adjustment events. | `pricing.py:50-119` becomes seed data |
| L6 | No attribution | Add `user_id`, `workspace_id`, `billing_account_id`, `run_id` (UUID), `funding` (`byok`/`platform`) to `Session` (`session.py:105-123`) and stamp them on every event | `new_user_session` (`app_service.py:84-92`, per ground_parity) |
| L7 | "Never raises" | Hosted metered mode: a usage write that fails **stops the run before the next request** (fail closed). Terminal/dev keeps never-raises. Make the write durable first (local append), then insert (section 4.3). | `pipeline_usage_log.py:111-130` |
| L8 | Grok reasoning tokens possibly uncounted | Store `reasoning_tokens` separately; rate at output price; decide inclusion after the UNVERIFIED check above | `openai_backend.py:170-198` |
| L9 | Long-context tiers unmodelled | Per-request rows make a per-request tier rule possible: the price version holds `tier_threshold_tokens` and the tier multipliers | `pricing.py:16-19` |

None of this changes what the user sees. Michele's rule "no running cost display during a run" stands.
The `COST` event (`backend_router.py:186`) can stay internal.

---

## 3. Options compared

### 3.1 Where the "rating" (tokens → money) happens

| Option | How | Pros | Cons |
|---|---|---|---|
| **A. We rate (recommended)** | Our versioned price table turns tokens into cost (provider cost) and into credits (customer price). We send the biller only amounts. | Model-agnostic: works for Grok, DeepSeek, OpenRouter, self-hosted. Biller-agnostic: one number per period or per pack. Hard limits use the same numbers. | We maintain prices (we already do, `pricing.py`). |
| B. Biller rates tokens (Stripe Meters, one per model × token type) | Send raw token counts per model/type | Prices editable in the biller's dashboard | Meter config is frozen after creation except the display name ([configure][s-meter]). Dimension limits: "100 unique combinations" per customer per meter ([recording usage][s-record]). Dimensional pricing needs Metronome ([compare][s-compare]). Meters multiply with the model list. |
| C. Metronome token billing | Send `token-billing` events (model, provider, input, cached input, output, cache write) | Automatic price sync and markup ([Metronome token billing][m-token]) | Price sync is **OpenAI, Anthropic, Google only** ([token billing][s-token]), which weakens model-agnosticism. Separate Metronome account. INFERENCE: probably unusable with Stripe Managed Payments (finding 3). Public preview. |

### 3.2 Which biller (payments not built now; what the ledger must hold for each)

| | **Stripe Billing (Meters), we are merchant** | **Stripe Managed Payments (MoR)** | **Paddle (MoR)** | **Lemon Squeezy (MoR)** |
|---|---|---|---|---|
| Tax for worldwide teachers | We register and file (Stripe Tax helps compute) | Stripe is MoR; indirect tax in 80+ countries ([MP][s-mp]) | Paddle is MoR | LS is MoR |
| Usage billing | Native Meters: `POST /v1/billing/meter_events` with `event_name`, `payload.stripe_customer_id`, `payload.value` (decimals OK), optional `identifier` and `timestamp` ([meter event API][s-me]) | **UNVERIFIED.** Docs list Checkout/Payment Links subscriptions; no invoice items or one-off invoices on a Customer; subscriptions only via Checkout or Payment Links ([MP][s-mp]) | Not native ("coming soon"). Bill usage as a one-time charge on the subscription with `effective_from: next_billing_period` ([one-time charges][p-charge], [AI page][p-ai]) | Native: usage records `increment`/`set` against a usage-based subscription item; Sum / Most-recent / Max aggregation; charged at renewal ([LS usage][ls-ubb], [create usage record][ls-ur]) |
| Prepaid credits | Credit grants, burned at invoice time; can be exceeded mid-cycle ([credits][s-credits]) | One-time products (supported) | One-time products, balance tracked in our app (Paddle's own advice) | One-time products |
| Dedup / idempotency | `identifier`: uniqueness "within a rolling period of at least 24 hours" ([meter event API][s-me]). Request `Idempotency-Key`, keys prunable after 24 h ([idempotency][s-idem]) | as Stripe | Not documented for charges: **UNVERIFIED**. Our outbox must guarantee once-only. | Not documented for usage records ([create usage record][ls-ur]): **UNVERIFIED**. Our outbox must guarantee once-only. |
| Time window | Event timestamp "within the past 35 calendar days" and ≤ 5 min in the future ([recording][s-record]) | — | Can't change a subscription within 30 min of the next billing, or when `past_due` ([one-time charges][p-charge]) | Charged retrospectively at renewal ([LS usage][ls-ubb]) |
| Corrections | Cancel by `identifier` within 24 h; otherwise negative values; finalized invoices aren't updated ([configure][s-meter]) | — | Credit or refund in Paddle (**UNVERIFIED** detail) | `set` to overwrite a period total |
| Rate limits | 1000 meter calls/s; **one concurrent call per customer per meter**; v2 streams up to 10,000/s ([recording][s-record]) | — | **UNVERIFIED** | **UNVERIFIED** |
| Business location | — | Business must be in a listed country; **IT (Italy) is listed** ([MP eligibility][s-mpe]). Product must be a fully automated digital product; AIaaS and SaaS tax codes are eligible ([MP eligibility][s-mpe]) | — | — |
| Vendor direction risk | Meters are "basic"; Metronome pushed for new integrations ([compare][s-compare]) | Public access and growth path per LS post ([LS 2026][ls-2026]) | Native usage "coming soon" | Team "building the future of merchant of record" with Stripe Managed Payments (Jan 28, 2026, [LS 2026][ls-2026]) |

**What the ledger must contain for each** (all derivable from one design, section 4):
- **Stripe Meters:** a `billing_customer_ref` (Stripe customer id) per billing account. Per export row: an
  `identifier` ≤ 100 chars (use our export id), `timestamp`, `value` (decimal credits or currency units). Export
  ≤ 35 days old, serialized per customer per meter. Keep a record of what was sent and what Stripe acknowledged.
- **Paddle:** `subscription_id`; per billing period one charge line (non-catalog one-time price: amount,
  description, quantity). It must be posted more than 30 min before renewal. Our own once-only key, because none is
  documented.
- **Lemon Squeezy:** `subscription_item_id`; per period `increment` quantities, or one `set` total. Our own
  once-only key.
- **Any MoR with prepaid credits:** the purchase webhook's order or transaction id becomes a `credit_purchase`
  ledger entry (unique on that id), and consumption entries reference usage events. No usage export at all.

### 3.3 Hard limits: three ways to check before a call

| Option | How | Overrun bound | Cost |
|---|---|---|---|
| H1. Balance check only | Before each request: `balance - holds > 0` | Unbounded within one request: 64,000 max output tokens (`backend.py:833`) × $15/M = **$0.96** output on Sonnet 5, plus input | Cheapest; one overdraft per run |
| **H2. Reservation (recommended)** | Before each request place a **hold** = estimated input × input price + `max_tokens` × output price. Refuse if `balance - holds < hold`. Settle to actual on completion; release on failure. During the stream, a `check_stop()`-style guard (`backend.py:869` pattern) aborts if streamed output passes the hold. | ≤ one request's drift (estimate error) | One extra row pair per request; input estimate needed (our own char-based estimate for every provider; Anthropic `count_tokens` optional) |
| H3. Provider-side cap | Anthropic workspace spend limit as an org-wide fuse ([workspaces][a-ws]) | Org-wide only | Backstop only; not per customer; not model-agnostic. Keep it as a second fuse in metered mode. |

ESTIMATE: a worst-case hold on Sonnet 5 is about $1.74 (260K input × $3/M + 64K output × $15/M). A small balance
can block a call that would actually cost $0.05. Mitigation: size `max_tokens` per agent role (UNVERIFIED that the
Author can live with less; it needed 64K, `backend.py:820-833`), or allow a bounded overdraft per account.

---

## 4. Recommended design

### 4.1 Principles
1. **Facts are immutable, money is derived.** One append-only `usage_event` per billable thing. Rating fields
   are written once with the price version used. Corrections are new `adjustment` rows, never updates.
2. **One ledger for both pricing options.** Every event carries `funding`:
   - `byok`: the provider bills the user. We record tokens and a **list-price estimate** for the user's own view
     and for abuse limits. The model-call credit charge is 0; a platform fee, if any, is a separate rule.
   - `platform`: we pay the provider and charge credits.

   Switching a workspace between modes changes only `funding` on new events.
3. **We rate; the biller collects** (option A). Biller-specific code lives only in the outbox exporter.
4. **Fail closed in metered mode.** No usage row, no next request.
5. **Plain words for the user.** At a limit the run stops between requests with a teacher-readable sentence
   (no tokens, no "meter"), and Stop stays available. The balance is shown outside runs (Settings or a usage
   page), never as a running cost during a run (Michele's rule). See open question Q4.

### 4.2 Tables (database for D11; Postgres assumed, **not decided**)

```
usage_event                     -- append-only; one row per billable unit of work
  id                 uuid  PK   -- also the idempotency key (deterministic, see 4.3)
  occurred_at        timestamptz (UTC)
  billing_account_id, workspace_id, user_id, run_id (uuid), session_id
  kind               enum: model_request | stack_check | embedding | storage_snapshot | platform_fee
  agent              text      -- concierge/planner/retriever/author (AgentResponse.agent_label)
  provider           text      -- model_registry provider string (anthropic, xai, deepseek, openrouter, self_hosted, ...)
  model              text      -- the model that actually served it (AgentResponse.model snapshot)
  provider_request_id text NULL -- Anthropic request-id header, OpenAI-style response id; UNIQUE(provider, provider_request_id) when present
  call_seq, round_no, attempt_no int  -- which generate(), which tool round / re-ask, which retry
  input_tokens, output_tokens, reasoning_tokens,
  cache_write_tokens, cache_write_5m_tokens, cache_read_tokens  bigint
  cache_ttl          text NULL
  units              numeric NULL  -- STACK checks: 1; storage: bytes; embeddings: tokens
  duration_ms        int
  completeness       enum: complete | partial (stopped, usage from stream) | estimated (no provider usage)
  outcome            enum: ok | stopped | cut_off | empty_reply | error
  funding            enum: byok | platform
  cost_price_version_id   fk -> provider cost table version used
  provider_cost_nusd bigint        -- what the provider charges (estimate for BYOK/OpenRouter), nano-USD
  price_book_version_id   fk -> customer price book version used (NULL for byok model rows)
  credits_charged    numeric(20,6) -- 0 for byok model rows
  question_ref       text NULL     -- filled later from the run (relative_path is unknown at call time, pipeline_usage_log.py:105-108)

provider_cost_version(id, effective_from, note)            -- seeded from pricing.py
provider_cost_rate(version_id, model, input, output, cache_write_5m, cache_write_1h, cache_read, cache_style, long_ctx_threshold, long_ctx_multiplier)
price_book_version(id, effective_from, currency_or_credit_unit, markup_rule, per_kind_rates)

credit_ledger                   -- double-entry-lite balance per billing account
  id, billing_account_id, occurred_at,
  entry_type  enum: grant | purchase | consume | hold | release | refund | adjustment | expire
  amount_credits numeric(20,6) (signed), usage_event_id NULL UNIQUE (for consume),
  external_ref NULL UNIQUE (biller order/transaction id for purchase/refund)

quota_policy(billing_account_id|plan, scope: run|day|period, kind, limit, hard bool)
usage_daily  (materialized: account, workspace, user, day UTC, kind, provider, model, funding → sums)  -- rebuildable from usage_event
billing_export (outbox): id, biller, billing_account_id, period, amount/value, external_identifier, status, sent_at, ack, error
```

How the existing code maps in:
- `AgentResponse` fields map one-to-one to the token columns (`backend.py:410-469`).
- `estimate_cost_usd` (`pricing.py:122-170`) becomes `rate(cost_version, event)`. `CACHE_STYLE_BY_MODEL` and the
  TTL multipliers become rate-table columns.
- `journal_call` / `journal_failed_call` (`pipeline_usage_log.py:92-171`) become the per-request writer. The CSV
  stays for terminal mode only.
- `log_pipeline_run`'s `relative_path` becomes `question_ref`, filled at run end. `journal_totals_since` becomes
  `SUM … WHERE run_id = ?`.
- `api_check_log.log_check` becomes a `stack_check` event: no plan text, just pass/fail, round and duration.
- `_report_cost` stays an internal event, hidden from the UI.

### 4.3 Idempotency, end to end

- **Our ledger.** `usage_event.id` = UUIDv5 of `(run_id, call_seq, round_no, attempt_no, kind)`, generated in the
  worker **before** the provider request. Writing is: append to a per-worker local log, then
  `INSERT … ON CONFLICT (id) DO NOTHING`. A replayer drains the local log after a crash. That gives at-least-once
  delivery made idempotent. `UNIQUE(provider, provider_request_id)` is a second guard.
- **Credit consumption.** `credit_ledger.usage_event_id UNIQUE`, so one event can never be charged twice.
- **Purchases.** `external_ref UNIQUE` on the MoR order id, so a re-delivered webhook can't double-credit.
- **Exports.** `billing_export.external_identifier` is sent as Stripe's meter `identifier` (≤ 100 chars) and as
  the `Idempotency-Key`. Because Stripe only guarantees ≥ 24 h uniqueness ([meter event API][s-me],
  [idempotency][s-idem]), an export unacknowledged for more than 24 h is reconciled against Stripe's meter event
  summaries before any resend. For Paddle and Lemon Squeezy, where no idempotency is documented, the outbox
  records `sent` before the call and checks the subscription's upcoming transaction or usage before any retry
  (**UNVERIFIED** that LS exposes current-period usage for this check). The IETF `Idempotency-Key` header draft
  expired and is not an RFC ([IETF datatracker][ietf]), so don't rely on a standard for our own API either;
  document ours.

### 4.4 Aggregation
- `usage_daily` per UTC day (Stripe pre-aggregation uses UTC hour and day boundaries, [configure][s-meter]).
  Monthly quotas follow the **billing period anchor** of the plan, not the calendar month.
- Export cadence: hourly or daily totals per customer as one meter event (Stripe "Pre-aggregated" ingestion keeps
  only the latest event per hour or day window, [configure][s-meter]). This keeps far below the rate limits and
  inside the 35-day window. At today's volume (ESTIMATE: tens of requests per active teacher-day) raw per-event
  export would also fit, but pre-aggregation means fewer moving parts.

### 4.5 Quotas and hard limits (checked before every provider request)
- **Where:** a `check_budget()` beside `check_stop()` before each attempt (`backend.py:869`,
  `openai_backend.py:484`). It runs per attempt, so tool rounds, re-asks and retries are all covered. The same
  guard runs inside the stream loop for the H2 overrun cut.
- **What:** in order:
  1. per-run cap (protects against a runaway Author loop);
  2. per-day cap;
  3. per-period plan limit;
  4. prepaid balance minus open holds;
  5. abuse limits that also apply to **BYOK**: requests/min, STACK checks/day, storage bytes.

  STACK checks and previews (D10 proxy) count against kind `stack_check` limits, because Maxima time is our cost.
- **On refusal:** raise a `BudgetExhausted` (a `BaseException` like `RunStopped`, so the agents' own error
  handling doesn't swallow it). The run ends cleanly; anything committed stays on its branch (same honesty as the
  Stop text, ground_parity C10). The user gets a plain sentence and a link to top up. In BYOK mode, a provider 402
  or credit error keeps today's plain-words crash path (ground_parity C12).

### 4.6 STACK checks, storage, embeddings
- **STACK check:** one `stack_check` event per `check_question`/render/grade proxy call, with `units=1` and
  `duration_ms`. No content. Priced in credits only if Michele wants that (Q2); always quota-counted.
- **Storage:** a nightly `storage_snapshot` per workspace (uploads + index bytes, optionally clone cache). In the
  biller this is a "Last" aggregation ([configure][s-meter]). The bank itself lives in the user's own repo, not our
  storage; charging for our clone cache would be odd (Q3).
- **Embeddings (D9):** same row as `model_request` with `kind='embedding'`, `provider`, `model`, `input_tokens`.
  Local or self-hosted embedding models rate at 0 provider cost. **UNVERIFIED** which embedding provider D9 will
  use. Keep it model-agnostic (any OpenAI-compatible embeddings endpoint or a local model).

### 4.7 Retention and privacy
- Ledger rows hold `user_id` only, never question content (fixing ground C5).
- GDPR erasure doesn't force deleting financial records needed "for compliance with a legal obligation"
  (Art. 17(3)(b), [GDPR Art. 17][gdpr17]). On deletion, pseudonymise `user_id` and keep amounts.
- If we are the merchant (Stripe Billing direct) and use the EU VAT OSS, records must be kept **10 years**
  ([EU OSS record keeping][oss]). With an MoR the MoR holds the tax records. **UNVERIFIED** how long we must still
  keep our own usage records then. Ask an accountant.

---

## 5. How billing plugs in later (no code now)

1. **Credits first (recommended for v1 of paid):** the MoR sells credit packs (one-time). A purchase webhook
   writes a `credit_ledger` `purchase` row. Consumption is already in the ledger. No usage export at all. Works
   with Stripe Managed Payments, Paddle and Lemon Squeezy. Hard limits are natural.
2. **Postpaid overage (later):** the outbox exports per period the sum of `credits_charged` above the plan's
   included amount:
   - Stripe Meter: one meter `credits_used`, Sum, value in credits, mapped to a metered price.
   - Paddle: a one-time charge at `next_billing_period`.
   - Lemon Squeezy: usage record `increment` or `set`.
3. **BYOK plan:** a flat subscription (any MoR) plus optional per-question or per-run platform fees as
   `platform_fee` events, exported the same way.
4. **Reconciliation job (metered mode):** compare `SUM(provider_cost)` per day and model against the Anthropic
   Cost API (daily, cents, [usage-cost][a-usage]) and the equivalent for other providers (**UNVERIFIED** that xAI,
   DeepSeek or OpenRouter offer comparable usage APIs; check each). Alert on drift greater than X%. This is
   also how `estimated` and `partial` rows (Stop) get checked.

---

## 6. Recommendation (one paragraph)

Build an **append-only `usage_event` table, one row per provider request** (plus STACK checks, embeddings and
storage snapshots), rated at write time with **our own versioned price tables** in exact decimals. Add a
**credit ledger with holds** for prepaid balances, `usage_daily` rollups, and a **biller-neutral outbox**.
`funding` (`byok`/`platform`) on each row keeps both pricing options open with the same code. Enforce quotas in our
backend before every attempt (H2 reservations), never relying on a biller to stop spending. For the first paid
version, sell **prepaid credits through a merchant of record**: it handles worldwide VAT for teachers, every MoR
supports one-time products, and it sidesteps the uneven usage-billing support. Keep Stripe Meters, Paddle charges
and Lemon Squeezy usage records as later **exports** from the same ledger. Don't adopt Metronome token billing:
its price sync covers only OpenAI, Anthropic and Google, which would weaken model-agnosticism.

Prerequisite fixes in today's path:
- L1: per-request rows.
- L2/L3: record stopped and retried attempts.
- L4: exact decimals.
- L5: price versions.
- L6: attribution on `Session`.
- L7: fail closed in metered mode.
- L8: Grok reasoning tokens.

Each fix needs its regression test in the same change (CLAUDE.md).

---

## 7. Open questions for Michele

- **Q1. Unit the customer sees:** credits ("question credits"? abstract credits?) or currency? Credits hide
  per-model prices and survive price changes; currency is more transparent.
- **Q2. What a teacher pays for in BYOK mode:** nothing per call (subscription only), a per-question fee, or
  STACK checks? Are STACK checks and previews ever charged, or only rate-limited?
- **Q3. Storage:** charge for uploads (D9) only, or not at all?
- **Q4. At a hard limit mid-run:** stop before the next request (recommended), or let the current build round
  finish with a bounded overdraft? And may the remaining balance be shown *outside* a run? That doesn't break
  "no running cost during a run", but needs his yes.
- **Q5. Failed or stopped calls:** charge the teacher for tokens the provider billed us on a crash or Stop, or
  absorb them? Today's journal shows these happen (2026-08-13, 2026-09-01, `backend_router.py:148-157`).
- **Q6. Which MoR to evaluate first** (Stripe Managed Payments lists Italy; Paddle; Lemon Squeezy given its
  stated direction).
- **Q7. Self-hosted and OpenRouter models in metered mode:** OpenRouter prices are an estimate, not a bill
  (`pricing.py:61-64`). Offer them only in BYOK, or meter at a fixed list price?
- **Q8. Billing owner:** the user or the workspace (D11)? The schema supports both (`billing_account_id`).

---

## 8. UNVERIFIED list

1. Whether Stripe Managed Payments supports metered or usage-based prices (docs silent).
2. INFERENCE, not fact: Metronome can't be combined with Managed Payments, because MP rejects invoice items and
   one-off invoices and Metronome pushes invoice items.
3. Stripe Managed Payments fee (a third-party blog says 5% + $0.50; not found on an official page here).
4. Paddle idempotency for subscription charges; Paddle rate limits.
5. Lemon Squeezy idempotency and rate limits for usage records; whether current-period usage can be read back
   for reconciliation; LS's long-term product status beyond the Jan 2026 post.
6. Whether xAI's `completion_tokens` includes `reasoning_tokens` (possible under-count in `_map_usage`).
7. Exact billing of a stopped Anthropic or OpenAI-compatible stream. Official docs don't state it; a third-party
   blog says input is billed in full and output up to the cut. Treat stopped rows as `partial`/`estimated` and
   reconcile.
8. Whether xAI, DeepSeek or OpenRouter offer a usage or cost API for reconciliation.
9. Whether Anthropic Sonnet 5 has a long-context price tier above 200K input (six local calls summed above 200K;
   per-request sizes unknown).
10. Which database D11 picks (Postgres assumed here).
11. How long we must keep usage records when an MoR is the seller of record.
12. Whether the Author can work with a smaller `max_tokens` (it affects hold size). 64K was needed per
    `backend.py:820-833`.
13. Which embedding provider D9 will use.
14. Metronome's 34-day dedup window and 34-day backdating (stated on [ingest events][m-ingest]; not tested).

---

## Sources (all accessed 2026-10-03; no page showed a last-updated date unless stated)

[s-basil]: https://docs.stripe.com/changelog/basil/2025-03-31/deprecate-legacy-usage-based-billing
[s-record]: https://docs.stripe.com/billing/subscriptions/usage-based/recording-usage-api
[s-me]: https://docs.stripe.com/api/billing/meter-event/create
[s-meter]: https://docs.stripe.com/billing/subscriptions/usage-based/meters/configure
[s-credits]: https://docs.stripe.com/billing/subscriptions/usage-based/use-cases/credits-based-pricing-model
[s-compare]: https://docs.stripe.com/billing/subscriptions/usage-based/compare-metronome
[s-ubb]: https://docs.stripe.com/billing/usage-based
[s-metro]: https://docs.stripe.com/billing/how-metronome-works-with-stripe
[s-token]: https://docs.stripe.com/billing/token-billing
[s-idem]: https://docs.stripe.com/api/idempotent_requests
[s-mp]: https://docs.stripe.com/payments/managed-payments
[s-mpe]: https://docs.stripe.com/payments/managed-payments/eligibility
[m-token]: https://docs.metronome.com/guides/pricing-packaging/billing-model-guides/token-billing
[m-ingest]: https://docs.metronome.com/api-reference/usage/ingest-events
[p-ai]: https://developer.paddle.com/get-started/how-paddle-works/ai-companies/
[p-charge]: https://developer.paddle.com/build/subscriptions/bill-add-one-time-charge
[ls-ubb]: https://docs.lemonsqueezy.com/help/products/usage-based-billing
[ls-ur]: https://docs.lemonsqueezy.com/api/usage-records/create-usage-record
[ls-2026]: https://www.lemonsqueezy.com/blog/2026-update
[a-stream]: https://platform.claude.com/docs/en/build-with-claude/streaming
[a-usage]: https://platform.claude.com/docs/en/manage-claude/usage-cost-api
[a-ws]: https://platform.claude.com/docs/en/manage-claude/workspaces
[a-spend]: https://platform.claude.com/docs/en/manage-claude/spend-limits-api
[a-count]: https://platform.claude.com/docs/en/build-with-claude/token-counting
[x-cache]: https://docs.x.ai/developers/advanced-api-usage/prompt-caching/usage-and-pricing
[ietf]: https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/
[gdpr17]: https://gdpr-info.eu/art-17-gdpr/
[oss]: https://vat-one-stop-shop.ec.europa.eu/one-stop-shop/record-keeping-and-audits-oss_en

- Stripe, Removes legacy usage-based billing (2025-03-31.basil changelog): <https://docs.stripe.com/changelog/basil/2025-03-31/deprecate-legacy-usage-based-billing>
- Stripe, Record usage for billing with the API: <https://docs.stripe.com/billing/subscriptions/usage-based/recording-usage-api>
- Stripe API, Create a billing meter event: <https://docs.stripe.com/api/billing/meter-event/create>
- Stripe, Create and configure a meter: <https://docs.stripe.com/billing/subscriptions/usage-based/meters/configure>
- Stripe, Set up a credit-based pricing model: <https://docs.stripe.com/billing/subscriptions/usage-based/use-cases/credits-based-pricing-model>
- Stripe, Compare basic usage-based billing and Metronome: <https://docs.stripe.com/billing/subscriptions/usage-based/compare-metronome>
- Stripe, Usage-based billing (Metronome): <https://docs.stripe.com/billing/usage-based>
- Stripe, How Metronome works with Stripe: <https://docs.stripe.com/billing/how-metronome-works-with-stripe>
- Stripe, Bill for LLM tokens: <https://docs.stripe.com/billing/token-billing>
- Stripe API, Idempotent requests: <https://docs.stripe.com/api/idempotent_requests>
- Stripe, Managed Payments: <https://docs.stripe.com/payments/managed-payments>; eligibility: <https://docs.stripe.com/payments/managed-payments/eligibility>; how it works: <https://docs.stripe.com/payments/managed-payments/how-it-works>; set up: <https://docs.stripe.com/payments/managed-payments/set-up>
- Metronome, Token billing guide: <https://docs.metronome.com/guides/pricing-packaging/billing-model-guides/token-billing>; Ingest events: <https://docs.metronome.com/api-reference/usage/ingest-events>
- Paddle, Paddle for AI companies: <https://developer.paddle.com/get-started/how-paddle-works/ai-companies/>; Bill for one-time charges: <https://developer.paddle.com/build/subscriptions/bill-add-one-time-charge>
- Lemon Squeezy, Usage-based billing: <https://docs.lemonsqueezy.com/help/products/usage-based-billing>; Create a usage record: <https://docs.lemonsqueezy.com/api/usage-records/create-usage-record>; 2026 Update (dated 2026-01-28): <https://www.lemonsqueezy.com/blog/2026-update>
- Anthropic, Streaming: <https://platform.claude.com/docs/en/build-with-claude/streaming>; Usage and Cost API: <https://platform.claude.com/docs/en/manage-claude/usage-cost-api>; Workspaces: <https://platform.claude.com/docs/en/manage-claude/workspaces>; Spend Limits API: <https://platform.claude.com/docs/en/manage-claude/spend-limits-api>; Token counting: <https://platform.claude.com/docs/en/build-with-claude/token-counting>
- xAI, Prompt caching, Usage & Pricing: <https://docs.x.ai/developers/advanced-api-usage/prompt-caching/usage-and-pricing>
- IETF, draft-ietf-httpapi-idempotency-key-header (expired, -07 of 2025-10-15): <https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/>
- GDPR Art. 17: <https://gdpr-info.eu/art-17-gdpr/> (a secondary site reproducing the regulation text; the official text is on EUR-Lex, Regulation (EU) 2016/679)
- European Commission, OSS record keeping and audits: <https://vat-one-stop-shop.ec.europa.eu/one-stop-shop/record-keeping-and-audits-oss_en> (10-year retention as summarized by search; page not opened directly: **UNVERIFIED wording**)
