/*
 * A sheet of questions on paper (webapp/server/sheet_routes.py): what a screen needs becomes what
 * a pen needs. A box is a line to write on, a menu its options with a square each, and what only
 * works on a screen (a hint to open, a graph to drag) is taken away or said.
 * The page that holds it (src/moodle/PrintSheet.tsx) asks it to print and is told when it is ready.
 */
"use strict";
(function () {
  function all(selector) { return Array.prototype.slice.call(document.querySelectorAll(selector)); }
  function make(tag, className, text) {
    var el = document.createElement(tag);
    el.className = className || "";
    if (text) el.textContent = text;
    return el;
  }

  all("details, button, script:not([src]), .hint-toggle").forEach(function (el) { if (el.parentNode) el.parentNode.removeChild(el); });
  all("[id^='stack-iframe-holder'], iframe").forEach(function (el) {
    el.replaceWith(make("p", "left-out", "(An interactive part, on screen only.)"));
  });
  all("textarea").forEach(function (el) {
    var lines = make("span", "lines");
    for (var i = 0; i < Math.min(8, Math.max(3, el.rows || 3)); i++) lines.appendChild(make("i"));
    el.replaceWith(lines);
  });
  all("select").forEach(function (el) {
    var list = make("ul", "options");
    Array.prototype.forEach.call(el.options, function (option) {
      if (option.value) list.appendChild(make("li", "", option.textContent));
    });
    el.replaceWith(list);
  });
  all("input[type=radio]").forEach(function (el) {
    if (el.value) return;                     // "(Clear my choice)"
    var row = el.closest(".option") || el.parentNode;
    var next = row.nextElementSibling;
    if (next && !next.querySelector("input")) next.remove();
    row.remove();
  });
  all("input").forEach(function (el) {
    if (el.type === "radio" || el.type === "checkbox") return;
    if (el.style.display === "none" || el.type === "hidden") { el.remove(); return; }
    if (el.closest(".matrixtable")) { el.replaceWith(make("span", "cell")); return; }
    var line = make("span", "line");
    line.style.width = Math.min(30, Math.max(6, (parseFloat(el.getAttribute("size")) || 10) * 0.8)) + "em";
    el.replaceWith(line);
  });

  var title = document.querySelector("h1");
  title.addEventListener("input", function () { tell({ type: "title", text: title.textContent }); });
  function tell(message) { window.parent.postMessage(message, "*"); }
  window.addEventListener("message", function (e) {
    if (e.source !== window.parent || !e.data) return;
    if (e.data.type === "print") window.print();
    if (e.data.type === "title") title.textContent = document.title = String(e.data.text || "");
    if (e.data.type === "answers") document.body.classList.toggle("with-answers", !!e.data.show);
  });
  function ready() { tell({ type: "sheet-ready" }); }
  if (window.MathJax && MathJax.Hub) {
    MathJax.Hub.Queue(["Typeset", MathJax.Hub, document.body], ready);
  } else ready();
})();
