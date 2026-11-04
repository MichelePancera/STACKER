# Privacy checklist for the STACK question web app (worldwide, paying users)

Written 2026-10-03. **This is orientation, not legal advice.** Every point marked
**[LAWYER]** needs a data-protection lawyer; **[ACCOUNTANT]** needs an accountant.
Anything I could not check against an official page is marked **UNVERIFIED**. Code
claims cite `file:line` in `C:/Users/ACER/stack-agents-michele` (repo, read-only) or a
note in this scratchpad folder (`webapp/…`).

**When** column, three values:
- **P1** = before the first paying customer (invited free testers count too where noted)
- **SCALE** = before opening sign-up widely / marketing in that country / ~1,000 users
- **LATER** = when a trigger happens (named in the item)

---

## 0. The ten things to know first

1. **The biggest data flow is to the model providers, not to our hosting.** Every
   run sends the teacher's plan, uploaded-file extracts and question text to
   Anthropic, xAI, OpenRouter, DeepSeek or another endpoint
   (`webapp/research_hosting.md` §1 point 7). The privacy notice, the subprocessor
   list and the transfer paperwork are mostly about them.
2. **"No student data at all" is the single best design decision for privacy.** It
   keeps us out of children's data, FERPA, COPPA and most DPIA triggers. It has to
   be real in the code (section 3), not only a sentence in the terms.
3. **Two roles at once.** We are the *controller* for account, billing, security and
   usage data, and (most likely) a *processor* for the content a teacher puts in
   (uploads, plans, chats, questions). That means we need both a privacy notice
   *and* a customer Data Processing Agreement (DPA). **[LAWYER]** to confirm the
   split, especially for individual teachers who pay with their own card.
4. **BYOK vs metered changes who the model provider works for.** In "we provide the
   model", the provider is *our* subprocessor and we must list it and hold its DPA.
   In BYOK, the teacher has their own contract with the provider; whether the
   provider is then also our subprocessor is a legal question **[LAWYER]**. Design
   for the stricter reading: list every provider either way.
5. **DeepSeek's own API stores data in China** (third-party reading of its policy,
   official text UNVERIFIED), and Italy's Garante ordered DeepSeek to stop
   processing Italian users' data on 30 January 2025 (official). Offering DeepSeek's
   own endpoint in metered mode would make *us* exporters of EU data to China.
   **Model-agnosticism flag:** keep the *model* available but route it through a
   non-China host (for example an OpenRouter endpoint with ZDR), or offer the
   direct DeepSeek endpoint only in BYOK with a plain warning. Michele's decision.
6. **EU-US Data Privacy Framework (DPF) is valid today** (General Court dismissed
   Latombe on 3 Sept 2025), **but an appeal is pending at the Court of Justice
   (C-703/25 P)**; commentators expect no ruling before late 2026/2027. Rely on the
   Standard Contractual Clauses (SCCs) inside each US provider's DPA as the main
   transfer tool, treat DPF as a bonus, so a CJEU ruling doesn't stop the service.
7. **Erasure must reach seven places**, not one: Postgres rows, object storage
   (every version), extracted text/chunks/vectors, full-text index, logs (server,
   Sentry), backups (put "beyond use" + tombstone replay), and the model providers'
   own retention (30 days default at Anthropic, xAI, OpenAI). The teacher's own git
   bank is *theirs* to delete; say so plainly.
8. **Records of processing (Art. 30) are needed even though we are small**: the
   <250-employee exemption does not apply when processing is "not occasional", and
   ours is the core service. A one-page register is enough. (A Commission proposal
   would raise the threshold to 750; the GDPR part of the "Digital Omnibus" was not
   adopted as of mid-2026, UNVERIFIED whether that has changed.)
9. **Most non-EU regimes don't bite at our size, but three African ones register
   by default**: Kenya (education sector must register regardless of size, and the
   ODPC says it covers controllers *outside* Kenya processing data of people in
   Kenya), Nigeria (registration as "major importance" from >200 data subjects in
   six months, secondary sources), Ghana (all controllers must register). Do these
   before marketing there (IDEMS works in Africa). **[LAWYER]** in each country.
10. **California's CCPA almost certainly does not apply** (thresholds: USD 26.625M
    revenue, or buying/selling/sharing data of 100,000 Californians, or 50% of
    revenue from selling data; we meet none). Re-check yearly.

---

## 1. What data the app holds (the data map)

The first job of any privacy work: know what you hold, where, and for how long.
Based on the tech plan (`webapp/tech_plan.md` lines 27, 41-42, 99, 246, 301, 318)
and today's code.

