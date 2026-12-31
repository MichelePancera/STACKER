/*
 * Analyze: how a whole set stands, from a button (Michele, 2026-12-30: "not sure how to run analyze. should it not be like
 * a button in the app: analyze and then options, whole bank or select"). It asks which questions, the bank, a category, a
 * quiz or the ticked ones, and opens the analysis's page (pages/AnalysisPage.tsx), where the report forms as it goes.
 * Without an AI key the same choice stands on the Overview, where the box to ask would be (components/AskBox.tsx).
 */
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router";
import { analysisApi, api, ApiError, type AnalysisRow, type QuestionItem, type QuizListing } from "../api";
import { useAiReady, useEmptyAccounts } from "../chat/aiParts";
import { shortDate } from "../bankData";
import { verbLabel } from "../components/nextActions";
import { Button, Dialog } from "../components/ui";
import { inCents, useModels } from "../settings/models";
import { hrefFor } from "../shell/pages";

/* What an analysis was asked for: a category or two by name, else how many (brought in from Moodle, each question is one). */
export const chosenWords = (only: string[]) => (only.length > 2 ? `${only.length} chosen` : only.join(", "));

/* Above this many, the AI's reading is not ticked unasked: it is a call or more for each question. */
export const READ_UNASKED = 60;

const TICKED = "ticked";
/* A question's file as an analysis names it (agents/improve.py's run_path): "Unit/q/q.xml" is Unit/q. */
function runPath(file: string): string {
  const parts = file.replace(/\.xml$/, "").split("/");
  return (parts.length > 1 && parts[parts.length - 1] === parts[parts.length - 2] ? parts.slice(0, -1) : parts).join("/");
}

/* `free`: there is no AI to offer. `ticked`: the ones ticked in the list. */
export function AnalyzeChoice({ bank, questions, free, ticked = [], tall }:
  { bank: string; questions: QuestionItem[]; free?: boolean; ticked?: string[]; tall?: boolean }) {
  const navigate = useNavigate();
  const [which, setWhich] = useState(ticked.length ? TICKED : "");
  const [read, setRead] = useState<boolean | null>(null);
  const [outline, setOutline] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [earlier, setEarlier] = useState<AnalysisRow[]>([]);
  const [quizzes, setQuizzes] = useState<QuizListing[]>([]);
  useEffect(() => { analysisApi.list(bank).then((r) => setEarlier(r.analyses), () => setEarlier([])); }, [bank]);
  useEffect(() => { api.quizzes(bank).then((r) => setQuizzes(r.quizzes.filter((q) => q?.on_main)), () => setQuizzes([])); }, [bank]);
  // A category counts the ones inside it too, as the analysis does (agents/bank_analysis.py's _matches, which reads folders: "a / b" is a/b).
  const inside = (c: string) => questions.filter((q) => !c || q.category === c || q.category.startsWith(`${c} / `)).length;
  const categories = useMemo(() => [...new Set(questions.map((q) => q.category).filter(Boolean))].sort(), [questions]);
  const [kind, name] = which.includes("|") ? [which.slice(0, which.indexOf("|")), which.slice(which.indexOf("|") + 1)] : [which, ""];
  const many = kind === "category" ? inside(name) : kind === TICKED ? ticked.length : kind === "quiz" ? 0 : questions.length;
  const empty = useEmptyAccounts();
  const withAI = !free && (read ?? (many <= READ_UNASKED && !empty.length));

  // Said before it is spent, with the box that decides it.
  const usual = useModels()?.typical.analysis?.usd;
  const price = usual === undefined ? "" : many > 1 ? ` About ${inCents(usual * many)} for these ${many}.` : ` About ${inCents(usual)} a question.`;

  const start = async () => {
    setBusy(true);
    setProblem(null);
    try {
      let only: string[] = [];
      if (kind === "category") only = [name.split(" / ").join("/")];
      else if (kind === TICKED) only = ticked.map(runPath);
      else if (kind === "quiz") {
        const quiz = await api.quiz(bank, name);
        only = quiz.slots.flatMap((s) => (s.kind === "question" ? [runPath(s.question)] : [s.category.split(" / ").join("/")]));
        if (!only.length) throw new ApiError(422, "That quiz has no questions yet.");
      }
      const { run } = await analysisApi.begin(bank, only, withAI, outline.trim());
      navigate(hrefFor("analysis", { bank, run }));
    } catch (e) { setProblem(e instanceof ApiError ? e.detail : String(e)); setBusy(false); }
  };
  const go = <Button kind={free && !tall ? "secondary" : "primary"} loading={busy} loadingLabel="Starting…" onClick={() => { void start(); }}>Analyze</Button>;

  return (
    <form className="stack-s" onSubmit={(e) => { e.preventDefault(); void start(); }}>
      <div className="ask-box__row">
        <select className="select" aria-label="Which questions?" value={which} onChange={(e) => setWhich(e.target.value)}>
          <option value="">{`The whole bank (${questions.length})`}</option>
          {ticked.length ? <option value={TICKED}>{ticked.length === 1 ? "The one you ticked" : `The ${ticked.length} you ticked`}</option> : null}
          {categories.length ? <optgroup label="One category">{categories.map((c) => <option key={c} value={`category|${c}`}>{`${c} (${inside(c)})`}</option>)}</optgroup> : null}
          {quizzes.length ? <optgroup label="One quiz">{quizzes.map((q) => <option key={q.stem} value={`quiz|${q.stem}`}>{q.name}</option>)}</optgroup> : null}
        </select>
        {tall ? null : go}
      </div>
      {free ? null : <label className="row-s small"><input type="checkbox" checked={withAI} onChange={(e) => setRead(e.target.checked)} />
        <span>Have the AI try answers on each question and say what is missing.{price} Without it, STACK only checks them, for free.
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
      {tall ? <div className="btn-group">{go}</div> : null}
    </form>
  );
}

/* The button, wherever a set of questions is on screen. */
export function AnalyzeButton({ bank, questions, ticked = [], size, kind = "secondary" }:
  { bank: string; questions: QuestionItem[]; ticked?: string[]; size?: "sm"; kind?: "primary" | "secondary" | "quiet" }) {
  const [asking, setAsking] = useState(false);
  const aiReady = useAiReady();
  return (
    <>
      <Button kind={kind} size={size} icon="analyze" onClick={() => setAsking(true)}
        title="How a whole set stands: every question checked, what to fix, what is missing, and what the set teaches">{verbLabel("analyze")}</Button>
      {asking ? (
        <Dialog title="Analyze your questions" onClose={() => setAsking(false)}>
          <div className="stack">
            <p>A report on a set: which questions mark a right answer wrong, which break on some random variant, what the set teaches and what is missing. It forms while you watch, and nothing in your bank changes.</p>
            <AnalyzeChoice bank={bank} questions={questions} ticked={ticked} free={aiReady === false} tall />
          </div>
        </Dialog>
      ) : null}
    </>
  );
}
