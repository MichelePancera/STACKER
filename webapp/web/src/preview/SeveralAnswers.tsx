/*
 * "Try several answers at once", folded under a question's preview: an answer a line, and what each one gets, side by
 * side (2026-12-30: a STACK expert with four answers and four marks in mind typed them one at a time in the preview).
 * Marked by STACK on the variant on screen, as Check does. For a question of several boxes the answers of a line are
 * separated by ; in the boxes' order. Only for boxes one types in: a choice or a matrix is tried in the preview.
 *
 * The feedback is teachers' HTML, and this is the app's own page: only its text is shown (the preview draws it whole).
 */
import { useEffect, useRef, useState } from "react";
import { api, type ApiError, type StackReply } from "../api";
import { Maths } from "../components/Maths";
import { Button } from "../components/ui";
import { severalBefore } from "./previewMemory";

const TOGETHER = 2;   // asked of STACK at the same time: the preview itself must stay quick
const MOST = 30;
const SETTLED = 2000;   // ms without a change before they are marked again: the editor's preview follows each word

type Inputs = Record<string, { samplesolution?: Record<string, unknown>; render?: string }>;
/* One answer tried, as a question test says it: what goes in each box, and how each tree ended. */
export type TriedAnswer = { typed: string; answers: Record<string, string>; ended: Record<string, { note: string; score: number; penalty: number } | null> };
/* `parts`: for a question of several trees, each one's own mark and words (T31, 2026-12-31: one total, and "Correct answer, well
 * done." twice in a row, said nothing about which part a student had lost). */
type Row = { tried?: TriedAnswer; typed: string; mark?: string; tone?: string; says?: string; parts?: { name: string; mark: string; says: string }[] };

/* The boxes one types in, or none when one of them is something else. */
export function typedBoxes(reply: StackReply | null): string[] {
  const inputs = (reply?.questioninputs ?? {}) as Inputs;
  const names = Object.keys(inputs).filter((n) => n !== "remember");
  const plain = names.every((n) => /<input[^>]*type="text"|<textarea/.test(inputs[n].render ?? "") && !/_sub_\d+_\d+/.test(inputs[n].render ?? ""));
  return plain && names.length <= 4 ? names : [];
}

/* A space where a paragraph ends: "Incorrect answer." and the teacher's own words ran together (T43, 2026-12-30). */
const textOf = (html: unknown) => (new DOMParser().parseFromString(String(html ?? "").replace(/<\/(?:p|div|li|h\d|td)>|<br\s*\/?>/gi, "$& "), "text/html").body.textContent ?? "").replace(/\s+/g, " ").trim();

/* STACK's words, with their mathematics drawn: a table of "\dfrac{dy}{y}" is nobody's feedback (T31, 2026-12-30). */
function Told({ text }: { text: string }) {
  return <>{text.split(/(\\\(.+?\\\)|\\\[.+?\\\])/).map((part, i) => (i % 2 ? <Maths key={i} tex={part.slice(2, -2)} /> : part))}</>;
}

/* The boxes STACK refused ("ans2: 54.6*exp(-x^2) [invalid]"): their part isn't marked, and only the box itself says why.
 * Without this a decimal where decimals aren't allowed looked like a mark lost without a word. */
const refused = (reply: StackReply, boxes: string[]) =>
  boxes.filter((b) => new RegExp(`(?:^|; )${b}: [^;]*\\[invalid\\]`).test(String(reply.responsesummary ?? "")));
const whyRefused = (reply: StackReply) =>
  [...new DOMParser().parseFromString(String(reply.validation ?? ""), "text/html").querySelectorAll(".stackinputerror")].map((e) => textOf(e.innerHTML)).join(" ");