| Data | Whose / about whom | Where it lives | Personal data? | Notes |
|---|---|---|---|---|
| Account: GitHub/Forgejo user id, display name, email (optional) | the teacher | Postgres `users` (`tech_plan.md:246`) | Yes | From GitHub App login (D7) |
| Encrypted API keys (BYOK) | the teacher | Postgres, envelope-encrypted, KMS (D8) | Yes (a credential) | Never sent back to the browser |
| Transcripts: chat messages, agents' **thinking**, tool calls | teacher's content | Postgres `run_events`; today a per-session `.jsonl` (`agents/session.py:68-71`) | Yes when it names people; always "about" the teacher | Thinking quotes the teacher's plan and files |
| Plans, drafts, questions (XML) | teacher's content | Postgres drafts; the bank = the teacher's own git repo | Rarely (author names, comments) | Bank lives at GitHub/Forgejo, under the teacher's account |
| Uploaded files, extracted text, chunks, vectors | teacher's content, possibly third parties (textbook authors, **students if the teacher ignores the rule**) | Object storage + Postgres + pgvector (`tech_plan.md:318`) | Possibly | D9 |
| Usage and cost rows | the teacher | Postgres `usage_event` (`tech_plan.md:301`) | Yes | Needed for metering and invoices |
| Preview answers typed by the teacher | teacher | STACK-API call through our server (D10); a render/grade **cache** keyed by hash (`webapp/research_preview_proxy.md` §2.3, line 178) | Normally no | See section 3 |
| Error reports | the teacher + anything in a stack frame | Sentry EU (`tech_plan.md:889`) | Yes | Account data at Sentry stays in the US even on EU region |
| Server logs / stdout | everything printed | VM / log aggregator | Yes today | `agents/backend.py:876-902` `print()`s every token of thinking and reply; must be off in hosted mode (`webapp/ground_single_user.md` D4) |
| Backups | all of the above | Bucket at another provider (`tech_plan.md:115`) | Yes | Retention window must be stated |
| Billing (later) | payer | Payment processor + Postgres | Yes | Out of scope now; tax retention rules apply **[ACCOUNTANT]** |

Two code facts that are privacy problems today and must not reach the hosted app:
- `agents/api_check_log.py:28-40` appends each STACK check, with a `topic` column, to
  one shared `experiments/api_check_log.csv`; `webapp/ground_single_user.md` C5 records
  that a caller passes **the whole plan text** as `topic`. One shared file mixing
  users' content = a confidentiality and erasure problem.
- `agents/session.py:112` holds `api_key` on a dataclass whose repr is not hidden
  (`webapp/research_keys_metering.md` point 3): a key can leak into error reports.

---

## 2. GDPR baseline checklist

GDPR applies to us directly if the operator is established in the EU (UNVERIFIED
where the legal entity will be; Michele is in Italy, so probably Italy and the
**Garante** as lead authority). If the operator were *outside* the EU, GDPR would
still apply through Art. 3(2) (offering services to people in the EU) and we would
need an EU representative (Art. 27).

### G-01 Decide which legal entity runs the service
- **Why:** the controller named in every document must be a real legal person: Michele
  as a sole trader, a company, or IDEMS. Everything below hangs off this (lead
  supervisory authority, liability, VAT, contracts with Anthropic etc. which already
  pick "Anthropic Ireland" for EEA customers).
- **Do:** choose the entity; note its country; name the lead authority.
- **When:** P1. **[LAWYER] [ACCOUNTANT]**

### G-02 Split the roles: controller vs processor, in writing
- **Why:** EDPB Guidelines 07/2020: a standard cloud service that processes customer
  data only on the customer's instructions is a *processor*; it is a *controller*
  for what it processes for its own purposes.
