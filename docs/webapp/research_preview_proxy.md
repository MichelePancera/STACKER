# The STACK preview proxy (D10): research and design

Written 2026-10-03 for the web-app plan. Read-only: no repo file was changed, no model API was called, the pipeline was not run. I ran a few read-only `docker exec` commands against the local STACK-API containers (free, local) and read upstream source code on GitHub.

How to read the claims:
- **[Sn]** points to a source in section 8 (URL, accessed 2026-10-03).
- `file:line` is a code claim in this repo (master, 460e403) or, where named, in an upstream repo.
- **Measured** means I (or `ground_content.md`) ran it today on Michele's machine.
- **ESTIMATE** means reasoned, not measured.
- **UNVERIFIED** means I could not check it. Section 7 lists all of them.

---

## 0. Bottom line

1. **The STACK-API is safe to put behind a proxy and to replicate.** The upstream README calls it "a stateless REST-API" that depends only on an HTTP-reachable Maxima [S2]. Each Maxima evaluation runs in a freshly forked process that is killed afterwards [S5]. The one exception is **plot images**: they are written to the disk of the STACK-API (PHP) container that handled the render, and served later from `/plots/` on that same container [S2][S6].
2. **Overload means "slow", not "error", at the Maxima level.** This answers an open question in `ground_content.md` §2.8. goemaxima starts its timeout clock only *after* a request has got a Maxima process from the queue (`src/web/web.go`, `handler` then `Respond` [S6]). Queue wait is not counted. STACK's PHP connector sets no curl total timeout (`stack/cas/connector.server.class.php:44-53` [S7]), and Apache's `Timeout` in the image is 300 s (measured). So under overload, requests just wait for minutes. **Our proxy has to bound the wait.** Nothing upstream does it.
3. **Recommended shape: "prepare once, then refer by hash"** (option B, §2.1). The browser never sends question XML on every keystroke. A `prepare` call does the following on our server, once per draft:
   - parse the XML safely,
   - insert the preview seed and rename the language blocks, as `ui/interactive_preview.py:218-313` does today,
   - store the result under its SHA-256.

   After that, render, validate and grade send only `{preview_id, seed, answers}`. This gives a natural cache key, small request bodies, and one place for all the fixes the preview needs today.
4. **Limit how many requests run at once, not only how many arrive per minute.** The scarce resource is Maxima processes: at most 32 per goemaxima container [S4]. Use:
   - a **global in-flight cap** sized to the Maxima pool,
   - a **short queue wait** (a few seconds), then a plain "busy" reply,
   - a **per-user in-flight cap** (2-3),
   - a **per-user token bucket** for request rate.

   No off-the-shelf FastAPI library does in-flight caps (§2.6). Phase 1 can be in-process. Phase 2 moves to Redis, because the agent workers' `/test` calls share the same Maxima pool.
5. **A real security issue that D10 alone does not cover.** The render reply is HTML written by a teacher. If it is shown in the main app's page (same origin as the login cookie), a question shared through a bank can run script as whoever previews it. **Recommendation:** serve the preview from a separate, sandboxed origin (§2.9). That is still "through our server", so D10 stands, but the shape matters. See flag F1.
6. **Serve every asset ourselves**, pinned to the STACK image version:
   - MathJax **2.7.9**, the last v2 release, from npm (Apache-2.0) [S15]. The vendored `stackjsvle.js` needs the v2 API (`ui/interactive_preview.py:42-52`).
   - Bootstrap.
   - The STACK-JS iframe scripts (JSXGraph and friends). These must keep `Access-Control-Allow-Origin: *`, because they are ES modules loaded from an opaque-origin sandboxed iframe [S8][S9].
7. **Language:** upstream added a `lang` field in the request body on 2026-07-10 ("nrw10 - Add language option to requests", [S3]). Our image `2026042200-latest` predates it, which explains why `ground_content.md` §2.7 measured that a body `lang` does nothing. Until we move to an image that has it, the proxy must send its own fixed `Accept-Language` and never forward the browser's.
8. **Throughput:** I found **no published throughput figure** for STACK-API or goemaxima (§1.5). The only numbers are Michele's dev machine (`ground_content.md` §2.4): about 145 trivial renders/s, and about 7 heavy (Parsons) renders/s, on 20 CPUs. A load test on the production host type is a launch prerequisite.

---

## 1. What the STACK-API is (findings)

### 1.1 Routes and statelessness

| Fact | Source |
|---|---|
| "a stateless REST-API with five distinct routes, which all expect and produce `application/json`": `POST /render`, `/grade`, `/validate`, `/download`, `/test`. | [S2] |
| Request fields: render takes `questionDefinition`, `seed`, `lang`, `renderInputs`, `fullRender`, `readOnly`. grade takes `questionDefinition`, `seed`, `lang`, `answers`. validate takes `questionDefinition`, `inputName`, `lang`, `answers`. download takes `questionDefinition`, `seed`, `filename`, `fileid`. test takes `questionDefinition`, `lang`. | [S2] (README on master) |
| "If a question uses randomization, it has to contain deployed variants." | [S2] |
| Plots: "The images can be downloaded under the url `/plots/<filename>.<type>`"; the reply maps generated names to random filenames in `questionassets` / `gradingassets`. | [S2] |
| The running image also has `POST /diff` and redirects any GET to `sample.php`. | `ground_content.md` §2.1 (measured) |
| The official docs page says only: "The API provides a basic, stateless, interface to STACK questions", "designed to be deployed using Docker", images on Docker Hub `stackmaths`. It says nothing on scaling, security or performance. | [S1] |

### 1.2 Process model

- **The API tier** is PHP 8.4 under Apache. Measured in our running container:
  - MPM is **prefork**, `MaxRequestWorkers 150`, `StartServers 5`, `Timeout 300`.
  - PHP `memory_limit` is 128M. This was read with the PHP CLI, so it is UNVERIFIED for the Apache SAPI.
  - The upstream Dockerfile builds from `php:8.4-apache-bookworm` and enables opcache in the production target [S10].
- **The Maxima tier is goemaxima**, a Go HTTP server in front of Maxima [S4][S5]. How it works [S5]:
  - It keeps a queue of Maxima processes, forked from a "mother" process (about 10× faster than starting Maxima fresh).
  - Each process runs as its own Unix user, `maxima-%d`.
  - A request takes one process from the queue. When it finishes or times out, "all leftover process with the process' username are kill-9'd and temporary files/pipes deleted".
  - So **every CAS call is self-contained**, with no state between calls. That makes goemaxima safe behind a plain load balancer.