function read(typed: string, reply: StackReply): Row {
  if (!reply.isgradable) return { typed, mark: "Not marked", tone: "warning", says: "Not accepted as typed: the student loses nothing, and is told why." };
  const total = Number((reply.scoreweights as { total?: number } | undefined)?.total ?? 1), score = Number(reply.score ?? 0);
  const general = textOf(reply.specificfeedback).replace(/\[\[feedback:\w+\]\]/g, "").trim();
  const trees = Object.entries((reply.prts ?? {}) as Record<string, unknown>);
  const weights = (reply.scoreweights ?? {}) as Record<string, number>;
  const results = (reply.prtresults ?? {}) as Record<string, { score: number | null }>;
  const parts = trees.length < 2 ? undefined : trees.map(([name, html]) => {
    const got = results[name]?.score, of = Number(weights[name] ?? 0) * total;
    return { name, says: textOf(html), mark: got === null || got === undefined ? "not marked" : of ? `${(Number(got) * of).toFixed(2)} of ${of.toFixed(2)}` : "" };
  });
  const said = parts ? general : [general, ...trees.map(([, html]) => textOf(html))].filter(Boolean).join(" ");
  return { parts, typed, mark: `${(score * total).toFixed(2)} of ${total.toFixed(2)}`, tone: score >= 0.9999 ? "ok" : score > 0 ? "warning" : "bad", says: said };
}

const endedOf = (reply: StackReply): TriedAnswer["ended"] =>
  Object.fromEntries(Object.entries((reply.prtresults ?? {}) as Record<string, { score: number | null; penalty: number | null; prtanswernotes?: string[] }>).map(([prt, r]) => {
    const note = r.prtanswernotes?.at(-1);
    return [prt, r.score === null || !note ? null : { note, score: Number(r.score), penalty: Number(r.penalty ?? 0) }];
  }));