- **Do:** write a two-column table and put it in the privacy notice and the DPA:
  - **We are controller for:** accounts and login, encrypted keys, usage and billing
    rows, security logs, error reports, support emails, product-improvement
    statistics (if any), fraud/abuse prevention.
  - **We are processor for:** teacher's uploads, plans, chats, transcripts, drafts,
    questions, preview inputs; the teacher (or their school) is controller.
  - **Hard case:** an individual teacher paying personally. They are still a
    controller for any personal data in their files when they act for their job.
    **[LAWYER]** to confirm.
  - **Never use processor data for our own purposes** (no training, no "product
    analytics" on content) or we become a controller for it.
- **When:** P1. **[LAWYER]**

### G-03 Pick a lawful basis for each controller purpose (Art. 6)
| Purpose | Basis | Note |
|---|---|---|
| Running the account and the service | Contract, Art. 6(1)(b) | |
| Security logs, abuse prevention, error reports | Legitimate interests, Art. 6(1)(f) | Short balancing test on file |
| Invoices, tax records (later) | Legal obligation, Art. 6(1)(c) | Retention period from tax law **[ACCOUNTANT]** |
| Service emails (password, breach, terms change) | Contract | |
| Newsletter / marketing | Consent | Separate opt-in, never pre-ticked |
| Non-essential cookies, analytics | Consent (ePrivacy) | Best: don't have any (G-14) |
- **When:** P1. **[LAWYER]** for the balancing test wording.

### G-04 Privacy notice in a teacher's plain words (Art. 12-14)
- **Why:** Art. 12 requires "concise, transparent, intelligible … clear and plain
  language", which matches Michele's standing rule.
- **Do:** one page, short sentences, no "processor/controller" jargon in the top
  layer (a second layer can carry the legal terms). Must say: who we are; what we
  collect; why; which basis; **who else sees it (link to the subprocessors page,
  section 5)**; where it goes (countries); how long we keep it; their rights; how to
  complain to their authority; that AI drafts must be checked by them. English
  first; Italian next (UNVERIFIED whether translations are legally required in each
  country **[LAWYER]**).
- **When:** P1 (a short version even for invited testers: `tech_plan.md:969`
  already plans one). **[LAWYER]**

### G-05 A customer DPA that meets Art. 28(3)
- **Why:** where we are a processor, Art. 28(3) requires a contract covering (a)
  documented instructions incl. transfers, (b) confidentiality, (c) Art. 32
  security, (d) subprocessor conditions, (e) help with data subject requests, (f)
  help with Art. 32-36, (g) delete or return at the end, (h) audits.
- **Do:** publish a click-through DPA incorporated in the terms (as Anthropic does in
  its Commercial Terms). Use **general written authorisation** for subprocessors
  (Art. 28(2)) with advance notice of changes (e.g. 30 days, email + page changelog)
  and a right to object. Promise breach notice to the customer in a fixed time
  (e.g. 48 h) so they can meet their 72 h.
- **When:** P1 for schools/universities (they will ask); SCALE for everyone.
  **[LAWYER]**

### G-06 Sign or accept a DPA with every subprocessor
- **Why:** Art. 28(4): the same obligations must flow down by contract. EDPB Opinion
  22/2024 (adopted 9 Oct 2024) says controllers must be able to know the identity of
  the whole chain of (sub)processors (summary from memory; the page fetch only
  returned metadata, so UNVERIFIED in detail).
- **Do:** for each row of section 5, file the DPA (version, date, link) and the
  transfer mechanism. Most are click-through (Anthropic's DPA is "incorporated into
  these Terms by reference"; Hetzner's is concluded in the account; OpenRouter refers
  to "a Data Processing Agreement" without saying who can get one, UNVERIFIED; xAI's
  security FAQ mentions SOC 2 and a BAA but **no DPA** on that page, UNVERIFIED where
  xAI's DPA is).
- **When:** P1 for every subprocessor live at launch. **[LAWYER]** to review the
  model-provider ones (they are not negotiable; the question is only whether they
  are enough).

### G-07 Records of processing activities (Art. 30)
- **Why:** Art. 30(5) exempts organisations under 250 people **unless** the
  processing "is not occasional" (among other conditions). Running the service is
  not occasional, so the exemption doesn't help. (Commission's Digital Omnibus
  proposal of 19 Nov 2025 would raise the threshold to 750 and drop the
  "not occasional" condition; EDPB-EDPS Joint Opinion 2/2026 of 10 Feb 2026; the GDPR
  part was still in negotiation in mid-2026 per secondary sources, UNVERIFIED now.)
- **Do:** a spreadsheet with: purpose, categories of people, categories of data,
  recipients (= section 5), transfers + mechanism, retention, security measures.
  One register as controller, one as processor (Art. 30(2)).
- **When:** P1. Not a lawyer job; a lawyer can check it once.

### G-08 DPIA (Art. 35): do a written screening, probably no full DPIA
- **Why:** a full DPIA is needed when processing is "likely to result in a high risk".
  The EDPB-endorsed WP248 list gives nine criteria; meeting two usually means a DPIA.
  With no student data we likely meet at most one ("innovative technology", i.e. AI).
  Large-scale, vulnerable people, monitoring, scoring: none, *if* section 3 holds.
  Each country also publishes its own list (Italy's: EDPB Opinion 12/2018 on the IT
  list); I did not check the Italian list item by item (UNVERIFIED).
- **Do:** write a one-page screening that says which criteria were considered and
  why they don't apply; re-do it if (a) student data ever enters, (b) a feature
  evaluates people, (c) we pass ~10k users. Quebec (section 4) needs its own
  assessment for transfers out of the province regardless.
- **When:** P1 (screening). **[LAWYER]** to sign off the screening.

### G-09 Data subject rights, especially erasure, across every store
- **Why:** Art. 15-22. Erasure (Art. 17) is the hard one because data is in many
  places; `webapp/research_uploads.md` §8 already lists the stores for uploads.
- **Do:** build a single "delete my account" job and a "delete this file" job, with a
  test that checks each store:
  1. Postgres rows (users, keys, run_events, drafts, usage; keep invoice rows only
     where the law requires, Art. 17(3)(b), `tech_plan.md:831`).
  2. Object storage: **the live uploads bucket without versioning** (a plain DELETE
     on a versioned bucket only adds a delete marker), as already chosen in
     `tech_plan.md:1123`.
  3. Extracted text, chunks, `chunk_vectors`; then VACUUM (HNSW pages linger).
  4. Full-text index (goes with the rows).
  5. Logs: server logs with ids only (no content) so nothing to erase there; Sentry
     events scrubbed of content (`webapp/research_hosting.md` "Scrubbing" §).
  6. Backups: can't be edited; keep a **tombstone list** of erased ids and replay it
     on any restore; state the backup window (e.g. 30 days) in the notice. The UK
     ICO calls this putting data "beyond use".
  7. Model providers: we can't erase their copy; it expires (30 days default at
     Anthropic, xAI and OpenAI, see section 5). Say so in the notice, or use ZDR.
  8. The teacher's git bank: not ours. Explain: "Questions saved to your GitHub
     repository stay there; delete them on GitHub." Commits made by our GitHub App
     are in the teacher's repo history.
  - Access/portability: an "Export my data" button (JSON + the XML files).
  - Answer within one month (Art. 12(3)).
- **When:** account deletion + export at P1; file deletion with D9.

