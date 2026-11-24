"""
Builds a fully interactive STACK question preview — real answer inputs,
live per-input validation, and a Submit button that actually grades the
answer — as one self-contained HTML page, embeddable via st.iframe().

WHERE THIS CAME FROM:
Ported from Michele's own earlier prototype, IDEMSInternational/
stack-assistant-ui (local clone: C:\\Users\\ACER\\stack-assistant-ui, its
preview/ folder — titled "STACK Slopper" in that repo's own page title).
That version used Streamlit's declare_component() to serve preview/
index.html as a static component bundle, loading the question from a
real fetch()ed question.xml file on disk. This version keeps its two
vendored JS files (preview_assets/stackjsvle.js — STACK's own official
VLE-bridge script, unmodified; preview_assets/stackapicalls.js — one
edit, see that file's own comment) byte-for-byte otherwise, but skips
declare_component entirely and just builds one HTML string with the
draft XML and STACK-API URL already embedded, handed straight to
st.iframe() (which auto-detects a raw HTML string and embeds it — see
ui/preview_panel.py's own note on why that replaced the deprecated
st.components.v1.html this originally used). No static file serving, no
separate component build step, no relative fetch of question.xml (which
only worked in the original because it ran from a real served static
path; an embedded iframe has no such path to fetch from — see
build_interactive_preview_html()'s getQuestionFile() override below).

WHY THE RENDER/VALIDATE/GRADE CALLS AREN'T PYTHON-SIDE:
None of this needs a server round-trip through this file at all — the
embedded JS calls the STACK API directly from the browser, exactly like
a real Moodle question page would (confirmed CORS-open: the local
STACK-API Docker service sends Access-Control-Allow-Origin: *). This
file's only job is producing that HTML once per draft.
"""

import base64
import functools
import json
import os

from agents.stack_api_client import StackApiClient

_ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "preview_assets")

# MathJax v2, not the v3 CDN this UI's earlier static preview used —
# stackjsvle.js/stackapicalls.js call the v2 API
# (MathJax.Hub.Queue(["Typeset", ...])), inherited as-is from the
# vendored source; v3 has no such API.
_MATHJAX_V2_SCRIPT = (
    '<script src="https://cdnjs.cloudflare.com/ajax/libs/mathjax/2.7.7/'
    'MathJax.js?config=TeX-MML-AM_CHTML"></script>'
)
# Not present in the original prototype at all (its classes — btn,
# btn-primary, container-fluid, vstack, col-lg-8 — rendered unstyled
# there too); added here purely so the submit button and layout are
# actually visible/usable rather than bare unstyled HTML.
_BOOTSTRAP_CSS = (
    '<link rel="stylesheet" '
    'href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css">'
)


