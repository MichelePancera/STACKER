/* data.js: the pretend bank around the real questions.
   The questions' CONTENT comes from MK.samples (generated from
   reference/examples/ and measured on STACK). Everything else here is
   ILLUSTRATIVE: people, dates, versions, Moodle states, requests, drafts,
   materials, usage. The "Mockup notes" toggle says so on each screen.
   Today in the mockup is Saturday 4 October 2026. */
"use strict";

MK.data = {
  today: "Sat 4 Oct",
  user: { name: "Michele Pancera", first: "Michele", handle: "MichelePancera", initial: "M" },
  // Fictional colleagues: names from the plan's own examples.
  people: {
    anna: { name: "Anna", initial: "A" },
    luca: { name: "Luca", initial: "L" },
  },
  banks: {
    la: {
      id: "la", name: "Linear algebra", repo: "your-school/linear-algebra",
      link: { moodleBank: "Linear algebra 2026 course bank", site: "moodle.your-school.example", gitsync: "1.2.1", checked: "1 min ago" },
      count: 14, visibility: "private",
    },
    we: { id: "we", name: "Worked examples", repo: "MichelePancera/worked-examples", link: null, count: 4, visibility: "public" },
  },
  // Categories as the bank's layout reports them (gitsync shape: Moodle's own names).
  categories: {
    la: ["U03 – Linear systems", "U04 – Vector spaces", "U05 – Rank", "U06 – Determinants", "U07 – Lines and planes", "U09 – Inner products", "Warm-up"],
    we: ["Diagrams", "Proofs", "Basics"],
  },
};

/* The bank's questions. Titles and idnumber stems are the reference files'
   own; versions, dates and Moodle states are illustrative.
   moodle: in | send | moodle | both | new | only | removed
   sample: the key into MK.samples when the mockup has the real content. */
