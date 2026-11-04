# Customer-ready checklist: the STACK question web app, sold worldwide

Written 2026-10-03 for Michele. One list, merged from four notes in this folder. It covers privacy (GDPR and other
countries' laws), "no student data at all", accessibility, the EU AI Act, who else sees users' data, tax on digital
sales, copyright of uploads and takedown, terms of use, and running the service safely (keeping users apart, backups,
error monitoring, incidents, deletion, export, security, support). Payments themselves are out of scope.

**This is orientation, not legal or tax advice.**

---

## 0. How to read this

**Three stages.** Every item sits under one of them:

| Stage | Means | Same as, in the four source notes |
|---|---|---|
| **Before the first paying customer** (§2) | Must be done before anyone pays. Some items bite even earlier: they say so (e.g. "before any outside user uploads a file, paying or not"). Art. 50 of the EU AI Act has applied since 2 August 2026, so its items mean "on launch day". | privacy `P1`, AI/accessibility `B1`, tax/terms `P1`, operations `P` |
| **Before scale** (§3) | Before whichever comes **first**: opening sign-up to the public or marketing in a new country; a school, university or other public buyer; metered billing going live; about 50 paying users; about €10,000 a year in sales. | privacy `SCALE`, AI/accessibility `BS`, tax/terms `S`, operations `S` (each note drew the line differently; this checklist takes the earliest, see flag 6.4-5) |
| **Later** (§4) | When a named trigger happens, or by a named date. | `LATER` / `L` |

**Marks.**
- **[LAWYER]** = take it to a lawyer before relying on it. **[ACCOUNTANT]** = take it to an accountant.
  Every mark from the four notes is kept on the item it came from.
- **UNVERIFIED** = not confirmed in an official source; a lead, not a fact. **ESTIMATE** = reasoned, not measured.
- **(from …)** at the end of each item names the original item(s), so the longer reasoning can be found:
  **PR** = `check_privacy.md`, **AA** = `check_ai_act_a11y.md`, **TX** = the tax, copyright and terms note (no longer kept),
  **OP** = `check_operations.md`. Example: "(from PR G-05; TX L9)". §10 maps every original ID to this checklist.

**Citations.**
- Code: `file:line` in `C:/Users/ACER/stack-agents-michele`, read at master `460e403`, not changed. I re-checked
  these eight myself today: `agents/session.py:108-113` and `:180-203`, `agents/backend.py:876-902` (the `print()`s),
  `agents/api_check_log.py:28-40`, `ui/chat_panel.py:40-46`, `stack-api/docker-compose.yml:3,16,18-19`,
  `agents/question_bank.py:636`, `agents/concierge.py:495-521`. Every other `file:line` is carried over from the
  source notes and was not re-checked here.
- Planning notes in this folder: `webapp/<file>.md`, with section or line.
- Outside sources keep the source note's numbering with a prefix so the four lists don't collide:
  **[AI-S1]…[AI-S14]** (AI Act + accessibility), **[TX-1]…[TX-31]** (tax, copyright, terms),
  **[OP-S1]…[OP-S29]** (operations). The privacy note names its sources in the text (e.g. "EDPB Guidelines 07/2020");
  their links are in §9.1. All sources were accessed 2026-10-03 by the source notes.

**A few words used throughout.**
- *Controller*: decides why and how personal data is used. *Processor*: handles it only on someone else's
  instructions. *Subprocessor*: a company a processor uses (e.g. our hosting, or an AI provider).
- *DPA*: Data Processing Agreement, the contract between a controller and a processor.
- *BYOK*: "bring your own key", the teacher pays the AI provider directly. *Metered*: we pay the AI provider and charge
  the teacher for use.
- *ZDR*: zero data retention, the AI provider keeps nothing after answering.
- *MoR*: merchant of record, a company that sells our service in its own name and handles VAT and sales tax worldwide.
- *DSA*: the EU Digital Services Act, rules for services that store what users upload.
- *Sitting*: one run of the agents from Start to its end. *Tenant*: the unit whose data must stay apart (one user
  today, a workspace later, D11). *RLS*: row-level security, Postgres refusing to show a row unless a rule allows it.
- *RPO*: how much recent data we can lose in a disaster. *RTO*: how long recovery takes.

---

## 1. The short version (fourteen things to know first)

1. **The biggest data flow is to the AI providers, not to our hosting.** Every run sends the teacher's plan,
   uploaded-file extracts and question text to Anthropic, xAI, OpenRouter, DeepSeek or another endpoint
   (`webapp/research_hosting.md` §1 point 7). The privacy notice, the list of third parties and the transfer paperwork
   are mostly about them. (from PR §0.1)
2. **"No student data at all" is the best single privacy decision**, and it is already true by design: no network call
   to Moodle (`agents/moodle_export.py:23`). It keeps us away from children's data, FERPA, COPPA and most DPIA triggers,
   and it keeps the AI Act's "evaluate learning outcomes" high-risk class at a distance. It must be real in the code
   and the terms, not only a sentence. (from PR §0.2, §3; AA A6)
3. **The worst realistic incident is our own bug, not an attacker:** one teacher seeing another's transcript, or an
   agent acting with the wrong teacher's GitHub token. Today the code falls back to shared defaults when no user is set
   (`agents/session.py:180-203`) and git runs with the machine's own login (`agents/question_bank.py:636`, no `env=`).
   Making these fail closed, and proving it with tests, is the largest engineering item before anyone pays.
   (from OP §0.1)
4. **An agent that can push to `main` must not be steerable by text.** Today the Concierge's write, delete and merge
   tools are gated only by the words "Only on an explicit current request" (`agents/concierge.py:495-521`). In the
   product, these actions need a button click checked in code. This also enforces Michele's rule "no issue, branch or
   PR unless the user asks". (from OP §0.3, G1)
5. **Sell through a merchant of record at the start.** A seller outside the UK owes UK VAT from the first UK consumer
   sale, with no threshold [TX-3]; dozens of countries tax foreign digital sellers [TX-14]. Stripe Managed Payments
   (3.5% on top of Stripe's fees [TX-15]) or Paddle (5% + 50¢ [TX-10]). Not Lemon Squeezy for a new start [TX-12].
   **[ACCOUNTANT]** (from TX §0.1)
6. **Anthropic's terms already require two things** [TX-23]: we must tell users that AI output needs checking (so
   "you review every question" is required, not optional), and we may not "resell the Services except as expressly
   approved by Anthropic", which puts the metered option in question for Anthropic models (**model-agnosticism
   flag**). **[LAWYER]** (from TX §0.3)
7. **EU AI Act Art. 50 applies to us from launch day**, with no grace period (that only covers systems on the market
   before 2 August 2026) [AI-S2][AI-S3][AI-S4]. Two duties: tell people they are talking to AI, and mark generated
   text in a machine-readable way. The marking duty has no human-review exception and is the biggest open legal
   question here. **[LAWYER]** (from AA §0, A2, A3)
8. **Uploads make us a "hosting service" under the DSA**: a public "Report content" route and a written procedure
   must exist before the first outside user uploads anything, whatever our size [TX-18][TX-19]. **[LAWYER]**
   (from TX §0.2)
9. **Accessibility: WCAG 2.1 AA is the floor; design to WCAG 2.2 AA.** The EU standard EN 301 549 moved to 2.2 in
   September 2026 [AI-S11]. The riskiest part of our app is the streaming chat with visible thinking. (from AA B2, B3)
10. **The 72-hour breach clock starts when we are reasonably sure, not when we have finished investigating**
    [OP-S2][OP-S3 ¶31]. Runbook, templates and one rehearsal before anyone pays. Encrypting backups and stored keys,
    with the key kept elsewhere, can spare users a breach e-mail [OP-S4][OP-S3 ¶76]. (from OP §0.6-7)
11. **Erasure reaches about eleven places**, two of them slow by nature (backups, AI providers' own retention, 30 days
    by default at Anthropic, xAI and OpenAI). The teacher's own git bank is theirs: we say so plainly and leave it.
    (from PR §0.7; OP §0.8)
12. **Two roles at once.** We are controller for accounts, billing, security and usage data, and most likely
    processor for what a teacher puts in. That means a privacy notice **and** a customer DPA. **[LAWYER]**
    (from PR §0.3)
13. **DeepSeek's own API reportedly stores data in China** (UNVERIFIED official text) and Italy's Garante ordered it to
    stop processing Italian users' data on 30 January 2025. Keep the model, route it through a non-China host, or allow
    the direct endpoint only in BYOK with a plain warning: Michele's call (**model-agnosticism flag**). (from PR §0.5)
14. **One operator.** Every runbook assumes Michele (with Claude Code) is the only person who can act. Name a second
    trusted person with sealed emergency access before the first paying customer. (from OP §0.10)

---

## 2. Before the first paying customer

### 2.1 Foundations: who runs the service, and the professionals

- [ ] **FND-1. Decide which legal entity runs the service.** *Why:* every document must name a real legal person as
  controller and seller: Michele as a sole trader, a company, or IDEMS. Everything hangs off it: the lead data
  protection authority (probably Italy's Garante if established in Italy, UNVERIFIED), liability, VAT, and contracts
  such as Anthropic's, which already picks "Anthropic Ireland" for EEA customers. If the operator were **outside** the
  EU, GDPR would still apply (Art. 3(2)) and we would need an EU representative (Art. 27); a breach would then have to
  be notified "to every supervisory authority for which affected data subjects reside" [OP-S3 ¶73]. *Do:* choose the
  entity, note its country, name the lead authority. **[LAWYER] [ACCOUNTANT]** (from PR G-01; OP §1)
- [ ] **FND-2. One lawyer engagement for the launch package.** *Do:* a single engagement can cover roles, lawful bases,
  privacy notice, DPAs, DPIA screening, transfers and the DeepSeek decision, the student-data rule, the terms, the AUP,
  the DSA items and the AI Act questions together (`tech_plan.md:1063` already plans one). Bring §7 of this checklist.
  **[LAWYER]** (from PR §6; OP §7.9)
- [ ] **FND-3. Book an accountant before the first sale.** See TAX-2. **[ACCOUNTANT]** (from TX T2)

### 2.2 Privacy: the GDPR baseline

- [ ] **PRV-1. Split the roles, in writing: controller vs processor.** *Why:* EDPB Guidelines 07/2020: a standard cloud
  service that processes customer data only on the customer's instructions is a processor; it is a controller for what
  it processes for its own purposes. *Do:* a two-column table in the privacy notice and the DPA.
  - **We are controller for:** accounts and login, encrypted keys, usage and billing rows, security logs, error
    reports, support e-mails, product statistics (if any), fraud and abuse prevention.
  - **We are processor for:** teachers' uploads, plans, chats, transcripts, drafts, questions, preview inputs; the
    teacher (or their school) is controller.
  - **Hard cases:** an individual teacher paying personally (still a controller for personal data in their files when
    acting for their job). The operations note instead treats transcripts of a teacher's own account as ours as
    controller (ESTIMATE, OP §1): **the two notes disagree; the lawyer decides** (flag 6.4-4).
  - **Never use processor data for our own purposes** (no training, no analytics on content), or we become its
    controller.
  **[LAWYER]** (from PR G-02; OP §1)
- [ ] **PRV-2. A lawful basis for each controller purpose (Art. 6).**

  | Purpose | Basis | Note |
  |---|---|---|
  | Running the account and the service | Contract, Art. 6(1)(b) | |
  | Security logs, abuse prevention, error reports | Legitimate interests, Art. 6(1)(f) | Short balancing test on file |
  | Invoices, tax records (later) | Legal obligation, Art. 6(1)(c) | Retention period from tax law **[ACCOUNTANT]** |
  | Service e-mails (sign-in, breach, terms change) | Contract | |
  | Newsletter, marketing | Consent | Separate opt-in, never pre-ticked |
  | Non-essential cookies, analytics | Consent (ePrivacy) | Best: have none (PRV-10) |

  **[LAWYER]** for the balancing-test wording. (from PR G-03)
- [ ] **PRV-3. A privacy notice in a teacher's plain words (Art. 12-14).** *Why:* Art. 12 asks for "concise,
  transparent, intelligible … clear and plain language", which matches Michele's rule. *Do:* one page, short
  sentences, legal terms only in a second layer. It must say:
  - who we are and how to contact us; what we collect (account data from GitHub or Forgejo login, uploads, chats with
    the agents' thinking, usage records, encrypted keys); why, and on which basis;
  - **who else sees it**, linked to the "Who sees your data" page (TP-3): hosting, AI providers under our key, the
    STACK preview server, e-mail; the MoR is a separate controller for payments;
  - where it goes: **transfers outside the EU** (US model providers: Data Privacy Framework or standard contractual
    clauses, UNVERIFIED per provider);
  - how long we keep it (PRV-8), including that backups expire on a schedule and AI providers keep their own copy for
    a stated time;
  - that "your questions live in your own repository", which we don't back up or delete (`tech_plan.md` §6.1);
  - that Michele opens a user's data only for support, with their permission, logged (SEC-5);
  - their rights, and how to complain to the Garante or their own authority;
  - that an AI drafts and the teacher checks; the 18+ / teachers-only rule; the cookie list.
  English first, Italian next (whether translations are legally required in each country: UNVERIFIED, **[LAWYER]**).
  A short version is needed even for invited testers (`tech_plan.md:969` already plans one). **[LAWYER]**
  (from PR G-04; TX L9; OP B1, J5)
- [ ] **PRV-4. A customer DPA that meets Art. 28(3), at least for schools and universities.** *Why:* where we are a
  processor, Art. 28(3) requires a contract covering documented instructions incl. transfers, confidentiality,
  Art. 32 security, subprocessor conditions, help with data-subject requests, help with Art. 32-36, delete or return
  at the end, and audits. *Do:* a click-through DPA incorporated in the terms (as Anthropic does in its Commercial
  Terms). General written authorisation for subprocessors (Art. 28(2)) with advance notice of changes (e.g. 30 days,
  e-mail plus a page changelog) and a right to object. A fixed breach-notice time to the customer (e.g. 48 hours, so
  they can meet their 72; see flag 6.4-7). For everyone: before scale (§3). **[LAWYER]** (from PR G-05; OP §1)
- [ ] **PRV-5. Sign or accept a DPA with every subprocessor live at launch.** *Why:* Art. 28(4): obligations flow down
  by contract. EDPB Opinion 22/2024 (adopted 9 Oct 2024) says controllers must be able to know the whole chain of
  (sub)processors (summary from memory; UNVERIFIED in detail). *Do:* for each row of §5.2-5.3, file the DPA (version,
  date, link) and the transfer mechanism. Anthropic's DPA is "incorporated into these Terms by reference"; Hetzner's
  is concluded in the account; OpenRouter refers to "a Data Processing Agreement" without saying who can get one
  (UNVERIFIED); xAI's security FAQ mentions SOC 2 and a BAA but **no DPA** on that page (UNVERIFIED where it is).
  **[LAWYER]** to review the model-provider ones (not negotiable; the question is whether they are enough).
  (from PR G-06; TX L9)
- [ ] **PRV-6. Records of processing (Art. 30).** *Why:* the under-250-staff exemption does not apply when processing
  "is not occasional", and ours is the core service. (The Commission's Digital Omnibus proposal of 19 Nov 2025 would
  raise the threshold to 750 and drop that condition; EDPB-EDPS Joint Opinion 2/2026 of 10 Feb 2026; the GDPR part was
  still in negotiation in mid-2026 per secondary sources, UNVERIFIED now.) *Do:* a spreadsheet: purpose, categories of
  people, categories of data, recipients (= §5.2-5.3), transfers and mechanism, retention, security measures. One
  register as controller, one as processor (Art. 30(2)). Not a lawyer job; a lawyer can check it once.
  (from PR G-07)
- [ ] **PRV-7. A written DPIA screening (Art. 35); probably no full DPIA.** *Why:* a full DPIA is needed when processing
  is "likely to result in a high risk". The EDPB-endorsed WP248 list gives nine criteria; two usually means a DPIA.
  With no student data we likely meet at most one ("innovative technology", i.e. AI). Italy's own list (EDPB Opinion
  12/2018) was not checked item by item (UNVERIFIED). *Do:* one page saying which criteria were considered and why
  they don't apply. Redo it if student data ever enters, a feature evaluates people, or we pass about 10,000 users.
  Quebec needs its own assessment regardless (§3). **[LAWYER]** to sign it off. (from PR G-08)
- [ ] **PRV-8. One retention schedule, stated in the notice.** *Do:* proposal, all ESTIMATES:

  | Data | Kept |
  |---|---|
  | Transcripts (with thinking) | 12 months or until the user deletes them (`tech_plan.md:1058`); Michele decides (§7) |
  | Uploads | until deleted |
  | Preview cache | 24 hours |
  | Error reports | 30-90 days (Sentry plan default UNVERIFIED) |
  | Application logs | 14-30 days (the privacy note proposed 14, operations 14-30) |
  | Audit log of security events | 12 months |
  | Backups | 30 days |
  | Invoices and usage for tax | as tax law requires **[ACCOUNTANT]** |
  | Deleted accounts | purged within 30 days |

  **[LAWYER]** (from PR G-10; OP B5, D6)
- [ ] **PRV-9. International transfers (Chapter V).** *Why:* hosting in the EU does not keep data in the EU: AI
  providers and some tools are in the US (and DeepSeek in China). *Do:*
  - For each non-EU recipient, record the mechanism: adequacy (UK, Switzerland, Canada for commercial organisations,
    Japan, Korea, Brazil since 26 Jan 2026, US for DPF participants, etc.; the Commission list was updated 23 July
    2026) or SCCs (Commission Implementing Decision (EU) 2021/914, module 3 processor-to-processor for our
    subprocessors).
  - Check each US provider on the official DPF list (dataprivacyframework.gov/list): **not checked, UNVERIFIED** (the
    list is script-driven).
  - Rely on the SCCs in each provider's DPA as the main tool, DPF as a bonus: the DPF is valid today (General Court
    dismissed Latombe on 3 Sept 2025) but an appeal is pending at the Court of Justice (C-703/25 P), no ruling expected
    before late 2026/2027. Keep a short transfer impact assessment (TIA) per country.
  - **DeepSeek / China:** no adequacy; SCCs plus a TIA against Chinese state-access law would be hard to pass (TP-2).
  - Brazil and the EU now have mutual adequacy (ANPD Resolution CD/ANPD 32, 26 Jan 2026, secondary sources), so
    Brazilian users' data can come to an EU server without Brazilian SCCs (UNVERIFIED for onward transfers to US
    providers).
  **[LAWYER]** (TIAs and the DeepSeek decision). (from PR G-11)
- [ ] **PRV-10. Cookies: only strictly necessary ones, so no banner.** *Why:* ePrivacy rules (national law; in Italy
  the Garante's cookie guidelines 2021) need consent for non-essential cookies, not for a login cookie. No analytics,
  no third-party fonts or CDNs at runtime (the preview plan already self-hosts assets,
  `webapp/research_preview_proxy.md` line 328). *Do:* list the cookies in the notice. If analytics is ever wanted, a
  cookieless self-hosted tool, still checked **[LAWYER]** (UNVERIFIED for our exact set). (from PR G-14; TX L9)
- [ ] **PRV-11. Data Protection Officer: probably not required; write down why.** *Why:* mandatory only for public
  bodies, or core activities of large-scale regular monitoring or special-category data. None applies if "no student
  data" holds. *Do:* note the reasoning; name a privacy contact address anyway (SUP-2). **[LAWYER]** to confirm.
  (from PR G-15)
- [ ] **PRV-12. Adults acting as teachers or authors only (18+).** *Do:* in the terms; no child accounts. This keeps
  COPPA and children's-data rules away. (from PR G-16; TX L9)
- [ ] **PRV-13. AI-specific privacy points.** *Do:* never send customers' content for model training: every metered
  provider must have no-training terms (TP-1); exclude any provider or embedding service that trains by default
  (Voyage trains by default until the organisation opts out, `webapp/research_uploads.md` point 7). Send providers an
  opaque per-user id only, never an e-mail (`tech_plan.md:520`). Say in plain words that an AI drafts and the teacher
  checks. (from PR G-17)
- [ ] **PRV-14. Say in the terms that the service is not offered in China.** *Why:* China's PIPL applies to processing
  data of people in China to provide them services (Art. 3), even incidentally (secondary sources), and then requires a
  representative there (Art. 53). Separate issue: sending EU data *to* China via DeepSeek (TP-2). **[LAWYER]**
  (from PR R-13)
- [ ] **PRV-15. Invited UK testers?** If any, the UK items of §3 (UK representative, complaints process) move here.
  **[LAWYER]** (from PR R-01)

The security side of Art. 32 is in §2.10-2.14 (keys encrypted as D8 plans; Sentry scrubbed; no `print()` of content
in hosted mode, `agents/backend.py:876-902`; no shared CSV, `agents/api_check_log.py:28-40`; per-tenant isolation in
Postgres, `webapp/research_uploads.md` point 5; staging never holds real keys; `tech_plan.md:507-511`;
`webapp/research_keys_metering.md` point 3). (from PR G-13)

### 2.3 No student data at all

**The promise:** the app is a tool for writing questions. It never receives quiz attempts, grades, student answers,
rosters or anything from a Moodle course. This is already true by design: there is no network call to Moodle (CLAUDE.md
"Infrastructure"; `agents/moodle_export.py:23`: the user does the upload), and export is a downloadable file.

- [ ] **STU-1. Say it in the terms and the acceptable-use policy.** "Do not upload or type personal data about students
  or other people. The service is for teaching material." Also a plain reminder at the upload and chat boxes: "Don't
  include students' names or personal details." *Why:* student data would make us a processor of minors' data and send
  it to US model providers. **[LAWYER]** (from PR S-01; TX L1)
- [ ] **STU-2. Answers typed into the preview are not kept.** They go to our STACK-API proxy and back. Don't log the
  request body. Keep the grade cache only for the teacher's model answers, keyed by hash
  (`webapp/research_preview_proxy.md` §2.3, line 178), with a short expiry (24 hours, ESTIMATE). (from PR S-02)
- [ ] **STU-3. Don't market to pupils.** No student accounts, no "homework helper" positioning. (from PR S-07)
- [ ] **STU-4. Never add features that read student responses or results** (e.g. "analyse my class's answers"). That
  would break this section, reopen the DPIA (PRV-7) and move us towards the AI Act's high-risk class (AI-5).
  (from PR S-06; AA A6)
- [ ] **STU-5. If uploads (D9) are in the launch:**
  - a warning beside the upload button: "Please remove students' names and marks before uploading. We don't need them,
    and the AI will read the whole file." (from PR S-03)
  - "Delete this file" removes the file, its text, chunks and vectors (DEL-1). (from PR S-05)
  - The cheap class-list check is a before-scale item (§3).

**What this saves us** (each UNVERIFIED per country; it depends on STU-1 and STU-5 working) **[LAWYER]**:
- Children's data: GDPR Art. 8 (child consent), the UK Children's Code and similar rules don't attach.
- COPPA (US): applies to services "directed to children under 13" or with "actual knowledge" of collecting their data
  (FTC FAQ; Rule amended 22 April 2025). Neither fits a teacher tool with adult accounts and no student input.
- FERPA (US): binds educational agencies funded by the US Department of Education, about students' "education
  records". We hold none, so a US school can use the tool without a FERPA "school official" arrangement (UNVERIFIED,
  **[LAWYER]** if a US district asks).