### G-10 Retention schedule
- **Do:** one table, stated in the notice. Proposal (all ESTIMATES): transcripts
  12 months or until the user deletes them (`tech_plan.md:1058`), uploads until
  deleted, preview cache 24 h, error reports 30-90 days (Sentry plan default
  UNVERIFIED), server logs 14 days, backups 30 days, invoices as tax law requires
  **[ACCOUNTANT]**, deleted accounts purged in 30 days.
- **When:** P1. **[LAWYER]**

### G-11 International transfers (Chapter V)
- **Why:** hosting in the EU does not keep data in the EU: model providers and some
  tools are in the US (and DeepSeek in China).
- **Do:**
  - For each non-EU recipient, record the mechanism: adequacy (UK, Switzerland,
    Canada for commercial orgs, Japan, Korea, Brazil since 26 Jan 2026, US for DPF
    participants, etc.; Commission list updated 23 July 2026), or SCCs
    (Commission Implementing Decision (EU) 2021/914, module 3 processor-to-processor
    for our subprocessors).
  - Check each US provider's status on the official DPF list
    (dataprivacyframework.gov/list): **I could not check any of them** (the list is
    script-driven), UNVERIFIED.
  - Prefer SCCs in the DPA as the main tool because of the pending CJEU appeal
    (C-703/25 P). Keep a short transfer impact assessment (TIA) per country.
  - **DeepSeek / China:** no adequacy; SCCs + a TIA against Chinese state-access law
    would be hard to pass **[LAWYER]**. See point 5 of section 0 and row in section 5.
  - Brazil (LGPD) and EU now have mutual adequacy (ANPD Resolution CD/ANPD 32, 26
    Jan 2026, secondary sources), so Brazilian users' data can come to an EU server
    without Brazilian SCCs (UNVERIFIED for onward transfers to US providers).
- **When:** P1. **[LAWYER]** (TIAs and the DeepSeek decision).

### G-12 Breach notification (Art. 33-34): a 72-hour runbook
- **Why:** as controller we must notify the authority within 72 hours of becoming
  aware, unless unlikely to result in a risk; tell people "without undue delay" if
  high risk; as processor we must tell our customers without undue delay. Keep an
  internal log of every breach, even unreported ones (Art. 33(5)).
- **Do:** a one-page runbook: who decides (Michele), how to reach the Garante's
  online notification form (URL UNVERIFIED), email template to users, the breach
  log. Other deadlines to fit in the same runbook: Brazil 3 working days (ANPD
  Res. 15/2024), Canada "as soon as feasible" + 24-month breach records (OPC),
  India from May 2027 (DPDP Rules), UK 72 h (ICO).
- **When:** P1.

### G-13 Security (Art. 32), privacy-relevant parts only
- **Do:** D8 key encryption as planned; Sentry with `send_default_pii=False`,
  local variables off, a scrubber for key shapes and prompt text
  (`webapp/research_keys_metering.md` point 3; `tech_plan.md:507-511`); no
  `print()` of content in hosted mode (`agents/backend.py:876-902`); no shared CSV
  (`agents/api_check_log.py:28-40`); per-workspace isolation in Postgres (row-level
  security, `webapp/research_uploads.md` point 5); staging never holds real keys.
- **When:** P1.