- **goemaxima settings** [S4]:
  - `GOEMAXIMA_NUSER`: "the number of processes that can run at the same time. The maximum number is 32".
  - `GOEMAXIMA_QUEUE_LEN`: "the target number of processes that are idle and ready to accept a request. The default is 3". Our compose file sets 32 (`stack-api/docker-compose.yml:13`).
- **How STACK calls Maxima:** STACK's connector POSTs `timeout=castimeout*1000` (milliseconds) to the Maxima URL (`stack/cas/connector.server.class.php:44` [S7]). So `castimeout = 10` (the API's config sample [S11], and ours, measured: `/srv/stack/api/config.php:58`) means **10 s per CAS call**. This closes the "UNVERIFIED that it is seconds" in `ground_content.md`.
- **UNVERIFIED:** how many sequential CAS calls one `/render` makes. If more than one, a render's total CAS time can exceed 10 s.

### 1.3 Time limits

- **goemaxima** reads the timeout from the request, defaulting to a 400 error if it is missing. It caps it at 30,000 ms. When a process runs over, it returns `416 - timeout` [S5][S6].
- **The clock starts after the queue wait.** In `handler`, `proc := <-queue` blocks until a process is free. Only then does `Respond()` start `time.After(Timeout+10ms)` [S6]. Waiting for a process is therefore **not** counted against `castimeout`.
- **STACK's curl call** sets `CURLOPT_POST`, `POSTFIELDS`, `RETURNTRANSFER`, `HTTPAUTH`, and no `CURLOPT_TIMEOUT` or `CONNECTTIMEOUT` [S7]. A PHP worker waits as long as goemaxima's queue makes it wait. Apache cuts it off at 300 s (measured).
- **What this means:** under overload, latency grows without bound up to about 5 minutes; it does not turn into errors. That fits the measured burst in `ground_content.md` §2.4: 64 heavy renders all returned 200, the slowest in 8.7 s. **The proxy is the only place a sane deadline can live.**

### 1.4 Memory

| Item | Value | Source |
|---|---|---|
| goemaxima memory | "around 50MB when idle and can quickly spike to 250MB on heavy use" | [S4] |
| goemaxima Helm defaults | `resources.limits.memory: 512Mi`, `requests: cpu 1000m, memory 256Mi`, `tmpfsSizeLimit: 128Mi` | [S12] |
| Our maxima container | 61-75 MiB, 75-88 PIDs | `ground_content.md` §2.4 (measured) |
| Our stack (PHP) container | 19.5 MiB idle, **602.6 MiB / 54 PIDs after bursts** | `ground_content.md` §2.4 (measured) |
| PHP per request | `memory_limit` 128M (CLI reading) | measured; UNVERIFIED for Apache SAPI |
| ESTIMATE, worst case for the PHP tier | 150 workers × 128 MB = about 19 GB if every prefork worker hit the PHP limit at once. Unrealistic, but it is why the proxy, not Apache, should cap in-flight requests. | ESTIMATE |

### 1.5 Concurrency and throughput: published figures

- **No published figures found.** I searched for goemaxima and STACK-API load tests. The one relevant thread, moodle.org "Load tests for STACK / goemaxima" [S13], returned HTTP 403 to my fetch. The search snippet only says the Moodle `qtype_stack_cas_cache` table "makes a good load test". goemaxima's README gives start-up latency ("a few milliseconds") and memory, but no requests per second [S4].
- **The only numbers we have are Michele's dev machine** (`ground_content.md` §2.4: Docker Desktop, 20 CPUs, 15.5 GB, client on the same host):
  - single requests: render 63-72 ms (simple), **1,351 ms** (Parsons + multilang); validate 66 ms; grade 108 ms; test 188-604 ms;
  - ×128 simple renders in 0.85-0.89 s, about **145/s** (ESTIMATE from that burst);
  - ×64 heavy renders in 8.8 s, about **7.3/s** (ESTIMATE from that burst).
- **Treat all of these as UNVERIFIED for production** (other CPU type, CPU limits, network hop, other question mix).

### 1.6 Scaling: several containers behind a load balancer

- **The Maxima tier scales out cleanly.** goemaxima ships a Helm chart "that automatically adds goemaxima instances on high load" [S12]:
  - `replicaCount: 3`, `scaleMin: 3`, `scaleMax: 32`, `scalePercentage: 40`;
  - the template is a `HorizontalPodAutoscaler` with `targetCPUUtilizationPercentage: {{ .Values.scalePercentage }}`;
  - it uses a ClusterIP Service on port 80 → 8080, so many replicas sit behind one address.

  STACK's `MAXIMA_URL` points at that one address [S2]. Each CAS call is stateless (§1.2), so per-call balancing is fine.
- **The PHP tier is cheap, but it holds plots.** goemaxima returns plots inside a zip with the `OUTPUT` (`WriteResponseWithPlots` [S6]). STACK then writes them under `/var/data/api/stack/plots` in the **PHP container**, which Apache serves at `/plots/` (`ground_content.md` §2.1). With two or more PHP replicas behind a load balancer, a later `GET /plots/x.png` can land on a replica that doesn't have the file. Three fixes:
  - (a) **the proxy fetches the plots straight after the render, from the same upstream connection target, and keeps them itself** (recommended; it also solves caching and cleanup);
  - (b) a shared volume for `plots/` across PHP replicas;
  - (c) sticky routing.
- **Plots pile up.** There is no cleanup job upstream: `startcron` only renews certificates [S14]. Measured: 531 files in our container. Fix (a) lets us recreate the PHP containers freely, or put a tmpfs on `plots/` with a cron sweep.
- **Recommended topology:** a small, fixed PHP tier (1-2 replicas) and an autoscaled goemaxima tier.

  ESTIMATE, to be load-tested: phase 1 is 1 PHP container plus 1-2 goemaxima containers at `NUSER=32` on a 4-8 vCPU host. Phase 2 is the Helm chart's autoscaler on Kubernetes, or the same idea with a managed container service. **UNVERIFIED:** whether one PHP container (150 prefork workers) bottlenecks before 2+ goemaxima replicas do.

### 1.7 Versions and language

- **Image tags** (Docker Hub API [S16][S17], accessed 2026-10-03):

  | Image | Ours | Newest |
  |---|---|---|
  | `stackmaths/stackapi` | `2026042200-latest` (2026-05-19) | **`2026062900-latest` (updated 2026-08-06)** |
  | `mathinstitut/goemaxima` | `2026042200-latest` | **`2026080600-latest` (2026-08-25)** |

