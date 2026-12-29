/*
 * The Overview's box: say what you want in your own words, pick how it should work, and it starts. The words come first
 * since 2026-12-29: "choosing among four names before I had typed anything" was what a judge of simplicity thought about most.
 *
 * A newcomer's first screen was a dashboard: figures, settings, a calendar, and nothing that said
 * how to start (2026-12-28). What is typed here is the first message of the chat beside the page, so
 * there is one way of asking, not two; the mode picked goes with it (components/Modes.tsx). The
 * examples only fill the box; nothing is sent, or billed, before Ask.
 *
 * With Analyze picked, the same box asks which questions instead, and opens the analysis's own page
 * (pages/AnalysisPage.tsx), where the report fills in.
 */
import { useTyped } from "../shell/useTyped";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { analysisApi, ApiError, type AnalysisRow, type QuestionItem } from "../api";
import { AttachButton, AttachmentList, pasteAndDrop, useAttachments } from "../chat/attachments";
import { EmptyAccount, useEmptyAccounts } from "../chat/aiParts";
import { useCompose } from "../chat/chatWindow";
import { useChat } from "../chat/useChat";
import { shortDate } from "../bankData";
import { hrefFor } from "../shell/pages";
import { ANALYZE, LIGHTNING, ModePicker, PlanFirst, useMode, usePlanFirst } from "./Modes";
import { Button } from "./ui";

/* What an analysis was asked for: a category or two by name, else how many (brought in from Moodle, each question is one). */
export const chosenWords = (only: string[]) => (only.length > 2 ? `${only.length} chosen` : only.join(", "));

/* Above this many, the AI's reading is not ticked unasked: it is a call or more for each question. */
export const READ_UNASKED = 60;

/* What the button says, and what it writes in the box. */
const EXAMPLES = [
  ["one question", "Write a question on the derivative of a product, with random numbers"],
  ["three, easy to hard", "Make three short questions on fractions, from easy to hard"],
  ["what is missing here", "What is in this bank, and what is missing?"],
];

export function AskBox({ bank, questions }: { bank: string; questions: QuestionItem[] }) {
  const [mode] = useMode();
  return (
    <section className="ask-box card" aria-label="What would you like to do?">
      <h2 className="t-h2">What would you like to do?</h2>
      {mode === ANALYZE ? <WhichQuestions bank={bank} questions={questions} /> : <Ask bank={bank} />}
    </section>
  );
}

/* Said with the wish, in the person's own message, so the Guide passes it on and the Planner waits. */
const PLAN_WORDS = "If you write or change a question: show me the plan first, and wait for my yes.";

/* Without an AI key: what works all the same, and what a key would add. The Overview offered neither, so whoever came
   with their Moodle questions and no key found figures and no next step (2026-12-29). */
export function CheckBox({ bank, questions }: { bank: string; questions: QuestionItem[] }) {
  return (
    <section className="ask-box card" aria-label="Are they all right?">
      <h2 className="t-h2">Are they all right?</h2>
      <p className="small muted">STACK types the model answers and the usual slips into each question, and a report says what to fix. Free, with no AI.</p>
      <WhichQuestions bank={bank} questions={questions} free />
      <p className="small">With <Link to={hrefFor("settings", { section: "keys" })}>an AI key</Link> you also say here what you want, in your own words, and the question is written. Or <Link to={hrefFor("new_question", { bank }, { way: "write" })}>write one yourself</Link>, from a text and its right answer.</p>
    </section>
  );
}