### G-14 Cookies: only strictly necessary ones, no banner
- **Why:** the ePrivacy rules (national law; in Italy the Garante's cookie guidelines)
  need consent for non-essential cookies, not for a login session cookie. No
  analytics, no third-party fonts or CDNs at runtime (the preview plan already
  self-hosts assets: `webapp/research_preview_proxy.md` line 328).
- **Do:** list the cookies in the notice; if analytics is ever wanted, use a
  cookieless self-hosted tool and still check **[LAWYER]**.
- **When:** P1.

### G-15 Data Protection Officer (Art. 37): probably not required
- **Why:** mandatory only for public bodies or core activities of large-scale
  regular monitoring or special-category data. None applies if section 3 holds.
- **Do:** write down the reasoning; name a privacy contact (an email address) anyway.
- **When:** P1. **[LAWYER]** to confirm.

### G-16 Minimum age and who may sign up
- **Do:** terms say users must be adults acting as teachers/authors (e.g. 18+). No
  child accounts. This keeps COPPA and children's-data rules away (section 3).
- **When:** P1.

### G-17 AI-specific privacy points
- **Do:** never send our customers' content for model training: all metered
  providers must have "no training" terms (section 5); exclude any provider or
  embedding service that trains by default (Voyage trains by default until the org
  opts out, `webapp/research_uploads.md` point 7). Send providers an opaque per-user
  id only, never an email (`tech_plan.md:520`). Say in plain words that an AI drafts
  and the teacher checks.
- Not covered here: the EU AI Act transparency duties (Art. 50) and their timing
  after the 2026 AI Omnibus (adopted by the Council 29 June 2026 per secondary
  sources); that is a separate checklist. UNVERIFIED.
- **When:** P1.

---

## 3. "No student data at all": what it means and what to build

**The promise:** the app is a tool for writing questions. It never receives quiz
attempts, grades, student answers, rosters or anything from a Moodle course. This is
already true by design: there is **no network call to Moodle** (CLAUDE.md
"Infrastructure"; `agents/moodle_export.py:23`: the user does the upload) and export
is a downloadable file.

| Item | What to do | When |
|---|---|---|
| S-01 Say it in the terms | "Do not upload or type personal data about students or other people. The service is for teaching material." Make it an acceptable-use rule. **[LAWYER]** | P1 |
| S-02 Preview answers are not kept | Answers the teacher types into the preview go to our STACK-API proxy and back. Don't log the request body; keep the grade cache only for the teacher's model answers (Technical information) and with a short expiry (24 h, ESTIMATE). The plan's cache is keyed by hash (`webapp/research_preview_proxy.md` §2.3) | P1 |
| S-03 Warning at upload | One plain sentence beside the upload button: "Please remove students' names and marks before uploading. We don't need them, and the AI will read the whole file." | With D9 |
| S-04 A cheap check at upload | After text extraction, flag likely class lists (many personal names, email addresses, "student", "grade/voto" columns) and ask "This looks like it has students' details. Upload anyway / Cancel". Not a guarantee; a nudge. Do it with our own code, not a third-party service | With D9 (SCALE at latest) |
| S-05 Easy delete | "Delete this file" removes the file, its text, chunks and vectors (G-09) | With D9 |
| S-06 Never import student data features | Any future feature that reads Moodle results, analytics or gitsync attempts **breaks** this section; it must reopen the DPIA (G-08) first | LATER (trigger: such a feature) |
| S-07 Don't market to pupils | No student accounts, no "homework helper" positioning | P1 |

**How it shrinks the obligations:**
- **Children's data:** not processed, so GDPR Art. 8 (child consent), the UK
  Children's Code and similar rules don't attach (UNVERIFIED for each country;
  depends on S-01/S-03 actually working). **[LAWYER]**
- **COPPA (US):** applies to operators of services "directed to children under 13"
  or with "actual knowledge" of collecting their data (FTC FAQ; Rule amended 22 April
  2025). Neither applies to a teacher tool with adult accounts and no student input.
- **FERPA (US):** binds educational agencies and institutions funded by the US
  Department of Education, about students' "education records". We hold none, so a
  US school can use the tool without a FERPA "school official" arrangement
  (UNVERIFIED, **[LAWYER]** if a US district asks).
- **US state student-privacy laws** (e.g. California SOPIPA) target operators of
  K-12 services and student information; not checked, likely not triggered by a
  teacher-only tool (UNVERIFIED **[LAWYER]** before selling to US districts).
- **DPIA:** removes the "vulnerable data subjects" criterion (G-08).
- **What does *not* go away:** teachers' own personal data, and third parties named
  in uploaded files (textbook authors, colleagues). Copyright of uploads is a
  separate question (`tech_plan.md:1063`).

---

## 4. Other regimes a worldwide service meets

Ordered by how likely they are to bite. "Applies?" is my orientation, not a ruling.

| # | Regime | Applies to us? | What to do | When | Lawyer |
|---|---|---|---|---|---|
| R-01 | **UK GDPR + Data Protection Act 2018, amended by the Data (Use and Access) Act 2025** (most Part 5 changes in force 5 Feb 2026; a data-protection complaints process expected by June 2026, per GOV.UK and ICO pages, not read in full) | Yes if we offer the service to people in the UK | UK adequacy for the EU means EU→UK flows are free (renewed 19 Dec 2025, Commission list). A non-UK controller targeting UK people generally needs a **UK representative** (Art. 27 UK GDPR), unless processing is occasional and low risk (ICO); ours is not occasional. Add a complaints form. Check whether the ICO data protection fee applies to a non-UK controller (UNVERIFIED) | SCALE (P1 if invited UK testers) | [LAWYER] |
| R-02 | **Switzerland, revised FADP** (in force 1 Sept 2023) | Yes for Swiss users | EU has a Swiss adequacy decision and Switzerland recognises the EU. A Swiss representative (Art. 14 FADP) is needed only if **all four** hold: offering to people in CH, large scale, regular, **high risk** (FDPIC). High risk is unlikely without student data. Breach: notify the FDPIC "as soon as possible" if high risk (UNVERIFIED wording). Swiss-US DPF in force since 15 Sept 2024 (FDPIC) | SCALE | [LAWYER] |
| R-03 | **USA: CCPA/CPRA** | **Very likely not.** Thresholds (CPPA FAQ): gross revenue ≥ USD 26.625M (from 1 Jan 2025), or buy/sell/share data of ≥100,000 Californians, or ≥50% of revenue from selling/sharing data | Nothing now; re-check each January (the revenue figure is CPI-adjusted every two years) | LATER (trigger: revenue or user count) | — |
| R-04 | **USA: other state privacy laws** (Virginia, Colorado, Texas, …) | Probably not; most have per-state consumer-count thresholds (UNVERIFIED for each; not researched) | Re-check when US revenue matters | LATER | [LAWYER] |
| R-05 | **Brazil, LGPD** | Yes if we offer to people in Brazil (Art. 3) | EU-Brazil mutual adequacy from 26 Jan 2026 helps EU↔BR. ANPD's SCCs (Res. 19/2024) for onward transfers; grace period ended 23 Aug 2025. Breach to ANPD and people in **3 working days** (Res. 15/2024). Small agents have simplified rules (Res. 2/2022, not read, UNVERIFIED) | SCALE | [LAWYER] |
| R-06 | **Canada, PIPEDA** (+ Quebec Law 25, Alberta, BC) | Yes for commercial activity with Canadians (OPC) | Canada has EU adequacy for commercial orgs. Breach: report to OPC if "real risk of significant harm", tell people, keep **all** breach records 2 years (OPC, updated 11 Aug 2025). **Quebec:** a privacy impact assessment before data leaves Quebec (to our EU server and US providers), per secondary sources on Law 25 (UNVERIFIED wording) | SCALE (Quebec PIA before marketing there) | [LAWYER] |
| R-07 | **Australia, Privacy Act 1988** | Probably **exempt** as a small business (annual turnover ≤ AUD 3M, OAIC), unless we trade in personal information. The statutory tort for serious invasions of privacy (from 10 June 2025) applies more broadly than the Act (OAIC); how it reaches an overseas business is UNVERIFIED. Australia's 2024-25 reform debate about removing the exemption: not checked | Re-check if turnover nears AUD 3M or the exemption is repealed | LATER | [LAWYER] |
| R-08 | **India, DPDP Act 2023 + DPDP Rules 2025** (notified 13 Nov 2025; Board rules in force at once; consent-manager rules 13 Nov 2026; **core duties from 13 May 2027**, secondary sources; meity.gov.in did not resolve today) | Yes for offering services to people in India (Act s.3, UNVERIFIED wording) | Before May 2027: notice + consent in the Act's form, breach reporting to the Board and each affected person, erasure on purpose end. Transfers are allowed except to countries the government blacklists (s.16, UNVERIFIED) | LATER (by May 2027, if Indian users) | [LAWYER] |
| R-09 | **South Africa, POPIA** | Only if we use "automated or non-automated means" in South Africa (s.3), e.g. a server there; serving SA users from an EU server likely doesn't trigger it (secondary sources, **[LAWYER]**). If it applies: register an Information Officer with the Information Regulator | LATER (trigger: SA infrastructure or SA entity) | [LAWYER] |
| R-10 | **Kenya, Data Protection Act 2019 + Registration Regulations 2021** | **Likely yes once we have Kenyan users.** The ODPC guidance note says controllers "outside Kenya that process the Personal Data of individuals located in Kenya … must register", and lists **education** among sectors that must register **regardless of turnover or staff**; fee KES 4,000 for micro/small (official PDF, Feb 2024). Whether a teacher tool counts as "education" sector: **[LAWYER]** | Register before marketing in Kenya | SCALE | [LAWYER] |
| R-11 | **Nigeria, NDPA 2023 + GAID 2025** (GAID in force 19 Sept 2025) | Possibly. "Data controller/processor of major importance" registration from **>200 data subjects in six months** (NDPC Guidance Notice Feb 2024, via secondary sources; NDPC site not fetched). Extraterritorial reach for a foreign SaaS: UNVERIFIED | Check before marketing in Nigeria | SCALE | [LAWYER] |
| R-12 | **Ghana, Data Protection Act 2012 (Act 843)** | Possibly. DPC: "All data controllers and processors must register with the Commission" (dpc.gov.gh); secondary sources say a foreign controller registers as an external company, 2-year certificate, processing unregistered is an offence (s.56). Fees in a PDF not read | Check before marketing in Ghana (relevant to the GHAIDEMS books) | SCALE | [LAWYER] |
| R-13 | **China, PIPL** | Applies to processing data of people *in* China to provide them services (Art. 3), even incidentally (secondary sources), and then requires a representative in China (Art. 53) | **Avoid:** don't market in China, say in the terms the service is not offered there. Separate issue: sending EU data *to* China via DeepSeek (G-11) | P1 (terms line) | [LAWYER] |

---

## 5. The third parties that see user data (the subprocessor list)

### 5.1 Model providers

Our backends call Anthropic's Messages API (`agents/backend.py:870`,
`messages.stream`) and, for everything else, OpenAI-style `chat.completions`
(`agents/openai_backend.py:485`); registered endpoints include xAI
(`agents/model_registry.py:212-213`), DeepSeek (`:237-238`), OpenRouter (`:83-84`)
and a Qwen endpoint with no default URL (`:268-269`). Both calls send the whole
prompt (plan, file excerpts, question text, the conversation).

