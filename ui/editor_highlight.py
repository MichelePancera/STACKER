"""
Live colours in the "Edit by hand" boxes (Michele, 2026-09-29): while you
type, four kinds of markup stand out from the plain text —

  [[ ... ]]            STACK blocks and tags: [[input:ans1]], [[lang ...]], [[/lang]]
  \\( ... \\)  \\[ ... \\]  LaTeX maths, delimiters and content
  {@ ... @}  {# ... #}  CAS injections (coloured inside maths too)
  < ... >              HTML tags: <p>, </b>, <br/>

HOW, AND WHY THIS WAY: Streamlit's text box can't colour anything, and
swapping it for a third-party code editor would change how the editor's
boxes rerun and hand their text back — the exact area that produced the
blank-boxes and revert-under-the-cursor bugs (see ui/app.py's
_seed_editor). So the boxes stay exactly as they are, and a small script
lays a coloured copy of each box's text precisely over it: the box's own
text is made transparent (its cursor and selection still show), the copy
takes no clicks, and it is redrawn on every keystroke and scrolled with
the box. Nothing is sent to Python; if the script failed to load, the boxes
would simply look as they did before.

WHICH BOXES: those whose label starts with one of the editor's section
names (EDITOR_LABEL_PREFIXES) — never the chat's reply box. Colour only,
never bold or italic: those change letter widths, and the copy would drift
out of line with the cursor.

The script runs in the app's own page (st.html with JavaScript allowed,
Streamlit 1.57) and installs itself once per browser tab; drawing it again
on a rerun is harmless. It watches for boxes coming and going on its own,
since the editor replaces its boxes whenever it reloads.
"""

import base64
import json

# Label starts of the editor's boxes (see ui/editor_panel.py's _render_editor_fragment:
# one box per section, labelled with the section header; "New sections" is
# kept for a tab still showing that box, removed from the editor 2026-09-30).
EDITOR_LABEL_PREFIXES = (
    "QUESTIONTEXT", "QUESTIONVARIABLES", "GENERALFEEDBACK", "QUESTIONNOTE",
    "SPECIFICFEEDBACK", "DEVIATIONS", "INPUT ", "PRT ", "QTEST ", "OPTION ", "New sections",
)

# Bumped whenever the script below changes, so a tab still running an older
# copy (the install guard keeps the first one) replaces it on the next draw.
_VERSION = "2"