# "Fill in correct responses" — shared by both page builders below.
_FILL_CORRECT_RESPONSES_JS = """  // "Fill in correct responses" — Moodle's own button, rebuilt here
  // (Michele's ask, 2026-09-09). The render reply already carries every
  // input's teacher answer in TYPED form, per field (samplesolution:
  // ans1, ans1_sub_0_0 for a matrix cell, an option key for a dropdown or
  // radio, one entry per ticked box for checkboxes; the *_val entries are
  // display-only and skipped). stackapicalls.js keeps that reply in
  // window.stackLastRenderInputs (its second vendored edit). Each field's
  // element is found the way the page's own validation finds it —
  // qprefix + inputPrefix + field name — and an 'input' event is fired so
  // the page validates the filled answer exactly as if it had been typed.
  // An EMPTY field name means the input itself (found 2026-09-29 on
  // U15.B01's numerical inputs: samplesolution {"": "80"}) — without this
  // the button looked for an element named "q1_stackapi_input_" and
  // silently filled nothing. A matrix cell's field is relative too
  // (_sub_0_0, the box being ans1_sub_0_0): with no input name in front,
  // no cell was found and matrices stayed empty (2026-11-18).
  function fillCorrectResponses(qprefix) {
    const inputs = (window.stackLastRenderInputs || {})[qprefix];
    if (!inputs) { return; }
    for (const [name, input] of Object.entries(inputs)) {
      if (name === 'remember' || !input.samplesolution) { continue; }
      for (const [field, value] of Object.entries(input.samplesolution)) {
        if (field.indexOf('_val') !== -1) { continue; }
        const key = field === '' ? name : (field.indexOf(name) === 0 ? field : name + field);
        const elements = document.getElementsByName(qprefix + inputPrefix + key);
        for (const element of Array.from(elements)) {
          if (element.type === 'checkbox' || element.type === 'radio') {
            element.checked = (String(element.value) === String(value));
          } else {
            element.value = value;
          }
          element.dispatchEvent(new Event('input', {bubbles: true}));
        }
      }
    }
  }

  // "Start again" — Moodle's preview button (Michele, 2026-09-30): the same
  // variant, every answer, validation, feedback and score cleared.
  function startAgain(qprefix) {
    const output = document.getElementById(qprefix + 'output');
    if (!output) { return; }
    output.querySelectorAll('input, textarea, select').forEach(function (el) {
      if (el.type === 'checkbox' || el.type === 'radio') { el.checked = false; }
      else if (el.tagName === 'SELECT') { el.selectedIndex = 0; }
      else if (el.type !== 'button' && el.type !== 'submit') { el.value = ''; }
    });
    document.querySelectorAll('[name^="' + qprefix + validationPrefix + '"], [name^="' + qprefix + feedbackPrefix + '"]')
      .forEach(function (el) { el.innerHTML = ''; el.classList.remove('validation', 'feedback'); });
    const specific = document.getElementById(qprefix + 'specificfeedback');
    if (specific) { specific.innerHTML = ''; specific.classList.remove('feedback'); }
    ['stackapi_score', 'stackapi_generalfeedback', 'stackapi_summary', 'stackapi_correct'].forEach(function (id) {
      const el = document.getElementById(qprefix + id);
      if (el) { el.style.display = 'none'; }
    });
    const validity = document.getElementById(qprefix + 'stackapi_validity');
    if (validity) { validity.innerText = ''; }
  }

  // Moodle's verdict beside the score after Submit — Correct, Partially
  // correct or Incorrect (Michele, 2026-09-30). The vendored script writes
  // the score as "x out of y" into <qprefix>score; this reads it back
  // whenever it changes and labels it, so the vendored file needs no edit.
  function labelCorrectness() {
    document.querySelectorAll('[id$="_score"]').forEach(function (scoreEl) {
      if (!scoreEl.id.endsWith('_score') || scoreEl.id.endsWith('stackapi_score')) { return; }
      const numbers = (scoreEl.innerText.match(/-?\\d+(\\.\\d+)?/g) || []).map(Number);
      const header = scoreEl.parentElement;
      let label = header.querySelector('.stack-verdict');
      if (!label) {
        label = document.createElement('span');
        label.className = 'stack-verdict';
        label.style.marginLeft = '0.6em';
        label.style.fontSize = '0.7em';
        label.style.padding = '0.15em 0.6em';
        label.style.borderRadius = '0.4em';
        label.style.color = '#fff';
        header.appendChild(label);
      }
      if (numbers.length < 2 || !numbers[1]) { label.style.display = 'none'; return; }
      const fraction = numbers[0] / numbers[1];
      const verdict = fraction >= 0.9999 ? ['Correct', '#1e7e34'] : fraction > 0 ? ['Partially correct', '#c77700'] : ['Incorrect', '#b02a37'];
      // Written only when it changes: this runs on every change to the page,
      // its own writes included, and an unconditional write would re-trigger
      // it for ever. (Style changes are attribute changes, not watched.)
      if (label.innerText !== verdict[0]) { label.innerText = verdict[0]; }
      label.style.background = verdict[1];
      label.style.display = 'inline-block';
    });
  }
  // The vendored page puts "Show new example question" in its own block,
  // as a big primary button at a different left edge from everything
  // else. Moved into the actions row and given the same small outline
  // style as its neighbours — its onclick is untouched, so it behaves
  // exactly as before. Called right after stackSetup(), which creates it.
  function arrangePreviewButtons() {
    const row = document.getElementById('stack-preview-actions');
    const button = document.querySelector('#q1_newquestionbutton input');
    if (!row || !button) { return; }
    button.className = 'btn btn-outline-secondary btn-sm';
    row.prepend(button);
    document.getElementById('q1_newquestionbutton').remove();
  }

  new MutationObserver(labelCorrectness).observe(document.documentElement, {subtree: true, childList: true, characterData: true});
"""