| Provider | Trains on API data? | Default retention | Zero data retention (ZDR) | Contract / transfers | Source (accessed 2026-10-03) |
|---|---|---|---|---|---|
| **Anthropic** | No by default for commercial/API ("we will not use your inputs or outputs … to train"), exceptions: feedback the customer sends, opt-in programmes | "within 30 days" deletion of inputs/outputs; up to 2 years for inputs/outputs flagged for Usage Policy violations, classifier scores up to 7 years | **By sales agreement only**, approved per organisation (not self-serve) | DPA incorporated in Commercial Terms; EEA/CH/UK customers contract with **Anthropic Ireland**; SCCs in the DPA (not read, UNVERIFIED); DPF status UNVERIFIED | privacy.claude.com articles 7996866 (updated 1 July 2026), 7996868 (18 Aug 2026), 8956058 (9 June 2026); anthropic.com/legal/commercial-terms (eff. 17 June 2025). A third-party page claims 7 days since Sept 2025: **contradicted by the official page, which says 30** |
| **xAI** (the docs page now calls the company "SpaceXAI"; corporate entity UNVERIFIED) | "never trains on your API inputs or outputs without your explicit permission" | 30 days, "for auditing purposes in the event of suspected abuse" | **Self-serve** for team admins "where available"; it disables request logging, stateful Responses, Files, Collections, Batch, deferred completions, stored media. **We use none of those** (`chat.completions` only), so ZDR costs us nothing visible (prompt caching effect UNVERIFIED) | Security FAQ mentions SOC 2 Type 2 and a BAA, **no DPA on that page**; US-only processing via `us.api.x.ai`; **no EU endpoint mentioned** | docs.x.ai/docs/resources/faq-api/security |
| **OpenAI** (if used directly, e.g. embeddings or an OpenAI-compatible model) | Not used for training "unless you explicitly opt in" (since 1 March 2023) | Abuse-monitoring logs "up to 30 days" | ZDR / Modified Abuse Monitoring by approval; chat/completions and responses are eligible | EU data residency needs approval + a Modified Retention amendment | developers.openai.com/api/docs/guides/your-data |
| **OpenRouter** (a router in front of many providers) | "does not use your Inputs or Outputs for model training"; opt-in 1% discount programme is off by default | Does **not store prompts/responses** by default; stores metadata (tokens, latency) | `zdr: true` per request, or account-wide in privacy settings; OpenRouter assumes an endpoint retains and trains when it can't verify. **The downstream provider's policy still applies** | Data "may be transferred to our servers in the US"; relies on SCCs; DPA mentioned but availability unclear (UNVERIFIED) | openrouter.ai/docs/guides/privacy/data-collection; /docs/guides/features/zdr; openrouter.ai/privacy (updated 31 Aug 2026) |
| **DeepSeek** (own API) | Third-party summaries of the policy (updated 10 Feb 2026) say data may be used to train, opt-out available | No published API retention window (third-party) | None published (third-party) | Data "stored in the People's Republic of China" (third-party summary); **official policy pages did not load today: UNVERIFIED**. Garante limitation order 30 Jan 2025 against Hangzhou and Beijing DeepSeek (official) | garanteprivacy.it docweb 10097450; meetily.ai/llm-privacy/deepseek (secondary) |
| **Self-hosted / user's own endpoint** (BYOK with a custom base URL) | The user's choice | The user's | — | The user's own provider; we only transmit. Say so in the notice | — |