- **The `lang` body field** was added on master on 2026-07-10 [S3]. README: "To control which language is selected … include the `lang` property in the JSON request body. If not present, the `Accept-Language` HTTP header is parsed as before" [S2].
  - **UNVERIFIED** whether `2026062900-latest` contains it. That tag's base version predates the commit, but the image was rebuilt on 2026-08-06.
  - Test before relying on it: send `{"lang":"de"}` with no `Accept-Language` and see whether the messages come back in German.
- **Supported languages are still English and German only** [S2]. To add more, the production Dockerfile installs language packs **at image build time** for whatever `supportedlanguages` lists (`api/docker/files/installlanguages.php` [S10]). That download is from moodle.org's packaging server, not a user's Moodle, and it happens at build, not at runtime. It doesn't touch the "no network call to Moodle" rule (agrees with `ground_content.md` §2.6).

### 1.8 STACK-JS assets (JSXGraph, Parsons, ...)

- **How they're served:** `api/public/cors.php` serves files from `corsscripts/` with `Access-Control-Allow-Origin: *` and `Cache-Control: public, max-age=31104000, immutable`, and answers `OPTIONS` [S8]. The upstream README explains the reason: "default Moodle server configs do not provide headers suitable for loading these into fully sandboxed IFRAMEs" [S9].
- **Why the CORS header matters:** `stackjsiframe.js` is an ES module (`export const stack_js`, `export default` [S9]). A module script loaded from a sandboxed `srcdoc` iframe without `allow-same-origin` has an opaque origin, so the response needs CORS. Our vendored iframe uses exactly that sandbox (`ui/preview_assets/stackjsvle.js:610-649`, per `ground_content.md` §2.2).
- **No `fetch(`, `XMLHttpRequest` or dynamic `import(`** in `stackjsiframe.js`, `stackjsxgraph.js`, `stacksortable.js`, `stackgeogebra.js` or `stackmplite.js` on master [S9]. Checked by grep. This partly answers `ground_content.md` §2.8: the iframe only loads `<script>`/`<link>` assets. **UNVERIFIED** for the exact files inside our pinned image.
- **GeoGebra:** `geogebracore.js` references `https://www.geogebra.org/...` URLs [S9]. **UNVERIFIED** whether a `[[geogebra]]` block loads code from geogebra.org at runtime. If it does, our CSP must allow it, or GeoGebra questions won't preview.
- **Versions on npm** [S15]: MathJax latest 4.1.3, last v2 is **2.7.9** (2020-08-25, Apache-2.0); JSXGraph 1.13.3 (2026-09-07, MIT OR LGPL-3.0); Bootstrap 5.3.8. STACK bundles its own JSXGraph build in `corsscripts/`. Serve **that** copy, not npm's, so it matches `stackjsxgraph.js`.

### 1.9 Health and metrics

- **goemaxima** has a health check: `?health=1` runs a built-in command with a 1 s timeout (`handler` [S6]). It also exposes Prometheus metrics at `/metrics` [S4], including `maxima_timeout_response` and a queue-length gauge [S6].
- **The STACK-API has no health route.** GET redirects to `sample.php` (`ground_content.md` §2.1). The cheapest real probe is `POST /render` of `minimal_valid_question.xml`, about 63 ms (measured).

---

## 2. Design of the proxy (FastAPI)

### 2.1 Overall shape: three options

| | A. Transparent pass-through | **B. Prepare once, refer by hash (recommended)** | C. Server-side render, no browser STACK calls |
|---|---|---|---|
| What the browser sends | The full `questionDefinition` on every render/validate/grade, as `stackapicalls.js:29-44` builds it today | `POST /api/preview/prepare {xml or draft ref}` → `{preview_id, seeds, languages, title}`; then `{preview_id, seed, answers, inputName}` | Answers only. The server renders HTML and the browser shows it. |
| Body size per keystroke-validate | median 12.5 KB, p95 38 KB, max 104 KB of XML (measured: 638 bank XML files under `question-banks/`) | a few hundred bytes | small |
| Cache key | must hash the XML on every call | `preview_id` *is* the hash | same as B |
| Where today's fixes live (XML pre-parse, deployed seed, `[[lang]]` rename, fixed `Accept-Language`) | Repeated per call, or trusted to the browser | Once, in `prepare`, on the server | Server |
| Upstream JS changes | Only `apiUrl` | `collectData` sends `preview_id` instead of the XML (a fourth deliberate edit to the vendored file, or a rewrite in React) | Large: STACK-JS iframes and input widgets are built client-side today |
| Abuse surface | Any logged-in user can POST arbitrary Maxima code at full rate | Arbitrary code only through `prepare`, which can be limited separately and more strictly | Same as B |
| Recommendation | Acceptable stopgap for the first internal build | **Do this** | Not worth it: fights the STACK-JS design |

**Why B:**
- Validate fires 1 s after every typing pause (`stackapicalls.js:159`).
- The question doesn't change while a student-view preview is being typed into.
- Re-uploading and re-hashing 12-104 KB of XML per keystroke buys nothing.
- B also gives one choke point for the four "the proxy must" items in `ground_content.md` §2.5.

