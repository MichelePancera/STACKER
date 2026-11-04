# D9: Uploads and search ("search my files"): research and plan

Researched 2026-10-03 against current official docs and the repo at `C:/Users/ACER/stack-agents-michele` (master, 460e403).
I modified nothing in the repo and called no paid API. The only network calls were reads of public docs, the GitHub API (licence fields) and the Hugging Face API (model licence tags).

Labels: **Fact** means read in a cited source or in code (file:line). **ESTIMATE** means reasoned, not measured. **UNVERIFIED** means not checked in this session, or the sources disagree.
Every web source carries its access date (2026-10-03 for all of them) and the page's own last-updated date when the page shows one ("no date shown" otherwise). The full source list is in section 13.

---

## 0. Key findings first

1. **BYOK can't pay for embeddings for most of the project's current users.** Anthropic "does not offer its own embedding model" [S1]. DeepSeek's docs mention no embeddings endpoint [S12]. xAI's official models page and API reference list no embedding model or endpoint [S10, S11], although third-party pages describe a `/v1/embeddings` endpoint (conflict, UNVERIFIED). Only OpenAI, Voyage, Cohere, Mistral, Google and OpenRouter keys can pay for embeddings. A teacher who brings only an Anthropic, Grok or DeepSeek key would get no semantic search under a strict BYOK-embeddings rule.
2. **A self-hosted open embedding model, run on CPU behind an OpenAI-compatible `/v1/embeddings` interface, is the option that keeps model-agnosticism intact.** No user's key is needed, uploads never leave our server, and any provider can be plugged in later behind the same interface. Hugging Face's Text Embeddings Inference (TEI, Apache-2.0) ships CPU images and serves Qwen3-Embedding-0.6B, voyage-4-nano and multilingual-e5 [S21]. This repeats a requirement Michele already set: the retired RAG was "Open-weight and API-key-free throughout, which was Michele's explicit requirement and remains a model-agnosticism point for any replacement" (`log/2026-08.md:331`). **Not decided here**: section 6 lays out the options for Michele.
3. **PyMuPDF is AGPL-3.0 or a paid Artifex licence** [S30, PyPI metadata]. In a hosted product, AGPL's network clause is the risk (whether it applies to our whole server is a legal question: UNVERIFIED, needs counsel). Permissive stacks exist: pypdf (BSD-3), pdfplumber/pdfminer.six (MIT), pypdfium2 (BSD-3/Apache-2.0) and Docling (MIT). Watch the **model weights** too: Nougat's are CC-BY-NC-4.0 (non-commercial, so excluded), Marker's are free only under $5M funding or revenue [S33], and MinerU adds an attribution duty for online services [S34].
4. **Maths is the weak spot of every plain text extractor.** pypdf says formulas with "indices and nested fractions" are beyond it [S31]. Getting LaTeX back from a PDF needs a layout/formula model: Docling's `do_formula_enrichment` (CodeFormula model, outputs LaTeX) [S32], Marker [S33], MinerU [S34], or pix2tex for single formula images [S36]. All of them need PyTorch, which the project removed on 2026-08-10 to keep installs light (`log/2026-08.md:335`). Proposal: run this in a separate ingestion worker image, never in the API image.
5. **One Postgres can hold everything: pgvector for vectors, built-in full-text search for keywords, row-level security for isolation.** pgvector (PostgreSQL licence, 0.8.7 per its README) recommends exactly this hybrid, merged with Reciprocal Rank Fusion [S40]. Per-workspace corpora are small (ESTIMATE: hundreds to a few thousand chunks each), the retired RAG already found that "no vector database [is] needed" at that scale (`log/2026-08.md:331`), and a separate vector DB would double the GDPR-erase surface. Two caveats. Postgres ranking "do[es] not use any global information" (no IDF, so not BM25) [S41]. The BM25 extension pg_search (ParadeDB) is AGPL-3.0 [GitHub API].
6. **Uploads open an injection path into the bank tools.** An uploaded file is untrusted text that reaches the agents (OWASP LLM01:2025, "indirect prompt injection ... from external sources, such as websites or files" [S60]). The Concierge's admin tools can push straight to `main`, gated only by the prompt (ground file B8, `question_bank.py:2157-2361`). Before D9 ships, those tools need a gate in code (a button the interface shows), not in the prompt.
7. **Erasure must cover six places, not one:** object storage including every S3 version (a plain DELETE on a versioned bucket only adds a delete marker [S52]), extracted text, chunks and vectors, the full-text index, HNSW pages until VACUUM [S40], backups ("beyond use" per the ICO [S62]), and any embedding provider used (OpenAI keeps embedding inputs 30 days for abuse monitoring by default [S6]). **Voyage uses API data for training by default** unless the organisation opts out, and the opt-out can't be undone in the dashboard [S8].
8. **Name clash to avoid in the product's words:** Michele calls the Retriever agent "the embedder" (`agents/retriever.py:2`). The new embedding service is a different thing. In the UI, call the feature "Your files" or "Search my files". Never call it the embedder.

---

## 1. What the repo already has and has learned (grounding)

| Fact | Where |
|---|---|
| No retrieval over user material exists today. A hybrid RAG (local `bge-base-en-v1.5` + BM25 + cross-encoder, flat-file vectors) was built 2026-07-23 for the STACK docs and **retired 2026-08-10** | `agents/agent_settings.py:188-201`; `log/2026-08.md:306-337` |
| The lessons a rebuild should start from: (a) **silent 512-token truncation**: whole worked examples ran 3,000-7,500 tokens, so only the first ~10% was embedded; (b) chunk on **structural** boundaries, not by size; (c) brute-force cosine is sub-second at a few thousand chunks; (d) the one smoke test failed because the right chunk ranked 48th, **outside the candidate pool**; (e) it drifted out of sync because it was never logged | `log/2026-08.md:329-333` |
| Measured: of 20 real STACK-doc fetches, 9 were lookups, 7 were documentation problems and only 4 were genuine open-ended search. Hence the project's split: STACK docs go through a deterministic table and cheat-sheets; **semantic search earns its place only for user uploads** (per-user, constant churn, "what the question should ask") | memory `project_rag_findings` (2026-07-29); `evaluation/retrieval/` |
| Tools are defined once in Anthropic shape and translated for OpenAI-compatible backends; the JSON schema is shared | `agents/author.py:237-254` (`READ_REFERENCE_FILE_TOOL`); `agents/openai_backend.py:107-135` (`_to_openai_tools`) |
| Tool executors return **a plain string**, and are bound to a scope with `functools.partial` (the bank) so a model can't choose the scope. A real bug (2026-07-20) came from leaving that scope unbound | `agents/author.py:257-277` |
| The Retriever's sheet caches are process-wide globals, which is safe only because they hold no user data | `agents/retriever.py:137-138`; ground file D7 ("If users can later upload their own sheets (D9), these must never be mixed into the global cache") |
| Admin tools that push to `main` are gated only by the prompt | ground file B8, `agents/question_bank.py:2157-2361` |
| The model registry records provider, key env var and base URL per model. There is no notion of an embedding model | `agents/model_registry.py:90-145` |
| BYOK today covers Anthropic only. Other providers' keys come from `os.environ` | ground file A3/A4, `agents/openai_backend.py:317,330`, `agents/backend_router.py:79-84` |

