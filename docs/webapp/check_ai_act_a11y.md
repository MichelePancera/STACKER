# Checklist: EU AI Act transparency + accessibility for the STACK web app

Status: ORIENTATION, NOT LEGAL ADVICE. Written 2026-10-03. Every item marked
**[LAWYER]** or **[ACCOUNTANT]** needs a professional before you rely on it.
Anything marked **UNVERIFIED** is my reading or memory, not something I
confirmed in an official source today.

**When** column:
- **B1** = before the first paying customer. Note: Article 50 has applied
  since 2 August 2026, so for the AI Act, B1 means "on launch day".
- **BS** = before scale (many customers, public institutions, more than one
  country's procurement rules).
- **L** = later.

How I read the sources: EUR-Lex's website blocks automated fetching (it
returned an empty bot-challenge page). I took the official Official Journal
texts from the EU Publications Office (`publications.europa.eu/resource/celex/...`),
which serves the same OJ documents. The consolidated, post-Omnibus wording
comes from the Commission's AI Act Service Desk. Sources are at the bottom
([S1]...[S16]).

---

## 0. Dates and facts checked today

| Fact | Status | Source |
|---|---|---|
| AI Act = Regulation (EU) 2024/1689, OJ 12.7.2024 | verified | [S1] |
| "Digital Omnibus on AI" = **Regulation (EU) 2026/1744** of 8 July 2026, OJ 24.7.2026, in force on the third day after publication (27.7.2026) | verified (OJ text, its Art. 4) | [S2] |
| **Art. 50 (transparency) applies from 2 August 2026**. The Omnibus did not move it. | verified: Art. 113 + Guidelines para (153) | [S1][S3][S4] |
| Art. 50(2) marking: a transition **only for systems placed on the market before 2 Aug 2026**, which must comply by **2 Dec 2026** (new Art. 111(4)). The disclosure duty for interactive systems (50(1)) still applied from 2 Aug 2026. | verified | [S2][S3][S4] para (153) |
| → **Our web app gets no transition.** It is not on the market yet, so it must comply with all of Art. 50 from its first day. | my inference from the above | |
| Art. 4 (AI literacy) has applied since 2 Feb 2025. The Omnibus softened it to "take measures to **support the development** of AI literacy … does not require … any specific level". | verified (OJ text of 2026/1744, Art. 1(5)) | [S2][S3] |
| High-risk (Annex III) obligations moved to **2 Dec 2027** (Annex I products: 2 Aug 2028) | verified (2026/1744 amending Art. 113) | [S2] |
| Art. 50 Guidelines C(2026) 5054: content approved 20.7.2026. The cover note says they become applicable only once formally adopted in all languages. They are non-binding either way. | verified. **UNVERIFIED** whether formal adoption has happened since. | [S4] |
| Code of Practice on Transparency of AI-generated Content, final, 10 June 2026. Anthropic, OpenAI, Google and Mistral signed the providers' section. **xAI is not on the list** (page updated 24.9.2026). | verified | [S6][S7] |
| Commission guidelines on high-risk classification: **draft for consultation**, 19 May 2026 | verified as draft. **UNVERIFIED** whether a final version exists. | [S8] |
| European Accessibility Act (Directive 2019/882) applies from 28 June 2025 | verified (Art. 2(2), 31) | [S9] |
| EN 301 549 **v4.1.1** published by ETSI in September 2026, based on **WCAG 2.2**. It is not yet cited in the OJ, so **v3.2.1 (WCAG 2.1)** stays the reference until then. | verified (AccessibleEU, 7.9.2026) | [S11] |

---

## Part A — EU AI Act

### A1. Settle who we are under the Act
- [ ] **Item:** Record in writing that we are the **provider** of an AI system
  (the multi-agent pipeline, which you chat with and which generates text) and
  that teachers and institutions are **deployers**. Anthropic, xAI and others
  are providers of **general-purpose AI models** that we build on.
- **Why:** Art. 3(3) defines a provider as anyone who "develops an AI system …
  and places it on the market … under its own name or trademark, whether for
  payment or free of charge" [S1][S3]. The Guidelines give almost our exact
  case: a company offering "a generative or interactive AI application (e.g. a
  chatbot … AI agent)" to "professional users" is "a provider responsible for
  compliance with the transparency obligations in Article 50(1) and/or (2)",
  wherever it is established (para (11)) [S4]. Providers outside the EU are
  also covered when the output is used in the Union (Art. 2(1)(c)) [S1].
  Art. 50 does not apply to the model itself (para (27)); it applies to us as
  the provider of the system built on it.
