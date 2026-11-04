/* editor.js: edit by hand in a form shaped like Moodle's STACK form.
   Sections fold, question tests stay folded, the potential response tree
   is a node table plus a drawing plus Moodle's node form, penalty 0 on
   every new question, a live preview, and "Ask the AI author…" on any
   section (mixing). Content: the reference files, parsed by the project's
   own parsers (agents/human_edit.py, agents/prt_qtest_format.py). */
"use strict";
(() => {
const { esc, icon, C, M } = MK;

const EDITABLE = { u0908: "u0908", u0702: "u0702", quad: "quad", blank: null };
const sampleKeyFor = (id) => (id === "quad" ? (M.story.build === 2 ? "quad2" : "quad") : EDITABLE[id]);
const section = (sample, label) => (sample ? sample.fields.find((f) => f.label === label) : null);
const lines = (text) => (text ? text.split("\n").length : 0);
/* Moodle's labels for an input's settings (as best recalled: to check against a screenshot of the real form).
   ANSWERTEST is not here on purpose: it is the pipeline's own signal in the .fields file, not a STACK
   input setting, so the form never shows it. HIDEANSWER is shown inside Extra options, where STACK keeps it. */
const INPUT_LABELS = { TYPE: "Input type", TANS: "Model answer", BOXSIZE: "Box size", STRICTSYNTAX: "Strict syntax", INSERTSTARS: "Insert stars", SYNTAXHINT: "Syntax hint", SYNTAXATTRIBUTE: "Hint attribute", FORBIDWORDS: "Forbidden words", ALLOWWORDS: "Allowed words", FORBIDFLOAT: "Forbid float", REQUIRELOWESTTERMS: "Require lowest terms", CHECKANSWERTYPE: "Check the type of the response", MUSTVERIFY: "Student must verify", SHOWVALIDATION: "Show the validation", OPTIONS: "Extra options" };
const NOT_SHOWN = ["ANSWERTEST", "HIDEANSWER"];
/* Every STACK input type, with Moodle's names (as best recalled). */
const INPUT_TYPES = [["algebraic", "Algebraic input"], ["boolean", "True/False"], ["checkbox", "Checkbox"], ["dropdown", "Drop down list"], ["equiv", "Equivalence reasoning"], ["matrix", "Matrix"], ["varmatrix", "Variable size matrix"], ["notes", "Notes"], ["numerical", "Numerical"], ["parsons", "Parsons"], ["radio", "Radio"], ["singlechar", "Single character"], ["string", "String"], ["textarea", "Text area"], ["units", "Units"]];
const SHOW_VALIDATION = [["0", "No"], ["1", "Yes, with variable list"], ["2", "Yes, without variable list"], ["3", "Yes, compact"]];
/* STACK's insert-stars choices, values 0 to 7, from most to least strict (labels as best recalled). */
const INSERT_STARS = [["0", "Don't insert stars"], ["1", "Insert stars for implied multiplication only"], ["2", "Insert stars assuming single-character variable names"], ["3", "Insert stars for spaces only"], ["4", "Insert stars for implied multiplication and for spaces"], ["5", "Insert stars assuming single-character variables, implied and for spaces"], ["6", "Insert stars assuming no user-functions, implied multiplication"], ["7", "Insert stars assuming no user-functions, single-character variables, implied and for spaces"]];
const YES_NO = [["1", "Yes"], ["0", "No"]];
/* Moodle's full answer-test list, in Moodle's order, as ui/prt_editor.py's ANSWER_TESTS has it. */
const ANSWER_TESTS = [["AlgEquiv", "AlgEquiv"], ["AddConst", "AddConst"], ["AlgEquivNouns", "AlgEquivNouns"], ["Antidiff", "Antidiff"], ["CasEqual", "CasEqual"], ["CompSquare", "CompletedSquare"], ["Diff", "Diff"], ["EqualComAss", "EqualComAss"], ["EqualComAssRules", "EqualComAssRules"], ["EquivFirst", "EquivFirst"], ["Equiv", "EquivReasoning"], ["Expanded", "Expanded"], ["FacForm", "FacForm"], ["Int", "Int"], ["Levenshtein", "Levenshtein"], ["LowestTerms", "LowestTerms"], ["GT", "Num-GT"], ["GTE", "Num-GTE"], ["NumAbsolute", "NumAbsolute"], ["NumDecPlaces", "NumDecPlaces"], ["NumDecPlacesWrong", "NumDecPlacesWrong"], ["NumRelative", "NumRelative"], ["NumSigFigs", "NumSigFigs"], ["PartFrac", "PartFrac"], ["PropLogic", "PropositionalLogic"], ["SameType", "SameType"], ["Sets", "Sets"], ["SigFigsStrict", "SigFigsStrict"], ["SingleFrac", "SingleFrac"], ["SRegExp", "SRegExp"], ["String", "String"], ["StringSloppy", "StringSloppy"], ["SubstEquiv", "SubstEquiv"], ["SysEquiv", "SysEquiv"], ["UnitsAbsolute", "UnitsAbsolute"], ["UnitsRelative", "UnitsRelative"], ["Units", "UnitsSigFigs"], ["UnitsStrictAbsolute", "UnitsStrictAbsolute"], ["UnitsStrictRelative", "UnitsStrictRelative"], ["UnitsStrict", "UnitsStrictSigFigs"], ["Validator", "Validator"]];
/* The tests that need Test options, and what goes there (Moodle refuses to save without it). */
const TEST_OPTIONS_NEEDED = { FacForm: "the variable, e.g. x", Int: "the variable, e.g. x", Diff: "the variable, e.g. x", Antidiff: "the variable, e.g. x", AddConst: "the variable, e.g. x", NumSigFigs: "the number of significant figures", NumDecPlaces: "the number of decimal places", NumDecPlacesWrong: "the number of decimal places", SigFigsStrict: "the number of significant figures", Units: "the number of significant figures", UnitsStrict: "the number of significant figures", UnitsAbsolute: "the tolerance", UnitsRelative: "the tolerance", UnitsStrictAbsolute: "the tolerance", UnitsStrictRelative: "the tolerance", EqualComAssRules: "the list of rules" };
/* A PRT's feedback style, STACK's values (as ui/prt_editor.py's FEEDBACK_STYLES). Not set means 1. */
const FEEDBACK_STYLES = [["0", "Formative"], ["1", "Standard"], ["2", "Compact"], ["3", "Symbol only"]];
/* The question's Options, as the bank's own XML has them. The editor's other content comes from the
   reference .fields file, which carries no options, so these are read from the linear-algebra bank's
   files (TS.AL.U9.08, TS.AL.U7.02; read 2026-10-07): the generic feedback there is Italian only.
   The quadratic's reference file sets none: STACK's defaults apply, and the form says so. */
const LA_OPTIONS = { simplify: "1", assumepos: "0", assumereal: "0", decimals: ".", sci: "*10", mult: "dot", sqrt: "1", complexno: "i", inversetrig: "cos-1", logic: "lang", parens: "[" };
const FILE_OPTIONS = {
  u0908: { ...LA_OPTIONS, feedbackLang: "it", correct: '<span style="font-size: 1.5em; color:green;"><i class="fa fa-check"></i></span> <span style="font-size: 1.5em; color:green;"><i class="fa fa-check"></i></span> Risposta esatta, bene.', partial: '<span style="font-size: 1.5em; color:orange;"><i class="fa fa-adjust"></i></span> <span style="font-size: 1.5em; color:orange;"><i class="fa fa-adjust"></i></span> Risposta parzialmente corretta.', incorrect: '<span style="font-size: 1.5em; color:red;"><i class="fa fa-times"></i></span> <span style="font-size: 1.5em; color:red;"><i class="fa fa-times"></i></span>\nRisposta errata.' },
  u0702: { ...LA_OPTIONS, feedbackLang: "it", correct: '<p><i class="fa fa-check"></i> <i class="fa fa-check"></i> Risposta esatta, bene.</p>', partial: '<p><i class="fa fa-adjust"></i> <i class="fa fa-adjust"></i> Risposta parzialmente corretta.</p>', incorrect: '<p><i class="fa fa-times"></i> <i class="fa fa-times"></i> Risposta errata.</p>' },
};
const STACK_DEFAULT_OPTIONS = { ...LA_OPTIONS, defaults: true };
const LANG_NAMES = { it: "Italian", en: "English", fr: "French", de: "German", es: "Spanish", pt: "Portuguese" };

/* The languages a text's [[lang]] blocks use, in order ([] when it has none). */
const langsIn = (text) => {
  const out = [];
  String(text || "").replace(/\[\[lang code='([^']+)'\]\]/g, (_, codes) => { codes.split(",").map((c) => c.trim()).forEach((c) => { if (c && c !== "other" && !out.includes(c)) out.push(c); }); return ""; });
  return out;
};
/* Every language the question's texts use: the editor's one language switch offers these. */
function questionLangs(sample) {
  if (!sample) return [];
  const texts = sample.fields.flatMap((f) => (f.prt ? f.prt.nodes.flatMap((n) => [n.truefeedback, n.falsefeedback]) : [f.body]));
  const all = [];
  texts.forEach((t) => langsIn(t).forEach((c) => { if (!all.includes(c)) all.push(c); }));
  return all;
}
/* What a field with [[lang]] blocks says beside it: which languages it has and which one shows,
   and a warning when it lacks one the rest of the question has. "" for a field without lang blocks. */
function langNote(text, qLangs, lang) {
  const has = langsIn(text);
  if (!has.length) return { sum: "", missing: [] };
  return { sum: `${has.join(" · ")}, showing ${lang}`, missing: qLangs.filter((c) => !has.includes(c)) };
}
const missingWarn = (missing) => (missing.length ? `<p class="field-warn">${icon("alert")}<span>No ${missing.map((c) => LANG_NAMES[c] || c).join(" or ")} version: students reading in ${missing.map((c) => LANG_NAMES[c] || c).join(" or ")} see nothing here.</span></p>` : "");

function nodeCells(n, i, inputName) {
  const next = (x) => (x === null || x === undefined ? "stop" : `node ${x + 1}`);
  const mode = (m) => (m && m !== "=" ? m : "=");
  return {
    num: i + 1, desc: (n.description || "").trim(), test: n.test, sans: n.sans || inputName, tans: n.tans,
    t: `${mode(n.truescoremode)} ${n.truescore ?? "1"} · ${next(n.truenext)}`,
    f: `${mode(n.falsescoremode)} ${n.falsescore ?? "0"} · ${next(n.falsenext)}`,
    fb: `${n.truefeedback ? "T" : ""}${n.truefeedback && n.falsefeedback ? " " : ""}${n.falsefeedback ? "F" : ""}`,
  };
}
/* The node whose score the "tests disagree" state changes: the first partial-credit node. */
function partialNode(prt) { return prt.nodes.findIndex((n) => n.truescore && +n.truescore > 0 && +n.truescore < 1); }
/* The "tests disagree" state's simulated change: that node's true score, 0.1 higher. */
const changedScore = (prt) => { const i = partialNode(prt); return i < 0 ? null : String((+prt.nodes[i].truescore + 0.1).toFixed(1)); };
/* A tree as the editor shows it: on the AI story's draft, with the AI author's node descriptions
   (it must write one per node; illustrative words, data.js). Filled in by hand, it keeps none. */
function prtOf(id, f) {
  const words = id === "quad" && !M.handNew ? (MK.data.storyNodeDescriptions[sampleKeyFor(id)] || {})[f.prt.name] : null;
  return words ? { ...f.prt, nodes: f.prt.nodes.map((n, i) => ({ ...n, description: words[i] || n.description })) } : f.prt;
}
/* How many of a tree's nodes have no description. */
const undescribed = (prt) => prt.nodes.filter((n) => !(n.description || "").trim()).length;
/* The nodes a node can reach by following its branches (itself included): choosing one of
   them as its Next would close a loop, which STACK refuses on save. */
function reachableFrom(prt, start) {
  const seen = new Set([start]);
  const todo = [start];
  while (todo.length) {
    const n = prt.nodes[todo.pop()];
    [n.truenext, n.falsenext].forEach((x) => { if (x !== null && x !== undefined && x >= 0 && !seen.has(x)) { seen.add(x); todo.push(x); } });
  }
  return seen;
}
/* The "Ask the AI author about this" button: it names the section with its heading's own words,
   and that name is what the chat's "Looking at" says. */
const aiBtn = (what) => (M.hasAiKey ? C.btn("Ask the AI author about this", { kind: "quiet", size: "sm", icon: "spark", act: "ask-section", arg: what }) : "");

/* A brand-new question starts as Moodle's does: one answer box ans1 and one tree prt1, both empty. */
const BLANK_INPUT = { label: "INPUT ans1", keys: [["TYPE", "algebraic"], ["TANS", ""]] };
const BLANK_PRT = { label: "PRT prt1", prt: { name: "prt1", value: "1", autosimplify: "1", feedbackstyle: null, feedbackvariables: "", nodes: [{ test: "AlgEquiv", sans: "ans1", tans: "", testoptions: "", truescore: "1", falsescore: "0", truenext: null, falsenext: null, truefeedback: "", falsefeedback: "", description: "", quiet: null }] } };

function prtSection(item, o) {
  const prt = item.prt;
  const inputName = prt.name.replace(/^prt_?/, "") || "ans1";
  // The open node, kept within this tree: the last one opened may belong to a bigger tree.
  const open = Math.max(1, Math.min(M.editorOpenNode, prt.nodes.length));
  const pIdx = partialNode(prt);
  const disagree = o.st === "disagree";
  // The "tests disagree" state's changed score, in the drawing as in the table.
  const shownNodes = prt.nodes.map((n, i) => (disagree && i === pIdx ? { ...n, truescore: changedScore(prt) } : n));
  // Nodes without a description: one warning line under the drawing (a warning, never a block).
  // A blank question's one empty node says nothing yet: everything in it is empty.
  const k = o.blank ? 0 : undescribed(prt), N = prt.nodes.length;
  const warnText = !k ? "" : k === 1 && N === 1 ? "This node has no description, so the drawing shows its answer test instead. Add a few words saying what it checks. You can still save and add to bank."
    : k === N ? "No node has a description yet, so the drawing shows each node's answer test instead. Add a few words saying what each checks. You can still save and add to bank."
      : `${k} of ${N} nodes have no description, so the drawing shows their answer test instead. Add a few words saying what each checks. You can still save and add to bank.`;
  const warn = k ? `<p class="field-warn">${icon("alert")}<span>${warnText}</span></p>${C.draftFlag("guess", "A warning, not a block, when a node has no description: Claude's recommendation, since the agents are optional and older questions have none. Michele hasn't decided (plan §3.3).")}` : "";
  const lost = C.prtUnreached(prt.nodes);
  const lostWarn = lost.length ? `<p class="field-warn">${icon("alert")}<span>Nothing leads to node ${lost.join(", node ")}: it is hatched in the drawing until a Next points to it.</span></p>` : "";
  const rows = prt.nodes.map((n, i) => {
    const c = nodeCells(n, i, inputName);
    const changed = disagree && i === pIdx;
    if (changed) c.t = c.t.replace(n.truescore, changedScore(prt));
    return `<tr class="${i + 1 === open ? "is-open" : ""}"><td><button type="button" class="row-btn" data-act="open-node" data-arg="${i + 1}" aria-expanded="${i + 1 === open}" aria-label="Node ${i + 1}: open its form">${c.num}</button>${changed ? ' <span class="changed-dot" title="Changed, not saved"></span><span class="sr-only">, changed, not saved</span>' : ""}</td>
      <td class="wrap wrap--short">${c.desc ? esc(c.desc) : `<span class="field-warn">${icon("alert")}<span>None</span></span>`}</td><td>${esc(c.test)}</td><td><code>${esc(c.sans)}</code></td><td><code>${esc(c.tans)}</code></td><td>${esc(c.t)}</td><td>${esc(c.f)}</td><td>${esc(c.fb)}</td></tr>`;
  }).join("");
  const n = prt.nodes[open - 1];
  const ni = open - 1;
  const lang = o.lang;
  // The answer test: Moodle's whole list; a test the list doesn't know is still shown as itself, never as AlgEquiv.
  const tests = ANSWER_TESTS.some(([v]) => v === n.test) ? ANSWER_TESTS : [...ANSWER_TESTS, [n.test, n.test]];
  const optNeed = TEST_OPTIONS_NEEDED[n.test];
  const optField = !optNeed ? { for: `no-${ni}`, optional: true }
    : (n.testoptions || "").trim() ? { for: `no-${ni}`, hint: `${esc(n.test)} needs ${optNeed}.` } : { for: `no-${ni}`, warn: `${esc(n.test)} needs ${optNeed}: Moodle won't save the question without it.` };
  // Next: never the node itself; a node that leads back here would close a loop, so it is shown but can't be picked.
  const nextOptions = (b) => [["stop", "stop"], ...prt.nodes.map((_, j) => j).filter((j) => j !== ni).map((j) => (reachableFrom(prt, j).has(ni) ? [`${j + 1}`, `node ${j + 1} (would loop back here)`, { disabled: true }] : [`${j + 1}`, `node ${j + 1}`]))];
  const nodeForm = n ? `<div class="node-form" role="group" aria-label="Node ${ni + 1}">
    <div class="spread"><h3 class="t-h3">Node ${ni + 1}</h3>${C.btn(`Delete node ${ni + 1}`, { kind: "quiet", size: "sm", icon: "trash", disabled: prt.nodes.length === 1, reason: prt.nodes.length === 1 ? "A tree needs at least one node: delete the tree instead." : "", act: "toast", arg: `Deleted node ${ni + 1}. Branches that went to it stop there instead.` })}</div>
    <div class="grid-form">
      ${C.field("Answer test", C.select(`nt-${ni}`, tests, { value: n.test }), { for: `nt-${ni}`, hint: n.test === "FacForm" ? "checks the answer is factorised and equal" : n.test === "AlgEquiv" ? "how the two are compared (AlgEquiv = mathematically the same)" : "how the two are compared" })}
      ${C.field("SAns", C.input(`ns-${ni}`, { value: n.sans || inputName, mono: true }), { for: `ns-${ni}`, hint: "what is compared, usually the student's answer" })}
      ${C.field("TAns", C.input(`nta-${ni}`, { value: n.tans, mono: true }), { for: `nta-${ni}`, hint: "what it is compared with" })}
      ${C.field("Test options", C.input(`no-${ni}`, { value: n.testoptions || "", mono: true }), optField)}
      ${C.field("Quiet", C.select(`nq-${ni}`, ["No", "Yes"], { value: n.quiet === "1" ? "Yes" : "No" }), { for: `nq-${ni}` })}
      ${C.field("Node description", C.input(`nd-${ni}`, { value: n.description || "" }), (n.description || "").trim() || o.blank ? { for: `nd-${ni}`, hint: "Shown beside the node in the drawing." } : { for: `nd-${ni}`, warn: "Empty: the drawing shows the answer test instead. Say in a few words what this node checks." })}</div>
    <div class="branch-pair">${["true", "false"].map((b) => {
      const T = b === "true";
      const score = T ? (n.truescore ?? "1") : (n.falsescore ?? "0");
      const shownScore = disagree && T && ni === pIdx ? changedScore(prt) : score;
      const nextVal = T ? n.truenext : n.falsenext;
      const fb = T ? n.truefeedback : n.falsefeedback;
      const auto = `${prt.name}-${ni + 1}-${T ? "T" : "F"}`;
      const note = (T ? n.trueanswernote : n.falseanswernote) || auto;
      const fbLang = langNote(fb, o.qLangs, lang);
      return `<div class="branch branch--${b}"><p class="label">If ${b} <span class="muted small">(${T ? "solid line, T" : "dashed line, F"})</span></p>
        <div class="grid-form">${C.field("Mod", C.select(`m${b}-${ni}`, [["=", "="], ["+", "+"], ["-", "-"], ["=AT", "=AT (the test's own score)"]], { value: (T ? n.truescoremode : n.falsescoremode) || "=" }), { for: `m${b}-${ni}` })}
        ${C.field("Score", C.input(`s${b}-${ni}`, { value: shownScore, mono: true, invalid: disagree && T && ni === pIdx }), { for: `s${b}-${ni}` })}
        ${C.field("Penalty", C.input(`p${b}-${ni}`, { value: "0", mono: true }), { for: `p${b}-${ni}`, hint: "0: your default for every question (Settings → Question defaults)." })}
        ${C.field("Next", C.select(`n${b}-${ni}`, nextOptions(b), { value: nextVal === null || nextVal === undefined ? "stop" : `${nextVal + 1}` }), { for: `n${b}-${ni}` })}</div>
        ${C.field("Answer note", C.input(`an${b}-${ni}`, { value: note, mono: true }), { for: `an${b}-${ni}`, hint: `STACK's label for where an answer ended up; question tests check it.${note === auto ? " Automatic: leave it, or clear it to go back to automatic." : ""}` })}
        <div class="field"><span class="label">Feedback${fbLang.sum ? ` <span class="muted small">· ${esc(fbLang.sum)}</span>` : ""}</span>${fb ? C.code(fb.includes("[[lang") ? C.oneLang(fb, lang) : fb, { label: `Feedback if ${b}, node ${ni + 1}`, key: `fb${b}${ni}` }) : `<div class="code muted" role="textbox" aria-label="Feedback if ${b}, node ${ni + 1}" contenteditable="true"></div>`}${missingWarn(fbLang.missing)}</div></div>`;
    }).join("")}</div></div>` : "";
  const style = String(prt.feedbackstyle ?? "1");
  return `<div class="grid-form">${C.field("Question value", C.input(`prt-val`, { value: prt.value || "1", mono: true }), { for: "prt-val" })}${C.field("Auto-simplify", C.select("prt-simp", ["Yes", "No"], { value: prt.autosimplify === "0" ? "No" : "Yes" }), { for: "prt-simp" })}${C.field("Feedback style", C.select("prt-style", FEEDBACK_STYLES, { value: style }), { for: "prt-style" })}</div>
    ${prt.feedbackvariables ? `<details class="fold fold--boxed"><summary>Feedback variables <span class="fold__sum">${lines(prt.feedbackvariables)} lines · calculations made from the student's answer before the tests</span></summary><div class="fold__body">${C.code(prt.feedbackvariables, { label: "Feedback variables" })}</div></details>` : ""}
    <div class="stack-s"><div class="spread"><span class="label">The tree</span><span class="muted small">Click a node to open it. T: solid green, F: dashed red, each with the score change it makes. Beside each node: its description, or its answer test if it has none.</span></div>${C.prtTree(shownNodes, open, { input: inputName })}</div>
    ${lostWarn}${warn}
    <div class="table-wrap"><table class="dtable dtable--nodes"><caption class="sr-only">Nodes of ${esc(prt.name)}</caption><thead><tr><th scope="col">#</th><th scope="col">Description</th><th scope="col">Answer test</th><th scope="col">SAns</th><th scope="col">TAns</th><th scope="col">If true</th><th scope="col">If false</th><th scope="col">Feedback</th></tr></thead><tbody>${rows}</tbody></table></div>
    ${nodeForm}
    <div class="spread"><div class="row-s">${C.btn("Add node", { size: "sm", icon: "plus", act: "toast", arg: "Added a node: a copy of the last node's comparison, not connected yet (hatched in the tree until a Next points to it)." })}${C.btn("Add a tree", { kind: "quiet", size: "sm", icon: "plus", act: "toast", arg: `Added prt${(o.treeCount || 1) + 1} with one empty node, and its [[feedback:prt${(o.treeCount || 1) + 1}]] tag at the end of Specific feedback.` })}${aiBtn(`Potential response tree: ${prt.name}`)}</div>${C.btn("Delete this tree…", { kind: "quiet", size: "sm", act: "toast", arg: `Delete ${prt.name}? Its [[feedback:${prt.name}]] tag stays in the question text until you remove it.` })}</div>`;
}

function inputSection(item) {
  const name = item.label.slice(6);
  const keys = item.keys.filter(([k]) => !NOT_SHOWN.includes(k));
  // STACK keeps "hide the answer" among the extra options: shown there, as STACK's own word.
  const hide = item.keys.some(([k, v]) => k === "HIDEANSWER" && /^(1|yes|true)$/i.test(String(v)));
  if (hide && !keys.some(([k]) => k === "OPTIONS")) keys.push(["OPTIONS", ""]);
  return `<div class="grid-form">${keys.map(([k, v]) => {
    const id = `in-${name}-${k}`;
    const label = INPUT_LABELS[k] || k;
    // A stored value the list doesn't know is still shown as itself, never as the first choice.
    const choose = (list) => C.select(id, list.some(([x]) => x === String(v)) ? list : [...list, [String(v), String(v)]], { value: String(v) });
    const control = k === "TYPE" ? choose(INPUT_TYPES)
      : k === "SHOWVALIDATION" ? choose(SHOW_VALIDATION)
        : k === "INSERTSTARS" ? choose(INSERT_STARS)
          : k === "SYNTAXATTRIBUTE" ? choose([["0", "Value"], ["1", "Placeholder"]])
            : /^(STRICTSYNTAX|FORBIDFLOAT|REQUIRELOWESTTERMS|CHECKANSWERTYPE|MUSTVERIFY)$/.test(k) ? choose(YES_NO)
              : k === "OPTIONS" ? C.input(id, { value: [v, hide ? "hideanswer" : ""].filter(Boolean).join(", "), mono: true })
                : C.input(id, { value: v, mono: true });
    return C.field(label, control, { for: id, hint: k === "OPTIONS" && hide ? "hideanswer: students aren't shown the model answer." : k === "TANS" && !v ? "a variable from the question variables, e.g. ta" : "" });
  }).join("")}</div><div class="row-s">${C.btn("Add a setting", { kind: "quiet", size: "sm", icon: "plus", act: "toast", arg: "Settings not written yet are offered here, each with STACK's default as help." })}${aiBtn(`Input: ${name}`)}</div>`;
}

/* A question test's expected outcome, worked out as the pipeline does (agents/prt_qtest_format.py):
   the node and branch it ends at give its mark and answer note; penalty is always 0. */
function expectations(q, prts, st) {
  return q.expects.map((e) => {
    const prt = prts.find((p) => p.name === e.prt_name);
    const node = prt ? prt.nodes[e.node_index] : null;
    let score = e.score ?? (node ? (e.branch === "T" ? node.truescore ?? "1" : node.falsescore ?? "0") : "");
    const note = node ? ((e.branch === "T" ? node.trueanswernote : node.falseanswernote) || `${e.prt_name}-${e.node_index + 1}-${e.branch}`) : "";
    const hit = st === "disagree" && prt && prt === prts[0] && e.node_index === partialNode(prt) && e.branch === "T";
    return { e, prt, score: score === "" ? "" : String(+score), note, got: hit ? changedScore(prt) : null };
  });
}
/* The "tests disagree" state's one failing test, for the banner, Problems and the Add to bank dialog. */
function disagreeing(sample) {
  const prts = sample.fields.filter((f) => f.prt).map((f) => f.prt);
  const tests = sample.fields.filter((f) => f.qtest);
  for (let i = 0; i < tests.length; i++) {
    const hit = expectations(tests[i].qtest, prts, "disagree").find((x) => x.got);
    if (hit) return { n: i + 1, expected: hit.score, got: hit.got };
  }
  return null;
}

function testsSection(sample, st) {
  const tests = sample.fields.filter((f) => f.qtest);
  const prts = sample.fields.filter((f) => f.prt).map((f) => f.prt);
  const openT = M.editorOpenTest;
  const rows = tests.map((t, i) => {
    const q = t.qtest;
    const res = sample.tests.cases[i];
    const exp = expectations(q, prts, st);
    const bad = exp.find((x) => x.got);
    const got = bad ? `<span class="bad">${icon("x")} got ${bad.got}</span>` : res && res.passed ? `<span class="ok">${icon("check")}</span> as expected` : `<span class="muted">not run</span>`;
    const isOpen = openT === i;
    const row = `<tr class="${isOpen ? "is-open" : ""}"><td><button type="button" class="row-btn" data-act="open-test" data-arg="${i}" aria-expanded="${isOpen}" aria-label="Test ${i + 1}: open it to change, copy or delete">${i + 1}</button></td><td class="wrap wrap--short">${esc(q.description || "")}</td><td class="wrap wrap--typed">${q.inputs.map(([n, v]) => `<code>${esc(n)} = ${esc(v)}</code>`).join("<br>")}</td>
      <td class="wrap wrap--exp">${exp.map(({ e, score, note }) => `${esc(e.prt_name)}: ${score}<br><span class="muted">ends at node ${e.node_index + 1}, ${e.branch === "T" ? "true" : "false"}</span>${M.techNames ? ` <span class="tech">${esc(note)}</span>` : ""}`).join("<br>")}</td><td>${got}</td></tr>`;
    return isOpen ? row + `<tr class="test-form-row"><td colspan="5">${testForm(q, prts, sample, i, st)}</td></tr>` : row;
  }).join("");
  const newForm = openT === "new" ? testForm({ description: "", inputs: sample.fields.filter((f) => f.keys).map((f) => [f.label.slice(6), ""]), expects: prts.map((p) => ({ prt_name: p.name, node_index: 0, branch: "T" })) }, prts, sample, "new", st) : "";
  // The shortcut Moodle offers: one test where each answer box gets its model answer (no maths invented).
  const tans = sample.fields.filter((f) => f.keys).map((f) => `${f.label.slice(6)} = ${(f.keys.find(([k]) => k === "TANS") || [])[1] || ""}`).join(", ");
  return `<p class="hint">Answers STACK tries every time, with the mark each should get. Penalty 0 on every test: your default. Click a test's number to change, copy or delete it.</p>
    <div class="table-wrap"><table class="dtable dtable--tests"><caption class="sr-only">Question tests</caption><thead><tr><th scope="col">#</th><th scope="col">Description</th><th scope="col">Typed</th><th scope="col">Expected</th><th scope="col">Last check</th></tr></thead><tbody>${rows}</tbody></table></div>
    ${newForm}
    <div class="row-s">${C.btn("Add a question test", { kind: "quiet", size: "sm", icon: "plus", act: "open-test", arg: "new" })}${C.btn("Add a test: the model answer gets full marks", { kind: "quiet", size: "sm", icon: "plus", act: "toast", arg: `Added test ${tests.length + 1}: ${tans}, expected to get full marks. STACK runs it at the next check.` })}${aiBtn("Question tests")}</div>`;
}
/* One question test, opened: what each answer box gets, and where each tree should end (its mark
   and answer note follow from that, as the pipeline works them out; penalty stays 0). */
function testForm(q, prts, sample, i, st) {
  const key = i === "new" ? "new" : i + 1;
  const ends = (p) => p.nodes.flatMap((_, k) => [[`${k}T`, `node ${k + 1}, true`], [`${k}F`, `node ${k + 1}, false`]]);
  const exp = expectations(q, prts, st);
  return `<div class="test-form" role="group" aria-label="${i === "new" ? "New question test" : `Question test ${i + 1}`}">
    <div class="spread"><h3 class="t-h3">${i === "new" ? "New question test" : `Test ${i + 1}`}</h3>${i === "new" ? "" : `<div class="row-s">${C.btn("Copy", { kind: "quiet", size: "sm", act: "toast", arg: `Copied test ${i + 1} as test ${sample.fields.filter((f) => f.qtest).length + 1}: change what it types.` })}${C.btn("Delete this test…", { kind: "quiet", size: "sm", icon: "trash", act: "toast", arg: `Delete test ${i + 1}? It stops being run; the question itself doesn't change.` })}</div>`}</div>
    <div class="grid-form">${C.field("Description", C.input(`qt-${key}-desc`, { value: q.description || "" }), { for: `qt-${key}-desc`, optional: true })}
      ${q.inputs.map(([n, v]) => C.field(`What ${n} gets`, C.input(`qt-${key}-${n}`, { value: v, mono: true }), { for: `qt-${key}-${n}`, hint: "typed as a student would, or a question variable" })).join("")}</div>
    <div class="grid-form">${exp.map(({ e, prt, score, note }) => prt ? `${C.field(`Tree ${e.prt_name} should end at`, C.select(`qt-${key}-${e.prt_name}`, ends(prt), { value: `${e.node_index}${e.branch}` }), { for: `qt-${key}-${e.prt_name}`, hint: `Mark ${score || "0"} and penalty 0, from where it ends.${M.techNames ? ` Answer note: <span class="tech">${esc(note)}</span>.` : ""}` })}` : "").join("")}</div>
    <div>${C.btn("Done", { size: "sm", act: "open-test", arg: i === "new" ? "new" : i })}</div></div>`;
}

function sectionsFor(id, sample, st) {
  const q = MK.q(id) || { title: "", cat: M.form.edCat || MK.startCategory(), idn: "", tags: [] };
  const blank = !sample;
  const qt = section(sample, "QUESTIONTEXT"), qv = section(sample, "QUESTIONVARIABLES"), gf = section(sample, "GENERALFEEDBACK"), qn = section(sample, "QUESTIONNOTE");
  const qLangs = questionLangs(sample);
  const lang = qLangs.includes(M.form.edLang) ? M.form.edLang : qLangs.includes("en") ? "en" : qLangs[0] || "en";
  const e1Problem = id === "u0908";
  const errLine = st === "notbuild" ? 5 : 0;
  const varsBody = st === "notbuild" && qv ? qv.body.replace("q1: ev(u1/sqrt(u1 . u1), simp);", "q1: ev(u1/sqrt(u1 . u1), simp;") : qv ? qv.body : "";
  const answerBoxes = qt ? (qt.body.match(/\[\[input:/g) || []).length : 0;
  const qtLang = langNote(qt && qt.body, qLangs, lang), gfLang = langNote(gf && gf.body, qLangs, lang), qnLang = langNote(qn && qn.body, qLangs, lang);
  const sumWithLang = (note, rest) => [note.sum, rest].filter(Boolean).join(" · ");
  const tags = q.tags || [];
  const opts = blank ? { ...STACK_DEFAULT_OPTIONS } : FILE_OPTIONS[id] || STACK_DEFAULT_OPTIONS;
  // From the book: the answer goes into General feedback only when the author presses the card's button.
  const bookGf = blank && M.fromBook && M.form.bookAnswerInGf && MK.bookAnswerText ? MK.bookAnswerText(M.fromBook) : "";
  const blankText = `${M.fromBook && MK.bookExerciseText ? `${MK.bookExerciseText(M.fromBook)}\n` : ""}[[input:ans1]] [[validation:ans1]]`;
  const secs = [
    ["general", "General", "name, category and default mark", `${q.cat ? esc(q.cat) : "no category yet"} · ${blank ? "no name yet" : esc(q.title)}`, `<div class="grid-form">
      ${C.field("Category", blank ? C.select("ed-cat", MK.categoryOptions(q.cat), { value: q.cat, act: "ed-cat" }) : C.select("ed-cat", MK.data.categories[M.bankId], { value: q.cat }), { for: "ed-cat", hint: MK.inMoodle(q) && !blank ? "This question is in Moodle: moving it to another category makes a new Moodle question. You'll be asked first." : blank && !q.cat ? (M.fromBook ? "No question on this exercise's topic is in your bank yet: choose its category." : "Choose where it goes in your bank.") : "" })}
      ${C.field("Question name", C.input("ed-name", blank ? { model: "edBlankName", placeholder: "A name colleagues will recognise" } : { value: q.title, placeholder: "A name colleagues will recognise" }), { for: "ed-name", hint: MK.inMoodle(q) && !blank ? "Renaming keeps it the same question in Moodle: the new name arrives at the next send." : "" })}
      ${C.field("Default mark", C.input("ed-mark", { value: "1", mono: true }), { for: "ed-mark" })}
      ${C.field("ID number", C.input("ed-idn", { value: q.idn || "", mono: true }), { for: "ed-idn", optional: true })}</div>`],
    ["vars", "Question variables", "random values and calculations, in Maxima (STACK's algebra language)", blank ? "empty" : `${lines(varsBody)} lines`, blank ? C.code("", { label: "Question variables" }) : `${C.code(varsBody, { label: "Question variables", errorLine: errLine })}${st === "notbuild" ? `<p class="field-error" role="alert">${icon("alert")}<span>Line 5: ${esc(MK.samples.errors.u0908Edit.message)}</span></p>` : ""}${aiBtn("Question variables")}`, st === "notbuild" ? "problem" : ""],
    ["text", "Question text", "what students see", blank ? (M.fromBook ? "the exercise's text, from the book, and answer box ans1" : "answer box ans1, nothing else yet") : sumWithLang(qtLang, `${answerBoxes} answer box${answerBoxes === 1 ? "" : "es"}`), blank
      ? `<div class="code no-mathjax" role="textbox" aria-multiline="true" aria-label="Question text" contenteditable="true" data-blank-field="text">${esc(blankText)}</div><p class="hint">Moodle's new question starts like this: one answer box, ans1, and one tree, prt1, below. Typing <code>[[input:ans2]]</code> adds another answer box, and <code>[[feedback:prt2]]</code> in Specific feedback another tree.</p>${aiBtn("Question text")}`
      : `<div class="spread"><span class="muted small no-mathjax">Colours: <span class="t-block">[[blocks]]</span>, <span class="t-cas">{@CAS@}</span>, <span class="t-tex">\\( maths \\)</span>, <span class="t-html">&lt;html&gt;</span></span>${qtLang.sum ? `<span class="muted small">${esc(qtLang.sum)}</span>` : ""}</div>${C.code(qt.body.includes("[[lang") ? C.oneLang(qt.body, lang) : qt.body, { label: "Question text" })}${missingWarn(qtLang.missing)}${aiBtn("Question text")}`],
    ["specific", "Specific feedback", "where each tree's feedback appears", blank ? "prt1's feedback, here" : "each tree's feedback sits beside its answer box", blank
      ? `${C.code("[[feedback:prt1]]", { label: "Specific feedback" })}<p class="hint">Each tree's feedback appears where its <code>[[feedback:…]]</code> tag is: here, or in the question text beside its answer box.</p>`
      : `<p class="hint">Empty: the question text already places each tree's feedback with <code>[[feedback:…]]</code> beside its answer box. A tree whose tag is in neither place would lose its feedback.</p>${C.code("", { label: "Specific feedback" })}${aiBtn("Specific feedback")}`],
    ["general-fb", "General feedback", "the worked solution students see after answering", blank ? (bookGf ? "the book's answer" : "empty") : (gf ? sumWithLang(gfLang, "worked solution") : "none"), blank && bookGf ? `${C.code(bookGf, { label: "General feedback" })}<p class="hint">The book's answer, put here from the card above. Students see it after answering: make it the worked solution you want them to read.</p>` : blank || !gf ? C.code("", { label: "General feedback" }) : `${C.code(gf.body.includes("[[lang") ? C.oneLang(gf.body, lang) : gf.body, { label: "General feedback" })}${missingWarn(gfLang.missing)}${aiBtn("General feedback")}`, e1Problem ? "problem" : ""],
    // STACK's teacher-only field: plan §3.5's description (what the question is meant to test).
    ["description", "Question description", "for teachers: what this question is meant to test; students never see it", "empty", `${C.code("", { label: "Question description" })}${C.draftFlag("guess", `This field is STACK's own <code>questiondescription</code>, used as the description plan §3.5 saves with each question: Claude's recommendation, not decided.${blank ? "" : " This question's file leaves it empty."}`, { line: true })}`],
    ["note", "Question note", "tells random variants apart; must differ between variants", blank ? "empty" : esc((qn ? qn.body : "").slice(0, 60)), blank || !qn ? C.code("", { label: "Question note" }) : `${C.code(qn.body.includes("[[lang") ? C.oneLang(qn.body, lang) : qn.body, { label: "Question note" })}${missingWarn(qnLang.missing)}${aiBtn("Question note")}`, e1Problem ? "problem" : ""],
  ];
  const inputs = sample ? sample.fields.filter((f) => f.keys) : [BLANK_INPUT];
  inputs.forEach((f) => secs.push([`in-${f.label.slice(6)}`, `Input: ${f.label.slice(6)}`, "an answer box", `${esc((INPUT_TYPES.find(([t]) => t === ((f.keys.find(([k]) => k === "TYPE") || [])[1])) || [, ""])[1])} · model answer ${esc((f.keys.find(([k]) => k === "TANS") || [])[1] || "not set yet")}`, inputSection(f)]));
  const trees = sample ? sample.fields.filter((f) => f.prt) : [BLANK_PRT];
  trees.forEach((f) => {
    const prt = blank ? f.prt : prtOf(id, f);
    const k = blank ? 0 : undescribed(prt);
    const fbLangs = langsIn(prt.nodes.map((n) => `${n.truefeedback || ""}${n.falsefeedback || ""}`).join(""));
    // A node without a description is a warning, not a problem: no flag on the section, nothing in Problems.
    secs.push([`prt-${prt.name}`, `Potential response tree: ${prt.name}`, "how an answer is marked: a chain of tests, each true or false", `${fbLangs.length ? `feedback ${fbLangs.join(" · ")}, showing ${lang} · ` : ""}${prt.nodes.length} node${prt.nodes.length === 1 ? "" : "s"} · question value ${prt.value || 1}${k ? ` · ${k} without a description` : ""}`, prtSection({ ...f, prt }, { st, lang, qLangs, blank, treeCount: trees.length }), st === "disagree" && f === trees[0] ? "changed" : ""]);
  });
  secs.push(["options", "Options", "question-wide settings and the standard feedback", optionsSummary(opts), optionsSection(opts, qLangs)]);
  secs.push(["tries", "Multiple tries", "penalty and hints", "Penalty 0", `<div class="grid-form">${C.field("Penalty for each incorrect try", C.input("tr-pen", { value: "0", mono: true }), { for: "tr-pen", hint: "0 on every question: your default (Settings → Question defaults)." })}</div>${!blank ? C.note(`House rule shown: the reference file says ${esc(sample.sourcePenalty)}. The real app would offer to convert it, never silently.`) : ""}<p class="hint">Hints: none.</p>`]);
  secs.push(["tags", "Tags", "for finding questions", tags.length ? tags.map(esc).join(" · ") : "none", `${C.input("tags", { value: tags.join(", "), label: "Tags", placeholder: "Words to find it by, separated by commas" })}`]);
  if (sample) {
    const d = st === "disagree" ? disagreeing(sample) : null;
    secs.push(["tests", `Question tests (${sample.fields.filter((f) => f.qtest).length})`, "answers STACK tries every time, with the mark each should get", d ? `1 got a different mark than expected: test ${d.n}` : `${sample.tests.cases.filter((c) => c.passed).length} of ${sample.tests.cases.length} as expected at the last check`, testsSection(sample, st), st === "disagree" ? "problem" : ""]);
  }
  secs.push(["deployed", "Deployed variants", "the fixed random variants students get, if any", "none: each student gets a random variant", `<p class="hint">None. STACK picks a random variant for each student. ${C.link("Choose variants to deploy", "#", { act: "toast", arg: "Deploying variants: a later version of this editor." })}</p>`]);
  return secs;
}

/* The Options section: Moodle's options in Moodle's order, each filled from the file. */
const OPTION_LISTS = {
  decimals: [[".", ". (point)"], [",", ", (comma)"]],
  sci: [["*10", "×10ⁿ"], ["E", "E notation"]],
  mult: [["dot", "Dot"], ["cross", "Cross"], ["onum", "Only for numbers"], ["none", "None"]],
  complexno: [["i", "i"], ["j", "j"], ["symi", "symi"], ["symj", "symj"]],
  inversetrig: [["cos-1", "cos⁻¹(x)"], ["acos", "acos(x)"], ["arccos", "arccos(x)"], ["arccos-arcosh", "arccos(x), arcosh(x)"]],
  logic: [["lang", "Words (and, or)"], ["symbol", "Symbols (∧, ∨)"]],
  parens: [["[", "[ ]"], ["(", "( )"], ["{", "{ }"], ["", "none"], ["|", "| |"]],
};
const optLabel = (list, v) => (list.find(([x]) => x === v) || [v, v])[1];
function optionsSummary(o) {
  return `${o.defaults ? "STACK's defaults · " : ""}Simplify: ${o.simplify === "1" ? "yes" : "no"} · Assume positive: ${o.assumepos === "1" ? "yes" : "no"} · Matrix ${optLabel(OPTION_LISTS.parens, o.parens)}${o.feedbackLang ? ` · standard feedback ${LANG_NAMES[o.feedbackLang] || o.feedbackLang} only` : ""}`;
}
function optionsSection(o, qLangs) {
  const sel = (id, name, list, v) => C.field(name, C.select(id, list.some(([x]) => x === v) ? list : [...list, [v, v]], { value: v }), { for: id });
  // The standard feedback: its real text; a text in one language when the question has more is flagged.
  const fbOne = o.feedbackLang && qLangs.length > 1 && !qLangs.every((c) => c === o.feedbackLang);
  const others = qLangs.filter((c) => c !== o.feedbackLang).map((c) => LANG_NAMES[c] || c).join(" or ");
  const fbText = (key, name) => `<div class="field"><span class="label">${name}</span>${o.defaults ? `<p class="small muted">Not set in the file: STACK's standard text.</p>` : C.code(o[key], { label: name })}</div>`;
  return `<div class="grid-form">
      ${sel("op-simp", "Question-level simplify", YES_NO, o.simplify)}${sel("op-pos", "Assume positive", YES_NO, o.assumepos)}${sel("op-real", "Assume real", YES_NO, o.assumereal)}</div>
    <details class="fold fold--boxed" ${fbOne ? "open" : ""}><summary>Standard feedback <span class="fold__sum">${o.defaults ? "STACK's standard texts" : `${o.feedbackLang ? `${esc(LANG_NAMES[o.feedbackLang] || o.feedbackLang)} only · ` : ""}what students see above a tree's own feedback`}</span></summary><div class="fold__body stack-s">
      ${fbOne ? `<p class="field-warn">${icon("alert")}<span>Only in ${esc(LANG_NAMES[o.feedbackLang] || o.feedbackLang)}, while the question is in ${qLangs.map((c) => LANG_NAMES[c] || c).join(" and ")}: students reading in ${esc(others)} see these words in ${esc(LANG_NAMES[o.feedbackLang] || o.feedbackLang)}.</span></p>` : ""}
      ${fbText("correct", "Standard feedback for correct")}${fbText("partial", "Standard feedback for partially correct")}${fbText("incorrect", "Standard feedback for incorrect")}</div></details>
    <div class="grid-form">
      ${sel("op-dec", "Decimal separator", OPTION_LISTS.decimals, o.decimals)}${sel("op-sci", "Scientific notation", OPTION_LISTS.sci, o.sci)}${sel("op-mult", "Multiplication sign", OPTION_LISTS.mult, o.mult)}
      ${sel("op-sqrt", "Surd for square root", YES_NO, o.sqrt)}${sel("op-i", "Square root of −1", OPTION_LISTS.complexno, o.complexno)}${sel("op-trig", "Inverse trigonometric functions", OPTION_LISTS.inversetrig, o.inversetrig)}
      ${sel("op-logic", "Logic symbols", OPTION_LISTS.logic, o.logic)}${sel("op-parens", "Matrix parentheses", OPTION_LISTS.parens, o.parens)}</div>
    ${o.defaults ? `<p class="hint">The file sets none of these, so STACK's defaults apply; saving writes them out, as the bank keeps every question in full.</p>` : ""}`;
}

/* Layout (Michele, 2026-10-05): "split" = preview above, chat below, on the right (the default);
   "three" = three columns, for a wide screen; "drawer" = the chat slides over from the right when
   called. Any pane can open in its own window (in the product a real window, kept in step with
   this one; in the mockup it is shown as moved). */
M.edLayout = ["split", "three", "drawer"].includes(MK.store.get("edLayout", "split")) ? MK.store.get("edLayout", "split") : "split";
M.edChat = M.edLayout === "drawer" ? "closed" : "open";
M.popped = { preview: false, chat: false };
const LAYOUTS = [["split", "Preview and chat on the right"], ["three", "Three columns (wide screens)"], ["drawer", "Chat as a drawer"]];

function preview(id, sample, st) {
  // A blank question: nothing to show, or (from the book) the exercise's text it starts with.
  const startText = !sample && M.fromBook && MK.bookExerciseText ? MK.bookExerciseText(M.fromBook) : "";
  if (!sample) return `<section class="preview-frame${startText ? " light-island" : ""}"><div class="preview-frame__bar"><span class="eyebrow">Preview · follows your edits</span>${C.btn("Hide", { kind: "quiet", size: "sm", icon: "eye", act: "hide-preview", label: "Hide the preview", focusKey: "preview-hide" })}</div><div class="preview-frame__body">${startText
    ? `<div class="que book-text">${startText}</div><p class="muted small">Its answer box, ans1, shows here once STACK has built the question.</p>`
    : `<p class="muted">Nothing to show yet. Start with the question text, or ask the AI author for a first draft.</p>`}</div></section>`;
  const key = sampleKeyFor(id);
  const banner = st === "notbuild" ? `<p class="stack-validation stack-validation--bad small" role="status">Showing your last edit that built. STACK can't read the question variables right now.</p>` : st === "offline" ? `<p class="stack-validation small">Showing your last check. The preview updates when you're back online.</p>` : "";
  return C.preview(key, { pk: `${key}:editor`, title: "Preview · follows your edits", banner, dim: st === "notbuild" || st === "checking", readOnly: st === "readonly", hideAct: "hide-preview", popAct: "ed-pop" });
}

/* The editor's header height, kept in --ed-head-h as the header changes size. */
let headObserver = null;
function watchHead() {
  const h = document.querySelector(".editor-head");
  if (headObserver) headObserver.disconnect();
  if (!h) return;
  const set = () => document.documentElement.style.setProperty("--ed-head-h", `${h.offsetHeight}px`);
  set();
  if (window.ResizeObserver) { headObserver = new ResizeObserver(set); headObserver.observe(h); }
}
MK.SCREENS.editor = {
  title: "Edit by hand",
  states: [["normal", "Normal"], ["notbuild", "Doesn't build"], ["checking", "Checking with STACK"], ["disagree", "Tests disagree"], ["readonly", "AI is writing it"], ["offline", "Offline"], ["savefail", "Save refused"], ["blank", "Blank (write it myself)"], ["mixing", "Ask the AI author"]],
  render() {
    let id = M.editorId;
    let st = MK.state("editor");
    if (id === "blank" && st === "normal") st = "blank";
    if (st === "blank") id = "blank";
    if (!(id in EDITABLE)) {
      const q = MK.q(id);
      return `<div class="page page--narrow"><a class="back-link" href="#q-${esc(id)}">${icon("chev-left")}Done editing</a><h1 class="t-h1">Edit by hand</h1>${C.empty("The mockup has the full editor for three questions.", `Open ${C.link("Bilinearity Orthonormal basis", "#edit-u0908")} (a matrix answer with a 5-node tree), ${C.link("Determine a cartesian equation of the plane", "#edit-u0702")} (two trees), or start ${C.link("a blank question", "#edit-blank")}.`)}${q ? "" : ""}</div>`;
    }
    const sample = id === "blank" ? null : MK.samples[sampleKeyFor(id)];
    const q = MK.q(id) || null;
    M.edShownId = id; // what "Ask the AI author about this" belongs to
    const dis = st === "disagree" ? disagreeing(sample) : null;
    // One language switch for the whole form, offering the languages the question's texts use.
    const qLangs = questionLangs(sample);
    const lang = qLangs.includes(M.form.edLang) ? M.form.edLang : qLangs.includes("en") ? "en" : qLangs[0] || "en";
    const langSwitch = qLangs.length > 1 ? `<span class="row-s"><span class="muted small ed-lang-label" id="ed-lang-label">Language shown</span><span class="lang-switch" role="group" aria-labelledby="ed-lang-label">${qLangs.map((l) => `<button type="button" aria-pressed="${lang === l}" data-act="ed-lang" data-arg="${l}">${l}</button>`).join("")}</span></span>` : "";
    // A new question: Save draft waits for a first real edit (the name alone isn't one), then for a
    // name (plan §3.3: no draft until you keep one). One opened from "Start working on this" on a
    // request already has its draft: the request made it.
    const fromRequest = st === "blank" && M.claimed.r14 && !M.fromBook;
    if (fromRequest && M.form.edBlankName === undefined) M.form.edBlankName = "Factorise a monic quadratic (randomised)";
    const unsaved = st === "blank" ? 0 : M.savedDrafts[id] ? 0 : st === "disagree" ? 3 : M.editorUnsaved;
    const chip = st === "notbuild" ? `<span class="build-chip build-chip--bad">${icon("alert")}Doesn't build</span>`
      : st === "checking" ? `<span class="build-chip build-chip--busy"><span class="spinner" aria-hidden="true"></span>Testing…</span>`
        : st === "offline" ? `<span class="build-chip build-chip--busy">STACK isn't reachable</span>`
          : st === "blank" ? `<span class="build-chip build-chip--busy">Not checked yet</span>` : `<span class="build-chip build-chip--ok">${icon("check")}Builds</span>`;
    const problems = id === "u0908" || st === "notbuild" || st === "disagree" ? (st === "notbuild" ? 2 : st === "disagree" ? 2 : 1) : 0;
    const problemsBtn = problems ? `<div class="popover-anchor">${C.btn(`${problems} ${problems === 1 ? "problem" : "problems"}`, { size: "sm", icon: "alert", act: "toggle-menu", arg: "problems", expanded: M.openMenu === "problems", haspopup: "true" })}${MK.M.openMenu === "problems" ? `<div class="menu menu--right menu--problems" role="dialog" id="menu-problems" aria-label="Problems"><ul class="problems" style="list-style:none;margin:0;padding:0;border:0">
      ${st === "notbuild" ? `<li><span class="bad">${icon("alert")}</span><span class="grow small"><b>Question variables, line 5.</b> STACK says: <code>${esc(MK.samples.errors.u0908Edit.message)}</code></span>${C.btn("Go there", { size: "sm", act: "go-section", arg: "vars" })}</li>` : ""}
      ${st === "disagree" ? `<li><span class="bad">${icon("alert")}</span><span class="grow small"><b>Question tests:</b> test ${dis.n} expected ${dis.expected} and got ${dis.got}, after your change to a node's score.</span>${C.btn("Show", { size: "sm", act: "go-section", arg: "tests" })}</li>` : ""}
      ${id === "u0908" ? `<li><span class="bad">${icon("alert")}</span><span class="grow small"><b>General feedback and Question note</b> use e1, e2, e3, which the question variables never define, so students see the bare symbols.</span>${C.btn("Go there", { size: "sm", act: "go-section", arg: "general-fb" })}</li>` : ""}</ul></div>` : ""}</div>` : "";
    const title = st === "blank" ? (fromRequest ? "New: Factorise a monic quadratic (randomised)" : "New question") : id === "quad" && M.handNew ? `New: ${q.title}` : q.title;
    const flagged = q && q.draft && q.draft.by !== "you" && !M.continued[id];
    // Just added from here: the badge says so, as the question's page does (not "not saved yet").
    const badge = st !== "blank" && M.handAdded[id] && !unsaved ? C.badge(`In your bank · v${(q.v || 0) + 1}`, "success")
      : st === "blank" && M.savedDrafts.blank ? C.badge("Draft · saved just now", "draft") : fromRequest ? C.badge("Draft · started from the request", "draft")
        : st === "blank" || (id === "quad" && M.handNew && !M.savedDrafts.quad) ? C.badge("New · not saved yet", "unsaved") : M.savedDrafts[id] ? C.badge("Draft · saved just now", "draft") : unsaved ? C.badge("Your edit · not saved yet", "unsaved") : C.badge(`Editing version ${q.v}`, "draft");
    const blankReason = st === "blank" ? blankSaveReason() : "";
    const primarySave = unsaved > 0 || (st === "blank" && !blankReason);
    const checking = st === "checking";
    const readOnly = st === "readonly";
    const saveReason = readOnly ? "Save when the AI author is done" : st === "offline" ? "Save waits for the connection" : "";
    const head = `<div class="editor-head"><div class="editor-head__row">
        <div class="row">${C.back(st === "blank" ? "#new" : `#q-${id}`, st === "blank" ? "New question" : q.title, { verb: "Done editing", act: "done-editing" })}<h1 class="t-h2">${esc(title)}</h1>${badge}</div>
        <div class="row-s">${chip}${problemsBtn}</div></div>
      <div class="editor-head__row"><div class="row-s">${langSwitch}${C.btn("Undo", { kind: "quiet", size: "sm", icon: "undo", act: "toast", arg: "Undone: Node 3 › If true › Score.", disabled: !unsaved, cls: "ed-undo", title: "Undo" })}${C.btn("Redo", { kind: "quiet", size: "sm", icon: "redo", disabled: true, cls: "ed-undo", title: "Redo" })}${unsaved ? `<span class="muted small">${unsaved} changes since last save</span>${C.btn("All back to last save", { kind: "quiet", size: "sm", act: "toast", arg: "Every section is back to the last save." })}` : ""}</div>
        <div class="btn-group">${M.previewHidden ? C.btn("Show preview", { size: "sm", icon: "eye", act: "show-preview", focusKey: "preview-show" }) : ""}${M.hasAiKey && !(st === "mixing" || M.edChat === "open") ? C.btn("Ask the AI author…", { size: "sm", icon: "spark", act: "ed-chat-open", focusKey: "chat-open" }) : ""}
          <div class="popover-anchor">${C.btn("Layout", { size: "sm", kind: "quiet", icon: "layout", act: "toggle-menu", arg: "ed-layout", expanded: M.openMenu === "ed-layout", haspopup: "menu" })}${C.menu("ed-layout", [...LAYOUTS.map(([v, t]) => ({ text: t, act: "ed-layout", arg: v, checked: M.edLayout === v })), "sep", { text: "Open the preview in its own window", icon: "external", act: "ed-pop", arg: "preview" }, { text: "Open the chat in its own window", icon: "external", act: "ed-pop", arg: "chat" }], { right: true })}</div>
          ${C.btn(checking ? `Running ${sample ? sample.tests.cases.length : 0} question tests…` : "Check with STACK", { size: "sm", loading: checking, act: "ed-check", disabled: checking || readOnly || st === "offline" || st === "blank", reason: st === "blank" ? "Write the question first" : "", title: "Builds the question and runs its question tests. No AI, never charged." })}
          <span class="ed-save-slot">${st === "blank" ? blankSaveBtn() : C.btn("Save draft", { size: "sm", kind: primarySave && !saveReason ? "primary" : "secondary", act: "ed-save", disabled: !!saveReason || !unsaved, reason: saveReason, title: "Save draft (Ctrl+S)", focusKey: "ed-save" })}</span>
          ${C.btn("Add to bank", { size: "sm", kind: !primarySave && !saveReason && st !== "blank" ? "primary" : "secondary", act: "dialog", arg: st === "blank" ? "add-hand-blank" : "add-to-bank", disabled: readOnly || st === "notbuild", reason: st === "notbuild" ? "Fix what doesn't build first" : "" })}</div></div>
      ${flagged ? `<div class="flag-strip">${icon("flag")}<span class="grow" title="Anna has been working on this since Tuesday. Your edits stay yours until you save; saving asks which draft."><b>Anna has been working on this since Tuesday.</b> Your edits stay yours until you save; saving asks which draft.</span>${C.btn("Ask Anna", { size: "sm", href: "https://github.com", external: true })}${C.btn("Continue anyway", { size: "sm", act: "continue-anyway", arg: id })}</div>` : ""}
      ${readOnly ? C.banner("info", "The assistant is writing this question. You can edit when it finishes.", C.btn("Stop", { kind: "stop", size: "sm", icon: "stop", act: "stop-run", focusKey: "card-stop" })) : ""}
      ${st === "offline" ? C.banner("warning", "You're offline. Your edits are kept on this computer; Save draft waits for the connection.") : ""}
      ${st === "savefail" ? C.banner("error", `<b>We couldn't save your draft: GitHub refused the change.</b> Your ${unsaved} edits are kept in this browser; nothing was lost.`, C.btn("Try again", { size: "sm", act: "ed-save" }), { alert: true }) : ""}
      ${st === "disagree" ? C.banner("error", `1 of ${sample.tests.cases.length} question tests got a different mark than expected: test ${dis.n} expected ${dis.expected} and got ${dis.got}.`, C.btn("Show", { size: "sm", act: "go-section", arg: "tests" }), { alert: true }) : ""}</div>`;
    const secs = sectionsFor(id, sample, st);
    const openKey = st === "notbuild" ? "vars" : st === "disagree" ? (M.editorOpenSection.forceTests ? "tests" : `prt-${(sample.fields.find((f) => f.prt) || { prt: {} }).prt.name}`) : st === "blank" ? "text" : M.editorOpenSection[id] === "prt" ? `prt-${(sample.fields.find((f) => f.prt) || { prt: {} }).prt.name}` : M.editorOpenSection[id];
    // A section the author opened or closed stays that way through a redraw (opening a node or a
    // question test redraws the form); the state's own section opens unless they closed it.
    const opened = (M.edOpen[`${id}:${st}`] = M.edOpen[`${id}:${st}`] || {});
    const isOpen = (key) => key === "tests" && st === "disagree" && M.editorOpenSection.forceTests || (key in opened ? opened[key] : key === openKey);
    const fromBookCard = st === "blank" && M.fromBook && MK.bookFormCard ? MK.bookFormCard() : "";
    const form = `${fromBookCard}<div class="ed-sections" data-open-for="${esc(`${id}:${st}`)}">${secs.map(([key, name, hint, summary, body, flag]) => `<details class="ed-sec" id="sec-${key}" ${isOpen(key) ? "open" : ""} data-sec="${key}">
      <summary><h2 class="ed-sec__title">${esc(name)}${flag === "problem" ? `<span class="bad" title="Has a problem">${icon("alert")}</span><span class="sr-only"> (has a problem)</span>` : ""}${flag === "changed" ? '<span class="changed-dot" title="Changed, not saved"></span><span class="sr-only"> (changed, not saved)</span>' : ""}</h2><span class="ed-sec__hint">${esc(hint)}</span><span class="fold__sum no-mathjax">${summary}</span></summary>
      <div class="ed-sec__body"${readOnly ? ' inert style="opacity:.6"' : ""}>${body}</div></details>`).join("")}</div>`;
    const shortcut = st === "blank" ? C.note(`Mockup shortcut, not part of the product: ${C.btn("Fill the form as if I had typed it", { size: "sm", act: "hand-fill" })} loads the reference question <code>quadratic_factoring.xml</code> into this blank form, so you can try Check with STACK, Save draft and Add to bank on a question written by hand.`, { always: true }) : "";
    const NOTE = C.note(`Sections in Moodle's order, each folded with a summary; question tests stay folded until opened (standing rule). The node table is the main way to read and edit a tree; the drawing is a picture of it (screen readers get the same as text). Section order and the inputs' labels are as best recalled: to check against a screenshot of Michele's Moodle form (UNVERIFIED). Content: ${sample ? `<code>${esc(sample.source)}</code>, verbatim${FILE_OPTIONS[id] ? "; Options and the standard feedback from the bank's own XML, which the reference file doesn't carry" : ""}` : "a blank question, as Moodle starts one"}. No reference question has node descriptions, so the drawing shows each node's answer test; the AI story's drafts carry the AI author's descriptions (illustrative, data.js).`);
    const chatIsOpen = st === "mixing" || M.edChat === "open";
    const intro = st === "mixing" ? `${C.msgAgent("planner", `<p>I'm looking at your current version of <b>${esc(title)}</b>, including the edits you haven't saved. Ask about the whole question or one section.</p>`)}` : "";
    const popped = (what) => `<section class="card popped-card" role="status">${icon("external")}<span class="grow small">The ${what} is open in its own window and follows your edits there.</span>${C.btn("Bring it back", { size: "sm", act: "ed-unpop", arg: what })}</section>`;
    const chat = M.popped.chat ? popped("chat") : C.assistant({
      who: "planner",
      inset: true,
      close: "ed-chat-close",
      extra: C.iconBtn("external", "Open the chat in its own window", { act: "ed-pop", arg: "chat" }),
      body: intro,
      composer: { key: "mix", looking: `${M.form.askSection && M.form.askSection.id === id ? M.form.askSection.what : "the whole question"} · ${st === "blank" ? "new, not saved yet" : unsaved ? "your unsaved edit" : `version ${q.v}`}` },
    });
    const chatBar = `<button type="button" class="ed-chat-bar" data-act="ed-chat-open" data-focus-key="chat-open">${icon("spark")}<span>Ask the AI author</span></button>`;
    const prev = M.previewHidden ? "" : M.popped.preview ? popped("preview") : preview(id, sample, st);
    const layout = M.edLayout;
    let grid;
    if (layout === "three") {
      grid = `<div class="editor editor--three"><div class="stack">${form}${NOTE}</div>
        ${prev ? `<div class="ed-col">${prev}</div>` : ""}<div class="ed-col ed-col--chat">${chatIsOpen ? chat : chatBar}</div></div>`;
    } else if (layout === "drawer") {
      grid = `<div class="${MK.cx("editor", !prev && "editor--solo")}"><div class="stack">${form}${NOTE}</div>${prev ? `<div class="editor__side">${prev}</div>` : ""}</div>
        <aside class="${MK.cx("ed-drawer", chatIsOpen && "is-open")}" aria-label="Chat with the AI author" ${chatIsOpen ? "" : "hidden"}>${chat}</aside>`;
    } else {
      grid = `<div class="editor"><div class="stack">${form}${NOTE}</div>
        <div class="editor__side ed-split">${prev ? `<div class="ed-split__preview">${prev}</div>` : ""}${chatIsOpen ? `<div class="${MK.cx("ed-split__chat", !prev && "ed-split__chat--full")}">${chat}</div>` : chatBar}</div></div>`;
    }
    // The drawer and the side panes start below this header, and focus scrolls clear of it
    // (styles.css scroll-padding); its height changes with its banners and when it wraps.
    setTimeout(watchHead, 0);
    return `${head}<div class="page"><div class="stack">${shortcut}
      ${grid}</div></div>`;
  },
};
MK.ACTIONS["hand-fill"] = () => { resetBlank(); if (MK.placeStory) MK.placeStory(); M.handNew = true; M.st.editor = "normal"; M.editorUnsaved = 6; M.editorOpenNode = 1; MK.go("edit-quad"); MK.toast("Filled in. Nothing is saved yet."); };
/* The AI author writing this question stops (the banner's Stop, the pill's, Ctrl+.): the form opens for editing. */
MK.ACTIONS["ed-ai-stop"] = () => { M.st.editor = "normal"; MK.toast("Stopped. Nothing more runs or is billed. What it wrote so far stays in the form.", { done: true }); };
MK.ACTIONS["open-node"] = (n) => { M.editorOpenNode = +n; };
/* A question test opened in the table (its number), or a new one ("new"); the same again closes it. */
MK.ACTIONS["open-test"] = (i) => { const v = i === "new" ? "new" : +i; M.editorOpenTest = M.editorOpenTest === v ? null : v; };
/* From the Add to bank dialog: back to the question tests, open, the failing one in view. */
MK.ACTIONS["dialog-tests"] = () => { M.dialog = null; MK.ACTIONS["go-section"]("tests"); };
MK.ACTIONS["hide-preview"] = () => { M.previewHidden = true; MK.store.set("previewHidden", true); setTimeout(() => document.querySelector('[data-focus-key="preview-show"]')?.focus(), 0); };
MK.ACTIONS["show-preview"] = () => { M.previewHidden = false; MK.store.set("previewHidden", false); setTimeout(() => document.querySelector('[data-focus-key="preview-hide"]')?.focus(), 0); };
MK.ACTIONS["ed-lang"] = (l) => { M.form.edLang = l; };
MK.ACTIONS["ed-layout"] = (v) => { M.edLayout = v; MK.store.set("edLayout", v); M.edChat = v === "drawer" ? "closed" : "open"; M.openMenu = null; MK.announce(LAYOUTS.find((l) => l[0] === v)[1]); };
MK.ACTIONS["ed-chat-open"] = () => { M.edChat = "open"; M.popped.chat = false; setTimeout(() => document.getElementById("composer-mix")?.focus(), 30); };
MK.ACTIONS["ed-chat-close"] = () => { M.edChat = "closed"; if (MK.state("editor") === "mixing") M.st.editor = "normal"; setTimeout(() => document.querySelector('[data-focus-key="chat-open"]')?.focus(), 30); };
MK.ACTIONS["ed-pop"] = (what) => { M.openMenu = null; M.popped[what] = true; if (what === "chat") M.edChat = "open"; MK.toast(`The ${what} opens in its own window: put it on your other screen. It stays in step with this one, and closing it brings it back here.`); };
MK.ACTIONS["ed-unpop"] = (what) => { M.popped[what] = false; };
M.edOpen = {};
/* Remember each section the author opens or closes (toggle doesn't bubble, so it is caught on the way down). */
document.addEventListener("toggle", (e) => {
  const d = e.target;
  if (!d.matches || !d.matches("details.ed-sec")) return;
  const owner = d.closest("[data-open-for]");
  if (owner) (M.edOpen[owner.dataset.openFor] = M.edOpen[owner.dataset.openFor] || {})[d.dataset.sec] = d.open;
}, true);
MK.ACTIONS["go-section"] = (key) => {
  M.openMenu = null;
  if (key === "tests") M.editorOpenSection.forceTests = true;
  else M.editorOpenSection[M.editorId] = key;
  setTimeout(() => { const el = document.getElementById(`sec-${key}`); if (el) { el.open = true; el.scrollIntoView({ block: "start" }); el.querySelector("summary").focus(); } }, 30);
};
MK.ACTIONS["ask-section"] = (what) => { M.form.askSection = { id: M.edShownId, what }; M.st.editor = "mixing"; M.edChat = "open"; M.popped.chat = false; setTimeout(() => document.getElementById("composer-mix")?.focus(), 30); };
MK.ACTIONS["ed-check"] = () => {
  const before = MK.state("editor");
  if (M.editorId === "quad" && M.handNew) M.handChecked = true; // the hand road's "Check with STACK" step
  M.st.editor = "checking";
  MK.announce("Checking with STACK: building the question and running its question tests.");
  setTimeout(() => { M.st.editor = before === "checking" ? "normal" : before; const s = MK.samples[sampleKeyFor(M.editorId)]; MK.toast(`Checked with STACK: it builds, and ${s.tests.cases.filter((c) => c.passed).length} of ${s.tests.cases.length} question tests are as expected.`, { done: true }); MK.render(); }, 1500);
};
MK.ACTIONS["ed-save"] = () => {
  const id = M.editorId;
  const q = MK.q(id);
  if (MK.state("editor") === "blank") {
    const why = blankSaveReason();
    if (why) { MK.announce(`${why}. Nothing was saved.`); return; }
    if (M.claimed.r14 && !M.fromBook) { M.savedDrafts.blank = true; M.blankTyped = false; MK.toast("Saved · just now", { done: true }); return; }
    M.dialog = { id: "save-first" }; return;
  }
  if (q && q.draft && q.draft.by !== "you" && !M.continued[id]) { M.dialog = { id: "several-drafts" }; return; }
  if (!M.savedOnce) { M.dialog = { id: "save-first" }; return; }
  if (MK.state("editor") === "savefail") M.st.editor = "normal";
  M.savedDrafts[id] = true; MK.toast("Saved · just now", { done: true });
};
/* A new question's Save draft: off until something besides the name is typed, then until it has a
   name; one started from a request already has its draft. "" when it can be saved. */
function blankSaveReason() {
  const fromRequest = M.claimed.r14 && !M.fromBook;
  if (!M.blankTyped) return fromRequest || M.savedDrafts.blank ? "No changes since the last save" : "Nothing to save yet";
  if (!(M.form.edBlankName || "").trim()) return "Give it a name first";
  if (!(M.form.edCat || MK.startCategory())) return "Choose a category first";
  return "";
}
function blankSaveBtn() {
  const why = blankSaveReason();
  return C.btn("Save draft", { size: "sm", kind: why ? "secondary" : "primary", act: "ed-save", disabled: !!why, reason: why, title: "Save draft (Ctrl+S)", focusKey: "ed-save" });
}
function resetBlank() { M.blankTyped = false; delete M.form.edBlankName; delete M.form.edCat; delete M.form.bookAnswerInGf; M.savedDrafts.blank = false; }
/* Typing on a new question redraws only the Save button (a full redraw would lose the caret). */
document.addEventListener("input", (e) => {
  if (M.route !== "editor" || (MK.state("editor") !== "blank" && M.editorId !== "blank")) return;
  if (!e.target.closest || !e.target.closest(".ed-sections")) return;
  if (e.target.id !== "ed-name") M.blankTyped = true;
  const slot = document.querySelector(".ed-save-slot");
  if (slot) slot.innerHTML = blankSaveBtn();
});
/* Done editing: unsaved edits ask first; then back to where you came from (or the question). */
const editorParent = () => (MK.state("editor") === "blank" ? "#new" : `#q-${M.editorId}`);
MK.ACTIONS["done-editing"] = (arg, el, e) => {
  if (e) e.preventDefault();
  const unsaved = !M.savedDrafts[M.editorId] && M.editorUnsaved && MK.state("editor") !== "blank";
  if (unsaved) { M.dialog = { id: "unsaved" }; return undefined; }
  M.st.editor = "normal";
  resetBlank();
  MK.goBack(editorParent());
  return false;
};
document.addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s" && MK.M.route === "editor") { e.preventDefault(); MK.ACTIONS["ed-save"](); MK.render(); } });

/* ---------- Save and Add to bank dialogs (plan 3.3 "Save") ---------- */
MK.DIALOGS["save-first"] = () => C.dialog("Saved as a draft", `${MK.state("editor") === "blank" ? `
  <p>Your new question is saved as a draft. Every save is kept.</p>
  <p>It isn't in your bank until you press <b>Add to bank</b>, so colleagues and downloads${MK.linked(M.bankId) ? " and Moodle" : ""} don't see it yet.</p>` : `
  <p>Your change is saved as a draft of this question. Every save is kept.</p>
  <p>Your bank's current version doesn't change until you press <b>Add to bank</b>, so colleagues, downloads${MK.linked(M.bankId) ? " and Moodle" : " and anything else that uses the bank"} still get the current one.</p>`}
  <details class="thinking"><summary>What happens on GitHub? (for the curious)</summary><div class="thinking__text">Your first save makes a branch and a draft pull request, and marks you as working on it (the pull request's assignee). Later saves are commits on that branch. Add to bank merges it.</div></details>
  ${C.check("dont-show", "Don't show this again")}`,
  C.btn("Got it", { kind: "primary", act: "save-first-ok" }));
MK.ACTIONS["ed-cat"] = (v) => { M.form.edCat = v; M.blankTyped = true; };
MK.ACTIONS["save-first-ok"] = () => { M.dialog = null; M.savedOnce = true; M.savedDrafts[MK.state("editor") === "blank" ? "blank" : M.editorId] = true; M.blankTyped = false; MK.toast("Saved · just now", { done: true }); };
MK.DIALOGS["several-drafts"] = () => C.dialog("This question has 2 drafts. Save into which?", `
  ${MK.write.problem("save your draft", "Your edits are kept in this browser; nothing was lost.")}
  <fieldset class="stack-s" style="border:0;padding:0;margin:0"><legend class="sr-only">Draft to save into</legend>
    <label class="check"><input type="radio" name="into" checked><span><b>A new draft of your own</b><br><span class="muted small">Anna's draft is untouched. You can compare the two later.</span></span></label>
    <label class="check"><input type="radio" name="into"><span><b>Anna's draft</b> “Regrade: Gram-Schmidt only”, saved Thu 2 Oct<br><span class="muted small">Your changes go on top of hers. She sees them at once.</span></span></label></fieldset>
  ${MK.write.failSwitch()}`,
  MK.write.foot("Save draft", { act: "save-into", loadingLabel: "Saving…", saying: "Saving your draft on GitHub: a few seconds." }), { blocking: M.adding });
MK.ACTIONS["save-into"] = () => MK.afterSaving(() => { M.dialog = null; M.savedOnce = true; M.savedDrafts[M.editorId] = true; MK.toast("Saved · just now", { done: true }); });
MK.DIALOGS["colleague-version"] = () => C.dialog("A colleague added a newer version", `
  <p>Anna added version 6 to the bank 5 minutes ago. Your draft is based on version 5.</p><p class="muted small">Nothing is lost either way. Add to bank will ask you to compare first.</p>`,
  `${C.btn("See what they changed", { href: "#versions-u0908", act: "close-dialog" })}${C.btn("Save mine as a draft anyway", { kind: "primary", act: "save-first-ok" })}`);
MK.DIALOGS.unsaved = () => C.dialog(`You have ${M.editorUnsaved} unsaved changes`, "<p>They're kept in this browser until you decide.</p>",
  `${C.btn("Throw them away", { kind: "quiet", act: "discard-edits" })}${C.btn("Keep editing", { act: "close-dialog" })}${C.btn("Save draft", { kind: "primary", act: "save-and-leave" })}`);
MK.ACTIONS["discard-edits"] = () => { M.dialog = null; M.editorUnsaved = 0; MK.goBack(editorParent()); };
MK.ACTIONS["save-and-leave"] = () => { M.dialog = null; M.savedDrafts[M.editorId] = true; MK.toast("Saved · just now", { done: true }); MK.goBack(editorParent()); };
/* Opened from the editor, or from the question's page (arg "page", question.js), where the draft
   can also be a quick change saved as a draft, or your own draft the mockup has no copy of. */
MK.DIALOGS["add-to-bank"] = (from) => {
  const q = MK.q(M.editorId) || MK.q("u0908");
  const key = sampleKeyFor(q.id);
  const s = key ? MK.samples[key] : null;
  const quick = from === "page" && MK.state("question") === "quickkept" && M.quickKept === "draft" && MK.quickFor(q.id);
  const fromEditor = from !== "page";
  // Node descriptions over every tree: something to say, never a reason to refuse (best guess, plan 3.3).
  const trees = s && !quick ? s.fields.filter((f) => f.prt).map((f) => prtOf(q.id, f)) : [];
  const k = trees.reduce((a, t) => a + undescribed(t), 0), N = trees.reduce((a, t) => a + t.nodes.length, 0);
  // What changed: the quick change's one edit; the editor's open node; your draft's own note. A new question has nothing to compare.
  const changed = !q.v ? "" : quick ? `${esc(quick.where)}: ${esc(quick.del)} → ${esc(quick.add)}`
    : fromEditor && s ? `Potential response tree (node ${M.editorOpenNode}), Multiple tries` : q.draft ? `“${esc(q.draft.note)}”` : "";
  const dis = fromEditor && s && MK.state("editor") === "disagree" ? disagreeing(s) : null;
  const tests = quick ? "the same marks as before (checked with the change)" : dis
    ? `<span class="bad">${icon("alert")} 1 of ${s.tests.cases.length} got a different mark than expected: test ${dis.n} expected ${dis.expected}, got ${dis.got} (checked just now).</span> ${C.btn("Back to the tests", { kind: "quiet", size: "sm", act: "dialog-tests" })}`
    : s ? `${s.tests.cases.filter((c) => c.passed).length} of ${s.tests.cases.length} as expected (checked 2 min ago)` : "";
  return C.dialog("Add this draft to your bank?", `
    ${MK.write.problem("add it to your bank", "Your draft is safe, and your bank wasn't changed.")}
    <p>${q.v ? `It becomes version ${q.v + 1}, the current one. Version ${q.v} stays in the history.` : "It becomes version 1: the question is new to your bank."}</p>
    <dl class="kv small">${changed ? `<dt>What changed</dt><dd>${changed} ${C.link("See the changes", `#versions-${q.id}`, { act: "close-dialog" })}</dd>` : ""}
      ${tests ? `<dt>Question tests</dt><dd>${tests}</dd>` : ""}
      ${MK.data.banks[q.bank].link ? "<dt>Moodle</dt><dd>Gets it at your next send.</dd>" : ""}
      ${k ? `<dt>Node descriptions</dt><dd>${k} of ${N} ${N === 1 ? "node" : "nodes"} ${k === 1 ? "has" : "have"} none. You can add it anyway.</dd>` : ""}</dl>
    ${k || dis ? C.draftFlag("guess", `Adding ${[k ? "with empty node descriptions" : "", dis ? "with a question test that disagrees" : ""].filter(Boolean).join(" or ")} is allowed: Claude's recommendation, not decided (plan §3.3).${dis ? " The test may be right and the score change the mistake, so the way out is back to the tests." : ""}`) : ""}
    ${!s ? C.note("The mockup has no copy of this draft, so it shows no question tests. In the product they run with STACK as it is added.") : ""}
    <p class="muted small">No Planner review needed for a change you made by hand${quick ? " or a quick change" : ""}.</p>
    ${MK.write.failSwitch()}`,
    MK.write.foot("Add to bank", { act: "do-add-hand", arg: quick ? "quick" : "", loadingLabel: "Adding…", saying: "Saving it to your bank on GitHub: a few seconds." }), { blocking: M.adding });
};
MK.ACTIONS["do-add-hand"] = (how) => MK.afterSaving(() => {
  const q = MK.q(M.editorId);
  // The toast says the version the dialog promised.
  const words = `Added to your bank as version ${(q && q.v ? q.v : 0) + 1}.`;
  M.dialog = null;
  if (how === "quick") M.quickKept = "bank"; // the quick change's draft, added from its question's page
  else { M.handAdded = { ...M.handAdded, [M.editorId]: true }; M.savedDrafts[M.editorId] = false; M.editorUnsaved = 0; }
  // Send to Moodle only where the question's bank has a Moodle to send to (Moodle is optional, plan §4).
  MK.toast(words, { done: true, ...(q && MK.linked(q.bank) ? { action: "Send to Moodle", act: "go", arg: "moodle-send" } : {}) });
  MK.announce(words);
});
MK.DIALOGS["add-hand-blank"] = () => C.dialog("Check with STACK first", `<p>A new question goes into the bank once it builds and its question tests run. Write the question text and at least one answer box, then press <b>Check with STACK</b>.</p>`, C.btn("OK", { kind: "primary", act: "close-dialog" }));
})();