# The preview's secondary buttons, in ONE row under Submit (Michele,
# 2026-09-30: the buttons "do not look good" — Submit, "Show new example
# question" and these two sat at three different left edges, in two sizes
# and two styles). ms-3 lines the row up with Submit, which the vendored
# script indents the same way; arrangePreviewButtons() moves the vendored
# "Show new example question" button in here once the page is set up.
_FILL_BUTTON_HTML = """<div class="container-fluid" style="margin-top: 0.75em">
  <div id="stack-preview-actions" class="d-flex flex-wrap gap-2 ms-3">
  <input type="button" class="btn btn-outline-secondary btn-sm" value="Fill in correct responses"
         onclick="fillCorrectResponses('q1_')"
         title="Put the teacher's answer into every input, as Moodle's own button does — then Submit to see it graded."/>
  <input type="button" class="btn btn-outline-secondary btn-sm" value="Start again"
         onclick="startAgain('q1_')"
         title="Clear every answer, validation, feedback and the score — the same variant, as Moodle's own button does."/>
  </div>
</div>"""


def _read_asset(filename: str) -> str:
    with open(os.path.join(_ASSETS_DIR, filename), "r", encoding="utf-8") as f:
        return f.read()


# The XML as the preview renders it, and the other pure preview helpers,
# live in agents/preview_service.py (web app phase 0, 2026-10-07).
from agents.preview_service import prepared_preview_xml


@functools.lru_cache(maxsize=32)
def build_interactive_preview_html(xml: str, seed: int = None, language: str = None) -> str:
    """
    One self-contained HTML page for one draft's XML (the same
    <quiz><question type="stack">...</question></quiz> format everywhere
    else in this project uses) — real STACK inputs, live validation, and
    a Submit button that grades against the STACK API.

    `seed` forces one specific random variant (see with_preview_seed);
    None keeps whatever the question itself deploys, adding the default
    single seed if it deploys nothing.

    `language` shows a multilingual question in that language (see
    with_preview_language); None keeps STACK-API's own default.

    CACHED ON (xml, seed, language) — CONFIRMED REAL, LIVE (2026-07-23): the preview
    panel lives inside a Streamlit fragment that reruns on a timer (see
    ui/app.py's _render_active_session), and every rerun used to call this
    again even when the draft on screen hadn't changed at all. The
    returned HTML embeds a MathJax v2 and Bootstrap CDN <script>/<link>
    and a JS call that hits the STACK-API to render the question — so a
    rebuild isn't free, it's a full iframe teardown-and-reload (blank
    flash) plus a fresh CDN fetch and API round-trip. Michele reported the
    live effect: the whole UI going slow and flashing gray/white on a
    steady cadence. Caching means identical (xml, seed) reruns hand
    Streamlit the exact same HTML string back, so there's nothing new for
    the iframe to reload.
    """
    xml = prepared_preview_xml(xml, seed=seed, language=language)
    stack_api_base_url = StackApiClient().base_url

    stackapicalls_js = _read_asset("stackapicalls.js").replace("__STACK_API_BASE_URL__", stack_api_base_url)
    stackjsvle_js = _read_asset("stackjsvle.js")

    # </script> inside the embedded XML (unlikely in a math question, but
    # not impossible in raw CDATA-wrapped HTML) would otherwise terminate
    # this <script> block early — same escaping any framework doing
    # server-side JSON-into-<script> embedding needs.
    embedded_xml_js = json.dumps(xml).replace("</", "<\\/")

    return f"""
{_BOOTSTRAP_CSS}
{_MATHJAX_V2_SCRIPT}
<script>{stackjsvle_js}</script>
<script>{stackapicalls_js}</script>
<script>
  const EMBEDDED_QUESTION_XML = {embedded_xml_js};
  // Overrides stackapicalls.js's own getQuestionFile(), which fetch()es
  // a real question.xml URL — there is none here, the draft is already
  // in hand, so this just hands it straight to the same XML-parsing
  // logic (loadQuestionFromFile(), unmodified) that function normally
  // feeds with a fetch() response.
  function getQuestionFile(questionURL, questionName) {{
    return Promise.resolve(loadQuestionFromFile(EMBEDDED_QUESTION_XML, questionName));
  }}
{_FILL_CORRECT_RESPONSES_JS}
  window.addEventListener('load', function() {{
    stackSetup();
    arrangePreviewButtons();
    // stackSetup() alone only wires up the "show new example question"
    // button (see createQuestionBlocks() in stackapicalls.js) — nothing
    // calls send() to actually load the question until that button is
    // clicked. Firing it once here means the draft is visible
    // immediately, matching what clicking that button would do on a
    // fresh q1_-prefixed block (the only block on this page).
    send('question.xml', '', 'q1_');
  }});
</script>
<div class="container-fluid que stack" data-qfile="question.xml"></div>
{_FILL_BUTTON_HTML}
"""