function Ask({ bank }: { bank: string }) {
  const chat = useChat();
  const compose = useCompose();
  const [mode] = useMode();
  const [planFirst, setPlanFirst] = usePlanFirst();
  const [text, setText] = useTyped(`ask|${bank}`);
  const [sending, setSending] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  // A sheet or a photo goes with the wish, as in the chat (2026-12-29): the first box anybody sees took words only.
  const attachments = useAttachments([], bank);
  const attached = attachments.images.length + attachments.materials.length > 0;

  const plans = mode !== LIGHTNING;

  const ask = async () => {
    const said = text.trim();
    if ((!said && !attached) || sending || attachments.reading) return;
    // A conversation another assistant is in (a Planner's, a batch's) goes on by itself, in the top
    // bar's list: a new wish typed here is never read as an answer to it.
    const talkingTo = chat.sitting?.state?.talking_to;
    if (chat.live && talkingTo && talkingTo !== "concierge") chat.startNew();
    setSending(true);
    const refused = await chat.send(plans && planFirst ? `${said}\n\n${PLAN_WORDS}`.trim() : said, attachments.images, attachments.materials);
    setSending(false);
    setProblem(refused);
    if (refused) return;
    setText("");
    attachments.clear();
    compose("its conversation");
  };

  return (
    <form className="stack-s" onSubmit={(e) => { e.preventDefault(); void ask(); }} {...pasteAndDrop(attachments)}>
      <EmptyAccount bank={bank} />
      <div className="ask-box__row">
        <textarea id="ask-box" aria-label="Say it in your own words" ref={box} className="textarea" rows={2} value={text}
          placeholder="Describe a question you need, ask anything about your bank, or drop an exercise sheet here"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void ask(); } }} />
        <AttachButton attachments={attachments} disabled={sending} />
        <Button kind="primary" loading={sending} disabled={(!text.trim() && !attached) || attachments.reading} onClick={() => { void ask(); }}>Ask</Button>
      </div>
      <ModePicker few />
      {plans ? <PlanFirst on={planFirst} onChange={setPlanFirst} /> : null}
      <AttachmentList attachments={attachments} />
      {/* One quiet line. Two testers who wanted no AI found the last of them only as New question's fourth choice (2026-12-29). */}
      <div className="ask-box__examples small">
        <span className="muted">Try:</span>
        {EXAMPLES.map(([name, words]) => (
          <button type="button" className="ask-box__example" key={name} title={words}
            onClick={() => { setText(words); box.current?.focus(); }}>{name}</button>
        ))}
        <Link className="ask-box__own" to={hrefFor("new_question", { bank }, { way: "write" })}>Write one yourself, without AI</Link>
      </div>
      {problem ? <p className="ask-box__problem small" role="alert">{problem}</p> : null}
    </form>
  );
}

/* Analyze: the whole bank or one of its categories, and it starts. */
function WhichQuestions({ bank, questions, free }: { bank: string; questions: QuestionItem[]; free?: boolean }) {
  const navigate = useNavigate();
  const [category, setCategory] = useState("");
  const [read, setRead] = useState<boolean | null>(null);
  const [outline, setOutline] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [earlier, setEarlier] = useState<AnalysisRow[]>([]);
  useEffect(() => { analysisApi.list(bank).then((r) => setEarlier(r.analyses), () => setEarlier([])); }, [bank]);
  // A category counts the ones inside it too, as the analysis does (agents/bank_analysis.py's _matches, which reads folders: "a / b" is a/b).
  const inside = (c: string) => questions.filter((q) => !c || q.category === c || q.category.startsWith(`${c} / `)).length;
  const categories = useMemo(() => [...new Set(questions.map((q) => q.category).filter(Boolean))].sort(), [questions]);
  const many = inside(category);
  const empty = useEmptyAccounts();
  const withAI = !free && (read ?? (many <= READ_UNASKED && !empty.length));

  const start = async () => {
    setBusy(true);
    setProblem(null);
    try {
      const { run } = await analysisApi.begin(bank, category ? [category.split(" / ").join("/")] : [], withAI, outline.trim());
      navigate(hrefFor("analysis", { bank, run }));
    } catch (e) { setProblem(e instanceof ApiError ? e.detail : String(e)); setBusy(false); }
  };

  return (
    <form className="stack-s" onSubmit={(e) => { e.preventDefault(); void start(); }}>
      <div className="ask-box__row">
        <select className="select" aria-label="Which questions?" value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">{`The whole bank (${questions.length})`}</option>
          {categories.map((c) => <option key={c} value={c}>{`${c} (${inside(c)})`}</option>)}
        </select>
        <Button kind={free ? "secondary" : "primary"} loading={busy} loadingLabel="Starting…" onClick={() => { void start(); }}>Analyze</Button>
      </div>
      {free ? null : <ModePicker few />}
      {free ? null : <label className="row-s small"><input type="checkbox" checked={withAI} onChange={(e) => setRead(e.target.checked)} />
        <span>Have the AI try answers on each question and say what is missing. Without it, STACK only checks them, for free.
          {empty.length ? ` Your ${empty.join(" and ")} account is out of credit, so it would stop there.` : ""}</span></label>}
      {withAI ? <input className="input" aria-label="What should they cover?" value={outline} onChange={(e) => setOutline(e.target.value)}
        placeholder="What should they cover? A syllabus, a level (optional)" /> : null}
      {earlier.length ? (
        <p className="small muted">Earlier: {earlier.slice(0, 3).map((r, n) => (
          <span key={r.run}>{n ? " · " : ""}<Link to={hrefFor("analysis", { bank, run: r.run })}>
            {`${r.improve ? `improving ${r.total === 1 ? "one question" : `${r.total} questions`}` : chosenWords(r.only) || "the whole bank"}, ${shortDate(r.created)}`}</Link>{r.running ? " (running)" : ""}</span>
        ))}</p>
      ) : null}
      {problem ? <p className="ask-box__problem small" role="alert">{problem}</p> : null}
    </form>
  );
}
