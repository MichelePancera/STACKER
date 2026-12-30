/*
 * "Its variants, side by side", folded under a question's preview: the first six as a student sees them, each with its
 * right answers, six more at a press (2026-12-30: two STACK experts wanted to see that the numbers are neat without
 * pressing New variant ten times). Drawn when it is opened, in a frame like the preview's own (public/preview/frame.js,
 * "glance"), since the question's HTML never goes on the app's page. Two that come out the same say so.
 */
import { useEffect, useRef, useState } from "react";
import { api, type ApiError } from "../api";
import { Button } from "../components/ui";
import { keepRender, keptRender } from "./previewMemory";

const AT_ONCE = 6;     // cards a press
const TOGETHER = 2;    // asked of STACK at the same time: the preview itself must stay quick

export function VariantsSideBySide({ previewId, seeds, language, onPick, onDrop }: {
  previewId: string; seeds: number[]; language: string | null; onPick: (seed: number) => void;
  /* In the editor: this one is not for students (T56, 2026-12-30: which seeds to keep had to be worked out and typed). */
  onDrop?: (seed: number) => void;
}) {
  const [open, setOpen] = useState(false);
  return (
    <details className="fold fold--boxed" open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>Its variants, side by side <span className="fold__sum">the numbers students get, and the right answers</span></summary>
      <div className="fold__body">{open ? <Cards key={`${previewId}|${language}|${!!onDrop}`} previewId={previewId} seeds={seeds} language={language} onPick={onPick} onDrop={onDrop} /> : null}</div>
    </details>
  );
}

function Cards({ previewId, seeds, language, onPick, onDrop }: { previewId: string; seeds: number[]; language: string | null; onPick: (seed: number) => void; onDrop?: (seed: number) => void }) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [loads, setLoads] = useState(0);
  const [height, setHeight] = useState(120);
  const [upTo, setUpTo] = useState(AT_ONCE);
  const [done, setDone] = useState(0);
  const [same, setSame] = useState<Set<string>>(new Set());   // what the drawn ones show: ten variants were four questions, and nothing said so (T49, 2026-12-30)
  const pick = useRef(onPick);
  useEffect(() => { pick.current = onPick; }, [onPick]);
  const drop = useRef(onDrop);
  useEffect(() => { drop.current = onDrop; }, [onDrop]);
  const canDrop = !!onDrop && seeds.length > 1;
  const wanted = seeds.slice(0, upTo);
  useEffect(() => {
    const onMessage = (event: MessageEvent) => {
      if (!frame.current || event.source !== frame.current.contentWindow) return;
      const m = event.data as { type?: string; px?: unknown; seed?: unknown };
      if (m?.type === "ready") setLoads((n) => n + 1);
      else if (m?.type === "height" && typeof m.px === "number") setHeight(Math.max(80, Math.min(m.px, 20000)));
      else if (m?.type === "pick" && typeof m.seed === "number") pick.current(m.seed);
      else if (m?.type === "drop" && typeof m.seed === "number") drop.current?.(m.seed);
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, []);
  useEffect(() => {
    if (!loads) return;
    let live = true;
    const post = (message: unknown) => frame.current?.contentWindow?.postMessage(message, "*");
    post({ type: "glance", seeds: wanted, canDrop });   // a place for each, those already drawn kept
    setDone(0);
    setSame(new Set());
    const queue = [...wanted];
    const next = async (): Promise<void> => {
      const seed = queue.shift();
      if (seed === undefined || !live) return;
      try {
        const reply = keptRender(previewId, seed, language) ?? await api.render(previewId, seed, language);
        keepRender(previewId, seed, language, reply);
        if (live) post({ type: "glance-one", seed, reply });
        const shows = String(reply.questionrender) + JSON.stringify(Object.values((reply.questioninputs ?? {}) as Record<string, { samplesolution?: unknown }>).map((i) => i.samplesolution));
        if (live) setSame((all) => new Set(all).add(shows));
      } catch (e) {
        if (live) post({ type: "glance-one", seed, problem: (e as ApiError).detail || "STACK couldn't draw it." });
      }
      if (live) setDone((n) => n + 1);
      return next();
    };
    for (let i = 0; i < TOGETHER; i++) void next();
    return () => { live = false; };
    // The seeds of a prepared question never change: `previewId` names them.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loads, upTo, previewId, language]);
  return (
    <div className="stack-s">
      {canDrop ? <p className="hint">Leave out a variant you don't like: students get only the others, once this is in your bank.</p> : null}
      <p className="muted small" role="status">{done < wanted.length ? `Drawing ${wanted.length} variants…` : wanted.length < seeds.length ? `${wanted.length} of ${seeds.length} variants.` : `All ${seeds.length} variants.`}
        {done >= wanted.length && same.size && same.size < wanted.length ? <b> Only {same.size} {same.size === 1 ? "is" : "are"} different: students next to each other can get the same one.</b> : null}</p>
      <iframe ref={frame} className="preview-iframe" title="The question's variants, side by side" src="/preview/frame.html" sandbox="allow-scripts" style={{ height }} />
      {wanted.length < seeds.length ? <div><Button size="sm" disabled={done < wanted.length} onClick={() => setUpTo((n) => n + AT_ONCE)}>Show more variants</Button></div> : null}
    </div>
  );
}