- **What to do:** Write one page: our role, the deployers' role, the model
  vendors' role. Do this for **both pricing models**. My reading is that BYOK
  (the user's own key) does not change our role, because the system is still
  ours and still under our name (UNVERIFIED for BYOK specifically).
- **When:** B1. **[LAWYER]** to confirm, especially the BYOK case and the case
  of a user plugging in their own OpenAI-compatible endpoint.

### A2. Art. 50(1): tell people they are talking to an AI
- [ ] **Item:** Make it unmistakable on every screen with a chat that the
  replies come from AI.
- **Why:** Art. 50(1) applies unless being an AI is "obvious from the point of
  view of a natural person who is reasonably well-informed, observant and
  circumspect" [S3]. A product sold as "AI help" may count as obvious. But the
  provider "will need to assess and demonstrate" that (para (42)), and a label
  costs almost nothing. The Guidelines name as insufficient: disclosure only in
  the terms and conditions, "generic references to 'assistant'", "human-like
  representations that may mislead", and bare tech statements like "this
  system uses LLMs" (para (38)) [S4]. A single prominent notice before the
  first interaction "is likely to suffice in most instances" (para (40)). The
  disclosure "shall conform to the applicable accessibility requirements"
  (Art. 50(5)) [S1].
- **Found in our code:** the dev UI labels the agents "Concierge", "Planner",
  "Retriever", "Author" and "Assistant" (`ui/chat_panel.py:40-46`). These are
  job titles a human could hold, and "Assistant" is the exact example the
  Guidelines call ambiguous.
- **What to do:**
  - Keep a persistent "AI" badge on every agent message, and give the agents
    names like "Planner (AI)".
  - Add a short first-turn line, e.g. "You are working with AI assistants.
    They can make mistakes. You review and approve every question."
  - Put the AI badge in the accessible name too (e.g. `aria-label="Planner, AI
    assistant"`). An icon alone is not enough.
  - Label the visible thinking as "AI's reasoning".
  - Add one line to each agent prompt: "If asked, say you are an AI; never
    claim to be a person." (para (40) requires disclosure "where the AI
    system is being asked questions relating to its nature".)
- **When:** B1. Lawyer: not needed for the labels themselves.

### A3. Art. 50(2): machine-readable marking of generated text (the hardest item)
- [ ] **Item:** Decide which of our outputs must carry a **machine-readable
  mark** plus a way to **detect** it, and build that.
- **Why:** "Providers of AI systems … generating synthetic … text content,
  shall ensure that the outputs … are marked in a machine-readable format and
  detectable as artificially generated" (Art. 50(2)) [S1][S3]. **There is no
  exception for human review here.** The only exceptions are:
  - "assistive function for standard editing";
  - not "substantially alter[ing] the input data";
  - law enforcement.

  The human-review exception the task asked about belongs to **Art. 50(4)**,
  which is a deployer's labelling duty (see A4). Generating a new question is
  not standard editing (Guidelines para (90)-(92): "does not involve
  generating new content").
- **Our three output types, and how they map:**

  | Output | In scope? | Argument | Source |
  |---|---|---|---|
  | **Chat replies** (free-form text, often over 200 tokens) | Probably yes | Text a person reads. Possible counter-argument: they are an intermediate stage of a workflow whose final output is the question. Para (68) lets "closed loop … product development workflows" mark only the final output, but its examples are film, games and advertising. | [S4] |
  | **Agent thinking** | No | Para (63): "intermediate processing steps such as reasoning and chain of thought" are not synthetic content. | [S4] |
  | **The question itself** (Moodle XML: markup, Maxima code, plus question text, feedback and worked solution that students read) | **Genuinely uncertain** | Para (68) excludes "source code … markup … intended to be interpreted … by a computing system", including "natural-language comments … that form an integral part". Moodle XML exists to be imported by Moodle. Against that, the question text is the main human-read content. The Code's glossary calls text inside HTML files "containerised text", which it treats as in scope. | [S4][S6] |

  The business-to-business exception (para (87)) does not fit. It needs output
  "not intended to be shared outside the company", and questions go to
  students.
- **What the Code of Practice expects** (voluntary, but it is "the only
  Union-wide recognised practical framework", para (146)) [S4][S6]:
  - **Free-form text:** one layer is enough, an imperceptible **watermark**
    (sub-measure 1.1.2). "Very short text" under 200 tokens is excepted.
  - **Containerised text:** two layers, **digitally signed metadata** (1.1.1)
    plus a watermark.
  - **Logging** or fingerprinting is allowed as an extra but is "not
    considered sufficient" alone (1.1.3).
  - A **detection** tool must be available (Commitment 2).
  - The terms of service must forbid removing the marks (1.2(b)).
  - Downstream providers **may rely on the upstream model provider's marking
    and testing**, "without prejudice to [their] ultimate responsibility"
    (Measure 1.1, Measure 4.2; Guidelines para (74)).
- **MODEL-AGNOSTIC RISK:** relying on upstream marking only works for vendors
  that do it. Anthropic and OpenAI signed the providers' section; **xAI did
  not** [S7]. A user's own OpenAI-compatible endpoint gives us no guarantee at
  all. If our compliance depended on the vendor, we would have to restrict
  which models users may pick. To stay model-agnostic, the marking layer has
  to be **ours**, applied after generation. **UNVERIFIED:** whether
  Anthropic's *API* output actually carries a text watermark today. Signing
  the Code does not by itself tell us that.
- **What to do (proposal):**
  1. **Signed provenance on every exported file.**
     - Put a signed manifest in an XML comment at the top of the Moodle XML,
       and/or a sidecar file in the bank: tool name, "AI-generated", model
       id, timestamp, signature.
     - Check that it survives `make_import_safe()` (`agents/moodle_import_defaults.py`),
       the bank pre-commit hook (`bank_tools/check_import_safe.py`) and a real
       Moodle import. **UNVERIFIED:** whether any of these strip or reject XML
       comments.
     - It must never break the standing rule that the bank holds import-safe
       XML only.
  2. **A visible tag as well.** Add a Moodle `<tags>` entry such as
     `ai-assisted` that the teacher can remove. This is the Code's optional
     perceptible label, Measure 1.4.
  3. **Chat replies.**
     - Look at the server-side output logging that the Code allows as an extra
       (hashes, with a retention policy), with a "was this generated by us?"
       check.
     - Get a legal view on whether chat replies need a watermark at all.
     - Check the post-hoc text-watermarking options on the market before
       relying on any (UNVERIFIED how mature they are).
  4. Add a "Verify a file" page, which is the detection side.
  5. In the terms: forbid tampering with the provenance marks.
- **When:** B1 for the scope decision, the provenance manifest and the terms.
  BS for logging and the detection page, if counsel says chat replies are in
  scope.
- **[LAWYER]: YES.** This is the biggest open question in this checklist. Fines
  for breaching Art. 50 go up to EUR 15M or 3% of worldwide turnover; for
  SMEs, whichever is **lower** (Guidelines para (152)) [S4].

### A4. Art. 50(4): does a teacher have to label a question as AI-generated?
- [ ] **Item:** Explain this to teachers in the help pages. They are the
  deployers, so the duty would be theirs, not ours.
- **Why:** The text part of 50(4) covers only text "published with the purpose
  of informing the public on matters of public interest". It does not apply
  when "the AI-generated content has undergone a process of human review or
  editorial control and where a natural or legal person holds editorial
  responsibility" [S3]. The Guidelines say text is not "published" when access
  is "restricted to specific individuals belonging to a closed, private group"
  (para (131)). A quiz for a class is very likely neither published to the
  public nor on a matter of public interest.
- **Answer to the question in the brief:** for text a human reviews and
  publishes, the **deployer's label (50(4)) falls away** under the
  human-review exception. The **provider's machine-readable mark (50(2)) does
  not** (see A3).
- **What to do:** One help paragraph. Offer the optional "AI-assisted" tag
  from A3 step 2. Our flow already has a person approve every question; keep
  that.
- **When:** BS. Lawyer: low priority.

### A5. Art. 4: AI literacy
- [ ] **Item:** Write and keep a short record of what we do to build AI
  literacy among our own staff and contractors. Also give customers material
  that helps them do the same for theirs.
- **Why:** After the Omnibus, providers and deployers "shall take measures to
  support the development of AI literacy of their staff and other persons
  dealing with the operation and use of AI systems on their behalf". It
  "does not require … any specific level" [S2][S3]. It has applied since
  2 Feb 2025.
- **What to do:**
  - Internal: a one-page note on the limits of the models we use and the
    known failure modes (for example, CAS answers that are wrong although
    they look right), plus a dated log of who has read it.
  - External: a "How the AI works and where it fails" help page (see A7).
- **When:** B1. Lawyer: no.

### A6. Is this a high-risk system under Annex III point 3(b), "evaluate learning outcomes"?
- [ ] **Item:** Decide and document our **intended purpose** and our
  high-risk assessment before marketing the product for exams.
- **The law:** Annex III 3(b) covers "AI systems intended to be used to
  evaluate learning outcomes, including when those outcomes are used to steer
  the learning process" [S3]. Under Art. 6(3) a system in Annex III is not
  high-risk if it only does one of these and does not profile people [S3]:
  - (a) a narrow procedural task;
  - (b) improving a previously completed human activity;
  - (c) detecting patterns in earlier decisions;
  - (d) a preparatory task to an assessment.

  A provider relying on 6(3) must **document the assessment before placing on
  the market** and register it (Art. 6(4), 49(2)). The Omnibus simplified the
  registration content but kept it [S2][S3].
- **Arguments that it is NOT high-risk:**
  - The intended purpose is *authoring* material for a teacher. The system
    never sees a student or a student's answer, and never grades anyone.
  - At exam time the grading is done by STACK's deterministic CAS (Maxima)
    running the teacher-approved rules. That is not an AI system.
  - The draft guidelines put only systems making "an evaluation towards a
    final decision … based on a summative assessment" in 3(b), and leave
    formative tools out (paras (223)-(224)) [S8].
  - Many uses are formative practice.
- **Arguments that it IS (or could be):**
  - The same draft lists an "AI-enabled **exam quality checker**" as falling
    *within* 3(b). It is exempt only via 6(3)(b) **because** it "does not
    alter the core content of the exam" [S8]. That implies tools that prepare
    exams sit inside 3(b). Ours does alter the core content: it writes the
    questions **and the grading rules (the PRTs)**, which decide marks on
    tests that may count towards a final grade.
  - 6(3)(d) "preparatory" needs output that is only "a general input or
    factor". A tool that produces "a specific recommendation or evaluation"
    does not qualify (para (108)). A PRT is a specific marking rule.
  - Human review does not save it: "human involvement cannot change the
    purpose … it has no effect on the classification" (para (70)) [S8].
  - Customers could repurpose it. A deployer that changes the intended purpose
    so that a system becomes high-risk becomes its provider (Art. 25(1)(c))
    [S1]. Our own marketing ("build your final exam") could push the purpose
    there too.
- **What to do now:**
  - Write an intended-purpose statement: the system helps a teacher author
    questions; the teacher is the author of record and approves every
    question and every grading rule; the system does not grade students,
    process student data or profile anyone.
  - Avoid marketing phrases like "automatic exam grading".
  - **Never** add features that read student responses or results (for
    example, "analyse my class's answers"). That would move us into 3(b)
    and, with profiling, make us always high-risk.
  - Write the Art. 6(3)/6(4) assessment now, even if the conclusion is "not
    high-risk". The obligation bites from **2 Dec 2027**.
  - Watch for the final classification guidelines.
- **When:** B1 for the intended purpose and marketing wording. Before
  2 Dec 2027 for the formal assessment and registration.
- **[LAWYER]: YES.** If the answer were "high-risk", the work would be large:
  risk management, technical documentation, conformity assessment and so on.
  Better to know before building on summative-exam marketing.

### A7. A public "About the AI" page (which models, what they do)
- [ ] **Item:** One page in plain words.
- **Why:** No single article demands this page. It supports A2 (the
  Guidelines say a bare "uses LLMs" statement is insufficient alone, so the
  page *complements* the in-context labels), A5 (literacy) and A6 (intended
  purpose). Teachers and procurement offices will also ask for it.
- **What to put on it:**
  - Which providers the user's work may be sent to: Anthropic, xAI, or the
    user's own OpenAI-compatible endpoint. Generate this list from the model
    configuration, not hand-written text, so adding a vendor never leaves the
    page stale (**model-agnostic**).
  - BYOK compared with the metered option.
  - What each agent does: Concierge, Planner, Retriever, Author.
  - The STACK-API check, and what it does *not* prove.
  - "You approve every question."
  - How AI content is marked (A3).
  - How to report a problem.
  - Date and version.
- **When:** B1. Lawyer: review alongside the privacy notice (out of scope
  here).

### A8. Contracts and terms (AI-specific clauses)
- [ ] **Item:** Clauses on:
  - the intended purpose and prohibited uses (no automated final grading
    without the teacher's review, no student data);
  - no removal of provenance marks (Code 1.2(b));
  - the deployer's own Art. 50(4) and Art. 4 duties.
- **When:** B1. **[LAWYER]: YES.**

### A9. Keep watching
- [ ] Watch for:
  - formal adoption of the Art. 50 Guidelines;
  - the final high-risk classification guidelines;
  - Code signatories (xAI);
  - which authority supervises Art. 50 in Italy. **UNVERIFIED:** I did not
    check the Italian AI law (Law 132/2025) or the authorities it names.
- **When:** quarterly from B1. **[LAWYER]** for the national-law part.

---

## Part B — Accessibility

### B1. Which accessibility law actually applies to us
- [ ] **Item:** Get a written answer on whether the **European Accessibility
  Act** covers the product, and whether we are exempt as a microenterprise.
- **What the text says** [S9]:
  - The EAA covers only listed **services provided to consumers**: electronic
    communications, audiovisual access, passenger transport, consumer banking,
    e-books, and "**e-commerce services**" (Art. 2(2)).
  - "E-commerce services" are services at a distance "at the individual
    request of a **consumer** with a view to concluding a consumer contract"
    (Art. 3).
  - A "consumer" acts "for purposes which are outside his trade, business,
    craft or profession" (Art. 3).
  - **"Microenterprises providing services shall be exempt"** (Art. 4(5)).
    A microenterprise has fewer than 10 people and an annual turnover or
    balance sheet of no more than EUR 2M.
- **My reading (UNVERIFIED):**
  - A teacher buying a work tool is often not a "consumer", and the question
    editor is not one of the listed services.
  - The **sign-up and checkout flow sold to individuals** is the part most
    likely to count as an e-commerce service.
  - While we are a microenterprise the EAA does not bite. That changes as we
    grow.
  - National transpositions may differ. Italy: **UNVERIFIED**, not checked.
- **The real driver is customers, not the EAA.** Public universities and
  schools buying under the EU procurement directive "shall … take into
  account accessibility criteria for persons with disabilities" in their
  technical specifications (Directive 2014/24/EU Art. 42(1)) [S10]. In
  practice they will ask for an EN 301 549 conformance report.
- **Worldwide:** I did not research non-EU rules (e.g. US ADA Title II for
  public universities, the UK). Flagged.
- **When:** B1 for the EAA and microenterprise answer. BS for the conformance
  report. **[LAWYER]** for EAA scope. **[ACCOUNTANT]** for microenterprise
  status (head-count and turnover thresholds, and whether linked companies
  count).

### B2. Pick the target: WCAG 2.2 AA, not only 2.1 AA
- [ ] **Item:** Design to **WCAG 2.2 Level AA**.
- **Why:** The brief says WCAG 2.1 AA. EN 301 549 v4.1.1 (Sept 2026) moves to
  WCAG 2.2, and it becomes the presumption-of-conformity route once cited in
  the OJ [S11]. WCAG 2.2 is a W3C Recommendation, dated 12 Dec 2024 on the
  current version [S12]. It adds criteria that hit this app directly:
  - 2.4.11 Focus Not Obscured (AA);
  - 2.5.7 Dragging Movements (AA);
  - 2.5.8 Target Size, minimum 24×24 px (AA);
  - 3.3.8 Accessible Authentication (AA);
  - 3.2.6 Consistent Help (A);
  - 3.3.7 Redundant Entry (A).

  It drops 4.1.1 Parsing [S12]. Building to 2.2 from the start costs little;
  retrofitting costs a lot.
- **When:** B1, as a design decision before the React component library is
  chosen.

### B3. Streaming chat, live thinking and the Stop button (highest risk)
- [ ] **Item:** Screen-reader behaviour for streamed replies and the
  always-visible thinking.
- **Why:**
  - 4.1.3 Status Messages: status changes must be announced without moving
    focus.
  - 2.2.2 Pause, Stop, Hide: auto-updating content must be pausable.
  - 2.1.1 Keyboard.
  - 2.4.3 Focus Order [S12].

  If the token stream itself sits in an `aria-live` region, a screen reader
  reads every fragment and the app becomes unusable. Michele's rule that
  thinking is visible makes this sharper: the dev UI streams the whole
  thinking-so-far into the page (`ui/chat_panel.py:120-162`).
- **What to do:**
  - Do not make the streaming text a live region.
  - Use a separate polite status region that says only key moments: "Planner
    is thinking", "Planner replied", "Run stopped", "Error: …".
  - When a reply finishes, announce it once. Offer a "go to latest reply"
    shortcut.
  - Thinking panels are collapsible buttons with `aria-expanded`, and their
    content is not live.
  - Auto-scroll can be paused, and stops when the user scrolls up.
  - Never move focus when a message arrives.
  - **Stop** is a real `<button>` with a clear label ("Stop the AI run"). It
    stays in the tab order and on screen (2.4.11 Focus Not Obscured), and
    works with Enter and Space.
  - Respect `prefers-reduced-motion` for typing animations.
- **When:** B1.

### B4. Focus management in the editors (Moodle-style form, code fields, PRT rows)
- [ ] **Item:** Keyboard and focus rules for the question editor.
- **Why:**
  - 2.1.2 No Keyboard Trap: code editors capture Tab for indenting.
  - 2.4.3 Focus Order.
  - 2.4.7 Focus Visible.
  - 4.1.2 Name, Role, Value.
  - 3.3.1 Error Identification [S12].
- **What to do:**
  - **Code fields** (question variables, feedback variables, CAS answers):
    whichever editor component is chosen (CodeMirror, Monaco or similar),
    turn on its documented "Tab moves focus" or Escape-then-Tab mode, and
    write the shortcut on screen. **UNVERIFIED:** each editor's exact
    mechanism. Check its accessibility docs at selection time.
  - **Collapsible sections** (mirroring Moodle's form): use real buttons with
    `aria-expanded` and `aria-controls`. Qtests stay collapsed by default
    (Michele's rule), but their header must still be reachable and say how
    many tests there are.
  - **PRT editor, one row per node:**
    - each row is a labelled group ("Node 2 of 4");
    - after **Add node**, focus moves to the new row's first field;
    - after **Delete node**, focus moves to the next row (or Add node) and
      the status region says "Node 3 deleted";
    - a confirmation for delete is fine if it is an accessible dialog with
      focus trapped inside it and returned afterwards.
  - **STACK-API validation errors:** plain words next to the field, linked
    with `aria-describedby`, with focus or a summary link to the first error.
  - **Keep this pattern from the dev UI:** the decorative highlight overlay
    is hidden from screen readers (`aria-hidden`), and the real textarea
    keeps its label (`ui/editor_highlight.py:140,163`).
- **When:** B1.

### B5. The PRT tree graph
- [ ] **Item:** Make the graph never the only way to understand or edit the
  tree.
- **Why:**
  - 1.1.1 Non-text Content.
  - 2.1.1 Keyboard.
  - 1.4.1 Use of Colour.
  - 1.4.11 Non-text Contrast (3:1 for edges, nodes and the focus ring) [S12].

  Today the graph is a Graphviz image (`ui/prt_editor.py:163-164`).
- **What to do:**
  - Treat the node rows (B4) as the accessible equivalent. Give the graph a
    text alternative that says so, plus a short summary ("4 nodes; node 1
    true → node 2, false → stop, score 0").
  - True and false branches carry the text labels "T" and "F", never colour
    alone (the current diagram already labels them, per
    `ui/prt_editor.py:163`).
  - If the graph becomes interactive (click a node to jump to its row),
    follow the W3C ARIA tree-view pattern [S13]:
    - roles `tree`, `treeitem` and `group`, with `aria-expanded`;
    - arrow keys move between and open or close nodes;
    - Home and End go to the first and last node;
    - Enter activates a node;
    - the tree has an accessible name.
- **When:** B1 for the text alternative. When the interactive graph is built,
  follow the pattern from its first version.

### B6. Maths rendering (MathJax)
- [ ] **Item:** Accessible maths in the preview and in the chat.
- **Why:** Screen readers need speech or MathML for formulas. The dev UI's
  preview loads **MathJax 2.7.7** (`ui/interactive_preview.py:45-51`),
  inherited from STACK's output. MathJax v4 documents speech generation
  (`a11y/speech`), keyboard expression exploration (`a11y/explorer`, rewritten
  in v4 to follow ARIA more closely) and Nemeth/Euro Braille output. In v4,
  assistive MathML is **no longer on by default** [S14].
- **What to do:**
  - In the React app, render maths outside the STACK preview with MathJax v4
    and the a11y explorer and speech components switched on.
  - For the STACK preview through our server (D10), test what STACK's own
    MathJax gives a screen reader. **UNVERIFIED:** how accessible v2.7.7's
    output is.
  - Keep raw TeX/Maxima available as text in the editor; it is readable by
    screen readers.
- **When:** BS (B1 if a launch customer needs it).

### B7. Drag-and-drop and pointer gestures
- [ ] **Item:** A non-drag way to do everything that can be dragged.
- **Why:** 2.5.7 Dragging Movements (AA, new in 2.2) and 2.1.1 Keyboard
  [S12].
- **What to do:**
  - Uploads (D9): the drop zone also has a normal "Choose files" button.
  - Any reordering (nodes, sections, inputs) gets "Move up" and "Move down"
    buttons.
  - Parsons blocks in the STACK preview are STACK's student widget. Our
    preview just shows them, so note in the accessibility statement that
    student-side accessibility is STACK's and Moodle's (UNVERIFIED how
    accessible STACK's Parsons widget is).
- **When:** B1.

### B8. Login, API keys, contrast, size, reflow
- [ ] **Login:** login is delegated to GitHub (D7), so the GitHub page is
  GitHub's responsibility. On our side: no CAPTCHA, and **allow paste and
  password managers** in the API-key field (3.3.8 Accessible Authentication;
  an API key is the kind of thing users must be able to paste).
- [ ] **Contrast:**
  - text at least 4.5:1 (1.4.3);
  - UI parts, focus rings and graph edges at least 3:1 (1.4.11);
  - check every colour token in light **and** dark themes, including the
    syntax-highlighting colours.
- [ ] **Target size:** at least 24×24 px (2.5.8). Watch toolbar icons and the
  small "x" buttons on rows.
- [ ] **Reflow** at 320 CSS px width (1.4.10). WCAG excepts content that
  "require[s] two-dimensional layout", which arguably includes code areas;
  everything else must reflow.
- [ ] **Hover/focus pop-ups** (1.4.13): can be dismissed and stay put while
  hovered.
- [ ] **Time limits** (2.2.1): a session that expires during a long run must
  warn and allow extending. D11 "runs survive refresh" helps here.
- [ ] **Language** (3.1.2): mark Italian or other-language question text with
  `lang` inside the English interface, so screen readers switch voice.
- **When:** B1.

### B9. Testing plan
- [ ] **Automated, every change (CI):**
  - axe-core run by the end-to-end tests on each important page state:
    empty chat, run in progress, thinking expanded, editor with qtests
    expanded, preview, error state;
  - a JSX accessibility linter in the React build.

  Automated tools find only part of the problems. They are a floor, not
  proof.
- [ ] **Keyboard-only walkthrough, every release:** a written script covering:
  1. log in;
  2. connect a bank;
  3. add an API key;
  4. pick a question (preview only, nothing starts);
  5. chat;
  6. **Stop mid-run**;
  7. edit a PRT (add and delete a node);
  8. expand qtests;
  9. preview;
  10. export a Moodle file.

  Pass means no mouse, a visible focus ring the whole way, and nothing
  trapped or hidden.
- [ ] **Screen readers, before each customer-facing release:**
  - NVDA with Firefox or Chrome (Windows);
  - VoiceOver with Safari (macOS);
  - spot checks with VoiceOver on iOS;
  - optionally JAWS and TalkBack.
- [ ] **Display settings:** zoom to 200% and 400%, Windows high-contrast
  (forced colours), and reduced motion.
- [ ] **External audit and a conformance report** against EN 301 549 (VPAT
  "EU" edition or similar) before selling to public institutions.
- [ ] **Paid sessions with disabled users** (blind teachers exist; maths
  teachers who use screen readers are the hardest case).
- **When:**
  - B1: CI checks, keyboard script, NVDA and VoiceOver passes.
  - BS: external audit and conformance report.
  - L: user sessions every year.

### B10. Accessibility statement
- [ ] **Item:** A public page covering:
  - target (WCAG 2.2 AA / EN 301 549);
  - current status (partially or fully conformant);
  - known gaps, with dates for fixing them (e.g. maths in the STACK preview,
    the Parsons widget);
  - how it was assessed (self-assessment or third party) and when;
  - a feedback contact with a promised reply time;
  - an alternative way to get help.
- **Why:**
  - If the EAA applies, service providers must publish how the service meets
    the requirements, "in a manner which is accessible to persons with
    disabilities" (Art. 13(2), Annex V) [S9].
  - Public buyers will ask for it.
  - Art. 50(5) AI Act ties the AI disclosures to accessibility requirements
    [S1].
  - The EU has a model statement for public-sector sites (Commission
    Implementing Decision (EU) 2018/1523, **UNVERIFIED**, not fetched today).
    It is a good template even though we are not public sector.
- **When:** B1 (a short honest version). BS (after the audit).
- **[LAWYER]** only if the EAA applies to us.

---

## Sources (all accessed 2026-10-03)

- [S1] Regulation (EU) 2024/1689 (AI Act), OJ L 2024/1689, 12.7.2024.
  - Official link: https://eur-lex.europa.eu/eli/reg/2024/1689/oj
  - Read via http://publications.europa.eu/resource/celex/32024R1689
  - Used: Art. 2(1)(c), 3, 25(1), 50(5).
- [S2] Regulation (EU) 2026/1744 (Digital Omnibus on AI), OJ L 2026/1744, 24.7.2026.
  - Official link: https://eur-lex.europa.eu/eli/reg/2026/1744/oj
  - Read via http://publications.europa.eu/resource/celex/32026R1744
  - Used: Art. 1(5) new Art. 4; Art. 111(4); Art. 113; Art. 4 (entry into force).
- [S3] European Commission, AI Act Service Desk (consolidated text "as at 27 July 2026"):
  - Art. 50: https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-50
  - Art. 4: …/article-4
  - Art. 6: …/article-6
  - Art. 111: …/article-111
  - Art. 113: …/article-113
  - Annex III: …/annex-3
  - Art. 3: …/article-3
- [S4] Commission, Guidelines on the transparency obligations under Art. 50, C(2026) 5054 final, 20.7.2026 (content approved; formal adoption pending at that date).
  - Page: https://digital-strategy.ec.europa.eu/en/library/guidelines-transparency-obligations-providers-and-deployers-ai-systems
  - Annex PDF: https://ec.europa.eu/newsroom/dae/redirection/document/131215
  - Cover note: …/131214
  - Paragraphs cited: (10)-(11), (27), (30), (38), (40), (42), (63), (68), (74), (87), (90)-(92), (131), (144), (146), (152), (153).
- [S5] Commission FAQ, Transparency obligations under Article 50 (last update 24.7.2026): https://digital-strategy.ec.europa.eu/en/faqs/transparency-obligations-under-article-50-ai-act
- [S6] Code of Practice on Transparency of AI-generated Content (final, 10.6.2026).
  - Page: https://digital-strategy.ec.europa.eu/en/policies/code-practice-ai-generated-content
  - PDF: https://ec.europa.eu/newsroom/dae/redirection/document/129555
  - Section 1, Measures 1.1-1.4, 4.1-4.2; glossary ("containerised text", "very short text").
- [S7] Commission news, "Strong backing for the Code of Practice…" (31.7.2026, list updated 24.9.2026): https://digital-strategy.ec.europa.eu/en/news/strong-backing-code-practice-transparency-ai-generated-content
- [S8] Draft Commission guidelines on the classification of high-risk AI systems (for consultation, 19.5.2026).
  - Page: https://digital-strategy.ec.europa.eu/en/library/draft-commission-guidelines-classification-high-risk-ai-systems
  - PDF: https://ec.europa.eu/newsroom/dae/redirection/document/128561
  - Paragraphs cited: (70), (104)-(108), (220)-(225) and the 3(b) examples.
- [S9] Directive (EU) 2019/882 (European Accessibility Act), OJ L 151, 7.6.2019.
  - Official link: https://eur-lex.europa.eu/eli/dir/2019/882/oj
  - Read via http://publications.europa.eu/resource/celex/32019L0882
  - Used: Art. 2, 3, 4(5), 13, 14, 31, 32.
- [S10] Directive 2014/24/EU (public procurement), Art. 42(1).
  - Official link: https://eur-lex.europa.eu/eli/dir/2014/24/oj
  - Read via http://publications.europa.eu/resource/celex/32014L0024
- [S11] AccessibleEU (European Commission), "The European accessibility standard EN 301 549 has been updated", 7.9.2026: https://accessible-eu-centre.ec.europa.eu/content-corner/news/european-accessibility-standard-en-301-549-has-been-updated-2026-09-07_en
- [S12] W3C, WCAG 2.2: https://www.w3.org/TR/WCAG22/ and "What's New in WCAG 2.2": https://www.w3.org/WAI/standards-guidelines/wcag/new-in-22/
- [S13] W3C WAI-ARIA Authoring Practices, Tree View pattern: https://www.w3.org/WAI/ARIA/apg/patterns/treeview/
- [S14] MathJax documentation, Accessibility (v4): https://docs.mathjax.org/en/latest/basic/accessibility.html

**Not verified today (pointers only):**
- Italian AI law 132/2025 and the Italian EAA transposition.
- Commission Implementing Decision (EU) 2018/1523 (model accessibility statement).
- The Tab-handling mechanisms of specific code-editor components.
- Whether Anthropic's API output carries a text watermark.
- Non-EU accessibility and AI laws.
- Whether the Art. 50 Guidelines have been formally adopted, and whether the
  high-risk guidelines are final.
