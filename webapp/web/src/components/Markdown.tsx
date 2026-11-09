/*
 * A small Markdown reader, for a bank's description (its README.md, pages/OverviewPage.tsx).
 * It draws React elements, never raw HTML, so nothing in the file can run on the page: a <script>
 * in a README shows as text. It reads what READMEs use: headings, paragraphs, lists (- * 1.),
 * quotes (>), code blocks (```), rules (---), and inside a line `code`, **bold**, *italic* and
 * [links](https://…) (only http, https and mailto; a link opens outside the app). Anything else
 * shows as the text it is.
 *
 * Headings start one size down from the page's (a README's "# Title" is a card's heading here,
 * not a second page title).
 */
import type { ReactNode } from "react";

type Block =
  | { kind: "heading"; level: number; text: string }
  | { kind: "paragraph"; text: string }
  | { kind: "list"; ordered: boolean; items: string[] }
  | { kind: "quote"; text: string }
  | { kind: "code"; text: string }
  | { kind: "rule" };

const HEADING = /^(#{1,6})\s+(.*?)\s*#*\s*$/;
const BULLET = /^\s*[-*+]\s+(.*)$/;
const NUMBERED = /^\s*\d+[.)]\s+(.*)$/;
const RULE = /^\s*([-*_])(\s*\1){2,}\s*$/;
const FENCE = /^\s*(```|~~~)/;

export function readBlocks(source: string): Block[] {
  const lines = source.replace(/\r\n?/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    const fence = FENCE.exec(line);
    if (fence) {
      const body: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith(fence[1])) body.push(lines[i++]);
      i++; // the closing fence (or the end)
      blocks.push({ kind: "code", text: body.join("\n") });
      continue;
    }
    const heading = HEADING.exec(line);
    if (heading) { blocks.push({ kind: "heading", level: heading[1].length, text: heading[2] }); i++; continue; }
    if (RULE.test(line)) { blocks.push({ kind: "rule" }); i++; continue; }
    if (line.trimStart().startsWith(">")) {
      const body: string[] = [];
      while (i < lines.length && lines[i].trimStart().startsWith(">")) body.push(lines[i++].trimStart().replace(/^>\s?/, ""));
      blocks.push({ kind: "quote", text: body.join(" ") });
      continue;
    }
    const ordered = NUMBERED.test(line);
    if (ordered || BULLET.test(line)) {
      const pattern = ordered ? NUMBERED : BULLET;
      const items: string[] = [];
      while (i < lines.length && lines[i].trim()) {
        const item = pattern.exec(lines[i]);
        if (item) items.push(item[1]);
        else if (items.length && /^\s+\S/.test(lines[i])) items[items.length - 1] += " " + lines[i].trim(); // a wrapped item
        else break;
        i++;
      }
      blocks.push({ kind: "list", ordered, items });
      continue;
    }
    const body: string[] = [];
    while (i < lines.length && lines[i].trim() && !HEADING.test(lines[i]) && !FENCE.test(lines[i])
      && !BULLET.test(lines[i]) && !NUMBERED.test(lines[i]) && !lines[i].trimStart().startsWith(">") && !RULE.test(lines[i])) {
      body.push(lines[i++].trim());
    }
    blocks.push({ kind: "paragraph", text: body.join(" ") });
  }
  return blocks;
}

/* Inside a line: `code` first (nothing inside it is read), then links, bold, italic. */
const INLINE = /(`[^`]+`)|\[([^\]]+)\]\(([^)\s]+)\)|(\*\*|__)(.+?)\4|(\*|_)([^*_]+?)\6/g;

function safeHref(href: string): string | null {
  return /^(https?:|mailto:)/i.test(href) ? href : null;
}

export function inline(text: string, key = "i"): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  let n = 0;
  for (const m of text.matchAll(INLINE)) {
    const at = m.index ?? 0;
    if (at > last) out.push(text.slice(last, at));
    const k = `${key}-${n++}`;
    if (m[1]) out.push(<code key={k}>{m[1].slice(1, -1)}</code>);
    else if (m[2] !== undefined) {
      const href = safeHref(m[3]);
      out.push(href ? <a key={k} href={href} target="_blank" rel="noreferrer">{inline(m[2], k)}</a> : <span key={k}>{inline(m[2], k)}</span>);
    } else if (m[5] !== undefined) out.push(<strong key={k}>{inline(m[5], k)}</strong>);
    else if (m[7] !== undefined) out.push(<em key={k}>{m[7]}</em>);
    last = at + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

export function Markdown({ source, className }: { source: string; className?: string }) {
  return (
    <div className={["markdown", className].filter(Boolean).join(" ")}>
      {readBlocks(source).map((b, i) => {
        const k = `b${i}`;
        switch (b.kind) {
          case "heading": {
            const Tag = (b.level <= 1 ? "h3" : b.level === 2 ? "h4" : "h5") as "h3" | "h4" | "h5";
            return <Tag key={k}>{inline(b.text, k)}</Tag>;
          }
          case "paragraph": return <p key={k}>{inline(b.text, k)}</p>;
          case "quote": return <blockquote key={k}>{inline(b.text, k)}</blockquote>;
          case "code": return <pre key={k}><code>{b.text}</code></pre>;
          case "rule": return <hr key={k} />;
          case "list": {
            const items = b.items.map((item, j) => <li key={`${k}-${j}`}>{inline(item, `${k}-${j}`)}</li>);
            return b.ordered ? <ol key={k}>{items}</ol> : <ul key={k}>{items}</ul>;
          }
        }
      })}
    </div>
  );
}
