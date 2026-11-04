# API keys (BYOK) and the metered option: research for the web app

Written 2026-10-03 for the STACK-question web app plan (decisions D6-D11). Read-only research: no repo file was changed, no model API was called, nothing was run.

How to read the labels:
- **Fact (code)**: read in the repo at commit 460e403, with `file:line`.
- **Fact (doc)**: read on an official page today (2026-10-03), cited with its URL in section 9. The page's own date is given when it shows one.
- **ESTIMATE**: my reasoning, not measured.
- **UNVERIFIED**: not confirmed in this session. Section 8 collects all of them.
- **LAWYER**: a legal reading that needs a professional, not me.

---

## 0. Key findings first

1. **BYOK today covers Anthropic only, and it fails open.** Only `Session.api_key` exists, and it is "The Anthropic key this session's calls are billed to" (`agents/session.py:109-112`). The router passes it to the Anthropic backend but not to the OpenAI-compatible one (`agents/backend_router.py:79-84`). The OpenAI-compatible backend then reads the key from `os.environ` (`agents/openai_backend.py:317`). If no key is set, the Anthropic SDK falls back to the operator's `ANTHROPIC_API_KEY` (`agents/backend.py:653-660`). So shipping D8 "Anthropic first" would **weaken model-agnosticism**, and a user with no stored key would be **billed to Michele**. Both must change before any hosted use.
2. **Recommended storage: envelope encryption.** A key-encryption key (KEK) is held in an EU-region KMS. Each stored provider key gets its own data key (DEK) and is encrypted with AES-256-GCM (`cryptography`'s `AESGCM`). The associated data binds the ciphertext to (user, provider, row id), so a ciphertext copied into another row won't decrypt. Fernet is acceptable but weaker here: it has no associated data, and it puts the creation time in plaintext (Fact, doc: cryptography.io). Rotation then means re-wrapping the DEKs, not re-encrypting the keys.
3. **Keys can leak through error reports even if the database is safe.** Sentry's Python SDK sends local variables with each stack frame by default. Its default denylist matches **exact names only**. It catches `api_key` but **not** `resolved_key` (`backend.py:655`) or `cache_key = (api_key, base_url)` (`openai_backend.py:344`). Also, `Session` is a dataclass whose `api_key` field is **not** `repr=False` (`session.py:91,112`), so `repr(session)` prints the key. Fix: wrap every key in a redacting type, turn off local variables or scrub them, and run a regex scrubber on error text before it goes into the event stream (`app_service.py:350-351`).
4. **Never `os.environ` for user keys.** Per the Python docs, a subprocess inherits the whole parent environment unless `env=` is given. The repo's git and gh calls give none (`question_bank.py:636`, from ground_single_user B1). Keys travel on the `Session`, are decrypted when the run starts, and are passed to the clients as constructor arguments.
5. **"Test this key" has a free or near-free call for each provider:**
   - Anthropic: `POST /v1/messages/count_tokens` ("free to use", Fact, doc) or `GET /v1/models`.
   - xAI: `GET /v1/api-key` returns status, blocked/disabled flags and the redacted key.
   - OpenRouter: `GET /api/v1/key` returns limit, remaining credit and usage.
   - Other OpenAI-compatible servers: `GET {base_url}/models` (behaviour varies by server; UNVERIFIED).
   - None of the Anthropic calls proves the account has credit.
6. **For metering, what the providers report differs:**
   - **Anthropic** returns token counts in each response, including the 5-minute/1-hour cache-write split. Its Usage & Cost Admin API is organisation-level, about 5 minutes behind, and can't create API keys ("No... The Admin API can only read, rename, and change the status of existing keys"). So **per-user attribution must be done by us**.
   - **xAI** returns the exact charge in each response (`cost_in_usd_ticks`, 1 USD = 10^10 ticks). Its Management API creates keys with qps/qpm/tpm limits.
   - **OpenRouter** returns `usage.cost` in every response. Its management keys can create **per-customer keys with a credit limit and a daily/weekly/monthly reset**, which is a hard stop enforced on the provider's side.
7. **The repo's price table is already out of date.** `agents/pricing.py:11-13,51` prices Claude Sonnet 5 at $3/$15 "since 2026-09-01". Anthropic's pricing page today says the $2/$10 price "is now the standard price. The previously scheduled increase to $3/$15 … will not occur." So every Sonnet 5 cost logged since 2026-09-01 is **overstated by 50%**. The single `CACHE_READ_MULTIPLIER = 0.1` (`pricing.py:104`) also can't express Opus 5.5's 0.05x or Fable 5.1's 0.025x cache-hit rates. And `inference_geo: "us"` adds 1.1x. A metered product needs a dated, per-model price table in config, plus the provider's own reported cost wherever one exists.
8. **A hard stop must be checked before every request, not after every `generate()`.**
   - One `generate()` can make several API requests: tool rounds, `MAX_TOOL_ROUNDS = 3` (`backend.py:603`).
   - Usage is summed inside it (`backend.py:909-914`) and journaled once, afterwards (`backend_router.py:172`).
   - One Opus 4.8 request at `max_tokens: 64000` (`backend.py:833`) can produce up to $1.60 of output alone (64,000 × $25/M).
   - The right hook is next to `check_stop()` (`backend.py:869`), as a reservation of the worst-case cost.
9. **The usage journal fails open by design** ("Never raises", `pipeline_usage_log.py:111-130`). That is right for a dev tool and wrong for billing. In metered mode, a call whose usage can't be recorded must stop the run.
10. **Provider terms need a lawyer before the metered option launches (LAWYER).**
    - Anthropic's Commercial Terms allow using the Services "to power products and services Customer makes available to its own customers and end users" (A.1), but forbid "resell[ing] the Services except as expressly approved by Anthropic" (D.4).
    - OpenRouter forbids accessing the Service "for purposes of reselling API access to Models" (7(4)).
    - Whether a per-token, marked-up charge inside a STACK-authoring product counts as "powering a product" or as "resale" is the key question.
    - BYOK avoids most of it, because each user has their own contract with the provider.

---

## 1. What the code does today (the starting point)

| Topic | Where | What it does | Consequence for a hosted app |
|---|---|---|---|
| Anthropic key per session | `agents/session.py:91-122` (frozen dataclass), `:125-161` (`new_session(api_key=...)`) | One optional Anthropic key per session. | It is the right carrier, but it holds one provider only. Also `repr(Session)` prints the key: there is no `repr=False` on `api_key` (`:112`), unlike `events` (`:122`). |
| Key resolution | `agents/backend.py:635-660` | Order: argument, then `current_session().api_key`, then `None`. With `None` the SDK reads `ANTHROPIC_API_KEY`. `load_dotenv(.env)` runs on every construction (`:652-653`). | Fails open to the operator's key. |
| Router | `agents/backend_router.py:79-84` | Passes `api_key` to `AnthropicBackend` but not to `OpenAICompatibleBackend`. | xAI, DeepSeek, OpenRouter and self-hosted models use process-wide keys. |
| OpenAI-compatible key | `agents/openai_backend.py:293, 317-347` | `self._api_key` or `os.environ[spec.api_key_env]`. Clients are cached by `(api_key, base_url)`. | The cache key is correct per user. The tuple holds the plaintext key (a Sentry local-variable risk). |
| Registry of key env names | `agents/model_registry.py:82-85` (OpenRouter), `:210-213` (xAI), `:235-238` (DeepSeek), `:266-269` (self-hosted Qwen, `api_key_optional`) | Env-var names, base URLs, and the "get a key" URL. | These become the provider list for the Settings page. |
| "Key missing" message | `agents/api_keys.py:41-58` | Checks the session for Anthropic and `os.environ` for the rest, and says "add … to your .env and restart". | Must check the user's key store and speak in UI words. |
| Cost per response | `agents/pricing.py:122-237` (`estimate_cost_usd`, `response_cost_usd`, `_cache_cost_usd`) | Prices tokens from `PRICE_PER_MILLION_TOKENS` (`:50-69`), with two cache styles. | A good base. Stale on Sonnet 5 and too coarse on cache reads (finding 7). |
| Anthropic usage capture | `agents/backend.py:398-438` (fields), `:909-914` (accumulates input, output, cache creation and read, and the 5m part of cache writes) | Sums usage across one `generate()`'s requests. | Per-request detail is lost. Metering wants a row per request (it carries the request id). |
| OpenAI-compatible usage capture | `agents/openai_backend.py:170-200` (`_map_usage`), `:457-460` (`stream_options.include_usage`), `:495-545` | Maps `prompt_tokens`, `completion_tokens` and cached tokens. | **Ignores** xAI's `cost_in_usd_ticks` and OpenRouter's `usage.cost`, so it estimates even where the provider reports the exact charge. |
| Journal | `agents/pipeline_usage_log.py:60-130` | One CSV row per `generate()`, with no user or run column, and "Never raises". | Not usable for billing (ground_single_user C1, A8). |
| Cost event | `agents/backend_router.py:177-186` (`_report_cost`) | Emits a `cost` event on the session stream. The UI doesn't show it (Michele, cleanup D2). | Keep the event for the ledger. The no-running-cost rule is a UI rule. |
| Stop hook | `agents/backend.py:869, 874` (`check_stop()`) | Checked before each request and during streaming. | The natural place for a budget check. |
| Error text to the browser | `agents/app_service.py:350-351` | `emit_run_event(ERROR, error=f"{type(exc).__name__}: {exc}", traceback=...)` | Whatever a provider SDK puts in an exception message reaches the stream and the browser. It needs a scrubber. |

---

## 2. BYOK: storing users' own keys

### 2.1 What we are protecting against (short threat list)

1. A database dump or backup leak. Ciphertext must be useless without a key held elsewhere: OWASP says "encryption keys should be stored in a separate location from encrypted data".
2. Keys leaking into logs, tracebacks, Sentry, the event stream or the browser.
3. One user's key used for another user's run (the fail-open default session, ground_single_user A1, C6).
4. A stored key being shown back. D8 already says "never sent back to the browser".
5. A user-supplied base URL turning our server into an SSRF proxy (ground_single_user A6). This is only relevant if "any OpenAI-compatible endpoint" lets users type a URL.

### 2.2 Options compared

| | **A. App master key** (one key from a secret file or env, AES-GCM per row) | **B. Envelope encryption with a cloud KMS** (KEK in KMS, a DEK per row or per user) | **C. A secrets service** (HashiCorp Vault / OpenBao Transit) |
|---|---|---|---|
| Where the root key lives | On the app server, in a secret file or orchestrator secret | In the KMS's HSMs. AWS: KMS keys "never leave the AWS KMS FIPS 140-3 Security Level 3 validated hardware security modules unencrypted" | In Vault (self-run) |
| A DB dump alone reveals keys? | No, unless the server's secrets also leak | No. Decrypting needs a KMS call under our identity, which is logged and can be revoked | No |
| Rotation | Hand-written: re-encrypt every row | KMS rotates the KEK and keeps old versions. We re-wrap the DEKs (small) and never touch the key ciphertext | Built in (Transit "rewrap"; UNVERIFIED, not researched) |
| Cost | Zero | AWS: $1/month per key, $0.03 per 10,000 requests, 20,000 requests a month free; the first two rotations add $1/month each (Fact, doc). GCP/Azure/Scaleway/OVH pricing not checked (UNVERIFIED) | Running Vault: ops time |
| EU options | Any host | AWS KMS (EU regions), Google Cloud KMS (`europe-west8` Milan, `europe-west12` Turin, `europe` multi-region, among others; page updated 2026-09-30), Azure Key Vault (not researched), **Scaleway Key Manager** (Paris, Amsterdam, Warsaw; DEK generation for envelope encryption; key rotation for symmetric keys), **OVHcloud KMS** (`POST /v1/servicekey/{keyId}/datakey` returns an encrypted and a plain data key, "regions guaranteed") | Self-hosted anywhere |
| Lock-in | None | Low if wrapped behind a 3-method interface (`wrap`, `unwrap`, `generate_dek`) | Vault |
| Fit for one maintainer who doesn't write code | Simple, but rotation and incident response are on us | Best balance: the hard part is the provider's job | Heaviest to run |

**Recommendation: B, behind a tiny `KeyWrapper` interface.** It needs two implementations: `LocalMasterKey` (dev, tests, and self-hosting by schools) and one cloud KMS (pick the cloud the app runs in; an EU region either way). For the cipher, use AES-256-GCM via `cryptography.hazmat.primitives.ciphers.aead.AESGCM`:
- a fresh 32-byte DEK per stored key, from the KMS's GenerateDataKey or from `AESGCM.generate_key(256)`, wrapped by the KMS;
- a 96-bit random nonce. cryptography.io: "NIST recommends a 96-bit IV length… NEVER REUSE A NONCE with a key";
- **associated data** = `b"user:<id>|provider:<name>|row:<uuid>|v:<schema>"`. Per the docs, associated data is "authenticated with the key, but is not encrypted", and decryption fails if it differs.

With one DEK per row, NIST SP 800-38D §8.3's cap of 2^32 random-IV encryptions per key can't be approached.

Why not Fernet as the main choice? It is fine and simple: AES-128-CBC plus HMAC-SHA256, with `MultiFernet.rotate()`. But it has **no associated data**, so a ciphertext moved to another user's row decrypts happily. And "the encrypted message contains the current time when it was generated in plaintext" (Fact, doc). OWASP recommends authenticated modes, "GCM and CCM … as a first preference", and AES keys "ideally 256 bits".

Suggested table (ESTIMATE, to adapt):

```
provider_credentials
  id uuid PK, user_id (later workspace_id, D11), provider text,
  base_url text NULL            -- only for self-hosted / custom endpoints, validated
  ciphertext bytea, nonce bytea, wrapped_dek bytea, kek_id text, kek_version text,
  last4 text                    -- display only
  fingerprint bytea             -- HMAC-SHA256(server_pepper, key): duplicate/abuse detection, never reversible
  status text                   -- untested | ok | invalid | revoked | no_credit
  last_tested_at, created_at, updated_at, created_by
  UNIQUE (user_id, provider)    -- one key per provider per user, for v1
```

### 2.3 Rotation

- **KEK (root) rotation.** Turn on the KMS's automatic rotation. KMS keys keep their old versions, so old wrapped DEKs still unwrap. A background job then re-wraps DEKs under the newest KEK version (only 32-byte blobs; the API-key ciphertext is untouched). OWASP: "The code and processes required to rotate a key are in place **before** they are required."
- **Compromise of the KEK, or of the server's KMS identity.** Revoke the identity, create a new KEK, re-wrap everything, and **tell users to rotate their provider keys**. If an attacker could decrypt, only the user can make the stolen key worthless, at the provider. That needs an email/notice template prepared in advance.
- **A user's own key.** "Replace key" is a write-only form that overwrites the row (new DEK, new nonce). "Remove key" deletes the row.
- **Runs in flight.** The decrypted key lives on the run's `Session` until the run ends. Before each request, check a revocation counter (one cheap DB read, or a pub/sub message) so "Remove key" also stops calls already in progress. The alternative, decrypting per call, costs one KMS request per model call: about $0.03 per 10,000 on AWS (cheap), plus latency (UNVERIFIED how much).

### 2.4 Never back to the browser

- The API is **write-only for secrets**: `PUT /me/keys/{provider}` takes the key in a POST/PUT body over TLS, never in a URL or query string. `GET /me/keys` returns only `{provider, last4, status, last_tested_at, created_at}`.
- `last4` is stored in plaintext for display: 4 characters of the random tail. ESTIMATE: this reveals no meaningful entropy. A prefix plus last 4 (e.g. `sk-ant-…a1B2`) helps people tell keys apart.
- Request-body logging must be off on the keys routes: reverse proxy, FastAPI middleware and APM (UNVERIFIED which tools you'll use; check each).
- The key field: `type="password"`, `autocomplete="off"`. It is never prefilled. "Replace" opens an empty field.
- Any server-side error about a key refers to it as "your Anthropic key ending a1B2", never by value.

### 2.5 "Test this key", per provider

| Provider | Call | What it proves | Cost | Notes |
|---|---|---|---|---|
| Anthropic | `GET https://api.anthropic.com/v1/models` (headers `x-api-key`, `anthropic-version`) | The key authenticates, and shows which models it can see | Not stated on the page (UNVERIFIED; no tokens are involved) | Good for "which of our models can this key use?" |
| Anthropic | `POST /v1/messages/count_tokens` with a tiny message and the model the user picked | The key works for that model on the Messages path | "Token counting is **free to use** but subject to requests per minute rate limits" (Fact, doc) | Neither call proves the account **has credit**. Only a real (billed) `messages` call does. Option: a 1-token request on the cheapest model, **only on the user's explicit click**, with "this costs you a fraction of a cent". ESTIMATE of the cost: under $0.0001. |
| xAI | `GET https://api.x.ai/v1/api-key` | The key is valid; returns `api_key_blocked`, `api_key_disabled`, `team_blocked`, `acls`, `redacted_api_key` | Not stated (UNVERIFIED) | `acls` shows whether the key allows the chat endpoint and our model. Shows nothing about credit. |
| OpenRouter | `GET https://openrouter.ai/api/v1/key` | Valid; returns `limit`, `limit_remaining`, `usage` (+ daily/weekly/monthly), `is_free_tier` | The summary I read says the call consumes no credits (UNVERIFIED as exact wording) | The only one that **does** show the remaining credit. |
| DeepSeek | Not researched | | | UNVERIFIED. DeepSeek is in the registry (`model_registry.py:235-238`), so it needs a test call too. |
| Self-hosted / any OpenAI-compatible | `GET {base_url}/models` | Reachable, and the model id exists | Usually free | Many local servers need no key (`api_key_optional`, `model_registry.py:267`). If users can type a URL: https only; resolve DNS and refuse private, loopback and link-local ranges; go through an egress proxy (ground_single_user A6). |

Show the result in plain words: "Works. Your key can use Claude Sonnet 5 and Haiku 4.5." / "This key was refused by Anthropic (it may have been deleted)." / "This key works but your OpenRouter credit is $0.40." Map 401/403 to "refused", 402 or "credit" messages to "no credit", 429 to "busy, try again" (status-code mapping per provider UNVERIFIED in detail). Store `status` and `last_tested_at`. Re-test automatically when a run fails with an auth error, and tell the user in their Settings page, not mid-run.

### 2.6 Keeping keys out of logs, tracebacks and Sentry

1. **A redacting wrapper type.** Hold keys as a small `Secret` class whose `__repr__`/`__str__` return `Secret('…a1B2')`, with `.reveal()` used only where the SDK client is built (`backend.py:660`, `openai_backend.py:347`). Pydantic's `SecretStr` does the same, and FastAPI already depends on Pydantic (UNVERIFIED that the team will use it).
   - Set `field(repr=False)` on `Session.api_key` and on its future `provider_keys` (`session.py:112`).
   - Make the client cache key a hash or fingerprint, not the plaintext tuple (`openai_backend.py:344`).
2. **Sentry (if used).**
   - The SDK "picks up variable values within the stack trace" by default.
   - The default `EventScrubber` denylist is matched by **exact, case-insensitive key**, and only scrubs nested data with `recursive=True`. It contains `api_key`, `apikey`, `x_api_key`, `token`, `secret`, `authorization`, `credentials`, `session` and others. It does **not** contain `resolved_key`, `key`, `cache_key` or `provider_keys`.
   - Configuration:
     - `include_local_variables=False` (simplest) or `EventScrubber(denylist=DEFAULT_DENYLIST + [...our names...], recursive=True)`;
     - `before_send` and `before_breadcrumb` hooks running a regex over every string for known key shapes (`sk-ant-[A-Za-z0-9_-]{20,}`, `xai-[A-Za-z0-9]{20,}`, `sk-or-v1-[0-9a-f]{20,}`, plus a generic `sk-[A-Za-z0-9]{20,}`; the key formats are UNVERIFIED, check against real keys);
     - Sentry's server-side scrubbing as a second net;
     - `send_default_pii=False`.
3. **The error event to the browser** (`app_service.py:350-351`). Run the same regex over `error` and `traceback` before `emit_run_event`. Some providers echo a partly masked key in auth errors (UNVERIFIED for each provider). The traceback stays in a "Technical details" box (parity C12), so it must be scrubbed there too.
4. **Logging.** Never turn on SDK debug logging in production. Whether the Anthropic and OpenAI SDKs redact headers at debug level is UNVERIFIED. Add a `logging.Filter` with the same regex on the root logger. Server logs record ids and metadata only (ground_single_user D4: today every token of thinking is `print()`ed).
5. **A test.** One test builds a session with a fake key `sk-ant-TEST…`, makes the fake backend raise, and asserts the key string appears in no emitted event, no log record and no Sentry `before_send` payload. CLAUDE.md requires a regression test with each fix, so this fits.

### 2.7 How a key reaches a run (the code path to build)

Today the path is Session → `AnthropicBackend` only. Target (ESTIMATE, smallest change that keeps model-agnosticism):

1. `Session` gains `user_id` and `provider_keys: Mapping[str, Secret]`, keyed by provider name (`anthropic`, `xai`, `deepseek`, `openrouter`, `custom:<id>`). It keeps `api_key` as a deprecated alias for terminal runs.
2. `new_user_session(user)` (`app_service.py:84-92`) loads the user's rows, unwraps the DEKs (KMS) and decrypts once, at run start. **In hosted mode, the user's providers are the only keys**: no `.env` fallback.
3. `RoutingBackend` (`backend_router.py:79-84`) passes the right key to **both** backends. `OpenAICompatibleBackend._get_client` (`openai_backend.py:317`) reads `current_session().provider_keys[spec.provider_key_name]` before `os.environ`, and in hosted mode never reads `os.environ`.
4. A `HOSTED=1` switch makes three paths raise instead of falling back: `current_session()` with no session set (`session.py:188-203`), a `None` key at `backend.py:655-660`, and `load_dotenv` for user secrets.
5. `api_keys.missing_key_message` (`api_keys.py:41-58`) checks `provider_keys` and says "Add your xAI key in Settings → Model keys."
6. Never `os.environ[...] = key`. Python: "If env is not None … these are used instead of the default behavior of inheriting the current process' environment". Every thread and every git/gh child process would see a key put there.
7. A Python string can't be wiped from memory. ESTIMATE: acceptable, given threads run in worker processes with no code-execution tool (ground_single_user §3). Keep the key's lifetime to the run.

---

## 3. The metered option ("we provide the model")

### 3.1 What each provider reports

| | Anthropic (direct) | xAI | OpenRouter |
|---|---|---|---|
| Usage in each response | `usage.input_tokens`, `output_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens`, `cache_creation.ephemeral_5m/1h_input_tokens`, and `server_tool_use` (web search $10 per 1,000) | `usage.prompt_tokens`, `completion_tokens`, `prompt_tokens_details.cached_tokens`, `completion_tokens_details.reasoning_tokens`, **`cost_in_usd_ticks`** ("1 USD = 10,000,000,000 ticks") | `usage.cost` ("the total amount charged to your account"), `cost_details.upstream_inference_cost` (BYOK only), `prompt_tokens_details.cached_tokens`, `cache_write_tokens`, `reasoning_tokens`. "Always included automatically"; `usage:{include:true}` is now deprecated |
| Exact charge per call? | No; we compute it from tokens and the price table | **Yes** (ticks) | **Yes** (`cost`) |
| Account-level reporting | Usage & Cost Admin API: buckets of 1m/1h/1d; group by `api_key_id`, `workspace_id`, `model`, `service_tier`, `inference_geo`; cost in USD (cents as decimal strings), daily only; "typically appears within 5 minutes"; **"unavailable for individual accounts"** (needs an organisation) | Management API: keys, ACLs, audit logs. No usage/billing endpoints found (UNVERIFIED; the Usage Explorer exists in the console) | `GET /api/v1/key`; `/generation?id=` for one call; management API with "50+ routes" including analytics |
| Per-end-user keys made by API | **No**: "You create API keys in the Claude Console. The Admin API can only read, rename, and change the status of existing keys." | **Yes**: the Management API creates keys with `qps`/`qpm`/`tpm` limits (no money limit found, UNVERIFIED) | **Yes**: management keys create keys with `limit`, `limit_reset` (daily/weekly/monthly, midnight UTC), `include_byok_in_limit`, `expires_at`. The docs name "SaaS applications automatically creating unique keys per customer" as a use case |
| Per-user tag on requests | `metadata.user_id`: "an external identifier … Anthropic may use this id to help detect abuse. Do not include any identifying information" | Not researched | `user`: "helps isolate abuse blocks and improves your application's reporting" |

**What follows:** with Anthropic direct, **our own per-call ledger is the only per-user record**. The Admin API is for reconciling totals, not for attribution. With OpenRouter, a per-user key gives a **second, provider-enforced ceiling**.

### 3.2 Computing cost from tokens

The repo already does this well (`pricing.py`), with these gaps for a paid product:

1. **A stale price (Fact).** Sonnet 5 is at $3/$15 in the code (`pricing.py:51`, docstring `:10-14`). Anthropic's page today: "$2/$10 … is now the standard price. The previously scheduled increase to $3/$15 per million input/output tokens on September 1, 2026 will not occur." The journal has over-reported Sonnet 5 costs since 2026-09-01. Haiku 4.5 ($1/$5) and Opus 4.8 ($5/$25) match the page.
2. **Cache-read rate per model.** Anthropic: "0.1x base input price (0.025x on Claude Fable 5.1 and Claude Mythos 5.1; 0.05x on Claude Opus 5.5)". The code has one global `CACHE_READ_MULTIPLIER = 0.1` (`pricing.py:104`). Store per-model **absolute** rates for: input, output, cache_write_5m, cache_write_1h, cache_read. That is the exact table shape on Anthropic's page.
3. **Modifiers.** `inference_geo: "us"` is "a 1.1x multiplier on all token pricing categories" (4.6+ models). Fast mode has its own prices. The Batch API is 50% off (the pipeline doesn't use it). xAI doubles rates above 200K input (`pricing.py:17-19`, not modelled). The ledger should record which modifiers applied.
4. **OpenRouter's price varies by upstream host** (the code says so: `pricing.py:61-64`). Use the response's `usage.cost` as the truth there. The same for xAI `cost_in_usd_ticks`. Keep our own estimate alongside as a cross-check and an alarm when they differ by more than X% (X to choose).
5. **The tokenizer.** "Claude 4.7 and later … produces approximately 30% more tokens for the same text". This matters for **pre-call estimates** (3.4), not for billing (billing uses the counts the provider reports).

**Recommendation: a `model_prices` table in the database (or a versioned YAML in the deploy):**

```
model_prices(model, provider, effective_from, effective_to,
             input, output, cache_write_5m, cache_write_1h, cache_read,   -- USD per MTok
             source_url, checked_on)
```

Each ledger row stores the `price_id` it was priced with, so a later correction can re-price history honestly, as `pricing.py:13-14` already does in prose. A CI check (like `tests/test_model_registry.py`) keeps "every selectable model has a current price". A monthly reminder re-checks the official pages, since prices changed twice for Sonnet 5 in two months.

### 3.3 The ledger (one row per API request)

```
usage_events(id, user_id, workspace_id NULL, run_id, sitting_id, agent, provider, model,
             provider_request_id, started_at, duration_ms,
             input_tokens, output_tokens, cache_write_5m, cache_write_1h, cache_read, reasoning_tokens,
             our_cost_usd, provider_cost_usd NULL, price_id, modifiers jsonb,
             key_owner ENUM('user','platform'),    -- BYOK vs metered: same table
             charge_usd NULL, reservation_id NULL, status ENUM('ok','failed_billed','cut_off'))
```

- **Same ledger for BYOK.** Users want to see what a question cost them (outside a run: the "no running cost display during a run" rule is about the live view). For BYOK, `charge_usd` stays NULL.
- **Written synchronously, fail closed in metered mode.** If the insert fails, stop the run ("We couldn't record usage, so we stopped to avoid charging you wrongly"). This is the opposite of `journal_call`'s "Never raises" (`pipeline_usage_log.py:111-130`). Keep the CSV for terminal runs.
- **Per request, not per `generate()`.** Today usage is summed across tool rounds (`backend.py:909-914`) and journaled once (`backend_router.py:172`). Emit one row per HTTP request. The failed-but-billed path (`backend_router.py:147-162`, `journal_failed_call`) must write its row too.
- **Reconciliation.** A daily job compares the ledger with Anthropic's Cost API (per workspace/key), OpenRouter's per-key `usage` and xAI's console. An alert fires above a small drift.

### 3.4 Quotas and hard stops before a call

Design (ESTIMATE; standard "reserve, then settle"):

1. **Before every request**, next to `check_stop()` (`backend.py:869`, and the OpenAI-compatible equivalent):
   - `worst = in_tokens_est × input_price × write_multiplier + max_tokens × output_price`;
   - `in_tokens_est` comes from a local estimate (characters ÷ 3, plus 30% headroom for the newer Claude tokenizer), or from `count_tokens` (free, but one more round trip; Anthropic only).
   - **Atomically** reserve `worst` against the user's remaining allowance (a DB row lock or an atomic counter). If it doesn't fit, raise a `BudgetExhausted` that the run reports in plain words, like Stop.
2. **After the response**, settle with the actual cost and release the rest.
3. **Caps that bound the worst case:**
   - per request: `max_tokens` (64,000 today, `backend.py:833`). In metered mode a lower ceiling per agent could apply, but a cut-off raises `ResponseCutOffError` (`backend.py:976-988`) and costs a retry, so tune with data;
   - per `generate()`: tool rounds (`MAX_TOOL_ROUNDS = 3`, `backend.py:603`);
   - per run: a money cap, e.g. "one question ≤ $X";
   - per user: daily and monthly money caps, and **at most N concurrent runs** (1-2), which also protects the shared rate limit (ground_single_user A9);
   - a global circuit breaker: the platform's spend today vs a ceiling.
4. **A provider-side backstop.** With OpenRouter, give each paying user their own key with `limit` + `limit_reset` (or one key per tier). Then even a bug in our ledger can't overspend that user. Anthropic has no per-key money limit through the API (see 3.1). Its Console has spend limits at organisation level (UNVERIFIED exact feature for API orgs; the Admin API page mentions spend limits only for Claude Enterprise). xAI per-key `tpm` limits bound speed, not money.
5. **Mid-stream stop.** If the stream passes the reservation (e.g. a model that ignores `max_tokens`, or a modifier we didn't price), abort the stream. Whether Anthropic bills the tokens generated before an abort is UNVERIFIED (ESTIMATE: yes, output generated is billed). The reservation is therefore the real guard.
6. **Michele's rule "no running cost display during a run for now"** conflicts with nothing here. But it raises a product question: may the app show "remaining allowance" outside runs, and warn **before** a run starts that the allowance is low? (Open question 3.)

### 3.5 Markup and pricing shapes (payments out of scope)

| Shape | How the ledger supports it | Notes |
|---|---|---|
| Per-token pass-through + % markup | `charge_usd = our_cost × (1 + m)` | Simplest. It also **looks most like "resale"** under Anthropic D.4 and OpenRouter 7(4) (LAWYER). |
| Credits / prepaid packs ("1 credit ≈ one question") | Charge in credits; the ledger converts | Users understand "questions" better than tokens (plain-words rule). It hides price changes behind a credit rate we control. |
| Subscription with an included allowance + top-ups | Allowance = monthly money cap | Predictable for schools. The heavy-user risk is bounded by the caps. |

ESTIMATE: credits or a subscription priced per **question authored** fits teachers better and sits further from "reselling API access" than a per-token markup, because the product sold is the authoring service, not model access. Still LAWYER. Price changes from providers flow through `model_prices` and the credit rate. Currency: providers bill in USD (Anthropic: "All payments are in USD"); EU VAT and exchange are payment topics, out of scope.

### 3.6 Fraud and abuse (free tier especially)

- **Identity friction we already have:** login is through GitHub (D7). GitHub's "get the authenticated user" returns `created_at` and `two_factor_authentication`. Use them as signals, e.g. a free allowance only for accounts older than N days, or a smaller one otherwise (the thresholds are a product choice). One free allowance per GitHub account id, not per email.
- **Small, capped free tier:** a money cap per day and in total, at most 1 concurrent run, cheaper models only (e.g. Haiku 4.5 at $1/$5) for free users, and no Opus.
- **Opaque per-user ids to providers:** Anthropic `metadata.user_id` and OpenRouter `user`, so the provider's abuse systems can block one end user rather than our whole account. Anthropic Commercial Terms D.5: "Customer is responsible for all activity under its account". OpenRouter 5.2: "You will be responsible for all acts and omissions of your Authorized Users". **One abusive user can endanger the whole provider account.** So: a suspend-user switch, our own ToS with an acceptable-use clause that mirrors the providers', and a way to see per-user volume spikes.
- **Separate provider accounts or workspaces for free vs paid traffic**, so free-tier abuse can't eat paid users' rate limits. Anthropic has workspaces, and its Rate Limits API reads "your organization and its workspaces"; whether limits can be **set** per workspace through the API is UNVERIFIED.
- **Token-burning through uploads (D9).** An uploaded file can be huge, or contain prompt injection that makes agents loop. Cap upload size and the tokens taken from uploads per call, and rely on the per-run money cap.
- **BYOK fingerprint.** HMAC the key (2.2) to spot one key pasted into many accounts, a sign of key sharing or of a stolen key.
- **Card-testing and chargeback fraud** belong to the payments layer, out of scope.

### 3.7 Provider terms (quotes; what needs a lawyer)

**Anthropic Commercial Terms** (effective 17 June 2025, per the page):
- A.1: "Subject to these Terms, Anthropic gives Customer permission to use the Services, including to power products and services Customer makes available to its own customers and end users ("Users")."
- D.4: "Customer may not and must not attempt to (a) access the Services to build a competing product or service, including to train competing AI models or resell the Services except as expressly approved by Anthropic; (b) reverse engineer or duplicate the Services; or (c) support any third party's attempt at any of the conduct restricted in this sentence."
- D.5: "Customer is responsible for all activity under its account. Customer will promptly notify Anthropic if Customer believes the account it uses to access the Services has been compromised…"
- D.3 (as summarised by the fetch tool, not a full quote): the customer must tell its Users that factual statements in Outputs should be checked independently. **UI implication:** a short notice that the AI drafts and the teacher checks.

**Anthropic Usage Policy** (effective 15 September 2025):
- "All consumer-facing chatbots, including any external-facing or interactive AI agent, must disclose to users that they are interacting with AI rather than a human." Our chat already names agents. Make "AI" explicit.
- High-risk use cases require human-in-the-loop and disclosure. The list includes "Academic testing, accreditation and admissions: Use cases related to standardized testing companies that administer school admissions (including evaluating, scoring or ranking prospective students), language proficiency, or professional certification exams; agencies that evaluate and certify educational institutions". ESTIMATE: teachers authoring course quizzes that they review themselves are probably outside this definition, and the teacher-in-the-loop exists anyway. But a customer who is a certification body could fall inside it. LAWYER.

**OpenRouter Terms** (last updated 31 August 2026):
- 7: "BY USING THE SERVICE, YOU AGREE NOT TO: … (4) access the Site or Service for purposes of reselling API access to Models or otherwise developing a competing service;"
- 5.2: "You will require that all of your Authorized Users and customers access and use the Service and Models only in accordance with this Agreement, any documentation provided by OpenRouter on the Site and Service, and the applicable Model Terms. You will be responsible for all acts and omissions of your Authorized Users, including any violation of applicable Model Terms."
- 3.2 (from the fetch summary): "You are responsible for all activity and charges under its account or API Credentials".
- 4.4: "Credits are non-transferable".
- Note that OpenRouter's own docs advertise per-customer keys for SaaS apps (3.1). That suggests embedding is expected, but the docs don't override the terms. LAWYER, and possibly a written confirmation from OpenRouter.
- 5.1 also passes through each **model maker's terms** (e.g. Qwen, GLM, DeepSeek licences) to us and to our users.

**xAI Enterprise Terms:** the page returned HTTP 403 to my fetcher. A search summary says customers may offer xAI inside "Bundled Services" to end users, may not "lease the service or … develop or run any service similar to or competitive with any xAI service", and remain liable for end users. **UNVERIFIED**: read the page directly.

**Supported regions (offering worldwide).** Anthropic's supported-countries page lists where the API is offered, and "reserves the right to not provide its products or services to entities whose majority direct or indirect ownership is attributable to nations other than those listed". It says **nothing** about a customer's end users located elsewhere (Fact, doc: absence). For a worldwide metered product, can a teacher in an unsupported country use Claude through us? LAWYER, and possibly geo-gating metered Claude while offering BYOK or other providers there.

**What BYOK changes:** each user has their own contract with each provider, so resale, end-user region and per-account responsibility mostly sit with the user. Our ToS still needs an acceptable-use clause. Our data processing (the keys, and the prompts we send on the user's behalf) still needs a privacy notice (GDPR; LAWYER).

---

## 4. BYOK vs metered: options and recommendation

| | **BYOK only** | **Metered, direct provider accounts + our ledger** | **Metered through OpenRouter, a key per user** |
|---|---|---|---|
| Who pays the provider | The user | Us | Us (OpenRouter credits) |
| Model-agnostic? | Yes, once every provider takes per-user keys (2.7) | Yes, but one contract per provider | Yes, one contract for many makers (the registry already routes four models through it, `model_registry.py:279-317`) |
| Hard stop | The user's own provider limits | Ours only (reservation) | Ours **plus** OpenRouter's per-key `limit` |
| Exact cost per call | Not our concern (we still log it for the user) | Anthropic: computed; xAI: reported | Reported (`usage.cost`) |
| Prompt caching control | Full | Full (1-hour TTL setting, `agent_settings.py:180-186`) | UNVERIFIED whether Anthropic `cache_control` and the 1h TTL pass through unchanged |
| Data path | User → us → provider | Same | User → us → OpenRouter → provider (one more processor to disclose) |
| Terms risk | Lowest | D.4 "resell" question (LAWYER) | 7(4) "reselling API access" (LAWYER) |
| Onboarding friction | High: a teacher must open a provider account and paste a key | None | None |
| Build effort (ESTIMATE) | Section 2 | Section 2's plumbing + ledger + reservation + price table | The same + management-key calls |

**Recommendation (ESTIMATE, for Michele to decide):**

1. **Build BYOK first, for every provider at once.** It closes the Anthropic-only gap (finding 1) and has the lowest legal risk. Keep the hosted mode fail-closed.
2. **Build the ledger and the per-request budget hook in the same step, even for BYOK.** BYOK users get a per-question cost history (outside runs). The metered option then becomes a pricing switch, not a rewrite.
3. **For the metered option, start with a direct Anthropic organisation account plus our ledger.** Keep the OpenRouter per-user key as the **second** metered path for non-Claude models and as a provider-side backstop. Do both only after the LAWYER items in 3.7 are answered.
4. **Never mix the two in one run.** A run is either all user keys or all platform keys (`key_owner` on each ledger row), so a user's key can never pay for platform traffic or the reverse. ESTIMATE: allowing "metered for Claude, own key for Grok" would complicate the reservation and the UI. Leave it for later.

---

## 5. Build order (smallest first; each step testable without a paid call)

1. Fix `pricing.py`'s Sonnet 5 price and move to per-model cache-read rates (5 columns). Update `tests/` in the same change (CLAUDE.md rule).
2. Add the `Secret` type and `repr=False` on `Session` key fields. Add a fingerprint-based client-cache key (`openai_backend.py:344`). Add the scrubber regex and a test that no key string reaches events or logs.
3. `Session.provider_keys`, routed to both backends. Add a hosted fail-closed switch (`session.py:188-203`, `backend.py:653-660`, `openai_backend.py:317`, `backend_router.py:79-84`, `api_keys.py:41-58`).
4. `KeyWrapper` (a local master key first, then KMS), the `provider_credentials` table, and write-only endpoints plus "Test this key".
5. The `usage_events` ledger per request (`backend.py:909-914` → per-request rows; `backend_router.py:147-173`), fail-closed in metered mode. Capture `cost_in_usd_ticks` and `usage.cost` in `_map_usage` (`openai_backend.py:170-200`).
6. The reservation hook beside `check_stop()`, with per-run, per-user and global caps and concurrency limits.
7. The metered path: the platform's provider accounts, a free-tier policy, reconciliation jobs, OpenRouter per-user keys.

---

## 6. Open questions for Michele

1. **BYOK only at launch, or BYOK + metered?** The legal answer (3.7) may decide this.
2. **Which cloud and region for the KMS** (follows the hosting choice made elsewhere)? Any reason to prefer an EU-owned provider (Scaleway, OVHcloud) over AWS or Google?
3. **The "no running cost display for now" rule:** may the app show (a) a per-question cost after a run ends, (b) "remaining allowance" in Settings, (c) a warning **before** starting when the allowance is low? A hard stop with no warning would surprise teachers.
4. **Free tier:** do we offer one at all? If yes, which models (cheap only?) and how much?
5. **A pricing unit people understand:** per question, credits, or a monthly plan? (Payments are out of scope, but the ledger's unit follows from it.)
6. **"Any OpenAI-compatible endpoint" with a URL the user types:** do we allow it (SSRF work, 2.5), or only the fixed registry (`agent_settings.py:133-152`)?
7. **Paying a lawyer** for the 3.7 questions, and asking Anthropic and OpenRouter in writing whether the planned charging model is permitted.

---

## 7. Flags (problems with decided items, and risks to the standing rules)

- **D8 as worded is fine, but "Anthropic first" would weaken model-agnosticism.** The code's per-user path is Anthropic-only (finding 1). Do all providers in one step.
- **D8 + "any OpenAI-compatible endpoint" = SSRF**, if users can supply base URLs (2.5).
- **The metered option may need a different contract**, or written approval, from Anthropic (D.4) and OpenRouter (7(4)). Not a code problem, but a launch blocker for that option.
- **The repo's cost figures for Sonnet 5 are 50% high since 2026-09-01** (`pricing.py:51`). This affects every cost report Michele has read since then.
- **Fail-open defaults** (`session.py:188-203`, `backend.py:653-660`, `pipeline_usage_log.py:111-130`) are right for the terminal and wrong for a paid service. A hosted switch is needed.
- **Rule "no running cost during a run"** is compatible with metering, but quota UX needs Michele's ruling (open question 3).

---

## 8. UNVERIFIED list

1. Whether `GET /v1/models` (Anthropic) and `GET /v1/api-key` (xAI) are free. The pages don't say; no tokens are involved.
2. The exact wording that OpenRouter's `GET /api/v1/key` "doesn't consume credits" (from the fetch tool's summary).
3. The OpenRouter Terms item numbering beyond 7(4): two fetches of the same page gave different text for 7(14). Only 7(4), 5.1, 5.2 and 4.4 were consistent across fetches.
4. The xAI Enterprise Terms text (403 on fetch; search summary only).
5. Whether xAI's Management API offers usage or billing endpoints, and whether its keys can carry a **money** limit.
6. Whether Anthropic Console spend limits exist and can be set for API organisations, and whether workspace rate limits are settable through the API.
7. Whether Anthropic bills tokens generated before a client aborts a stream (ESTIMATE: yes).
8. Whether OpenRouter passes Anthropic `cache_control` and the 1-hour TTL through unchanged.
9. The OpenRouter BYOK fee: the fetch summary said "5% of what the same model/provider would cost normally on OpenRouter", with a free allowance it gave as "$25,000 per month" for pay-as-you-go. That figure looks odd; re-read the page.
10. Key formats used in the scrubber regex (`sk-ant-`, `xai-`, `sk-or-v1-`). Check them against real keys.
11. Whether provider SDKs or servers echo a partly masked key in auth-error messages, and whether SDK debug logging redacts headers.
12. Pricing for Google Cloud KMS, Azure Key Vault, Scaleway Key Manager and OVHcloud KMS. Only AWS pricing was read. Scaleway Key Manager's API path is `v1alpha1` in its schema URL, so its maturity status should be checked.
13. DeepSeek's key-test call and its usage/cost reporting (not researched).
14. HashiCorp Vault / OpenBao Transit (option C): not researched.
15. KMS decrypt latency per call (relevant only if decrypting per call).
16. Anthropic AUP "Academic testing" scope for teacher-authored quizzes (LAWYER).
17. End users in regions Anthropic doesn't support, using a metered product (LAWYER).

---

## 9. Sources (all accessed 2026-10-03)

Anthropic / Claude
- Commercial Terms of Service, effective 17 June 2025: https://www.anthropic.com/legal/commercial-terms
- Usage Policy, effective 15 September 2025: https://www.anthropic.com/legal/aup
- Supported countries (no date shown): https://www.anthropic.com/supported-countries
- Pricing (no date shown; Sonnet 5 footnote about 2026-09-01): https://platform.claude.com/docs/en/about-claude/pricing
- Usage and Cost API: https://platform.claude.com/docs/en/build-with-claude/usage-cost-api (redirects to /manage-claude/usage-cost-api)
- Admin API (FAQ "Can I create new API keys through the Admin API?"): https://platform.claude.com/docs/en/manage-claude/admin-api
- List Models: https://platform.claude.com/docs/en/api/models/list
- Token counting ("free to use"): https://platform.claude.com/docs/en/build-with-claude/token-counting
- Messages create (`metadata.user_id`): https://platform.claude.com/docs/en/api/messages/create

xAI
- REST reference, account endpoints (`GET /v1/api-key`): https://docs.x.ai/developers/rest-api-reference/inference/other
- API reference (usage, `cost_in_usd_ticks`): https://docs.x.ai/docs/api-reference
- Cost tracking (1 USD = 10^10 ticks, from search result): https://docs.x.ai/developers/cost-tracking
- Management API guide (keys with qps/qpm/tpm): https://docs.x.ai/developers/management-api-guide
- Enterprise Terms (fetch blocked, 403): https://x.ai/legal/terms-of-service-enterprise

OpenRouter
- Terms of Service, last updated 31 August 2026: https://openrouter.ai/terms
- Usage accounting: https://openrouter.ai/docs/guides/administration/usage-accounting
- Management (provisioning) API keys: https://openrouter.ai/docs/guides/overview/auth/management-api-keys.md
- Key status / limits (`GET /api/v1/key`): https://openrouter.ai/docs/api/reference/limits
- User tracking (`user`): https://openrouter.ai/docs/use-cases/user-tracking
- BYOK: https://openrouter.ai/docs/guides/overview/auth/byok

Cryptography and key management
- cryptography AEAD (AESGCM): https://cryptography.io/en/latest/hazmat/primitives/aead/
- cryptography Fernet / MultiFernet: https://cryptography.io/en/latest/fernet/
- NIST SP 800-38D (GCM), §8.3 random-IV limit (via search result): https://nvlpubs.nist.gov/nistpubs/legacy/sp/nistspecialpublication800-38d.pdf
- OWASP Cryptographic Storage Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html
- AWS KMS cryptography essentials (envelope encryption, HSMs): https://docs.aws.amazon.com/kms/latest/developerguide/kms-cryptography.html
- AWS KMS pricing: https://aws.amazon.com/kms/pricing/
- Google Cloud KMS locations, last updated 2026-09-30: https://docs.cloud.google.com/kms/docs/locations
- Scaleway Key Manager concepts, validated 23 October 2025: https://www.scaleway.com/en/docs/key-manager/concepts.md ; DEKs: https://www.scaleway.com/en/docs/key-manager/how-to/create-manage-dek/
- OVHcloud KMS usage (data key API, from search result): https://docs.ovhcloud.com/en/guides/manage-and-operate/kms/kms-usage

Logging and error reporting
- Sentry Python, sensitive data: https://docs.sentry.io/platforms/python/data-management/sensitive-data/
- Sentry Python scrubber source (DEFAULT_DENYLIST, exact match, `recursive`): https://raw.githubusercontent.com/getsentry/sentry-python/master/sentry_sdk/scrubber.py
- Python `subprocess` (`env` replaces inheritance): https://docs.python.org/3/library/subprocess.html

GitHub
- REST "Get the authenticated user" (`created_at`, `two_factor_authentication`): https://docs.github.com/en/rest/users/users?apiVersion=2022-11-28#get-the-authenticated-user