MK.data.questions = [
  { id: "u0308", bank: "la", cat: "U03 – Linear systems", title: "Ax=0 admits non trivial solutions", idn: "TS.AL.U3.08", langs: "it · en", v: 4, date: "8 Sep", moodle: "in", sample: "u0308", kind: "Parsons proof + multiple choice" },
  { id: "u0406", bank: "la", cat: "U04 – Vector spaces", title: "Polynomials forming a basis and coordinates", idn: "TS.AL.U4.06", langs: "it · en", v: 2, date: "19 Aug", moodle: "in" },
  { id: "u0410", bank: "la", cat: "U04 – Vector spaces", title: "Intersection and Sum of Subspaces", idn: "TS.AL.U4.10", langs: "it · en", v: 3, date: "2 Oct", moodle: "removed", removedBy: "you", removedOn: "2 Oct", usedInQuiz: 1 },
  { id: "subsp", bank: "la", cat: "U04 – Vector spaces", title: "Find subspaces (prt example)", idn: "TS.AL.U4.12", langs: "en", v: null, date: "", moodle: "only" },
  { id: "u0508", bank: "la", cat: "U05 – Rank", title: "Calculate the rank of a matrix given a parameter", idn: "TS.AL.U5.08", langs: "it · en", v: 3, date: "2 Oct", moodle: "both" },
  { id: "u0613", bank: "la", cat: "U06 – Determinants", title: "Determine parameter for invertible matrix", idn: "TS.AL.U6.13", langs: "it · en", v: 2, date: "19 Aug", moodle: "in", sample: "u0613", kind: "Four parts: algebraic, set, checkbox, matrix" },
  { id: "u0701", bank: "la", cat: "U07 – Lines and planes", title: "Determine a cartesian equation of a line", idn: "TS.AL.U7.01", langs: "it · en", v: 3, date: "19 Aug", moodle: "in", draft: { by: "you", since: "Thu 2 Oct", saved: "yesterday", from: 3, note: "Concept-check options reworded" } },
  { id: "u0702", bank: "la", cat: "U07 – Lines and planes", title: "Determine a cartesian equation of the plane", idn: "TS.AL.U7.02", langs: "it · en", v: 3, date: "30 Sep", moodle: "send", sample: "u0702", kind: "Equation + dropdown" },
  { id: "u0703", bank: "la", cat: "U07 – Lines and planes", title: "Parametric and Cartesian equations, skew lines", idn: "TS.AL.U7.03", langs: "it · en", v: 4, date: "26 Aug", moodle: "in" },
  { id: "u0704", bank: "la", cat: "U07 – Lines and planes", title: "Parametric and cartesian equations of a line", idn: "TS.AL.U7.04", langs: "it · en", v: 2, date: "19 Aug", moodle: "in" },
  { id: "u0705", bank: "la", cat: "U07 – Lines and planes", title: "Equations of line and plane", idn: "TS.AL.U7.05", langs: "it · en", v: 2, date: "19 Aug", moodle: "in" },
  { id: "u0706", bank: "la", cat: "U07 – Lines and planes", title: "determine lines coplanar not coplanar", idn: "TS.AL.U7.06", langs: "it · en", v: 3, date: "26 Aug", moodle: "in" },
  { id: "u0707", bank: "la", cat: "U07 – Lines and planes", title: "determine lines coplanar not coplanar", idn: "TS.AL.U7.07", langs: "it · en", v: 3, date: "26 Aug", moodle: "in" },
  { id: "u0906", bank: "la", cat: "U09 – Inner products", title: "Determine the orthogonal projection", idn: "TS.AL.U9.06", langs: "it · en", v: 2, date: "8 Sep", moodle: "in" },
  { id: "u0907", bank: "la", cat: "U09 – Inner products", title: "inner product and computing of trace matrix", idn: "TS.AL.U9.07", langs: "it · en", v: 2, date: "19 Aug", moodle: "in" },
  { id: "u0908", bank: "la", cat: "U09 – Inner products", title: "Bilinearity Orthonormal basis", idn: "TS.AL.U9.08", langs: "it · en", v: 5, date: "19 Aug", moodle: "moodle", sample: "u0908", kind: "Matrix answer, 5-node tree", draft: { by: "anna", since: "Tuesday", saved: "Thu 2 Oct", from: 5, note: "Regrade: Gram-Schmidt only" } },
  // The question the AI-author story creates (shown once it exists).
  { id: "quad", bank: "la", cat: "Warm-up", title: "Factorise a monic quadratic (randomised)", idn: "", langs: "en", v: null, date: "today", moodle: "new", sample: "quad2", story: true },
  // The second bank: not linked to Moodle or a book, so its road ends at "In your bank".
  { id: "venn", bank: "we", cat: "Diagrams", title: "Venn diagram (randomised counts + shaded region) — inline SVG, no JavaScript", idn: "", langs: "en", v: 2, date: "26 Aug", sample: "venn", kind: "Numerical + inline SVG" },
  { id: "vennjsx", bank: "we", cat: "Diagrams", title: "Venn diagram (randomised counts + shaded region) — JSXGraph", idn: "", langs: "en", v: 1, date: "26 Aug" },
  { id: "parsons", bank: "we", cat: "Proofs", title: "Extend a basis and find dimension of vector subspace", idn: "TS.AL.U4.11", langs: "en · it", v: 1, date: "3 Sep" },
  { id: "min", bank: "we", cat: "Basics", title: "1+1?", idn: "", langs: "en", v: 1, date: "4 Jul" },
];

/* Moodle tags on the story banks: illustrative, except U7.05's "units", which
   is the real file's. Some rows have none, as in the real banks (where 3
   questions of 122 have any). */
const STORY_TAGS = {
  u0308: ["homogeneous systems", "proof"], u0406: ["basis", "coordinates"], u0410: ["subspaces"],
  u0508: ["rank", "parameter"], u0613: ["determinant", "parameter"], u0701: ["lines"], u0702: ["planes"],
  u0703: ["lines", "skew lines"], u0705: ["units"], u0906: ["projection"], u0908: ["Gram-Schmidt"],
  venn: ["Venn diagrams"], vennjsx: ["Venn diagrams", "JSXGraph"], parsons: ["Parsons", "basis"],
};
MK.data.questions.forEach((q) => { q.tags = STORY_TAGS[q.id] || []; });

/* The languages on offer, for the app and for questions (Michele, 2026-10-05:
   "ita eng de swahili fr ja"). Each is named in itself, as language pickers do. */
MK.LANGS = [["it", "Italiano"], ["en", "English"], ["de", "Deutsch"], ["sw", "Kiswahili"], ["fr", "Français"], ["ja", "日本語"]];

MK.q = (id) => MK.data.questions.find((q) => q.id === id);

/* Requests: the bank's open issues, in plain words. Illustrative.
   about: the questions a request concerns (shown beside that question's chat). */
/* The AI author's node descriptions on the story's drafts (it must write one per node: agents/author_scope_check.py).
   Illustrative words, saying what each node's real answer test does; the reference files have none. */