# --- The live preview: one page that stays, the question swapped in place --
#
# Michele, 2026-09-29: the automatic preview "should refresh the live
# preview every 3 seconds or so, but make the transition smooth (not a
# flash from previous to new)". With build_interactive_preview_html every
# new version is a new HTML string, so Streamlit replaces the iframe: the
# old question vanishes, the page reloads its CDN scripts, and the new one
# appears only after STACK-API + MathJax, ~1s later — the flash.
#
# So the live preview is split in two:
#   - the HOST PAGE (build_live_preview_host_html) is the same string every
#     time, so Streamlit never replaces the iframe (measured on Streamlit
#     1.57: an unchanged st.iframe keeps its page across reruns);
#   - the question travels separately, in a hidden MAILBOX element on the
#     Streamlit page itself (preview_mailbox_html), which Streamlit
#     updates in place. The host page watches it — an st.iframe page is
#     same-origin with the app (checked: sandbox includes
#     allow-same-origin), so it can read window.parent.document — and when
#     the XML changes it renders the new version BEHIND a snapshot of the
#     old one, and fades the snapshot out once MathJax has typeset: a
#     crossfade, never a blank.

PREVIEW_MAILBOX_ID = "stack-preview-mailbox"


def preview_mailbox_html(xml: str) -> str:
    """
    The hidden element carrying the question the live preview should show
    — base64 in a data attribute, so no character in the XML can break
    the HTML or be touched by Streamlit's HTML sanitiser.
    """
    encoded = base64.b64encode(xml.encode("utf-8")).decode("ascii")
    return f'<div id="{PREVIEW_MAILBOX_ID}" data-xml="{encoded}" hidden></div>'


