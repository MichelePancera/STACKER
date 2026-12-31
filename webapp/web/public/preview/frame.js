/*
 * The student preview's frame: shows one STACK render reply with working answer
 * boxes, live validation and Check. Ported from the dev UI's vendored client
 * (ui/preview_assets/stackapicalls.js: send, validate, answer) and its "Fill in
 * correct responses" and "Start again" (ui/interactive_preview.py).
 *
 * It runs sandboxed, with no origin of its own, so it never calls the server:
 * every request goes to the page that holds it (window.parent) by postMessage,
 * and only these messages are understood:
 *   to the page:  ready · height {px} · shown · validate {showId, inputName, answers} · grade {showId, answers}
 *   from the page: show {reply, seed, showId, prefix} · validated {showId, inputName, reply} · graded {showId, reply} · failed {message}
 * A request names the render it was made on (showId); the page grades with that render's
 * variant and language, and its reply comes back with the same showId.
 */
"use strict";
(function () {
  var stage = document.getElementById("stage");
  var current = null; // { reply, seed, inputs: [names], prefix }
  var timers = {};
  var latest = 0; // the newest "show": an older one still typesetting is dropped, never swapped in

  function tell(message) { window.parent.postMessage(message, "*"); }

  // --- Height: the page sizes the frame to its content ------------------------------
  var lastHeight = 0;
  function sendHeight() {
    // The body's own height: the document's is never less than the frame's, so it only ever grew, and a short question
    // after a long one kept the long one's blank space (2026-12-30).
    var px = Math.ceil(Math.max(document.body.scrollHeight, document.body.getBoundingClientRect().height));
    if (px !== lastHeight) { lastHeight = px; tell({ type: "height", px: px }); }
  }
  if (window.ResizeObserver) new ResizeObserver(sendHeight).observe(document.body);
  document.addEventListener("toggle", sendHeight, true);

  // --- MathJax, when it has loaded ---------------------------------------------------
  function typeset(el, then) {
    if (window.MathJax && MathJax.Hub) MathJax.Hub.Queue(["Typeset", MathJax.Hub, el], then || function () {});
    else if (then) then();
  }

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  // Plot names in STACK's HTML become the URLs the server serves them from.
  function withAssets(html, assets) {
    var out = String(html || "");
    Object.keys(assets || {}).forEach(function (name) { out = out.split(name).join(assets[name]); });
    return out;
  }

  // [[feedback:prt1]] becomes the place a tree's feedback appears after Check.
  function feedbackSlots(html) {
    return String(html || "").replace(/\[\[feedback:([\w]+)\]\]/g, function (_, prt) {
      return '<div class="prt-feedback" data-feedback="' + esc(prt) + '"></div>';
    });
  }

  // --- What Moodle says around a question, in the language it is shown in ------------------
  // STACK already answers in it (webapp/server/preview.py): "Check" beside "Réponse incorrecte." was half a French class's screen (T47, 2026-12-30).
  var WORDS = {
    fr: { check: "Vérifier", fill: "Remplir avec les bonnes réponses", again: "Recommencer", yours: "Votre réponse", nth: "Réponse", row: "ligne", column: "colonne", checking: "Vérification…",
      mark: "Note", outOf: "sur", right: "Correct", partly: "Partiellement correct", wrong: "Incorrect", here: "Note pour cet envoi : ", valid: "Donnez une réponse valide à chaque partie de la question." },
    it: { check: "Verifica", fill: "Inserisci le risposte corrette", again: "Ricomincia", yours: "La tua risposta", nth: "Risposta", row: "riga", column: "colonna", checking: "Verifica in corso…",
      mark: "Punteggio", outOf: "su", right: "Risposta corretta", partly: "Parzialmente corretta", wrong: "Risposta errata", here: "Punteggio di questo invio: ", valid: "Inserisci una risposta valida in ogni parte della domanda." },
    de: { check: "Prüfen", fill: "Richtige Antworten eintragen", again: "Neu beginnen", yours: "Ihre Antwort", nth: "Antwort", row: "Zeile", column: "Spalte", checking: "Wird geprüft…",
      mark: "Punkte", outOf: "von", right: "Richtig", partly: "Teilweise richtig", wrong: "Falsch", here: "Punkte für diese Einreichung: ", valid: "Geben Sie in jedem Teil der Frage eine gültige Antwort ein." },
    es: { check: "Comprobar", fill: "Rellenar con las respuestas correctas", again: "Empezar de nuevo", yours: "Tu respuesta", nth: "Respuesta", row: "fila", column: "columna", checking: "Comprobando…",
      mark: "Puntuación", outOf: "de", right: "Correcta", partly: "Parcialmente correcta", wrong: "Incorrecta", here: "Puntuación de este envío: ", valid: "Escribe una respuesta válida en cada parte de la pregunta." },
    en: { check: "Check", fill: "Fill in correct answers", again: "Start again", yours: "Your answer", nth: "Answer", row: "row", column: "column", checking: "Checking…",
      mark: "Mark", outOf: "out of", right: "Correct", partly: "Partially correct", wrong: "Incorrect", here: "Marks for this submission: ", valid: "Please enter valid answers for all parts of the question." }
  };
  function wordsOf(reply) { return WORDS[String((reply || {}).questionlang || "en").slice(0, 2)] || WORDS.en; }
  function words() { return wordsOf(current && current.reply); }
  // "Note 0.00 sur 1.00" in a French class: Moodle writes 0,00 there.
  function markOf(n) { return words() === WORDS.en ? n.toFixed(2) : n.toFixed(2).replace(".", ","); }

  // --- Show a render reply --------------------------------------------------------------
  // `about`: which question this is a version of. The same one again (an edit in the editor) keeps what was open
  // and, on the same variant, what was typed: so the worked solution is read again as it is changed (issue #87).
  // `typed`: what was typed in this question before, on this variant, in another version of it or another place on the page.
  function show(reply, seed, showId, prefix, about, typed) {
    var mine = ++latest;
    var inputs = reply.questioninputs || {};
    var names = Object.keys(inputs);
    var html = String(reply.questionrender || "");
    names.forEach(function (name) {
      html = html.split("[[input:" + name + "]]").join(inputs[name].render || "");
      html = html.split("[[validation:" + name + "]]").join('<div class="stack-validation" data-validation="' + esc(name) + '" aria-live="polite" hidden></div>');
    });
    html = feedbackSlots(withAssets(html, reply.questionassets));
    var solution = feedbackSlots(withAssets(reply.questionsamplesolutiontext, reply.questionassets));

    var say = wordsOf(reply);
    var next = document.createElement("div");
    next.className = "frame-content";
    next.innerHTML =
      '<div class="que" lang="' + esc(reply.questionlang || "") + '">' + html + "</div>" +
      '<div class="check-row"><button type="button" class="btn" data-do="check">' + say.check + "</button>" + '<span class="mark" role="status"></span></div>' +
      '<p class="validity" role="alert" hidden></p>' +
      // Under Check, as in Moodle: above it, each answer's feedback moved the button away (four testers, 2026-12-30).
      '<div class="specific" hidden></div>' +
      '<div class="row small"><button type="button" class="btn btn--quiet btn--sm" data-do="fill">' + say.fill + "</button>" + '' +
      '<button type="button" class="btn btn--quiet btn--sm" data-do="reset">' + say.again + "</button></div>" + '' +
      (solution.trim() ? '<details class="fold" data-fold="solution"><summary>Worked solution <span class="fold__sum">what students see after answering</span></summary><div class="fold__body que">' + solution + "</div></details>" : "") +
      teacherView(reply, seed, names);

    // The new question is built and typeset out of sight, then swapped in: no flash.
    next.style.position = "absolute"; next.style.visibility = "hidden"; next.style.left = "0"; next.style.right = "0";
    stage.appendChild(next);
    typeset(next, function () {
      if (mine !== latest) { if (next.parentNode) stage.removeChild(next); return; }
      if (current && about && current.about === about) keepWhatWasThere(stage.querySelector(".frame-content[data-shown]"), next, current.seed === seed);
      Array.prototype.slice.call(stage.children).forEach(function (old) { if (old !== next) stage.removeChild(old); });
      next.style.position = ""; next.style.visibility = ""; next.style.left = ""; next.style.right = "";
      next.setAttribute("data-shown", "");
      next.setAttribute("data-seed", String(seed));
      current = { reply: reply, seed: seed, inputs: names, prefix: prefix, showId: showId, about: about };
      // The interactive parts (JSXGraph, Parsons) start once the question is on the page (stackjs.js).
      StackJs.forget();
      if (typed) fields(next).forEach(function (el) { putBack(el, typed[el.getAttribute("name").slice(prefix.length)]); });
      StackJs.create(reply.iframes, next, widgetChanged);
      wire(next);
      sendHeight();
      tell({ type: "shown" });
    });
  }

  function keepWhatWasThere(old, next, sameVariant) {
    if (!old) return;
    Array.prototype.slice.call(old.querySelectorAll("details.fold[open]")).forEach(function (fold) {
      var same = next.querySelector('details.fold[data-fold="' + fold.getAttribute("data-fold") + '"]');
      if (same) same.open = true;
    });
    if (!sameVariant) return;
    fields(old).forEach(function (el) {   // `current` is still the old one: its fields, by its prefix
      Array.prototype.slice.call(next.querySelectorAll(".que [name]")).forEach(function (to) {
        if (to.getAttribute("name") !== el.getAttribute("name") || to.type !== el.type) return;
        if (el.type === "checkbox" || el.type === "radio") { if (to.value === el.value) to.checked = el.checked; }
        else if (el.value) to.value = el.value;
      });
    });
  }

  // Only in a box still empty: what is there already is newer.
  function putBack(el, value) {
    if (value === undefined) return;
    if (el.type === "checkbox" || el.type === "radio") { if (el.value === value) el.checked = true; }
    else if (!el.value) el.value = value;
  }

  // A widget showed, hid or resized part of the question: typeset it, and the frame's height follows.
  function widgetChanged(el) { typeset(el, sendHeight); }

  // An input's right answer, as typed.
  function typedAnswer(input) {
    var sample = (input || {}).samplesolution || {};
    return Object.keys(sample).filter(function (k) { return !/_val$/.test(k); }).map(function (k) { return sample[k]; }).join(", ");
  }

  // The teacher's view: the variant's seed, the note, and the teacher's answers as typed.
  function teacherView(reply, seed, names) {
    var rows = names.filter(function (n) { return n !== "remember"; }).map(function (name) {
      return "<tr><th scope=\"row\"><code>" + esc(name) + "</code></th><td><code>" + esc(typedAnswer(reply.questioninputs[name])) + "</code></td></tr>";
    }).join("");
    var note = reply.questionnote ? "<dt>Question note</dt><dd>" + reply.questionnote + "</dd>" : "";
    return '<details class="fold" data-fold="teacher"><summary>Teacher\'s view <span class="fold__sum">seed, note and the teacher\'s answers</span></summary><div class="fold__body">' +
      '<dl class="kv small"><dt>Seed</dt><dd>' + esc(seed) + "</dd>" + note + "</dl>" +
      (rows ? '<table class="teacher-table"><caption class="sr-only">Teacher\'s answers</caption><thead><tr><th scope="col">Answer box</th><th scope="col">Teacher\'s answer</th></tr></thead><tbody>' + rows + "</tbody></table>" : "") +
      "</div></details>";
  }

  function fields(root) {
    if (!current) return [];
    return Array.prototype.slice.call(root.querySelectorAll(".que input, .que select, .que textarea")).filter(function (el) {
      var name = el.getAttribute("name") || "";
      // STACK names each field <prefix><input>[_sub_r_c | _n]; its display-only copies end in _val.
      return name.indexOf(current.prefix) === 0 && !/_val$/.test(name);
    });
  }

  // Which input a field belongs to: the longest input name its key starts with.
  function inputOf(key) {
    var best = "";
    current.inputs.forEach(function (n) { if (key.indexOf(n) === 0 && n.length > best.length) best = n; });
    return best;
  }

  function answers(root) {
    var out = {};
    fields(root).forEach(function (el) {
      var key = el.getAttribute("name").slice(current.prefix.length);
      if ((el.type === "checkbox" || el.type === "radio") && !el.checked) return;
      out[key] = el.value;
    });
    return out;
  }

  function wire(root) {
    root.asked = {};   // what STACK was last asked to read, by input
    var boxes = current.inputs.filter(function (n) { return n !== "remember"; });
    fields(root).forEach(function (el) {
      // STACK's boxes have no name of their own: said here for a screen reader ("Answer 2"; a matrix's by row and column).
      if (el.type !== "radio" && el.type !== "checkbox" && !el.getAttribute("aria-label") && !(el.labels || []).length) {
        var named = el.getAttribute("name").slice(current.prefix.length), at = inputOf(named), cell = /_sub_(\d+)_(\d+)$/.exec(named);
        el.setAttribute("aria-label", (boxes.length > 1 ? words().nth + " " + (boxes.indexOf(at) + 1) : words().yours) +
          (cell ? ", " + words().row + " " + (Number(cell[1]) + 1) + ", " + words().column + " " + (Number(cell[2]) + 1) : ""));
      }
      // Enter checks, as in Moodle; in a box of several lines it is a new line.
      if (el.tagName === "INPUT") el.addEventListener("keydown", function (e) {
        if (e.key === "Enter") { e.preventDefault(); root.querySelector('[data-do="check"]').click(); }
      });
      var handler = function () {
        var key = el.getAttribute("name").slice(current.prefix.length);
        var input = inputOf(key);
        // Leaving a box says "change" again for what "input" said already: STACK is asked once.
        var now = JSON.stringify(answers(root));
        if (root.asked[input] === now) return;
        root.asked[input] = now;
        root.checked = false;
        tell({ type: "typing" });   // at the first letter, before STACK is asked: the page doesn't move now
        // The mark on screen is the last answer's, not this one's (a STACK expert took it for this one's, 2026-12-29).
        if (root.querySelector(".mark").textContent) root.classList.add("is-before");
        clearTimeout(timers[input]);
        // Validation waits for a pause in typing, as Moodle's does.
        timers[input] = setTimeout(function () { tell({ type: "validate", showId: current.showId, inputName: input, answers: answers(root) }); }, 800);
      };
      el.addEventListener("input", handler);
      el.addEventListener("change", handler);
    });
    var check = root.querySelector('[data-do="check"]');
    check.addEventListener("pointerleave", showHeld);
    check.addEventListener("click", function () {
      root.checked = true;   // from here the pointer may stay: "Please enter valid answers" showed without its why (T33, 2026-12-30)
      showHeld();
      clearMarks(root, false);
      root.querySelector(".mark").textContent = words().checking;
      tell({ type: "grade", showId: current.showId, answers: answers(root) });
    });
    root.querySelector('[data-do="fill"]').addEventListener("click", function () { fillCorrect(root); });
    root.querySelector('[data-do="reset"]').addEventListener("click", function () { startAgain(root); });
  }

  function fillCorrect(root) {
    var inputs = current.reply.questioninputs || {};
    Object.keys(inputs).forEach(function (name) {
      var sample = inputs[name].samplesolution;
      if (name === "remember" || !sample) return;
      Object.keys(sample).forEach(function (field) {
        if (/_val$/.test(field)) return;
        // A field name is relative to its input: empty for the input itself (seen on numerical
        // inputs, 2026-09-29), _sub_0_0 for a matrix's cells (the box is ans1_sub_0_0: without
        // the input's name in front no cell was found and matrices stayed empty, 2026-11-18).
        var key = field === "" ? name : (field.indexOf(name) === 0 ? field : name + field);
        var els = root.querySelectorAll('[name="' + CSS.escape(current.prefix + key) + '"]');
        Array.prototype.forEach.call(els, function (el) {
          if (el.type === "checkbox" || el.type === "radio") el.checked = String(el.value) === String(sample[field]);
          else el.value = sample[field];
          el.dispatchEvent(new Event("input", { bubbles: true }));
          el.dispatchEvent(new Event("change", { bubbles: true })); // a widget bound to the box follows it
        });
      });
    });
  }

  function clearMarks(root, alsoValidation) {
    root.classList.remove("is-before");
    root.querySelectorAll("[data-feedback]").forEach(function (el) { el.innerHTML = ""; });
    var specific = root.querySelector(".specific"); specific.innerHTML = ""; specific.hidden = true;
    root.querySelector(".mark").innerHTML = "";
    var validity = root.querySelector(".validity"); validity.textContent = ""; validity.hidden = true;
    if (alsoValidation) root.querySelectorAll("[data-validation]").forEach(function (el) { el.innerHTML = ""; el.hidden = true; });
  }

  function startAgain(root) {
    fields(root).forEach(function (el) {
      if (el.type === "checkbox" || el.type === "radio") el.checked = false;
      else if (el.tagName === "SELECT") el.selectedIndex = 0;
      else el.value = "";
    });
    clearMarks(root, true);
    root.asked = {};
    tell({ type: "cleared", showId: current.showId });
    // The widgets start afresh too: they don't read a box emptied behind their back.
    StackJs.forget();
    StackJs.create(current.reply.iframes, root, widgetChanged);
    sendHeight();
  }

  // --- Replies from the page ----------------------------------------------------------
  // "Your last answer was interpreted as…" pushes Check down as it arrives: with the pointer already on the button the click
  // fell beside it (two testers, 2026-12-29 and 30). While the pointer is there it waits for the click, or for the pointer to go.
  var held = [];
  function showHeld() {
    var waiting = held; held = [];
    waiting.forEach(function (one) { if (current && one[0] === current.showId) validated(one[1], one[2], true); });
  }

  function validated(inputName, reply, atOnce) {
    var root = stage.firstElementChild;
    if (!atOnce && root && !root.checked && root.querySelector('[data-do="check"]:hover')) { held.push([current.showId, inputName, reply]); return; }
    var slot = root && root.querySelector('[data-validation="' + CSS.escape(inputName) + '"]');
    if (!slot) return;
    slot.innerHTML = reply.validation || "";
    slot.hidden = !reply.validation;
    StackJs.create(reply.iframes, slot, widgetChanged);
    typeset(slot, sendHeight);
  }

  function graded(reply) {
    var root = stage.firstElementChild;
    if (!root) return;
    var mark = root.querySelector(".mark");
    if (!reply.isgradable) {
      mark.textContent = "";
      var validity = root.querySelector(".validity");
      validity.textContent = words().valid;
      validity.hidden = false;
      sendHeight();
      return;
    }
    var weights = reply.scoreweights || { total: 1 };
    var total = Number(weights.total || 1);
    var score = Number(reply.score || 0) * total;
    var fraction = total ? score / total : 0;
    var verdict = fraction >= 0.9999 ? [words().right, "success"] : fraction > 0 ? [words().partly, "warning"] : [words().wrong, "danger"];
    mark.innerHTML = "<b>" + words().mark + " " + markOf(score) + " " + words().outOf + " " + markOf(total) + '</b> <span class="badge badge--' + verdict[1] + '">' + verdict[0] + "</span>";
    var assets = reply.gradingassets || {};
    if (reply.specificfeedback) {
      var specific = root.querySelector(".specific");
      specific.innerHTML = feedbackSlots(withAssets(reply.specificfeedback, assets));
      specific.hidden = false;
    }
    var prts = reply.prts || {};
    Object.keys(prts).forEach(function (prt) {
      var slot = root.querySelector('[data-feedback="' + CSS.escape(prt) + '"]');
      if (!slot) return;
      var marks = "";
      if (reply.scores && reply.scores[prt] !== undefined && weights[prt] !== undefined) {
        marks = "<div class=\"prt-marks\">" + words().here + markOf(reply.scores[prt] * weights[prt] * total) +
          " / " + markOf(weights[prt] * total) + ".</div>";
      }
      slot.innerHTML = withAssets(prts[prt], assets) + marks;
    });
    StackJs.create(reply.iframes, root, widgetChanged);
    typeset(root, sendHeight);
  }

  // --- Variants side by side (src/preview/VariantsSideBySide.tsx) ---------------------------
  // To read, not to answer: a box becomes a blank, and an interactive part is only named.
  var askedAs = {};   // each variant's text and answers, to say which come out the same

  var placeOf = {};   // each seed's place, 1 to n: what the page's menu calls it

  var canDrop = false;   // in the editor, a variant can be left out

  function glance(seeds) {
    seeds.forEach(function (seed, i) { placeOf[Number(seed)] = i + 1; });
    document.body.classList.add("is-glance");
    seeds.forEach(function (seed) {
      if (stage.querySelector('[data-variant="' + Number(seed) + '"]')) return;
      var card = document.createElement("section");
      card.className = "variant-card";
      card.setAttribute("data-variant", String(Number(seed)));
      card.innerHTML = "<h2>Variant " + placeOf[Number(seed)] + '</h2><p class="note">Drawing it…</p>';
      stage.appendChild(card);
    });
    sendHeight();
  }

  function glanceOne(seed, reply, problem) {
    var card = stage.querySelector('[data-variant="' + Number(seed) + '"]');
    if (!card || card.hasAttribute("data-asked")) return;
    card.setAttribute("data-asked", "");
    if (!reply) {
      card.querySelector(".note").textContent = String(problem || "STACK couldn't draw it.");
      return sendHeight();
    }
    var inputs = reply.questioninputs || {}, names = Object.keys(inputs), html = String(reply.questionrender || "");
    names.forEach(function (name) {
      html = html.split("[[input:" + name + "]]").join(inputs[name].render || "").split("[[validation:" + name + "]]").join("");
    });
    html = withAssets(html, reply.questionassets).replace(/\[\[feedback:[\w]+\]\]/g, "");
    var right = names.filter(function (n) { return n !== "remember"; }).map(function (name) {
      return "<code>" + esc(name) + "</code>: <code>" + esc(typedAnswer(inputs[name])) + "</code>";
    }).join("<br>");
    var same = names.map(function (n) { return typedAnswer(inputs[n]); }).join("|") + html.replace(/(?:name|id|for)="[^"]*"/g, "");
    card.innerHTML = "<h2>Variant " + placeOf[Number(seed)] + '</h2><div class="que" lang="' + esc(reply.questionlang || "") + '">' + html + "</div>" +
      (right ? '<p class="small right">Right: ' + right + "</p>" : "") +
      (askedAs[same] !== undefined && askedAs[same] !== seed ? '<p class="small same">The same as variant ' + placeOf[Number(askedAs[same])] + ".</p>" : "");
    if (askedAs[same] === undefined) askedAs[same] = seed;
    Array.prototype.slice.call(card.querySelectorAll(".que [id^='stack-iframe-holder'], .que iframe")).forEach(function (el) {
      var said = document.createElement("p"); said.className = "note"; said.textContent = "(An interactive part: see it in the preview.)"; el.replaceWith(said);
    });
    Array.prototype.slice.call(card.querySelectorAll(".que input, .que select, .que textarea")).forEach(function (el) {
      if (el.type === "radio" || el.type === "checkbox" || el.tagName === "SELECT") { el.disabled = true; el.removeAttribute("name"); return; }
      if (el.type === "hidden" || el.style.display === "none") { el.remove(); return; }
      var blank = document.createElement("span"); blank.className = "blank"; blank.textContent = "\u00a0"; el.replaceWith(blank);
    });
    // Its button once the maths is set: a press on a card still moving was lost.
    typeset(card, function () {
      var pick = document.createElement("button");
      pick.type = "button"; pick.className = "btn btn--quiet btn--sm"; pick.textContent = "Try this one";
      pick.addEventListener("click", function () { tell({ type: "pick", seed: Number(seed) }); });
      var row = document.createElement("div"); row.className = "variant-card__acts";
      row.appendChild(pick);
      card.appendChild(row);
      if (canDrop) {
        var drop = document.createElement("button");
        drop.type = "button"; drop.className = "btn btn--quiet btn--sm"; drop.textContent = "Leave it out";
        drop.addEventListener("click", function () { drop.disabled = true; tell({ type: "drop", seed: Number(seed) }); });
        row.appendChild(drop);
      }
      card.setAttribute("data-drawn", "");
      sendHeight();
    });
    sendHeight();
  }

  window.addEventListener("message", function (event) {
    if (event.source !== window.parent) return;
    var m = event.data || {};
    if (m.type === "show" && m.reply) show(m.reply, m.seed, m.showId, String(m.prefix || ""), String(m.about || ""), m.typed && typeof m.typed === "object" ? m.typed : null);
    else if (m.type === "glance" && Array.isArray(m.seeds)) { canDrop = m.canDrop === true; glance(m.seeds); }
    else if (m.type === "glance-one") glanceOne(m.seed, m.reply, m.problem);
    // A reply for a render no longer on screen (a new variant swapped in meanwhile) is dropped.
    else if (m.type === "validated" && current && m.showId === current.showId) validated(String(m.inputName || ""), m.reply || {});
    else if (m.type === "graded" && current && m.showId === current.showId) graded(m.reply || {});
    else if (m.type === "failed") {
      var root = stage.firstElementChild;
      if (root) { root.querySelector(".mark").textContent = m.message || "That didn't work."; sendHeight(); }
    }
  });

  // MathJax fetches its output code, font tables, AMS symbols and matrix support the first time it
  // typesets, one after another: the first question shown after a start waited ~0.8 s for that
  // AFTER it had arrived (2026-11-10, measured). A hidden formula needing all of them, typeset now,
  // has them fetched while the page is still asking for the question. The question's own typeset
  // queues behind it (MathJax.Hub.Queue), so it never races this.
  if (window.MathJax && MathJax.Hub) {
    var warm = document.createElement("div");
    warm.setAttribute("aria-hidden", "true");
    warm.style.position = "absolute"; warm.style.visibility = "hidden"; warm.style.left = "-9999px"; warm.style.top = "0";
    warm.textContent = "\\(\\displaystyle \\frac{a}{b}+\\sqrt{x^{2}}+\\sum_{i=1}^{n}\\int_{0}^{1}\\left(\\begin{array}{cc}1&0\\\\0&1\\end{array}\\right)\\mathbb{R}^{n}\\vec{v}\\)";
    document.body.appendChild(warm);
    MathJax.Hub.Queue(["Typeset", MathJax.Hub, warm], function () { if (warm.parentNode) warm.parentNode.removeChild(warm); });
  }

  tell({ type: "ready" });
})();