- US state student-privacy laws (e.g. California SOPIPA): target operators of K-12 services and student information;
  not checked, likely not triggered (UNVERIFIED, **[LAWYER]** before selling to US districts).
- DPIA: removes the "vulnerable people" criterion.
- **What does not go away:** teachers' own personal data, and third parties named in uploads (textbook authors,
  colleagues). Copyright of uploads is separate (§2.8; `tech_plan.md:1063`).

### 2.4 Who sees users' data: AI providers and other third parties

The full tables are in §5.2 (AI providers) and §5.3 (everyone else).

- [ ] **TP-1. Metered mode: only providers with no-training terms and a DPA on file.** Turn on ZDR wherever it is
  self-serve (xAI; OpenRouter `zdr: true`). Apply for Anthropic and OpenAI ZDR when volume justifies the sales
  conversation. (from PR P-01)
- [ ] **TP-2. The DeepSeek decision** (**model-agnosticism flag, Michele's call**): (a) metered: route DeepSeek models
  through a non-China host with ZDR (OpenRouter offers several, UNVERIFIED which), not `api.deepseek.com`;
  (b) BYOK: allow the direct endpoint only with a clear notice ("this provider stores data in China"), or not at all
  for EU users. **[LAWYER]** for (b). (from PR P-02, §0.5)
- [ ] **TP-3. A public "Who sees your data" page.** Linked from the privacy notice, the DPA, the footer and the model
  picker. Plain words first, legal names second.
  - Columns: company (legal entity), what it does for us, what it sees, country, how long it keeps it, whether it
    trains on it, ZDR (yes / no / on request).
  - Two sections: "Always used" (hosting, backups, errors, e-mail) and "Used only when you pick it" (each AI provider,
    each repo host), with a sentence on BYOK: "If you use your own key, you also have your own agreement with that
    provider."
  - A dated changelog and a "tell me about changes" e-mail sign-up, so the DPA's general authorisation (PRV-4) works;
    announce a new subprocessor at least 30 days ahead (ESTIMATE; choose the number with the lawyer).
  - **Keep it as data** (a JSON file or a DB table) generated from the model registry, which the model picker and the
    "About the AI" page (AI-6) also read, so they never disagree and adding a provider never leaves a page stale
    (**model-agnostic**).
  (from PR §5.3; AA A7)
- [ ] **TP-4. Choices that keep the list short.** Each is a P1 decision:
  - Embeddings for uploads (D9): **self-hosted open model, so no third party** (`webapp/research_uploads.md` point 2).
    If external: OpenAI (30-day retention, ZDR-eligible, EU residency by approval); **not Voyage unless opted out of
    training first**.
  - Error reports: Sentry EU region (account data still in the US) or self-hosted GlitchTip, which removes the row.
  - No TLS-terminating proxy or CDN (e.g. Cloudflare), or list it: it sees all traffic in clear.
  - E-mail sender: not chosen; prefer an EU provider (UNVERIFIED which). GitHub login may make e-mail unnecessary at
    first.
  - Backups: encrypt before upload so the second provider sees only ciphertext.
  - Uptime monitor: keep user data out of heartbeat names.
  (from PR §5.2)
- [ ] **TP-5. Say in the notice that questions live in the teacher's own GitHub repository under GitHub's terms.**
  GitHub is most likely not our subprocessor for the bank: the teacher instructs GitHub to share data with our app
  (GitHub General Privacy Statement, eff. 27 Apr 2026: "You are responsible for the data you instruct us to share").
  For our own organisation account GitHub is a vendor. Commits made by our GitHub App stay in the teacher's repo
  history. **[LAWYER]** on the role. (from PR §5.2, G-09)
- [ ] **TP-6. Re-check the provider table every quarter** from launch. Provider pages change often: four of them were
  updated in the last four months. (from PR P-04)

### 2.5 EU AI Act: transparency (applies from launch day)

Key dates, as the AI Act note verified them in the Official Journal: §5.7.

- [ ] **AI-1. Record who we are under the Act: the provider of an AI system; teachers and institutions are
  deployers; Anthropic, xAI and the others are providers of general-purpose AI models we build on.** *Why:* Art. 3(3)
  defines a provider as anyone who "develops an AI system … and places it on the market … under its own name or
  trademark, whether for payment or free of charge" [AI-S1][AI-S3]. The Guidelines give almost our exact case: a
  company offering "a generative or interactive AI application (e.g. a chatbot … AI agent)" to "professional users" is
  "a provider responsible for compliance with the transparency obligations in Article 50(1) and/or (2)", wherever it
  is established (para (11)) [AI-S4]. Non-EU providers are covered when the output is used in the Union
  (Art. 2(1)(c)) [AI-S1]. Art. 50 applies to us, not to the model (para (27)). *Do:* one page on our role, the
  deployers', the model vendors', for **both pricing models**. BYOK probably doesn't change our role (UNVERIFIED).
  **[LAWYER]**, especially for BYOK and a user's own OpenAI-compatible endpoint. (from AA A1; TX L11)
- [ ] **AI-2. Art. 50(1): make it unmistakable that replies come from AI.** *Why:* the duty applies unless being AI is
  "obvious from the point of view of a natural person who is reasonably well-informed, observant and circumspect"
  [AI-S3]; the provider "will need to assess and demonstrate" that (para (42)). The Guidelines call insufficient:
  disclosure only in the terms, "generic references to 'assistant'", "human-like representations that may mislead",
  and bare statements like "this system uses LLMs" (para (38)) [AI-S4]. One prominent notice before the first
  interaction "is likely to suffice in most instances" (para (40)). The disclosure "shall conform to the applicable
  accessibility requirements" (Art. 50(5)) [AI-S1]. **In our code:** the dev UI labels the agents "Concierge",
  "Planner", "Retriever", "Author" and "Assistant" (`ui/chat_panel.py:40-46`): job titles a human could hold, and
  "Assistant" is the Guidelines' own ambiguous example. *Do:*
  - a persistent "AI" badge on every agent message; names like "Planner (AI)";
  - a first-turn line: "You are working with AI assistants. They can make mistakes. You review and approve every
    question.";
  - the badge in the accessible name too (e.g. `aria-label="Planner, AI assistant"`), not an icon alone;
  - label the visible thinking "AI's reasoning";
  - one line in each agent prompt: "If asked, say you are an AI; never claim to be a person." (para (40)), written
    with Michele as his prompt rule asks.
  No lawyer needed for the labels. (from AA A2)
- [ ] **AI-3. Art. 50(2): decide which outputs carry a machine-readable mark, and build the first layer.** *Why:*
  "Providers of AI systems … generating synthetic … text content, shall ensure that the outputs … are marked in a
  machine-readable format and detectable as artificially generated" [AI-S1][AI-S3]. **No human-review exception here.**
  The only exceptions: "assistive function for standard editing", not "substantially alter[ing] the input data", and
  law enforcement. Writing a new question is not standard editing: it "does not involve generating new content" is
  the test (Guidelines para (90)-(92)) [AI-S4]. (The human-review exception belongs to Art. 50(4), the deployer's
  duty: AI-10 in §3.) How our outputs map, and what the Code of Practice expects, is in §5.8. *Do:*
  1. **Signed provenance on every exported file:** a signed manifest in an XML comment at the top of the Moodle XML
     and/or a sidecar file in the bank (tool name, "AI-generated", model id, timestamp, signature). Check it survives
     `make_import_safe()` (`agents/moodle_import_defaults.py`), the bank pre-commit hook
     (`bank_tools/check_import_safe.py`) and a real Moodle import (UNVERIFIED whether any of these strip or reject XML
     comments). It must never break the rule that the bank holds import-safe XML only.
  2. **A visible tag as well:** a Moodle `<tags>` entry such as `ai-assisted` that the teacher can remove (the Code's
     optional perceptible label, Measure 1.4).
  3. **Terms:** forbid tampering with the provenance marks (Code 1.2(b)) (TRM-1).
  4. **Make the marking ours, applied after generation.** Relying on the model vendor's marking works only for vendors
     that do it: Anthropic and OpenAI signed the providers' section of the Code; **xAI did not** [AI-S7]; a user's own
     endpoint gives no guarantee. UNVERIFIED whether Anthropic's API output carries a text watermark today
     (**model-agnosticism flag**).
  Chat replies, logging and a "Verify a file" page: before scale (AI-11), if counsel says chat replies are in scope.
  **[LAWYER]: YES**, the biggest open question in this checklist. Fines for breaching Art. 50 reach EUR 15M or 3% of
  worldwide turnover; for SMEs, whichever is **lower** (Guidelines para (152)) [AI-S4]. A secondary source
  [TX-30] reported the same grace-period rule. (from AA A3; TX L11, flag 5)
- [ ] **AI-4. Art. 4: AI literacy.** *Why:* after the Omnibus, providers and deployers "shall take measures to support
  the development of AI literacy of their staff and other persons dealing with the operation and use of AI systems on
  their behalf"; it "does not require … any specific level" [AI-S2][AI-S3]. In force since 2 Feb 2025. *Do:* internally,
  a one-page note on the limits of our models and known failure modes (e.g. CAS answers that look right but are
  wrong), with a dated log of who read it. Externally, the "About the AI" page (AI-6). No lawyer. (from AA A5)
- [ ] **AI-5. Write the intended purpose, and keep marketing away from "automatic exam grading".** *Why:* Annex III
  3(b) makes high-risk "AI systems intended to be used to evaluate learning outcomes" [AI-S3]. We write the questions
  **and the grading rules (PRTs)**, and the draft classification guidelines put an "AI-enabled exam quality checker"
  inside 3(b) [AI-S8]; human review "has no effect on the classification" (para (70)) [AI-S8]; a customer who changes
  the purpose becomes the provider (Art. 25(1)(c)) [AI-S1]. Arguments both ways are in AA A6. *Do:* an
  intended-purpose statement: the system helps a teacher author questions; the teacher is the author of record and
  approves every question and every grading rule; it does not grade students, process student data or profile anyone.
  Never add student-response features (STU-4). The formal Art. 6(3)/6(4) assessment is due by 2 Dec 2027 (§4).
  **[LAWYER]: YES.** (from AA A6)
- [ ] **AI-6. A public "About the AI" page, in plain words.** *Why:* no article demands it, but it supports AI-2 (the
  in-context labels need it as a complement), AI-4 and AI-5, and teachers and procurement offices will ask. *Content:*
  which providers a user's work may be sent to, **generated from the model configuration** (Anthropic, xAI, OpenRouter,
  DeepSeek, Qwen, or the user's own OpenAI-compatible endpoint: `agents/model_registry.py:83-84, 212-213, 237-238,
  268-269`); BYOK vs metered; what each agent does (Concierge, Planner, Retriever, Author); the STACK-API check and
  what it does **not** prove; "you approve every question"; how AI content is marked (AI-3); how to report a problem;
  date and version. Lawyer: review alongside the privacy notice. (from AA A7; PR §5.1)
- [ ] **AI-7. AI clauses in the terms.** Intended purpose and prohibited uses (no automated final grading without the
  teacher's review, no student data); no removal of provenance marks (Code 1.2(b)); the deployer's own Art. 50(4) and
  Art. 4 duties. **[LAWYER]: YES.** (from AA A8)
- [ ] **AI-8. Keep watching, quarterly from launch:** formal adoption of the Art. 50 Guidelines; the final high-risk
  classification guidelines; Code signatories (xAI); which authority supervises Art. 50 in Italy (UNVERIFIED: Italian
  AI law 132/2025 not checked). **[LAWYER]** for the national-law part. (from AA A9)
- [ ] **AI-9. The AI-output disclaimer is required, not optional** (Anthropic's terms [TX-23]): see TRM-2.
  (from TX L2, C7)

### 2.6 Accessibility (WCAG 2.1 AA floor, WCAG 2.2 AA target)

- [ ] **A11Y-1. Get a written answer on whether the European Accessibility Act covers us, and whether we are exempt
  as a microenterprise.** *What the text says* [AI-S9]: the EAA covers only listed **services to consumers**, among
  them "**e-commerce services**" (Art. 2(2)), i.e. services at a distance "at the individual request of a **consumer**
  with a view to concluding a consumer contract" (Art. 3); a consumer acts "for purposes which are outside his trade,
  business, craft or profession" (Art. 3); "**Microenterprises providing services shall be exempt**" (Art. 4(5)): fewer
  than 10 people and turnover or balance sheet of no more than EUR 2M [TX-31]. *Reading (UNVERIFIED):* a teacher
  buying a work tool is often not a consumer and the editor is not a listed service; the **sign-up and checkout flow
  sold to individuals** is the most likely e-commerce part; while we are a microenterprise the EAA doesn't bite; Italy's
  transposition not checked. **The real driver is customers:** public buyers under Directive 2014/24/EU Art. 42(1)
  "shall … take into account accessibility criteria for persons with disabilities" [AI-S10] and will ask for an
  EN 301 549 conformance report. Non-EU rules (e.g. US ADA Title II for public universities, the UK) were **not
  researched**. **[LAWYER]** for EAA scope; **[ACCOUNTANT]** for microenterprise status (head-count, turnover, linked
  companies). (from AA B1; TX L12)
- [ ] **A11Y-2. Design to WCAG 2.2 Level AA; 2.1 AA is the floor.** *Why:* the brief says 2.1 AA. EN 301 549 v4.1.1
  (Sept 2026) moves to WCAG 2.2 and becomes the presumption-of-conformity route once cited in the Official Journal;
  until then v3.2.1 (WCAG 2.1) stays the reference [AI-S11]. WCAG 2.2 is a W3C Recommendation (current version dated
  12 Dec 2024) [AI-S12]; it adds 2.4.11 Focus Not Obscured (AA), 2.5.7 Dragging Movements (AA), 2.5.8 Target Size
  24×24 px (AA), 3.3.8 Accessible Authentication (AA), 3.2.6 Consistent Help (A), 3.3.7 Redundant Entry (A), and
  drops 4.1.1 Parsing [AI-S12]. Building to 2.2 from the start costs little; retrofitting costs a lot. *When:* a
  design decision before the React component library is chosen. (from AA B2)
- [ ] **A11Y-3. Streaming chat, live thinking and the Stop button (the highest risk).** *Why:* 4.1.3 Status Messages,
  2.2.2 Pause, Stop, Hide, 2.1.1 Keyboard, 2.4.3 Focus Order [AI-S12]. A token stream inside an `aria-live` region
  makes a screen reader read every fragment. Visible thinking makes it sharper: the dev UI streams the whole
  thinking-so-far into the page (`ui/chat_panel.py:120-162`). *Do:*
  - the streaming text is **not** a live region; a separate polite status region says only key moments ("Planner is
    thinking", "Planner replied", "Run stopped", "Error: …");
  - announce a finished reply once; offer a "go to latest reply" shortcut;
  - thinking panels are collapsible buttons with `aria-expanded`, content not live;
  - auto-scroll can be paused and stops when the user scrolls up; never move focus when a message arrives;
  - **Stop** is a real `<button>` ("Stop the AI run"), always in the tab order and on screen (2.4.11), works with
    Enter and Space;
  - respect `prefers-reduced-motion`.
  (from AA B3)
- [ ] **A11Y-4. Keyboard and focus in the question editor** (2.1.2 No Keyboard Trap, 2.4.3, 2.4.7 Focus Visible,
  4.1.2 Name, Role, Value, 3.3.1 Error Identification [AI-S12]). *Do:*
  - **code fields** (question variables, feedback variables, CAS answers): turn on the chosen editor's "Tab moves
    focus" or Escape-then-Tab mode and show the shortcut (UNVERIFIED: each editor's exact mechanism; check at
    selection time);
  - **collapsible sections** mirroring Moodle's form: real buttons with `aria-expanded` and `aria-controls`; qtests
    stay collapsed by default (Michele's rule) but their header is reachable and says how many tests there are;
  - **PRT editor, one row per node:** each row a labelled group ("Node 2 of 4"); after **Add node** focus goes to the
    new row's first field; after **Delete node** focus goes to the next row (or Add node) and the status region says
    "Node 3 deleted"; a delete confirmation must be an accessible dialog that traps and returns focus;
  - **STACK-API validation errors:** plain words next to the field, linked with `aria-describedby`, with focus or a
    summary link to the first error;
  - keep the dev UI's pattern: the decorative highlight overlay is `aria-hidden` and the real textarea keeps its label
    (`ui/editor_highlight.py:140,163`).
  (from AA B4)
- [ ] **A11Y-5. The PRT tree graph is never the only way to understand or edit the tree** (1.1.1, 2.1.1, 1.4.1 Use of
  Colour, 1.4.11 Non-text Contrast 3:1 [AI-S12]). Today it is a Graphviz image (`ui/prt_editor.py:163-164`). *Do:*
  the node rows are the accessible equivalent; the graph gets a text alternative saying so plus a short summary
  ("4 nodes; node 1 true → node 2, false → stop, score 0"); branches labelled "T" and "F", never colour alone (already
  so, `ui/prt_editor.py:163`). If the graph becomes interactive, follow the W3C ARIA tree-view pattern [AI-S13] from
  its first version: roles `tree`, `treeitem`, `group` with `aria-expanded`; arrow keys; Home and End; Enter
  activates; an accessible name. (from AA B5)
- [ ] **A11Y-6. A non-drag way to do everything that can be dragged** (2.5.7, 2.1.1 [AI-S12]). Uploads: a normal
  "Choose files" button beside the drop zone. Reordering: "Move up"/"Move down" buttons. Parsons blocks in the STACK
  preview are STACK's student widget: say in the accessibility statement that student-side accessibility is STACK's
  and Moodle's (UNVERIFIED how accessible that widget is). (from AA B7)
- [ ] **A11Y-7. Login, keys, contrast, size, reflow, time, language.**
  - Login is GitHub's page (D7). Ours: no CAPTCHA; **allow paste and password managers** in the API-key field (3.3.8).
  - Contrast: text ≥ 4.5:1 (1.4.3); UI parts, focus rings, graph edges ≥ 3:1 (1.4.11); every colour token in light
    **and** dark themes, including syntax highlighting.
  - Targets ≥ 24×24 px (2.5.8): watch toolbar icons and small "x" buttons.
  - Reflow at 320 CSS px (1.4.10); code areas arguably fall under the two-dimensional exception, nothing else does.
  - Hover/focus pop-ups dismissable and stable (1.4.13).
  - Time limits (2.2.1): a session expiring during a long run warns and allows extending (D11 "runs survive refresh"
    helps).
  - Language (3.1.2): mark Italian or other-language question text with `lang`.
  (from AA B8)
- [ ] **A11Y-8. Testing before launch.**
  - CI on every change: axe-core in the end-to-end tests on each important state (empty chat, run in progress,
    thinking expanded, editor with qtests expanded, preview, error state) and a JSX accessibility linter. A floor, not
    proof.
  - A written keyboard-only walkthrough every release: log in; connect a bank; add an API key; pick a question (preview
    only, nothing starts); chat; **Stop mid-run**; edit a PRT (add and delete a node); expand qtests; preview; export
    a Moodle file. Pass = no mouse, visible focus throughout, nothing trapped or hidden.
  - Screen readers before each customer-facing release: NVDA with Firefox or Chrome; VoiceOver with Safari; spot checks
    with VoiceOver on iOS; optionally JAWS and TalkBack.
  - Display settings: zoom 200% and 400%, Windows high contrast (forced colours), reduced motion.
  (from AA B9)
- [ ] **A11Y-9. A short, honest accessibility statement:** target (WCAG 2.2 AA / EN 301 549); current status; known
  gaps with dates (e.g. maths in the STACK preview, the Parsons widget); how it was assessed and when; a feedback
  contact with a reply time; another way to get help. *Why:* if the EAA applies, providers must publish how they meet
  it "in a manner which is accessible to persons with disabilities" (Art. 13(2), Annex V) [AI-S9]; public buyers ask;
  Art. 50(5) of the AI Act ties AI disclosures to accessibility [AI-S1]. The EU model statement for public-sector sites
  (Commission Implementing Decision (EU) 2018/1523, UNVERIFIED, not fetched) is a good template. **[LAWYER]** only if
  the EAA applies. (from AA B10)

### 2.7 Tax on digital sales (a merchant of record from day one)

The country rules and the MoR comparison are in §5.6. EUR-Lex refused automated reads, so EU-law article numbers in
this section are from knowledge plus secondary sources: **exact wording UNVERIFIED**.

- [ ] **TAX-1. Sell through a merchant of record, not Stripe + Stripe Tax.** *Why:* without a MoR, the first UK
  consumer sale already means a UK VAT registration [TX-3]; EU sales above €10,000 mean OSS returns; other countries
  follow [TX-4]-[TX-8]. A MoR buys the service from us and resells it in its own name, so our tax life shrinks to one
  foreign business customer. *Do:*
  - First choice: **Stripe Managed Payments**: Italy is a supported seller country [TX-13]; subscriptions through
    Checkout [TX-13c]; it applies regional cooling-off periods [TX-13]; it is where Lemon Squeezy is moving its users
    [TX-12]. Second: **Paddle**, priced all-in [TX-10].
  - Start with **prepaid credit packs and/or a monthly plan**, which every MoR supports; leave postpaid metering for
    later (matches `webapp/research_usage_billing.md`). Sell packs or monthly plans, not €1 top-ups: the fixed fee
    dominates small amounts.
  - Confirm in writing with Stripe whether metered prices work under Managed Payments (**UNVERIFIED**).
  - Choose the product tax code: Stripe has `txcd_10105001`/`…002` "AI as a Service – cloud based – personal/business
    use", and the SaaS codes [TX-13]. **[ACCOUNTANT]** on which fits.
  - Keep billing code behind one interface so the MoR can be switched later (vendor-agnostic).
  **[ACCOUNTANT]** for how a MoR fits the seller's tax regime. (from TX T1, §0.1)
- [ ] **TAX-2. The seller's tax registration and regime.** *Why:* selling regularly is a business activity.
  *Do:* IDEMS's accountant sets both, and whether the thresholds count gross sales or MoR payouts.
  **[ACCOUNTANT]** (from TX T2)
- [ ] **TAX-3. How the seller invoices the MoR.** *Why:* we sell one service, to the MoR. Stripe's checkout
  says "Sold through Link, LLC" (entity and country **UNVERIFIED**); Paddle's contracting entity **UNVERIFIED**
  (believed Paddle.com Market Ltd, UK). A service to a foreign business is generally outside Italian VAT (DPR 633/72
  art. 7-ter), but the seller may still have e-invoicing and cross-border reporting duties. *Do:* ask: invoice wording and
  natura code? through the SdI? VIES registration needed? how are USD payouts converted and recorded?
  **[ACCOUNTANT]** (from TX T3)
- [ ] **TAX-4. Before choosing pricing: a tax on revenue would tax the model cost too.** *Why:* under a regime
  that taxes revenue, real costs aren't deducted. If we pay for the model and resell usage, we pay tax and contributions on a share of revenue mostly passed
  on to Anthropic or xAI. **BYOK avoids this**: the teacher pays the provider; we invoice only our fee. *Do:* model
  both prices with the accountant (BYOK subscription; credits including model use); the seller's tax regime changes
  the answer. **[ACCOUNTANT]** (from TX T4)
- [ ] **TAX-5. Only if selling without a MoR: EU OSS and UK VAT.**
  - EU: the €10,000 is the yearly total of cross-border B2C telecom, broadcasting and electronic sales to all other EU
    countries together; above it, the buyer's country's VAT applies from that sale on, declared through the Union OSS
    [TX-1][TX-2]. B2B: reverse charge (VAT Directive Art. 44 + Art. 196), check every VAT number in VIES.
    Keep two pieces of evidence of the
    buyer's country (e.g. card country and IP). Keep OSS records **10 years** [TX-2b]. Ask whether the EU SME scheme
    ("SME-EX", from 2025) helps (**UNVERIFIED**).
  - UK: "If your supplies are liable to UK VAT you will need to register for UK VAT if you are based outside the UK"
    [TX-3]; no threshold. Register before the first UK consumer sale, or block UK consumers at checkout.
  **[ACCOUNTANT]** (from TX T5, T6)
- [ ] **TAX-6. If we sell prepaid credits: voucher VAT and payment-services law.** *Why:* EU VAT treats single-purpose
  and multi-purpose vouchers differently (Directive 2016/1065, **UNVERIFIED wording**); with a MoR, the MoR handles it.
  Credits must buy only **our** service: transferable, cash-refundable or spendable-elsewhere credits risk looking like
  e-money (**UNVERIFIED**). *Do:* credits non-transferable, usable only in the app, with a stated expiry (or none) and
  a refund rule in the terms. **[ACCOUNTANT] [LAWYER]** (from TX T9)
- [ ] **TAX-7. Keep records 10 years; reconcile MoR payouts monthly.** *Why:* Italian accounting records are kept
  10 years (c.c. art. 2220, **UNVERIFIED wording**); OSS records 10 years [TX-2b]. *Do:* keep monthly MoR statements and
  payout reports (Stripe splits withheld tax from fees [TX-14]). This conflicts with account deletion: see DEL-1 and the
  before-scale item DEL-9. **[ACCOUNTANT]** (from TX T10)

### 2.8 Uploads: copyright, takedown and AI-generated questions

Background (all **UNVERIFIED wording**; EUR-Lex unreadable): a *hosting service* stores information a user provides at
their request; an *online platform* also **disseminates it to the public** (DSA Art. 3(g)(iii), 3(i)). Private uploads
used as context for one user's agents make us a hosting service but not a platform; that changes if users can ever
publish or share banks or files publicly through our servers. Arts. 11-18 apply to every hosting service; Art. 15's
transparency reports and Art. 19's platform duties (Arts. 20-28) exempt micro and small enterprises [TX-18][TX-19].
A host isn't liable for users' content without actual knowledge and if it acts **expeditiously** once it learns
(DSA Art. 6). Italy's Digital Services Coordinator is AGCOM (**UNVERIFIED**); AGCOM's own copyright procedure
(Delibera 680/13/CONS) may not apply to private storage (**UNVERIFIED**). The operations note also flagged DSA status
as UNVERIFIED (OP §1); this checklist treats it as applying.

- [ ] **UPL-1. Upload terms: the user confirms their rights; we take only a narrow licence.** *Why:* teachers will
  upload textbooks and notes they don't own. *Do:* in the terms:
  (a) the user owns the material or has permission to upload it and to have it processed by AI;
  (b) a **non-exclusive licence limited to storing and processing it for their own account** (search, sending excerpts
  to the AI model they chose, showing it back); not for training, not shared, nothing else;
  (c) uploads are sent to the chosen AI provider, under BYOK on the user's own contract (TRM-7);
  (d) delete at any time.
  At the upload button: "Only upload material you have the right to use. Your files stay private to your account and
  are used only to help you write questions." **[LAWYER]** (from TX C1)
- [ ] **UPL-2. DSA notice-and-action (Art. 16): before any outside user uploads, paying or not.** *Why:* every hosting
  service needs an easy electronic way for anyone to report illegal content, and the size exemption doesn't reach
  Art. 16 [TX-18][TX-19]. The notice should allow the reasons, the exact location, the notifier's name and e-mail, a
  good-faith statement; the provider confirms receipt, decides "in a timely, diligent, non-arbitrary and objective
  manner", and tells the notifier the outcome and the redress (**UNVERIFIED wording**) [TX-18]. *Do:*
  - a public **"Report content" page**, reachable without logging in, with those fields, and "describe the work and
    the account" (uploads are private, so a notifier usually can't point at a file);
  - an automatic acknowledgement e-mail;
  - a written internal procedure: who decides (Michele), target times (e.g. 7 days, ESTIMATE, not a legal figure),
    what is recorded;
  - so this is part of the D9 build, not a later legal task.
  **[LAWYER]** (from TX C2, flag 2; OP G6, K2)
- [ ] **UPL-3. Statement of reasons, contact points, content rules in the terms (DSA Arts. 11, 12, 14, 17).** Art. 17:
  when we remove a file, tell the user why, on what basis, and how to contest it. Arts. 11-12: one public point of
  contact for authorities and one for users, with languages (Italian, English). Art. 14: the terms describe the content
  rules and how moderation works. (Art. 13, a legal representative, is only for providers outside the EU.) *Do:* a
  "Contact" section; a short moderation section in the terms; a template "your file was removed because …" e-mail with
  the appeal route. **[LAWYER]** (from TX C3; OP §1, K2)
- [ ] **UPL-4. Who owns a generated question; no exclusivity; copying from textbooks.** *Why:* every provider checked
  gives the customer the output [TX-23][TX-24][TX-25], but purely machine-made material may have **no** copyright: the
  US Copyright Office concluded in January 2025 that purely AI-generated material is not protected, prompts alone are
  not enough, and perceptible human expressive input or creative selection, arrangement and modification can be
  [TX-21] (conclusions as reported by [TX-21b]). In Italy, Law 132/2025 Art. 25 (in force 2025-10-10) protects
  AI-assisted works that result from the author's own intellectual work [TX-22] (secondary). Output may not be unique:
  OpenAI says so [TX-24]. A question built from a textbook exercise may **reproduce the publisher's work**. *Do:* in the
  terms: (a) "As between you and us, you own your inputs and the questions you make; we claim no rights in them."
  (b) "Generated content may not be protected by copyright and may resemble content produced for others." (c) "You are
  responsible for not reproducing protected material you have no right to use." In the UI: "This question is based on
  your file *X*. If the file is someone else's work, check you may reuse it." **[LAWYER]** (from TX C6, §0.4)
- [ ] **UPL-5. AI-provider terms that pass down to us and our users.**
  - **Anthropic** (commercial terms effective 2025-06-17 [TX-23]): customer owns outputs; may power products for its
    own users; **must notify its users that factual assertions in Outputs should not be relied upon without
    independent checking**; is responsible for its users' compliance with the Usage Policy; no reselling "the Services
    except as expressly approved by Anthropic"; an IP indemnity for paid use, with exclusions.
  - **OpenAI** (services agreement, from search snippets [TX-24]; page refused automated read): customer owns all
    output; output may not be unique; customer evaluates accuracy.
  - **xAI** (enterprise terms, from search snippets [TX-25]): customer owns output but **must not represent Output as
    human-generated** and must not use it to train models (**UNVERIFIED** current wording). A teacher publishing a
    question as their own under our key may count as "representing it as human-generated" (**UNVERIFIED**
    interpretation); the provenance tag (AI-3) helps.
  *Do:* ask the lawyer whether usage-priced credits count as "reselling the Services"; ask Anthropic in writing, and
  check xAI, OpenRouter and every provider in the model dropdown; a "provider terms" section in our terms, **one row per
  provider** so adding a provider adds a row (model-agnostic). **[LAWYER]** (from TX C7, §0.3)
- [ ] **UPL-6. Licences of our own code and of bundled material.** *Why:* the repo has **no licence file** (`git
  ls-files` finds none; re-checked today). The agents are fed STACK documentation under `reference/stack-docs/`;
  STACK's licence is linked from `reference/stack-docs/on-demand/Specialist_tools/GeoGebra/GeoGebra.md:19` (GPL per the
  STACK repo's COPYING.txt; **UNVERIFIED** which licence covers the docs). The preview runs the `stackmaths/stackapi`
  and `mathinstitut/goemaxima` images (`stack-api/docker-compose.yml:3,16`); unmodified GPL on a server generally
  creates no duty to share source, AGPL would (**UNVERIFIED** which licences they carry). *Do:* decide proprietary or
  open before outsiders see the code; list every third-party component and its licence; an "Open-source notices"
  page. **[LAWYER]** (from TX C8)

### 2.9 Terms of use

The terms collect many items from other sections. Checklist of what they must contain, then the items that live only
here.

**The terms must contain:** acceptable use incl. no student data (TRM-1, STU-1); 18+ teachers/authors only (PRV-12);
not offered in China (PRV-14); the AI-output disclaimer (TRM-2); AI intended purpose, prohibited uses, no removing
provenance marks (AI-7); upload licence and warranties (UPL-1); content moderation and contacts (UPL-3); ownership of
questions (UPL-4); provider terms per provider (UPL-5); liability (TRM-3); withdrawal (TRM-4); availability, no SLA
(TRM-5); governing law (TRM-6); BYOK (TRM-7); credits refund rule (TAX-6); repeat-infringer sentence (§3); the
click-through DPA (PRV-4); "your questions live in your repository" (PRV-3).

- [ ] **TRM-1. Acceptable use policy.** Prohibit: **personal data of students** (names, grades, named student work) in
  uploads, prompts or questions; illegal and infringing content; generating harmful content (and the AI providers'
  usage policies by reference); scraping, overloading, sharing accounts, reselling access; security probing without
  permission; tampering with provenance marks. Plus a way to suspend a user (INC-2c) and an `abuse@` address or form.
  *Why:* in metered mode a user's abuse can get **our** provider account suspended. **[LAWYER]**
  (from TX L1; OP G6; AA A8)
- [ ] **TRM-2. AI-output disclaimer** (required by Anthropic [TX-23]). Terms: "Questions are drafted by AI and can be
  wrong (mathematics, grading, feedback). You must review and test every question before students use it. We are not
  liable for marks given by a question you published." UI: a short line next to every generated question and at export
  ("Check this question before using it with students"). Matches the project's view that a correct answer marked wrong
  is the costliest failure. (from TX L2)
- [ ] **TRM-3. A liability cap that survives consumer law.** Cap at fees paid in the last 12 months; exclude indirect
  loss; **carve out** what can't be excluded: deliberate wrongdoing and gross negligence (c.c. art. 1229); consumers'
  statutory rights (Codice del Consumo art. 33(2)(a)-(b) and art. 36, **UNVERIFIED wording**); death or personal
  injury. A teacher paying personally may be a "consumer" (grey zone for an employee buying a work tool, **[LAWYER]**);
  if so, they keep the law of where they live whatever the terms choose. **[LAWYER]** (from TX L3, §0.5)
- [ ] **TRM-4. The 14-day consumer withdrawal right in checkout.** *Why:* EU consumers may withdraw from a distance
  service contract within 14 days; if they asked to start at once they owe a proportionate amount; the right is lost
  only once fully performed with prior express consent and acknowledgement (Directive 2011/83 arts. 9, 14(3), 16(a) as
  amended by Directive 2019/2161; **UNVERIFIED wording**). Stripe Managed Payments says it applies regional
  cooling-off periods [TX-13]; Paddle's handling **UNVERIFIED**. *Do:* a tick box: "Start now. I understand I pay for
  what I use if I withdraw."; a model withdrawal form or link; a refund rule for unused credits. **[LAWYER]**
  (from TX L4)
- [ ] **TRM-5. Availability, changes, suspension; no SLA.** "Provided as is, best effort, no guaranteed uptime, nobody
  on call at night" (`tech_plan.md` §10.4); planned-maintenance notice; third-party outages (AI providers, GitHub, the
  STACK preview) outside our control; right to change features with notice; suspension for AUP breach or
  non-payment. Consumer conformity rules for digital services still apply (Directive 2019/770; Codice del Consumo
  art. 135-octies ff., **UNVERIFIED**). **[LAWYER]** (from TX L5; OP B8)
- [ ] **TRM-6. Governing law and courts.** Italian law, courts of Michele's city, **with a carve-out**: a consumer keeps
  the mandatory protections of their country (Rome I art. 6) and may sue at home (Brussels I bis art. 18; **UNVERIFIED
  wording**). No EU ODR link: the platform closed and the duty ended on 2025-07-20 [TX-28]. **[LAWYER]** (from TX L7)
- [ ] **TRM-7. BYOK clause.** With their own key, the user's use of the model is governed by **their own contract with
  that provider** (billing, data use, usage policy). We store the key encrypted and never show it back (D8); we send only
  requests the user starts. Keeps us out of the provider relationship and keeps our tax base to our own fee (TAX-4).
  **[LAWYER]** (from TX L13)

### 2.10 Keeping each user's data apart

- [ ] **SEP-1. Fail closed when no user is known.** *Why:* `current_session()` returns a shared process-wide default
  when nothing set one (`agents/session.py:180-203`); the Anthropic key falls back to `.env`
  (`agents/session.py:109-112`), so one forgotten `use_session()` mixes users or bills Michele. *Do:* in server mode
  `current_session()` raises; keys come only from the user's encrypted store, never `os.environ`; a test that a handler
  without a session fails. (from OP A1)
- [ ] **SEP-2. One data-access layer that always takes the tenant.** Every query goes through repository functions whose
  first argument is the tenant id; no raw SQL in route handlers; **404, not 403**, for another tenant's object.
  (from OP A2)
- [ ] **SEP-3. Postgres RLS forced, as the second line.** *Why:* "Table owners normally bypass row security" unless
  `FORCE ROW LEVEL SECURITY`; superusers and `BYPASSRLS` roles "always bypass" it [OP-S1]. *Do:* three roles: `owner`
  (migrations only), `app` (no `BYPASSRLS`, not owner), `backup`. `ENABLE` and `FORCE ROW LEVEL SECURITY` on every
  tenant table: keys, repo connections, sittings, events, transcripts, settings, usage, files, pages, chunks, vectors.
  Policy `tenant_id = current_setting('app.tenant_id', true)::uuid`, set with **`SET LOCAL`** in each transaction: it
  lasts "only till the end of the current transaction" [OP-S9]; plain `SET` persists "until the end of the session"
  [OP-S9], so **never plain `SET`**. With the setting missing, `current_setting(..., true)` returns NULL [OP-S10], which
  matches no row. UNVERIFIED: after a `SET LOCAL` ends it may read as `''`; write the policy with `nullif(..., '')` and
  test it. (from OP A3)
- [ ] **SEP-4. What RLS does not cover.** "Referential integrity checks, such as unique or primary key constraints and
  foreign key references, always bypass row security" [OP-S1]. *Do:* tenant-scoped unique constraints
  (`UNIQUE (tenant_id, name)`); server-generated UUIDs for every id the browser sees. (from OP A4)
- [ ] **SEP-5. Object storage: private bucket, server-chosen keys, short presigned links** (when uploads ship, D9).
  *Why:* prefixes are not a security boundary; a presigned URL grants access to whoever holds it [OP-S11]. *Do:* keys
  `tenants/<tenant_id>/files/<uuid>/…`, never the user's filename (`webapp/research_uploads.md` §2); presigned GET only
  after our own check, valid ≤ 5 minutes (ESTIMATE), `Content-Disposition: attachment`; the app's credential reaches only
  the files bucket; the backup writer uses a different one. (from OP A5)
- [ ] **SEP-6. Per-user folders on disk; no path from the browser.** *Why:* the hand-edit save rebuilds the git session
  from a client-supplied record including `bank_root` and `worktree_path` (`agents/human_edit.py:333-341`, used at
  `agents/app_service.py:618-619`); scratch clones go to the shared temp folder (`agents/question_bank.py:2157-2165`).
  *Do:* folders under `<root>/u/<user>/…`, mode `0700` (`tech_plan.md` §6.1); resolve every path on the server from
  (user, bank, branch), check it stays under the user's root after resolving symlinks; test `../` and symlinks; scratch
  clones in the user's folder, removed in `finally:` plus an age sweep. (from OP A6)
- [ ] **SEP-7. Git runs with the user's token only, with a timeout.** *Why:* `_run()` calls `subprocess.run` with no
  `env=` and no `timeout=` (`agents/question_bank.py:636`), so `gh` and git use the server's own login and a hung call
  blocks Stop. *Do:* per call a fresh `env` with the user's token, empty `GH_CONFIG_DIR`, `HOME` = the user's `tmp/`,
  `GIT_TERMINAL_PROMPT=0`, no credential helper, a timeout that Stop also kills (`tech_plan.md` §4.4). (from OP A7)
- [ ] **SEP-8. File search scoped in code, not by the model** (with D9). Bind the tenant with `functools.partial` when
  the tool is built, as the bank is bound today (`tech_plan.md` §6.3); `chunks` and `vectors` under RLS; never put
  uploads into the global reference caches (`webapp/ground_single_user.md` D7). (from OP A8)
- [ ] **SEP-9. Isolation tests** (list in §5.11). Postgres-backed ones need a database, which today's `tests/`
  deliberately avoids (CLAUDE.md: tests need "no API key, Docker or question bank"): a separate marker (e.g. `-m db`)
  run in CI with a Postgres container. **Michele's decision** (§7). (from OP A9)

### 2.11 Backups and restores

- [ ] **BAK-1. Know what is and isn't backed up, and say it.** Back up Postgres (users, encrypted keys, repo
  connections, sittings, transcripts, usage, file index) and the uploads bucket; configuration lives as code in git.
  **Not backed up by us:** the teachers' banks (their repos; our clones are a cache, `tech_plan.md` §6.1), the
  in-memory event stream (`agents/event_stream.py:72-80`; persisted rows are in Postgres), logs. Put this in the
  privacy notice and the terms ("your questions live in your repository"). **[LAWYER]** for the wording. (from OP B1)
- [ ] **BAK-2. Continuous WAL archive plus scheduled backups, at a second provider.** pgBackRest (weekly full, daily
  differential, WAL continuously, `archive_timeout` ~60 s) plus a nightly `pg_dump` to a second bucket
  (`webapp/research_hosting.md` §4.3), stored at a **different provider**. A managed database with point-in-time
  recovery once billing data exists (`tech_plan.md` §10). (from OP B2)
- [ ] **BAK-3. Encrypt backups on our side, key kept apart.** *Why:* provider-side encryption doesn't help if the
  provider account is breached; encrypted data with an intact key may spare users a breach notice (Art. 34(3)(a)
  [OP-S4]; EDPB ¶76 [OP-S3]). *Do:* pgBackRest repository encryption with a long random passphrase, which "cannot be
  changed" after the stanza is created [OP-S12]. Store it **and** the key-encryption key for users' API keys (D8)
  outside the database and its backups: server environment plus an offline copy in the password manager. (from OP B3)
- [ ] **BAK-4. Backups hard to delete.** The server's backup credential can write but not delete; object lock or
  versioning with expiry on the backup bucket (Hetzner lists both, `webapp/research_hosting.md` §4.3). (from OP B4)
- [ ] **BAK-5. Retention that matches the deletion promise.** The UK ICO accepts data in backups "simply held on your
  systems until it is replaced in line with an established schedule" [OP-S13]; the EU view was not checked
  (**UNVERIFIED**). Start with 30 days of point-in-time recovery and 30 daily dumps; monthly copies for 12 months only if
  Michele chooses (§7). **[LAWYER]** (from OP B5; PR G-09)
- [ ] **BAK-6. Replay deletions after any restore.** A small append-only **deletion log** (tenant ids and dates only)
  **outside** the database, e.g. a versioned object in the backup bucket ("tombstones"; the ICO calls the backups
  meanwhile "beyond use"). Every restore runbook ends with "re-run deletions since the backup's time". (from OP B6;
  PR G-09)
- [ ] **BAK-7. Automatic weekly restore drill.** *Why:* Art. 32(1)(c)-(d): "the ability to restore … in a timely
  manner" and "a process for regularly testing" [OP-S14]. *Do:* restore the latest backup into a throwaway database,
  check row counts and the newest usage row, **decrypt one test API key**, ping a heartbeat (no ping = e-mail to
  Michele). **Wipe the restored copy**: it is real personal data, so its machine is protected like production (flag
  6.1). The quarterly by-hand rebuild is a before-scale item. (from OP B7)
- [ ] **BAK-8. RPO and RTO, stated honestly.** Database RPO ≤ 5 min (WAL); uploads RPO ≤ 24 h; RTO ≤ 24 h for losing
  the main provider, ≤ 4 h for corruption noticed in working hours. All ESTIMATE until drills measure them; the terms
  say best effort, no SLA (TRM-5). **[LAWYER]** (terms wording) (from OP B8)
- [ ] **BAK-9. Alert when WAL archiving fails.** If it keeps failing, "the pg_wal/ directory will continue to fill" and
  a full disk causes "a PANIC shutdown" [OP-S15]. Alert on archive failures and disk use above 80%. (from OP B9)

### 2.12 Error monitoring, alerts and logs

- [ ] **MON-1. Error tracking, scrubbed before sending.** Sentry in the EU region (`webapp/research_hosting.md` §4.2;
  `tech_plan.md:889`) with `before_send` scrubbing of key shapes, tokens, e-mails and prompt text, no request bodies, no
  local variables, `send_default_pii=False`. Sentry "strongly recommend[s]" scrubbing in the SDK so data "never leaves
  the local environment" [OP-S16], and says `send_default_pii` "will be phased out in favor of" `data_collection`
  [OP-S16] (which applies to our SDK version: **UNVERIFIED**). Sentry EU still keeps account data, org metadata and
  audit logs in the US (`webapp/research_hosting.md` §6); if unacceptable, self-host GlitchTip. **[LAWYER]**
  (subprocessor list) (from OP C1; PR G-13)
- [ ] **MON-2. Show users an error id, not a traceback.** Today a crash puts the full traceback into the event stream
  (`agents/app_service.py:351`) and the UI shows it under "Technical details" (`ui/chat_panel.py:483-485`); it can hold
  paths, repo names, even part of a token. Hosted: the plain-words message (`ui/run_status.py`) plus an error id; the
  traceback goes only to Sentry, scrubbed. Keep it in the dev tool. (from OP C2)
- [ ] **MON-3. A short list of alerts, all to Michele**, each naming the first thing to check: site down (outside
  monitor); STACK-API down (a synthetic preview of one fixed question through our proxy); a jump in errors or crashed
  sittings; backup or restore-drill heartbeat missed (BAK-7); WAL archive failing or disk > 80% (BAK-9); TLS
  certificate expiring within 14 days; the security.txt `Expires` date near (SEC-7). Metered-mode alerts: before scale.
  (from OP C3)
- [ ] **MON-4. Alerts that wake nobody for nothing.** E-mail for everything; a phone push only for "site down" and
  "backup failed twice"; prune noisy alerts monthly. (from OP C4)
- [ ] **MON-5. Stop printing model output on the server.** `agents/backend.py:876-902` prints every thinking and reply
  token, and `emit()` prints by default (`agents/progress_log.py:42`, `console=True`); on a server that sends every
  user's content into the log collector (`webapp/ground_single_user.md` D4). *Do:* a per-session console switch, off in
  hosted mode; server logs get ids and metadata only. (from OP D1; PR §1)
- [ ] **MON-6. No shared CSVs of user content.** `agents/retrieved_authoring.py:266` passes the whole plan text as
  `topic` into `experiments/api_check_log.csv` (`agents/api_check_log.py:15-33`, `:28-40`;
  `webapp/ground_single_user.md` C5): one shared file mixing users' content is a confidentiality and erasure problem.
  Four more shared files are listed in `webapp/ground_single_user.md` C1-C6. Hosted: per-tenant DB rows or nowhere.
  (from OP D2; PR §1)
- [ ] **MON-7. What a log line may contain.** The OWASP Logging Cheat Sheet excludes "Session identification values",
  "Access tokens", "Sensitive personal data and some forms of personally identifiable information (PII)", "Encryption
  keys and other primary secrets" [OP-S17]. *Allowed:* timestamp, request id, pseudonymous user id, sitting id, route,
  status, duration, model name, token counts, error class. *Never:* prompts, thinking, question XML, uploaded text, file
  names, API keys, OAuth codes, cookies, e-mail addresses, repo contents. A `Secret` wrapper whose `repr` hides the value
  (`tech_plan.md` §5.3): today `Session.api_key` has no `repr=False` (`agents/session.py:112`), so a key can leak into
  error reports (`webapp/research_keys_metering.md` point 3). (from OP D3; PR §1)
- [ ] **MON-8. Strip query strings from access logs.** The GitHub login callback carries `code` and `state`
  (`webapp/research_auth.md` §2.2). Log the path only, or redact `code`, `state`, `token`; treat IP addresses as
  personal data. (from OP D4)
- [ ] **MON-9. A canary test.** A fake key (`sk-ant-TEST…`) and fake e-mail go through a full fake sitting (the
  `fake_backend` fixture, `tests/conftest.py:340`); assert they appear in no log line, event or Sentry payload.
  (from OP D5)
- [ ] **MON-10. Log retention and a separate audit log.** Application logs 14-30 days; an **audit log** of security
  events (login, key added or removed, repo connected, repo write by an agent with its sitting id, deletion request,
  admin access to a user's data), without content, kept 12 months (ESTIMATE). Strip newlines from logged values
  [OP-S17]. **[LAWYER]** (periods) (from OP D6)

### 2.13 Incidents and the 72-hour breach rule

The one-page runbook itself is §5.9.

- [ ] **INC-1. Write the runbook before it is needed, and keep it off the servers it describes** (password manager or
  a printed copy). It covers: GDPR Art. 33-34 (controller notifies the authority within 72 hours of becoming aware
  unless unlikely to result in a risk; tells people "without undue delay" if high risk; a processor tells its customers
  "without undue delay"; every breach is logged, Art. 33(5)); the Garante's online procedure at
  `https://servizi.gpdp.it/databreach/s/` (since 1 July 2021) [OP-S5]; and other countries' clocks in the same page:
  Brazil 3 working days (ANPD Res. 15/2024), Canada "as soon as feasible" plus 24-month breach records (OPC), India
  from May 2027 (DPDP Rules), UK 72 hours (ICO). **[LAWYER]** (review once) (from OP E1; PR G-12)
- [ ] **INC-2. Kill switches in the product, each practised once on staging:** (a) "pause all sittings", a global flag
  checked where Stop is checked (`agents/backend.py:869`), plus subprocess timeouts (SEP-7); (b) disable repo writes
  for everyone; (c) disable one user; (d) sign everyone out by rotating the session-signing key; (e) rotate the GitHub
  App private key and client secret: the private key "grants access to every account that the app is installed on"
  [OP-S18]; (f) revoke a user's GitHub token via `DELETE /applications/CLIENT_ID/token` [OP-S19]. (from OP E2)
- [ ] **INC-3. A breach register, started now, empty.** Art. 33(5) requires documenting **every** breach, notified or
  not [OP-S2]: date, facts, data, risk assessment, decision and why, remedial actions. **[LAWYER]** (format)
  (from OP E3; PR G-12)
- [ ] **INC-4. Pre-written notification texts, English and Italian:** (1) the authority form with the Art. 33(3)
  fields (nature, categories and approximate numbers, contact point, likely consequences, measures [OP-S3 ¶49]); (2) a
  plain-words e-mail to users (what happened, what data, what we did, what they should do: "rotate your API key",
  "check your repository's recent commits"); (3) a processor notice to institutional customers; (4) a status-page
  notice. **[LAWYER]** (from OP E4; PR G-12)
- [ ] **INC-5. A contact sheet, and a named backup person.** Hosting, object storage, Sentry, GitHub (App security
  contact), each model provider (metered: our org keys), domain registrar, lawyer, the authority's portal
  (`servizi.gpdp.it/databreach/s/` if the Garante applies [OP-S5]). A second trusted person with sealed break-glass
  access to the password manager, the runbook and a way to switch the service off. **[LAWYER]** (choosing the lawyer)
  (from OP E5, §0.10)
- [ ] **INC-6. One tabletop rehearsal.** One hour, an invented scenario ("a user reports seeing another teacher's
  transcript"), timed up to "notification drafted". Repeat yearly and after any real incident. NIST SP 800-61 Rev. 3
  (April 2025) frames this as preparation inside CSF 2.0 [OP-S20]. (from OP E6)
- [ ] **INC-7. Incidents that are not personal-data breaches** (an outage, a leaked operator key, a Maxima crash loop):
  same runbook minus notification. A **user's BYOK key** that leaked from us: tell that user at once to revoke it,
  whatever the GDPR assessment says. (from OP E7)

### 2.14 Uptime, abuse, security basics and support

**Uptime**
- [ ] **UP-1. An outside uptime monitor**, every 1-5 minutes: the home page, an authenticated health endpoint that
  touches Postgres, the STACK-API through our proxy, the SSE endpoint (vendors and prices in
  `webapp/research_hosting.md` §4.2). (from OP F1)
- [ ] **UP-2. A simple public status page** from the uptime vendor (pricing **UNVERIFIED**) on its own subdomain, so it
  works when we don't; announces maintenance; shows provider outages as "the AI provider you chose is having problems"
  (model-agnostic). Incident history: before scale. (from OP F2)

**Abuse**
- [ ] **ABU-1. Agents can't write to a repo on the strength of text.** *Why:* OWASP LLM06 "Excessive Agency": "Require
  a human to approve high-impact actions", "Limit the extensions … to only the minimum necessary", "Execute … within
  individual user contexts" [OP-S7]. Today the push-to-`main` tools (`agents/question_bank.py:2205, 2252, 2325`;
  offered at `agents/concierge.py:495-521`; executed at `:897-910`) and `create_or_use_issue` (`concierge.py:369`) are
  gated only by prompt words, and issue bodies (`view_issue`, `concierge.py:353`) are untrusted text **today**. *Do:*
  hosted: drop the three push-to-`main` tools (`tech_plan.md` §4.6); issue, branch, PR creation and merging need a
  **confirmation token produced by a UI click**, checked in code. Needed even if D9 slips. (from OP G1, §0.3)
- [ ] **ABU-2. Mark untrusted text** (issue bodies, colleagues' repo files, uploads, STACK error messages) in a delimited
  "untrusted content" block in every prompt; tool results never call tools by themselves; write the rule into the
  agents' prompts **with Michele** (his rule on prompts). (from OP G2)
- [ ] **ABU-3. A least-privilege GitHub App.** "Select the minimum permissions" [OP-S18]: contents and pull requests
  read/write; issues only if the issue flow stays; metadata read; nothing administrative; the user picks the repos. Act
  with **user** tokens (expire "after eight hours", refresh token "after six months" [OP-S19]), refresh tokens
  encrypted like D8 keys; before each use re-check access via `GET /user/installations` [OP-S18]. Same rules for
  Forgejo (scopes in `webapp/research_auth.md` §3.2, not re-checked). (from OP G3)
- [ ] **ABU-4. Per-user limits (BYOK).** OWASP API4:2023 recommends rate limits, maximum sizes and "spending limits for
  all service providers/API integrations", or else "billing alerts" [OP-S21]. Our own costs exist even in BYOK (Maxima,
  workers, storage): one or two sittings at a time per user, preview rate limits, calls-in-flight caps
  (`tech_plan.md` §8.3), upload size caps. Metered caps: before scale. (from OP G4)
- [ ] **ABU-5. Start invite-only or with a waitlist; no free metered credit.** Login is GitHub-only (D7), so each fake
  account costs a GitHub account; free model credit is what attracts abuse. (from OP G5)
- [ ] **ABU-6. No user-typed model endpoints yet.** A server fetching a user-chosen URL is an SSRF route into the
  internal network, including the STACK-API (`webapp/ground_single_user.md` A6). Phase 2 uses the fixed model registry;
  a custom endpoint later, behind an egress proxy that refuses private addresses. This **narrows model-agnosticism for
  a while** (flag 6.3). (from OP G7)
- [ ] **ABU-7. The STACK-API is never public.** `stack-api/docker-compose.yml:18-19` publishes port `3080` on the host;
  on a public server anyone could run Maxima on our machine. Internal network only, reached through our authenticated
  proxy (D10), plus a firewall rule. (from OP G8)

**Security basics**
- [ ] **SEC-1. A lockfile and automatic dependency updates.** `requirements.txt` pins only the two AI SDKs (`:9`,
  `:15`); `python-dotenv`, `requests`, `streamlit>=1.57` and the test tools float (`:16-32`); the repo has no CI and no
  `.github/` folder. *Do:* lockfiles with hashes (Python and npm); Dependabot or Renovate for pip, npm, Docker images
  (stackapi, goemaxima, Postgres) and CI actions (Dependabot opens PRs for vulnerable dependencies [OP-S25]; Renovate
  on Forgejo **UNVERIFIED**, which would keep this repo-agnostic); `pip-audit` and `npm audit` in CI; weekly base-image
  rebuilds; unattended OS security updates. (from OP J1)
- [ ] **SEC-2. Secrets management.** No secret in git; one `.env` per environment, readable only by the deploy user.
  Secret scanning: free on public repos; private repos need GitHub Secret Protection on Team or Enterprise [OP-S26];
  otherwise gitleaks in CI (licence **UNVERIFIED**). A **rotation list**: GitHub App private key, client secret,
  webhook secret, session-signing key, D8 key-encryption key, database passwords, backup passphrase, storage keys, SMTP,
  metered provider keys. KMS for the key-encryption key is an EU-region subprocessor (`tech_plan.md:484`).
  (from OP J2; PR §5.2)
- [ ] **SEC-3. 2FA on every admin account, passkeys where offered:** GitHub (require 2FA in the organisation that owns
  the App and code: members without it "will not be able to access your organization's resources" [OP-S27]), hosting,
  the **domain registrar** (with registrar lock), domain e-mail, object storage, Sentry, uptime vendor, password
  manager, every model-provider console, later payments. CISA's Secure by Design asks for MFA "at no extra cost"
  [OP-S28]; users get it through GitHub login. (from OP J3)
- [ ] **SEC-4. Least privilege everywhere:** database roles as in SEP-3; storage keys per bucket and purpose; backup
  writer can't delete (BAK-4); SSH keys only, no root login, firewall allowing 443 (and 22 from known addresses);
  GitHub App as ABU-3; STACK-API internal (ABU-7). (from OP J4)
- [ ] **SEC-5. Operator access to users' data.** Michele opens a user's data only for support, with that user's
  permission, each access in the audit log (MON-10); no admin "view as user" screen in v1. Say so in the privacy
  notice. **[LAWYER]** (from OP J5)
- [ ] **SEC-6. Web basics.** HTTPS only with HSTS; secure, HttpOnly, SameSite cookies; a CSRF header; a content
  security policy; the preview on a separate sandbox origin (D10, `tech_plan.md` §8.2); request size limits (details in
  `webapp/research_auth.md` and `webapp/research_preview_proxy.md`). (from OP J6)
- [ ] **SEC-7. security.txt.** RFC 9116 requires `Contact` and `Expires`, served at
  `https://<domain>/.well-known/security.txt` as `text/plain; charset=utf-8`, with `Expires` "less than a year into the
  future" recommended [OP-S29]. `Contact: mailto:security@<domain>`, `Preferred-Languages: en, it`, a `Policy:` link to
  a short disclosure page ("report here; we reply within 5 working days; no legal action against good-faith
  research"); optionally OpenPGP-signed [OP-S29]; a calendar alert before `Expires` (MON-3). **[LAWYER]** (the
  safe-harbour sentence) (from OP J7)
- [ ] **SEC-8. A security review before launch:** a `/security-review` pass on auth, keys, proxy, uploads and repo
  writes, plus a basic external scan. Paid penetration test: before scale. (from OP J8)

**Support**
- [ ] **SUP-1. One support address and an in-app "Report a problem"** that attaches the sitting id and error id;
  question content only if the user ticks a box; English and Italian; "within 2 working days, best effort" (ESTIMATE;
  Michele decides). (from OP K1)
- [ ] **SUP-2. Separate routes for privacy, security and abuse:** `privacy@` (data requests, one-month clock),
  `security@` (SEC-7), `abuse@` (TRM-1); one mailbox at first, each with its own label and deadline; the DSA single
  point of contact public (UPL-3). **[LAWYER]** (from OP K2; PR G-15)
- [ ] **SUP-3. Help pages in plain words:** connecting a repo, adding an API key, what a sitting costs (shown outside a
  run), what Stop does, where questions live, exporting to Moodle, deleting the account, and whether teachers must label
  AI-made questions (AI-10). No unexplained git or STACK words. (from OP K3; AA A4)

### 2.15 Deleting an account and exporting data

The full map of where data lives and how each place is erased is §5.10.

- [ ] **DEL-1. One tracked deletion job for "delete my account", and one for "delete this file".** *Why:* Art. 17;
  answer "within one month of receipt of the request" (Art. 12(3) [OP-S22]). *Do:* the user re-authenticates, sees a
  plain-words page ("We will delete: … We will not touch: your repositories, their branches and pull requests"),
  confirms; the job works through every row of §5.10 (Postgres rows; uploads bucket **without versioning**, since a
  plain DELETE on a versioned bucket only adds a delete marker, `tech_plan.md:1123`; extracted text, chunks and vectors,
  then VACUUM; logs hold ids only; Sentry scrubbed; backups expire with tombstone replay; model providers' copies
  expire), records each step in the audit log without content, and e-mails confirmation. Keep invoice rows only where
  the law requires (Art. 17(3)(b), `tech_plan.md:831`). File deletion ships with D9. **[LAWYER]**
  (from OP H1; PR G-09; TX L6)
- [ ] **DEL-2. A grace period?** 7 or 14 days disabled-but-restorable, then hard delete. **Michele's decision** (§7).
  **[LAWYER]** (from OP H2)
- [ ] **DEL-3. Stop everything first:** cancel the user's running sittings (cooperative Stop plus subprocess kill,
  SEP-7), invalidate sessions, revoke the GitHub token [OP-S19], tell the user how to uninstall the App from GitHub
  (whether we can do it for them: **UNVERIFIED**). (from OP H3)