_LIVE_HOST_JS = """
  // The question on screen, as the XML the vendored script asks for.
  let currentXml = null;
  function getQuestionFile(questionURL, questionName) {
    return Promise.resolve(loadQuestionFromFile(currentXml, questionName));
  }

  function readMailbox() {
    try {
      const box = window.parent.document.getElementById('__MAILBOX_ID__');
      return box ? box.getAttribute('data-xml') : null;
    } catch (e) {
      return null;  // not same-origin after all: nothing to follow
    }
  }
  function decodeXml(encoded) {
    const bytes = Uint8Array.from(atob(encoded), c => c.charCodeAt(0));
    return new TextDecoder('utf-8').decode(bytes);
  }

  // A picture of the question as it is now, laid exactly over it: plain
  // copies, no ids or names (the vendored script finds its elements by id
  // and collects answers by input name), so nothing reads or clicks it.
  function snapshotOver(block) {
    const snap = block.cloneNode(true);
    snap.querySelectorAll('[id]').forEach(el => el.removeAttribute('id'));
    snap.querySelectorAll('[name]').forEach(el => el.removeAttribute('name'));
    snap.style.position = 'absolute';
    snap.style.top = block.offsetTop + 'px';
    snap.style.left = block.offsetLeft + 'px';
    snap.style.width = block.offsetWidth + 'px';
    snap.style.background = getComputedStyle(document.body).backgroundColor || '#fff';
    snap.style.zIndex = '5';
    snap.style.pointerEvents = 'none';
    snap.style.transition = 'opacity 250ms ease';
    document.body.appendChild(snap);
    return snap;
  }

  let rendering = false;
  let pending = null;
  let shown = null;

  function render(encoded) {
    rendering = true;
    shown = encoded;
    const block = document.querySelector('.que');
    const output = document.getElementById('q1_output');
    const errors = document.getElementById('q1_errors');
    const snap = (currentXml !== null && block) ? snapshotOver(block) : null;
    currentXml = decodeXml(encoded);

    // send() adds one more Submit listener every time it runs; a clean
    // copy of the button keeps Submit to exactly one grading call.
    const qtext = document.getElementById('q1_stackapi_qtext');
    const submit = qtext && qtext.querySelector('input[type="button"]');
    if (submit) submit.replaceWith(submit.cloneNode(true));

    let finished = false;
    const finish = () => {
      if (finished) return;
      finished = true;
      observer.disconnect();
      if (snap) {
        snap.style.opacity = '0';
        setTimeout(() => snap.remove(), 300);
      }
      rendering = false;
      if (pending !== null && pending !== shown) {
        const next = pending;
        pending = null;
        render(next);
      }
    };
    // The new question is in once send() writes it (or an error): then
    // wait for the typesetting send() queued, and fade the old one out.
    const observer = new MutationObserver(() => MathJax.Hub.Queue(finish));
    if (output) observer.observe(output, {childList: true, subtree: true, characterData: true});
    if (errors) observer.observe(errors, {childList: true, subtree: true, characterData: true});
    setTimeout(finish, 8000);  // never leave the old picture up for good
    send('question.xml', '', 'q1_');
  }

  function follow() {
    const encoded = readMailbox();
    if (!encoded || encoded === shown) return;
    if (rendering) { pending = encoded; return; }
    render(encoded);
  }

  window.addEventListener('load', function() {
    stackSetup();
    arrangePreviewButtons();
    follow();
    setInterval(follow, 300);
  });
"""


@functools.lru_cache(maxsize=1)
def build_live_preview_host_html() -> str:
    """
    The live preview's page — identical on every call (cached, and built
    from nothing that changes per question), which is the point: see the
    section comment above. The question comes from the mailbox.
    """
    stackapicalls_js = _read_asset("stackapicalls.js").replace("__STACK_API_BASE_URL__", StackApiClient().base_url)
    stackjsvle_js = _read_asset("stackjsvle.js")
    host_js = _LIVE_HOST_JS.replace("__MAILBOX_ID__", PREVIEW_MAILBOX_ID)
    return f"""
{_BOOTSTRAP_CSS}
{_MATHJAX_V2_SCRIPT}
<script>{stackjsvle_js}</script>
<script>{stackapicalls_js}</script>
<script>
{_FILL_CORRECT_RESPONSES_JS}
{host_js}
</script>
<div class="container-fluid que stack" data-qfile="question.xml"></div>
{_FILL_BUTTON_HTML}
"""