MK.data.storyNodeDescriptions = { quad: { prt1: ["Equal to the teacher's answer"] }, quad2: { prt1: ["Factorised, and equal to the teacher's answer"] } };

MK.data.requests = [
  { n: 16, title: "Check it accepts the plane's equation multiplied by a constant", by: "luca", opened: "Sat 4 Oct", who: null, about: ["u0702"], body: "A student wrote the same plane with every coefficient doubled. Check what mark that gets, and that the feedback still makes sense." },
  {
    n: 14, title: "A warm-up: factorise a monic quadratic with random roots", by: "anna", opened: "Fri 3 Oct", who: null,
    body: "Students factorise a monic quadratic x^2+bx+c whose two roots are different random whole numbers between -5 and 5, not zero. One answer box. Only the factorised form gets marks. If they're wrong, remind them to look for two numbers that multiply to c and add to b.",
  },
  { n: 12, title: "We need 5 questions on eigenvalues", by: "luca", opened: "Mon 29 Sep", who: null, body: "For Unit 10. A mix: computing eigenvalues of a 2×2, a 3×3 with a repeated eigenvalue, and one diagonalisation question.", sub: 5 },
  { n: 11, title: "Two more Gram-Schmidt variants with a 3×3 answer", by: "you", opened: "Fri 26 Sep", who: { by: "anna", since: "Tuesday" }, about: ["u0908"], body: "Like Bilinearity Orthonormal basis, but in R^3 so the answer fits a 3×3 matrix." },
  { n: 9, title: "Unit 5: a rank question with a parameter on a 4×4 matrix", by: "luca", opened: "Tue 16 Sep", who: { by: "luca", since: "Wed 17 Sep" }, about: ["u0508"], body: "" },
];

/* Materials: illustrative files. Each is someone's, and sits in the banks they chose, in
   each either "shared" (everyone working on that bank) or "private" (only its owner).
   Michele's example, 2026-10-05: a file private in every bank (m2), one in two banks (m5),
   one in no bank yet (m3). m4 is a colleague's, shared in Linear algebra. */
MK.data.materials = [
  { id: "m1", name: "Linear algebra notes - Chapter 9.pdf", pages: 40, size: "2.1 MB", state: "ready", banks: { la: "shared" }, by: "you", seen: [{ agent: "Planner", q: "Bilinearity Orthonormal basis", pages: "3-4", date: "30 Sep" }], added: "28 Sep" },
  { id: "m4", name: "Week 1 warm-ups.md", pages: null, size: "6 KB", state: "ready", banks: { la: "shared" }, by: "anna", seen: [], added: "1 Oct" },
  { id: "m2", name: "Exam June 2026.tex", pages: null, size: "48 KB", state: "reading", progress: 60, banks: "all-private", by: "you", seen: [], added: "today" },
  { id: "m5", name: "Unit 7 exercise sheet.pdf", pages: 6, size: "310 KB", state: "ready", banks: { la: "shared", we: "private" }, by: "you", seen: [], added: "3 Oct" },
  { id: "m3", name: "scan_exercise_sheet.pdf", pages: 3, size: "5.4 MB", state: "notext", banks: {}, by: "you", seen: [], added: "today" },
];
/* A file's banks, with your changes: { bankId: "shared" | "private" }. */
MK.matBanks = (m) => {
  if (MK.M.matBanks[m.id]) return MK.M.matBanks[m.id];
  if (m.banks === "all-private") return Object.fromEntries(Object.keys(MK.data.banks).map((b) => [b, "private"]));
  return m.banks;
};
/* The materials you can use in the bank you're in: the files in it, shared or your own private ones. */
MK.materialsHere = () => MK.data.materials.filter((m) => {
  const v = MK.matBanks(m)[MK.M.bankId];
  return v === "shared" || (v === "private" && (!m.by || m.by === "you"));
});

/* My conversations (decision 9): your own conversations with the assistants, each a job on our
   server that a tab attaches to (plan 5.1, foundation 3). Real: the questions and the banks.
   Illustrative: the first messages, times, outcomes and tabs.
   state: working | wait | crashed | ended; outcome: an ended one's result; tab: "this" | "other" | null;
   when: shown as "last activity"; at: minutes before now (for "newest first").
   alt: the row in the mockup bar's other states ("error": a run failed, "done": all ended).
   c-quad, the AI-author story's conversation, follows the live story (screens/conversations.js). */
