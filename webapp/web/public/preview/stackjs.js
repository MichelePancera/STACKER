/*
 * The preview frame's side of STACK-JS: the interactive parts of a question (JSXGraph,
 * Parsons) run in their own sandboxed frames and reach the question's answer boxes only
 * through the messages answered here. Ported from STACK's own stackjsvle.js (Aalto
 * University 2023, GPL v3; vendored for the dev UI as ui/preview_assets/stackjsvle.js),
 * with the parts its comments say a port tunes:
 *  - a question is the frame's `.que` (Moodle's `.formulation`);
 *  - an element shown or changed is typeset and the frame's height sent again;
 *  - each widget frame loads its page from this server (src, not srcdoc: a srcdoc page
 *    would inherit this frame's policy, which refuses the widget's own scripts;
 *    webapp/server/preview.py) and is always sandboxed (STACK's "evil" switch is ignored).
 * The message handling below is STACK's, unchanged in what it does.
 *
 * window.StackJs.create(iframes, root, onChange): make the widgets a reply names inside
 * `root`. onChange(element): called after a widget changed what the question shows.
 */
"use strict";
(function () {
  var IFRAMES = {};            // widget id -> its frame
  var INPUTS = {};             // input id -> widget ids listening for its changes
  var INPUTS_INPUT_EVENT = {}; // input id -> widget ids listening for its input events
  var DISABLE_CHANGES = false;
  var changed = function () {};

  // --- What a port tunes (stackjsvle.js, top half) ----------------------------------

  function questionOf(el) { return el ? el.closest(".que") : null; }

  function getElement(id) {
    var candidate = document.getElementById(id);
    return candidate && questionOf(candidate) ? candidate : null;
  }

  // The input named `name` (an id ending _name; a radio's ends _name_1), in the widget's own question first.
  function getInputElement(name, srciframe) {
    var selectors = ['input[id$="_' + name + '"]', 'input[id$="_' + name + '_1"][type=radio]', 'select[id$="_' + name + '"]'];
    var own = questionOf(document.getElementById(srciframe));
    var i, found;
    if (own) {
      for (i = 0; i < selectors.length; i++) { found = own.querySelector(selectors[i]); if (found) return found; }
    }
    for (i = 0; i < selectors.length; i++) { found = document.querySelector(".que " + selectors[i]); if (found) return found; }
    return null;
  }

  function updateInput(el) {
    el.dispatchEvent(new Event("change"));
    el.dispatchEvent(new Event("input"));
  }

  // Content a widget puts on the page: no scripts, no styles, no event handlers, no javascript: links.
  function sanitize(src) {
    var doc = new DOMParser().parseFromString(src, "text/html");
    doc.querySelectorAll("script, style").forEach(function (el) { el.remove(); });
    doc.querySelectorAll("*").forEach(function (el) {
      Array.prototype.slice.call(el.attributes).forEach(function (attr) {
        var name = attr.name.toLowerCase();
        var value = attr.value.replace(/\s+/g, "").toLowerCase();
        if (name.indexOf("on") === 0 ||
            ((name === "src" || /href$/.test(name)) && (value.indexOf("javascript:") >= 0 || value.indexOf("data:text") >= 0))) {
          el.removeAttribute(attr.name);
        }
      });
    });
    return doc.body;
  }

  // --- The message handling (stackjsvle.js, bottom half) -----------------------------

  function send(tgt, message) {
    if (IFRAMES[tgt] && IFRAMES[tgt].contentWindow) IFRAMES[tgt].contentWindow.postMessage(JSON.stringify(message), "*");
  }

  function valueOf(input) { return input.type === "checkbox" ? input.checked : input.value; }

  function radioGroup(input) { return document.querySelectorAll("input[type=radio][name=" + CSS.escape(input.name) + "]"); }

  function registerInputListener(msg) {
    var input = getInputElement(msg.name, msg.src);
    if (input === null) {
      send(msg.src, { version: "STACK-JS:1.1.0", type: "error", msg: 'Failed to connect to input: "' + msg.name + '"', tgt: msg.src });
      return;
    }
    var response = { version: "STACK-JS:1.1.0", type: "initial-input", name: msg.name, tgt: msg.src };
    if (input.nodeName.toLowerCase() === "select") {
      response.value = input.value; response["input-type"] = "select"; response["input-readonly"] = input.hasAttribute("disabled");
    } else if (input.type === "checkbox") {
      response.value = input.checked; response["input-type"] = "checkbox"; response["input-readonly"] = input.hasAttribute("disabled");
    } else {
      response.value = input.value; response["input-type"] = input.type; response["input-readonly"] = input.hasAttribute("readonly");
    }
    if (input.type === "radio") {
      response["input-readonly"] = input.hasAttribute("disabled");
      response.value = "";
      radioGroup(input).forEach(function (inp) { if (inp.checked) response.value = inp.value; });
    }

    if (input.id in INPUTS) {
      if (INPUTS[input.id].indexOf(msg.src) >= 0) return; // never bound twice
      if (input.type !== "radio") INPUTS[input.id].push(msg.src);
      else radioGroup(input).forEach(function (inp) { INPUTS[inp.id].push(msg.src); });
    } else if (input.type !== "radio") {
      INPUTS[input.id] = [msg.src];
      input.addEventListener("change", function () {
        if (DISABLE_CHANGES) return;
        INPUTS[input.id].forEach(function (tgt) {
          send(tgt, { version: "STACK-JS:1.0.0", type: "changed-input", name: msg.name, value: valueOf(input), tgt: tgt });
        });
      });
    } else {
      radioGroup(input).forEach(function (inp) {
        INPUTS[inp.id] = [msg.src];
        inp.addEventListener("change", function () {
          if (DISABLE_CHANGES || !inp.checked) return;
          INPUTS[inp.id].forEach(function (tgt) {
            send(tgt, { version: "STACK-JS:1.0.0", type: "changed-input", name: msg.name, value: inp.value, tgt: tgt });
          });
        });
      });
    }

    if (msg["track-input"] && input.type !== "radio") {
      if (input.id in INPUTS_INPUT_EVENT) {
        if (INPUTS_INPUT_EVENT[input.id].indexOf(msg.src) >= 0) return;
        INPUTS_INPUT_EVENT[input.id].push(msg.src);
      } else {
        INPUTS_INPUT_EVENT[input.id] = [msg.src];
        input.addEventListener("input", function () {
          if (DISABLE_CHANGES) return;
          INPUTS_INPUT_EVENT[input.id].forEach(function (tgt) {
            send(tgt, { version: "STACK-JS:1.0.0", type: "changed-input", name: msg.name, value: valueOf(input), tgt: tgt });
          });
        });
      }
    }
    send(msg.src, response);
  }

  window.addEventListener("message", function (e) {
    // Only JSON strings from a widget this frame made (STACK's own check: the sender's id).
    if (typeof e.data !== "string") return;
    var msg;
    try { msg = JSON.parse(e.data); } catch (err) { return; }
    if (!msg || typeof msg.version !== "string" || msg.version.indexOf("STACK-JS") !== 0) return;
    if (!("src" in msg) || !("type" in msg) || !(msg.src in IFRAMES)) return;
    if (IFRAMES[msg.src].contentWindow !== e.source) return; // and it really is that widget
    var element, input;
    switch (msg.type) {
      case "register-input-listener":
        registerInputListener(msg);
        break;
      case "changed-input":
        input = getInputElement(msg.name, msg.src);
        if (input === null) {
          send(msg.src, { version: "STACK-JS:1.0.0", type: "error", msg: 'Failed to modify input: "' + msg.name + '"', tgt: msg.src });
          return;
        }
        DISABLE_CHANGES = true;
        if (input.type === "checkbox") input.checked = msg.value;
        else input.value = msg.value;
        updateInput(input);
        DISABLE_CHANGES = false;
        (INPUTS[input.id] || []).forEach(function (tgt) {
          if (tgt !== msg.src) send(tgt, { version: "STACK-JS:1.1.0", type: "changed-input", name: msg.name, value: msg.value, tgt: tgt });
        });
        break;
      case "toggle-visibility":
        element = getElement(msg.target);
        if (element === null) {
          send(msg.src, { version: "STACK-JS:1.0.0", type: "error", msg: 'Failed to find element: "' + msg.target + '"', tgt: msg.src });
          return;
        }
        if (msg.set === "show") { element.style.display = "block"; changed(element); }
        else if (msg.set === "hide") { element.style.display = "none"; changed(element); }
        break;
      case "change-content":
        element = getElement(msg.target);
        if (element === null) {
          send(msg.src, { version: "STACK-JS:1.1.0", type: "error", msg: 'Failed to find element: "' + msg.target + '"', tgt: msg.src });
          return;
        }
        element.replaceChildren(sanitize(msg.content));
        changed(element);
        break;
      case "get-content":
        element = getElement(msg.target);
        send(msg.src, { version: "STACK-JS:1.1.0", type: "xfer-content", tgt: msg.src, target: msg.target,
          content: element !== null ? element.innerHTML : null });
        break;
      case "resize-frame":
        element = IFRAMES[msg.src].parentElement;
        element.style.width = msg.width;
        element.style.height = msg.height;
        IFRAMES[msg.src].style.width = "100%";
        IFRAMES[msg.src].style.height = "100%";
        changed(element);
        break;
      case "ping":
        send(msg.src, { version: "STACK-JS:1.1.0", type: "ping", tgt: msg.src });
        break;
      case "initial-input":
      case "error":
        break; // for the other end
      default:
        send(msg.src, { version: "STACK-JS:1.1.0", type: "error", msg: 'Unknown message-type: "' + msg.type + '"', tgt: msg.src });
    }
  });

  // The holder a widget goes in. STACK numbers holders afresh on every call, so a feedback's
  // graph comes with the id of the question's own (both "stack-iframe-holder-1"): the first
  // match is the question's, which already holds its widget, and taking it put the feedback's
  // graph in the question and left the feedback empty (Lines making a square, 2026-11-18).
  // The holder just put on the page is the one still empty, so the last empty match wins; with
  // none empty (the same reply drawn again, e.g. Start again) the first match, as before.
  function holderFor(root, id) {
    var all = root.querySelectorAll("#" + CSS.escape(id));
    for (var i = all.length - 1; i >= 0; i--) {
      if (!all[i].querySelector("iframe")) return all[i];
    }
    return all.length ? all[0] : null;
  }

  // One widget: [id, page address, holder div id, title, scrolling, evil] as the server passes them on.
  function createFrame(root, spec) {
    var holder = holderFor(root, String(spec[2]));
    if (!holder) return;
    // The same numbering gives a feedback's widget the id of the question's own. It is still
    // shown, but the id keeps answering the question's widget, so a bound question graph
    // keeps talking to its answer boxes; a feedback graph only shows, so it needs no answers.
    var taken = IFRAMES[String(spec[0])];
    var keepTaken = taken && document.contains(taken) && !holder.contains(taken);
    var frm = document.createElement("iframe");
    frm.id = String(spec[0]);
    frm.style.width = "100%";
    frm.style.height = "100%";
    frm.style.border = "0";
    if (spec[4] === false) { frm.setAttribute("scrolling", "no"); frm.style.overflow = "hidden"; }
    frm.title = String(spec[3] || "Interactive part of the question");
    frm.referrerPolicy = "no-referrer";
    frm.setAttribute("sandbox", "allow-scripts allow-downloads"); // never allow-same-origin
    frm.src = String(spec[1]);
    holder.replaceChildren(frm);
    if (!keepTaken) IFRAMES[frm.id] = frm;
  }

  window.StackJs = {
    create: function (iframes, root, onChange) {
      if (onChange) changed = onChange;
      (iframes || []).forEach(function (spec) {
        if (Array.isArray(spec) && /^\/stackjs\/widget\/[0-9a-f]{64}\.html$/.test(String(spec[1]))) createFrame(root, spec);
      });
    },
    // A question taken off the page: its widgets and their listeners go with it.
    forget: function () { IFRAMES = {}; INPUTS = {}; INPUTS_INPUT_EVENT = {}; }
  };
})();