export function SeveralAnswers({ previewId, seed, language, boxes, onKeep, memory }: {
  memory: string;   // the question, to find the answers again when its preview is drawn anew
  previewId: string; seed: number; language: string | null; boxes: string[];
  onKeep?: (tried: TriedAnswer[]) => void;   // the editor: they become question tests
}) {
  const before = severalBefore.get(memory);
  const [text, setText] = useState(before?.text ?? "");
  const [rows, setRows] = useState<Row[]>(((before?.rows ?? []) as Row[]).filter((r) => r.mark));
  const shown = `${previewId}|${seed}`;
  const [of, setOf] = useState(before?.of ?? shown);   // the version and variant the rows were marked on
  useEffect(() => { if (memory && (text || rows.length)) severalBefore.set(memory, { text, rows, of }); }, [memory, text, rows, of]);
  const [running, setRunning] = useState(false);
  const round = useRef(0);
  const tried = rows.flatMap((r) => r.tried ?? []);
  const lines = text.split("\n").map((l) => l.trim()).filter(Boolean).slice(0, MOST);
  const go = async (lines: string[]) => {
    const mine = ++round.current;
    setRunning(true);
    setOf(shown);
    setRows(lines.map((typed) => ({ typed })));
    const queue = lines.map((typed, i) => ({ typed, i }));
    const next = async (): Promise<void> => {
      const one = queue.shift();
      if (!one || mine !== round.current) return;
      const parts = boxes.length > 1 ? one.typed.split(";").map((p) => p.trim()) : [one.typed];
      let row: Row;
      const answers = Object.fromEntries(boxes.map((b, n) => [b, parts[n] ?? ""]));
      try {
        const reply = await api.grade(previewId, seed, language, answers);
        row = { ...read(one.typed, reply), tried: reply.isgradable ? { typed: one.typed, answers, ended: endedOf(reply) } : undefined };
        const why: string[] = [];
        // Nothing marked at all: the reply names no box, so each is asked. x/(1+x^2)^0.5 was "not accepted", and why wasn't said (T51, 2026-12-30).
        const named = refused(reply, boxes);
        for (const box of named.length || reply.isgradable ? named : boxes.filter((b) => answers[b])) {
          const said = whyRefused(await api.validate(previewId, seed, language, answers, box));
          if (said || named.length) why.push(`${boxes.length > 1 ? `${box} isn't marked: ` : ""}${said}`);
        }
        // STACK's parser speaks to itself ("Expected "ATOM", received "-""): what the teacher can do about it (T44, 2026-12-30).
        if (why.some((w) => /Expected ".*received/.test(w))) why.push("(STACK's own words, the same in Moodle: say in the question how to type this answer, or show an example in its box.)");
        if (why.length) row = { ...row, tone: "warning", says: [row.says, ...why].filter(Boolean).join(" ") };
      }
      catch (e) { row = { typed: one.typed, mark: "Not marked", tone: "warning", says: (e as ApiError).detail || "STACK didn't answer." }; }
      if (mine === round.current) setRows((all) => all.map((r, i) => (i === one.i ? row : r)));
      return next();
    };
    await Promise.all(Array.from({ length: TOGETHER }, next));
    if (mine === round.current) setRunning(false);
  };
  // Another version or variant on screen: marked again by themselves. The old marks beside the new question said that a
  // correction hadn't been made, and it was asked for twice (T36, 2026-12-31).
  const stale = rows.length > 0 && of !== shown;
  const again = useRef(() => undefined as void);
  useEffect(() => { again.current = () => void go(rows.map((r) => r.typed)); });
  useEffect(() => {
    if (!stale) return;
    const soon = window.setTimeout(() => again.current(), SETTLED);
    return () => window.clearTimeout(soon);
  }, [stale, shown]);
  return (
    <details className="fold fold--boxed" open={rows.length ? true : undefined}>
      <summary>Try several answers at once <span className="fold__sum">an answer a line, and what each one gets</span></summary>
      <div className="fold__body">
        <label className="label small" htmlFor={`several-${previewId}`}>Answers, one a line{boxes.length > 1 ? `; ${boxes.length} boxes, separated by ;` : ""}</label>
        <textarea id={`several-${previewId}`} className="textarea" rows={4} aria-label={`Answers, one a line${boxes.length > 1 ? `; ${boxes.length} boxes, separated by ;` : ""}`} value={text} onChange={(e) => setText(e.target.value)}
          placeholder={boxes.length > 1 ? "2; -3\n-3; 2" : "(x+2)*(x+3)\nx^2+5*x+6"} />
        <div><Button size="sm" onClick={() => void go(lines)} loading={running} loadingLabel="Marking…" disabled={!lines.length} reason={lines.length ? undefined : "Type an answer first"}>Mark them all</Button></div>
        {stale ? <p className="row-s small" role="status"><span className="pulse pulse--live" aria-hidden="true" />The question on screen has changed: these are being marked again.</p> : null}
        {rows.length ? (
          <table className="marking"><thead><tr><th scope="col">Answer</th><th scope="col">Mark</th><th scope="col">What the student is told</th></tr></thead>
            <tbody>{rows.map((r, i) => (
              <tr key={i}><td><code>{r.typed}</code></td><td>{r.mark ? <span className={r.tone === "warning" ? "small" : `${r.tone} small`}>{r.mark}</span> : <span className="muted small">…</span>}</td>
                <td className="small">{r.parts?.map((p) => (
                  <p key={p.name}><b>{p.name}</b>{p.mark ? ` · ${p.mark}` : ""}{p.says ? <>: <Told text={p.says} /></> : null}</p>))}
                  <Told text={r.says ?? ""} /></td></tr>))}</tbody></table>
        ) : null}
        {onKeep && tried.length && !running && !stale ? (
          <div><Button size="sm" icon="plus" onClick={() => onKeep(tried)}>{tried.length === 1 ? "Keep it as a question test" : `Keep these ${tried.length} as question tests`}</Button></div>
        ) : null}
        <p className="muted small">Marked by STACK on variant {seed}, the one in the preview.</p>
      </div>
    </details>
  );
}
