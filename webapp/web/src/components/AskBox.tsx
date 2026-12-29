/*
 * The Overview's box: say what you want in your own words, pick how it should work, and it starts.
 *
 * A newcomer's first screen was a dashboard: figures, settings, a calendar, and nothing that said
 * how to start (2026-12-28). What is typed here is the first message of the chat beside the page, so
 * there is one way of asking, not two; the mode picked goes with it (components/Modes.tsx). The
 * examples only fill the box; nothing is sent, or billed, before Ask.
 *
 * With Analyze picked, the same box asks which questions instead, and opens the analysis's own page
 * (pages/AnalysisPage.tsx), where the report fills in.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { analysisApi, ApiError, type AnalysisRow, type QuestionItem } from "../api";
import { useCompose } from "../chat/chatWindow";
import { useChat } from "../chat/useChat";
import { shortDate } from "../bankData";
import { hrefFor } from "../shell/pages";
import { ANALYZE, ModePicker, useMode } from "./Modes";
import { Button } from "./ui";

/* Above this many, the AI's reading is not ticked unasked: it is a call or more for each question. */
export const READ_UNASKED = 60;

const EXAMPLES = [
  "Write a question on the derivative of a product, with random numbers",
  "Make three short questions on fractions, from easy to hard",
  "What is in this bank, and what is missing?",
];

export function AskBox({ bank, questions }: { bank: string; questions: QuestionItem[] }) {
  const [mode] = useMode();
  return (
    <section className="ask-box card" aria-label="What would you like to do?">
      <h2 className="t-h2">What would you like to do?</h2>
      <ModePicker />
      {mode === ANALYZE ? <WhichQuestions bank={bank} questions={questions} /> : <Ask />}
    </section>
  );
}

function Ask() {
  const chat = useChat();
  const compose = useCompose();
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const box = useRef<HTMLTextAreaElement>(null);

  const ask = async () => {
    const said = text.trim();
    if (!said || sending) return;
    // A conversation another assistant is in (a Planner's, a batch's) goes on by itself, in the top
    // bar's list: a new wish typed here is never read as an answer to it.
    const talkingTo = chat.sitting?.state?.talking_to;
    if (chat.live && talkingTo && talkingTo !== "concierge") chat.startNew();
    setSending(true);
    const refused = await chat.send(said);
    setSending(false);
    setProblem(refused);
    if (refused) return;
    setText("");
    compose("its conversation");
  };

  return (
    <form className="stack-s" onSubmit={(e) => { e.preventDefault(); void ask(); }}>
      <div className="ask-box__row">
        <textarea id="ask-box" aria-label="Say it in your own words" ref={box} className="textarea" rows={2} value={text}
          placeholder="Describe a question you need, or ask anything about your bank"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void ask(); } }} />
        <Button kind="primary" loading={sending} disabled={!text.trim()} onClick={() => { void ask(); }}>Ask</Button>
      </div>
      <div className="ask-box__examples small">
        <span className="muted">For example:</span>
        {EXAMPLES.map((example) => (
          <button type="button" className="ask-box__example" key={example}
            onClick={() => { setText(example); box.current?.focus(); }}>{example}</button>
        ))}
      </div>
      {problem ? <p className="ask-box__problem small" role="alert">{problem}</p> : null}
    </form>
  );
}

/* Analyze: the whole bank or one of its categories, and it starts. */
function WhichQuestions({ bank, questions }: { bank: string; questions: QuestionItem[] }) {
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
  const withAI = read ?? many <= READ_UNASKED;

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
        <Button kind="primary" loading={busy} loadingLabel="Starting…" onClick={() => { void start(); }}>Analyze</Button>
      </div>
      <label className="row-s small"><input type="checkbox" checked={withAI} onChange={(e) => setRead(e.target.checked)} />
        <span>Have the AI try answers on each question and say what is missing. Without it, STACK only checks them, for free.</span></label>
      {withAI ? <input className="input" aria-label="What should they cover?" value={outline} onChange={(e) => setOutline(e.target.value)}
        placeholder="What should they cover? A syllabus, a level (optional)" /> : null}
      {earlier.length ? (
        <p className="small muted">Earlier: {earlier.slice(0, 3).map((r, n) => (
          <span key={r.run}>{n ? " · " : ""}<Link to={hrefFor("analysis", { bank, run: r.run })}>
            {`${r.only.join(", ") || "the whole bank"}, ${shortDate(r.created)}`}</Link>{r.running ? " (running)" : ""}</span>
        ))}</p>
      ) : null}
      {problem ? <p className="ask-box__problem small" role="alert">{problem}</p> : null}
    </form>
  );
}