**How `prepare` works:**
1. It takes **either** raw XML (the human editor's unsaved draft, the "Your unsaved edit" badge) **or** a reference (bank + path + version, or a session draft), which the server resolves itself.
2. It stores the prepared XML in the cache (§2.8), keyed by `sha256(prepared_xml)`, scoped to the workspace.
3. If a later call names a `preview_id` the cache no longer has, the reply is `410 Gone`. The client re-prepares transparently.

### 2.2 Route table

All routes live under `/api/preview/…`. With the sandbox origin from §2.9, they are served on that origin.

| Our route | Upstream | Who calls it | Auth | Body limit | Rate / in-flight | Proxy timeout | Cache |
|---|---|---|---|---|---|---|---|
| `POST prepare` | none (pure Python), then an optional warm-up `/render` of the chosen seed | Browser, when a question or draft is put on screen | Logged in, plus access to the bank/draft if a reference is given | **1 MiB**: 10× the largest measured bank file; images may be embedded base64 | 30/min per user, burst 10 | n/a (parse only) | Writes the prepared XML |
| `POST render` | `/render` | Browser | Logged in or preview token (§2.4) | 4 KiB | Token bucket 1/s, burst 10; cache hits are free | 30 s (§2.7) | **Yes**, plus plots |
| `POST validate` | `/validate` | Browser | same | 64 KiB (answers only) | 2/s, burst 10 | 10 s | No (low hit rate), but single-flight identical requests |
| `POST grade` | `/grade` | Browser (Submit), server (Technical information, `ui/technical_info.py:57-60`) | same | 64 KiB | 1/s, burst 5 | 30 s | Yes for the teacher-answers grade (Technical information); optional for others |
| `POST download` | `/download` | Browser, only when a question offers a generated file | same | 4 KiB | 10/min | 30 s | Yes (deterministic per seed: UNVERIFIED) |
| `GET plots/{sha256}.{ext}` | none (our cache) | Browser | same + unguessable name | n/a | none | n/a | Served from cache |
| `GET stackjs/{version}/{file}` | none (static files we ship) | Sandboxed iframe | **None.** Public, immutable, `Access-Control-Allow-Origin: *`, allow-list of file names | n/a | Static file server or CDN | n/a | `Cache-Control: public, max-age=31536000, immutable` |
| *(not exposed)* `/test` | `/test` | **Agent run workers only**, server-to-server through `StackApiClient` (`agents/stack_api_client.py:348-382`) | Internal network | n/a | **Its own pool** (§2.10) | 120 s, like `bank_tools/stackcheck.py:53` | No |
| *(not exposed)* `/diff` | n/a | nobody | n/a | n/a | n/a | n/a | n/a |

The rate and limit numbers are **starting values (ESTIMATE)**. Tune them from metrics after a load test.

### 2.3 Request flow for render, validate and grade

1. **Auth** (§2.4). Resolve `user_id` and `workspace_id`.
2. **Rate check:** the per-user token bucket for that route. If empty, reply **429** with `Retry-After` [S19].
3. **Look up `preview_id`.** Missing means **410**.
4. **Cache lookup** (render, and grade of teacher answers). A hit returns at once and costs no token.
5. **Single-flight:** if an identical request is already in flight, await it instead of sending a second one.
6. **In-flight caps:** first the per-user cap (2-3), then the global semaphore (§2.6). If the global semaphore isn't free within **3 s** (interactive) → **503** "busy", with `Retry-After: 5`.
7. **Forward** with `httpx.AsyncClient`:
   - body `{questionDefinition: prepared_xml, seed, answers, renderInputs, readOnly, inputName}`;
   - header `Accept-Language: en` (or body `lang` once the image supports it, §1.7);
   - timeouts `connect=2s, write=5s, read=<route timeout>, pool=3s` [S18].
8. **Map the reply** (§2.7). For render and grade, fetch every file named in `questionassets` / `gradingassets` from the same upstream, store it by content hash, and rewrite the names to `/api/preview/plots/<sha>.<ext>`.
9. **Release** both caps, record a metrics sample (route, latency, upstream status, cache hit), and return.

The browser side keeps the existing 1 s debounce and adds an `AbortController`, so a newer validate cancels the older one. **UNVERIFIED:** whether FastAPI cancels the handler when the browser disconnects from a non-streaming request. Don't rely on it. Upstream keeps computing until its own timeout either way (§1.3).

### 2.4 Authentication

- **Every preview route except the static STACK-JS files requires a logged-in user.** Without it, a public `/render` is free Maxima CPU for anyone (`ground_content.md` §2.5).
- With the sandbox origin (§2.9), the preview iframe cannot use the main app's session cookie. The parent page asks `POST /api/preview/token` and gets a **short-lived preview token**:
  - an opaque random string stored server-side, or a signed token;
  - about 15 min, renewable;
  - bound to `user_id`, `workspace_id` and the allowed `preview_id`s;
  - only good for render, validate, grade, download and plots.

  It reaches the iframe by `postMessage` and is sent as an `Authorization: Bearer` header. **It must never appear in a URL**, because URLs leak into logs and `Referer`.
- **The STACK-API itself must be unreachable from outside.** Our compose file publishes `'3080:80'` on all host interfaces (`stack-api/docker-compose.yml:18-19`). In production: no `ports:` at all, internal network only. In development: `127.0.0.1:3080:80`. goemaxima also supports HTTP basic auth (`serveruserpass` in the config [S11], used by the connector [S7]). Worth turning on if the Maxima tier ever runs on a different host.

### 2.5 Request size limits

- **Starlette 1.6.0 (2026-08-08)** added `max_body_size` on `Starlette`, `Router`, `Mount` and `Route`, plus a `RequestBodyLimitMiddleware` for any ASGI app [S20][S21]:
  - it counts real body bytes, not just `Content-Length`;
  - it answers **413 Content Too Large** [S21] (RFC 9110 §15.5.14 [S19]).
- FastAPI 0.142.2 only requires `starlette>=0.46.0` (PyPI metadata, accessed 2026-10-03). So **we must pin `starlette>=1.6`** ourselves. I found no FastAPI release note exposing `max_body_size` on `APIRouter`, so UNVERIFIED that the per-route form works through FastAPI.
- **Safe recipe:**
  - an app-wide `RequestBodyLimitMiddleware(max_body_size=1 MiB)`;
  - per-route checks for the small routes, either through a `Mount` with its own limit or a small dependency that reads `Content-Length` and the streamed size.
- **The upstream API has its own ceiling.** PHP `post_max_size` reads 8M with the CLI (UNVERIFIED for the Apache SAPI and for JSON bodies). Ours is far below it, so the API never sees an oversized body.
- **The XML parser** (in `prepare`):
  - Python's docs say Expat below **2.7.2** "may be vulnerable to the 'billion laughs', 'quadratic blowup' and 'large tokens'" attacks [S22]. The dev machine runs Python 3.14.3 with expat 2.7.3 (measured). **Pin the production image to expat ≥ 2.7.2**, or parse with `defusedxml`.
  - Also reject a DOCTYPE outright: STACK XML never needs one.
  - The repo parses with `xml.etree.ElementTree.fromstring` today (`ui/interactive_preview.py:210`).

### 2.6 Rate limits and in-flight caps

**What we need:**
1. A **per-user request rate**, token bucket per route (§2.2).
2. A **per-user in-flight cap** (2-3), so one user can't hold the whole Maxima pool with heavy renders.
3. A **global in-flight cap** equal to the Maxima capacity we want to give the interactive preview. One PHP request makes CAS calls one after another, so in-flight PHP requests ≈ busy Maxima processes. (ESTIMATE: I didn't verify that a request never uses two at once.)
4. A **bounded queue wait** for (3), then 503.
5. Later, **per-plan quotas** (free vs paid) and **per-IP limits on `prepare`** for abuse.

**Library options:**

| | slowapi 0.1.10 (2026-06-13) | `limits` 5.8.0 directly (2026-02-05) | Hand-rolled (asyncio + Redis Lua) |
|---|---|---|---|
| What it is | "a rate limiting library for Starlette and FastAPI adapted from flask-limiter", wrapping `limits` [S23] | The library under slowapi and Flask-Limiter. Sync and async APIs, storage `async+memory://`, `async+redis://`, memcached, mongodb [S24][S25] | About 60 lines: an in-process token bucket plus `asyncio.Semaphore`; later Redis's own token-bucket Lua pattern [S26] |
| Algorithms | Those of `limits` | Fixed window, moving window, sliding window counter. **No token bucket or GCRA** [S25] | Token bucket (exactly what was asked for) |
| In-flight caps | No | No | Yes (semaphore; in Redis a sorted set of leases) |
| Caveats | Calls itself "alpha quality code" [S23]. The decorator needs an explicit `request` argument; no WebSockets [S23]. Its `redis` extra pins **`redis<4.0.0,>=3.4.1`** (PyPI metadata), while redis-py is at 8.1.0, so it conflicts with any modern Redis client we'd use for caching. | Mature and maintained; a good fit for rate. Async needs `limits[async-redis]`. | Ours to test. The Redis tutorial's script takes `now` from the client and sets no expiry; use `redis.call('TIME')` and `EXPIRE` as its other examples do [S26] |
| Verdict | **Don't use** | **Use for request rate** (sliding window counter is fine; a strict token bucket isn't required) | **Use for in-flight caps** (no library covers them); optionally token bucket too |

**Recommendation:**
- **Phase 1**, a single FastAPI process (one Uvicorn worker):
  - `limits` with `async+memory://` for per-user rate;
  - two `asyncio.Semaphore`s, global and per-user (a dict of small semaphores, evicted when idle);
  - `asyncio.wait_for(sem.acquire(), 3)` for the bounded wait.

  This is correct only while there is exactly one API process. `limits`' memory storage is per process (UNVERIFIED wording; it follows from in-memory storage).
- **Phase 2**, more than one API process or host, or when the agent workers' `/test` traffic must share the budget:
  - Redis: `limits` with `async+redis://` for rate;
  - a Redis lease-based semaphore (a sorted set of `request_id → expiry`, acquired and released by Lua, expired leases swept) for in-flight caps.
  - Redis will probably exist anyway for D11 (events, run registry). UNVERIFIED that the D11 design picks Redis.
- **Belt and braces:** Uvicorn's `--limit-concurrency` returns an immediate **503** above N concurrent connections or tasks, "not queued" [S27]. Set it well above the preview caps. It protects the process, not Maxima.

**Starting numbers (ESTIMATE; tune after the load test):**
- Global interactive cap: **about 24 per 32-process goemaxima container**. The remaining 8 go to agent `/test` (§2.10).
- Per-user in-flight: **3**.
- Per-route rates as in §2.2.

Back-of-envelope: one teacher actively previewing makes about one call every 2-5 s. That is 0.2-0.5 calls/s per teacher. One container's 24 slots at about 100 ms per light call is about 240 calls/s. With heavy questions at about 1.3 s per render, that falls to about 18/s, so the render cache matters (ESTIMATE).

### 2.7 Timeouts and plain errors

**Proxy timeouts** (httpx's four kinds [S18]):

| Kind | Value | Why |
|---|---|---|
| connect | 2 s | The upstream is on the internal network. Failing to connect means it is down. |
| write | 5 s | |
| pool | 3 s | |
| read, `validate` | 10 s | A validate older than the next keystroke is useless. |
| read, `render`/`grade`/`download` | 30 s | Above the 10 s CAS limit, allowing a few CAS calls, and equal to the Python client's 30 s (`agents/stack_api_client.py:309`). |
| read, `/test` (workers) | 120 s | As `bank_tools/stackcheck.py:53`. |

None of these touch Stop: preview calls are separate from agent runs (`run_control.py`).

**Upstream condition → our reply** (the plain words are a draft, for Michele to edit):

| Upstream condition | Status to the browser | Plain words shown to the teacher |
|---|---|---|
| Connection refused, DNS failure, `ConnectTimeout` / `PoolTimeout`, or the circuit breaker is open (below) | **503** + `Retry-After: 30` [S19] | "The maths checker isn't answering right now. Your question is safe. The preview will come back on its own; try again in a minute." |
| Our global queue wait expired (3 s) | **503** + `Retry-After: 5` | "The maths checker is busy right now. Trying again in a few seconds…" (the client retries once by itself) |
| `ReadTimeout` on our side | **504** [S19] | "This question took too long to work out (more than 30 seconds). Something in the question's variables may be very slow, or the checker is overloaded. Try another variant, or run Validate in the editor for details." |
| STACK replies HTTP 500 with `{"message": …}` (a question error, `ground_content.md` §2.3) | **200** with `{"ok": false, "kind": "question_error", "message": …}`. This is not a server failure, and the same-origin proxy can finally read the message. | "STACK found a problem in this question: «message»." (Today's text at `stackapicalls.js:186-201` was written for a blind spot that disappears.) |
| CAS timeout reported inside a STACK reply (goemaxima 416 → STACK error text) | same as above, `kind: "cas_timeout"` | "A calculation in this question ran over STACK's 10-second limit." Shape UNVERIFIED: I didn't trigger a 416 and see how STACK phrases it. |
| Unparseable XML | caught by `prepare` → **422** | "The question's XML can't be read: «parser message, line N»." (Prevents the fake "Default question", `ground_content.md` §2.3.) |
| Our rate limit | **429** + `Retry-After` [S19] | "You're previewing faster than the checker can keep up. Wait a moment." (Rare with the 1 s debounce.) |
| Body too large | **413** | "This question is too large to preview (over 1 MB). Large embedded images are the usual cause." |
| Unknown `preview_id` | **410** | (silent: the client re-prepares) |

**Circuit breaker:**
- After 5 consecutive connect failures or 503s from upstream, fail fast for 15 s with the "isn't answering" reply, instead of piling up waiters.
- A background probe (`POST /render` of the minimal question every 30 s, plus goemaxima `?health=1`) closes the breaker again.
- Export the state to metrics and alert on it.

**PHP's empty-array quirk** (`[]` for `{}`, `agents/stack_api_client.py:61-74`): normalise it in the proxy, so the React client never sees it.

### 2.8 Caching renders

- **Key:** `sha256(prepared_xml) + seed + api_language + renderInputs_prefix + stackapi_image_tag`.
  - The image tag is in the key so an upgrade invalidates everything.
  - The prepared XML already includes the chosen seed and the language rename.
- **Is it safe?** A render is deterministic for a given seed: STACK's whole randomisation model rests on seeds (the README's deployed-variants rule [S2]). One part is UNVERIFIED: random plot **file names** differ between calls. That's why plots are fetched and stored by **content hash** with the reply (§2.3, step 8), so a cached reply never points at a file that may be gone.
- **What to cache:**
  - render replies;
  - the teacher-answers `grade` for Technical information, with key + answers;
  - `download` bodies, if they turn out to be deterministic (UNVERIFIED).
  - **Not** validate: its key includes free text typed by the user, so hits are rare. Single-flight covers duplicates.
- **Errors:** cache question errors for 60 s, so a broken draft isn't re-sent on every keystroke. Never cache timeouts or 503s.
- **Where:**
  - Phase 1: an in-process `TTLCache`, LRU-bounded (e.g. 500 entries, 24 h TTL).
  - Phase 2: Redis with a TTL and an `allkeys-lru` memory policy; plots in Redis (small) or object storage.

  Reply sizes are UNVERIFIED. Measure them on the 21 reference questions before choosing limits.
- **Scope: per workspace, not global.** A global content-addressed cache would share more, but per workspace makes "delete my data" (D11) simple and removes any cross-tenant question about who saw what. The cost is a lower hit rate on shared banks: ESTIMATE, small.
- **Never write prepared XML back to the bank.** Seed forcing and language renaming are preview-only (`ui/interactive_preview.py:242-245`), and the bank stores import-safe XML only.

### 2.9 Serving assets ourselves, and the sandbox origin

**Assets**, all version-pinned and self-hosted. No public CDN at runtime: privacy for users worldwide, and immune to a CDN outage.
- **MathJax 2.7.9** from the npm package `mathjax@2.7.9` (Apache-2.0) [S15]. Today the preview loads 2.7.7 from cdnjs (`ui/interactive_preview.py:46-49`).
  - MathJax's hosting docs now cover only v4 [S28]. v2 is old but is what the vendored `stackjsvle.js` calls (`MathJax.Hub.Queue`, `ui/interactive_preview.py:42-45`).
  - Moving to v3/v4 means patching those calls. Note the STACK-API itself is configured with MathJax 3.2.2 (`ground_content.md` §2.1). Open question Q4.
- **Bootstrap 5.3.x** (today from jsdelivr, `ui/interactive_preview.py:54-57`), or drop it once the React UI styles the preview.
- **STACK-JS iframe files** (`stackjsiframe.min.js`, `stackjsxgraph.min.js`, `jsxgraphcore.min.js`, `jsxgraph.min.css`, `sortable*`, …):
  - copy them **out of the pinned stackapi image at build time** (`/srv/stack/corsscripts/`), under `/stackjs/<image-tag>/`;
  - serve them with `Access-Control-Allow-Origin: *` and an immutable cache, as upstream does [S8];
  - rewrite `/cors.php?name=` to that path wherever `createIframes` does it today (`stackapicalls.js:419-429`).
- **STACK's `styles.css`**, also served by `cors.php` [S8]. TODO.md:55 already notes the preview differs from Moodle partly for lack of it.

**The sandbox origin.** Recommended; this is flag F1.
- **The problem:** the render reply's `questionrender` is teacher-authored HTML, injected into the page today (`stackapicalls.js`, `innerHTML`). In a multi-user product a bank can be shared. If that HTML is injected into the **main app's** DOM, a `<script>` or `onerror=` in a colleague's question runs with the viewer's session: it can call our API as them.
- **UNVERIFIED:** whether the STACK-API sanitises question HTML. I did not test it. Moodle's own trust model treats question authors as trusted, which is not our situation.
- **The fix:** render the student-view preview in an iframe served from a **separate origin** (e.g. `preview.<our-domain>`, ideally a separate registrable domain, like other products' user-content domains). That origin:
  - serves the preview shell page, the preview API routes (§2.2) and the assets (same-origin there);
  - carries no main-app cookies;
  - authenticates with the preview token (§2.4);
  - uses a strict CSP: `script-src 'self'` plus the hashes the shell needs; `frame-src` only for `srcdoc` / `about:`; `connect-src 'self'`; plus `geogebra.org` only if Q5 says so.
- The main app talks to the iframe by `postMessage`, which is what the Streamlit "mailbox" does today through `window.parent` (`ui/interactive_preview.py:520-531`).
- The STACK-JS widgets keep their existing inner `srcdoc` sandbox.
- **Cheaper alternative:** a `sandbox="allow-scripts"` `srcdoc` iframe without `allow-same-origin` inside the main app. Its requests then come from an opaque origin (`Origin: null`), so the API would have to accept `null` origins with a bearer token. That is workable but easy to get wrong. The separate origin is clearer.

### 2.10 Sharing Maxima with the agents

- The agent run workers call `/test` (and `render`/`grade`) through `StackApiClient` (`agents/stack_api_client.py:309-382`), server to server, synchronously, from run threads (`ground_single_user.md` §3).
- The preview and the agents compete for the same Maxima processes. A burst of Author rounds can make every teacher's typing feel stuck, and the reverse.
- **Option 1:** split the global budget. The interactive semaphore gets about 75%, a background semaphore about 25%. Workers acquire the background one, and only workers use it.
  - In phase 1 (separate worker processes), give workers a fixed per-process cap with `threading.BoundedSemaphore`. Make the sum of caps ≤ the background share. This is a static split, fine until Redis.
- **Option 2:** two STACK-API deployments, "interactive" and "batch", each with its own goemaxima pool. Stronger isolation, about 2× the idle footprint (goemaxima idles around 50-75 MB [S4]; measured 61-75 MiB). A good later step if `/test` load grows.
- **Recommendation:** option 1 now, option 2 when metrics show contention.

### 2.11 What changes in the repo (for the build plan; nothing changed now)

- **New `agents/preview_service.py`**, out of `ui/` as `ground_parity.md` items 20-21 propose. It takes `prepared_preview_xml`, `deployed_seeds`, `question_languages`, `with_preview_language`, `question_title` from `ui/interactive_preview.py:194-326`, and a public `technical_info` (`ui/technical_info.py:44-70`; it calls the private `_post("grade")` today, `ui/technical_info.py:57`).
- **`StackApiClient`** gains a public `grade()` and an optional shared `BoundedSemaphore`. It stays sync with `requests` for the workers. The FastAPI proxy uses its own `httpx.AsyncClient`, with one connection pool per process.
- **Vendored `stackapicalls.js`:** `apiUrl` points at the preview origin's `/api/preview`, and `collectData` sends `preview_id`. Or the React rewrite replaces this file; decide in the frontend plan. Both are tracked as "deliberate edits" (`stackapicalls.js:5-12`).
- **`stack-api/docker-compose.yml`:**
  - drop or loopback-bind the published port;
  - add CPU and memory limits (the Helm defaults are a reasonable reference: 1 CPU request, 512Mi limit for goemaxima [S12]);
  - add a tmpfs or sweep for `plots/`;
  - pin the image tags, with an upgrade test that includes the `lang` check (§1.7).

---

## 3. Flags on decided items

- **F1 (D10): the security shape is not settled by "through our server".** Rendering teacher HTML on the app's own origin turns any shared question into a possible stored-XSS vector. The recommended fix (§2.9: a sandbox origin plus a scoped preview token) keeps D10, but adds a second origin and a token flow to the plan. The sanitising behaviour of the STACK-API is UNVERIFIED.
- **F2 (D10): a proxy alone does not bound CPU.** Login and per-minute rate limits still let one user queue heavy renders for minutes (§1.3). The in-flight caps and bounded queue wait (§2.6) are what protect other users. Treat them as part of D10, not as tuning.
- **F3 (D11, "runs survive refresh") and Redis.** Phase 2 rate limits, in-flight leases, the render cache and a shared agent/preview budget all want a shared store. If D11 picks something other than Redis (e.g. Postgres only), the in-flight leases need a Postgres version (advisory locks or a leases table). Not a problem, just a dependency to record.
- **F4 (model-agnostic / repo-agnostic): none weakened.** The proxy touches no model or repo host. A `prepare` by reference resolves a bank through the repo-host interface (D7), not `gh`.
- **F5 ("no network call to Moodle"): holds.** Language packs come from moodle.org's packaging server at **image build time** only (§1.7). GeoGebra may call geogebra.org from the browser (UNVERIFIED). Neither is a user's Moodle.
- **F6 (penalty 0 / import-safe):** the proxy never writes to the bank. The preview-only XML changes (seed, language rename) must stay out of any save path (§2.8).
- **F7 (the vendored JS):** option B needs a fourth deliberate edit to `stackapicalls.js`, or the React rewrite. Upstream (`IDEMSInternational/stack-assistant-ui`) is not ours, so keep the edits marked.

## 4. Recommendation in one paragraph

Build a FastAPI preview router with these parts:
- a `prepare` step that parses and normalises the XML once and stores it under its SHA-256;
- render, validate, grade and download routes that take `preview_id`;
- plots and STACK-JS assets served by us, version-pinned;
- login (or a scoped preview token on a separate sandbox origin) on every dynamic route;
- a 1 MiB body cap (Starlette ≥ 1.6), a per-user token bucket per route (`limits` in phase 1, Redis in phase 2), and per-user plus global in-flight caps with a 3 s queue wait;
- httpx deadlines of 10 s for validate and 30 s for render and grade, and a circuit breaker with plain-word errors;
- a per-workspace render cache keyed by (XML hash, seed, language, image tag).

Behind it: a non-public STACK-API with 1-2 PHP containers and an autoscaled goemaxima pool, with Maxima capacity split between interactive previews and agent `/test` calls. **Load-test on the production host type before quoting any capacity.**

## 5. Open questions for Michele

1. **Sandbox origin:** OK to plan a second domain for the preview (F1), or accept the opaque-origin iframe variant?
2. **Metered pricing:** do STACK checks count as usage for a user, or are they included? They cost us CPU, not model tokens. This affects the quotas in §2.6.
3. **Upgrade the images** to `stackapi 2026062900-latest` / `goemaxima 2026080600-latest`? It may give the `lang` body field (UNVERIFIED) and needs a regression run of the 21 reference questions plus the bank's qtests.
4. **MathJax:** stay on v2.7.9 (no code change) or move the preview to v3/v4 (patch the vendored calls; closer to the API's own 3.2.2 config and to modern Moodle)?
5. **GeoGebra questions:** in scope for the preview? If so, allow geogebra.org in the CSP (and check what it loads).
6. **Should "Technical information"** (teacher answers graded) count against the user's rate limit? Today it's asked only when the panel is open (`ui/preview_panel.py:207-250`).

## 6. Suggested load test before launch (not run)

- **Mix:** the 21 reference questions, weighted to match the bank (median 12.5 KB, p95 38 KB XML), including the Parsons + multilang one (1.35 s per render, measured).
- **Traffic:** a render on open; validate at 1 call per 2-5 s per simulated teacher; grade on 1 in 10 validates.
- **Ramp:** to N teachers until the p95 render passes 3 s or 503s appear.
- **Record:** goemaxima `/metrics` (queue length, `maxima_timeout_response`), PHP container memory and PIDs, CPU per container, and the proxy's queue-wait histogram.
- **Run it twice:** one PHP container with 1 and with 2 goemaxima replicas, to see which tier saturates first (§1.6 UNVERIFIED).

## 7. UNVERIFIED list

1. Whether `stackmaths/stackapi:2026062900-latest` (rebuilt 2026-08-06) includes the 2026-07-10 `lang` body field.
2. How many sequential CAS calls one `/render` makes, and so whether one render can exceed 10 s of CAS time without a timeout.
3. That one PHP request never uses two Maxima processes at once (assumed for "in-flight PHP requests ≈ busy Maxima processes").
4. Any production throughput figure. All numbers are from one 20-CPU dev machine, client on the same host. The moodle.org load-test thread [S13] returned 403 and I could not read it.
5. Which tier (PHP prefork with 150 workers, or goemaxima with 32 processes per container) saturates first with more than one goemaxima replica.
6. PHP `memory_limit`, `post_max_size` and `max_execution_time` under the Apache SAPI. I read them with the PHP CLI only (128M, 8M, 0).
7. Whether the STACK-API sanitises `<script>` or event-handler attributes in question HTML (bears on F1).
8. How STACK phrases a goemaxima `416` timeout in its reply (§2.7 table).
9. That render replies are byte-identical for the same seed apart from plot file names, and whether `/download` is deterministic.
10. Render reply sizes (for cache sizing).
11. Whether the STACK-JS scripts in **our pinned image** match master's (no `fetch`/XHR); checked on master only.
12. Whether `[[geogebra]]` loads code from geogebra.org at runtime.
13. Whether FastAPI or Starlette cancels a non-streaming handler when the client disconnects.
14. Whether FastAPI exposes Starlette 1.6's per-route `max_body_size` on `APIRouter` (the middleware form works for any ASGI app [S21]).
15. That `limits`' `async+memory://` storage is per process (implied by being in memory; not stated on the pages I read).
16. All rate, cap and timeout numbers in §2.2 and §2.6 are starting ESTIMATEs, not measurements.

## 8. Sources (all accessed 2026-10-03)

- [S1] STACK docs, "STACK API" (Installation/API). No last-updated date shown. https://docs.stack-assessment.org/en/Installation/API/
- [S2] `maths/moodle-qtype_stack`, `api/README.md` (master). Last commit to the file 2026-07-24 ("iss1692 - Add apiversion to render output"). https://github.com/maths/moodle-qtype_stack/blob/master/api/README.md
- [S3] Commit history of `api/README.md`: 2026-07-10 "nrw10 - Add language option to requests". Via `gh api repos/maths/moodle-qtype_stack/commits?path=api/README.md`. https://github.com/maths/moodle-qtype_stack/commits/master/api/README.md
- [S4] `mathinstitut/goemaxima` README (environment variables, fork model, memory, Helm, `/metrics`). https://github.com/mathinstitut/goemaxima
- [S5] goemaxima `doc/How_it_works.md`. https://github.com/mathinstitut/goemaxima/blob/master/doc/How_it_works.md
- [S6] goemaxima `src/web/web.go` (`handler`, `Respond`, `WriteResponseWithPlots`; timeout cap 30000 ms; `416 - timeout`; health check). Last commit to the file 2025-01-21. https://github.com/mathinstitut/goemaxima/blob/master/src/web/web.go
- [S7] `moodle-qtype_stack` `stack/cas/connector.server.class.php` (timeout parameter = castimeout×1000; no curl timeout). https://github.com/maths/moodle-qtype_stack/blob/master/stack/cas/connector.server.class.php
- [S8] `moodle-qtype_stack` `api/public/cors.php` (ACAO `*`, immutable cache). https://github.com/maths/moodle-qtype_stack/blob/master/api/public/cors.php
- [S9] `moodle-qtype_stack` `corsscripts/` (README; `stackjsiframe.js` ES-module exports; grep of iframe scripts). https://github.com/maths/moodle-qtype_stack/tree/master/corsscripts
- [S10] `moodle-qtype_stack` `api/docker/Dockerfile`, `docker-compose.stack.prod.yml`, `files/installlanguages.php`. https://github.com/maths/moodle-qtype_stack/tree/master/api/docker
- [S11] `moodle-qtype_stack` `api/config_sample.txt` (`castimeout = 10`, `casresultscache = 'none'`, `serveruserpass`). Last commit 2026-08-06. https://github.com/maths/moodle-qtype_stack/blob/master/api/config_sample.txt
- [S12] goemaxima Helm chart: `helmmaxima/README.md`, `values.yaml`, `templates/autoscaler.yaml`. https://github.com/mathinstitut/goemaxima/tree/master/helmmaxima
- [S13] moodle.org forum, "Load tests for STACK / goemaxima". **Fetch returned 403; content not verified.** https://moodle.org/mod/forum/discuss.php?d=466772
- [S14] `moodle-qtype_stack` `api/docker/files/startcron` (certbot renew only). https://github.com/maths/moodle-qtype_stack/blob/master/api/docker/files/startcron
- [S15] npm registry metadata: `mathjax` (latest 4.1.3; last 2.x = 2.7.9, 2020-08-25, Apache-2.0), `jsxgraph` 1.13.3 (2026-09-07), `bootstrap` 5.3.8. https://registry.npmjs.org/mathjax , https://registry.npmjs.org/jsxgraph , https://registry.npmjs.org/bootstrap
- [S16] Docker Hub tags, `stackmaths/stackapi`. https://hub.docker.com/r/stackmaths/stackapi/tags
- [S17] Docker Hub tags, `mathinstitut/goemaxima`. https://hub.docker.com/r/mathinstitut/goemaxima/tags
- [S18] HTTPX docs, "Timeouts" (connect, read, write, pool; default 5 s). https://www.python-httpx.org/advanced/timeouts/
- [S19] RFC 9110 §10.2.3 Retry-After, §15.5.14 413, §15.6.4 503, §15.6.5 504: https://www.rfc-editor.org/rfc/rfc9110 . RFC 6585 §4, 429 Too Many Requests: https://www.rfc-editor.org/rfc/rfc6585
- [S20] Starlette release notes: 1.6.0 (August 8, 2026) "Add `max_body_size` to `Starlette` and route classes" (#3431); latest 1.7.0 (September 23, 2026). https://github.com/Kludex/starlette/blob/master/docs/release-notes.md ; PR: https://github.com/encode/starlette/pull/3431
- [S21] Starlette docs, Middleware, "RequestBodyLimitMiddleware" (413 Content Too Large). https://github.com/Kludex/starlette/blob/master/docs/middleware.md
- [S22] Python docs, "XML Processing Modules", XML vulnerabilities (Expat < 2.7.2). https://docs.python.org/3/library/xml.html
- [S23] SlowApi docs ("alpha quality code"; adapted from flask-limiter). https://slowapi.readthedocs.io/en/latest/ . PyPI metadata (0.1.10, 2026-06-13; `redis<4.0.0,>=3.4.1` extra): https://pypi.org/project/slowapi/
- [S24] `limits` docs, home (5.8.0). https://limits.readthedocs.io/en/stable/ . PyPI (5.8.0, 2026-02-05): https://pypi.org/project/limits/
- [S25] `limits` docs, "Rate limiting strategies" and "Async". https://limits.readthedocs.io/en/stable/strategies.html , https://limits.readthedocs.io/en/stable/async.html
- [S26] Redis docs, "Token bucket rate limiter with Redis and redis-py" (Lua, EVALSHA; alternatives using `TIME` and `EXPIRE`). https://redis.io/docs/latest/develop/use-cases/rate-limiter/redis-py/
- [S27] Uvicorn docs, Settings (`--limit-concurrency`: immediate 503, not queued). https://github.com/Kludex/uvicorn/blob/master/docs/settings.md
- [S28] MathJax docs, "Hosting your own copy of MathJax" (v4 only). https://docs.mathjax.org/en/latest/web/hosting.html
- Version facts from PyPI JSON (accessed 2026-10-03): fastapi 0.142.2 (2026-09-30, requires `starlette>=0.46.0`), starlette 1.7.0 (2026-09-23), uvicorn 0.54.0 (2026-09-25), httpx 0.28.1 (2024-12-06), redis 8.1.0 (2026-07-30).
- Repo grounding: `scratchpad/webapp/ground_content.md` (§2), `ground_single_user.md` (E1-E2, §3), `ground_parity.md` (items 20-21). Local measurements by `docker exec` on `stack-api-stack-1` (Apache prefork, MaxRequestWorkers 150, Timeout 300, `castimeout = 10` at `config.php:58`, `supportedlanguages = 'en,de'` at `:118`, 531 plot files).
