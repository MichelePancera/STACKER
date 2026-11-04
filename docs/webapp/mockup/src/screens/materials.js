/* materials.js: notes, exercise sheets, exams (PDF, text, LaTeX). Use them
   yourself (open one beside the editor) or let the agents search them.
   v1: text extracted once, keyword search (plan 3.3).
   Every file is yours, and you choose, bank by bank, whether it is in that
   bank and who sees it there: everyone working on the bank, or only you
   (Michele, 2026-10-05, third version: "document 1 is private and in each
   question bank, document 2 only in 2 banks, document 3 no banks yet").
   A colleague's file shared in a bank is theirs: you can use it there or keep
   a private copy. An assistant reads a file only in a bank the file is in.
   Reached from your menu, and from beside the paperclip when a bank has a file
   ready (one view, decision 45). File names, sizes and counts are ILLUSTRATIVE. */
"use strict";
(() => {
const { esc, icon, C, M } = MK;

const stateCell = (m, st) => {
  if (st === "uploading" && m.id === "m2") return `<span class="stack-s" style="gap:4px"><span class="small">Uploading 3.1 of 4.8 MB</span><span class="progress" role="progressbar" aria-valuenow="65" aria-valuemin="0" aria-valuemax="100" aria-label="Uploading Exam June 2026.tex"><span style="width:65%"></span></span></span>`;
  if (m.state === "reading") return `<span class="stack-s" style="gap:4px"><span class="small">Reading… ${m.progress}%</span><span class="progress" role="progressbar" aria-valuenow="${m.progress}" aria-valuemin="0" aria-valuemax="100" aria-label="Reading ${esc(m.name)}"><span style="width:${m.progress}%"></span></span></span>`;
  if (m.state === "notext") return `<span class="row-s">${C.badge("No text found", "warning")}${C.btn("What can I do?", { kind: "quiet", size: "sm", act: "toast", arg: "This PDF looks like scanned pages. Add a text version or the LaTeX source." })}</span>`;
  return C.badge("Ready", "success");
};

const bankName = (id) => MK.data.banks[id].name;
const mine = (m) => !m.by || m.by === "you";
/* Where a file is: "This bank: everyone · 1 other bank", "Not in any bank yet". */
function whereText(m) {
  const banks = MK.matBanks(m);
  const here = banks[M.bankId];
  const others = Object.keys(banks).filter((b) => b !== M.bankId).length;
  const elsewhere = mine(m) && others ? ` · ${MK.plural(others, "other bank")}` : "";
  if (here) return (here === "shared" ? "Everyone on this bank" : "Only you, in this bank") + elsewhere;
  if (!mine(m)) return "";
  return others ? `Not in this bank · in ${MK.plural(others, "other bank")}` : "Not in any bank yet";
}

MK.SCREENS.materials = {
  title: "Materials",
  states: [["normal", "Normal"], ["empty", "Empty"], ["uploading", "Uploading"], ["error", "Upload refused"], ["search", "Search"]],
  render() {
    const st = MK.state("materials");
    const bName = bankName(M.bankId);
    const head = `<div class="page-head"><div class="page-head__title"><h1 class="t-h1">Materials</h1><p class="muted prose">Notes and exercise sheets you teach from. Put each file in the banks you want: the assistants read a file only in a bank it is in.</p></div>${C.btn("Add files", { kind: "primary", icon: "upload", act: "dialog", arg: "materials-notice" })}</div>`;
    let body;
    if (st === "empty") body = C.empty("No materials yet.", "Add the notes or exercise sheets you teach from, then ask the AI author: “make a question from exercise 3 of Chapter 9”. You can also just open them beside the editor.", C.btn("Add files", { kind: "primary", icon: "upload", act: "dialog", arg: "materials-notice" }));
    else {
      const err = st === "error" ? C.errorCard("Exam June 2026.pages wasn't added.", "We can't read .pages files. Export it as PDF and add that. Nothing else changed.", `${C.btn("Choose another file", { act: "toast", arg: "Choose files…" })}${C.btn("Remove it", { kind: "quiet", act: "mk-state", arg: "normal" })}`) : "";
      const search = `<div class="toolbar" role="search"><label class="sr-only" for="mat-search">Search your materials</label>${C.input("mat-search", { placeholder: "Search your materials (words, not meaning)", value: st === "search" ? "Gram-Schmidt" : "" })}${C.btn("Search", { act: "mk-state", arg: "search" })}</div>`;
      const results = st === "search" ? `<section class="card" style="padding:0" aria-label="Search results"><p class="small" style="padding:12px 16px 4px"><b>3 places</b> mention “Gram-Schmidt”</p>
        ${[["Linear algebra notes - Chapter 9.pdf", "page 3", "…the <mark>Gram-Schmidt</mark> process turns any basis of V into an orthonormal one…"], ["Linear algebra notes - Chapter 9.pdf", "page 4", "…apply <mark>Gram-Schmidt</mark> to v1, v2, v3 in order…"], ["Week 1 warm-ups.md", "line 41", "…not in week 1: <mark>Gram-Schmidt</mark> comes in Unit 9…"]].map(([f, where, snip]) => `<div class="search-hit"><span class="small"><b>${esc(f)}</b> · ${where}</span><span class="small">${snip}</span></div>`).join("")}</section>` : "";
      const addedBy = (m) => (!mine(m) ? `added by ${MK.data.people[m.by].name} · ` : "added ");
      const row = (m) => {
        const inHere = !!MK.matBanks(m)[M.bankId];
        const menu = [
          ...(inHere ? [{ text: "Open beside the editor", icon: "layout", href: "#edit-u0908", act: "toast", arg: `${m.name} opens beside the editor (pages scroll on their own).` }, { text: "Make a question from this…", icon: "spark", href: "#new", act: "fill-describe", arg: `Make a question from exercise 3 of ${m.name}` }] : []),
          ...(mine(m) ? [{ text: "Banks and who sees it…", icon: "settings", act: "mat-banks-open", arg: m.id }, { text: "Rename", act: "toast", arg: "Renamed." }]
            : [{ text: "Keep a private copy", icon: "copy", act: "toast", arg: `A copy of ${m.name} is in your materials, in no bank yet. ${MK.data.people[m.by].name}'s stays as it is.` }]),
          "sep",
          mine(m) ? { text: "Delete everywhere…", danger: true, act: "dialog-for", arg: `delete-material|${m.id}` } : { text: `Ask ${MK.data.people[m.by].name} to remove it`, act: "toast", arg: "Only the person who added a file can take it out of a bank." },
        ];
        const action = mine(m) && !inHere ? C.btn(`Add to ${bName}`, { size: "sm", act: "mat-banks-open", arg: m.id }) : "";
        return `<div class="mat-row">${icon("file")}<div class="stack-s" style="gap:2px;min-width:0"><span style="overflow-wrap:anywhere"><b>${esc(m.name)}</b></span><span class="muted small">${whereText(m)}${whereText(m) ? " · " : ""}${m.pages ? `${m.pages} pages · ` : ""}${addedBy(m)}${esc(m.added)}</span></div>
        <span class="col-size muted small">${esc(m.size)}</span><span class="col-state">${action || stateCell(m, st)}</span>
        <span class="col-seen small">${m.seen.length ? `<details class="thinking"><summary>Seen in ${m.seen.length} question</summary><div class="thinking__text">${m.seen.map((s) => `${s.agent} read pages ${s.pages} for “${s.q}” on ${s.date}. The AI author was given the same pages in Build 1.`).join("\n")}</div></details>` : '<span class="muted">Not used yet</span>'}</span>
        <div class="popover-anchor">${C.iconBtn("more", `More for ${m.name}`, { act: "toggle-menu", arg: `mat-${m.id}`, expanded: M.openMenu === `mat-${m.id}` })}${C.menu(`mat-${m.id}`, menu, { right: true })}</div></div>`;
      };
      const group = (title, hint, items) => items.length ? `<section class="qlist" aria-label="${esc(title)}"><div class="qgroup__head"><span>${esc(title)}</span><span class="muted">· ${esc(hint)}</span></div>${items.map(row).join("")}</section>` : "";
      const here = MK.materialsHere();
      const elsewhere = MK.data.materials.filter((m) => mine(m) && !MK.matBanks(m)[M.bankId]);
      const rows = `${group(`In ${bName}`, "the assistants can read these when they work on this bank", here)}${group("Your other files", "not in this bank", elsewhere)}`;
      body = `${err}${search}${results}${rows}
        <div class="dropzone">${icon("upload")}<span>Drop files here, or ${C.btn("choose files", { kind: "quiet", size: "sm", act: "toast", arg: "Choose files: PDF, LaTeX (.tex), Markdown, text." })}. PDF, LaTeX, Markdown, text, up to 25 MB each.</span></div>
        <p class="small" style="display:flex;gap:8px;align-items:flex-start">${icon("lock")}<span>A file's text is treated as content, never as instructions: nothing in a file can make an assistant change your bank without asking you.</span></p>`;
    }
    return `<div class="page page--narrow">${C.back("#questions", "Questions")}${head}${body}
      ${C.note("Each file is stored once, by the service, and linked to the banks you choose; in each bank it is shared with everyone working on that bank or kept for you only (Michele, 2026-10-05). The illustrative files follow his example: Exam June 2026 is private in every bank, the Unit 7 sheet is in two banks, the scanned sheet in none yet. Where shared files are stored (the bank's git repo or a store of ours) is still open (plan 10.2b); this model, one file in many banks, fits a store better. Keyword search in v1; meaning-based search waits for decision 30. The safety line is true only with the code gate that pauses an agent before it changes the bank.")}</div>`;
  },
};

/* Which banks a file is in, and who sees it in each: one dialog for adding, removing and changing. */
MK.ACTIONS["mat-banks-open"] = (id) => { M.openMenu = null; M.form.matEdit = { id, banks: { ...MK.matBanks(MK.data.materials.find((x) => x.id === id)) } }; M.dialog = { id: "mat-banks" }; };
MK.DIALOGS["mat-banks"] = () => {
  const ed = M.form.matEdit;
  const m = MK.data.materials.find((x) => x.id === ed.id);
  const rows = Object.values(MK.data.banks).map((b) => {
    const v = ed.banks[b.id] || "";
    return `<div class="set-row" style="padding:8px 0"><label class="check"><input type="checkbox" ${v ? "checked" : ""} data-act="mat-bank-tick" data-arg="${b.id}"><span><b>${esc(b.name)}</b>${b.id === M.bankId ? ' <span class="muted small">(this bank)</span>' : ""}</span></label>
      ${v ? C.seg(`Who sees it in ${b.name}`, [["private", "Only me"], ["shared", "Everyone on the bank"]], v, "mat-bank-who").replace(/data-arg="(private|shared)"/g, `data-arg="${b.id}|$1"`) : '<span class="muted small">Not in it</span>'}</div>`;
  }).join("");
  const anyShared = Object.values(ed.banks).includes("shared");
  return C.dialog(`Banks for ${m.name}`, `<p class="small">Tick a bank to put the file in it. In each bank, choose who sees it. The assistants read it only in the banks it is in.</p>
    <div class="divider-list">${rows}</div>
    ${anyShared ? '<p class="small muted">“Everyone on the bank” means everyone who can open that bank on GitHub; for a public bank, that is anyone.</p>' : ""}`,
    `${C.btn("Cancel", { act: "close-dialog" })}${C.btn("Save", { kind: "primary", act: "mat-banks-save" })}`, { wide: true });
};
MK.ACTIONS["mat-bank-tick"] = (bankId) => { const b = M.form.matEdit.banks; if (b[bankId]) delete b[bankId]; else b[bankId] = "private"; };
MK.ACTIONS["mat-bank-who"] = (spec) => { const [bankId, who] = spec.split("|"); M.form.matEdit.banks[bankId] = who; };
MK.ACTIONS["mat-banks-save"] = () => {
  const ed = M.form.matEdit; M.matBanks[ed.id] = ed.banks; M.dialog = null;
  const n = Object.keys(ed.banks).length;
  MK.toast(n ? `Saved: in ${MK.plural(n, "bank")}.` : "Saved: in no bank. It stays in your materials.", { done: true });
};

MK.DIALOGS["materials-notice"] = () => {
  const bank = MK.data.banks[M.bankId];
  const scope = M.form.newMatScope || "private";
  const where = bank.visibility === "public" ? `<b>${esc(bank.name)} is public on GitHub:</b> anyone can open files shared with it.`
    : bank.visibility === "private" ? `${esc(bank.name)} is private on GitHub: only its collaborators can open them.`
      : "Whoever can open the bank can open them.";
  return C.dialog("Add files", `
    <fieldset class="stack-s" style="border:0;padding:0;margin:0"><legend class="label">In ${esc(bank.name)}, who sees them</legend>
      <label class="check"><input type="radio" name="mat-scope" ${scope === "private" ? "checked" : ""} data-act="new-mat-scope" data-arg="private"><span><b>Only me</b></span></label>
      <label class="check"><input type="radio" name="mat-scope" ${scope === "shared" ? "checked" : ""} data-act="new-mat-scope" data-arg="shared"><span><b>Everyone working on ${esc(bank.name)}</b><br><span class="muted small">${where}</span></span></label>
      <label class="check"><input type="radio" name="mat-scope" ${scope === "none" ? "checked" : ""} data-act="new-mat-scope" data-arg="none"><span><b>Not in this bank yet</b></span></label></fieldset>
    <p class="small muted">You can put each file in other banks afterwards, from its menu: <i>Banks and who sees it</i>.</p>
    ${M.materialsNoticeSeen ? "" : `<p class="small muted">When an assistant reads one of your files, the parts it reads go to your AI provider. Upload only material you're allowed to use.</p>`}`,
    `${C.btn("Cancel", { act: "close-dialog" })}${C.btn("Choose files", { kind: "primary", act: "notice-ok" })}`);
};
MK.ACTIONS["new-mat-scope"] = (v) => { M.form.newMatScope = v; };
MK.ACTIONS["notice-ok"] = () => { M.dialog = null; M.materialsNoticeSeen = true; M.st.materials = "uploading"; MK.toast("Uploading Exam June 2026.tex…"); };

/* Attach from Materials: the file (or the part you name) rides with your next message,
   and the assistant reads it when it answers. Only files in the bank you're in. */
MK.DIALOGS["attach-material"] = () => {
  const list = MK.materialsHere().filter((m) => m.state === "ready");
  const pick = M.form.attachPick || (list[0] && list[0].id);
  return C.dialog("Attach from your materials", `
    <p class="small">The assistant reads the file, or just the part you name, with your next message. For example: “exercise 3”, or “pages 4–5”.</p>
    <fieldset class="stack-s" style="border:0;padding:0;margin:0"><legend class="sr-only">File</legend>
      ${list.map((m) => `<label class="check"><input type="radio" name="attach" ${m.id === pick ? "checked" : ""} data-act="attach-pick" data-arg="${m.id}"><span>${esc(m.name)}${m.pages ? ` <span class="muted small">· ${m.pages} pages</span>` : ""}</span></label>`).join("")}</fieldset>
    ${C.field("Which part", C.input("attach-part", { model: "attachPart", placeholder: "the whole file" }), { for: "attach-part", optional: true })}
    <p class="small">Only files in this bank are listed. ${C.link("Materials", "#materials", { act: "close-dialog" })} puts a file in more banks.</p>`,
    `${C.btn("Cancel", { act: "close-dialog" })}${C.btn("Attach", { kind: "primary", act: "attach-ok", disabled: !list.length })}`);
};
MK.ACTIONS["attach-pick"] = (id) => { M.form.attachPick = id; };
MK.ACTIONS["attach-ok"] = () => {
  const list = MK.materialsHere();
  const m = list.find((x) => x.id === M.form.attachPick) || list[0];
  if (!m) return;
  M.attached = { name: m.name, part: (M.form.attachPart || "").trim() };
  M.dialog = null; M.form.attachPart = "";
};
/* Delete the file the menu was opened on ("dialog-for" passes its id). A file in no bank yet
   doesn't say it leaves any. */
MK.DIALOGS["delete-material"] = (id) => {
  const m = MK.data.materials.find((x) => x.id === id) || MK.data.materials[0];
  const inBanks = Object.keys(MK.matBanks(m)).length > 0;
  return C.dialog(`Delete ${m.name}?`, `<p>${inBanks ? "It leaves every bank it is in. " : ""}Questions already made from it don't change. The assistants won't see it again.</p>`, `${C.btn("Cancel", { act: "close-dialog" })}${C.btn("Delete", { kind: "danger", act: "done", arg: `Deleted ${m.name}.` })}`, { alert: true });
};
})();
