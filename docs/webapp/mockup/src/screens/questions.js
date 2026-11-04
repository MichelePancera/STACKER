/* questions.js: the bank's Questions page, with three tabs (plan 3.1):
   In the bank, Drafts (unfinished work, by anyone), Requests (asks for
   questions, which anyone can pick up). Plus a request's own page. */
"use strict";
(() => {
const { esc, icon, C, M } = MK;

const bank = () => MK.data.banks[M.bankId];
const bankQuestions = () => MK.data.questions.filter((q) => q.bank === M.bankId && (!q.story || M.story.addedToBank || M.story.started));
const drafts = () => bankQuestions().filter((q) => q.draft || (q.story && M.story.started && !M.story.addedToBank));
const openRequests = () => MK.data.requests.filter((r) => M.bankId === "la");
/* Does this bank hold questions in more than one language? Then the list has a Lang. column,
   the toolbar a Language filter and a question's head its languages (question.js uses it too).
   "it · en" and "en · it" are the same languages, so the order doesn't count. */
const langSet = (q) => String(q.langs || "").split("·").map((l) => l.trim()).filter(Boolean).sort().join(" ");
MK.bankMixesLangs = (bankId) => new Set(MK.data.questions.filter((q) => q.bank === bankId).map(langSet)).size > 1;

/* The tabs appear only when the bank has drafts or requests (one view, decision 45): a lone
   "In the bank" tab is pointless. The tab you are on always shows, so an empty Drafts or
   Requests page still has its tab. */
/* How many drafts and requests the bank you're in has: the tabs and the Ctrl+K list (shell.js) read the same. */
MK.bankWork = () => ({ drafts: MK.state("drafts") === "empty" ? 0 : drafts().length, requests: MK.state("requests") === "empty" ? 0 : openRequests().length });
/* Questions that are really in the bank: not the rows only Moodle still has. */
const inBank = (q) => !["only", "removed"].includes(q.moodle) && !(q.story && !M.story.addedToBank);
/* The tabs count what the page has read. A bank not read yet (loading, first copy, can't open)
   has no tabs at all; the mockup's empty bank has no questions, drafts or requests, so the same
   rule hides its tabs (a real empty bank with a request would still show Requests). */
function tabsFor(current, o = {}) {
  if (o.unread) return "";
  const { drafts: nDrafts, requests: nReq } = o.empty ? { drafts: 0, requests: 0 } : MK.bankWork();
  const items = [
    { id: "questions", label: "In the bank", count: o.empty ? 0 : bankQuestions().filter(inBank).length, href: "questions" },
    ...(nDrafts || current === "drafts" ? [{ id: "drafts", label: "Drafts", count: nDrafts, href: "drafts" }] : []),
    ...(nReq || current === "requests" ? [{ id: "requests", label: "Requests", count: nReq, href: "requests" }] : []),
  ];
  return items.length > 1 ? C.tabs("Questions in this bank", items, current, { panel: "questions-panel" }) : "";
}

/* The header every tab shares: bank name, its Moodle link, the Concierge.
   Moodle is optional (log 2026-10-06): an unlinked bank says nothing about it here
   (Link to Moodle is in Settings → Banks, Download for Moodle on every question).
   o.state: what the page has read. A bank not read yet (loading, first copy, can't open) shows
   no comparison with Moodle or the book, and no "checked" time; an empty bank has nothing to send. */
function bankHead(o = {}) {
  const b = bank();
  const linked = b.link;
  const unread = ["loading", "firstopen", "error"].includes(o.state);
  const counted = !unread && o.state !== "empty";
  const checked = unread ? "" : ` · Moodle checked ${esc(b.link ? b.link.checked : "")}`;
  const link = linked ? `<p class="row-s small muted bank-link">${icon("sync")}<span>Linked to <b>${esc(b.link.moodleBank)}</b> on ${esc(b.link.site)}${checked}</span>${unread ? "" : C.iconBtn("refresh", "Check Moodle again", { act: "toast", arg: "Checked Moodle just now. Nothing new." })}</p>` : "";
  const tech = M.techNames ? `<span class="tech">${esc(b.repo)} · layout: ${linked ? "gitsync" : "native"}</span>` : "";
  const chip = linked && counted ? `<a class="btn btn--sm btn--wrap" href="#moodle">${icon("sync")}<span>Moodle: 1 to send · 1 changed in Moodle · 1 changed in both</span>${icon("chev-right")}</a>` : "";
  // A bank that feeds a PreTeXt book says so beside Moodle (textbook.js; a draft for Michele, plan 6.1). Nothing on other banks.
  const bc = b.book && MK.bookCounts && counted ? MK.bookCounts() : null;
  const bookChip = bc ? `<a class="btn btn--sm btn--wrap" href="#book">${icon("book")}<span>Book: ${MK.plural(bc.merged, "question")} in it · ${bc.waiting} waiting</span>${icon("chev-right")}</a>` : "";
  return `<div class="page-head"><div class="page-head__title"><h1 class="t-h1">${esc(b.name)}</h1>${link}${tech}</div>
    <div class="btn-group">${chip}${bookChip}${o.right || ""}</div></div>`;
}

/* ---------- In the bank ----------
   One row shape (decision 45). The tick column only while selecting, the Lang. column only
   when the bank mixes languages, the Moodle column only on a linked bank. */
/* The list is a grid drawn as a table for screen readers (role="table", WCAG 1.3.1): each cell is
   read with its column's name. The phone meta line sits in the title cell and shows only when
   the other cells are hidden, so nothing is read twice. */
function questionRow(q, o = {}) {
  const ticked = !!(o.select && M.selected[q.id]);
  const ghost = q.moodle === "only";
  const struck = q.moodle === "removed";
  // Rows only Moodle still has sit in their own group, whose heading says they aren't in the bank:
  // their "In your bank" cell stays blank on screen, and says so to a screen reader.
  const away = ghost || struck;
  const status = away ? '<span class="sr-only">Not in your bank</span>' : q.draft ? `${C.versionBadge(q)} ${C.badge("Draft open", "draft")}` : C.versionBadge(q);
  const path = M.techNames ? `<span class="tech">top/${esc(q.cat.replace(/ – /, "-").replace(/\s+/g, "-"))}/${esc(q.title.replace(/[^\w]+/g, "-"))}.xml${q.draft ? ` · draft branch question/${q.id}` : ""}</span>` : "";
  const title = ghost ? `<span>${esc(q.title)}</span>` : `<a href="#q-${q.id}">${esc(q.title)}</a>`;
  const check = !o.select ? "" : `<span role="cell" class="qrow__tick">${away ? "" : `<input type="checkbox" aria-label="Select ${esc(q.title)}" data-act="tick" data-arg="${q.id}" ${ticked ? "checked" : ""} style="width:18px;height:18px;accent-color:var(--accent)">`}</span>`;
  const moodleCell = ghost ? C.btn("Bring from Moodle", { size: "sm", kind: "quiet", href: "#moodle-bring" })
    : struck ? C.btn("Review removals", { size: "sm", kind: "quiet", href: "#moodle-removals" }) : C.moodleState(q.moodle);
  const moodleCol = o.linked ? `<span role="cell" class="col-moodle">${moodleCell}</span>` : "";
  return `<div role="row" class="${MK.cx("qrow", ticked && "is-selected", ghost && "qrow--ghost", struck && "qrow--struck")}">
    ${check}<div role="rowheader" class="qrow__title">${title}${C.tags(q.tags)}${path}<span class="qrow__mobile-meta"><span>${q.idn ? esc(q.idn) : "no idnumber"}</span>${away ? "" : status}${o.linked ? (away ? moodleCell : C.moodleState(q.moodle)) : ""}</span></div>
    <span role="cell" class="col-meta col-id">${q.idn ? esc(q.idn) : '<span class="muted">no idnumber</span>'}</span>${o.lang ? `<span role="cell" class="col-meta col-lang">${esc(q.langs)}</span>` : ""}
    <span role="cell" class="col-status">${status}</span>${moodleCol}<span role="cell" class="col-meta col-date">${esc(q.date)}</span></div>`;
}
/* The list's columns: only those this bank has something to show in (one view, decision 45).
   lg = desktop; md = under 1200 px (no language or date column); sm = phones (title only). */
function qcols({ select, linked, lang }) {
  const tick = select ? ["28px"] : [];
  return {
    lg: [...tick, "minmax(0, 1fr)", "120px", ...(lang ? ["64px"] : []), "150px", ...(linked ? ["170px"] : []), "70px"].join(" "),
    md: [...tick, "minmax(0, 1fr)", "120px", "150px", ...(linked ? ["170px"] : [])].join(" "),
    sm: [...tick, "minmax(0, 1fr)"].join(" "),
  };
}
function questionList(list, o = {}) {
  // Rows only Moodle still has (ghost: only in Moodle; struck: removed from the bank) are not in the
  // bank, so they leave their categories for one group at the end, on a linked bank only
  // (ui_sync_addendum M8.1). Each category then counts what the bank really holds.
  const here = list.filter((q) => !["only", "removed"].includes(q.moodle));
  const away = o.linked ? list.filter((q) => ["only", "removed"].includes(q.moodle)) : [];
  const cats = [...new Set(here.map((q) => q.cat))];
  const span = 4 + (o.select ? 1 : 0) + (o.lang ? 1 : 0) + (o.linked ? 1 : 0);
  const head = `<div role="rowgroup"><div class="qhead" role="row">${o.select ? '<span role="columnheader"><span class="sr-only">Select</span></span>' : ""}<span role="columnheader">Question</span><span role="columnheader" class="col-id">idnumber</span>${o.lang ? '<span role="columnheader" class="col-lang">Lang.</span>' : ""}<span role="columnheader" class="col-status">In your bank</span>${o.linked ? '<span role="columnheader" class="col-moodle">Moodle</span>' : ""}<span role="columnheader" class="col-date">Changed</span></div></div>`;
  // A group: its heading row holds the fold button (one cell across the whole row), then its rows.
  const group = (key, label, words, rows) => {
    const folded = !!M.collapsedCats[key];
    return `<div class="qgroup" role="rowgroup" aria-label="${esc(label)}, ${MK.plural(rows.length, "question")}"><div class="qgroup__head" role="row"><div role="rowheader" aria-colspan="${span}" class="qgroup__cell"><button type="button" data-act="toggle-cat" data-arg="${esc(key)}" aria-expanded="${!folded}" data-focus-key="cat-${esc(key)}">${icon(folded ? "chev-right" : "chev-down")}${words}</button></div></div>${folded ? "" : rows.map((q) => questionRow(q, o)).join("")}</div>`;
  };
  const groups = cats.map((cat) => {
    const rows = here.filter((q) => q.cat === cat);
    return group(cat, cat, `<span>${esc(cat)}</span><span class="muted">· ${MK.plural(rows.length, "question")}</span>`, rows);
  }).join("");
  const nOnly = away.filter((q) => q.moodle === "only").length, nGone = away.length - nOnly;
  const awayWords = [nOnly ? `only in Moodle (${nOnly})` : "", nGone ? `removed, still in Moodle (${nGone})` : ""].filter(Boolean).join(" · ");
  const awayGroup = away.length ? group("moodle-not-in-bank", "Not in your bank", `<span>Not in your bank:</span><span class="muted">${awayWords}</span>`, away) : "";
  const c = qcols(o);
  return `<div class="qlist" role="table" aria-label="Questions in ${esc(bank().name)}" style="--qcols:${c.lg};--qcols-md:${c.md};--qcols-sm:${c.sm}">${head}${groups}${awayGroup}</div>`;
}
MK.ACTIONS["toggle-cat"] = (cat) => { M.collapsedCats[cat] = !M.collapsedCats[cat]; };
MK.ACTIONS["f-cat"] = (cat) => { M.catFilter = cat; M.collapsedCats[cat] = false; };
function bulkBar(selecting) {
  const n = Object.values(M.selected).filter(Boolean).length;
  if (!n || !selecting) return "";
  return `<div class="bulkbar" role="region" aria-label="Selected questions"><b>${n} selected</b>
    ${C.btn("Download for Moodle", { icon: "download", act: "download-selected" })}${C.btn("Check with STACK", { act: "toast", arg: `Checked ${n} with STACK: they build, and every question test is as expected.` })}${C.btn("Clear", { kind: "quiet", act: "clear-ticks" })}
    <span class="muted small">Neither creates anything: no draft, no request.</span></div>`;
}
MK.ACTIONS.tick = (id) => { M.selected[id] = !M.selected[id]; MK.announce(`${Object.values(M.selected).filter(Boolean).length} selected.`, { replace: true }); };
/* The bulk bar downloads the ticked questions (question.js reads them), never the last question opened. */
MK.ACTIONS["download-selected"] = () => { M.dialog = { id: "download", arg: "selected" }; };
// Clear unticks but keeps the ticks showing (Done hides them); the "Selecting" state hands over to the real one.
MK.ACTIONS["clear-ticks"] = () => { M.selected = {}; if (M.st.questions === "select") { M.st.questions = "normal"; M.selecting = true; } };
/* Select / Done: the list shows its ticks only after Select (one view, decision 45). */
MK.ACTIONS["select-mode"] = () => {
  const on = M.selecting || MK.state("questions") === "select";
  if (on) { M.selecting = false; M.selected = {}; if (M.st.questions === "select") M.st.questions = "normal"; MK.announce("Selection cleared."); }
  else { M.selecting = true; MK.announce("Tick the questions you want."); }
};

/* ---------- The Concierge's advice on tidying the bank (Michele, 2026-10-05) ----------
   The facts come from the bank's own rows, so the advice is real on every bank,
   your real ones included. In the product, code finds the facts (a "bank check"
   the Concierge reads: duplicates, missing idnumbers, patterns) and the
   Concierge adds the judgement and the words. Most useful first. */
const groupBy = (list, key) => list.reduce((m, x) => { const k = key(x); (m[k] = m[k] || []).push(x); return m; }, {});
const quote = (t) => `“${esc(t)}”`;
const nameOf = (q) => q.idn ? `<b>${esc(q.idn)}</b>` : quote(q.title);
const stripNumbering = (t) => t.replace(/^\s*U\d+\.[A-Z]?\d+\s*[-–:]\s*/i, "").trim();
MK.tidyAdvice = (bankId) => {
  const qs = MK.data.questions.filter((q) => q.bank === bankId && q.moodle !== "only" && !(q.story && !M.story.addedToBank));
  const n = qs.length, out = [];
  if (!n) return out;
  // Two questions with one idnumber: Moodle's import keeps only one (Trieste, 2026-09-08).
  Object.entries(groupBy(qs.filter((q) => q.idn), (q) => q.idn)).filter(([, g]) => g.length > 1).slice(0, 1).forEach(([idn]) =>
    out.push(`Two questions share the idnumber <b>${esc(idn)}</b>. When Moodle imports both, it silently keeps only one: give one a new idnumber.`));
  // The same title twice.
  const same = Object.values(groupBy(qs, (q) => stripNumbering(q.title).toLowerCase())).filter((g) => g.length > 1);
  if (same.length) out.push(`${nameOf(same[0][0])} and ${nameOf(same[0][1])} have the same title, ${quote(stripNumbering(same[0][0].title))}, so in a list nobody can tell them apart. Say in each what it asks.${same.length > 1 ? ` (${MK.plural(same.length - 1, "more pair")} like this.)` : ""}`);
  // No categories.
  const noCat = qs.filter((q) => q.cat === "(no category)");
  const unitOf = (q) => +(((q.idn || "").match(/(?:^|\.)U(\d+)\./i) || q.title.match(/^U(\d+)\./i) || [])[1] || NaN);
  const units = [...new Set(qs.map(unitOf).filter((u) => u >= 0))].sort((a, b) => a - b);
  if (noCat.length === n) out.push(`All ${n} questions sit in no category. ${units.length > 1 ? `Their idnumbers already name ${units.length} units (U${units[0]} to U${units[units.length - 1]}): a category per unit would follow the course.` : "Grouping them by topic would make the bank easier to find your way in."}`);
  else if (noCat.length) out.push(`${MK.plural(noCat.length, "question sits", "questions sit")} outside every category.`);
  // Categories named after a state, not a topic.
  const cats = [...new Set(qs.map((q) => q.cat))].filter((c) => c !== "(no category)");
  const isState = (c) => /not[-_ ]?yet|to[-_ ]?do|^(tests?|old|new|drafts?|tmp|cestino)\b/i.test(c);
  const stateTops = [...new Set(cats.filter(isState).map((c) => c.split(" / ")[0]))];
  if (stateTops.length) out.push(`${stateTops.map(quote).join(" and ")} ${stateTops.length === 1 ? "says" : "say"} where questions stand, not what they're about. That changes; the topic doesn't. A tag can carry it.`);
  // One subject in two categories.
  const similar = Object.values(groupBy(cats.filter((c) => !isState(c)), (c) => c.toLowerCase().replace(/[^a-z]/g, ""))).filter((g) => g.length > 1);
  if (similar.length) out.push(`${similar[0].map(quote).join(" and ")} look like one subject in two places. Merge them, or name what makes them different.`);
  // Titles that are only a code.
  const codeOnly = qs.filter((q) => /^[A-Z]*\d+([.\-_][A-Z]*\d+)*$/i.test(q.title.trim()));
  if (codeOnly.length) out.push(`${codeOnly.length === n ? "Every title is" : `${codeOnly.length} of ${n} titles are`} only a code (${quote(codeOnly[0].title)}). A title that says what the question asks makes the bank searchable; the code is already the idnumber's job.`);
  // idnumbers in more than one pattern.
  const withIdn = qs.filter((q) => q.idn);
  const families = Object.values(groupBy(withIdn, (q) => q.idn.replace(/\d+/g, "#")));
  if (families.length > 1) out.push(`The idnumbers follow ${families.length} patterns: ${families.slice(0, 3).map((g) => `<b>${esc(g[0].idn)}</b> (${g.length})`).join(" and ")}. One pattern keeps them in order.`);
  // Missing idnumbers.
  const noIdn = n - withIdn.length;
  if (noIdn) out.push(`${noIdn === n ? "No question has an" : `${noIdn} of ${n} questions have no`} idnumber. ${bank().link ? "Moodle uses it to recognise a question when it comes back" : "Moodle uses it to recognise a question you import again"}; I can propose one for each${withIdn.length >= 3 && families.length === 1 ? `, in your pattern (${esc(withIdn[0].idn)})` : ""}.`);
  // Unit numbers written both ways.
  const short = qs.find((q) => /^U\d\./i.test(q.title)), padded = qs.find((q) => /^U0\d\./i.test(q.title));
  if (short && padded) out.push(`Titles write unit numbers both ways, ${quote(short.title.split(/\s+[-–]/)[0])} and ${quote(padded.title.split(/\s+[-–]/)[0])}. With U03 the list sorts right (U10 after U09, not after U1).`);
  // Tags.
  const tagged = qs.filter((q) => q.tags && q.tags.length).length;
  if (tagged < n / 2) out.push(`${tagged ? `Only ${tagged} of ${n} questions have` : "No question has"} tags. Tags find questions across categories (every question with a parameter, say); I can suggest a few for each from its text.`);
  const tagIsIdn = qs.filter((q) => q.idn && (q.tags || []).includes(q.idn));
  if (tagIsIdn.length) out.push(`${MK.plural(tagIsIdn.length, "question repeats its", "questions repeat their")} idnumber as a tag; the idnumber is already searchable.`);
  // Small letters.
  const low = qs.filter((q) => /^[a-z]/.test(stripNumbering(q.title)));
  if (low.length) out.push(`${MK.plural(low.length, "title starts", "titles start")} with a small letter (${quote(low[0].title)}).`);
  return out;
};
function tidyReply() {
  const items = MK.tidyAdvice(M.bankId);
  if (!items.length) return "<p>This bank already looks tidy: every question has a category, an idnumber and a title of its own.</p>";
  const shown = items.slice(0, 5), more = items.length - shown.length;
  const linked = bank().link ? "<p>This bank is linked to Moodle, so moving a question to another category makes a new question in Moodle and leaves the old one there. I'd agree each move with you first.</p>" : "";
  return `<p>What I'd tidy, most useful first:</p><ol class="tidy-list">${shown.map((t) => `<li>${t}</li>`).join("")}</ol>${more ? `<p class="muted small">${MK.plural(more, "smaller thing")} too, if you want ${more === 1 ? "it" : "them"}.</p>` : ""}${linked}<p>Which one shall we start with?</p>`;
}
const TIDY_ASK = "How could I tidy up this bank?";
MK.tidySend = (text) => {
  if (!/tidy|reorgan|organi[sz]|riordin|ordin|clean|order/i.test(text)) { M.form["composer-concierge"] = TIDY_ASK; MK.toast("The mockup knows one question here. It's in the box now: press Send."); return true; }
  M.tidyAsk = text; M.form["composer-concierge"] = ""; M.chatFiles = []; M.tidyReady = false;
  M.st.questions = "tidy";
  setTimeout(() => { if (MK.state("questions") === "tidy" && M.tidyReady === false) { M.tidyReady = true; MK.announce("The Concierge replied."); MK.render(); } }, 1800);
  return true;
};
MK.ACTIONS["tidy-stop"] = () => { M.tidyReady = null; M.st.questions = "normal"; MK.toast("Stopped. Nothing was changed.", { done: true }); };

function concierge() {
  const tidy = MK.state("questions") === "tidy";
  const thinking = tidy && M.tidyReady === false;
  const body = !tidy ? C.note("A blank chat (Michele, 2026-10-05): no greeting, no starters. Opening it sends and bills nothing.")
    : `${C.msgYou(esc(M.tidyAsk || TIDY_ASK))}${thinking ? C.msgAgent("concierge", "", { live: ["Reading the titles, idnumbers, tags and categories of every question…"] }) : C.msgAgent("concierge", tidyReply())}
      ${thinking ? "" : C.note("Advice only: it changes nothing. Its facts are computed from this bank's rows (try it on your real banks); in the product, code finds them and the Concierge adds the judgement. Doing it on many questions at once waits on decision 42.")}`;
  return C.assistant({
    who: "concierge",
    close: "close-chat",
    body,
    // An ended Concierge conversation opened from My conversations is read-only (conversations.js).
    foot: tidy && MK.convEndedFoot ? MK.convEndedFoot("concierge") : undefined,
    composer: { key: "concierge", placeholder: "Ask about your bank…", working: thinking, stopAct: "tidy-stop" },
  });
}

MK.SCREENS.questions = {
  title: "Questions",
  states: [["normal", "Normal"], ["loading", "Loading"], ["empty", "Empty bank"], ["error", "Can't open"], ["noresults", "No results"], ["select", "Selecting"], ["concierge", "Concierge open"], ["tidy", "Concierge: tidy-up advice"], ["firstopen", "First open (copying)"]],
  render() {
    const st = MK.state("questions");
    const b = bank();
    const linked = !!b.link;
    const selecting = M.selecting || st === "select";
    const chatOpen = st === "concierge" || st === "tidy" || (M.chatOpen && !["loading", "error", "firstopen"].includes(st));
    let all = bankQuestions().filter((q) => !(q.story && !M.story.addedToBank));
    const filter = st === "noresults" ? "eigen" : M.qFilter;
    const cats = MK.data.categories[M.bankId].filter((c) => all.some((q) => q.cat === c));
    const cat = cats.includes(M.catFilter) ? M.catFilter : "";
    // Search matches the title, the idnumber and the tags (the placeholder says so).
    const hit = (q) => [q.title, q.idn || "", ...(q.tags || [])].some((t) => t.toLowerCase().includes(filter.toLowerCase()));
    const shown = all.filter((q) => (!filter || hit(q)) && (!cat || q.cat === cat));
    // A search says how many it found (WCAG 4.1.3: a status message).
    if (M.searchSaid !== undefined && M.searchSaid !== filter) { MK.announce(shown.length ? `${MK.plural(shown.length, "question")} found.` : `No question matches ${filter}.`, { replace: true }); }
    M.searchSaid = filter;
    // The "Selecting" state ticks the first two rows, so the bulk bar shows.
    if (st === "select" && !Object.values(M.selected).some(Boolean)) shown.filter((q) => q.moodle !== "only").slice(0, 2).forEach((q) => { M.selected[q.id] = true; });
    const listed = shown.length && !["empty", "error", "loading", "firstopen"].includes(st);
    const mixed = MK.bankMixesLangs(M.bankId);
    const toolbar = `<div class="toolbar" role="search">
      <label class="sr-only" for="q-search">Search questions</label>${C.input("q-search", { placeholder: "Search questions, idnumbers, tags…", value: filter, model: "qsearch" }).replace("<input", '<input data-change="q-search"')}
      ${C.select("f-cat", [["", "Category: All"], ...cats.map((c) => [c, c])], { label: "Category", value: cat, act: "f-cat" })}
      ${linked || drafts().length ? C.select("f-status", ["Status: All", "In your bank", "Draft open", ...(linked ? ["To send", "Changed in Moodle", "Changed in both", "Only in Moodle", "Removed"] : [])], { label: "Status" }) : ""}
      ${mixed ? C.langSelect("f-lang", { label: "Language", all: "Language: All" }) : ""}
      ${listed ? C.btn(selecting ? "Done" : "Select", { size: "sm", kind: "quiet", icon: selecting ? undefined : "check", act: "select-mode", focusKey: "select-mode" }) : ""}
      <span class="toolbar__fresh muted small" title="The list was read from your bank 2 minutes ago">2 min ago${C.iconBtn("refresh", "Read the bank again", { act: "toast", arg: "Read the bank again: nothing new." })}</span></div>`;
    let body;
    if (st === "loading") body = `<p class="row-s muted" role="status"><span class="spinner" aria-hidden="true"></span>Opening your bank…</p>${C.skeletonRows(6)}`;
    else if (st === "firstopen") body = `<div class="stack-s" role="status"><p class="row-s"><span class="spinner" aria-hidden="true"></span><b>Copying ${esc(b.name)} from GitHub</b></p><p class="muted small">The first time only. It takes a few seconds; after this the bank opens at once.</p></div>${C.skeletonRows(6)}`;
    else if (st === "error") body = `${C.errorCard(`We couldn't open ${b.name}: this service no longer has access to it on GitHub.`, "Your questions are safe on GitHub; nothing was changed.", `${C.btn("Give access again", { href: "https://github.com/settings/installations", external: true })}${C.btn("Try again", { act: "mk-state", arg: "normal" })}`, "GitHub: 404 Not Found for the installation's repository list (illustrative)")}`;
    else if (st === "empty") body = C.empty("Your bank is empty.", "Write your first question yourself, or describe it to the AI author.", `${C.btn("New question", { kind: "primary", icon: "plus", href: "#new" })}${linked ? C.btn("Bring them from a Moodle course", { href: "#moodle-bring" }) : ""}${C.btn("Bring in a Moodle XML file", { act: "toast", arg: "Choose a Moodle XML file: its questions arrive as a draft, in the full form." })}`);
    else if (!shown.length) body = C.empty(filter ? `No question matches “${filter}”.` : "No question in this category.", "", C.btn(filter ? "Clear search" : "Show all categories", { act: "clear-search" }));
    else body = questionList(shown, { linked, select: selecting, lang: mixed });
    // A bank not read yet has nothing to ask about, count or compare (the chat waits too, see chatOpen).
    const unread = ["loading", "error", "firstopen"].includes(st);
    const askBtn = chatOpen || unread ? "" : C.btn("Ask about your bank", { icon: "chat", act: "open-chat", focusKey: "chat-open" });
    const tabs = tabsFor("questions", { unread, empty: st === "empty" });
    const panelAttrs = tabs ? 'id="questions-panel" role="tabpanel" aria-labelledby="tab-questions"' : 'id="questions-panel"';
    const main = `${bankHead({ right: askBtn, state: st })}
      ${tabs}<div ${panelAttrs} class="stack">${st === "empty" || st === "error" || st === "loading" || st === "firstopen" ? "" : toolbar}${body}${bulkBar(selecting)}
      ${b.real ? C.note(`Your real bank <code>${esc(b.repo)}</code>, read from its local clone (question_banks.json) when the mockup was built: titles, idnumbers, categories (its folders), languages, and each question's version count and last date from git. Read-only here.`) : ""}${b.real ? "" : C.note("Rows group by Moodle category, read from the bank's layout, never from folder names. The Moodle column appears only on a linked bank and is as fresh as the last check (opening the page checks, at most once a minute). Rows Moodle has but the bank doesn’t sit in one group at the end (M8.1): ghost, only in Moodle; struck, removed from the bank, still in Moodle. Titles and idnumber stems are the reference files'; versions, dates and Moodle states are illustrative.")}</div>`;
    if (chatOpen) return `<div class="page"><div class="qpage"><div class="qmain">${main}</div>${concierge()}</div></div>`;
    return `<div class="page">${main}</div>`;
  },
};
MK.ACTIONS["q-search"] = (value) => { M.qFilter = value; M.st.questions = "normal"; };
MK.ACTIONS["clear-search"] = () => { M.qFilter = ""; M.form.qsearch = ""; M.catFilter = ""; M.st.questions = "normal"; };

/* ---------- Drafts: unfinished work, by anyone ---------- */
MK.SCREENS.drafts = {
  title: "Drafts",
  states: [["normal", "Normal"], ["empty", "Empty"], ["loading", "Loading"], ["error", "Can't load"]],
  render() {
    const st = MK.state("drafts");
    const list = drafts();
    const rows = list.map((q) => {
      const d = q.draft || { by: "you", since: "today", saved: "just now", from: null, note: M.story.origin && M.story.origin.kind === "new" ? "New question" : "New question, from request #14" };
      const who = q.draft ? d.by : "you";
      return `<tr><td class="wrap"><a href="#${q.story ? "review" : "q-" + q.id}"><b>${esc(q.title)}</b></a><br><span class="muted small">${esc(d.note)}</span>${M.techNames ? `<br><span class="tech">branch question/${q.id} · pull request #${q.story ? 15 : q.id === "u0908" ? 13 : 10} (draft)</span>` : ""}</td>
        <td>${d.from ? `From version ${d.from}` : C.badge("New question", "draft")}</td><td>${C.workFlag(who, d.since)}</td><td>${esc(d.saved)}</td>
        <td>${C.btn("Open", { size: "sm", href: q.story ? "#review" : `#q-${q.id}` })}</td></tr>`;
    }).join("");
    const body = st === "loading" ? `<p class="row-s muted" role="status"><span class="spinner" aria-hidden="true"></span>Reading the drafts from GitHub…</p>${C.skeletonRows(3)}`
      : st === "error" ? C.errorCard("We couldn't read the drafts from GitHub: it didn't answer.", "Nothing was changed; every draft is still there.", C.btn("Try again", { act: "mk-state", arg: "normal" }), M.techNames ? "GitHub: 502 Bad Gateway on the pull requests list (illustrative)" : "")
      : st === "empty" || !list.length
      ? C.empty("No drafts.", `A draft is a change that isn't in the bank yet. It appears here when anyone saves an edit${bank().link ? ", starts working on a request, or brings changes from Moodle" : " or starts working on a request"}.`, C.btn("New question", { icon: "plus", href: "#new" }))
      : `<div class="table-wrap"><table class="dtable"><caption class="sr-only">Drafts in this bank</caption><thead><tr><th scope="col">Draft</th><th scope="col">Starts from</th><th scope="col">Who is working on it</th><th scope="col">Last saved</th><th scope="col"><span class="sr-only">Open</span></th></tr></thead><tbody>${rows}</tbody></table></div>
        <p class="muted small">${bank().link ? "Drafts never go to Moodle: Moodle keeps the bank's current version until a draft is added to the bank." : "Drafts never leave your bank: colleagues, downloads and anything else that uses the bank get its current version until a draft is added."}</p>`;
    return `<div class="page">${bankHead()}${tabsFor("drafts")}<div id="questions-panel" role="tabpanel" aria-labelledby="tab-drafts" class="stack">${body}
      ${C.note("“Working on it” is GitHub's own assignee field, set when someone presses Start working on this (or saves a first edit). A soft flag: anyone can still open and continue a draft.")}</div></div>`;
  },
};

/* ---------- Requests: the bank's issues, in plain words ---------- */
MK.SCREENS.requests = {
  title: "Requests",
  states: [["normal", "Normal"], ["empty", "Empty"], ["loading", "Loading"], ["error", "Can't load"]],
  render() {
    const st = MK.state("requests");
    const list = openRequests();
    const row = (r) => {
      const claimed = M.claimed[`r${r.n}`];
      const who = claimed ? C.workFlag("you", "today") : r.who ? C.workFlag(r.who.by, r.who.since) : '<span class="muted small">Nobody yet</span>';
      const by = r.by === "you" ? "you" : MK.data.people[r.by].name;
      return `<tr><td class="wrap"><a href="#request-${r.n}"><b>${esc(r.title)}</b></a><br><span class="muted small">#${r.n} · opened by ${esc(by)} · ${esc(r.opened)}${r.sub ? ` · ${MK.plural(r.sub, "question")}` : ""}</span></td><td>${who}</td>
        <td>${claimed || (r.who && r.who.by === "you") ? C.btn("Open the draft", { size: "sm", href: "#plan" }) : C.btn("Start working on this", { size: "sm", act: "start-working", arg: `r${r.n}` })}</td></tr>`;
    };
    const body = st === "loading" ? `<p class="row-s muted" role="status"><span class="spinner" aria-hidden="true"></span>Reading the requests from GitHub…</p>${C.skeletonRows(3)}`
      : st === "error" ? C.errorCard("We couldn't read the requests from GitHub: it didn't answer.", "Nothing was changed; every request is still there.", C.btn("Try again", { act: "mk-state", arg: "normal" }), M.techNames ? "GitHub: 502 Bad Gateway on the issues list (illustrative)" : "")
      : st === "empty" || !list.length
      ? C.empty("No open requests.", "A request asks for a question, for example “We need 5 questions on eigenvalues”. Anyone working on this bank can pick it up.", C.btn("New request", { icon: "plus", act: "dialog", arg: "new-request" }))
      : `<div class="spread"><p class="muted small">${list.length} open · ${C.link("Show closed", "#requests", { act: "toast", arg: "Closed requests: 6 (the mockup doesn't list them)." })}</p>${C.btn("New request", { icon: "plus", act: "dialog", arg: "new-request" })}</div>
        <div class="table-wrap"><table class="dtable"><caption class="sr-only">Open requests</caption><thead><tr><th scope="col">Request</th><th scope="col">Who is working on it</th><th scope="col"><span class="sr-only">Action</span></th></tr></thead><tbody>${list.map(row).join("")}</tbody></table></div>`;
    return `<div class="page">${bankHead()}${tabsFor("requests")}<div id="questions-panel" role="tabpanel" aria-labelledby="tab-requests" class="stack">${body}
      ${C.note("A request is the bank's GitHub issue. Nothing creates one except New request (by hand or through the Concierge). Who may see and change a bank is GitHub's business: no teams feature of our own (decision 39). Forgejo assignees: believed, UNVERIFIED.")}</div></div>`;
  },
};

MK.SCREENS.request = {
  title: "A request",
  states: [["normal", "Nobody on it"], ["claimed", "You're on it"], ["loading", "Loading"], ["error", "Can't load"]],
  render() {
    const rst = MK.state("request");
    if (rst === "loading" || rst === "error") {
      return `<div class="page page--narrow">${C.back("#requests", "Requests")}<h1 class="t-h1">Request #${M.requestN || 14}</h1>
        ${rst === "loading" ? `<p class="row-s muted" role="status"><span class="spinner" aria-hidden="true"></span>Reading the request from GitHub…</p><div class="stack-s" aria-busy="true"><span class="skel" style="width:70%"></span><span class="skel" style="width:90%"></span><span class="skel" style="width:50%"></span></div>`
          : C.errorCard(`We couldn't read request #${M.requestN || 14} from GitHub: it didn't answer.`, "Nothing was changed.", `${C.btn("Try again", { act: "mk-state", arg: "normal" })}${C.btn("Back to Requests", { href: "#requests" })}`)}</div>`;
    }
    const r = MK.data.requests.find((x) => x.n === (M.requestN || 14)) || MK.data.requests[0];
    const claimed = MK.state("request") === "claimed" || M.claimed[`r${r.n}`];
    const by = r.by === "you" ? "you" : MK.data.people[r.by].name;
    const status = claimed ? `<div class="flag-strip flag-strip--quiet">${C.workFlag("you", "today")}<span class="grow"></span>${C.btn("Open the draft", { kind: "primary", href: "#plan" })}${C.btn("Stop working on it", { kind: "quiet", act: "unclaim", arg: `r${r.n}` })}</div>`
      : r.who ? `<div class="flag-strip">${C.workFlag(r.who.by, r.who.since)}<span class="grow"></span>${C.btn(`Ask ${MK.data.people[r.who.by].name}`, { href: "https://github.com", external: true })}${C.btn("Continue anyway", { act: "start-working", arg: `r${r.n}` })}</div>`
        : `<div class="flag-strip flag-strip--quiet"><span class="muted small">Nobody is working on this yet.</span><span class="grow"></span>${C.btn("Start working on this", { kind: "primary", act: "start-working", arg: `r${r.n}` })}</div>`;
    return `<div class="page page--narrow">
      ${C.back("#requests", "Requests")}
      <div class="page-head"><div class="page-head__title"><h1 class="t-h1">${esc(r.title)}</h1><p class="muted small">Request #${r.n} · opened by ${esc(by)} · ${esc(r.opened)}${M.techNames ? ` · <span class="tech">issue #${r.n}</span>` : ""}</p></div></div>
      ${status}
      <section class="card stack"><h2 class="eyebrow">What's needed</h2><p class="prose">${esc(r.body || "No description.")}</p></section>
      <p class="small">${C.link("Discuss it on GitHub", "https://github.com", { external: true })}</p>
      ${C.note("Start working on this = asking for a draft (decision 38, the button says so): it assigns you on GitHub, makes the draft (a branch with a draft pull request linked to the request) and asks how you want to write it.")}</div>`;
  },
};
MK.ACTIONS["start-working"] = (key) => { M.dialog = { id: "start-working", arg: key }; };
MK.ACTIONS.unclaim = (key) => { delete M.claimed[key]; M.st.request = "normal"; MK.toast("You're no longer marked as working on it. The draft stays."); };

MK.DIALOGS["start-working"] = (key) => {
  const isRequest = String(key).startsWith("r");
  const what = isRequest ? `request #${key.slice(1)}` : esc(MK.q(key).title);
  const road = M.form.startRoad || (M.hasAiKey ? "ai" : "write");
  const linked = MK.linked(isRequest ? M.bankId : MK.q(key).bank);
  return C.dialog(`Start working on ${isRequest ? "this request" : "this question"}?`, `
    ${MK.write.problem("make the draft", "Nothing was created, and nobody was marked as working on it.")}
    <p>This marks you as working on ${what}${M.techNames ? ' <span class="tech">(its GitHub assignee)</span>' : ""}, so colleagues can see it, and makes a draft for the work. Nothing changes in the bank${linked ? " or in Moodle" : ""} until you press Add to bank.</p>
    <fieldset class="stack-s" style="border:0;padding:0;margin:0"><legend class="label">How do you want to write it?</legend>
      <label class="check"><input type="radio" name="road" ${road === "ai" ? "checked" : ""} data-act="start-road" data-arg="ai" ${M.hasAiKey ? "" : "disabled"}><span><b>With the AI author</b><br><span class="muted small">${M.hasAiKey ? `${isRequest ? "The Planner reads the request and asks what is unclear." : "The Planner reads the question and asks what you want to change."} Nothing is charged until you send.` : "Needs an AI key. Add one in Settings."}</span></span></label>
      <label class="check"><input type="radio" name="road" ${road === "write" ? "checked" : ""} data-act="start-road" data-arg="write"><span><b>Myself, in the editor</b><br><span class="muted small">A form shaped like Moodle's, with a live preview. No AI key needed.</span></span></label></fieldset>
    ${MK.write.failSwitch()}`,
    MK.write.foot("Start working on it", { act: "confirm-start", arg: key, loadingLabel: "Starting…", saying: "Making the draft on GitHub: a few seconds." }), { blocking: M.adding });
};
MK.ACTIONS["start-road"] = (r) => { M.form.startRoad = r; };
MK.ACTIONS["confirm-start"] = (key) => MK.afterSaving(() => {
  const road = M.form.startRoad || (M.hasAiKey ? "ai" : "write");
  M.claimed[key] = true; M.dialog = null;
  if (key === "r14") {
    if (MK.placeStory) MK.placeStory();
    M.story.started = true;
    if (road === "ai") { M.st.plan = "thinking"; MK.toast("You're working on request #14. A draft was made.", { done: true }); MK.go("plan"); MK.planTimer && MK.planTimer(); }
    else { M.st.editor = "blank"; MK.toast("You're working on request #14. A draft was made.", { done: true }); MK.go("edit-blank"); }
  } else if (!String(key).startsWith("r")) {
    M.continued[key] = true; MK.toast("A draft was made, and colleagues can see you're on it.", { done: true });
    MK.go(road === "ai" ? `q-${key}` : `edit-${key}`);
  } else { MK.toast("You're marked as working on it. A draft was made.", { done: true }); }
});

MK.DIALOGS["new-request"] = () => C.dialog("New request", `
  ${MK.write.problem("create the request", "Nothing was created; what you typed is still here.")}
  <p class="muted small">A request asks for a question. Anyone working on this bank sees it and can pick it up. It becomes an issue on GitHub.</p>
  ${C.field("What's needed, in a line", C.input("req-title", { placeholder: "We need 5 questions on eigenvalues", model: "reqTitle" }), { for: "req-title" })}
  ${C.field("Details", C.textarea("req-body", { placeholder: "Which unit, what students should practise, anything to avoid…", model: "reqBody", rows: 4 }), { for: "req-body", optional: true })}
  <p class="small">${M.hasAiKey ? C.link("Write it with the Concierge instead", "#questions", { act: "mk-state-q", arg: "concierge" }) : ""}</p>
  ${MK.write.failSwitch()}`,
  MK.write.foot("Create the request", { act: "create-request", loadingLabel: "Creating…", saying: "Creating the request on GitHub: a few seconds." }), { blocking: M.adding });
MK.ACTIONS["create-request"] = () => MK.afterSaving(() => { M.dialog = null; MK.toast("Request #17 created. Nobody is working on it yet.", { done: true }); });
MK.ACTIONS["mk-state-q"] = (s) => { M.dialog = null; M.st.questions = s; };
})();
