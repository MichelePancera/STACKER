/*
 * The editor's colours (Michele, 2026-09-29 in the Streamlit app, ui/editor_highlight.py;
 * brought over 2026-10-13): what the markup is stands out from the plain text while you type.
 *
 *   "text" (question text, feedback, notes, a tree as text):
 *     [[ ... ]]                  STACK blocks and tags: [[input:ans1]], [[lang ...]]     t-block
 *     \( ... \)  \[ ... \]       LaTeX maths                                             t-tex
 *     {@ ... @}  {# ... #}       CAS injections, inside maths too                        t-cas
 *     <p>  </b>  <br/>           HTML tags; <!-- ... --> HTML comments                   t-html, t-com
 *   "cas" (question and feedback variables, in Maxima):
 *     comments (slash-star ... star-slash)                                               t-com
 *     "..."                      strings                                                 t-html
 *
 * Colour only (editor.css), never bold or italic: those change the letters' widths, and the
 * coloured copy under the box would drift out of line with the cursor.
 */

export type Syntax = "text" | "cas";
export type Kind = "block" | "tex" | "cas" | "html" | "com";
export interface Piece { text: string; kind?: Kind; inner?: Piece[] }

// One pass, in priority order. An unclosed \( runs to the next \): while typing that shows the
// unbalanced span, which is useful rather than wrong. An HTML tag is a name followed only by
// name="value" attributes, so Maxima's `a<b and b>a` isn't taken for one (ui/editor_highlight.py).
const TEXT = /(\\\([\s\S]*?\\\)|\\\[[\s\S]*?\\\])|(\{@[\s\S]*?@\}|\{#[\s\S]*?#\})|(\[\[[\s\S]*?\]\])|(<!--[\s\S]*?(?:-->|$))|(<\/?[A-Za-z][A-Za-z0-9]*(?:\s+[A-Za-z_:][-A-Za-z0-9_:.]*\s*=\s*(?:"[^"\n]*"|'[^'\n]*'))*\s*\/?>)/g;
const CAS_INSIDE = /(\{@[\s\S]*?@\}|\{#[\s\S]*?#\})/;
// A comment not closed yet runs to the end, as Maxima reads it.
const CAS = /(\/\*[\s\S]*?(?:\*\/|$))|("(?:[^"\\]|\\[\s\S])*"?)/g;

export function piecesOf(text: string, syntax: Syntax): Piece[] {
  const out: Piece[] = [];
  const re = syntax === "cas" ? CAS : TEXT;
  re.lastIndex = 0;
  let last = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text)) !== null) {
    if (!m[0]) { re.lastIndex++; continue; }
    if (m.index > last) out.push({ text: text.slice(last, m.index) });
    if (syntax === "cas") out.push({ text: m[0], kind: m[1] ? "com" : "html" });
    else if (m[1]) {
      const inner = m[1].split(CAS_INSIDE).map((part, i) => (i % 2 ? { text: part, kind: "cas" as const } : { text: part }));
      out.push({ text: m[1], kind: "tex", inner });
    } else out.push({ text: m[0], kind: m[2] ? "cas" : m[3] ? "block" : m[4] ? "com" : "html" });
    last = re.lastIndex;
  }
  if (last < text.length) out.push({ text: text.slice(last) });
  return out;
}
