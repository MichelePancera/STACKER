/*
 * A formula in a message, drawn as mathematics (2026-12-28: the assistants write \(x^2-2x-8\), and the chat
 * showed the code). Temml (MIT) turns LaTeX into MathML, which the browser draws itself: no fonts to
 * load, nothing off this server. It is fetched the first time a formula is met. A formula it can't
 * read stays as it was written. A question's own {@a@} is drawn as a: the value is STACK's to give. Built as elements by Temml, `trust` off: a message can't put a link
 * or a style of its own on the page. The student preview keeps MathJax, which is what Moodle uses.
 */
import { useLayoutEffect, useRef } from "react";

type Temml = { render: (tex: string, into: HTMLElement, options: Record<string, unknown>) => void };
let loaded: Temml | null = null;
let loading: Promise<Temml> | null = null;
const temml = () => (loading ??= import("temml").then((m) => (loaded = (m.default ?? m) as unknown as Temml)));

export function Maths({ tex, display }: { tex: string; display?: boolean }) {
  const place = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    let live = true;
    const draw = (t: Temml) => {
      if (!live || !place.current) return;
      try {
        t.render(tex.replace(/\{@(.+?)@\}/g, "{$1}"), place.current, { displayMode: !!display, throwOnError: true, trust: false });
      } catch {
        place.current.textContent = tex;
      }
    };
    if (loaded) draw(loaded); else temml().then(draw, () => undefined);
    return () => { live = false; };
  }, [tex, display]);
  return <span ref={place} className={display ? "maths maths--display" : "maths"}>{tex}</span>;
}