MK.data.conversations = [
  // The story's question lives in the bank it was started in (ai.js MK.placeStory), and so does its conversation.
  { id: "c-quad", who: "planner", get bank() { return (MK.q("quad") || {}).bank || "la"; }, q: "quad",
    // Started from request #14, or from + New question with the author's own words (ai.js MK.placeStory).
    get request() { return MK.M.story.origin && MK.M.story.origin.kind === "new" ? null : 14; },
    get first() { const o = MK.M.story.origin; return o && o.kind === "new" ? o.text : "A warm-up: factorise a monic quadratic with random roots"; }, state: "working", outcome: null, tab: "this", when: "now", at: 0,
    alt: { done: { state: "ended", outcome: "Added to bank as version 1", tab: null, when: "today 10:04", at: 0 } } },
  { id: "c-tidy", who: "concierge", bank: "la", q: null, request: null, first: "How could I tidy up this bank?", state: "wait", outcome: null, tab: "other", when: "12 min ago", at: 12,
    alt: { done: { state: "ended", outcome: "Nothing changed", tab: null } } },
  { id: "c-613", who: "planner", bank: "la", q: "u0613", request: null, first: "Make the feedback for the checkbox part say which options were wrong.", state: "ended", outcome: "Nothing changed", tab: null, when: "yesterday", at: 1440,
    alt: { error: { state: "crashed", reason: "Our server restarted while the assistant was working. Nothing had been saved yet, so the question is as it was." } } },
  { id: "c-702", who: "planner", bank: "la", q: "u0702", request: null, first: "In the English text, say “Find” instead of “Determine”.", state: "ended", outcome: "Nothing changed", tab: null, when: "today 9:30", at: 60 },
  // Materials says the Planner read Chapter 9 pp. 3-4 for this question on 30 Sep.
  { id: "c-908", who: "planner", bank: "la", q: "u0908", request: null, first: "Check the worked solution against my notes, chapter 9.", state: "ended", outcome: "No reply for 4 hours", tab: null, when: "Tue 30 Sep", at: 4 * 1440 },
  // The question's version 4 is dated 8 Sep.
  { id: "c-308", who: "planner", bank: "la", q: "u0308", request: null, first: "Add the Italian text.", state: "ended", outcome: "Added to bank as version 4", tab: null, when: "Tue 8 Sep", at: 26 * 1440 },
  // The other bank: the list spans banks.
  { id: "c-venn", who: "planner", bank: "we", q: "venn", request: null, first: "Would this still show if Moodle blocks JavaScript?", state: "ended", outcome: "Nothing changed", tab: null, when: "Sat 27 Sep", at: 7 * 1440 },
];

/* Usage this month: illustrative amounts, shown only outside conversations. */
MK.data.usage = {
  month: "October 2026",
  questions: 7,
  cost: 4.1,
  limit: 20,
  days: [0.35, 0, 0.62, 1.4, 0.9, 0, 0.83],
  dayLabels: ["28 Sep", "29", "30", "1 Oct", "2", "3", "4"],
  byQuestion: [["Bilinearity Orthonormal basis", 1.9], ["Factorise a monic quadratic (randomised)", 0.82], ["Determine a cartesian equation of a line", 0.71], ["Calculate the rank of a matrix given a parameter", 0.67]],
  byAgent: [["AI author", 2.6], ["Planner", 1.1], ["Concierge", 0.25], ["Reference picker", 0.15]],
};

/* Models: names from agents/model_registry.py; the recommended set from
   agents/agent_settings.py RECOMMENDED (checked 2026-10-04). */
MK.data.models = ["Grok 4.6", "Claude Sonnet 5", "Claude Opus 4.8", "Claude Haiku 4.5", "DeepSeek V4 Pro", "gpt-oss-120b (open, via OpenRouter)"];
MK.data.agents = [
  { key: "concierge", name: "Concierge", role: "finds your way around your bank", model: "Grok 4.6", effort: "low" },
  { key: "planner", name: "Planner", role: "plans the question with you and reviews every draft", model: "Grok 4.6", effort: "medium" },
  { key: "author", name: "AI author", role: "writes the question", model: "Grok 4.6", effort: "low" },
  { key: "picker", name: "Reference picker", role: "chooses the STACK reference sheets the AI author reads", model: "Claude Haiku 4.5", effort: null },
];

