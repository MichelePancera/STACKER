/* moodle.js: Moodle sync through qbank_gitsync (plan 4.1, ui_sync_addendum).
   Three nouns: your Moodle (site + your own Moodle key), a link (bank <->
   one Moodle question bank, shared by colleagues), and Send / Bring / Remove.
   Only a person starts a sync, by pressing a button; every sync previews
   exactly what changes; syncing uses no AI and is never charged.
   Names, counts and dates here are ILLUSTRATIVE. */
"use strict";
(() => {
const { esc, icon, C, M } = MK;
/* The bank you're in, and its Moodle link (null on a bank that isn't linked: Moodle is optional, plan §4). */
const B = () => MK.data.banks[M.bankId];
const L = () => B().link;
/* The Moodle site you connected in Settings (illustrative), for linking a bank that has no link yet. */
const SITE = "moodle.your-school.example";
/* The story's new question counts here only once it is in this bank. */
const storyHere = () => M.story.addedToBank && (MK.q("quad") || {}).bank === M.bankId;
const SYNC_SCREENS = ["moodle", "moodle-send", "moodle-bring", "moodle-changes", "moodle-removals"];

/* Every sync page on a bank with no Moodle link: one empty state, nothing sent, one way forward. */
const notLinked = () => `<div class="page page--narrow">${C.back("#questions", "Questions")}
  ${C.empty(`${B().name} isn't linked to Moodle.`, "Nothing was sent or brought. Sending and bringing need this bank linked to a Moodle question bank on a site with the Gitsync plugin. Without that, you can still download questions for Moodle's import page.", `${C.btn("Link to Moodle", { kind: "primary", icon: "link", href: "#moodle-link" })}${C.btn("Download for Moodle", { kind: "quiet", icon: "download", act: "dialog-download-bank" })}`)}
  ${C.note("Moodle is one destination, not the foundation (plan §4, 2026-10-06): a bank with no link shows this on every Moodle page, and its other screens never mention Moodle except to offer a download.")}</div>`;
MK.ACTIONS["dialog-download-bank"] = () => { M.dialog = { id: "download", arg: "bank" }; };
/* Mockup navigation: picking a sync page's state in the guide or the State switch shows it on the linked
   bank (the "Bank not linked" state shows it on one that isn't). The product never switches banks for you. */
const prevOnState = MK.onState;
MK.onState = (screen, st) => {
  if (prevOnState) prevOnState(screen, st);
  if (!SYNC_SCREENS.includes(screen)) return;
  const want = st === "notlinked" ? Object.values(MK.data.banks).find((b) => !b.link && !b.real) : Object.values(MK.data.banks).find((b) => b.link);
  if (want && !!want.link !== MK.linked()) { M.bankId = want.id; M.bankBeforeBook = null; }
};

const syncHead = (title, back = "#moodle") => `${C.back(back, back === "#moodle" ? "The bank and Moodle" : "Questions")}
  <div class="page-head"><div class="page-head__title"><h1 class="t-h1">${esc(title)}</h1><p class="row-s small muted">${icon("sync")}<span>${esc(B().name)} ⇄ <b>${esc(L().moodleBank)}</b> · ${esc(L().site)} · Gitsync ${esc(L().gitsync)} · Moodle checked just now</span>${C.iconBtn("refresh", "Check Moodle again", { act: "toast", arg: "Checked Moodle just now. Nothing new." })}</p></div></div>`;
const group = (title, hint, items, open = true) => `<details class="sync-group" ${open ? "open" : ""}><summary>${esc(title)} <span class="muted small" style="font-weight:400">${hint}</span></summary><ul>${items.join("")}</ul></details>`;
const item = (title, cat, right, action = "") => `<li><span><b>${esc(title)}</b> <span class="muted">· ${esc(cat)}</span></span><span class="muted">${right}</span><span>${action}</span></li>`;
MK.syncChipFor = () => M.moodle.syncing ? C.syncChip({ label: `Sending to Moodle · ${M.moodle.progress} of 3`, stop: true }) : M.moodle.justSent ? C.syncChip({ label: "Sent to Moodle" }) : "";

/* ---------- M3: the bank and Moodle ---------- */
MK.SCREENS.moodle = {
  title: "The bank and Moodle",
  states: [["normal", "Normal"], ["instep", "In step"], ["notconnected", "Your key missing"], ["loading", "Asking Moodle"], ["error", "Key expired"], ["notlinked", "Bank not linked"]],
  render() {
    if (!L()) return notLinked();
    const st = MK.state("moodle");
    const blocked = !M.moodle.broughtAdded;
    let cards;
    if (st === "loading") cards = `<p class="row-s muted" role="status"><span class="spinner" aria-hidden="true"></span>Asking Moodle what it has… (counts from your bank show first: they need no Moodle)</p><div class="sync-cards"><div class="card stack-s"><span class="skel" style="width:60%"></span><span class="skel" style="width:40%"></span></div><div class="card stack-s"><span class="skel" style="width:50%"></span><span class="skel" style="width:70%"></span></div></div>`;
    else if (st === "error") cards = C.errorCard(`Your Moodle key for ${L().site} ended on 30 Sep, so we can't reach your course.`, "Nothing was sent or changed.", `${C.btn("Replace the key", { href: "#settings-moodle" })}${C.btn("Copy a message for your administrator", { act: "copy-admin" })}${C.btn("Download a file instead", { kind: "quiet", act: "dialog-download-bank" })}`, "Moodle: invalidtoken (code UNVERIFIED for an expired key)");
    else if (st === "notconnected") cards = `<div class="card card--accent stack"><p>This bank is linked to <b>${esc(L().moodleBank)}</b> on ${esc(L().site)}. To send or bring from here, connect that site with your own Moodle key.</p><p class="muted small">Colleagues each use their own key; a page never uses someone else's.</p><div>${C.btn(`Connect ${L().site}`, { kind: "primary", href: "#settings-moodle" })}</div></div>`;
    else if (st === "instep") cards = `<div class="receipt"><p class="row-s"><span class="ok">${icon("check")}</span><b>In step with Moodle.</b> Checked 1 min ago.</p><p class="small">Nothing to send, nothing to bring.</p></div>`;
    else cards = `<div class="sync-cards">
      <section class="card stack" aria-labelledby="send-h"><h2 class="eyebrow" id="send-h">Send to Moodle</h2>
        <ul class="fact-list"><li>${icon("send")}${storyHere() ? "2 questions changed in your bank" : "1 question changed in your bank"}</li>${storyHere() ? `<li>${icon("plus")}1 new question isn't in Moodle yet</li>` : ""}
          ${blocked ? `<li class="small" style="color:var(--warning)">${icon("alert")}<span>Moodle has newer edits to 2 questions: bring those first.</span></li>` : ""}</ul>
        <div>${C.btn("Preview the send", { kind: blocked ? "secondary" : "primary", href: "#moodle-send" })}</div></section>
      <section class="card stack" aria-labelledby="bring-h"><h2 class="eyebrow" id="bring-h">Bring from Moodle</h2>
        ${M.moodle.broughtAdded ? `<p class="small">Nothing new in Moodle since your last bring.</p>` : `<ul class="fact-list"><li>${icon("bring")}1 question was changed in Moodle</li><li>${icon("alert")}1 question was changed in both</li><li>${icon("plus")}1 question is only in Moodle</li></ul><p class="muted small">They arrive as a draft you look at first.</p>`}
        <div>${M.moodle.broughtAdded ? "" : C.btn("Preview what comes in", { kind: blocked ? "primary" : "secondary", href: "#moodle-bring" })}</div></section></div>`;
    return `<div class="page page--narrow">${syncHead("The bank and Moodle", "#questions")}${cards}
      ${st === "normal" ? `<div class="card spread"><span>Removed from your bank, still in Moodle: <b>1</b></span>${C.btn("Review removals", { href: "#moodle-removals" })}</div>
      <p class="muted small">Drafts are never sent: 2 questions have drafts; Moodle gets their bank version.</p>` : ""}
      <details class="fold fold--boxed fold--surface"><summary>History</summary><div class="fold__body small">
        <p>Sent 4 · 3 Oct 10:42 · you</p><p>Brought 2 · 1 Oct 16:05 · Anna</p><p>Changed outside this service · 30 Sep (someone ran Gitsync on their computer)</p><p>Sent 13 · 28 Sep · you</p></div></details>
      <details class="fold fold--boxed fold--surface"><summary>Download a file instead (one-off import in Moodle)</summary><div class="fold__body small"><p>A hand-imported file becomes a <b>separate</b> question in Moodle, next to the synced one.</p><div>${C.btn("Download for Moodle", { size: "sm", icon: "download", act: "dialog-download-bank" })}</div></div></details>
      ${C.note("Moodle is a view of a bank, not a third place in the top bar. Only a person starts a sync (decision 19): no agent has Moodle tools. The page reads Moodle's state when opened, with your own key, at most once a minute per link (decision 36 b). All counts are illustrative.")}</div>`;
  },
};
MK.ACTIONS["copy-admin"] = () => { const text = ADMIN_MESSAGE(); try { navigator.clipboard.writeText(text).then(() => { MK.toast("Copied. Send it from your own e-mail.", { done: true }); MK.render(); }, () => { MK.toast("Couldn't copy: select the message above and copy it by hand. Nothing was sent.", { tone: "error" }); MK.render(); }); } catch (e) { MK.toast("Couldn't copy: select the message above and copy it by hand. Nothing was sent.", { tone: "error" }); } };

/* ---------- M4: Send ---------- */
let sendTimer;
MK.SCREENS["moodle-send"] = {
  title: "Send to Moodle",
  states: [["blocked", "Bring first"], ["ready", "Ready"], ["progress", "Sending"], ["result", "Sent"], ["partial", "Some didn't go"], ["stopped", "Stopped"]],
  render() {
    if (!L()) return notLinked();
    let st = MK.state("moodle-send");
    if (st === "normal") st = M.moodle.broughtAdded ? "ready" : "blocked";
    const head = syncHead("Send to Moodle");
    const fromTo = `<div class="card spread small"><span><span class="muted">From</span><br><b>${esc(B().name)}</b>, the bank's current versions</span>${icon("send")}<span><span class="muted">To</span><br><b>${esc(L().moodleBank)}</b><br>${esc(L().site)}</span></div>`;
    if (st === "progress") {
      return `<div class="page page--narrow">${head}<section class="card stack" aria-labelledby="sending-h"><div class="spread"><h2 class="t-h2" id="sending-h">Sending to ${esc(L().moodleBank)}</h2><span class="row-s"><span class="run-pill__time">0:18</span>${C.btn("Stop after this question", { kind: "stop", size: "sm", icon: "stop", act: "sync-stop" })}</span></div>
        <div class="progress" role="progressbar" aria-valuemin="0" aria-valuemax="3" aria-valuenow="2" aria-label="Questions sent"><span style="width:66%"></span></div><p class="small">2 of 3</p>
        <ol class="steps"><li class="step step--done"><span class="step__icon" aria-hidden="true">✓</span><span>Checked Moodle's versions</span><span></span></li><li class="step step--done"><span class="step__icon" aria-hidden="true">✓</span><span>Determine a cartesian equation of the plane</span><span class="step__aside">Moodle version 7</span></li><li class="step step--done"><span class="step__icon" aria-hidden="true">✓</span><span>Calculate the rank of a matrix given a parameter</span><span class="step__aside">Moodle version 5</span></li><li class="step step--current"><span class="step__icon" aria-hidden="true"></span><span>Factorise a monic quadratic (randomised)…</span><span></span></li></ol>
        <p class="muted small">You can leave this page; we'll keep going and tell you when it's done.</p></section></div>`;
    }
    if (st === "result" || st === "partial" || st === "stopped") {
      const title = st === "result" ? `Sent to ${L().moodleBank} · 4 Oct 10:42` : st === "partial" ? "2 of 3 sent" : "Stopped by you after 2 of 3";
      return `<div class="page page--narrow">${head}<section class="${st === "result" ? "receipt" : "err-card"}" ${st === "result" ? 'role="status"' : 'role="alert"'}><p class="row-s"><span class="${st === "result" ? "ok" : "bad"}">${icon(st === "result" ? "check" : "alert")}</span><b>${esc(title)}</b></p>
        <ul class="fact-list"><li>Determine a cartesian equation of the plane · bank v3 · Moodle version 7 ${C.link("Open in Moodle", "https://moodle.your-school.example", { external: true })}</li>
          <li>Calculate the rank of a matrix given a parameter · bank v4 · Moodle version 5 ${C.link("Open in Moodle", "https://moodle.your-school.example", { external: true })}</li>
          ${st === "result" ? `<li>Factorise a monic quadratic (randomised) · bank v1 · new in Moodle ${C.link("Open in Moodle", "https://moodle.your-school.example", { external: true })}</li>` : st === "partial" ? `<li><span class="bad">Factorise a monic quadratic (randomised)</span>: Moodle refused it: “<i>…Moodle's own words…</i>” ${C.btn("Fix it", { size: "sm", href: "#edit-quad" })}</li>` : `<li class="muted">Factorise a monic quadratic (randomised): not sent</li>`}
          <li class="muted">Bilinearity Orthonormal basis and 1 other: sent back once, unchanged (they came from Moodle last time)</li></ul>
        ${st !== "result" ? `<p class="small">The ${st === "stopped" ? "2 are" : "2 that went are"} in Moodle. A new send carries on without duplicates.</p><div>${C.btn("Send the rest", { kind: "primary", act: "mk-state", arg: "progress" })}</div>` : `<p class="small">1 question removed from your bank is still in Moodle. ${C.link("Review removals", "#moodle-removals")}</p><div>${C.btn("Back to the bank", { href: "#questions" })}</div>`}</section>
        ${C.note("Quizzes that use “the latest version” of a question would get the new one; whether that is Moodle's default, and whether started attempts keep theirs, is UNVERIFIED, so the real screen ships that sentence only once checked.")}</div>`;
    }
    const blockedBanner = st === "blocked" ? `<div class="err-card" role="alert"><p class="err-card__title">${icon("alert")}<span>Moodle has newer edits to 2 questions: Bilinearity Orthonormal basis, and Calculate the rank of a matrix given a parameter.</span></p>
      <p class="small">Gitsync won't send anything until those edits are in your bank, so nobody's work is overwritten.</p><div>${C.btn("Bring from Moodle first", { kind: "primary", icon: "bring", href: "#moodle-bring" })}</div></div>` : "";
    const groups = [
      group("Updated in Moodle (2)", "each becomes a new version of the same Moodle question", [item("Determine a cartesian equation of the plane", "U07 – Lines and planes", "bank v3 → Moodle", C.btn("What changed", { size: "sm", kind: "quiet", href: "#versions-u0702" })), item("Calculate the rank of a matrix given a parameter", "U05 – Rank", "bank v4 → Moodle", C.btn("What changed", { size: "sm", kind: "quiet", href: "#versions-u0508" }))]),
      storyHere() ? group("New in Moodle (1)", "", [item("Factorise a monic quadratic (randomised)", MK.q("quad").cat, "a new Moodle question in this category")]) : "",
      group("Sent back unchanged (2)", "came from Moodle last time; Gitsync sends them once more as a new version", [item("Bilinearity Orthonormal basis", "U09 – Inner products", ""), item("Find subspaces (prt example)", "U04 – Vector spaces", "")], false),
      group("Not sent (2)", "drafts never go to Moodle; Moodle keeps the bank's current version", [item("Determine a cartesian equation of a line", "U07", "your draft"), item("Bilinearity Orthonormal basis", "U09", "Anna's draft")], false),
      group("Removed from your bank (1)", "still in Moodle; you decide about it after sending", [item("Intersection and Sum of Subspaces", "U04 – Vector spaces", "")], false),
      group("Not changed (9)", "", [item("…", "", "")], false),
    ].join("");
    const n = storyHere() ? 3 : 2;
    return `<div class="page page--narrow">${head}${fromTo}${blockedBanner}<div>${groups}</div>
      <div class="card stack-s"><p class="label">Checks</p><ul class="fact-list"><li><span class="ok">${icon("check")}</span>Every question shows how STACK read each answer</li><li><span class="ok">${icon("check")}</span>Every question builds in STACK</li></ul></div>
      <p class="muted small">Sending uses no AI and is never charged.</p>
      <div class="spread">${C.btn("Cancel", { href: "#moodle" })}${C.btn(`Send ${n} questions to ${L().moodleBank}`, { kind: "primary", icon: "send", cls: "btn--wrap", act: "sync-send", disabled: st === "blocked", reason: st === "blocked" ? "Bring Moodle's edits first" : `${n} questions, plus 2 sent back unchanged` })}</div>
      ${C.note("The preview is ours, because gitsync has no dry run: built from the link record, each file's last change and one Moodle call. The button names the count and the target, so the preview is the confirm step. gitsync refuses the whole send if any question changed in Moodle (classes/import_repo.php:1169-1185), hence “Bring from Moodle first”, not a per-question choice it can't honour.")}</div>`;
  },
};
MK.ACTIONS["sync-send"] = () => {
  M.st["moodle-send"] = "progress"; M.moodle.syncing = true; M.moodle.progress = 2;
  clearTimeout(sendTimer);
  sendTimer = setTimeout(() => { M.moodle.syncing = false; M.moodle.justSent = true; M.story.sentToMoodle = M.story.addedToBank; M.st["moodle-send"] = "result"; MK.announce("Sent to Moodle"); MK.render(); setTimeout(() => { M.moodle.justSent = false; MK.render(); }, 6000); }, 2600);
};
MK.ACTIONS["sync-stop"] = () => { clearTimeout(sendTimer); M.moodle.syncing = false; M.st["moodle-send"] = "stopped"; MK.announce("Stopped after this question"); };

/* ---------- M5: Bring ---------- */
MK.SCREENS["moodle-bring"] = {
  title: "Bring from Moodle",
  states: [["preview", "Preview"], ["progress", "Bringing"], ["stopped", "Stopped"], ["error", "Moodle stopped answering"]],
  render() {
    if (!L()) return notLinked();
    let st = MK.state("moodle-bring"); if (st === "normal") st = "preview";
    const head = syncHead("Bring from Moodle");
    if (st === "progress") return `<div class="page page--narrow">${head}<section class="card stack"><div class="spread"><h2 class="t-h2">Bringing from ${esc(L().moodleBank)}</h2>${C.btn("Stop", { kind: "stop", size: "sm", icon: "stop", act: "mk-state", arg: "stopped" })}</div>
      <div class="progress" role="progressbar" aria-valuemin="0" aria-valuemax="16" aria-valuenow="9" aria-label="Questions read from Moodle"><span style="width:56%"></span></div><p class="small">Reading 9 of 16 from Moodle… only 3 changed.</p><p class="muted small">Gitsync reads every linked question, so this takes as long as the whole bank.</p></section></div>`;
    if (st === "error") return `<div class="page page--narrow">${head}${C.errorCard(`${esc(L().moodleBank)} stopped answering after 9 of 16 questions.`, "Nothing was added; your bank didn't change, and nothing changed in Moodle.", `${C.btn("Try again", { kind: "primary", act: "mk-state", arg: "preview" })}${C.btn("Back to the bank and Moodle", { href: "#moodle" })}`, M.techNames ? "Gitsync: timeout reading question 10 (illustrative)" : "")}</div>`;
    if (st === "stopped") return `<div class="page page--narrow">${head}<div class="card stack-s" role="status"><p><b>Stopped. Nothing was added; your bank didn't change.</b></p><div>${C.btn("Bring from Moodle again", { act: "mk-state", arg: "preview" })}</div></div></div>`;
    return `<div class="page page--narrow">${head}
      <div class="card spread small"><span><span class="muted">From</span><br><b>${esc(L().moodleBank)}</b></span>${icon("bring")}<span><span class="muted">To</span><br>a draft in <b>${esc(B().name)}</b></span></div>
      <div>${group("Changed in Moodle (1)", "", [item("Bilinearity Orthonormal basis", "U09 – Inner products", "Moodle version 6 → 8")])}
        ${group("Changed in both (1)", "you'll choose which to keep", [item("Calculate the rank of a matrix given a parameter", "U05 – Rank", "your bank changed 2 Oct; Moodle's 1 Oct")])}
        ${group("Only in Moodle (1)", "will be added to your bank", [item("Find subspaces (prt example)", "U04 – Vector spaces", "STACK")])}
        ${group("Not changed (12)", "", [item("…", "", "")], false)}</div>
      <p class="small">Nothing changes in your bank until you look at the draft and press Add to bank. Nothing changes in Moodle.</p>
      <div class="spread">${C.btn("Cancel", { href: "#moodle" })}${C.btn("Bring 3 questions into a draft", { kind: "primary", icon: "bring", act: "do-bring" })}</div>
      ${C.note("Bring always lands as a draft you review (decision 14), except the first import into an empty bank. Pressing Bring is the request for that draft, so the no-unasked-PR rule holds.")}</div>`;
  },
};
MK.ACTIONS["do-bring"] = () => { M.st["moodle-bring"] = "progress"; setTimeout(() => { M.st["moodle-changes"] = "choose"; M.moodle.brought = true; MK.toast("Moodle's changes are in a draft.", { action: "Look at them", act: "go", arg: "moodle-changes" }); MK.go("moodle-changes"); }, 1800); };

MK.SCREENS["moodle-changes"] = {
  title: "Changes from Moodle",
  states: [["choose", "1 choice needed"], ["ready", "Ready"], ["error", "Couldn't add"], ["added", "Added"]],
  render() {
    if (!L()) return notLinked();
    let st = MK.state("moodle-changes"); if (st === "normal") st = "choose";
    const failed = st === "error";
    if (failed) st = "ready";
    const choice = st === "choose" ? (M.moodle.choice.u0508 || null) : st === "ready" || st === "added" ? (M.moodle.choice.u0508 || "moodle") : null;
    const ready = !!choice;
    const added = st === "added";
    const radios = [["moodle", "Keep Moodle's"], ["bank", "Keep your bank's"], ["combine", "Open both and combine in the editor"]].map(([v, l]) => `<label class="check"><input type="radio" name="conflict-u0508" ${choice === v ? "checked" : ""} data-act="conflict" data-arg="${v}" ${added ? "disabled" : ""}><span>${l}</span></label>`).join("");
    return `<div class="page page--narrow">${C.back("#moodle", "The bank and Moodle")}
      <div class="page-head"><div class="page-head__title"><h1 class="t-h1">Changes from Moodle · 4 Oct</h1><p class="row-s">${added ? C.badge("In your bank", "success") : C.badge("Draft · not in your bank yet", "draft")}<span class="muted small">3 questions${ready ? "" : " · 1 needs your choice"}</span></p></div>
        ${added ? "" : C.btn(failed ? "Try again" : "Add to bank", { kind: "primary", act: "bring-add", disabled: !ready, reason: ready ? "" : "Choose 1 first" })}</div>
      ${failed ? C.errorCard("We couldn't add Moodle's changes to your bank: GitHub refused the change.", "The draft and your choice are kept. Nothing changed in your bank or in Moodle.", "") : ""}
      ${added ? `<div class="receipt" role="status"><p class="row-s"><span class="ok">${icon("check")}</span><b>Moodle's changes are in your bank.</b></p><p class="small">The next send is unblocked. 2 questions came from Moodle; Gitsync sends them back once, unchanged, at the next send.</p><div>${C.btn("Preview the send", { kind: "primary", href: "#moodle-send" })}</div></div>` : ""}
      <section class="conflict" aria-labelledby="c1"><h2 class="t-h3" id="c1">Calculate the rank of a matrix given a parameter <span class="mstate mstate--both">Changed in both</span></h2>
        <div class="conflict__sides"><div class="conflict__side"><b>Your bank</b><span class="muted">2 Oct, by you</span><span>General feedback › edited</span><span>Tags › + U05</span></div>
          <div class="conflict__side"><b>Moodle</b><span class="muted">1 Oct, Moodle version 6</span><span>Multiple tries › Penalty: 0 → 0.1</span><span>Question name › unchanged</span></div></div>
        <fieldset class="stack-s" style="border:0;padding:0;margin:0"><legend class="label">Which do you keep?</legend>${radios}</fieldset>
        <p class="muted small">Neither is chosen for you: losing either side's work must be a choice. Keeping your bank's: Moodle's edit stays in Moodle's history; yours goes to Moodle as the newest at the next send.</p></section>
      <div class="card divider-list" style="padding:0">
        <div class="spread" style="padding:12px 16px"><span><b>Bilinearity Orthonormal basis</b> ${C.moodleState("moodle")}</span><span class="row-s">${C.btn("What changed", { size: "sm", kind: "quiet", href: "#versions-u0908" })}${C.check("take-u0908", "take it", { checked: true })}</span></div>
        <div class="spread" style="padding:12px 16px"><span><b>Find subspaces (prt example)</b> <span class="mstate mstate--none">New from Moodle</span></span><span class="row-s">${C.btn("Try it", { size: "sm", kind: "quiet", act: "toast", arg: "Preview opens (rendered through STACK)." })}${C.check("take-subsp", "take it", { checked: true })}</span></div></div>
      <div class="safety"><p class="row-s"><span style="color:var(--warning)">${icon("alert")}</span><b>Bilinearity Orthonormal basis: Moodle's copy has penalty 0.1; your default is 0.</b></p><div class="btn-group">${C.btn("Use 0", { size: "sm", act: "toast", arg: "Penalty set to 0 in the draft." })}${C.btn("Keep 0.1", { size: "sm", kind: "quiet", act: "toast", arg: "Kept 0.1." })}</div></div>
      <p class="muted small">Brought questions are written in the full form, like every bank write.</p>
      ${C.note("Diff lines and the penalty value are illustrative; they stay to settings and tags, not maths. House-rule checks only offer, never change silently.")}</div>`;
  },
};
MK.ACTIONS.conflict = (v) => { M.moodle.choice.u0508 = v; M.st["moodle-changes"] = "ready"; if (v === "combine") MK.toast("The editor opens on this draft's copy, with Moodle's version in Versions and compare."); };
MK.ACTIONS["bring-add"] = () => { M.dialog = { id: "bring-add" }; };
MK.DIALOGS["bring-add"] = () => C.dialog("Add Moodle's changes to your bank?", `${MK.write.problem("add Moodle's changes to your bank", "The draft and your choice are kept. Nothing changed in your bank or in Moodle.")}<p>3 questions. Each changed one gets a new version in your bank.</p>${MK.write.failSwitch()}`,
  MK.write.foot("Add to bank", { act: "bring-added", loadingLabel: "Adding…", saying: "Saving 3 questions to your bank on GitHub: a few seconds." }), { blocking: M.adding });
/* The same wait (and the same refusal) as every Add to bank. */
MK.ACTIONS["bring-added"] = () => MK.afterSaving(() => { M.dialog = null; M.moodle.broughtAdded = true; M.st["moodle-changes"] = "added"; M.st["moodle-send"] = "ready"; MK.toast("Moodle's changes are in your bank.", { done: true }); });

/* ---------- M6: Remove (a separate confirmed step) ---------- */
MK.SCREENS["moodle-removals"] = {
  title: "Remove from Moodle",
  states: [["normal", "Nothing ticked"], ["ticked", "1 ticked"], ["empty", "Nothing to decide"], ["error", "Moodle refused"], ["result", "Done"]],
  render() {
    if (!L()) return notLinked();
    const st = MK.state("moodle-removals");
    const ticked = st === "ticked" || !!M.moodle.removalsTicked.u0410;
    if (st === "empty") return `<div class="page page--narrow">${C.back("#moodle", "The bank and Moodle")}<h1 class="t-h1">Remove from Moodle</h1>
      ${C.empty("Nothing to decide.", `Every question you removed from your bank is gone from ${esc(L().moodleBank)} too, or you chose to keep it there.`, C.btn("Back to the bank and Moodle", { href: "#moodle" }))}</div>`;
    if (st === "error") return `<div class="page page--narrow">${C.back("#moodle", "The bank and Moodle")}<h1 class="t-h1">Remove from Moodle</h1>
      ${C.errorCard("Moodle didn't delete it: your Moodle key isn't allowed to delete questions in this course.", "Nothing was deleted. The question is still in Moodle, and your bank's history still has every version.", `${C.btn("Try again", { kind: "primary", act: "mk-state", arg: "ticked" })}${C.btn("Keep it in Moodle", { act: "toast", arg: "Kept in Moodle. This step won't ask again about it." })}`, M.techNames ? "Gitsync: nopermissions, moodle/question:delete (illustrative)" : "")}</div>`;
    if (st === "result") return `<div class="page page--narrow">${C.back("#moodle", "The bank and Moodle")}<h1 class="t-h1">Remove from Moodle</h1>
      <div class="receipt" role="status"><p><b>Hidden 1 in Moodle (a quiz uses it).</b></p><p class="small">Moodle hides a question a quiz uses instead of deleting it. Your bank's history still has every version.</p><div>${C.btn("Back to the bank and Moodle", { href: "#moodle" })}</div></div>
      ${C.note("That gitsync's output tells deleted from hidden apart is UNVERIFIED.")}</div>`;
    return `<div class="page page--narrow">${C.back("#moodle", "The bank and Moodle")}
      <h1 class="t-h1">Questions removed from your bank but still in Moodle</h1>
      <p>You removed these from your bank. They're still in ${esc(L().moodleBank)}. Choose what happens to each in Moodle. Nothing is deleted until you confirm.</p>
      <div class="card divider-list" style="padding:0"><div class="spread" style="padding:12px 16px">${C.check("rm-u0410", "<b>Intersection and Sum of Subspaces</b> <span class=\"muted small\">U04 – Vector spaces · removed 2 Oct by you · used in 1 quiz</span>", { checked: ticked, act: "tick-removal", arg: "u0410" })}</div></div>
      <p class="muted small">Not ticked = keep it in Moodle. It comes back into your bank the next time you bring from Moodle.</p>
      <div class="spread">${C.btn("Keep them all in Moodle", { act: "toast", arg: "Kept in Moodle. This step won't ask again about them." })}${C.btn(`Delete ${ticked ? 1 : 0} from Moodle`, { kind: "danger", act: "dialog", arg: "remove-moodle", disabled: !ticked })}</div>
      ${C.note("Deletions are their own screen, never part of a send (decided). Nothing is ticked by default; the danger button names the count. Questions only in Moodle are never offered for deletion.")}</div>`;
  },
};
MK.ACTIONS["tick-removal"] = (id) => { M.moodle.removalsTicked[id] = !M.moodle.removalsTicked[id]; M.st["moodle-removals"] = M.moodle.removalsTicked[id] ? "ticked" : "normal"; };
MK.DIALOGS["remove-moodle"] = () => C.dialog("Delete 1 question from Moodle?", `<p><b>Intersection and Sum of Subspaces</b>, in ${esc(L().moodleBank)}.</p><p>Moodle deletes every version of it. If a quiz uses it, Moodle hides it instead of deleting it.</p><p>This can't be undone in Moodle. Your bank's history still has every version.</p>`,
  `${C.btn("Cancel", { act: "close-dialog" })}${C.btn("Delete 1 question from Moodle", { kind: "danger", act: "removed" })}`, { alert: true });
MK.ACTIONS.removed = () => { M.dialog = null; M.st["moodle-removals"] = "result"; };

/* ---------- M2: link the bank you're in (one that isn't linked yet) ----------
   Opened on a bank that already has a link (the guide), it shows the first one that hasn't. */
MK.SCREENS["moodle-link"] = {
  title: "Link to Moodle",
  states: [["paste", "Paste the address"], ["checking", "Checking"], ["found", "Moodle bank has questions"], ["both", "Both have questions"], ["error", "Not reachable"], ["linked", "Linked"]],
  render() {
    if (MK.linked()) { const other = Object.values(MK.data.banks).find((b) => !b.link && !b.real); if (other) M.bankId = other.id; }
    const name = B().name, n = B().count;
    let st = MK.state("moodle-link"); if (st === "normal") st = "paste";
    const stepper = `<ol class="road" aria-label="Link steps">${["Moodle site", "Course and question bank", "Check and link"].map((n, i) => { const cur = st === "paste" || st === "checking" || st === "error" ? 1 : st === "linked" ? 3 : 2; return `<li class="road__step ${i < cur ? "is-done" : i === cur ? "is-current" : ""}"><span class="road__dot" aria-hidden="true"></span>${n}</li>${i < 2 ? `<span class="road__line ${i < cur ? "is-done" : ""}" aria-hidden="true"></span>` : ""}`; }).join("")}</ol>`;
    let body;
    if (st === "linked") body = `<div class="receipt" role="status"><p class="row-s"><span class="ok">${icon("check")}</span><b>Linked: ${esc(name)} now feeds ${esc(name)} 2026 course bank in Moodle.</b></p><p class="small">Nothing was sent yet: your ${MK.plural(n, "question")} go there as new questions when you send.</p><div class="btn-group">${C.btn("Preview the send", { kind: "primary", icon: "send", href: "#moodle-send" })}${C.btn("Back to Questions", { href: "#questions" })}</div></div>`;
    else if (st === "found") body = `<div class="card card--accent stack"><p class="row-s"><span class="ok">${icon("check")}</span><b>Found: ${esc(name)} 2026 · question bank “${esc(name)} 2026 course bank”</b></p><p><b>Moodle's question bank has 12 questions in 3 categories.</b> Your bank ${esc(name)} has ${n}. Linking them directly would create a second copy of each in Moodle.</p><p>The safe way: bring Moodle's questions into a new part of your bank first, then compare the two and keep the newer of each.</p><div class="btn-group">${C.btn("Bring Moodle's into a new part", { kind: "primary", act: "toast", arg: "Moodle's 12 questions arrive as a draft in a new part of the bank." })}${C.btn("Choose another question bank", { act: "mk-state", arg: "paste" })}</div>
      <details class="thinking"><summary>Why not just match them?</summary><div class="thinking__text">We can't yet tell for sure which Moodle question is which of yours. Getting it wrong would overwrite the wrong question.</div></details></div>`;
    else if (st === "both") body = `<div class="card card--accent stack"><p class="row-s"><span class="ok">${icon("check")}</span><b>Moodle's question bank is empty.</b></p><p>Linking now and sending puts your ${MK.plural(n, "question")} there as new questions, in the same categories.</p><div>${C.btn("Link", { kind: "primary", act: "link-done" })}</div></div>`;
    else body = `<div class="card stack">${C.field("Paste the address of the course's question bank page", C.input("link-url", { value: st === "paste" ? "" : "https://moodle.your-school.example/question/edit.php?courseid=212", placeholder: "https://moodle.your-school.example/question/edit.php?courseid=…", invalid: st === "error" }), { for: "link-url", hint: "In Moodle, open your course → Question banks, open the bank, then copy the address bar.", error: st === "error" ? "That address isn't a course or question bank we can reach." : "" })}
      ${st === "checking" ? `<p class="row-s" role="status"><span class="spinner" aria-hidden="true"></span>Checking that address…</p>` : ""}
      <div class="spread"><span class="muted small">Using ${SITE} with your key.</span>${C.btn("Check", { kind: "primary", act: "link-check", disabled: st === "checking" })}</div></div>`;
    return `<div class="page page--narrow">${C.back("#questions", "Questions")}<h1 class="t-h1">Link ${esc(name)} to Moodle</h1>${stepper}${body}
      ${C.note("Choosing the Moodle place means pasting its address in v1 (recommended): no gitsync function lists courses or question banks, and asking the admin for more functions widens the key. One Moodle call confirms it and returns the course and bank names. Moodle 5's menu wording in the hint is UNVERIFIED.")}</div>`;
  },
};
MK.ACTIONS["link-done"] = () => { M.st["moodle-link"] = "linked"; MK.announce("Linked. Nothing was sent yet."); };
MK.ACTIONS["link-check"] = () => { M.st["moodle-link"] = "checking"; setTimeout(() => { M.st["moodle-link"] = "found"; MK.render(); }, 1300); };

/* ---------- The message for the Moodle administrator ---------- */
const ADMIN_MESSAGE = () => `Subject: Gitsync access for my STACK questions

Hello,

I write STACK questions with [the service's name] and would like to send them to my Moodle courses and bring changes back, using the Gitsync plugin made by the STACK team:
https://github.com/maths/moodle-qbank_gitsync

Could you please:
1. Install the plugins "qbank_gitsync" (version 1.2.1) and "qbank_importasversion", if they aren't installed yet.
2. Enable web services and the REST protocol, and the "qbank_gitsync" external service with file upload.
3. Allow my account ([your Moodle username]) to use that service, and create a web service token for my account for that service. Gitsync's setup guide: https://github.com/maths/moodle-qbank_gitsync/blob/main/doc/webservicesetup.md
4. Limit the token to our server's address, [our server address], and give it an end date. Please add no other functions to the service.

What the token allows: listing, exporting, importing and deleting questions in the courses where my account can already edit questions. The service stores it encrypted, never shows it again, and I can delete it at any time.

Thank you.`;
MK.ADMIN_MESSAGE = ADMIN_MESSAGE;
})();
