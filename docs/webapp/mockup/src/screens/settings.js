/* settings.js: Settings (AI keys, models per agent, question defaults,
   banks, Moodle sites, display incl. technical names, language, account) and
   Usage (what the assistants used, shown only outside conversations). */
"use strict";
(() => {
const { esc, icon, C, M } = MK;

const SECTIONS = [["ai", "AI keys"], ["assistant", "Assistants"], ["defaults", "Question defaults"], ["banks", "Banks"], ["moodle", "Moodle"], ["display", "Display"], ["language", "Language"], ["account", "Account"]];
const saved = '<span class="saved-tick" role="status">✓ Saved</span>';

function aiKeys(st) {
  if (st === "empty" || !M.hasAiKey) return `${C.empty("No AI keys.", "You don't need one: writing, editing, checking with STACK, adding to the bank and syncing with Moodle all work without. A key lets the Planner and the AI author help.", C.btn("Add a key", { kind: "primary", icon: "plus", act: "add-key" }))}`;
  const rows = [
    ["Anthropic (Claude)", "“School account” · added 3 Oct", st === "testing" ? `<span class="row-s small"><span class="spinner" aria-hidden="true"></span>Testing…</span>` : `<span class="ok small">${icon("check")} Worked today</span>`],
    ["xAI (Grok)", "added 3 Oct", st === "refused" ? `<span class="bad small">${icon("alert")} Refused today</span>` : `<span class="small" style="color:var(--warning)">${icon("alert")} Refused yesterday</span>`],
  ];
  return `<div class="card divider-list" style="padding:0">${rows.map(([p, meta, status]) => `<div class="set-row"><div><b>${p}</b><br><span class="muted small">${meta}</span></div><div class="row-s">${status}${C.btn("Test", { size: "sm", act: "mk-state", arg: "testing" })}${C.btn("Replace", { size: "sm", act: "toast", arg: "Paste the new key: the old one is deleted only once the new one works." })}${C.iconBtn("trash", `Delete the ${p} key`, { act: "dialog", arg: "delete-key" })}</div></div>`).join("")}</div>
    ${st === "refused" ? C.errorCard("xAI refused your key today.", "It may be mistyped, expired or revoked. Parts of the assistant set to Grok stop until you replace it or choose another model. Nothing else is affected.", `${C.btn("Replace the key", { size: "sm" })}${C.btn("Choose another model", { size: "sm", kind: "quiet", href: "#settings-assistant" })}`) : ""}
    <div class="row">${C.btn("Add a key", { icon: "plus", act: "add-key" })}<span class="muted small">Keys are encrypted. Once saved, a key is never shown again, here or anywhere.</span></div>
    <p class="muted small">Optional: you can write questions by hand without a key.</p>`;
}
/* Presets first; the model per assistant is folded under Advanced (decision 45: expert controls one
   click away). The AI author's switch is agent_settings ENABLED: off, a build only checks your draft. */
function assistants() {
  return `<fieldset class="stack-s card" style="margin:0"><legend class="label">Preset</legend>
      ${[["Recommended", "tested by us; uses only the services you have keys for"], ["More careful", "slower, costs more; for long multi-part questions"], ["Cheaper", "faster, costs less; fine for short questions"]].map(([n, d], i) => `<label class="check"><input type="radio" name="preset" ${i === 0 ? "checked" : ""}><span><b>${n}</b> <span class="muted small">${d}</span></span></label>`).join("")}</fieldset>
    <details class="fold card" style="padding:0"><summary>Advanced: model and thinking effort for each assistant</summary><div class="fold__body">
      <div class="table-wrap"><table class="dtable"><caption class="sr-only">Models per assistant</caption><thead><tr><th scope="col">Assistant</th><th scope="col">Model</th><th scope="col">Thinking effort</th></tr></thead><tbody>
      ${MK.data.agents.map((a) => `<tr><td class="wrap"><b>${esc(a.name)}</b><br><span class="muted small">${esc(a.role)}</span></td><td>${C.select(`model-${a.key}`, MK.data.models, { value: a.model, size: "sm", label: `${a.name}: model` })}${a.key === "author" ? `<br><span class="small">${C.check("author-on", "AI author writes the drafts", { checked: true })}</span><span class="muted small" style="display:block;white-space:normal;max-width:32ch">Off: you write by hand, and a build only checks your draft with STACK.</span>` : ""}</td><td>${a.effort ? C.select(`effort-${a.key}`, ["low", "medium", "high"], { value: a.effort, size: "sm", label: `${a.name}: effort` }) : '<span class="muted small">no effort setting</span>'}</td></tr>`).join("")}
      </tbody></table></div>
      <p class="small row-s">${C.select("cache", ["1 hour", "5 minutes"], { size: "sm", label: "Anthropic prompt caching" })}<span class="muted">Prompt caching (Anthropic models only)</span></p>
      <p class="muted small">Changes apply from each assistant's next turn, also during a conversation, and are noted in that conversation. ${C.btn("Back to recommended", { kind: "quiet", size: "sm", act: "toast", arg: "Back to the recommended models." })}</p></div></details>
    ${C.note("Models shown are today's recommended set (agents/agent_settings.py: Grok 4.6 for Concierge, Planner and AI author; Claude Haiku 4.5 for the reference picker). The real list comes from the keys you hold: a preset that needs a provider you have no key for says “Needs an xAI key · Add one” (model-agnostic: presets computed from your keys, flagged in ui_synthesis 6.1).")}`;
}
function defaults() {
  return `<div class="card divider-list" style="padding:0">
    <div class="set-row"><div><b>Penalty for each wrong try</b><br><span class="muted small">On every new question. Changing it asks “Your default is 0. Change it anyway?”</span></div>${C.input("def-pen", { value: "0", mono: true, size: "sm", label: "Penalty" }).replace('class="input', 'style="width:80px" class="input')}</div>
    <div class="set-row"><div><b>When a later part correctly uses a student's wrong earlier answer</b><br><span class="muted small">Count the error once.</span></div><fieldset class="row-s" style="border:0;padding:0;margin:0"><legend class="sr-only">Follow-through</legend><label class="check"><input type="radio" name="ft" checked><span>full marks</span></label><label class="check"><input type="radio" name="ft"><span>half marks</span></label></fieldset></div>
    <div class="set-row"><div><b>New questions in</b><br><span class="muted small">Tick one or more; each question can change it.</span></div>${C.langChecks("def-lang", "New questions in")}</div></div>
    ${C.note("Michele's house rules as everyone's starting values: penalty 0, follow-through full marks. Whether other authors may change them is decision 37 (recommended yes, as editable defaults): the AI author would read the user's defaults, not Michele's file.")}`;
}
/* One row per bank you use here, the default first (Michele, 2026-10-06: Moodle is optional, plan §4).
   Each says where the bank is used, in neutral words, and offers the uses it hasn't got side by side,
   neither ranked first: a PreTeXt book (textbook.js; a draft for Michele, plan 6.1) or Moodle.
   Every Unlink… opens a confirm dialog that says what it does and doesn't touch. */
function bankRow(b) {
  const uses = [
    b.link ? `<span class="small">${icon("sync")} Moodle: ${esc(b.link.moodleBank)} · ${esc(b.link.site)} · send and bring</span>` : "",
    b.book ? `<span class="small">${icon("book")} Book: <i>${esc(b.book.title)}</i>${M.techNames ? ` <span class="tech">${esc(b.book.repo)}</span>` : ""}</span>` : "",
  ].filter(Boolean);
  const where = uses.length ? uses.join("<br>") : '<span class="muted small">Not used elsewhere yet</span>';
  const actions = [
    b.book ? C.btn("Open the book", { size: "sm", href: "#book", act: "open-book" }) : "",
    b.book ? C.btn("Unlink the book…", { size: "sm", kind: "quiet", act: "dialog-for", arg: `unlink-book|${b.id}` }) : "",
    b.link ? C.btn("Unlink Moodle…", { size: "sm", kind: "quiet", act: "dialog-for", arg: `unlink|${b.id}` }) : "",
    !b.book && MK.book ? C.btn("Link a PreTeXt book", { size: "sm", href: "#book-link", act: "link-book-for", arg: b.id }) : "",
    !b.link ? C.btn("Link to Moodle", { size: "sm", href: "#moodle-link", act: "link-moodle-for", arg: b.id }) : "",
    C.btn("Disconnect", { size: "sm", kind: "quiet", act: "toast", arg: `Disconnected ${b.name} here only. Your bank on GitHub isn't touched.` }),
  ].join("");
  return `<div class="set-row"><div><b>${esc(b.name)}</b>${b.id === "la" ? ' <span class="muted small">default</span>' : ""}${M.techNames ? `<br><span class="tech">${esc(b.repo)}</span>` : ""}<br>${where}</div><div class="row-s set-row__actions">${actions}</div></div>`;
}
function banks() {
  const all = Object.values(MK.data.banks).sort((x, y) => (y.id === "la") - (x.id === "la"));
  return `<div class="card divider-list" style="padding:0">${all.map(bankRow).join("")}</div>
    <div class="row">${C.btn("Connect another bank", { icon: "plus", act: "toast", arg: "GitHub's own page opens to choose which banks this service may use." })}</div>
    <fieldset class="card stack-s" style="margin:0"><legend class="label">When I save</legend>
      <label class="check"><input type="radio" name="when-save" checked><span>Keep it as a draft until I add it to the bank <span class="muted small">(recommended; needed when colleagues share the bank)</span></span></label>
      <label class="check"><input type="radio" name="when-save"><span>Add it straight away <span class="muted small">(only for banks only I use)</span></span></label></fieldset>`;
}
function moodle(st) {
  const site = st === "connerror" ? "" : `<div class="card divider-list" style="padding:0"><div class="set-row"><div><b>moodle.your-school.example</b><br><span class="small"><span class="ok">${icon("check")}</span> Connected · Gitsync 1.2.1 · key added 3 Oct, ends 31 Dec</span><br><span class="muted small">Used by: Linear algebra ⇄ Linear algebra 2026 course bank</span></div><div class="row-s">${C.btn("Test", { size: "sm", act: "toast", arg: "Moodle answered: key works, Gitsync 1.2.1." })}${C.btn("Replace key", { size: "sm", act: "toast", arg: "The old key is deleted only once the new one works." })}</div></div></div>`;
  const sheetOpen = st === "connect" || st === "testing" || st === "connerror";
  const sheet = sheetOpen ? `<section class="card card--accent stack" aria-labelledby="connect-h"><h3 class="t-h2" id="connect-h">Connect a Moodle site</h3>
      ${C.field("1. Your Moodle's address", C.input("m-url", { value: "https://moodle.your-school.example" }), { for: "m-url", hint: "The address you log in with; up to the first “/” after the name is enough." })}
      <div class="stack-s"><p class="label">2. Your Moodle key</p><p class="small">A Moodle key lets this service send and bring questions in the courses where you can already edit questions. Only your Moodle administrator can make one; they may call it a “web service token”.</p>
        <details class="fold fold--boxed"><summary>What to ask your administrator</summary><div class="fold__body"><div class="admin-msg" tabindex="0" aria-label="Message for your administrator">${esc(MK.ADMIN_MESSAGE())}</div><div>${C.btn("Copy the message", { size: "sm", icon: "copy", act: "copy-admin" })}</div></div></details>
        ${C.field("Key", C.input("m-key", { type: "password", placeholder: "paste the key here", invalid: st === "connerror", describedby: st === "connerror" ? "m-key-err" : "" }), { for: "m-key" })}
        ${C.field("It ends on", C.input("m-end", { value: "31 Dec 2026" }), { for: "m-end", optional: true, hint: "Your administrator will tell you. We'll remind you a week before." })}</div>
      <p class="muted small">Keys are encrypted. Once saved, a key is never shown again. You can delete it here at any time, and your administrator can cancel it in Moodle.</p>
      ${st === "testing" ? `<div role="status"><ul class="fact-list"><li><span class="ok">${icon("check")}</span>Reaching moodle.your-school.example…</li><li><span class="ok">${icon("check")}</span>Checking your key…</li><li><span class="spinner" aria-hidden="true"></span>Checking Gitsync's version…</li></ul></div>` : ""}
      ${st === "connerror" ? C.errorCard("Your Moodle doesn't have Gitsync, or this key isn't for it.", "Your administrator needs step 1 of the message. Until then you can download questions for Moodle. Your key wasn't saved.", `${C.btn("Copy the message again", { size: "sm", act: "copy-admin" })}${C.btn("Download instead", { size: "sm", kind: "quiet", act: "dialog", arg: "download" })}`, "Moodle: invalid_parameter_exception / no gitsync service (codes UNVERIFIED)", { id: "m-key-err" }) : ""}
      <details class="thinking"><summary>My Moodle doesn't have Gitsync, or I can't get a key</summary><div class="thinking__text">Download files for Moodle instead: every question offers Download for Moodle, with your import page one click away.</div></details>
      <div class="spread">${C.btn("Cancel", { act: "mk-state", arg: "normal" })}${C.btn(st === "testing" ? "Testing…" : "Test and save", { kind: "primary", loading: st === "testing", act: "moodle-test", disabled: st === "testing" })}</div></section>` : `<div>${C.btn("Connect a Moodle site", { icon: "plus", act: "mk-state", arg: "connect" })}</div>`;
  return `<p class="muted prose">Only for banks you use in Moodle. Connect your school's Moodle once. Then you can send questions to a course and bring changes back, without downloading files. Your Moodle needs a free plugin called Gitsync, set up by your Moodle administrator.</p>
    ${site}${sheet}
    <h3 class="t-h3">Moodle import pages <span class="muted small">(for downloading instead)</span></h3>
    <div class="card set-row"><span class="small"><b>Linear algebra 2026</b> · https://moodle.your-school.example/question/bank/importquestions/…</span>${C.btn("Edit", { size: "sm", kind: "quiet" })}</div>
    ${C.note("The key is the teacher's own (decided): gitsync's docs call it “like a manager password”, so the message asks for the author's own account, our address only, an end date, and no other functions. That a key on the author's own account reaches exactly their courses is UNVERIFIED (spike S1). Version numbers are generated from what we support, never hard-coded.")}`;
}
/* Display: this person's own preferences. Not "Workspace": that word is kept for the team or
   institution that owns banks and settings (plan §5.1), which the screens never name. */
function display() {
  return `<div class="card divider-list" style="padding:0">
    <div class="set-row"><div><b>Show technical names</b><br><span class="muted small">Branch, commit, pull request and file paths in small grey type, beside the plain words.</span></div>${C.switch(M.techNames ? "On" : "Off", M.techNames, { act: "toggle-tech", label: "Show technical names", focusKey: "set-tech" })}</div>
    <div class="set-row"><div><b>Thinking</b><br><span class="muted small">How the assistants' thinking shows.</span></div>${C.select("ws-think", ["Open while it streams, then folded", "Always folded"], { size: "sm", label: "Thinking" })}</div>
    <div class="set-row"><div><b>Theme</b></div>${C.seg("Theme", [["system", "System"], ["light", "Light"], ["dark", "Dark"]], M.theme, "mk-theme")}</div></div>
    ${C.note("One view (decision 45, 2026-10-06): no view switch. Technical names are off until you turn them on here; the choice is remembered.")}`;
}
function language() {
  return `<div class="card divider-list" style="padding:0"><div class="set-row"><b>This app in</b>${C.langSelect("app-lang", { size: "sm", label: "App language", value: "en" })}</div><div class="set-row"><div><b>Preview multilingual questions in</b><br><span class="muted small">Separate from the app's language.</span></div>${C.langSelect("prev-lang", { size: "sm", label: "Preview language", value: "en" })}</div></div>`;
}
function account() {
  return `<div class="card divider-list" style="padding:0"><div class="set-row"><div><b>${esc(MK.data.user.name)}</b><br><span class="muted small">Signed in with GitHub as @${esc(MK.data.user.handle)}</span></div>${C.btn("Sign out", { size: "sm", act: "sign-out" })}</div>
    <div class="set-row"><div><b>Delete my account and data</b><br><span class="muted small">Deletes your keys, conversations, materials and settings here. Your banks on GitHub aren't touched.</span></div>${C.btn("Delete…", { size: "sm", kind: "quiet", act: "toast", arg: "A confirm step asks you to type your GitHub name first." })}</div></div>`;
}

MK.SCREENS.settings = {
  title: "Settings",
  states: [["normal", "Normal"], ["empty", "No keys"], ["testing", "Testing a key"], ["refused", "Key refused"], ["connect", "Connect Moodle"], ["connerror", "Moodle: no Gitsync"]],
  render() {
    const sec = M.settingsSection;
    const st = MK.state("settings");
    const content = { ai: aiKeys(st), assistant: assistants(), defaults: defaults(), banks: banks(), moodle: moodle(st), display: display(), language: language(), account: account() }[sec] || aiKeys(st);
    const title = (SECTIONS.find(([id]) => id === sec) || SECTIONS[0])[1];
    return `<div class="page">${C.back("#questions", "Questions")}<div class="settings"><nav class="settings-nav" aria-label="Settings sections">${SECTIONS.map(([id, label]) => `<a href="#settings-${id}" ${id === sec ? 'aria-current="page"' : ""}>${label}</a>`).join("")}<a href="#usage">Usage</a></nav>
      <section class="set-section" aria-labelledby="set-h"><h1 class="t-h1" id="set-h">${title}</h1>${content}<p class="muted small">Every setting saves when you change it.</p></section></div></div>`;
  },
};
/* The sections the desktop app's Settings shows unchanged (desktop.js). */
MK.settingsParts = { assistants, defaults, display, language };
MK.ACTIONS["add-key"] = () => { M.dialog = { id: "add-key" }; };
MK.DIALOGS["add-key"] = () => C.dialog("Add an AI key", `<div class="grid-form">${C.field("Provider", C.select("k-prov", ["Anthropic (Claude)", "xAI (Grok)", "DeepSeek", "OpenRouter", "Other (OpenAI-compatible address)"]), { for: "k-prov" })}${C.field("Label", C.input("k-label", { placeholder: "School account" }), { for: "k-label", optional: true })}</div>${C.field("Key", C.input("k-key", { type: "password", placeholder: "paste your key here" }), { for: "k-key", hint: "We test it with one tiny request (your provider may count it), then encrypt it. It's never shown again." })}`,
  `${C.btn("Cancel", { act: "close-dialog" })}${C.btn("Test and save", { kind: "primary", act: "key-saved" })}`);
MK.ACTIONS["key-saved"] = () => { M.dialog = null; M.hasAiKey = true; M.st.settings = "normal"; MK.toast("Works. Saved and encrypted.", { done: true }); };
MK.DIALOGS["delete-key"] = () => C.dialog("Delete your xAI key?", "<p>Assistants set to Grok stop working until you add a key or choose another model. Nothing else changes.</p>", `${C.btn("Cancel", { act: "close-dialog" })}${C.btn("Delete key", { kind: "danger", act: "done", arg: "Deleted the xAI key." })}`, { alert: true });
/* A dialog about one thing, a bank or a file: "id|thingId". */
MK.ACTIONS["dialog-for"] = (spec) => { const [id, bankId] = spec.split("|"); M.dialog = { id, arg: bankId }; M.openMenu = null; };
MK.ACTIONS["link-moodle-for"] = (bankId) => { M.bankId = bankId; M.st["moodle-link"] = "paste"; };
MK.DIALOGS.unlink = (bankId) => {
  const b = MK.data.banks[bankId] || MK.data.banks.la;
  return C.dialog(`Unlink ${b.name} from ${(b.link || {}).moodleBank || "Moodle"}?`, "<p>Nothing is deleted, in your bank or in Moodle. The link's record is removed from your bank, so sending again later would create copies.</p>", `${C.btn("Cancel", { act: "close-dialog" })}${C.btn("Unlink", { kind: "danger", act: "done", arg: "Unlinked. Your questions and Moodle's are untouched." })}`, { alert: true });
};
MK.DIALOGS["unlink-book"] = (bankId) => {
  const b = MK.data.banks[bankId] || MK.bookBank();
  const title = b && b.book ? b.book.title : "the book";
  return C.dialog(`Unlink ${b ? b.name : "this bank"} from ${title}?`, "<p>This bank stops showing the book here. The book and the questions already in it aren't touched: they live in the book's own repository. You can link it again any time.</p>", `${C.btn("Cancel", { act: "close-dialog" })}${C.btn("Unlink", { kind: "danger", act: "done", arg: "Unlinked. The book wasn't touched." })}`, { alert: true });
};
MK.ACTIONS["moodle-test"] = () => { M.st.settings = "testing"; setTimeout(() => { M.st.settings = "normal"; MK.toast("Connected. Gitsync 1.2.1. Saved and encrypted.", { done: true }); MK.render(); }, 1800); };

/* ---------- Usage ---------- */
MK.SCREENS.usage = {
  title: "Usage",
  states: [["normal", "Normal"], ["empty", "Nothing used"], ["loading", "Loading"], ["error", "Can't load"]],
  render() {
    const st = MK.state("usage");
    const u = MK.data.usage;
    let body;
    if (st === "empty") body = C.empty("Nothing used yet this month.", "Browsing, trying, editing by hand, checking with STACK and syncing with Moodle are never charged. Only messages to the assistants use your AI key.");
    else if (st === "loading") body = `<div class="tiles" aria-busy="true">${[1, 2, 3].map(() => `<div class="tile"><span class="skel" style="width:50%"></span><span class="skel" style="width:30%;height:28px"></span></div>`).join("")}</div>`;
    else if (st === "error") body = C.errorCard("We couldn't load your usage.", "Nothing is lost; the numbers are kept on our side.", C.btn("Try again", { act: "mk-state", arg: "normal" }));
    else {
      const max = Math.max(...u.days);
      const W = 560, H = 150, bw = 52, gap = (W - 40 - bw * u.days.length) / (u.days.length - 1);
      const bars = u.days.map((v, i) => { const h = max ? (v / max) * (H - 40) : 0; const x = 30 + i * (bw + gap); return `<rect class="bar ${i === u.days.length - 1 ? "bar-today" : ""}" x="${x}" y="${H - 22 - h}" width="${bw}" height="${Math.max(h, v ? 2 : 0)}" rx="3"/><text x="${x + bw / 2}" y="${H - 6}" text-anchor="middle">${u.dayLabels[i]}</text>${v ? `<text x="${x + bw / 2}" y="${H - 26 - h}" text-anchor="middle">$${v.toFixed(2)}</text>` : ""}`; }).join("");
      body = `<div class="tiles"><div class="tile"><span class="muted small">Questions worked on</span><span class="tile__value">${u.questions}</span></div>
        <div class="tile"><span class="muted small">AI cost, estimated</span><span class="tile__value">${MK.fmtMoney(u.cost)}</span><span class="muted small">on your own keys</span></div>
        <div class="tile"><span class="muted small">Monthly limit</span><span class="tile__value">$${u.limit}</span><span class="muted small">pause the assistants at the limit ${C.btn("Change", { kind: "quiet", size: "sm", act: "toast", arg: "Enter an amount in dollars, like 20." })}</span></div></div>
        <section class="card stack"><h2 class="t-h3">By day</h2><svg class="bars" viewBox="0 0 ${W} ${H}" role="img" aria-label="Estimated AI cost per day, last 7 days: ${u.days.map((v, i) => `${u.dayLabels[i]} $${v.toFixed(2)}`).join(", ")}"><line class="grid" x1="20" x2="${W - 10}" y1="${H - 22}" y2="${H - 22}"/>${bars}</svg></section>
        <div class="sync-cards"><section class="card"><h2 class="t-h3">By question</h2><table class="dtable"><caption class="sr-only">Cost by question</caption><tbody>${u.byQuestion.map(([q, v]) => `<tr><td class="wrap">${esc(q)}</td><td class="num">${MK.fmtMoney(v)}</td></tr>`).join("")}</tbody></table></section>
          <section class="card"><h2 class="t-h3">By assistant</h2><table class="dtable"><caption class="sr-only">Cost by assistant</caption><tbody>${u.byAgent.map(([a, v]) => `<tr><td>${esc(a)}</td><td class="num">${MK.fmtMoney(v)}</td></tr>`).join("")}</tbody></table></section></div>
        <p class="muted small">These are our estimates from the providers' price lists. Your provider's bill is the real figure.</p>`;
    }
    return `<div class="page page--narrow">${C.back("#questions", "Questions")}<div class="page-head"><div class="page-head__title"><h1 class="t-h1">Usage · ${esc(u.month)}</h1></div><div class="btn-group">${C.select("u-month", ["This month", "Last month"], { size: "sm", label: "Month" })}${C.btn("Download CSV", { size: "sm", icon: "download", act: "toast", arg: "The CSV has one row per AI request." })}</div></div>${body}
      ${C.note("Usage appears only here, never during a conversation (standing rule): an ended conversation offers a quiet “See what this used” link with no number. All amounts are illustrative. Payments (a fee plus prepaid credit, decision 25) are not in this batch.")}</div>`;
  },
};
})();