_SCRIPT = r"""
(function () {
  const VERSION = "__VERSION__";
  if (window.__stackEditorHighlight === VERSION) return;  // already running in this tab
  if (window.__stackEditorHighlightStop) window.__stackEditorHighlightStop();
  window.__stackEditorHighlight = VERSION;

  const PREFIXES = __PREFIXES__;
  // Two palettes, picked per box from its own text colour, so the colours
  // read on Streamlit's light and dark themes alike.
  const PALETTE = {
    light: {block: "#a0229a", math: "#1f5fbf", cas: "#c25400", tag: "#1b7f4c"},
    dark:  {block: "#e58be0", math: "#7fb2ff", cas: "#ffab5c", tag: "#6fd6a0"},
  };

  const style = document.createElement("style");
  style.textContent = `
    textarea[data-stack-hl] { color: transparent !important; -webkit-text-fill-color: transparent !important; }
    .stack-hl-overlay { position: absolute; box-sizing: border-box; margin: 0; border: 0;
      white-space: pre-wrap; overflow-wrap: break-word; overflow: hidden;
      pointer-events: none; z-index: 2; background: transparent; }
  `;
  document.head.appendChild(style);

  function escapeHtml(s) {
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  // One pass, in priority order: maths spans (with CAS injections coloured
  // inside), CAS injections, [[...]] blocks, HTML tags. An unclosed \( runs
  // to the next \) — while typing that shows the unbalanced span, which is
  // useful rather than wrong. An HTML tag is a name followed only by
  // name="value" attributes, so Maxima's `a<b and b>a` isn't taken for one
  // (seen in the first browser check).
  const MAIN = /(\\\([\s\S]*?\\\)|\\\[[\s\S]*?\\\])|(\{@[\s\S]*?@\}|\{#[\s\S]*?#\})|(\[\[[\s\S]*?\]\])|(<\/?[A-Za-z][A-Za-z0-9]*(?:\s+[A-Za-z_:][-A-Za-z0-9_:.]*\s*=\s*(?:"[^"\n]*"|'[^'\n]*'))*\s*\/?>)/g;
  const CAS = /(\{@[\s\S]*?@\}|\{#[\s\S]*?#\})/;

  function highlight(text, colours) {
    const span = (kind, html) => `<span style="color:${colours[kind]}">${html}</span>`;
    let out = "", last = 0, m;
    MAIN.lastIndex = 0;
    while ((m = MAIN.exec(text)) !== null) {
      out += escapeHtml(text.slice(last, m.index));
      if (m[1]) {
        const inner = m[1].split(CAS).map((part, i) => (i % 2 ? span("cas", escapeHtml(part)) : escapeHtml(part))).join("");
        out += span("math", inner);
      } else if (m[2]) out += span("cas", escapeHtml(m[2]));
      else if (m[3]) out += span("block", escapeHtml(m[3]));
      else out += span("tag", escapeHtml(m[4]));
      last = MAIN.lastIndex;
    }
    out += escapeHtml(text.slice(last));
    // A trailing newline has no height in a div; one space gives the last
    // line its height, as the text box does.
    return text.endsWith("\n") ? out + " " : out;
  }
  window.__stackEditorHighlightFn = highlight;  // for the test page

  function themeIsDark(rgb) {
    const n = (rgb.match(/\d+(\.\d+)?/g) || [0, 0, 0]).map(Number);
    return (0.299 * n[0] + 0.587 * n[1] + 0.114 * n[2]) > 140;  // light text = dark theme
  }

  const COPIED = ["fontFamily", "fontSize", "fontWeight", "fontStyle", "letterSpacing", "wordSpacing",
                  "lineHeight", "textIndent", "tabSize", "textTransform",
                  "paddingTop", "paddingRight", "paddingBottom", "paddingLeft"];
  const attached = new Map();  // text box -> its state

  function place(ta, st) {
    const c = getComputedStyle(ta);
    for (const p of COPIED) st.overlay.style[p] = c[p];
    st.overlay.style.top = (ta.offsetTop + parseFloat(c.borderTopWidth)) + "px";
    st.overlay.style.left = (ta.offsetLeft + parseFloat(c.borderLeftWidth)) + "px";
    st.overlay.style.width = ta.clientWidth + "px";   // clientWidth leaves out a scrollbar, as the text does
    st.overlay.style.height = ta.clientHeight + "px";
  }

  function redraw(ta, st) {
    if (ta.value !== st.text) {
      st.text = ta.value;
      st.overlay.innerHTML = highlight(ta.value, st.colours);
    }
    st.overlay.scrollTop = ta.scrollTop;
    st.overlay.scrollLeft = ta.scrollLeft;
  }

  function attach(ta) {
    const holder = ta.parentElement;
    if (!holder) return;
    const colour = getComputedStyle(ta).color;  // read BEFORE the rule below makes it transparent
    if (getComputedStyle(holder).position === "static") holder.style.position = "relative";
    const overlay = document.createElement("div");
    overlay.className = "stack-hl-overlay";
    overlay.setAttribute("aria-hidden", "true");
    overlay.style.color = colour;
    holder.appendChild(overlay);
    const st = {overlay, text: null, colours: themeIsDark(colour) ? PALETTE.dark : PALETTE.light};
    ta.style.caretColor = colour;
    ta.setAttribute("data-stack-hl", "1");
    const update = () => redraw(ta, st);
    ta.addEventListener("input", update);
    ta.addEventListener("scroll", update);
    st.resize = new ResizeObserver(() => { place(ta, st); update(); });
    st.resize.observe(ta);
    attached.set(ta, st);
    place(ta, st);
    update();
  }

  function detach(ta, st) {
    st.resize.disconnect();
    st.overlay.remove();
    attached.delete(ta);
  }

  function wanted(ta) {
    const label = ta.getAttribute("aria-label") || "";
    return PREFIXES.some(prefix => label.startsWith(prefix));
  }

  // One slow sweep instead of hooks into Streamlit: pick up new boxes, drop
  // the overlays of removed ones, and catch text the page set without an
  // input event (the editor redrawing a box after Undo/Restore/Reload).
  function sweep() {
    for (const [ta, st] of attached) {
      if (!ta.isConnected) detach(ta, st);
      else { place(ta, st); redraw(ta, st); }
    }
    for (const ta of document.querySelectorAll("textarea:not([data-stack-hl])")) {
      if (wanted(ta)) attach(ta);
    }
  }
  const timer = setInterval(sweep, 250);
  sweep();

  window.__stackEditorHighlightStop = function () {
    clearInterval(timer);
    for (const [ta, st] of attached) {
      detach(ta, st);
      ta.removeAttribute("data-stack-hl");
      ta.style.caretColor = "";
    }
    style.remove();
  };
})();
"""


def editor_highlight_script() -> str:
    """The installer's JavaScript itself, with its settings filled in."""
    return _SCRIPT.replace("__VERSION__", _VERSION).replace("__PREFIXES__", json.dumps(list(EDITOR_LABEL_PREFIXES)))


def editor_highlight_html() -> str:
    """
    The <script> that installs the live colours; draw it with
    st.html(..., unsafe_allow_javascript=True).

    SENT AS BASE64, WITH A TINY LOADER — CONFIRMED NECESSARY (2026-09-29, in
    a real browser): st.html runs its content through DOMPurify, which
    silently drops a <script> whose text contains a `<` (this one builds
    <span>s): the element arrives empty, no error anywhere. Base64 has no
    `<` or `>`, and the loader is written without either (no arrow
    functions), so nothing is left for the sanitiser to object to.
    """
    encoded = base64.b64encode(editor_highlight_script().encode("utf-8")).decode("ascii")
    return (
        "<script>(function () { var bytes = Uint8Array.from(atob('" + encoded + "'), "
        "function (c) { return c.charCodeAt(0); }); "
        "(0, eval)(new TextDecoder('utf-8').decode(bytes)); })();</script>"
    )
