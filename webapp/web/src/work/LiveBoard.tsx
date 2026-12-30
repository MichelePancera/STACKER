/*
 * A question while it is being written, on the editor's own page: the same form, filling in by itself and locked, beside
 * the same preview, and over them what has happened so far (the questions like it in the banks, the answers tried, the
 * students). When the writing is over the page is the editor, on that question: nothing moves, the form unlocks
 * (Michele, 2026-12-29: "the page of the work in progress should then become the normal editing and preview").
 *
 * WritingPage is that page (/banks/<bank>/new/write?writing=1, pages/WritingPage.tsx); LiveBoard is its body, and
 * stands in the conversation's page too, where a planned question is written.
 * What it shows comes from the sitting's events (agents/draft_parts.py, first_look.py, close_by.py); nothing is decided here.
 */
import { useEffect, useMemo, useState, type ReactNode } from "react";
import type { Section } from "../api";
import { inline } from "../chat/ChatPanel";
import { useNow, useServerOffset } from "../chat/clock";
import { clock } from "../chat/transcript";
import type { ConversationData } from "../chat/conversation";
import { Badge, Button, Icon } from "../components/ui";
import { nameIn, type Box } from "../editor/editState";
import { CodeBox } from "../editor/fields";
import { InputSection, QuestionTests } from "../editor/KeyedSection";
import { PrtSection } from "../editor/PrtSection";
import { useAllFields } from "../editor/whichForm";
import { WordsForm } from "../editor/WordsForm";
import { StudentPreview } from "../preview/StudentPreview";
import { usePreparedRecord } from "../preview/usePreparedRecord";
import { Guarded } from "../shell/Broken";
import { setHidden, useHidden, type Work } from "./liveWorkState";

interface Item { id: string; name: string; state: "done" | "now" | "todo"; show: ReactNode; hint: string }

const nothing = () => undefined;