- [ ] **DEL-4. React to "I revoked the App on GitHub".** The `github_app_authorization` webhook ("Someone revoked their
  authorization of a GitHub App") is sent by default and cannot be unsubscribed [OP-S23]: drop the tokens, keep the
  account, tell the user at next login. Forgejo equivalent **UNVERIFIED** (repo-agnostic gap). (from OP H4)
- [ ] **DEL-5. An end-to-end deletion test:** create a user with a sitting, upload, key, settings and usage rows;
  delete; assert no row with that tenant id remains (except invoice and usage rows kept for tax), no object under the
  prefix, no folder. (from OP H6)
- [ ] **DEL-6. Export: at least a manual "your data" export on request at launch.** Art. 20(1): data the user provided,
  "in a structured, commonly used and machine-readable format" [OP-S24]. The ZIP: `account.json` (profile, settings,
  repo connections, usage history); transcripts per sitting as JSON plus a readable HTML or Markdown file (with the
  agents' thinking); the uploaded originals; each touched question as Moodle-importable XML (`agents/moodle_export.py:92`,
  returned as bytes, not written to a shared server folder). Never the API keys (write-only, D8). The privacy note wants
  the self-service button at launch; the operations note puts it before scale (flag 6.4-8): do the button at launch if
  it is cheap. **[LAWYER]** (from OP I1; PR G-09; TX L6)
- [ ] **DEL-7. Say where the questions are.** Every question already lives in the user's own repository as
  import-safe XML: the strongest portability promise, at no cost. "Questions saved to your GitHub repository stay there;
  delete them on GitHub." (from OP I2; PR G-09; TX L6)

---

## 3. Before scale

Before the first of: public sign-up or marketing in a new country, a school or public buyer, metered billing live,
~50 paying users, ~€10,000 a year in sales. Country rows below say "before marketing there": they bite on the first
real users from that country.

### 3.1 Privacy, other countries and third parties

- [ ] **PRV-16. The customer DPA for every customer**, not only institutions (PRV-4). **[LAWYER]** (from PR G-05)
- [ ] **PRV-17. UK** (UK GDPR + DPA 2018, amended by the Data (Use and Access) Act 2025; most Part 5 changes in force
  5 Feb 2026; a data-protection complaints process expected by June 2026, per GOV.UK and ICO pages, not read in full).
  EU→UK flows are free (UK adequacy renewed 19 Dec 2025). A non-UK controller targeting UK people generally needs a
  **UK representative** (Art. 27 UK GDPR) unless processing is occasional and low risk (ICO); ours isn't occasional.
  Add a complaints form. Whether the ICO fee applies to a non-UK controller: UNVERIFIED. (Moves to launch if there are
  invited UK testers, PRV-15.) **[LAWYER]** (from PR R-01)
- [ ] **PRV-18. Switzerland** (revised FADP, in force 1 Sept 2023). EU and Switzerland recognise each other. A Swiss
  representative (Art. 14 FADP) only if **all four** hold: offering to people in CH, large scale, regular, **high
  risk** (FDPIC); high risk is unlikely without student data. Breach: FDPIC "as soon as possible" if high risk
  (UNVERIFIED wording). Swiss-US DPF in force since 15 Sept 2024 (FDPIC). **[LAWYER]** (from PR R-02)
- [ ] **PRV-19. Brazil** (LGPD, applies when offering to people in Brazil, Art. 3). EU-Brazil mutual adequacy from
  26 Jan 2026; ANPD SCCs (Res. 19/2024) for onward transfers, grace period ended 23 Aug 2025; breach to ANPD and people
  in **3 working days** (Res. 15/2024); simplified rules for small agents (Res. 2/2022, not read, UNVERIFIED).
  **[LAWYER]** (from PR R-05)
- [ ] **PRV-20. Canada** (PIPEDA, plus Quebec Law 25, Alberta, BC; applies to commercial activity with Canadians,
  OPC). Canada has EU adequacy for commercial organisations. Breach: report to the OPC on "real risk of significant
  harm", tell people, keep **all** breach records 2 years (OPC, updated 11 Aug 2025). **Quebec:** a privacy impact
  assessment before data leaves Quebec (to our EU server and US providers), per secondary sources (UNVERIFIED wording),
  before marketing there. **[LAWYER]** (from PR R-06; PR G-08)
- [ ] **PRV-21. Kenya** (Data Protection Act 2019 + Registration Regulations 2021). **Likely yes once we have Kenyan
  users:** the ODPC guidance note says controllers "outside Kenya that process the Personal Data of individuals located
  in Kenya … must register", and lists **education** among sectors that must register **regardless of turnover or
  staff**; fee KES 4,000 for micro/small (official PDF, Feb 2024). Whether a teacher tool is "education" sector:
  **[LAWYER]**. Register before marketing in Kenya. (from PR R-10, §0.9)
- [ ] **PRV-22. Nigeria** (NDPA 2023 + GAID 2025, GAID in force 19 Sept 2025). "Major importance" registration from
  **>200 data subjects in six months** (NDPC Guidance Notice Feb 2024, via secondary sources); reach to a foreign SaaS
  UNVERIFIED. Check before marketing there. **[LAWYER]** (from PR R-11)
- [ ] **PRV-23. Ghana** (Data Protection Act 2012, Act 843). DPC: "All data controllers and processors must register
  with the Commission"; secondary sources: a foreign controller registers as an external company, 2-year certificate,
  processing unregistered is an offence (s.56); fees in a PDF not read. Check before marketing there (relevant to the
  GHAIDEMS books). **[LAWYER]** (from PR R-12)
- [ ] **STU-6. A cheap class-list check at upload** (if not already done with D9): after text extraction, flag likely
  class lists (many personal names, e-mail addresses, "student", "grade/voto" columns) and ask "This looks like it has
  students' details. Upload anyway / Cancel". A nudge, not a guarantee; our own code, no third-party service.
  (from PR S-04)
- [ ] **TP-7. Per-model privacy facts in the model picker**, one plain line linked to TP-3: "Keeps your text 30 days,
  doesn't train on it" / "Keeps nothing (ZDR)" / "Stores data in China". (from PR P-03)

### 3.2 EU AI Act

- [ ] **AI-10. Art. 50(4): a help paragraph on whether teachers must label a question as AI-made.** The duty would be
  the teacher's (deployer's), not ours. The text part of 50(4) covers only text "published with the purpose of
  informing the public on matters of public interest", and not where the content "has undergone a process of human
  review or editorial control and where a natural or legal person holds editorial responsibility" [AI-S3]; text isn't
  "published" when access is "restricted to specific individuals belonging to a closed, private group" (para (131))
  [AI-S4]. A class quiz is very likely neither. So **the deployer's label falls away; our machine-readable mark
  (AI-3) does not.** Offer the optional "AI-assisted" tag; keep the flow where a person approves every question.
  Lawyer: low priority. (from AA A4)