Consequence: D9 is a **new subsystem**, not a revival. The retired code is in git history, but its corpus, its truncation problem and its English-only model don't carry over to multilingual teacher uploads.

---

## 2. File storage

### 2.1 Where the bytes live: options

| Option | Licence / status | Notes |
|---|---|---|
| Managed S3-compatible storage (AWS S3, Cloudflare R2, Backblaze B2, Hetzner, OVH, Scaleway, …) | service | Pick by data-residency region (EU matters for GDPR). R2 presigned URLs support GET, HEAD, PUT and DELETE; "POST (multipart form uploads via HTML forms) is not currently supported". A PUT can pin `Content-Type`, and the page doesn't mention a length limit [S50, updated 2026-08-22]. |
| Self-hosted MinIO | AGPL-3.0; the GitHub README now says "**THIS REPOSITORY IS NO LONGER MAINTAINED**" and points to the commercial AIStor [S51] | Don't build on it. |
| Self-hosted SeaweedFS | Apache-2.0, active [GitHub API] | A permissive self-hosted fallback. Its S3 coverage is UNVERIFIED. |
| Self-hosted Garage | AGPL-3.0, active [GitHub API] | Same AGPL caveat as PyMuPDF if it counts as part of "our program" (UNVERIFIED, counsel). |

**Recommendation:** a managed S3-compatible bucket in an EU region, accessed only through the standard S3 API (boto3), so the provider can be swapped (in the same spirit as repo-agnosticism). Use a filesystem implementation of the same small interface for dev and tests (`tests/` must need no network, per CLAUDE.md).

### 2.2 Layout and access