/* Words on screen (plan 3.4), for the Help drawer's glossary. */
MK.data.glossary = [
  ["bank", "git repository", "Keeps all your STACK questions and every version of each. From it they can go to Moodle, into a book, or into a download. Not Moodle's question bank."],
  ["request", "issue", "A note in the bank asking for a question, which anyone can pick up."],
  ["draft", "branch + pull request", "Changes not in your bank yet. Colleagues, downloads and anything that uses the bank (Moodle, a book) still get the current version."],
  ["Add to bank", "merge", "Makes the draft the current version."],
  ["version", "commit on main", "A saved state of a question. Every one is kept."],
  ["working on it", "assignee", "Shows colleagues who is on a request or draft. A flag, never a lock."],
  ["AI author", "Author agent", "The assistant that writes the question during a build."],
  ["reference picker", "Retriever", "Chooses the STACK reference sheets the AI author reads."],
  ["mark to confirm", "question-test verdict", "A test answer whose mark wasn't what was planned: you say which is right."],
  ["question test", "qtest", "An answer STACK tries every time, with the mark it should get."],
  ["potential response tree", "PRT", "How an answer is marked: a chain of tests, each true or false, ending in a score and feedback. Called “how it's marked” outside the editor."],
  ["variant", "random seed", "Each variant has its own random numbers. Never called a version."],
  ["conversation", "one run of the agents", "What you and the assistants say about one piece of work."],
  ["AI key", "API key", "A password that lets this service use your account with an AI provider."],
  ["Moodle key", "web-service token", "Lets us send and bring questions in the courses where you can already edit questions. Only your Moodle administrator can make one."],
  ["link", "gitsync manifest", "Which question in your bank is which question in Moodle."],
  ["Send to Moodle / Bring from Moodle", "import / export (gitsync)", "Moves your bank's current versions to Moodle, or Moodle's edits into a draft you look at first."],
  ["the full form / a short form", "import-safe / compact XML", "The full form writes every setting out, so Moodle can't fill anything in with its own defaults."],
];

/* Your real banks (src/banks.js, generated from question_banks.json): real titles,
   categories, version counts and STACK renders; read-only in the mockup, never marked. */
(MK.realBanks || []).forEach((b) => {
  MK.data.banks[b.id] = { id: b.id, name: b.name, repo: b.repo, link: null, count: b.questions.length, real: true };
  MK.data.categories[b.id] = [...new Set(b.questions.map((q) => q.cat))];
  b.questions.forEach((q) => {
    MK.data.questions.push({ id: q.id, bank: b.id, cat: q.cat, title: q.title, idn: q.idn, tags: q.tags || [], langs: q.langs, v: q.v, date: q.date, sample: q.render ? q.id : null, real: true, path: q.path });
    if (q.render) MK.samples[q.id] = { source: `${b.repo}: ${q.path}`, seed: q.seed, fields: [], render: q.render, grades: [], tests: { cases: [] }, sourcePenalty: q.penalty, title: q.title, real: true };
  });
});
/* The PreTeXt book that one of your real banks feeds (src/book.js, generated): linked by its
   repository, never by the bank's position in banks.js. No book or no such bank: the textbook
   screens show their empty state. */
{
  const fed = Object.values(MK.data.banks).find((b) => MK.book && b.repo === MK.book.bankRepo);
  if (fed) fed.book = MK.book;
}

/* ---------- Where a question goes after the bank (plan §1 principle 3, §4; Michele 2026-10-06) ----------
   Moodle is optional: a bank may feed Moodle (a link), a PreTeXt book (book.js), both, or nothing.
   Every screen asks these instead of assuming a Moodle link. */
MK.linked = (bankId = MK.M.bankId) => !!(MK.data.banks[bankId] || {}).link;
/* Is this question in Moodle? Only on a linked bank, and only once it has been sent ("new" never was). */
MK.inMoodle = (q) => !!q && MK.linked(q.bank) && q.moodle !== "new";
/* The book exercise that uses this question, when its bank feeds a book; else null. */
MK.bookExerciseOf = (q) => {
  const b = q && MK.data.banks[q.bank];
  if (!b || !b.book) return null;
  for (const ch of b.book.chapters) { const ex = ch.exercises.find((e) => e.q === q.id); if (ex) return ex; }
  return null;
};
/* The road's last step for this question: "moodle" (a linked bank), "book" (a book uses it), "both", or ""
   (nothing uses the bank yet: the road ends at In your bank; Download for Moodle stays an action). */
MK.roadEnd = (q) => {
  const moodle = MK.linked(q.bank), book = !!MK.bookExerciseOf(q);
  return moodle && book ? "both" : moodle ? "moodle" : book ? "book" : "";
};