- [ ] **AI-11. Chat replies, logging, detection** (if counsel says chat replies are in scope, §5.8): server-side output
  logging as the Code's extra (hashes, with a retention policy) and a "was this generated by us?" check; a legal view on
  whether chat replies need a watermark at all; check post-hoc text-watermarking options before relying on any
  (UNVERIFIED how mature); a "Verify a file" page (the detection side, Code Commitment 2). **[LAWYER]** (from AA A3)

### 3.3 Accessibility

- [ ] **A11Y-10. Accessible maths** (earlier if a launch customer needs it). The dev UI's preview loads **MathJax
  2.7.7** (`ui/interactive_preview.py:45-51`), inherited from STACK. MathJax v4 documents speech generation
  (`a11y/speech`), keyboard exploration (`a11y/explorer`, rewritten to follow ARIA more closely) and Nemeth/Euro
  Braille; in v4 assistive MathML is **no longer on by default** [AI-S14]. *Do:* render maths outside the STACK preview
  with MathJax v4 with the explorer and speech on; test what STACK's own MathJax gives a screen reader through our
  preview (D10) (UNVERIFIED how accessible v2.7.7's output is); keep raw TeX/Maxima as text in the editor. (from AA B6)
- [ ] **A11Y-11. External audit and an EN 301 549 conformance report** (VPAT "EU" edition or similar) before selling
  to public institutions; then update the accessibility statement (A11Y-9). **[LAWYER]** only if the EAA applies.
  (from AA B1, B9, B10)

### 3.4 Tax (only if selling without a MoR)

- [ ] **TAX-8. Other countries:** Norway VOEC (NOK 50,000), Switzerland (CHF 100,000 worldwide), Australia (A$75,000),
  Canada (CAD 30,000), India (likely from the first sale), and many more [TX-4]-[TX-8]. Turn on Stripe Tax threshold
  monitoring [TX-17] or restrict sales to countries where registered. **[ACCOUNTANT]** (from TX T7)
- [ ] **TAX-9. US sales tax, state by state:** each state sets its own nexus threshold and SaaS taxability
  [TX-9a]-[TX-9c]; a foreign seller below every threshold has no duty to collect. Monitor; register only where crossed.
  **[ACCOUNTANT]** (from TX T8)

### 3.5 Uploads and terms

- [ ] **UPL-7. US DMCA designated agent** (cheap enough for launch). Register at dmca.copyright.gov ($6 [TX-20b]),
  online only [TX-20]; the designation **expires after 3 years** (37 CFR 201.38, secondary [TX-20b]): a calendar
  reminder. Same agent details on the takedown page. A counter-notice route: restore 10-14 business days after a valid
  counter-notice unless the claimant sues (§512(g), **UNVERIFIED wording**). How far a non-US provider benefits:
  **UNVERIFIED**. **[LAWYER]** (from TX C4)
- [ ] **UPL-8. Repeat-infringer policy** (DMCA §512(i), good DSA practice): "accounts that repeatedly upload infringing
  material will be closed", plus a count in our records. **[LAWYER]** (from TX C5)
- [ ] **TRM-8. Business customers in Italy: specific approval of onerous clauses** (c.c. art. 1341(2)): clauses
  limiting liability, allowing withdrawal or suspension, or fixing the court need **specific written approval**; a
  second checkbox listing them, at least for business accounts (online validity **UNVERIFIED**). **[LAWYER]**
  (from TX L8)
- [ ] **TRM-9. EU Data Act switching (Chapter VI, arts. 23-31, since 2025-09-12):** the contract must allow switching
  and export: at most 2 months' notice, at least a 30-day retrieval period, switching charges falling to zero by
  2027-01-12 [TX-29] (secondary). The micro/small exemption in art. 7 does not cover this chapter [TX-29]; whether
  art. 31's lighter regime fits: **UNVERIFIED**. A termination-and-export clause and a real export (DEL-6). **[LAWYER]**
  (from TX L10)

### 3.6 Operations

- [ ] **BAK-10. Quarterly by-hand rebuild from nothing**, timed; the time is the measured RTO. (from OP B7)
- [ ] **MON-11. Metered-mode alerts:** a user's spending jump; a provider spending alert. (from OP C3)
- [ ] **UP-3. Status-page incident history.** (from OP F2)
- [ ] **UP-4. Deploys that don't kill sittings.** A sitting runs in a daemon thread that dies silently on deploy
  (`agents/app_service.py:252`). Drain first: stop new sittings, wait or warn, restart; announce long windows.
  (from OP F3)
- [ ] **ABU-8. Metered money caps:** per-sitting and per-month, checked before each model call; when a cap stops a
  sitting, say so in plain words (not a running cost display); a spending limit or alert on **each** provider org
  account (which providers offer a hard limit: **UNVERIFIED**). (from OP G4)
- [ ] **ABU-9. DSA notice-and-action:** the operations note put it here "if it applies"; the tax/terms note says it
  applies from the first outside upload. This checklist follows the stricter reading: it is UPL-2, at launch.
  (from OP G6; TX C2)
- [ ] **SEC-9. A paid penetration test.** (from OP J8)
- [ ] **DEL-8. The self-service "Download my data" button** if not done at launch (DEL-6). (from OP I1)
- [ ] **DEL-9. Usage and invoices kept for the accountant (when payments start).** Keep invoice and usage rows linked
  to a pseudonymous id and drop the content; with a MoR, the MoR holds most payment records. How long and in what
  form: **[ACCOUNTANT]**. Conflicts with deletion (DEL-1) and 10-year records (TAX-7). **[ACCOUNTANT] [LAWYER]**
  (from OP H5; TX L6, T10)

---

## 4. Later (each with its trigger)

| ID | Item | Trigger or date | Marks | From |
|---|---|---|---|---|
| AI-12 | **Formal Art. 6(3)/6(4) "not high-risk" assessment and registration** (Art. 6(4), 49(2); the Omnibus simplified the registration content but kept it [AI-S2][AI-S3]); watch for the final classification guidelines [AI-S8] | **Before 2 Dec 2027** (Annex III obligations moved there [AI-S2]); earlier if marketing turns to summative exams | [LAWYER] | AA A6 |
| PRV-24 | **India** DPDP Act 2023 + DPDP Rules 2025 (notified 13 Nov 2025; consent-manager rules 13 Nov 2026; **core duties from 13 May 2027**, secondary sources; meity.gov.in did not resolve). Applies to offering services to people in India (Act s.3, UNVERIFIED wording). Notice and consent in the Act's form, breach reporting to the Board and each person, erasure at purpose end; transfers allowed except to blacklisted countries (s.16, UNVERIFIED) | By May 2027, if Indian users | [LAWYER] | PR R-08 |
| PRV-25 | **California CCPA/CPRA**: very likely not. Thresholds (CPPA FAQ): gross revenue ≥ USD 26.625M (from 1 Jan 2025), or buying/selling/sharing data of ≥ 100,000 Californians, or ≥ 50% of revenue from selling/sharing data. Re-check each January (CPI-adjusted every two years) | Revenue or user count | — | PR R-03, §0.10 |
| PRV-26 | **Other US state privacy laws** (Virginia, Colorado, Texas, …): probably not; per-state thresholds UNVERIFIED, not researched | When US revenue matters | [LAWYER] | PR R-04 |
| PRV-27 | **Australia** Privacy Act 1988: probably **exempt** as a small business (turnover ≤ AUD 3M, OAIC) unless trading in personal information; the statutory tort for serious invasions of privacy (from 10 June 2025) reaches further (OAIC; reach to an overseas business UNVERIFIED); the 2024-25 reform debate on removing the exemption not checked | Turnover nears AUD 3M or the exemption is repealed | [LAWYER] | PR R-07 |
| PRV-28 | **South Africa** POPIA: only if we use means in South Africa (s.3), e.g. a server there; serving SA users from the EU likely doesn't trigger it (secondary). If it applies: register an Information Officer | SA infrastructure or entity | [LAWYER] | PR R-09 |
| PRV-29 | **Digital Omnibus (GDPR part)**: would raise the Art. 30 threshold to 750; status after mid-2026 UNVERIFIED | When adopted | — | PR G-07, §0.8 |
| STU-7 | **Any feature that reads Moodle results, analytics or gitsync attempts breaks "no student data"**: reopen the DPIA (PRV-7) and the AI Act assessment (AI-5) **before** building it | Such a feature is proposed | [LAWYER] | PR S-06; AA A6 |
| TP-8 | **Payment processor** (usually a separate controller for card data) | Payments | [LAWYER] [ACCOUNTANT] | PR §5.2 |
| TP-9 | **Forgejo hosts** (Codeberg, a school's own server): the teacher's own host, nothing new to sign | Forgejo ships | — | PR §5.2 |
| SUP-4 | **A ticket tool or chat widget**: becomes a subprocessor; plain e-mail first | Volume needs it | [LAWYER] | OP K4; PR §5.2 |
| A11Y-12 | **Paid sessions with disabled users** (maths teachers using screen readers are the hardest case), yearly | After launch, yearly | — | AA B9 |
| A11Y-13 | **Re-check the EAA microenterprise exemption** (under 10 staff and €2M [TX-31]) | Team or turnover grows | [LAWYER] [ACCOUNTANT] | TX L12; AA B1 |
| UPL-9 | **Educational-use exceptions are not ours to promise** (L. 633/1941 art. 70; Directive 2019/790 art. 5; tied to conditions and the institution, the teacher's to claim, UNVERIFIED scope): never say "uploading textbooks is allowed for teaching" | Any marketing or UI copy on uploads | [LAWYER] | TX C9 |
| ABU-10 | **Signup checks beyond invite-only:** per-IP signup rate limit, minimum GitHub account age or verified e-mail (UNVERIFIED that GitHub exposes these usefully), CAPTCHA only if abuse appears | Opening sign-up | — | OP G5 |
| SEP-10 | **A separate process or container per user**: agents run no user code (Maxima runs in the STACK-API container), so shared workers are acceptable (`webapp/ground_single_user.md` §3) | A feature runs user-supplied code, or a contract demands it | — | OP A10 |
| OPS-L1 | **NIS2**: the Commission says "as a rule, medium-sized and large entities" are in scope [OP-S6]; a micro business is probably out (ESTIMATE) | Growth to medium size | [LAWYER] | OP §1 |
| OPS-L2 | **Cyber Resilience Act**: reporting duties from 11 Sept 2026 apply to "manufacturers ... of products with digital elements" [OP-S8]; pure SaaS is out unless it is the remote processing of such a product (CRA recital 12 via law-firm summaries, UNVERIFIED at source) | A downloadable plugin or desktop tool | [LAWYER] | OP §1 |

---

## 5. Reference tables

### 5.1 What data the app will hold (the data map)

From the tech plan (`webapp/tech_plan.md` lines 27, 41-42, 99, 246, 301, 318) and today's code. (from PR §1)

| Data | About whom | Where | Personal data? | Notes |
|---|---|---|---|---|
| Account: GitHub/Forgejo user id, display name, e-mail (optional) | the teacher | Postgres `users` (`tech_plan.md:246`) | Yes | From GitHub App login (D7) |
| Encrypted API keys (BYOK) | the teacher | Postgres, envelope-encrypted, KMS (D8) | Yes (a credential) | Never sent back to the browser |
| Transcripts: messages, agents' **thinking**, tool calls | teacher's content | Postgres `run_events`; today a per-session `.jsonl` (`agents/session.py:68-71`) | Yes when it names people; always "about" the teacher | Thinking quotes the plan and files |
| Plans, drafts, questions (XML) | teacher's content | Postgres drafts; the bank = the teacher's own git repo | Rarely (author names, comments) | Bank under the teacher's account |
| Uploaded files, extracted text, chunks, vectors | teacher's content; possibly third parties (textbook authors; **students if the rule is ignored**) | Object storage + Postgres + pgvector (`tech_plan.md:318`) | Possibly | D9 |
| Usage and cost rows | the teacher | Postgres `usage_event` (`tech_plan.md:301`) | Yes | Metering and invoices |
| Preview answers typed by the teacher | teacher | STACK-API through our server (D10); render/grade cache keyed by hash (`webapp/research_preview_proxy.md` §2.3, line 178) | Normally no | STU-2 |
| Error reports | teacher + anything in a stack frame | Sentry EU (`tech_plan.md:889`) | Yes | Sentry account data stays in the US |
| Server logs / stdout | everything printed | VM / log aggregator | Yes today | `agents/backend.py:876-902` prints every token; off in hosted mode (`webapp/ground_single_user.md` D4) |
| Backups | all of the above | Bucket at another provider (`tech_plan.md:115`) | Yes | Window stated (PRV-8) |
| Billing (later) | payer | MoR / payment processor + Postgres | Yes | Tax retention **[ACCOUNTANT]** |

### 5.2 AI providers that see users' data

Our backends call Anthropic's Messages API (`agents/backend.py:870`, `messages.stream`) and, for everything else,
OpenAI-style `chat.completions` (`agents/openai_backend.py:485`); registered endpoints include xAI
(`agents/model_registry.py:212-213`), DeepSeek (`:237-238`), OpenRouter (`:83-84`) and a Qwen endpoint with no default
URL (`:268-269`). Both send the whole prompt (plan, file excerpts, question text, the conversation). (from PR §5.1;
AI Code signatories from AA; terms from TX C7)

| Provider | Trains on API data? | Default retention | Zero data retention | Contract / transfers | Terms that pass down | Source |
|---|---|---|---|---|---|---|
| **Anthropic** | No by default for commercial/API ("we will not use your inputs or outputs … to train"); exceptions: feedback the customer sends, opt-in programmes | Deleted "within 30 days"; up to 2 years for inputs/outputs flagged for Usage Policy violations; classifier scores up to 7 years | By sales agreement only, approved per organisation | DPA in the Commercial Terms; EEA/CH/UK customers contract with **Anthropic Ireland**; SCCs in the DPA (not read, UNVERIFIED); DPF status UNVERIFIED. Signed the AI Code of Practice providers' section [AI-S7] | Tell users output needs checking; no resale without approval [TX-23] | privacy.claude.com articles 7996866 (updated 1 July 2026), 7996868 (18 Aug 2026), 8956058 (9 June 2026); Commercial Terms (eff. 17 June 2025). A third-party page claims 7 days since Sept 2025: **contradicted by the official page (30)** |
| **xAI** (the docs now say "SpaceXAI"; entity UNVERIFIED) | "never trains on your API inputs or outputs without your explicit permission" | 30 days, "for auditing purposes in the event of suspected abuse" | **Self-serve** for team admins "where available"; disables request logging, stateful Responses, Files, Collections, Batch, deferred completions, stored media. We use none (`chat.completions` only); prompt-caching effect UNVERIFIED | Security FAQ: SOC 2 Type 2 and a BAA, **no DPA on that page**; US-only via `us.api.x.ai`; no EU endpoint. **Not** a Code of Practice signatory [AI-S7] | Don't represent Output as human-generated (UNVERIFIED wording) [TX-25] | docs.x.ai/docs/resources/faq-api/security |
| **OpenAI** (if used directly, e.g. embeddings) | Not used for training "unless you explicitly opt in" (since 1 March 2023) | Abuse-monitoring logs "up to 30 days" | ZDR / Modified Abuse Monitoring by approval; chat/completions and responses eligible | EU data residency needs approval + a Modified Retention amendment. Signed the Code [AI-S7] | Customer owns output; may not be unique [TX-24] | developers.openai.com/api/docs/guides/your-data |
| **OpenRouter** (a router) | "does not use your Inputs or Outputs for model training"; opt-in 1% discount programme off by default | Does **not store prompts/responses** by default; stores metadata | `zdr: true` per request or account-wide; assumes an endpoint retains and trains when it can't verify. **The downstream provider's policy still applies** | Data "may be transferred to our servers in the US"; SCCs; DPA availability UNVERIFIED | Check in writing (UPL-5) | openrouter.ai/docs/guides/privacy/data-collection; /docs/guides/features/zdr; openrouter.ai/privacy (updated 31 Aug 2026) |
| **DeepSeek** (own API) | Third-party summaries of the policy (updated 10 Feb 2026): may train, opt-out available | None published (third-party) | None published (third-party) | Data "stored in the People's Republic of China" (third-party summary; **official pages didn't load: UNVERIFIED**). Garante limitation order 30 Jan 2025 against Hangzhou and Beijing DeepSeek (official) | Check (UPL-5) | garanteprivacy.it docweb 10097450; meetily.ai/llm-privacy/deepseek (secondary) |
| **Self-hosted / user's own endpoint** (BYOK with a custom base URL; not in phase 2, ABU-6) | The user's choice | The user's | — | The user's provider; we only transmit. Say so in the notice. No marking guarantee (AI-3) | The user's | — |

### 5.3 Everyone else who sees users' data

(from PR §5.2)

| Third party | Role | What they see | Where | Contract | When | Notes |
|---|---|---|---|---|---|---|
| **GitHub** (login via GitHub App, D7; banks in the teachers' repos) | Most likely not our subprocessor for the bank (TP-5); a vendor for our own org account | Login identity; the repos the teacher installs the app on | US | GitHub Customer Agreement / DPA for paid plans (DPA page not readable, UNVERIFIED which plans) | Launch | **[LAWYER]** on the role |
| **Forgejo hosts** | The teacher's own host | Same | Host's country | The teacher's terms | Later | Keeps repo-agnosticism |
| **Hosting** (Hetzner DE/FI, or Scaleway FR) | Subprocessor | Everything at rest | EU | Hetzner DPA in-account; Scaleway DPA in console (current version UNVERIFIED) | Launch | `webapp/research_hosting.md` §Option A |
| **Backup storage** at a second provider | Subprocessor | Encrypted backups only | EU | That provider's DPA | Launch | Encrypt before upload |
| **KMS** for the key-encryption key (D8) | Subprocessor | Key material only | EU region | Provider DPA | Launch-phase 3 | `tech_plan.md:484` |
| **Sentry** (EU) or self-hosted GlitchTip | Subprocessor | Scrubbed error events | EU for events; **account data, org metadata, audit logs in the US** (Sentry docs) | Sentry DPA (not read) | Launch | GlitchTip removes the row |
| **Uptime monitor** (UptimeRobot / Better Stack) | Subprocessor (barely) | Our URLs and Michele's e-mail | Varies | Their DPA | Launch | No user data in heartbeats |
| **E-mail sender** | Subprocessor | Addresses, message text | Not chosen; prefer EU (UNVERIFIED which) | Their DPA | Launch if we send e-mail | Maybe unnecessary at first |
| **Embeddings** (D9) | Subprocessor if external | Uploaded text | Depends | Depends | With D9 | Self-host recommended; not Voyage unless opted out |
| **DNS / CDN / proxy** (e.g. Cloudflare) | Subprocessor if it terminates TLS | All traffic in clear at the edge | Global | Their DPA | Launch if used | Avoid, or list |
| **Merchant of record / payment processor** | Separate controller for payments | Billing data | — | — | Payments | **[LAWYER] [ACCOUNTANT]** |
| **Support tools** | Subprocessor | What users write | — | — | Later | Plain e-mail first |

### 5.4 Other countries' privacy laws at a glance

Ordered by how likely they are to bite; "Applies?" is orientation, not a ruling. Detail in §3.1 and §4. (from PR §4)

| Regime | Applies? | Stage | Lawyer |
|---|---|---|---|
| UK GDPR + DPA 2018 / DUAA 2025 | Yes if offered to people in the UK | Before scale (launch if UK testers) | [LAWYER] |
| Switzerland revised FADP | Yes for Swiss users | Before scale | [LAWYER] |
| California CCPA/CPRA | Very likely not | Later | — |
| Other US states | Probably not | Later | [LAWYER] |
| Brazil LGPD | Yes if offered there | Before scale | [LAWYER] |
| Canada PIPEDA (+ Quebec Law 25) | Yes for Canadians | Before scale | [LAWYER] |
| Australia Privacy Act | Probably exempt | Later | [LAWYER] |
| India DPDP | Yes if offered there | Later (by May 2027) | [LAWYER] |
| South Africa POPIA | Only with SA infrastructure | Later | [LAWYER] |
| Kenya DPA 2019 | Likely yes (education sector registers) | Before marketing there | [LAWYER] |
| Nigeria NDPA + GAID | Possibly | Before marketing there | [LAWYER] |
| Ghana Act 843 | Possibly (all controllers register) | Before marketing there | [LAWYER] |
| China PIPL | Avoid: not offered there | Launch (terms line) | [LAWYER] |

### 5.5 The "Who sees your data" page

Its specification is item TP-3 (§2.4); its content is §5.2 and §5.3.

### 5.6 Tax rules by country, and merchant-of-record options

"B2C" = sale to a private person; "B2B" = to a business with a valid tax number. (from TX §2.1-2.2)

| Where the buyer is | B2C rule for a seller in Italy | B2B rule | Source |
|---|---|---|---|
| **Italy** | Italian VAT, unless under the forfettario *franchigia* (then no VAT charged) | Same | [ACCOUNTANT] |
| **Other EU country** | Up to **€10,000 a year** of cross-border B2C TBE sales across the EU, Italian rules; above, the **buyer's country's VAT** via the **Union OSS** in Italy (quarterly return to Agenzia Entrate) | **Reverse charge** (VAT Directive Art. 44 + Art. 196); check VIES | [TX-1][TX-2] |
| **UK** | Non-UK seller: **register from the first sale**; no threshold | Reverse charge | [TX-3] |
| **Norway** | VOEC above **NOK 50,000** in 12 months; quarterly returns | Reverse charge (UNVERIFIED detail) | [TX-4] |
| **Switzerland** | Liable once **worldwide** turnover reaches **CHF 100,000**; then register from the first Swiss supply, appoint a Swiss tax representative | — | [TX-5] (secondary; ESTV page not read: UNVERIFIED) |
| **Australia** | Register when GST turnover connected with Australia is **≥ A$75,000** | B2B not counted (UNVERIFIED detail) | [TX-6] (ATO page refused automated read; search snippets) |
| **Canada** | Simplified GST/HST registration above **CAD 30,000** in 12 months | B2C only | [TX-7] (secondary: UNVERIFIED on canada.ca) |
| **India** | OIDAR to non-business recipients: foreign supplier registers (GST REG-10), pays IGST; threshold believed **zero**: **UNVERIFIED** | Recipient pays | [TX-8] |
| **USA** | **Sales tax, state by state.** Since *Wayfair* (2018) states may tax remote sellers above an "economic nexus" threshold (South Dakota's was US$100,000 or 200 transactions). SaaS taxability differs: New York taxes remote access to prewritten software [TX-9b]; Texas taxes 80% of a "data processing" charge, US$500,000 nexus [TX-9c] (secondary) | Often exempt with a resale or exemption certificate (UNVERIFIED) | [TX-9a][TX-9b][TX-9c] |

Dozens of countries tax foreign digital sellers; Stripe lists more than 80 [TX-14].

| | **Stripe Managed Payments (MoR)** | **Paddle (MoR)** | **Lemon Squeezy (MoR)** | **FastSpring (MoR)** | **Stripe + Stripe Tax (we are the seller)** |
|---|---|---|---|---|---|
| Seller on the receipt | "Sold through Link" [TX-14] | Paddle | Lemon Squeezy | FastSpring | **Us** |
| Takes off our hands | VAT/GST/sales tax in 80+ countries: calculates, collects, **registers, files, remits**, invoices [TX-14]; fraud, disputes, transaction-level support, refunds within 60 days, regional cooling-off periods [TX-13][TX-14] | "Total adherence to sales tax and VAT rules", fraud, chargebacks, buyer support [TX-10] | VAT/sales tax, fraud [TX-11] | Payments, tax, fraud, compliance [TX-16] | **Only the calculation**; we register everywhere; threshold monitoring, partners file for extra [TX-17] |
| Price | **3.5%** on the tax-inclusive amount [TX-15], **plus** Stripe processing (Italian account: EEA standard cards 1.5% + €0.25; UK 2.5% + €0.25; international 3.15% + €0.25; +2% currency conversion) [TX-16b], **plus** Billing 0.7% [TX-16b] | **5% + 50¢**, "no monthly fees"; ask for products under $10 [TX-10] | **5% + 50¢** [TX-11]; fees page: +1.5% non-US buyer, +1.5% PayPal, +0.5% subscriptions, 1% payout to a non-US bank [TX-11b] | Negotiated [TX-16] | Processing + Billing 0.7% + **Stripe Tax 0.5%** (no-code) or €0.45 per API transaction [TX-17] + filing partners + accountant |
| Usage-based billing | Subscriptions and one-time through Checkout and Payment Links [TX-13c]; **metered prices UNVERIFIED**; no invoice items on a Customer, no one-off invoices outside the period [TX-13] | **Not native** ("coming soon"); sell **prepaid credits as one-time products** [TX-10b] | Native usage records, **charged at renewal** [TX-11c] | UNVERIFIED | Stripe Billing meters (`webapp/research_usage_billing.md`) |
| Status | Live; Italy a seller country; eligibility review [TX-13] | Live | Bought by Stripe (July 2024), moving users to Managed Payments (post 2026-01-28) [TX-12] | Live | Live |
| Caveats | "Fully automated" products only, no human services; Link shown as seller; no custom checkout domain [TX-13][TX-14] | Paddle is the seller | **Don't start new here** | Sales call | All registrations ours |

Rough cost on a €20/month subscription paid by an EU consumer card, VAT included (ESTIMATE): Stripe Managed Payments
≈ €1.39 (≈7%); Paddle ≈ €1.43 (≈7%); Stripe + Stripe Tax ≈ €0.89 (≈4.5%) **plus** OSS and UK filings and accountant time.

### 5.7 EU AI Act dates (as the AI Act note verified them)

(from AA §0)

| Fact | Status | Source |
|---|---|---|
| AI Act = Regulation (EU) 2024/1689, OJ 12.7.2024 | verified | [AI-S1] |
| "Digital Omnibus on AI" = **Regulation (EU) 2026/1744** of 8 July 2026, OJ 24.7.2026, in force 27.7.2026 | verified (OJ text, its Art. 4) | [AI-S2] |
| **Art. 50 applies from 2 August 2026**; the Omnibus did not move it | verified: Art. 113 + Guidelines para (153) | [AI-S1][AI-S3][AI-S4] |
| Art. 50(2) transition **only for systems on the market before 2 Aug 2026**, comply by **2 Dec 2026** (new Art. 111(4)); 50(1) still from 2 Aug 2026 | verified | [AI-S2][AI-S3][AI-S4] para (153) |
| → **Our app gets no transition** | inference | |
| Art. 4 (AI literacy) since 2 Feb 2025, softened to "support the development" | verified (2026/1744 Art. 1(5)) | [AI-S2][AI-S3] |
| High-risk (Annex III) obligations moved to **2 Dec 2027** (Annex I products: 2 Aug 2028) | verified | [AI-S2] |
| Art. 50 Guidelines C(2026) 5054: content approved 20.7.2026, applicable once formally adopted in all languages; non-binding | verified; formal adoption since **UNVERIFIED** | [AI-S4] |
| Code of Practice on Transparency of AI-generated Content, final 10 June 2026; Anthropic, OpenAI, Google, Mistral signed the providers' section; **xAI not on the list** (updated 24.9.2026) | verified | [AI-S6][AI-S7] |
| High-risk classification guidelines: **draft**, 19 May 2026 | verified as draft; final **UNVERIFIED** | [AI-S8] |
| European Accessibility Act applies from 28 June 2025 | verified (Art. 2(2), 31) | [AI-S9] |
| EN 301 549 **v4.1.1** (Sept 2026) on **WCAG 2.2**, not yet cited in the OJ; **v3.2.1 (WCAG 2.1)** stays the reference until then | verified (AccessibleEU, 7.9.2026) | [AI-S11] |

The tax/terms note had marked the grace period UNVERIFIED from a secondary source [TX-30]; the AI note's reading of
the Official Journal supersedes it. The Commission's Art. 50 FAQ (last update 24.7.2026) [AI-S5] is a further
reference.

### 5.8 Art. 50(2): which of our outputs need a machine-readable mark

(from AA A3)

| Output | In scope? | Argument | Source |
|---|---|---|---|
| **Chat replies** (free text, often over 200 tokens) | Probably yes | Text a person reads. Counter-argument: an intermediate stage of a workflow whose final output is the question; para (68) lets "closed loop … product development workflows" mark only the final output, but its examples are film, games, advertising | [AI-S4] |
| **Agent thinking** | No | Para (63): "intermediate processing steps such as reasoning and chain of thought" are not synthetic content | [AI-S4] |
| **The question** (Moodle XML: markup, Maxima, plus question text, feedback and worked solution students read) | **Genuinely uncertain** | Para (68) excludes "source code … markup … intended to be interpreted … by a computing system", including integral "natural-language comments"; Moodle XML exists to be imported. Against: the question text is the main human-read content, and the Code's glossary treats text inside HTML files ("containerised text") as in scope | [AI-S4][AI-S6] |

The business-to-business exception (para (87)) needs output "not intended to be shared outside the company";
questions go to students, so it doesn't fit.

What the Code of Practice expects (voluntary, but "the only Union-wide recognised practical framework", para (146))
[AI-S4][AI-S6]: free-form text, one layer, an imperceptible watermark (1.1.2), with "very short text" under 200 tokens
excepted; containerised text, two layers, digitally signed metadata (1.1.1) plus a watermark; logging or
fingerprinting allowed as an extra but "not considered sufficient" alone (1.1.3); a detection tool (Commitment 2);
terms forbidding removal of marks (1.2(b)); downstream providers **may rely on the upstream model provider's marking**,
"without prejudice to [their] ultimate responsibility" (Measures 1.1, 4.2; Guidelines para (74)). Paragraphs of the
Guidelines also cited by the AI note: (10), (30), (144).

### 5.9 The breach runbook (one page; print it)

(from OP §3)

**Clock.** 72 hours from becoming "aware": "a reasonable degree of certainty that a security incident has occurred
that has led to personal data being compromised" [OP-S3 ¶31]. A short investigation is allowed but "should begin as
soon as possible" [OP-S3 ¶34]. Weekends count. If facts are missing, notify "in phases" (Art. 33(4) [OP-S2]).

1. **Hour 0: write it down.** Open a breach-register entry (INC-3): who reported, when, what is known, the time of
   awareness and why.
2. **Contain (first hour).** Kill switches (INC-2): pause sittings, disable repo writes, disable the user, rotate keys.
   Keep evidence: snapshot logs, don't wipe the server.
3. **Assess (by hour 24).** Which data (accounts, transcripts, uploads, BYOK keys, GitHub tokens)? Whose? How many?
   Encrypted with the key intact [OP-S3 ¶76]? Risk to people: none, risk, or high (EDPB section IV [OP-S3]).
4. **Decide and notify (by hour 72).**
   - *Controller, and there is a risk:* notify the lead authority (Garante: online procedure [OP-S5]); with no EU
     establishment, every authority where affected users live [OP-S3 ¶73]. **[LAWYER]** on the phone first if
     possible.
   - *Processor for an institution:* notify it "without undue delay" [OP-S2], in phases [OP-S3 ¶45] (the DPA's fixed
     time, PRV-4); it notifies its authority.
   - *High risk to people:* e-mail them "without undue delay" (Art. 34(1) [OP-S4]), unless Art. 34(3)(a) applies
     (unintelligible, e.g. encrypted) [OP-S4].
   - *Unlikely to result in a risk:* no notification; **record the reasoning** (Art. 33(5) [OP-S2]).
   - *Non-EU users affected:* check the other clocks (INC-1): Brazil 3 working days, UK 72 h, Canada as soon as
     feasible, India from May 2027.
   - *A user's API key or GitHub token exposed:* tell that user at once to revoke it, whatever the above says (INC-7).
5. **Recover.** Fix the cause, restore if needed (then replay deletions, BAK-6), add the regression test with the fix
   (CLAUDE.md).
6. **After (within 2 weeks).** A short write-up: timeline, cause, what worked, what changes; update the runbook; a
   status-page note if users were affected.

### 5.10 Account deletion map

(from OP §4; PR G-09)

| # | Where the user's data lives | How it is erased | When |
|---|---|---|---|
| 1 | Postgres: user, identities, repo connections, encrypted API keys, settings | `DELETE` under the tenant id; also delete the wrapped data key | Job, minutes |
| 2 | Postgres: sittings, transcripts with thinking, events | `DELETE`, then VACUUM | Job |
| 3 | Postgres: files, pages, chunks, vectors (D9); full-text index goes with the rows | `DELETE`, then VACUUM (HNSW pages linger, `webapp/research_uploads.md` §7.5) | Job |
| 4 | Object storage: uploads and derived files | Delete the prefix; the live bucket is **unversioned** (`tech_plan.md:1123`), or expire old versions | Job (+ version window) |
| 5 | Disk: clones, worktrees, scratch clones | Delete `<root>/u/<user>/` | Job |
| 6 | Postgres: usage and invoices | Keep under a pseudonymous id for the accounting period **[ACCOUNTANT]** | Per law |
| 7 | Backups | Expire on schedule (30 days, BAK-5); tombstones replayed after any restore (BAK-6) | ≤ retention |
| 8 | Application logs | Expire (14-30 days); ids only (MON-7) | ≤ retention |
| 9 | Sentry events | Expire by plan retention; deletion by user id **UNVERIFIED** | ≤ retention |
| 10 | AI providers | BYOK: the user's contract. Metered: the provider's retention (30 days default at Anthropic, xAI, OpenAI, §5.2; others UNVERIFIED), or ZDR; in the privacy notice **[LAWYER]** | Provider's terms |
| 11 | Support mailbox | Delete threads unless needed for a legal claim **[LAWYER]** | By hand |
| — | **Not ours:** the user's repos, branches, PRs, issues on GitHub or Forgejo; commits by our App stay in their history | Untouched; the confirmation page says so | — |

### 5.11 Isolation tests to write

(from OP §5) Tests 1-5 need no Postgres; 6-9 need the `-m db` marker (SEP-9).

1. **Fail-closed session:** in server mode, code reached without `use_session()` raises, never falls back to `.env`
   (`agents/session.py:180-203`).
2. **Every route, two users:** walk the FastAPI route table, call each id-taking route as user B with user A's id,
   expect 404; fail when a new route has no rule.
3. **Paths:** hand-edit save, file download and every disk route refuse `../`, absolute paths and symlinks out of the
   user's root (SEP-6).
4. **Git environment:** a subprocess spy asserts `env=` with that user's token, empty `GH_CONFIG_DIR`,
   `GIT_TERMINAL_PROMPT=0` and a timeout (SEP-7).
5. **Secret canary** (MON-9).
6. **RLS present:** a catalogue query asserting `relrowsecurity` and `relforcerowsecurity` on every table with a
   `tenant_id`, and that `app` is not the owner and has no `rolbypassrls`.
7. **RLS works:** as `app` with no tenant: zero rows; with tenant B: none of A's; after the transaction, on the same
   pooled connection: zero rows (the `SET LOCAL` / empty-string case, SEP-3).
8. **Search scoping:** B's keyword and vector search never returns A's chunks, even with a query copied from A's text.
9. **Presigned links:** B can't get a link for A's file (404); links stop working after expiry.
10. **Deletion** (DEL-5).

---

## 6. Flags

### 6.1 Problems found with already-decided items (D6-D11)

- **D6 (FastAPI on `agents/app_service.py` + the event stream):** a sitting runs in a daemon thread that dies silently
  on deploy (`agents/app_service.py:252`, UP-4); a crash puts the full traceback into the event stream
  (`agents/app_service.py:351`, MON-2); the hand-edit save trusts a client-supplied `bank_root`/`worktree_path`
  (`agents/app_service.py:618-619`, SEP-6). None blocks D6; all must be fixed in the service layer before it faces the
  internet. (OP)
- **D7 (GitHub App login):** refresh tokens last six months [OP-S19] and need D8-grade encryption; the revocation
  webhook (DEL-4), Dependabot and GitHub secret scanning are GitHub-only; Forgejo equivalents are **UNVERIFIED**, a
  repo-agnostic gap to close before Forgejo ships. GitHub's privacy role is a lawyer question (TP-5). (OP, PR)
- **D8 (encrypted BYOK keys):** the key-encryption key must not live in the database or its backups (BAK-3); every
  restore drill must prove it can decrypt (BAK-7); losing it means every user re-enters their keys. Today
  `Session.api_key` has no hidden `repr` (`agents/session.py:112`) and falls back to `.env`
  (`agents/session.py:109-112`). (OP, PR)
- **D9 (uploads as searchable context):** starts DSA duties at once (UPL-2, no small-business exemption
  [TX-18][TX-19]); opens a prompt-injection route to repo writes (ABU-1/2; issue bodies already do today,
  `concierge.py:353`); brings copyright (UPL-1, UPL-4) and the student-data risk (STU-5, STU-6); an external embedding
  service would add a subprocessor, and Voyage trains by default (TP-4). (TX, OP, PR)
- **D10 (STACK preview through our server):** the compose file publishes `3080` on the host
  (`stack-api/docker-compose.yml:18-19`); production must be internal only (ABU-7). The preview cache must not keep
  typed answers (STU-2). STACK's MathJax 2.7.7 accessibility is unknown (A11Y-10). (OP, PR, AA)
- **D11 (per-user banks, workspaces, runs surviving refresh):** persisting runs means persisting **transcripts with
  the agents' thinking**: personal and possibly copyrighted content, so it needs export, deletion, RLS and a retention
  decision (§7). If banks were ever hosted on **our** servers (e.g. our own Forgejo), we would become their host: DSA,
  takedown, deletion, backups. Workspaces for institutions make the processor role (PRV-1, PRV-4) the normal case.
  (OP, TX, PR)
- **Pricing option "we provide the model and meter it" (open, not decided):** Anthropic's no-resale clause [TX-23],
  a tax on revenue taxing passed-through model costs (TAX-4), the MoR's metered-price support (UNVERIFIED), and
  provider-by-provider DPA/ZDR differences (TP-1) all weigh against it at the start. BYOK has none of these problems.

### 6.2 Michele's standing rules touched by this checklist

- **Agents' thinking visible in the chat:** makes screen-reader design harder (A11Y-3), makes transcripts heavier
  personal data (D11 flag), and is **not** synthetic content under Art. 50 (para (63) [AI-S4]). Compatible, with care.
- **No running cost display during a run:** fine legally if the unit price is shown **before** purchase and runs are
  capped by prepaid credit; postpaid metering with no visibility could raise consumer-pricing transparency issues
  (**UNVERIFIED**, **[LAWYER]**). A cap message ("your credit ran out") is not a running cost display (ABU-8). (TX
  flag 4; OP G4)
- **The bank stores only import-safe XML:** any AI provenance mark (AI-3) must survive `make_import_safe()`, the bank
  pre-commit hook and a Moodle import, and never make a file compact (UNVERIFIED that comments survive). (AA, TX flag 5)
- **No issue/branch/PR unless the user asks:** today enforced only by prompt words (`concierge.py:369, 495-521`); for a
  paying product it must be enforced in code (ABU-1). (OP)
- **Picking a question only previews it:** included in the keyboard walkthrough (A11Y-8). (AA)
- **Stop always available:** an accessibility requirement too (A11Y-3); the git timeout (SEP-7) makes Stop actually
  stop hung git calls. (AA, OP)
- **Plain words:** GDPR Art. 12 asks for the same in privacy information (PRV-3). (PR)
- **No network call to Moodle:** the backbone of "no student data" (§2.3). (PR)
- **Agent prompts co-authored with Michele:** the new prompt lines (AI-2 "say you are an AI"; ABU-2 untrusted text)
  must be written with him. (AA, OP)
- **Tests need no Docker:** Postgres-backed isolation tests would change that rule (SEP-9); Michele's call. (OP)
- **Penalty 0, collapsed qtests, Moodle-like editor:** not affected; the editor's accessibility rules are A11Y-4.

### 6.3 Model-agnostic and repo-agnostic risks

**Model-agnosticism**
1. **Metered resale:** Anthropic forbids reselling without approval [TX-23]; if another provider allows it, the metered
   option becomes provider-dependent. (TX)
2. **DeepSeek:** the direct endpoint may have to be BYOK-only with a warning, or routed through another host (TP-2). (PR)
3. **AI Act marking:** relying on vendors' watermarks works only for Code signatories; xAI is not one [AI-S7]; a user's
   endpoint gives nothing. Our own post-generation layer keeps us model-agnostic (AI-3). (AA)
4. **xAI's "not human-generated" clause** may need passing down to teachers using Grok under our key (UPL-5). (TX)
5. **No user-typed endpoints in phase 2** (ABU-6) narrows "any OpenAI-compatible endpoint" to the fixed registry for a
   while. (OP)
6. **Spending limits** (ABU-8) depend on what each provider offers (UNVERIFIED). (OP)
7. **ZDR and DPAs differ per provider** (§5.2): a metered offering may have to exclude some models. (PR)
8. Mitigation used throughout: generate the "Who sees your data" page, the "About the AI" page and the provider-terms
   rows from the model registry (TP-3, AI-6, UPL-5).

**Repo-agnosticism**
1. GitHub-only pieces: the revocation webhook (DEL-4), App scopes (ABU-3), Dependabot and secret scanning (SEC-1/2).
   Forgejo equivalents, and Renovate/gitleaks on Forgejo, are **UNVERIFIED**. (OP)
2. Takedown covers "what we store"; each repo host has its own process. Nothing in the tax or terms work weakens
   repo-agnosticism. (TX)
3. Keeping banks in the user's own repo host keeps hosting duties with that host (D11 flag). (TX)

### 6.4 Where the four notes disagreed, and what this checklist does

1. **WCAG 2.1 vs 2.2:** the brief says 2.1 AA; the AI/accessibility note recommends 2.2 AA because EN 301 549 v4.1.1
   moved there [AI-S11]. Here: 2.1 AA is the floor, 2.2 AA the design target (A11Y-2).
2. **EAA timing:** the AI note wants the scope answer before launch; the tax note put the EAA "later" (likely exempt).
   Here: get the cheap written answer at launch (A11Y-1), recheck as we grow (A11Y-13).
3. **Art. 50 grace period:** the tax note marked it UNVERIFIED from a secondary source; the AI note verified it in the
   Official Journal. Here: the AI note's reading (§5.7). I did not re-read the OJ myself.
4. **Controller or processor for transcripts:** privacy says processor for teachers' content; operations says
   controller for a teacher's own account including transcripts (ESTIMATE). Left to the lawyer (PRV-1).
5. **"Before scale":** privacy ~1,000 users or wide sign-up; tax ~€10k or marketing beyond known users; operations
   ~50 paying users, a school contract or metered billing. Here: whichever comes first.
6. **Log retention:** 14 days (privacy) vs 14-30 days (operations). Here: 14-30, decide at launch (PRV-8).
7. **Breach notice to institutional customers:** a fixed 48 hours (privacy, ESTIMATE) vs "without undue delay, in
   phases" (operations, from the law). Here: both: the law's standard, with a fixed number in the DPA (PRV-4).
8. **Data export:** privacy wants the self-service button at launch; operations a manual export at launch, the button
   before scale. Here: manual at minimum at launch, button if cheap (DEL-6, DEL-8).
9. **AI provider retention:** operations marked it UNVERIFIED; the privacy note read the official pages (30 days at
   Anthropic, xAI, OpenAI). Here: the privacy note's table (§5.2).
10. **DSA status:** operations marked "hosting service" UNVERIFIED and put notice-and-action before scale; tax/terms
    says Art. 16 applies to every host from the first outside upload. Here: the stricter reading, at launch (UPL-2).
11. **Provider list on the "About the AI" page:** the AI note named Anthropic, xAI or a user endpoint; the registry
    also has OpenRouter, DeepSeek and Qwen (`agents/model_registry.py`). Here: generated from the registry (AI-6).

### 6.5 Gaps nobody researched

- Non-EU **accessibility** law (US ADA Title II for public universities, UK, others). (AA)
- Non-EU **breach** law beyond the deadlines in INC-1, and non-EU **AI** laws. (OP, AA)
- **Tax record-keeping** periods outside Italy. (OP)
- Italian AI law 132/2025's supervising authority for Art. 50; Italy's EAA transposition. (AA)
- US state privacy laws other than California; SOPIPA. (PR)

---

## 7. Decisions only Michele can make

1. The legal entity, and so the lead authority and tax regime (FND-1, TAX-2).
2. BYOK only at launch, or also metered (TAX-4, UPL-5, TP-1, §6.1).
3. DeepSeek: route through another host, BYOK-only with a warning, or not for EU users (TP-2).
4. A backup person for incidents (INC-5).
5. Backup retention: 30 days only, or monthly copies for a year (BAK-5).
6. Transcript retention: until deleted, or N months (PRV-8).
7. Deletion grace period: none, 7 or 14 days (DEL-2).
8. Support languages and response-time promise (SUP-1).
9. Postgres-backed isolation tests under a marker, and setting up CI (SEP-9, SEC-1).
10. Whether issue creation stays in the hosted product, behind a confirmation click (ABU-1).
11. Invite-only start (ABU-5).
12. Proprietary or open-source licence for the product code (UPL-6).
13. Which lawyer and which accountant, and when (FND-2, FND-3).
14. Whether the "AI-assisted" Moodle tag is on by default (AI-3).

---

## 8. Not verified (merged list)

**Law and regulators**
- The legal entity and its country, so the lead authority (Garante assumed). (PR, OP)
- GDPR article text from EUR-Lex (pages didn't render; Art. 12, 20, 28, 30, 32, 33, 34 checked on gdpr-info.eu, an
  unofficial mirror). SCC Decision 2021/914 page did not render. Exact wording of the DSA, VAT Directive, Consumer
  Rights Directive, Rome I, Brussels I bis and the voucher directive (EUR-Lex HTTP 202, empty body). Official texts of
  the DSA and CRA. (PR, TX, OP)
- Whether the DSA (hosting service) and CRA (recital 12) apply. AGCOM procedure scope. DMCA benefit for a non-US
  provider. (OP, TX)
- Digital Omnibus (GDPR part) status after mid-2026. (PR)
- Whether the Art. 50 Guidelines have been formally adopted; whether the high-risk guidelines are final. Whether we
  are a "provider" under BYOK. (AA, TX)
- Italian AI law 132/2025 and its authorities; the Italian EAA transposition; Commission Implementing Decision (EU)
  2018/1523. (AA)
- Whether teachers count as consumers. (TX)
- India DPDP dates (meity.gov.in did not resolve); Nigeria NDPC threshold and reach; Ghana fees and the foreign-company
  rule; Quebec Law 25 PIA wording; Australia's reach to overseas businesses; US state laws other than California;
  SOPIPA. (PR)
- UK: whether a non-UK controller pays the ICO fee; exact DUAA complaint deadline. (PR)
- Italian DPIA list items; Italian invoice retention (c.c. 2220 wording). (PR, TX)
- The EU (not UK ICO) position on data held in backups after erasure. (OP)

**Providers and vendors**
- Whether Anthropic, OpenAI, xAI, OpenRouter or Sentry are on the DPF list today. (PR)
- Anthropic's DPA text (SCC modules, subprocessor list); xAI's DPA location; OpenRouter's DPA availability; GitHub's
  DPA scope. (PR)
- DeepSeek's policy and API terms from the official site; all DeepSeek facts are secondary. (PR)
- Whether xAI ZDR affects prompt caching via `x-grok-conv-id`. (PR)
- Whether Anthropic's API output carries a text watermark. (AA)
- xAI and OpenAI terms pages (HTTP 403): from search snippets; ATO page (403). (TX)
- Whether Stripe Managed Payments supports metered prices; Paddle's withdrawal handling and contracting entity. (TX)
- India's OIDAR threshold being zero; Switzerland on ESTV; Canada on canada.ca. (TX)
- The seller's tax figures and the invoice format to a foreign MoR (IDEMS's accountant). (TX)
- Licences of the STACK docs and of the stackapi/goemaxima images. (TX)
- Sentry `send_default_pii` vs `data_collection` for our SDK version; deleting Sentry data by user. (OP)
- Uptime and status-page vendor prices; which providers offer hard spending limits. (OP)
- GitHub account age / e-mail verification for signup checks; whether we can uninstall the App for a user. (OP)
- Forgejo equivalents (authorisation-revoked event, token scopes); Renovate and gitleaks on Forgejo; gitleaks'
  licence. (OP)

**Technical**
- Whether `current_setting(name, true)` returns `''` rather than NULL after a `SET LOCAL` ends. (OP)
- The Tab-handling mechanisms of specific code-editor components. (AA)
- Whether `make_import_safe()`, the bank hook or Moodle import strip XML comments (provenance marks). (AA)
- How accessible STACK's MathJax 2.7.7 output and Parsons widget are. (AA)
- All ESTIMATE figures: RPO/RTO, log and audit retention, presigned-link lifetime, response times, the 30-day
  subprocessor notice, the 48-hour customer breach notice, the 7-day takedown target, the preview-cache expiry. (OP, PR,
  TX)

---

## 9. Sources (all accessed 2026-10-03 by the source notes)

### 9.1 Privacy note (cited by name in the text)

**EU**
- GDPR, Regulation (EU) 2016/679: https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng (did not render); article text checked at https://gdpr-info.eu/art-28-gdpr/ and https://gdpr-info.eu/art-30-gdpr/ (unofficial mirror)
- SCCs, Implementing Decision (EU) 2021/914: https://eur-lex.europa.eu/eli/dec_impl/2021/914/oj/eng (did not render)
- European Commission, adequacy decisions (updated through 23 July 2026): https://commission.europa.eu/law/law-topic/data-protection/international-dimension-data-protection/adequacy-decisions_en
- EDPB Guidelines 07/2020 on controller and processor: https://www.edpb.europa.eu/our-work-tools/our-documents/guidelines/guidelines-072020-concepts-controller-and-processor-gdpr_en
- EDPB Opinion 22/2024 on processors and sub-processors (adopted 9 Oct 2024): https://www.edpb.europa.eu/our-work-tools/our-documents/opinion-board-art-64/opinion-222024-certain-obligations-following_en
- WP248 DPIA criteria (endorsed by EDPB): https://www.edpb.europa.eu/our-work-tools/general-guidance/endorsed-wp29-guidelines_en ; Italy DPIA list opinion: https://www.edpb.europa.eu/system/files/documents/files/file1/2018-09-25-opinion_2018_art._64_it_sas_dpia_list_en.pdf
- DPF: General Court Latombe (3 Sept 2025) and appeal C-703/25 P, secondary: https://www.wilmerhale.com/en/insights/blogs/wilmerhale-privacy-and-cybersecurity-law/20251201-european-court-of-justice-to-review-challenge-to-eu-us-data-privacy-framework ; https://europeanmartech.eu/blog/eu-us-data-privacy-framework-2026-status
- Digital Omnibus, secondary: https://www.globalpolicywatch.com/2026/02/eu-regulators-issue-opinion-on-revisions-of-gdpr-and-other-data-laws/ ; https://www.noerr.com/en/insights/european-commission-proposal-for-simplification-of-gdpr-record-keeping-obligations-of-organisations-with-fewer-than-750-employees ; https://fasi.eu/en/articles/strategies/29051-european-parliament-gives-the-green-light-to-the-digital-omnibus-ai-package.html
- Garante, DeepSeek limitation (30 Jan 2025): https://www.garanteprivacy.it/home/docweb/-/docweb-display/docweb/10097450

**Model providers and vendors**
- Anthropic retention: https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data (updated 1 July 2026)
- Anthropic training: https://privacy.claude.com/en/articles/7996868-is-my-data-used-for-model-training (updated 18 Aug 2026)
- Anthropic ZDR: https://privacy.claude.com/en/articles/8956058-i-have-a-zero-data-retention-agreement-with-anthropic-what-products-does-it-apply-to (updated 9 June 2026)
- Anthropic Commercial Terms (eff. 17 June 2025): https://www.anthropic.com/legal/commercial-terms
- xAI security FAQ: https://docs.x.ai/docs/resources/faq-api/security
- OpenAI data controls: https://developers.openai.com/api/docs/guides/your-data
- OpenRouter data collection: https://openrouter.ai/docs/guides/privacy/data-collection ; ZDR: https://openrouter.ai/docs/guides/features/zdr ; privacy policy (updated 31 Aug 2026): https://openrouter.ai/privacy
- DeepSeek, secondary only: https://meetily.ai/llm-privacy/deepseek
- GitHub General Privacy Statement (eff. 27 Apr 2026): https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement
- Sentry data location, Hetzner/Scaleway DPAs: cited in `webapp/research_hosting.md` (§ Errors, Option A), same date
- Voyage training default, OpenAI embeddings retention: cited in `webapp/research_uploads.md` [S6], [S8]

**Other countries**
- UK: DUAA guidance https://www.gov.uk/guidance/data-use-and-access-act-2025-data-protection-and-privacy-changes ; ICO on DUAA https://ico.org.uk/about-the-ico/what-we-do/legislation-we-cover/data-use-and-access-act-2025/ ; ICO territorial scope https://ico.org.uk/media2/migrated/4031113/ic-327905-y2y5-knowledge-hub-territorial-scope.pdf
- Switzerland: FDPIC Art. 14 representatives https://www.edoeb.admin.ch/en/representatives-in-accordance-with-article-14-fadp ; cross-border https://www.edoeb.admin.ch/en/cross-border-transfer-of-personal-data
- California: CPPA FAQ https://cppa.ca.gov/faq.html
- US: FTC COPPA FAQ https://www.ftc.gov/business-guidance/resources/complying-coppa-frequently-asked-questions ; FERPA https://studentprivacy.ed.gov/faq/what-ferpa
- Brazil (secondary): ANPD Res. 19/2024 https://www.mattosfilho.com.br/en/unico/dpas-contractual-clauses/ ; Res. 15/2024 https://www.trenchrossi.com/en/legal-alerts/brazilian-data-protection-authority-anpd-publishes-regulation-on-notification-of-security-incident/ ; Res. 32/2026 mutual adequacy https://www.trenchrossi.com/en/legal-alerts/brazil-and-the-european-union-mutually-recognize-adequacy-in-personal-data-protection-resolution-no-32-dated-january-26-2026/
- Canada: OPC PIPEDA in brief https://www.priv.gc.ca/en/privacy-topics/privacy-laws-in-canada/the-personal-information-protection-and-electronic-documents-act-pipeda/pipeda_brief/ ; OPC breaches (updated 11 Aug 2025) https://www.priv.gc.ca/en/privacy-topics/business-privacy/breaches-and-safeguards/privacy-breaches-at-your-business/gd_pb_201810/ ; Quebec PIA (secondary) https://www.mccarthy.ca/en/insights/blogs/techlex/quebec-privacy-regulators-guide-law-25-compliant-privacy-impact-assessments
- Australia: OAIC small business https://www.oaic.gov.au/privacy/privacy-guidance-for-organisations-and-government-agencies/organisations/small-business ; OAIC statutory tort https://www.oaic.gov.au/privacy/your-privacy-rights/more-privacy-rights/statutory-tort-for-serious-invasions-of-privacy
- India (secondary; meity.gov.in unreachable): https://www.azbpartners.com/bank/update-indias-digital-personal-data-protection-framework-comes-into-effect/ ; https://www.scconline.com/blog/post/2025/11/14/meity-notified-digital-personal-data-protection-rules-2025/
- South Africa (secondary): https://www.dlapiperdataprotection.com/index.html?t=law&c=ZA
- Kenya: ODPC Guidance Note on Registration (Feb 2024, official PDF) https://www.odpc.go.ke/wp-content/uploads/2024/02/ODPC-Guidance-Note-on-Registration-of-Data-Controllers-and-Data-Processors.pdf
- Nigeria (secondary): https://www.afriwise.com/blog/guidance-notice-issued-by-the-nigerian-data-protection-commission-on-the-designation-of-data-controllers-and-processors-of-major-importance-and-the-requirement-for-registration-of-dcpmis ; GAID 2025 https://assets.kpmg.com/content/dam/kpmg/ng/pdf/2025/05/Review%20of%20the%20NDPA%20General%20Application%20and%20Implementation%20Directive%20(GAID)%202025.pdf
- Ghana: DPC https://dpc.gov.gh/ ; secondary https://www.dlapiperdataprotection.com/index.html?c=GH&t=law
- China (secondary): https://iapp.org/news/a/top-5-operational-impacts-of-chinas-pipl-part-1-scope-key-definitions-and-lawful-handling-of-personal-information

### 9.2 AI Act and accessibility note: [AI-S1]-[AI-S14]

EUR-Lex blocked automated fetching; the Official Journal texts were read from the EU Publications Office
(`publications.europa.eu/resource/celex/...`) and the consolidated post-Omnibus wording from the Commission's AI Act
Service Desk.

- [AI-S1] Regulation (EU) 2024/1689 (AI Act), OJ L 2024/1689, 12.7.2024. Official link: https://eur-lex.europa.eu/eli/reg/2024/1689/oj ; read via http://publications.europa.eu/resource/celex/32024R1689 . Used: Art. 2(1)(c), 3, 25(1), 50(5).
- [AI-S2] Regulation (EU) 2026/1744 (Digital Omnibus on AI), OJ L 2026/1744, 24.7.2026. Official link: https://eur-lex.europa.eu/eli/reg/2026/1744/oj ; read via http://publications.europa.eu/resource/celex/32026R1744 . Used: Art. 1(5) new Art. 4; Art. 111(4); Art. 113; Art. 4 (entry into force).
- [AI-S3] European Commission, AI Act Service Desk (consolidated text "as at 27 July 2026"): Art. 50 https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-50 ; Art. 4 …/article-4 ; Art. 6 …/article-6 ; Art. 111 …/article-111 ; Art. 113 …/article-113 ; Annex III …/annex-3 ; Art. 3 …/article-3
- [AI-S4] Commission, Guidelines on the transparency obligations under Art. 50, C(2026) 5054 final, 20.7.2026 (content approved; formal adoption pending at that date). Page: https://digital-strategy.ec.europa.eu/en/library/guidelines-transparency-obligations-providers-and-deployers-ai-systems ; Annex PDF: https://ec.europa.eu/newsroom/dae/redirection/document/131215 ; Cover note: …/131214 . Paragraphs cited: (10)-(11), (27), (30), (38), (40), (42), (63), (68), (74), (87), (90)-(92), (131), (144), (146), (152), (153).
- [AI-S5] Commission FAQ, Transparency obligations under Article 50 (last update 24.7.2026): https://digital-strategy.ec.europa.eu/en/faqs/transparency-obligations-under-article-50-ai-act
- [AI-S6] Code of Practice on Transparency of AI-generated Content (final, 10.6.2026). Page: https://digital-strategy.ec.europa.eu/en/policies/code-practice-ai-generated-content ; PDF: https://ec.europa.eu/newsroom/dae/redirection/document/129555 . Section 1, Measures 1.1-1.4, 4.1-4.2; glossary ("containerised text", "very short text").
- [AI-S7] Commission news, "Strong backing for the Code of Practice…" (31.7.2026, list updated 24.9.2026): https://digital-strategy.ec.europa.eu/en/news/strong-backing-code-practice-transparency-ai-generated-content
- [AI-S8] Draft Commission guidelines on the classification of high-risk AI systems (for consultation, 19.5.2026). Page: https://digital-strategy.ec.europa.eu/en/library/draft-commission-guidelines-classification-high-risk-ai-systems ; PDF: https://ec.europa.eu/newsroom/dae/redirection/document/128561 . Paragraphs cited: (70), (104)-(108), (220)-(225) and the 3(b) examples.
- [AI-S9] Directive (EU) 2019/882 (European Accessibility Act), OJ L 151, 7.6.2019. Official link: https://eur-lex.europa.eu/eli/dir/2019/882/oj ; read via http://publications.europa.eu/resource/celex/32019L0882 . Used: Art. 2, 3, 4(5), 13, 14, 31, 32.
- [AI-S10] Directive 2014/24/EU (public procurement), Art. 42(1). Official link: https://eur-lex.europa.eu/eli/dir/2014/24/oj ; read via http://publications.europa.eu/resource/celex/32014L0024
- [AI-S11] AccessibleEU (European Commission), "The European accessibility standard EN 301 549 has been updated", 7.9.2026: https://accessible-eu-centre.ec.europa.eu/content-corner/news/european-accessibility-standard-en-301-549-has-been-updated-2026-09-07_en
- [AI-S12] W3C, WCAG 2.2: https://www.w3.org/TR/WCAG22/ and "What's New in WCAG 2.2": https://www.w3.org/WAI/standards-guidelines/wcag/new-in-22/
- [AI-S13] W3C WAI-ARIA Authoring Practices, Tree View pattern: https://www.w3.org/WAI/ARIA/apg/patterns/treeview/
- [AI-S14] MathJax documentation, Accessibility (v4): https://docs.mathjax.org/en/latest/basic/accessibility.html

### 9.3 Tax, copyright and terms note: [TX-1]-[TX-31]

EUR-Lex refused automated reads (HTTP 202 challenge, empty body); EU-law article numbers come from knowledge plus
secondary sources, exact wording UNVERIFIED.

1. [TX-1] EU €10,000 threshold and OSS, summarised via Grant Thornton CZ, https://grantthornton.cz/en/news/changes-in-cross-border-electronic-commerce-in-the-eu-from-1-july-2021, and the Greek tax authority's OSS FAQ, https://aade.gr/sites/default/files/2026-08/FAQs_one-stop-shop-hlektroniko-emporio-EN.pdf (search snippets; the Commission's OSS pages returned 404). Legal basis: Council Directive 2006/112/EC arts. 44, 58, 59c, 196, https://eur-lex.europa.eu/eli/dir/2006/112/oj (not readable).
2. [TX-2] European Commission, VAT One Stop Shop portal, https://vat-one-stop-shop.ec.europa.eu/ ; [TX-2b] record keeping (10 years), https://vat-one-stop-shop.ec.europa.eu/one-stop-shop/record-keeping-and-audits-oss_en (via search; not opened).
3. [TX-3] HMRC, "The VAT rules if you supply digital services to private consumers" (updated 28 March 2022), https://www.gov.uk/guidance/the-vat-rules-if-you-supply-digital-services-to-private-consumers
4. [TX-4] Skatteetaten, VOEC, https://www.skatteetaten.no/en/business-and-organisation/vat-and-duties/vat/foreign/e-commerce-voec/ ; NOK 50,000 threshold via https://www.skatteetaten.no/en/business-and-organisation/vat-and-duties/vat/foreign/e-commerce-voec/register (search snippet).
5. [TX-5] Switzerland CHF 100,000 worldwide turnover: Avalara, https://www.avalara.com/vatlive/en/country-guides/europe/switzerland/swiss-vat-electronic-services.html (secondary).
6. [TX-6] ATO, "Non-resident businesses and GST", https://www.ato.gov.au/businesses-and-organisations/international-tax-for-business/non-resident-businesses-and-gst (search snippets; page returned 403).
7. [TX-7] Canada CAD 30,000: Avalara, https://www.avalara.com/blog/en/north-america/2021/07/canada-requires-non-resident-vendors-and-marketplaces-to-collect-gst-as-of-july-1.html (secondary).
8. [TX-8] CBIC OIDAR flier, https://cbic-gst.gov.in/hindi/pdf/e-version-gst-fliers/OIDAR_online%20version_online%20version_20_July_2017.pdf (search snippet).
9. [TX-9a] *South Dakota v. Wayfair*, 585 U.S. 162 (2018), https://www.supremecourt.gov/opinions/17pdf/17-494_j4el.pdf (summary via search). [TX-9b] NY TB-ST-128, https://www.tax.ny.gov/pubs_and_bulls/tg_bulletins/st/computer_software.htm (search snippet). [TX-9c] Texas 80% and US$500,000: Crowe, https://www.crowe.com/insights/tax-news-highlights/how-texas-sales-tax-affects-technology-companies (secondary).
10. [TX-10] Paddle pricing, https://www.paddle.com/pricing ; [TX-10b] Paddle for AI companies, https://developer.paddle.com/get-started/how-paddle-works/ai-companies/
11. [TX-11] Lemon Squeezy pricing, https://www.lemonsqueezy.com/pricing ; [TX-11b] fees, https://docs.lemonsqueezy.com/help/getting-started/fees ; [TX-11c] usage-based billing, https://docs.lemonsqueezy.com/help/products/usage-based-billing
12. [TX-12] Lemon Squeezy "2026 Update" (2026-01-28), https://www.lemonsqueezy.com/blog/2026-update
13. [TX-13] Stripe Managed Payments eligibility, https://docs.stripe.com/payments/managed-payments/eligibility ; overview, https://docs.stripe.com/payments/managed-payments ; [TX-13c] set-up, https://docs.stripe.com/payments/managed-payments/set-up
14. [TX-14] Stripe Managed Payments, how it works, https://docs.stripe.com/payments/managed-payments/how-it-works ; tax compliance, https://docs.stripe.com/payments/managed-payments/tax-compliance
15. [TX-15] Stripe Support, "Managed Payments pricing", https://support.stripe.com/questions/managed-payments-pricing
16. [TX-16] FastSpring pricing, https://fastspring.com/pricing/ ; [TX-16b] Stripe pricing for Italy, https://stripe.com/it-us/pricing
17. [TX-17] Stripe Tax pricing, https://stripe.com/tax/pricing
18. [TX-18] Regulation (EU) 2022/2065 (DSA), https://eur-lex.europa.eu/eli/reg/2022/2065/oj (not readable). Commission DSA Q&A, https://digital-strategy.ec.europa.eu/en/faqs/digital-services-act-questions-and-answers
19. [TX-19] DSA art. 19 scope (Section 3 only): Presencis, https://presencis.com/regulations/dsa/article-19/ ; YPOG briefing, https://www.ypog.law/hubfs/YPOG%20Briefing%20The%20Digital%20Services%20Act.pdf (secondary).
20. [TX-20] US Copyright Office, DMCA designated agent directory, https://www.copyright.gov/dmca-directory/ ; [TX-20b] $6 fee and 3-year renewal: Kelley Drye, https://www.kelleydrye.com/viewpoints/blogs/ad-law-access/dont-lose-your-dmca-safe-harbor-protection (secondary).
21. [TX-21] US Copyright Office, *Copyright and Artificial Intelligence, Part 2: Copyrightability* (January 2025), https://www.copyright.gov/ai/Copyright-and-Artificial-Intelligence-Part-2-Copyrightability-Report.pdf ; [TX-21b] conclusions as summarised by Lowenstein Sandler, https://www.lowenstein.com/news-insights/publications/client-alerts/us-copyright-office-issues-report-on-copyrightability-of-generative-ai-outputs-ai (the PDF was opened but its body text not read).
22. [TX-22] Legge 23 settembre 2025, n. 132, art. 25 (GU n. 223 of 2025-09-25): via https://www.lavoripubblici.it/news/intelligenza-artificiale-pubblicata-gazzetta-ufficiale-legge-ai-132-2025-36444 (secondary; Gazzetta Ufficiale not read).
23. [TX-23] Anthropic Commercial Terms of Service (effective 2025-06-17), https://www.anthropic.com/legal/commercial-terms
24. [TX-24] OpenAI Services Agreement, https://openai.com/policies/services-agreement/ (search snippets; page returned 403).
25. [TX-25] xAI Enterprise Terms of Service, https://x.ai/legal/enterprise/terms-of-service (search snippets; page returned 403).
26. [TX-26] Regime forfettario thresholds: secondary sources citing Agenzia Entrate Circolare 32/E of 2023-12-05, e.g. https://www.dirittobancario.it/wp-content/uploads/2023/12/Circolare-Agenzia-delle-Entrate-5-dicembre-2023-n.-32-E.pdf
27. [TX-27] Forfettario and OSS: Fiscomania, https://fiscomania.com/regime-oss-e-regime-forfettario/ (secondary, citing Circolare 22/E/2016).
28. [TX-28] Regulation (EU) 2024/3228 (ODR platform discontinued from 2025-07-20), https://eur-lex.europa.eu/eli/reg/2024/3228/oj/eng ; Bird & Bird, https://www.twobirds.com/en/insights/2025/global/the-end-of-the-european-online-dispute-resolution-platform
29. [TX-29] Data Act Chapter VI: William Fry, https://www.williamfry.com/knowledge/data-act-deep-dive-part-3-switching-interoperability ; Bundesnetzagentur, https://bundesnetzagentur.de/EN/Areas/Digitalisation/DataAct/background/3-provider/start.html
30. [TX-30] AI Act art. 50: https://artificialintelligenceact.eu/transparency-rules-article-50/ (secondary; Omnibus grace period from search snippets).
31. [TX-31] Directive (EU) 2019/882 art. 4, https://www.legislation.gov.uk/eudr/2019/882/article/4

### 9.4 Operations note: [OP-S1]-[OP-S29]

- [OP-S1] PostgreSQL 18 docs, Row Security Policies: https://www.postgresql.org/docs/current/ddl-rowsecurity.html
- [OP-S2] GDPR Art. 33. EUR-Lex (https://eur-lex.europa.eu/eli/reg/2016/679/oj) returned an empty bot-check page (HTTP 202) to both WebFetch and curl. Text read on the unofficial mirror https://gdpr-info.eu/art-33-gdpr/ and cross-checked against the EDPB's quotation of Art. 33(3) [OP-S3 ¶49].
- [OP-S3] EDPB, Guidelines 9/2022 on personal data breach notification under GDPR, version 2.0, adopted 28 March 2023, ¶31, 34, 45, 49, 73, 76: https://www.edpb.europa.eu/system/files/documents/2023-04/edpb_guidelines_202209_personal_data_breach_notification_v2.0_en.pdf
- [OP-S4] GDPR Art. 34(1), 34(3)(a), via https://gdpr-info.eu/art-34-gdpr/ (unofficial mirror; EUR-Lex unreachable as in OP-S2).
- [OP-S5] Garante per la protezione dei dati personali, "Violazioni di dati personali (Data Breach)": https://www.garanteprivacy.it/it/data-breach (online procedure https://servizi.gpdp.it/databreach/s/, since 1 July 2021).
- [OP-S6] European Commission, NIS2 Directive page (updated 2 July 2026): https://digital-strategy.ec.europa.eu/en/policies/nis2-directive
- [OP-S7] OWASP GenAI, LLM06:2025 Excessive Agency: https://genai.owasp.org/llmrisk/llm062025-excessive-agency/ ; see also LLM01:2025 Prompt Injection, https://genai.owasp.org/llmrisk/llm01-prompt-injection/ (cited in `webapp/research_uploads.md`).
- [OP-S8] European Commission, CRA reporting obligations (updated 11 September 2026): https://digital-strategy.ec.europa.eu/en/policies/cra-reporting . SaaS scope from secondary summaries only, e.g. https://www.orrick.com/en/Insights/2026/09/EU-Cyber-Resilience-Act-New-Guidance-Clarifies-Scope-Reporting (law firm, not official).
- [OP-S9] PostgreSQL 18 docs, SET: https://www.postgresql.org/docs/current/sql-set.html
- [OP-S10] PostgreSQL 18 docs, System Administration Functions (`current_setting`): https://www.postgresql.org/docs/current/functions-admin.html
- [OP-S11] AWS S3 User Guide, Sharing objects with presigned URLs: https://docs.aws.amazon.com/AmazonS3/latest/userguide/ShareObjectPreSignedURL.html
- [OP-S12] pgBackRest User Guide (encryption, retention): https://pgbackrest.org/user-guide.html
- [OP-S13] ICO (UK), Right to erasure (backups "beyond use"): https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/individual-rights/individual-rights/right-to-erasure/ (UK GDPR guidance; indicative only for the EU).
- [OP-S14] GDPR Art. 32(1), via https://gdpr-info.eu/art-32-gdpr/ (unofficial mirror).
- [OP-S15] PostgreSQL 18 docs, Continuous Archiving and PITR: https://www.postgresql.org/docs/current/continuous-archiving.html
- [OP-S16] Sentry Python SDK, Scrubbing Sensitive Data: https://docs.sentry.io/platforms/python/data-management/sensitive-data/
- [OP-S17] OWASP Logging Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
- [OP-S18] GitHub Docs, Best practices for creating a GitHub App: https://docs.github.com/en/apps/creating-github-apps/about-creating-github-apps/best-practices-for-creating-a-github-app
- [OP-S19] GitHub Docs, Refreshing user access tokens: https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/refreshing-user-access-tokens
- [OP-S20] NIST SP 800-61 Rev. 3 (April 2025): https://csrc.nist.gov/pubs/sp/800/61/r3/final
- [OP-S21] OWASP API Security Top 10 2023, API4 Unrestricted Resource Consumption: https://api-security.owasp.org/editions/2023/en/0xa4-unrestricted-resource-consumption
- [OP-S22] GDPR Art. 12(3), via https://gdpr-info.eu/art-12-gdpr/ (unofficial mirror).
- [OP-S23] GitHub Docs, Webhook events and payloads (`github_app_authorization`): https://docs.github.com/en/webhooks/webhook-events-and-payloads#github_app_authorization
- [OP-S24] GDPR Art. 20, via https://gdpr-info.eu/art-20-gdpr/ (unofficial mirror).
- [OP-S25] GitHub Docs, About Dependabot security updates: https://docs.github.com/en/code-security/dependabot/dependabot-security-updates/about-dependabot-security-updates
- [OP-S26] GitHub Docs, About secret scanning: https://docs.github.com/en/code-security/secret-scanning/introduction/about-secret-scanning
- [OP-S27] GitHub Docs, Requiring 2FA in your organization: https://docs.github.com/en/organizations/keeping-your-organization-secure/managing-two-factor-authentication-for-your-organization/requiring-two-factor-authentication-in-your-organization
- [OP-S28] CISA, Secure by Design: https://www.cisa.gov/securebydesign
- [OP-S29] RFC 9116, A File Format to Aid in Security Vulnerability Disclosure (April 2022): https://www.rfc-editor.org/rfc/rfc9116.html

---

## 10. Crosswalk: original item → this checklist

**Privacy (PR):** §0 points → §1; §1 data map → §5.1; G-01 → FND-1; G-02 → PRV-1; G-03 → PRV-2; G-04 → PRV-3;
G-05 → PRV-4, PRV-16; G-06 → PRV-5; G-07 → PRV-6, PRV-29; G-08 → PRV-7; G-09 → DEL-1, DEL-6, DEL-7, BAK-5, BAK-6,
§5.10; G-10 → PRV-8; G-11 → PRV-9; G-12 → INC-1, INC-3, INC-4; G-13 → note after PRV-15, MON-1; G-14 → PRV-10;
G-15 → PRV-11; G-16 → PRV-12; G-17 → PRV-13; S-01 → STU-1; S-02 → STU-2; S-03, S-05 → STU-5; S-04 → STU-6;
S-06 → STU-4, STU-7; S-07 → STU-3; R-01 → PRV-15, PRV-17; R-02 → PRV-18; R-03 → PRV-25; R-04 → PRV-26; R-05 → PRV-19;
R-06 → PRV-20; R-07 → PRV-27; R-08 → PRV-24; R-09 → PRV-28; R-10 → PRV-21; R-11 → PRV-22; R-12 → PRV-23;
R-13 → PRV-14; §5.1 → §5.2; P-01 → TP-1; P-02 → TP-2; P-03 → TP-7; P-04 → TP-6; §5.2 → §5.3, TP-4, TP-5, TP-8, TP-9;
§5.3 → TP-3; §6 → §2-4; §7 → §8.

**AI Act + accessibility (AA):** §0 → §5.7; A1 → AI-1; A2 → AI-2; A3 → AI-3, AI-11, §5.8; A4 → AI-10; A5 → AI-4;
A6 → AI-5, AI-12, STU-4, STU-7; A7 → AI-6; A8 → AI-7; A9 → AI-8; B1 → A11Y-1, A11Y-11, A11Y-13; B2 → A11Y-2;
B3 → A11Y-3; B4 → A11Y-4; B5 → A11Y-5; B6 → A11Y-10; B7 → A11Y-6; B8 → A11Y-7; B9 → A11Y-8, A11Y-11, A11Y-12;
B10 → A11Y-9, A11Y-11.

**Tax, copyright, terms (TX):** §0 → §1; T1 → TAX-1; T2 → TAX-2, FND-3; T3 → TAX-3; T4 → TAX-4; T5, T6 → TAX-5;
T7 → TAX-8; T8 → TAX-9; T9 → TAX-6; T10 → TAX-7, DEL-9; §2.1-2.2 → §5.6; C1 → UPL-1; C2 → UPL-2; C3 → UPL-3;
C4 → UPL-7; C5 → UPL-8; C6 → UPL-4; C7 → UPL-5, AI-9; C8 → UPL-6; C9 → UPL-9; L1 → TRM-1, STU-1; L2 → TRM-2, AI-9;
L3 → TRM-3; L4 → TRM-4; L5 → TRM-5; L6 → DEL-1, DEL-6, DEL-7, DEL-9; L7 → TRM-6; L8 → TRM-8; L9 → PRV-3, PRV-5,
PRV-10, PRV-12; L10 → TRM-9; L11 → AI-1, AI-3; L12 → A11Y-1, A11Y-13; L13 → TRM-7; §5 flags → §6; §6 → §8.

**Operations (OP):** §0 → §1; §1 → FND-1, PRV-1, UPL-2/3, OPS-L1, OPS-L2; A1-A9 → SEP-1-SEP-9; A10 → SEP-10;
B1-B6 → BAK-1-BAK-6; B7 → BAK-7, BAK-10; B8 → BAK-8; B9 → BAK-9; C1-C2 → MON-1-MON-2; C3 → MON-3, MON-11;
C4 → MON-4; D1-D6 → MON-5-MON-10; E1-E7 → INC-1-INC-7; F1 → UP-1; F2 → UP-2, UP-3; F3 → UP-4; G1 → ABU-1;
G2 → ABU-2; G3 → ABU-3; G4 → ABU-4, ABU-8; G5 → ABU-5, ABU-10; G6 → TRM-1, UPL-2, ABU-9; G7 → ABU-6; G8 → ABU-7;
H1 → DEL-1; H2 → DEL-2; H3 → DEL-3; H4 → DEL-4; H5 → DEL-9; H6 → DEL-5; I1 → DEL-6, DEL-8; I2 → DEL-7;
J1-J4 → SEC-1-SEC-4; J5 → SEC-5; J6 → SEC-6; J7 → SEC-7; J8 → SEC-8, SEC-9; K1 → SUP-1; K2 → SUP-2; K3 → SUP-3;
K4 → SUP-4; §3 → §5.9; §4 → §5.10; §5 → §5.11; §6 → §6; §7 → §7; §8 → §8.