- **Key layout:** `tenants/<workspace_id>/files/<file_id>/original` and `…/derived/<artifact>` (page images, extracted JSON). The `file_id` is a server UUID. **Never use the user's filename in the key** (OWASP: "Generate random identifiers … instead of trusting user-provided names" [S61]). The display name lives in the database.
- **Prefixes are not a security boundary by themselves.** The bucket is private, and only the backend's credentials read it. The browser never gets a bucket URL, except short-lived presigned GETs that the backend issues after its own permission check (OWASP: "Map stored files through application handlers rather than direct access" [S61]).
- **Upload path for v1: through our FastAPI server, streamed, with a hard byte cap.** This is simpler than presigned direct uploads, because every file must be scanned and parsed by our server anyway, and course files are small. Presigned PUT is an optimisation for later. On R2 a presigned PUT can't enforce a size limit per that page [S50]. On AWS, a POST policy's `content-length-range` can (UNVERIFIED: the AWS page didn't load in this session).
- **Versioning:** if the bucket has versioning on, erasure must delete every version ("When versioning is enabled, a simple DELETE cannot permanently delete an object … Amazon S3 inserts a delete marker" [S52]). **Proposal:** versioning **off** for the uploads bucket. Uploads are re-uploadable source material, not the record (the bank is the record).

### 2.3 Limits (proposed defaults, ESTIMATE, tune after use)

| Limit | Proposal | Why |
|---|---|---|
| File types (allowlist) | PDF, DOCX, `.tex`, `.md`, `.txt`, and maybe PNG/JPG (photographed worksheets, which need OCR) | OWASP: allowlist extensions, validate the **file signature**, don't trust `Content-Type` [S61] |
| Size per file | 50 MB | Below ClamAV's default `StreamMaxLength`/`MaxFileSize` of 100M [S55], so a file is never silently too big to scan |
| Pages per PDF | 500 | Bounds OCR and formula-model CPU per file |
| Storage per workspace | e.g. 1 GB (a plan-level setting) | Storage cost and abuse; also part of metering (D11) |
| Archives (ZIP) | Rejected in v1 | Avoids zip bombs; OWASP says to compute decompressed size safely if you accept them [S61] |
| Encrypted PDFs | Rejected with a plain message | Can't be parsed. ClamAV doesn't flag them by default (`AlertEncrypted` default no [S55]) |

### 2.4 Virus scanning (ClamAV)

Facts:
- ClamAV is GPL-2.0 [GitHub API]. Run it as **clamd** in its own container and talk to it over its socket protocol (`INSTREAM`). It runs as a separate program, not linked into our code. Whether that settles GPL obligations is UNVERIFIED (counsel), though running a separate process is the usual pattern.
- RAM: the Docker docs give "Minimum: 3 GiB", "Preferred: 4 GiB". "ClamAV uses upwards of 1.2 GiB of RAM simply to load the signature definitions", and clamd "will use twice the amount of RAM for a brief period" during daily reloads [S54]. **This is the single biggest memory item in the upload stack.** Budget a 4 GiB box or container for it.
- Default limits (`clamd.conf.sample`): StreamMaxLength 100M, MaxFileSize 100M, MaxScanSize 400M, MaxRecursion 17. **`AlertExceedsMax` defaults to no**, so a file over a limit is skipped without an alert. ScanPDF defaults to yes [S55]. **Set `AlertExceedsMax yes`** and treat that result as a rejection.

Flow: upload → magic-byte check → store in a **quarantine** prefix → scan → on clean, move to `files/` and queue ingestion; on infected or unscannable, delete and tell the user in plain words. Nothing is parsed before the scan passes.

Is ClamAV enough? Probably not on its own. Our real risk is less viruses passed on to others (we never serve the original to other users) than **parser exploits** in the PDF/DOCX libraries. The stronger mitigation is to run every parser in a sandboxed worker with no network, no credentials, CPU and memory limits and a timeout. OWASP also suggests Content Disarm & Reconstruction for PDF/DOCX [S61]. Proposal: ClamAV plus a sandboxed parser worker. A commercial CDR is a later option.

---

## 3. Ingestion: from a file to text with page numbers and maths

The goal for each file: a list of **pages**, each holding text in which maths appears as LaTeX where possible, plus a structure (headings, exercise numbers) for chunking. Page numbers must be the **physical** page index, because the `#page=N` link fragment is defined as "a specified (physical) page; the first page in the document has a pageNum value of 1" (RFC 8118 [S63]). A printed page label ("p. 47") can be kept as an extra field (UNVERIFIED: how reliably each library exposes PDF page labels).

### 3.1 PDF libraries compared

| Library | Licence (checked 2026-10-03) | Maths | Scanned pages | Weight | Fit |
|---|---|---|---|---|---|
| **pypdf** 6.19.0 | BSD-3-Clause (PyPI) | "cannot handle formulas … indices and nested fractions" [S31] | No: "not OCR software" [S31] | Pure Python, light | Fast first pass and fallback; per-page text |
| **pdfplumber** 0.11.10 (on pdfminer.six) | MIT / MIT | Characters with positions, so a formula can be located but not rebuilt as LaTeX | "Works best on machine-generated, rather than scanned, PDFs" [S35] | Light | Good for layout-aware page text |
| **pypdfium2** 5.13.0 | BSD-3-Clause, Apache-2.0 (PyPI) | Text only | Renders page images, which an OCR step needs | Native binary, light | **Page rendering for OCR** without AGPL |
| **PyMuPDF** 1.28.2 | **AGPL-3.0 or Artifex commercial** (PyPI; [S30]) | Text only (PyMuPDF4LLM for Markdown) | Can call Tesseract | Native, fast | Best all-rounder technically, **but licence risk**. Use only if Michele buys a commercial licence or counsel clears AGPL use |
| **Docling** 2.132.0 | MIT code [S32b]; formula model CodeFormulaV2 weights CDLA-Permissive-2.0 (HF tag) | **`do_formula_enrichment` → LaTeX** (CodeFormula), off by default, "may increase the processing time" [S32] | OCR built in ("Extensive OCR support for scanned PDFs") [S32b] | PyTorch, heavy | **Strongest permissive candidate**: one tool for PDF, DOCX, LaTeX, images and OCR [S32b]. Its full dependency licence tree is UNVERIFIED |
| **Marker** | Code Apache-2.0; **weights modified OpenRAIL-M, free under $5M funding/revenue** [S33] | Inline maths to LaTeX [S33] | Yes (surya OCR) | PyTorch | Licence ceiling on the weights; its `--use_llm` mode sends pages to Gemini by default [S33], so leave it off |
| **MinerU** | Apache-2.0 **plus extra terms**: online services must show attribution; a separate licence above 100M MAU or $20M monthly revenue [S34] | Formulas to LaTeX (UNVERIFIED in this session) | Yes | PyTorch | Viable with the attribution |
| **Nougat** | Code MIT; **weights CC-BY-NC-4.0** (HF tag) | Good for papers | Yes | PyTorch | **Excluded: non-commercial weights** |
| **Mathpix** (API) | Commercial service | Best known for maths OCR (UNVERIFIED) | Yes | None for us | Sends user files to a third party, which is a privacy and agnosticism cost. At most an opt-in |

### 3.2 OCR of scanned pages

- **Tesseract** (Apache-2.0 [GitHub API]) handles 100+ languages of prose [S37], but it is not a formula recogniser (UNVERIFIED as a documented statement, though widely observed). **OCRmyPDF** (MPL-2.0) wraps it but "requires external program installations of Ghostscript and Tesseract" [S37]. Ghostscript is licensed by Artifex ("Licensing is handled exclusively by Artifex" [S38]). That it is AGPL-or-commercial like MuPDF is UNVERIFIED in this session, so **check before using OCRmyPDF**.
- For maths in scanned pages: Docling's OCR plus formula enrichment, or **pix2tex / LaTeX-OCR** (MIT; "takes an image of a math formula and returns corresponding LaTeX" [S36]) run on the formula regions.
- **Vision-LLM OCR** (send page images to the user's model) is the most capable for messy handwriting and maths, and it is model-agnostic only where the chosen model accepts images. It costs the user tokens on every ingest. Claude's own PDF support charges "1,500–3,000 tokens per page" of text plus an image per page [S3]. Proposal: an **opt-in "read hard pages with my AI model"** button for pages the local pipeline flags as low-confidence, never the default. That keeps D2's no-surprise-billing spirit ("Nothing is billed until you talk to an agent", parity A4).

### 3.3 Other formats

| Format | Tool | Licence | Maths |
|---|---|---|---|
| LaTeX source (`.tex`) | Keep as is. It is already the best maths representation. Strip comments, resolve `\input` **only within the upload**, never from disk; pylatexenc for a plain-text view if needed | pylatexenc MIT | Native |
| DOCX | Docling (MIT), or pandoc (GPL-2.0) as a subprocess with `--sandbox` ("Anyone using pandoc on untrusted user input should use this option" [S39]); python-docx (MIT) and mammoth (BSD-2) for plain text | — | Word equations (OMML) to TeX: pandoc is widely used for this, but the docs page I fetched didn't cover it (UNVERIFIED); Docling's handling is UNVERIFIED |
| Markdown / text | As is | — | `$…$` already LaTeX |
| Images | OCR route above | — | pix2tex |
| PPTX/XLSX | Out of scope for v1 (Docling can, if asked) | — | — |

### 3.4 Recommended ingestion pipeline (a proposal, not decided)

1. **Tier 1 (always, cheap, permissive):** pypdf/pdfplumber page text. Detect pages with little or no text (scanned) or with dense maths glyphs (ESTIMATE heuristic: share of maths-font or Symbol characters).
2. **Tier 2 (worker image with PyTorch):** Docling with OCR and `do_formula_enrichment` for flagged pages, or for the whole file when maths density is high.
3. **Tier 3 (opt-in, billed to the user):** vision-model re-read of pages the user picks.
4. Store, per page: `text`, `source_tier`, `confidence`, `physical_page`, `page_label`.

Run all of it in a **separate ingestion worker** (its own container, no network except Postgres, the bucket and the embedder; resource limits; per-file timeout). This matches the ground file's argument for keeping heavy or risky work out of the API process (ground §3) and keeps PyTorch out of the API and agent images.

---

## 4. Chunking for maths text

Rules, mostly from the project's own retired-RAG lessons:

1. **Split on structure first:** headings, then the numbered units teachers use ("Example 3.2", "Esercizio 7", "Theorem", "Definition"), then paragraphs. This follows the "chunk on FIELD boundaries, not by size" lesson (`log/2026-08.md:330`), translated to documents.
2. **Never split inside maths:** `$…$`, `$$…$$`, `\[…\]`, `\begin{align}…\end{align}` and similar environments are atomic. An exercise with its solution stays together when it fits.
3. **Cap chunk size below the embedder's real limit, and check it.** The 2026-08 RAG failed silently at 512 tokens (`log/2026-08.md:329`). multilingual-e5-large and nomic-embed-text-v2-moe are 512-token models [S20a, S20c]; bge-m3 takes 8,192 [S20b]; Qwen3-Embedding-0.6B and voyage-4 take 32k [S20d, S4]. Proposal: target ~300-500 tokens per chunk with ~10-15% overlap (ESTIMATE). **Count tokens with the embedder's own tokenizer and refuse, never truncate, an oversize chunk** (a unit test asserts it).
4. **Each chunk records** `file_id`, `page_start`, `page_end`, `char_start/end` on those pages, `heading_path` ("Ch. 3 > 3.2 Limits > Example 3.2.4") and `language`.
5. **Embed a contextualised text but store the raw text:** prepend `heading_path` and the file title to the text that is embedded. Citations show the raw text. Voyage's `voyage-context-4` does this in the model [S1], but that is a provider feature, so the plain prefix stays portable.
6. **Language detection per chunk.** It chooses the Postgres text-search config and is useful metadata for the agents (a teacher may upload Italian notes and ask for an English question).

---

## 5. The index: pgvector vs a separate vector database

### 5.1 Options

| | **Postgres + pgvector (+ built-in full-text search)** | **Separate vector DB** (e.g. Qdrant, Apache-2.0) | **Flat files per workspace** (like the retired RAG) |
|---|---|---|---|
| Fit with D11 (users, workspaces, usage in a database) | Same database, same transactions, same backups, same RLS | Second system to secure, back up, erase and keep in sync | No transactions or concurrency control; fine for a CLI, not for a service |
| Scale needed | Small per workspace (ESTIMATE: ≤ ~10k chunks). HNSW indexes `vector` up to 2,000 dims and `halfvec` up to 4,000 [S40] | Built for millions to billions | Brute force sub-second at a few thousand chunks (`log/2026-08.md:331`) |
| Hybrid keyword + vector | pgvector's README recommends Postgres full-text plus RRF or a cross-encoder [S40] | Built-in in several products | Hand-rolled |
| Filtering by workspace | Filtered ANN can return too few rows; **iterative index scans** (`strict_order` / `relaxed_order`) fix that [S40]. Or skip ANN for small tenants (below) | Native payload filters | Trivial |
| Erasure | `DELETE … WHERE file_id=…`, then VACUUM (HNSW vacuum "can take a while"; README suggests `REINDEX INDEX CONCURRENTLY` first [S40]) | Delete by filter, plus the DB's own compaction | Delete the file |
| Licence | PostgreSQL licence (pgvector LICENSE) | Apache-2.0 (Qdrant) | — |

**Recommendation: Postgres + pgvector.** A separate vector DB adds a system, an erase path and a sync problem, and buys scale we won't need for a long time. Revisit only when one workspace passes ~10^5-10^6 chunks (ESTIMATE).

### 5.2 Query plan for small tenants (ESTIMATE, to measure)

For a workspace with a few thousand chunks, `WHERE workspace_id = $1 ORDER BY embedding <=> $q LIMIT 50` with a B-tree on `workspace_id` gives **exact** nearest neighbours by brute force over that workspace's rows, which should be fast at this size. An HNSW index then matters only for large tenants, with iterative scans on. Measure before adding HNSW. Note that an HNSW index on a shared table may be picked by the planner even when the exact scan would be better (UNVERIFIED; check with `EXPLAIN`).

### 5.3 Keyword leg: Postgres full-text search

- `to_tsvector` / `websearch_to_tsquery` with `ts_rank` or `ts_rank_cd` (cover density, uses proximity) [S41].
- **Not BM25:** "the ranking functions do not use any global information" [S41]. In a hybrid with RRF only the **rank order** matters, so this is acceptable for v1 (ESTIMATE). True BM25 inside Postgres: ParadeDB `pg_search` (AGPL-3.0, so licence caution) or a hand-rolled IDF table.
- **Language config per chunk:** a stemming config where Postgres ships one, `simple` otherwise. The PG dictionaries page doesn't list the shipped Snowball languages and says nothing about Chinese or Japanese segmentation [S42]. For unsegmented scripts (Chinese, Japanese, Thai) the default parser won't produce useful words (UNVERIFIED in docs, widely known). The vector leg then carries those languages. Worldwide users make this a real gap to note.
- **Maths tokens:** how the default parser tokenises `x^2`, `\frac{a}{b}` or `\sin` is UNVERIFIED. Proposal: also index a "maths-normalised" text column (LaTeX commands as words: `frac`, `sin`, `int`) for keyword hits on notation.

### 5.4 Fusion and re-ranking

- **Reciprocal Rank Fusion** of the top ~50 from each leg (pgvector README [S40]). Keep the candidate pool **wide**: the retired RAG's smoke test failed because the right chunk ranked 48th, "outside the candidate pool entirely" (`log/2026-08.md:332`).
- Optional cross-encoder re-ranker (pgvector README mentions it [S40]). Open model or provider (Voyage `rerank-2.5` [S1]), with the same agnosticism trade-off as embeddings. **Not in v1.** Add it only if an evaluation shows the need.

### 5.5 Scoping and isolation

- Every row carries `workspace_id` (and `owner_user_id`). **Postgres row-level security** adds defence in depth, but "Table owners normally bypass row security" unless `FORCE ROW LEVEL SECURITY`, and superusers and `BYPASSRLS` roles always bypass it [S43]. So the app must connect as a **non-owner role** with RLS forced, and set `app.workspace_id` per transaction.
- The **search tool binds the workspace in code**, like `_tool_executor(bank_root)` binds the bank (`agents/author.py:257-277`). The model never passes a workspace or user id. This mirrors the 2026-07-20 wrong-bank bug recorded there.
- The ground file's fail-open warning applies: a search outside `use_session()` must **raise**, not fall back to a default (ground C6).

---

## 6. Embedding model options (NOT DECIDED: this touches model-agnosticism)

### 6.1 The options

Prices are per 1M input tokens, from each vendor's page on 2026-10-03.

| Option | Multilingual | Context / dims | Cost | Privacy (does data leave our server?) | Lock-in |
|---|---|---|---|---|---|
| **A1. Qwen3-Embedding-0.6B** (self-hosted, CPU) | "over 100 languages"; self-reported MTEB multilingual mean 64.33 vs bge-m3's 59.56 [S20d] | 32k / up to 1024 | Our CPU only | **No** | Open weights (Apache-2.0); switching models means re-embedding |
| **A2. bge-m3** (self-hosted) | "more than 100 working languages"; dense + sparse + multi-vector in one model [S20b] | 8,192 / 1024 | Our CPU | **No** | MIT |
| **A3. multilingual-e5-large** (self-hosted) | 100 languages (XLM-R); needs `query:`/`passage:` prefixes [S20a] | **512** / 1024 | Our CPU | **No** | MIT. The 512 cap is the trap the project already hit |
| **A4. nomic-embed-text-v2-moe** (self-hosted) | ~100 languages [S20c] | **512** / 256-768 | Our CPU (305M active of 475M) | **No** | Apache-2.0 |
| **A5. voyage-4-nano** (self-hosted) | Multilingual [S20e] | 32k / 256-2048 | Our CPU (README recommends GPU) | **No** | Apache-2.0, **and in the same vector space as Voyage's paid API models**: "embeddings generated by different Voyage 4 models can be directly compared and used interchangeably" [S20e, S5] |
| (A6. EmbeddingGemma-300m) | — | — | — | No | **Gemma licence**, not an OSI licence (HF tag): needs a terms review. Listed for completeness |
| **B1. OpenAI** text-embedding-3-small / -large | The guide page doesn't address multilingual [S2] (UNVERIFIED) | 8,192 / 1536 or 3072, shortenable [S2] | **$0.02 / $0.13** [S2b] | **Yes.** Not used for training unless opted in; 30-day abuse-monitoring retention; ZDR-eligible; EU residency at `eu.api.openai.com` [S6] | Vendor model; switching means re-embedding |
| **B2. Voyage** voyage-4 / -lite / -large | Yes [S5] | 32k / 256-2048 [S5] | **$0.06 / $0.02 / $0.12**; 200M free tokens per account; batch 33% off [S7, updated 2026-09-29] | **Yes; used for training by default** until the organisation opts out (zero-day retention after; the opt-out can't be reversed in the dashboard) [S8, updated 2026-08-03] | Shared space with open voyage-4-nano softens lock-in **within the Voyage family** |
| **B3. Cohere** embed-v4.0 | The docs page I read marks `embed-multilingual-v3.0` (512 tokens) as the multilingual model and doesn't clearly say v4 is (UNVERIFIED) [S9] | 128k / 256-1536 [S9] | Token price not on the official pricing page fetched (it shows "Embed 5" Model Vault instances). The $0.12 figure is third-party only, so UNVERIFIED | Yes | Vendor |
| **B4. Mistral** mistral-embed | UNVERIFIED (spec page didn't render) | UNVERIFIED | **$0.10** (codestral-embed $0.15) [S13] | Yes (EU vendor; retention UNVERIFIED) | Vendor |
| **B5. Google** gemini-embedding-2 | "over 100 languages"; also embeds images and PDFs [S14] | 8,192 / 128-3072 [S14] | UNVERIFIED (not fetched) | Yes | Vendor; Google itself says moving from -001 to -2 means re-embedding all data [S14] |
| **B6. Via OpenRouter** | Depends on the model (lists OpenAI and Qwen3 embeddings) | — | Pass-through | Yes; a per-request `data_collection: "deny"` policy is available [S15] | One key for several vendors; routing to "any" provider makes the embedding model drift **unless pinned** |

### 6.2 Can the user's own key (BYOK, D8) pay for embeddings?

| User's key | Embeddings possible? | Source |
|---|---|---|
| Anthropic | **No.** "Anthropic does not offer its own embedding model" | [S1] |
| xAI (Grok) | **No, per the official docs** (no embedding models listed; API reference shows only `/v1/responses`). Third-party pages say otherwise, so UNVERIFIED | [S10, S11] |
| DeepSeek | **No** embeddings in the docs | [S12] |
| OpenRouter | Yes (`/api/v1/embeddings`, OpenAI-compatible) | [S15] |
| OpenAI, Voyage, Cohere, Mistral, Google | Yes | above |
| Self-hosted OpenAI-compatible endpoint | Yes if the server exposes `/v1/embeddings` (TEI does [S21]) | — |

Further BYOK-embeddings problems, beyond availability (ESTIMATE, by reasoning):
- **The index is tied to the key's vendor.** A user who switches from an OpenAI key to an Anthropic key loses semantic search until a re-embed, and can't re-embed at all with Anthropic.
- **A shared workspace (D11) has one index.** If members bring different keys, whose key embeds the workspace? Whose pays for each search query (queries are embedded too)?
- It needs a **second key type** on every user's settings page ("an embeddings key"). That is jargon for a teacher.

### 6.3 Which options keep model-agnosticism

- **Fully:** the A options (self-hosted open weights). Retrieval then depends on no chat provider and no user key, and works the same whichever model the agents run on. This is the stance Michele already took for the retired RAG (`log/2026-08.md:331`).
- **Partly:** B options **run by us and metered**. The agents stay agnostic, but the product depends on one embedding vendor, and user files go to that vendor (a privacy notice and a processor agreement under GDPR Art. 28; the article text was not fetched, UNVERIFIED).
- **Weakest:** BYOK embeddings. It couples search to the user's chat vendor and fails for Anthropic, xAI and DeepSeek users.

### 6.4 The design that keeps the choice open, whatever is chosen

1. **One `Embedder` interface** with `embed(texts, kind="query"|"document") -> vectors`, spoken over the OpenAI-compatible `/v1/embeddings` shape. TEI serves that shape for local models [S21]. OpenAI, OpenRouter and many self-hosted servers speak it natively. Voyage, Cohere and Google need a small adapter (UNVERIFIED whether each also has an OpenAI-compatible route). This mirrors how the chat side already works: one tool schema, translated per backend (`agents/openai_backend.py:107-135`).
2. **Register embedding models like chat models** (provider, key source, base URL, max tokens, dims, query/document prefixes such as e5's `query: `/`passage: ` [S20a]). This extends the existing `ModelSpec` idea (`agents/model_registry.py:90-145`).
3. **Store `embedding_model_id` and `dims` on every vector row**, and allow one **active** model per workspace. A switch re-embeds from the stored chunk text (no re-extraction) in the background, and the keyword leg keeps search working meanwhile.
4. **Keyword-only fallback:** if no embedder is available, search still works (worse). This makes "no embeddings for this user" a degraded state, not an outage.
5. **Cost of re-embedding is small** (ESTIMATE): a 200-page text at ~1,500 tokens/page (Claude's own per-page figure [S3]; other tokenizers differ) is ~300k tokens: about $0.006 on text-embedding-3-small or $0.018 on voyage-4 at list prices [S2b, S7]. So lock-in is about **time and privacy**, not money.
6. **CPU capacity of a self-hosted model is UNVERIFIED.** No throughput numbers were found in official docs. Measure TEI on the target box with Qwen3-Embedding-0.6B and bge-m3 on a real 200-page file before choosing. Indexing is a background job, so seconds to minutes per book is acceptable. Embedding a query at search time must be fast (~tens of ms, ESTIMATE).

### 6.5 Maths handling: what is known

No official benchmark found measures retrieval over LaTeX-heavy teaching material in several languages (UNVERIFIED that none exists). MTEB scores (e.g. [S20d]) are general-purpose. **Proposal:** before choosing, build a small frozen evaluation in the project's own style (`evaluation/retrieval/`): 3-5 real course files (Italian and English, at least one scanned, one LaTeX, one DOCX), 30-50 teacher-style queries ("an exercise on the rank of a 3x3 matrix with a parameter"), the right page per query, and recall@10 per candidate embedder, with and without the keyword leg. Michele co-designs the queries, because the queries are the product. It costs nothing for the local models and cents for the APIs, but it still **needs Michele's go-ahead**, because API calls cost money (memory: ask before running).

---

## 7. How the agents get "search my files"

### 7.1 Tools (shape only; the descriptions are co-authored with Michele, per memory `feedback_coauthor_agent_prompts`)

- `search_my_files(query: str, file: optional enum of this workspace's file display names, limit: int ≤ 10)` returns a **string** (the executor contract, `agents/author.py:257-265`) listing hits as:
  `[F2 p.14] «Esercizi cap. 3.pdf» Ch.3 > 3.2 > Esercizio 7 — <chunk text>`
- `read_my_file_pages(file, pages: "14-15")` returns the full text of a page range, so an agent can read around a hit instead of seeing a fragment. This is the "lookup" half of the project's lookup vs search split. Cap it at ~10 pages per call (ESTIMATE).
- The `file` enum is built per session from **that workspace's** files, the same pattern as `_bank_name_property` builds the bank enum (CLAUDE.md, "Every bank-scoped Concierge tool takes the bank as an enum of the configured names").
- Workspace binding via `functools.partial` in code, never a tool argument (section 5.5).

**Which agents get it** is an open question for Michele. Per the project's split, uploads answer "**what** the question should ask", which is the Planner's job (and the Concierge's when the user asks "what's in my notes on limits?"). The Author writes STACK and probably doesn't need it. Giving it to fewer agents also narrows the injection surface (7.3).

### 7.2 Citations back to pages (model-agnostic)

- Use **in-band citation tags** in tool results (`[F2 p.14]`), plus one prompt rule ("cite the tag when you use a file"). The **server**, not the model, turns each tag into a link: an authorised viewer URL `…/files/<id>#page=14` (RFC 8118 physical page [S63]). Tags the model invents but no search returned are shown as plain text, not links: keep a per-run set of tags actually returned.
- Anthropic has a native `search_result` block with automatic citations, usable from tool results, for all active models except Claude Haiku 3 [S16]. It is **Anthropic-only**, and our executors return strings today. Proposal: don't depend on it. Possibly use it later as an Anthropic-path enhancement behind the same tags.
- When a question comes from a file, record the source (`file display name, page`) in the question's metadata, perhaps the question note or a tag (open question). Michele's reviewers can then trace a question to its source page. This must not leak a private filename into a shared bank without the user knowing (open question).

### 7.3 Prompt injection from uploads (must-do before D9 ships)

- OWASP LLM01:2025: indirect injection comes from "external sources, such as websites or files". Mitigations: least privilege, "handle these functions in code rather than providing them to the model", "human-in-the-loop controls for privileged operations", "Separate and clearly denote untrusted content" [S60].
- Concretely, for this repo:
  1. **Gate the Concierge admin tools** (`write_repo_file`, `delete_repo_file`, `merge_branch_to_main`, ground B8) behind an interface confirmation, or remove them from the hosted product.
  2. Wrap every tool result from files in clear delimiters with a fixed note that it is a document excerpt, not instructions (this is helpful but not sufficient alone).
  3. Keep the standing rule enforced **in code**: no issue, branch or PR unless the user asks. "The user asks" must come from the user's own message or a button, never from file content.
  4. Treat filenames as untrusted too (shown via the enum, length-limited, sanitised).

### 7.4 Should small files skip the index? (an option)

For a 5-10 page handout, putting the whole extracted text in context may beat search (ESTIMATE: ~7.5-30k tokens at Claude's 1,500-3,000/page [S3]). But the Planner and Author re-send their context on every turn (median context 27k tokens per call, measured, ground §3), so whole-file injection multiplies cost on every turn. Proposal: **always index**, and let the agent call `read_my_file_pages` to read a whole short file when it judges that useful.

---

## 8. Deletion and GDPR erasure

Law and guidance: Art. 17 gives the right to erasure "without undue delay" [S62a]. The ICO says to respond "at the latest within one month", to erase from "backup systems as well as live systems" (or put backups "beyond use"), and to tell recipients [S62].

**Delete-a-file** and **delete-my-account** must remove, in one tracked job:

| Place | How |
|---|---|
| Original and derived objects | Delete every object under the file's prefix; versioning off, or delete all versions [S52] |
| `files`, `pages`, `chunks` rows (text, FTS vectors, embeddings) | `DELETE … CASCADE` from `files` |
| Dead tuples and HNSW pages | Routine `VACUUM`; HNSW vacuum can be slow, so `REINDEX INDEX CONCURRENTLY` first per [S40]. Physical removal timing in Postgres pages and WAL: UNVERIFIED, set a documented maximum |
| Backups and WAL archives | A retention window (e.g. 30 days, ESTIMATE) stated in the privacy notice. Restores replay the deletion log (keep a tombstone list of erased ids) |
| Embedding provider (if a B option) | OpenAI: 30-day abuse-monitoring retention unless ZDR [S6]. Voyage: zero-day after opt-out [S8]. Others UNVERIFIED |
| Agent transcripts and event stream | Search results quoted in chats live in the session log/stream (ground C6/C7, D9). Decide whether erasing a file also redacts transcripts (open question) |
| Questions already in a bank | **Not** erased automatically: a bank is the user's own git repo, and a question derived from a file is the user's work (open question for Michele and counsel) |
| Ingestion worker scratch | Scratch per job, deleted at the end; nothing persists on the worker |

An erase job writes an audit row (what was deleted and when, no content), for proof.

---

## 9. Data model sketch (Postgres)

```
files(id uuid pk, workspace_id, owner_user_id, display_name, mime, bytes, sha256,
      status: uploaded|quarantined|scanning|rejected|extracting|indexed|failed|deleting,
      reject_reason, page_count, created_at, deleted_at)
pages(file_id fk cascade, physical_page int, page_label text, text, source_tier, confidence, language)
chunks(id, file_id fk cascade, workspace_id, page_start, page_end, heading_path, language,
       text, text_math_normalised, tsv tsvector,   -- keyword leg
       created_at)
chunk_vectors(chunk_id fk cascade, embedding_model_id, dims, embedding halfvec(N))  -- one row per model
workspace_settings(workspace_id, active_embedding_model_id, ...)
ingest_jobs(id, file_id, stage, attempts, error, timings)   -- also feeds metering (D11)
erase_jobs(id, scope: file|user|workspace, target_id, requested_at, done_at, steps jsonb)
```

RLS on `files`, `pages`, `chunks` and `chunk_vectors` by `workspace_id`, forced (section 5.5).

---

## 10. Build order (proposal)

1. Storage interface (S3 + local filesystem for tests), upload endpoint with the allowlist, signature check, size cap and quarantine; ClamAV container.
2. Tier-1 extraction (pypdf/pdfplumber, plain text, `.tex`, `.md`, DOCX via a permissive path), pages table, file list UI ("Your files"): upload, status, delete.
3. Chunker with tokenizer-checked caps and maths-safe splitting, with unit tests that **refuse oversize chunks** (the 512-token lesson).
4. Keyword search only (Postgres FTS) plus `search_my_files` / `read_my_file_pages` tools with code-bound scope and citation tags. The admin-tool gate (7.3) lands **before or with this step**.
5. The frozen retrieval evaluation (6.5), then Michele picks the embedder. Then the `Embedder` interface, TEI container, vectors, RRF fusion.
6. Tier-2 ingestion worker (Docling + OCR + formulas) after a licence audit of its dependency tree.
7. Erase jobs, backup tombstones, retention notice.
8. Later: re-ranker, opt-in vision re-read, presigned direct uploads, per-plan quotas.

Steps 1-4 deliver a working "search my files" with no embedding decision at all, so Michele's choice can wait for real numbers.

---

## 11. Open questions for Michele

1. **Embeddings:** self-hosted open model (agnostic, private, our CPU), a provider we run and meter, or BYOK where possible? Section 6 has the trade-offs. Is the 2026-08 "open-weight and API-key-free" requirement still his rule for user uploads?
2. Which agents get "search my files": Planner only, Planner + Concierge, or all?
3. Should a question made from a file record its source (file, page) in the bank, given banks may be shared and filenames may be private?
4. PyMuPDF: buy an Artifex commercial licence (and use the strongest PDF library), or stay on the permissive stack?
5. Vision-model re-reading of hard pages: offer it as an opt-in that bills the user's key, or not at all?
6. Upload limits per plan (file size, pages, storage per workspace).
7. Erasing a file: also redact chat transcripts that quoted it?
8. Copyright: teachers will upload textbooks. Terms of service, and whether to show a notice at upload (counsel).
9. The product word for the feature ("Your files"?), avoiding "embedder" (which already means the Retriever to Michele).

---

## 12. UNVERIFIED (not checked in this session, or the sources disagree)

- Whether xAI has an embeddings endpoint: official docs list none [S10, S11]; third-party pages describe `https://api.x.ai/v1/embeddings`.
- Cohere embed-v4.0's token price (only a third-party $0.12) and whether v4 is multilingual (the docs summary was unclear).
- Mistral-embed's dimensions, context and languages; Google Gemini embedding prices; Mistral's and Google's retention terms.
- OpenAI text-embedding-3's multilingual quality (the guide page doesn't say).
- AWS S3 POST-policy `content-length-range` (the AWS page didn't load).
- Ghostscript's licence (Artifex page didn't state it; believed AGPL-or-commercial).
- Whether AGPL (PyMuPDF, Garage, pg_search) or GPL (ClamAV, pandoc) obligations reach our server as used. **Counsel needed.**
- Docling's full dependency licence tree, and which CodeFormula weights it downloads by default.
- Pandoc's and Docling's DOCX equation (OMML) to LaTeX quality.
- How Postgres's default parser tokenises LaTeX, and its behaviour on Chinese, Japanese and Thai.
- CPU throughput of TEI with each candidate model; time to ingest a 200-page book; ClamAV scan time on large PDFs.
- Whether the Postgres planner picks HNSW over an exact per-workspace scan; the physical removal timing of deleted rows from pages, WAL and backups.
- Tesseract's (lack of) formula support as a documented statement.
- How reliably each PDF library exposes page labels.
- MinerU's formula-to-LaTeX output (claimed, not read).
- All ESTIMATE figures: chunk sizes, per-tenant corpus sizes, limits, retention windows.
- GDPR Art. 28 wording (not fetched); the ICO page notes it "is under review" after the UK Data (Use and Access) Act [S62].
- The model and price facts above are as of 2026-10-03 and change often (Voyage's pricing page was updated 2026-09-29). Re-check before any purchase.

---

## 13. Sources (all accessed 2026-10-03)

- [S1] Anthropic, Embeddings: https://platform.claude.com/docs/en/build-with-claude/embeddings (no date shown)
- [S2] OpenAI, Embeddings guide: https://developers.openai.com/api/docs/guides/embeddings (no date shown)
- [S2b] OpenAI, Pricing: https://developers.openai.com/api/docs/pricing (no date shown)
- [S3] Anthropic, PDF support: https://platform.claude.com/docs/en/build-with-claude/pdf-support (no date shown)
- [S4] see S1 (Voyage table, 32,000 context)
- [S5] Voyage, Text embeddings: https://docs.voyageai.com/docs/embeddings (updated 2026-08-10)
- [S6] OpenAI, Your data: https://developers.openai.com/api/docs/guides/your-data (no date shown)
- [S7] Voyage, Pricing: https://docs.voyageai.com/docs/pricing (updated 2026-09-29)
- [S8] Voyage, FAQ (data usage, opt-out): https://docs.voyageai.com/docs/faq (updated 2026-08-03)
- [S9] Cohere, Embed models: https://docs.cohere.com/docs/cohere-embed (no date shown); Cohere pricing https://cohere.com/pricing (no date shown)
- [S10] xAI, Models: https://docs.x.ai/docs/models (no date shown)
- [S11] xAI, API reference: https://docs.x.ai/docs/api-reference (no date shown)
- [S12] DeepSeek API docs: https://api-docs.deepseek.com/ (no date shown)
- [S13] Mistral, API pricing: https://mistral.ai/pricing/api (no date shown); capabilities page https://docs.mistral.ai/capabilities/embeddings/ (specs not rendered)
- [S14] Google, Gemini embeddings: https://ai.google.dev/gemini-api/docs/embeddings (model entries dated April 2026 / June 2025)
- [S15] OpenRouter, Embeddings API: https://openrouter.ai/docs/api-reference/embeddings (no date shown)
- [S16] Anthropic, Search results: https://platform.claude.com/docs/en/build-with-claude/search-results (no date shown)
- [S20a] intfloat/multilingual-e5-large: https://huggingface.co/intfloat/multilingual-e5-large (HF lastModified 2026-04-02; licence MIT via HF API)
- [S20b] BAAI/bge-m3: https://huggingface.co/BAAI/bge-m3 (HF lastModified 2024-07-03; MIT via HF API)
- [S20c] nomic-ai/nomic-embed-text-v2-moe: https://huggingface.co/nomic-ai/nomic-embed-text-v2-moe (Apache-2.0)
- [S20d] Qwen/Qwen3-Embedding-0.6B: https://huggingface.co/Qwen/Qwen3-Embedding-0.6B (Apache-2.0; scores self-reported)
- [S20e] voyageai/voyage-4-nano: https://huggingface.co/voyageai/voyage-4-nano (Apache-2.0)
- Licence tags for google/embeddinggemma-300m (gemma), ibm-granite/granite-embedding-278m-multilingual (apache-2.0), docling-project/CodeFormulaV2 (cdla-permissive-2.0), facebook/nougat-base (cc-by-nc-4.0): Hugging Face API `https://huggingface.co/api/models/<id>`
- [S21] Hugging Face Text Embeddings Inference README: https://github.com/huggingface/text-embeddings-inference (Apache-2.0; CPU images `cpu-1.9`)
- [S30] PyMuPDF, About/licensing: https://pymupdf.readthedocs.io/en/latest/about.html (v1.28.2); PyPI `pymupdf` licence "Dual Licensed - GNU AFFERO GPL 3.0 or Artifex Commercial License"
- [S31] pypdf, Extract text: https://pypdf.readthedocs.io/en/stable/user/extract-text.html; PyPI pypdf 6.19.0 BSD-3-Clause
- [S32] Docling, Enrichments: https://docling-project.github.io/docling/usage/enrichments/ ; [S32b] Docling README: https://github.com/docling-project/docling (MIT; PyPI 2.132.0)
- [S33] Marker README: https://github.com/datalab-to/marker
- [S34] MinerU LICENSE.md: https://github.com/opendatalab/MinerU/blob/master/LICENSE.md
- [S35] pdfplumber README: https://github.com/jsvine/pdfplumber (MIT; PyPI 0.11.10); pypdfium2 PyPI 5.13.0 (BSD-3-Clause, Apache-2.0)
- [S36] pix2tex / LaTeX-OCR README: https://github.com/lukas-blecher/LaTeX-OCR (MIT)
- [S37] OCRmyPDF README: https://github.com/ocrmypdf/OCRmyPDF (MPL-2.0); Tesseract https://github.com/tesseract-ocr/tesseract (Apache-2.0)
- [S38] Ghostscript licensing: https://www.ghostscript.com/licensing/index.html
- [S39] Pandoc manual (security, `--sandbox`): https://pandoc.org/MANUAL.html; pandoc GPL-2.0 (GitHub API)
- [S40] pgvector README: https://github.com/pgvector/pgvector (0.8.7; PostgreSQL licence per LICENSE file)
- [S41] PostgreSQL 18, Controlling text search: https://www.postgresql.org/docs/current/textsearch-controls.html
- [S42] PostgreSQL 18, Dictionaries: https://www.postgresql.org/docs/current/textsearch-dictionaries.html
- [S43] PostgreSQL 18, Row security policies: https://www.postgresql.org/docs/current/ddl-rowsecurity.html
- [S50] Cloudflare R2, Presigned URLs: https://developers.cloudflare.com/r2/api/s3/presigned-urls/ (updated 2026-08-22)
- [S51] MinIO README: https://github.com/minio/minio (repo archived per GitHub API; "NO LONGER MAINTAINED")
- [S52] AWS S3, Deleting object versions: https://docs.aws.amazon.com/AmazonS3/latest/userguide/DeletingObjectVersions.html (no date shown)
- [S54] ClamAV, Docker: https://docs.clamav.net/manual/Installing/Docker.html (no date shown)
- [S55] ClamAV `clamd.conf.sample`: https://raw.githubusercontent.com/Cisco-Talos/clamav/main/etc/clamd.conf.sample ; ClamAV GPL-2.0 (GitHub API); scanning manual https://docs.clamav.net/manual/Usage/Scanning.html
- [S60] OWASP LLM01:2025 Prompt Injection: https://genai.owasp.org/llmrisk/llm01-prompt-injection/
- [S61] OWASP File Upload Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html
- [S62] ICO, Right to erasure: https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/individual-rights/individual-rights/right-to-erasure/ (no date; "under review"); [S62a] GDPR Art. 17 text: https://gdpr-info.eu/art-17-gdpr/ (eur-lex didn't render; gdpr-info.eu is an unofficial mirror)
- [S63] RFC 8118, The application/pdf Media Type, §3: https://www.rfc-editor.org/rfc/rfc8118.html
- GitHub API licence and activity checks (`https://api.github.com/repos/<owner>/<repo>`) for paradedb (AGPL-3.0), garage (AGPL-3.0), seaweedfs (Apache-2.0), qdrant (Apache-2.0), python-docx (MIT), mammoth (BSD-2), pylatexenc (MIT), FlagEmbedding (MIT), ollama (MIT), pgvectorscale (PostgreSQL).