/* A question's text for reading: a box for each value STACK will put in, a line for each answer box. */
function asWords(text: string): string {
  const plain = text.replace(/\{[@#][\s\S]*?[@#]\}/g, "\\square ").replace(/\[\[input:\w+\]\]/g, " ____ ").replace(/\[\[[^\]]*\]\]/g, "")
    .replace(/<\/(p|div|li|h\d|tr)>|<br\s*\/?>/g, "\n").replace(/<[^>]*>?/g, "").replace(/&nbsp;/g, " ").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
  const open = plain.lastIndexOf("\\(");   // half a formula waits for its end
  return open > plain.lastIndexOf("\\)") ? plain.slice(0, open) : plain;
}

function Lines({ text }: { text: string }) {
  return <div className="live-work__text">{text.split("\n").filter((l) => l.trim()).map((l, i) => <p key={i}>{inline(l)}</p>)}</div>;
}

/* An answer tried, from the build's own line ("model answer: ans1 = 3: prt1 1 (prt1-1-T)"): what was typed and its marks. */
function Tried({ line }: { line: string }) {
  const at = line.lastIndexOf(": ");
  const outcome = line.slice(at + 2).replace(/ \([^()]*\)/g, "");
  const marks = [...outcome.matchAll(/\w+ ([\d.]+)(?=,|$| on all)/g)].map((m) => Number(m[1]));
  if (at < 0 || !marks.length) return <span>{line.replace(/ \([^()]*-\d+-[TF][^()]*\)/g, "")}</span>;
  const all = marks.every((m) => m >= 1), none = marks.every((m) => m === 0);
  return <><span>{line.slice(0, at)}</span><Badge tone={all ? "success" : none ? "" : "accent"}>
    {all ? "full marks" : none ? "no marks" : marks.map((m) => `${Math.round(m * 100)}%`).join(", ")}</Badge></>;
}

/* What the author is thinking: its last thought, in one calm place. All of it is for whoever asks: a page of it, scrolling, was read
   as "something I should follow" (evals T17, 2026-12-29). */
function Thinking({ text }: { text: string }) {
  // The last one it finished, and that says something: half a sentence, or "Next", told nothing and changed twice a second.
  const thoughts = text.split("\n").filter((l) => l.trim());
  const whole = text.endsWith("\n") ? thoughts : thoughts.slice(0, -1);
  const last = [...whole].reverse().find((l) => l.trim().length > 30) ?? (thoughts[thoughts.length - 1]?.length > 30 ? thoughts[thoughts.length - 1] : "");
  if (!last) return null;
  return (
    <div className="stack-s live-thought">
      <p key={last}>{inline(last)}</p>
      {thoughts.length > 1 ? <details><summary className="small">All it thought so far</summary><Lines text={text} /></details> : null}
    </div>
  );
}

/*
 * What STACK found in the last try, as a teacher would say it: the answer typed and the mark it got. From the checks' own words
 * (agents/stack_api_client.py: "input 'ans1': entered '2*x' (...)", "got score 0.5 (expected 1)"); "" when they say something else.
 */
export function wrongInWords(wrong: string): string {
  const first = wrong.split(/; ?Seed \d+:|; variant /)[0];
  const typed = [...first.matchAll(/input '\w+': entered '([^']*)'/g)].map((m) => m[1]).filter(Boolean);
  const mark = /got score ([\d.]+) \(expected ([\d.]+)\)/.exec(first);
  if (!typed.length || !mark) return "";
  const said = (m: string) => (Number(m) >= 1 ? "full marks" : Number(m) === 0 ? "no marks" : `${Math.round(Number(m) * 100)}% of the marks`);
  return `The answer ${typed.join(" and ")} gets ${said(mark[1])}, and should get ${said(mark[2])}.`;
}

/*
 * The road, whole from the start: written, tried in STACK, with the students and the Planner when they are asked. A step begun never
 * goes back to waiting: a second try is part of trying it. (It grew a chip at a time and jumped from "works" to "testing" and
 * "putting it right": "a status that moved backwards", evals T17, 2026-12-29.)
 */
function stepsOf(work: Work): Item[] {
  const items: Item[] = [];
  if (work.cards.length) {
    items.push({ id: "banks", name: `${work.cards.length} like it in the banks`, state: "done", hint: "Questions close to yours, found in your banks and the open ones: the new one may start from the closest",
      show: <ul className="live-work__cards">{work.cards.map((c) => (
        <li key={c.title + c.where}><b>{c.title}</b><span className="muted small">{c.where}</span>{c.asks ? <p className="small">{inline(asWords(c.asks))}</p> : null}</li>))}</ul> });
  }
  const again = work.attempt > 1;
  const tried = work.trying || work.testing || again || !!work.wrong || work.tried.length > 0 || work.passed !== null;
  const written = tried || (work.parts.length > 0 && work.parts.every((p) => p.done));
  items.push({ id: "writing", name: written ? "Written" : "Writing it", state: written ? "done" : "now", hint: "What the author is thinking as it writes",
    show: !written && work.thinking ? <Thinking text={work.thinking} /> : <p className="muted">{written ? "Every part is written." : "The author is working the question out. Its parts fill in below as they are written."}</p> });
  const answers = work.tried.length ? <ul className="live-work__tried">{work.tried.map((l, i) => <li key={i}><Tried line={l} /></li>)}</ul> : null;
  items.push({ id: "trying", name: work.passed !== null ? "It works in STACK" : tried ? `Trying it in STACK${work.tried.length ? ` · ${work.tried.length} answer${work.tried.length > 1 ? "s" : ""}` : ""}` : "Try it in STACK", state: work.passed !== null ? "done" : tried ? "now" : "todo",
    hint: "Right answers, other ways to write them and usual mistakes, typed into STACK to see the marks they get; then its tests, on different values",
    show: work.passed !== null ? <><p className="muted">STACK drew it with different values, and its tests ended where they should. You can try it while the last touches are made.</p>{answers}</>
      : work.wrong || (again && !work.trying && !work.testing) ? <>
        <p>{wrongInWords(work.wrong) || "STACK didn't accept something in the last version."} The author is putting it right: it often takes one more try.</p>
        <Thinking text={work.thinking} />
        {answers ? <details><summary className="small">{`${work.tried.length} answer${work.tried.length > 1 ? "s" : ""} tried`}</summary>{answers}</details> : null}
        {work.wrong ? <details><summary className="small">What STACK said, word for word</summary><Lines text={work.wrong.split("; variant ")[0].replace(/ Fix the model answer or the grading\.$/, "")} /></details> : null}</>
      : <><p className="muted">{work.testing ? "STACK draws the question with different values and runs its tests." : "Right answers, other ways to write them and usual mistakes are typed into STACK, to see what marks they get."}</p>{answers}</> });
  if (work.students) {
    items.push({ id: "students", name: work.students === "trying" ? "Students are trying it" : work.doubts ? `Students: ${work.doubts} doubt${work.doubts > 1 ? "s" : ""}` : "Students found no fault",
      state: work.students === "trying" ? "now" : "done", hint: "Two AI students answer it: one makes the usual mistakes, one tries odd ways to write a right answer",
      show: <><p className="muted">Two AI students answer it: one makes the usual mistakes, one writes right answers in odd ways.</p>
        <ul className="live-work__tried">{work.tries.map((t, i) => <li key={i}><span>{t.answers}</span><span className="muted">{t.who}</span></li>)}</ul></> });
  }
  if (work.reading) {
    items.push({ id: "reading", name: "The Planner is checking it", state: "now", hint: "It reads the question against the plan and settles the students' doubts",
      show: work.judged.length ? <Lines text={work.judged.join("\n")} /> : <><p className="muted">It reads the question against the plan, and settles the students' doubts.</p><Thinking text={work.thinking} /></> });
  }
  return items;
}

/* The line that says what is happening, for the page's head and for a screen reader. */
export function doingNow(work: Work): string {
  return [...stepsOf(work)].reverse().find((i) => i.state === "now")?.name ?? (work.passed !== null ? "It works in STACK: last touches" : "Checking what was written");
}

const NAMES: Record<string, [string, string]> = {
  QUESTIONVARIABLES: ["Question variables", "random values and calculations, in Maxima"], QUESTIONTEXT: ["Question text", "what students see"],
  GENERALFEEDBACK: ["General feedback", "the worked solution"], QUESTIONNOTE: ["Question note", "tells random variants apart"],
};
const ORDER = ["QUESTIONVARIABLES", "QUESTIONTEXT", "GENERALFEEDBACK", "QUESTIONNOTE", "INPUT", "PRT"];   // the editor's

/* The editor's form with what is written so far, locked: the part being written is open and shows its text as it comes. */
function FormSoFar({ work }: { work: Work }) {
  const [allFields, showFields] = useAllFields();
  const [picked, setPicked] = useState<Record<string, boolean>>({});
  const parts = work.parts;
  const boxes: Box[] = useMemo(() => parts.filter((p) => p.done || p.label === "QUESTIONTEXT" || p.label === "GENERALFEEDBACK")
    .map((p) => ({ label: p.label, body: p.text, saved: p.text, history: [] })), [parts]);
  const prts = boxes.filter((b) => nameIn(b.label, "PRT"));
  const tests: Section[] = boxes.filter((b) => nameIn(b.label, "QTEST"));
  const inputNames = boxes.map((b) => nameIn(b.label, "INPUT")).filter((n): n is string => !!n);
  const writing = parts.find((p) => !p.done)?.label ?? null;
  const shown = parts.filter((p) => ORDER.includes(p.label.split(" ")[0]))
    .sort((a, b) => ORDER.indexOf(a.label.split(" ")[0]) - ORDER.indexOf(b.label.split(" ")[0]));
  const section = (id: string, name: string, hint: string, done: boolean, body: ReactNode) => (
    <details key={id} className={`ed-sec is-arriving${done ? "" : " is-writing"}`} open={picked[id] ?? (!done || id === "QUESTIONTEXT")}
      onToggle={(e) => { const open = (e.target as HTMLDetailsElement).open; if (open !== (picked[id] ?? (!done || id === "QUESTIONTEXT"))) setPicked((all) => ({ ...all, [id]: open })); }}>
      <summary><h2 className="ed-sec__title">{name}</h2><span className="ed-sec__hint">{hint}</span>
        <span className="fold__sum">{done ? <span className="live-done"><Icon name="check" />written</span> : <span className="live-now"><span className="pulse pulse--live" aria-hidden="true" />being written</span>}</span></summary>
      <div className="ed-sec__body">{body}</div>
    </details>
  );
  return (
    <div className="editor__form">
      <div className="row-s short-form__which" role="radiogroup" aria-label="Which form">
        <button type="button" className="mode" role="radio" aria-checked={!allFields} onClick={() => showFields(false)} title="The text, the right answer, what each answer is told, the worked solution">Just the words</button>
        <button type="button" className="mode" role="radio" aria-checked={allFields} onClick={() => showFields(true)} title="Every field, as in Moodle's own form">All the fields</button>
        <span className="muted small">You can change it as soon as it's written. It goes on if you leave this page.</span>
      </div>
      {!parts.length ? (
        <div className="ed-sections live-waiting" aria-hidden="true">{["Question text", "Question variables", "The right answer and its marking", "Worked solution"].map((name) => (
          <div className="ed-sec live-waiting__row" key={name}><span>{name}</span><span className="skel" /></div>))}</div>
      ) : (
        <fieldset className="live-form" disabled aria-label="The question so far">
          {!allFields ? <WordsForm boxes={boxes} prts={prts} settings={{ standard_feedback: [] } as never} edit={{ get: nothing, set: nothing }} dispatch={nothing} /> : (
            <div className="ed-sections">
              {shown.map((p) => {
                const [kind, name = ""] = p.label.split(" ");
                const [title, hint] = NAMES[kind] ?? (kind === "INPUT" ? [`Input: ${name}`, "an answer box"] : [`Potential response tree: ${name}`, "how an answer is marked"]);
                const asForm = p.done && kind === "INPUT" ? <InputSection name={name} body={p.text} onChange={nothing} onType={nothing} onLeave={nothing} />
                  : p.done && kind === "PRT" ? <PrtSection name={name} body={p.text} onChange={nothing} onType={nothing} onLeave={nothing} questionPenalty="0" />
                    : <CodeBox value={p.text} onType={nothing} onLeave={nothing} label={title} syntax={kind === "QUESTIONVARIABLES" ? "cas" : "text"} />;
                return section(p.label, title, hint, p.done, <Guarded>{asForm}</Guarded>);
              })}
              {tests.length ? section("tests", `Question tests (${tests.length})`, "answers STACK tries at every check", !writing?.startsWith("QTEST"),
                <QuestionTests tests={tests} prts={prts.map((p) => ({ name: nameIn(p.label, "PRT") ?? "", body: p.body }))} inputNames={inputNames}
                  onChange={nothing} onType={nothing} onLeave={nothing} onAdd={() => ""} />) : null}
            </div>
          )}
        </fieldset>
      )}
    </div>
  );
}

/* The student's view: its words as they are written, its values as soon as STACK has them, then the question itself. */
function PreviewSoFar({ sitting, work }: { sitting: ConversationData; work: Work }) {
  const ready = usePreparedRecord(sitting.id, work.passed);
  const text = work.parts.find((p) => p.label === "QUESTIONTEXT");
  if (work.passed !== null) {
    return <div className="live-ready"><StudentPreview prepared={ready.prepared} error={ready.error} onRetry={ready.retry} onExpired={ready.retry} versionKey={`live:${work.passed}`} typedKey={sitting.id}
      showing={{ text: "It works in STACK: try it. The last touches are being made.", draft: true }} /></div>;
  }
  const words = work.looked || (text ? asWords(text.text) : "");
  return (
    <section className="preview-frame" aria-label="The question so far">
      <div className="preview-frame__bar"><span className="eyebrow">{work.looked ? "First look, with STACK's values" : "What students will read"}</span></div>
      <div className="preview-frame__body">
        {words ? <Lines text={words} /> : <div className="stack-s" role="status"><p className="muted">The question's text shows here first, a few seconds after it starts being written.</p>
          <span className="skel" /><span className="skel" style={{ width: "72%" }} /></div>}
        {words && !work.looked ? <p className="small muted">STACK puts its values where the boxes □ are.</p> : null}
      </div>
    </section>
  );
}

/* What has happened, in one row; a click shows what there is to see of a step, another closes it. */
function StepsRow({ work }: { work: Work }) {
  const [picked, setPicked] = useState<string | null>(null);
  const items = stepsOf(work);
  // By itself, only while there is nothing else to look at: the thinking before the first words, and what is being put right.
  const byItself = work.passed !== null ? null : work.wrong ? "trying" : !work.parts.length ? (work.thinking || !work.cards.length ? "writing" : "banks") : null;
  const at = items.find((i) => i.id === (picked ?? byItself)) ?? null;
  const latest = [...items].reverse().find((i) => i.state !== "todo")?.id;
  useEffect(() => { setPicked(null); }, [latest]);
  return (
    <div className="live-steps">
      <ol className="live-steps__row">
        {items.map((i) => (
          <li key={i.id}>{i.state === "todo" ? <span className="live-step live-step--todo" title={i.hint}>{i.name}</span> : <button type="button" className={`live-step live-step--${i.state}`} aria-expanded={i === at} title={i.hint} onClick={() => setPicked(i === at ? "" : i.id)}>
            {i.state === "done" ? <Icon name="check" /> : <span className="pulse pulse--live" aria-hidden="true" />}<span>{i.name}</span></button>}</li>
        ))}
      </ol>
      {at ? <div className="live-steps__show" key={at.id} aria-live="off">{at.show}</div> : null}
    </div>
  );
}

/* How long it has been, and how long it usually is: "nothing to read for over a minute, and no time left" (evals T02, 2026-12-30). */
function HowLong({ sitting, work }: { sitting: ConversationData; work: Work }) {
  const passing = useNow(true) + useServerOffset(sitting.state ?? null);
  const began = work.since ? Date.parse(work.since) : NaN;
  if (!Number.isFinite(began)) return null;
  return <span className="muted small"><span className="run-pill__time">{clock((passing - began) / 1000)}</span>{work.passed === null ? " · usually three to ten minutes; you can leave this page" : ""}</span>;
}

/* The steps, the form and the preview. `narrow`: one under the other, the question first, as on the conversation's page. */
export function LiveBoard({ sitting, work, narrow }: { sitting: ConversationData; work: Work; narrow?: boolean }) {
  const isHidden = useHidden();
  if (narrow) {
    return (
      <section className="live-work" aria-label="The work, as it happens">
        <div className="live-work__head">
          <span className="pulse pulse--live" aria-hidden="true" /><b role="status">{doingNow(work)}</b><HowLong sitting={sitting} work={work} />
          <Button size="sm" kind="quiet" icon="eye" expanded={!isHidden} onClick={() => setHidden(!isHidden)}
            title={isHidden ? "Show what is being written, tried and checked" : "Hide this; the work goes on"}>{isHidden ? "Show the work" : "Hide"}</Button>
        </div>
        {isHidden ? null : <div className="live-work__body"><StepsRow work={work} /><PreviewSoFar sitting={sitting} work={work} /><FormSoFar work={work} /></div>}
      </section>
    );
  }
  return (
    <>
      <StepsRow work={work} />
      <div className="editor">
        <FormSoFar work={work} />
        <div className="editor__side"><span className="eyebrow">Preview · follows the writing</span><PreviewSoFar sitting={sitting} work={work} /></div>
      </div>
    </>
  );
}