**What to do with this table:**
- P-01 **Metered mode: only offer providers with no-training terms and a DPA on file**,
  and turn on ZDR wherever it is self-serve (xAI; OpenRouter `zdr: true`). Apply for
  Anthropic and OpenAI ZDR when volume justifies the sales conversation. **P1** for
  the providers live at launch.
- P-02 **DeepSeek decision** (model-agnosticism flag, Michele's call): (a) metered:
  route DeepSeek models through a non-China host with ZDR (OpenRouter offers
  several, UNVERIFIED which), not `api.deepseek.com`; (b) BYOK: allow the direct
  endpoint only with a clear notice ("this provider stores data in China"), or not
  at all for EU users. **[LAWYER]** for (b). **P1.**
- P-03 **Show per-model privacy facts in the model picker**, in plain words: "Keeps
  your text 30 days, doesn't train on it" / "Keeps nothing (ZDR)" / "Stores data in
  China". One line, linked to the subprocessors page. **SCALE.**
- P-04 **Re-check this table every quarter**; provider pages change often (four of the
  pages above were updated in the last four months).

### 5.2 Everyone else

| Third party | Role | What they see | Where | Contract | When | Notes |
|---|---|---|---|---|---|---|
| **GitHub** (login via GitHub App, D7; banks in the teacher's repos) | Not our subprocessor for the bank, most likely: the teacher instructs GitHub to share data with our app; GitHub says "You are responsible for the data you instruct us to share" (GitHub General Privacy Statement, eff. 27 Apr 2026). For *our own* org account (app registration) GitHub is a vendor | Login identity; the repos the teacher installs the app on | US | GitHub Customer Agreement / DPA for paid plans (DPA page not readable today, UNVERIFIED which plans it covers) | P1 | **[LAWYER]** on the role. Write in the notice: "Your questions are stored in your own GitHub repository under GitHub's terms." |
| **Forgejo hosts** (e.g. Codeberg, or a school's own server) | Same as GitHub: the teacher's own host | Same | Host's country | The teacher's own terms with that host | LATER (when Forgejo ships) | Keeps repo-agnosticism; nothing new to sign |
| **Hosting** (Hetzner DE/FI, or Scaleway FR) | Subprocessor | Everything at rest | EU | Hetzner DPA in-account; Scaleway DPA in console (UNVERIFIED current version) | P1 | `webapp/research_hosting.md` §Option A |
| **Backup storage** at a second provider | Subprocessor | Encrypted backups | EU | That provider's DPA | P1 | Encrypt before upload so the provider sees only ciphertext |
| **KMS** for the key-encryption key (D8) | Subprocessor | Key material only | EU region | Provider DPA | P1-phase 3 | `tech_plan.md:484` |
| **Sentry** (EU region) or self-hosted GlitchTip | Subprocessor | Error events (scrubbed) | EU for events; **account data, org metadata, audit logs in the US** (Sentry docs) | Sentry DPA (not read) | P1 | Self-hosting GlitchTip removes this row entirely |
| **Uptime monitor** (UptimeRobot / Better Stack) | Subprocessor (barely) | Our URLs and Michele's email; no user data if heartbeats carry none | Varies | Their DPA | P1 | Keep user data out of heartbeat names |
| **Email sender** (transactional: sign-in, breach notice, terms changes) | Subprocessor | User email addresses, message text | **Not chosen.** Prefer an EU provider (UNVERIFIED which; not researched) | Their DPA | P1 if we send email | GitHub login may make email unnecessary at first |
| **Embeddings provider** (D9) | Subprocessor if external | Uploaded file text | Depends | Depends | With D9 | **Recommended: self-hosted open model, so no third party** (`webapp/research_uploads.md` point 2). If external: OpenAI (30-day retention, ZDR-eligible, EU residency by approval); **not Voyage unless opted out of training first** |
| **DNS / CDN / proxy** (if any, e.g. Cloudflare) | Subprocessor if it terminates TLS | All traffic in clear at the edge | Global | Their DPA | P1 if used | Avoid a TLS-terminating proxy, or list it |
| **Payment processor** | Separate controller for card data in most setups | Billing data | — | — | LATER (payments are out of scope) | **[LAWYER] [ACCOUNTANT]** |
| **Support tools** (helpdesk, chat widget) | Subprocessor | Whatever users write | — | — | LATER | Use plain email first |

### 5.3 How to present this to users: a "Who sees your data" page

- **One public page**, linked from the privacy notice, the DPA, the footer and the
  model picker. Plain words first, legal names second.
- **Columns:** company (legal entity), what it does for us, what it sees, country,
  how long it keeps it, does it train on it, ZDR (yes/no/on request).
- **Two sections:** "Always used" (hosting, backups, errors, email) and "Used only
  when you pick it" (each AI provider, each repo host), with a sentence on BYOK:
  "If you use your own key, you also have your own agreement with that provider."
- **A dated changelog and a "tell me about changes" email sign-up**, so the general
  authorisation in the DPA (G-05) works: announce a new subprocessor ≥30 days ahead
  (ESTIMATE; choose the number with the lawyer).
- **Keep the page as data**, one source of truth (a JSON file or a DB table) that the
  model picker also reads, so the picker's privacy line and the page never disagree.
- **When:** P1.

---

## 6. Order of work (summary)

**Before the first paying customer (P1):** G-01 entity, G-02 roles, G-03 bases,
G-04 notice, G-05 customer DPA (for institutions), G-06 subprocessor DPAs, G-07
register, G-08 DPIA screening, G-09 export + account deletion, G-10 retention, G-11
transfers + DeepSeek decision, G-12 breach runbook, G-13 security items, G-14
cookies, G-15 DPO note, G-16 age, G-17 AI points, S-01/S-02/S-07, P-01/P-02, the
"Who sees your data" page, China line in the terms. One lawyer engagement can cover
G-01..G-06, G-08, G-11, P-02 and S-01 together (`tech_plan.md:1063` already plans it).

**Before scale:** UK representative and complaints form (R-01), Switzerland check
(R-02), Brazil (R-05), Quebec PIA (R-06), Kenya/Nigeria/Ghana registrations before
marketing there (R-10..R-12), S-03..S-05 with uploads, P-03 picker labels, customer
DPA for everyone.

**Later (on trigger):** India by May 2027 if Indian users (R-08), CCPA if thresholds
(R-03), Australia if turnover nears AUD 3M (R-07), POPIA if SA infrastructure
(R-09), payments, any student-data feature (S-06 reopens everything).

---

## 7. What I could not verify

- The legal entity and its country; therefore the lead authority (Garante assumed).
- Whether any provider (Anthropic, OpenAI, xAI, OpenRouter, Sentry) is on the DPF
  list today: the official list is script-driven and was not checked.
- Anthropic's DPA text (SCC modules, subprocessor list); xAI's DPA location;
  OpenRouter's DPA availability; GitHub's DPA scope.
- DeepSeek's privacy policy and API terms from the official site (pages did not
  load); all DeepSeek retention/training/location facts are from secondary sources.
- GDPR article text from EUR-Lex (the EUR-Lex pages did not render; Art. 28 and 30
  wording was checked on gdpr-info.eu, an unofficial mirror). SCC Decision 2021/914
  page did not render either.
- Digital Omnibus (GDPR part) status after mid-2026; EU AI Act Art. 50 timing.
- India DPDP dates (meity.gov.in did not resolve; secondary sources agree).
- Nigeria NDPC threshold and extraterritorial reach (secondary sources only).
- Ghana fees and the foreign-company rule (fees PDF not read; foreign rule secondary).
- Quebec Law 25 PIA wording; Australia's reach to overseas businesses; US state
  laws other than California; SOPIPA.
- UK: whether a non-UK controller pays the ICO fee; exact DUAA complaint deadline.
- Italian DPIA list items; Garante breach-form URL; Italian invoice retention.
- Whether xAI ZDR affects prompt caching via `x-grok-conv-id`.

---

## 8. Sources (all accessed 2026-10-03)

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
