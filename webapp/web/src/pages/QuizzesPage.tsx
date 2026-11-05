/*
 * Moodle, the third place in the top bar, and a quiz (docs/ui_restructure.md 2.4 P13a-b, 4.2, 8.9):
 *
 *   /banks/<bank>/quizzes          the Moodle page: Download for Moodle (all questions, or one
 *                                  category), the way to the person's import page, then the quizzes
 *   /banks/<bank>/quizzes/<quiz>   one quiz: its questions in order and its settings; Add to bank
 *                                  while it is a draft, Download for Moodle once it is in the bank
 *
 * The app never connects to Moodle (CLAUDE.md, "No Moodle connection, by design"): it hands over
 * a file and links to the person's own import page (Settings › Moodle). Moodle can't import a
 * quiz, only its questions, so a quiz's download dialog gives two numbered steps: import the
 * questions, then build the quiz in Moodle by the steps (moodle/MoodleDownload.tsx).
 *
 * What each state says and offers is in next/moodle.json and next/quiz.json; the buttons are
 * the shared pieces (MoodleDownload, AddToBank) drawn by NextSteps, so one act has one name.
 * A quiz is made or changed in the quiz editor (pages/QuizEditor.tsx) or by asking in the chat;
 * either makes a draft, like a question's. Looking sends, bills and creates nothing.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router";
import { api, ApiError, moodleApi, type MoodleView, type QuestionItem, type QuizListing, type QuizView } from "../api";
import { plural, useBankQuestions, useBanks } from "../bankData";
import { NextSteps } from "../components/NextSteps";
import { BackLink, Badge, Button, ErrorCard, Icon, SkeletonRows } from "../components/ui";
import { useScreen } from "../chat/useChat";
import { forgetJustSaved, wasJustSaved } from "../moodle/justSaved";
import { MoodleDownload } from "../moodle/MoodleDownload";
import { hrefFor, pageById } from "../shell/pages";
import { AddToBank } from "../work/AddToBank";
import { OnGitHub } from "../work/parts";
import { APP_NAME } from "../shell/appName";

// --- The Moodle page ---------------------------------------------------------------------------

/*
 * The bank's categories for the download menu, each with how many questions it holds, its
 * subcategories included (the server's download includes them too). A category that holds only
 * subcategories is listed as well ("calculus" above "calculus / derivatives").
 */
function categoryCounts(questions: QuestionItem[]): { name: string; count: number }[] {
  const counts = new Map<string, number>();
  for (const q of questions) {
    const parts = (q.category || "").split("/").map((part) => part.trim()).filter(Boolean);
    for (let depth = 1; depth <= parts.length; depth += 1) {
      const name = parts.slice(0, depth).join(" / ");
      counts.set(name, (counts.get(name) ?? 0) + 1);
    }
  }
  return [...counts].map(([name, count]) => ({ name, count })).sort((a, b) => a.name.localeCompare(b.name));
}

/*
 * Download for Moodle with its category menu, "All questions" first. NextSteps hands it the
 * look of its place (filled or not, small in a page head), which goes on to the button.
 */
function CategoryDownload({ bank, questions, kind, size }: {
  bank: string; questions: QuestionItem[]; kind?: "primary" | "secondary" | "quiet"; size?: "sm";
}) {
  const [category, setCategory] = useState("");
  const categories = useMemo(() => categoryCounts(questions), [questions]);
  return (
    <span className="moodle-pick">
      <label className="moodle-pick__label" htmlFor="moodle-category">Which questions</label>
      <select id="moodle-category" className="select input--sm" value={category} onChange={(e) => setCategory(e.target.value)}>
        <option value="">All questions ({questions.length})</option>
        {categories.map((c) => <option key={c.name} value={c.name}>{c.name} ({c.count})</option>)}
      </select>
      <MoodleDownload target={{ kind: "questions", bank, category }} kind={kind} size={size} />
    </span>
  );
}

/* A quiz's place, in words: in the bank, a draft, or in the bank with changes in a draft. */
function QuizStatus({ listing }: { listing: Pick<QuizListing, "on_main" | "draft"> }) {
  if (!listing.draft) return <Badge tone="success">In your bank</Badge>;
  return <Badge tone="warning">{listing.on_main ? "Changes in a draft" : "Draft"}</Badge>;
}

export function QuizzesPage() {
  const bank = useParams().bank ?? "";
  const placeName = pageById("moodle").label;
  const { listing, error: listFailure, retry } = useBankQuestions(bank);
  const { banks } = useBanks();
  const [view, setView] = useState<MoodleView | null>(null);
  const [items, setItems] = useState<QuizListing[] | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  useEffect(() => { document.title = `${placeName} · ${bank} · ${APP_NAME}`; }, [bank, placeName]);
  useScreen({ page: "quizzes", bank_name: bank });

  // The import page (Settings › Moodle), read each time the page opens: a change there shows here.
  useEffect(() => {
    let live = true;
    // An older server without the route: no import page known, nothing to set here.
    moodleApi.view().then((v) => { if (live) setView(v); }, () => { if (live) setView({ import_url: null, can_set: false }); });
    return () => { live = false; };
  }, []);

  const load = useCallback(() => {
    setFailure(null);
    api.quizzes(bank).then((r) => setItems(r.quizzes), (e: ApiError) => setFailure(e));
  }, [bank]);
  useEffect(load, [load]);

  const thisBank = banks?.find((b) => b.name === bank) ?? null;
  const questions = listing?.questions ?? null;
  // Everything the download card needs, before it is drawn (no state flips under the person's eyes).
  const ready = questions !== null && view !== null && banks !== null;
  const state = !questions?.length ? "empty" : thisBank?.layout === "gitsync" ? "gitsync" : "download";

  return (
    <div className="page page--narrow stack-l">
      <div className="page-head">
        <div className="page-head__title"><h1 className="t-h1">{placeName}</h1></div>
      </div>

      <section className="card card--pad-l stack" aria-labelledby="moodle-questions">
        <h2 className="t-h3" id="moodle-questions">Questions</h2>
        {listFailure ? <ErrorCard title="We couldn't read the bank's questions." safe="Nothing was changed."
          actions={<Button size="sm" onClick={retry}>Try again</Button>} details={listFailure.detail} /> : null}
        {!ready && !listFailure ? <SkeletonRows n={1} /> : null}
        {ready && questions && view ? (
          <>
            <NextSteps page="moodle" state={state} params={{ bank }} on={{
              download_for_moodle: questions.length ? <CategoryDownload bank={bank} questions={questions} /> : false,
              open_import_page: view.import_url ?? false,
              set_import_page: view.can_set && !view.import_url ? undefined : false,
            }} />
            {questions.length ? (
              <p className="hint">To download only some, tick them on{" "}
                <Link to={hrefFor("questions", { bank })}>{pageById("questions").label}</Link>.
                {view.import_url || view.can_set ? null : " In Moodle, import the file in your course: Question bank › Import › Moodle XML."}
              </p>
            ) : null}
          </>
        ) : null}
      </section>

      <section className="stack" aria-labelledby="moodle-quizzes">
        <div className="row-s">
          <h2 className="t-h3 grow" id="moodle-quizzes">Quizzes</h2>
          <Link className="btn btn--sm" to={hrefFor("new_quiz", { bank })}><Icon name="plus" /><span>{pageById("new_quiz").label}</span></Link>
        </div>
        <p className="hint">Moodle can't import a quiz, only its questions: a quiz's Download for Moodle gives you
          its questions, then the steps to build it in Moodle. Make one here, from questions you tick on
          {" "}{pageById("questions").label}, or by asking in the chat.</p>
        {failure ? <ErrorCard title="We couldn't list the quizzes." safe="Nothing was changed."
          actions={<Button size="sm" onClick={load}>Try again</Button>} details={failure.detail} /> : null}
        {items === null && !failure ? <SkeletonRows n={2} /> : null}
        {items && !items.length ? <p className="card card--pad-l muted">No quizzes in this bank yet.</p> : null}
        {items && items.length ? (
          <div className="card mat-list">
            {items.map((q) => (
              <div key={q.stem} className="mat-row">
                <div className="mat-row__main">
                  <Link className="mat-row__name" to={hrefFor("quiz", { bank, quiz: q.stem })}>
                    <Icon name="layout" /><span>{q.name}</span></Link>
                  {q.draft ? <span className="muted small">{q.on_main ? "Its changes aren't in your bank yet" : "Not in your bank yet"}</span> : null}
                </div>
                <QuizStatus listing={q} />
                <span />
              </div>
            ))}
          </div>
        ) : null}
      </section>
    </div>
  );
}

// --- One quiz ------------------------------------------------------------------------------------

export function QuizPage() {
  const params = useParams();
  const bank = params.bank ?? "";
  const stem = params.quiz ?? "";
  const [quiz, setQuiz] = useState<QuizView | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  // How this visit ended something: saved in the editor just now, or added to the bank here.
  // Kept with the quiz it belongs to, so the chat opening another quiz doesn't carry it over.
  const [ending, setEnding] = useState<{ kind: "saved" | "added"; stem: string } | null>(
    () => (wasJustSaved(bank, stem) ? { kind: "saved", stem } : null));
  useEffect(() => { forgetJustSaved(bank, stem); }, [bank, stem]);
  useEffect(() => { document.title = `${quiz?.name ?? "Quiz"} · ${bank} · ${APP_NAME}`; }, [bank, quiz?.name]);
  useScreen({ page: "quiz", bank_name: bank, relative_path: stem, title: quiz?.name });

  const load = useCallback(() => {
    setFailure(null);
    api.quiz(bank, stem).then(setQuiz, (e: ApiError) => setFailure(e));
  }, [bank, stem]);
  useEffect(load, [load]);

  // The quiz on screen is this address's (the chat may open another quiz on the same page).
  const shown = quiz?.stem === stem ? quiz : null;
  const ended = ending?.stem === stem ? ending.kind : null;
  // One state per visit, one filled button each (next/quiz.json).
  const state = !shown ? null
    : ended === "added" ? "added"
    : shown.problems.length ? "problems"
    : shown.draft && shown.on_main ? (ended === "saved" ? "changes_saved" : "changed_draft")
    : shown.draft ? (ended === "saved" ? "saved" : "draft")
    : "in_bank";

  return (
    <div className="page page--narrow stack-l">
      <BackLink to={hrefFor("moodle", { bank })} label={pageById("moodle").label} />
      {failure ? <ErrorCard title="We couldn't open this quiz." safe="Nothing was changed."
        actions={<Button size="sm" onClick={load}>Try again</Button>} details={failure.detail} /> : null}
      {!shown && !failure ? <SkeletonRows n={5} /> : null}
      {shown && state ? (
        <>
          <div className="page-head">
            <div className="page-head__title">
              <h1 className="t-h1">{shown.name}</h1>
              {shown.intro ? <p className="prose">{shown.intro}</p> : null}
            </div>
          </div>
          <NextSteps page="quiz" state={state} vars={{ name: shown.name }} params={{ bank, quiz: stem }} on={{
            edit: hrefFor("quiz_editor", { bank, quiz: stem }),
            add_to_bank: shown.draft ? (
              <AddToBank target={{ kind: "draft", bank, branch: shown.draft.branch }} titles={[shown.name]} announce={false}
                onDone={() => { setEnding({ kind: "added", stem }); load(); }} />
            ) : false,
            download_for_moodle: <MoodleDownload target={{ kind: "quiz", bank, quiz: stem }} />,
          }} />

          {shown.problems.length ? (
            <ErrorCard title="This quiz can't be built in Moodle as it is."
              safe={<ul>{shown.problems.map((p) => <li key={p}>{p}</li>)}</ul>} />
          ) : null}

          <QuizTables bank={bank} quiz={shown} />

          <details className="moodle-details">
            <summary>Details</summary>
            <div className="stack-s">
              <p className="muted small">Its files in the bank: <span className="mono">{shown.files.join(" · ")}</span></p>
              {shown.draft ? <p className="small">Its draft: <OnGitHub url={shown.draft.url} number={shown.draft.number ?? undefined} /></p> : null}
            </div>
          </details>
        </>
      ) : null}
    </div>
  );
}

/* The quiz as Moodle will hold it: its questions in order, then its settings and overall feedback. */
function QuizTables({ bank, quiz }: { bank: string; quiz: QuizView }) {
  return (
    <>
      <section className="stack-s" aria-label="Questions">
        <h2 className="t-h3">Questions, in order</h2>
        <div className="table-wrap">
          <table className="dtable">
            <thead><tr><th scope="col">Slot</th><th scope="col">Page</th><th scope="col">Question</th><th scope="col">Mark</th></tr></thead>
            <tbody>
              {quiz.slots.map((s) => {
                const heading = quiz.sections.find((x) => x.firstslot === s.slot && (x.heading || x.firstslot > 1));
                return [
                  heading ? (
                    <tr key={`h${s.slot}`}><th scope="rowgroup" colSpan={4}>{heading.heading || "(no heading)"}
                      {heading.shufflequestions ? <span className="muted small"> · shuffled</span> : null}</th></tr>
                  ) : null,
                  <tr key={s.slot}>
                    <td>{s.kind === "random" && s.randomcount > 1 ? `${s.slot}–${s.slot + s.randomcount - 1}` : s.slot}</td>
                    <td>{s.page}</td>
                    <td className="wrap">{s.kind === "question" ? (
                      <span className="stack-s">
                        {s.in_quiz_folder ? <span>{s.title || s.question}</span> : (
                          <Link to={hrefFor("question", { bank, path: s.question })}>{s.title || s.question}</Link>)}
                        {s.requireprevious ? <span className="muted small">Requires the previous question</span> : null}
                      </span>
                    ) : (
                      <span>{plural(s.randomcount, "random question")} from <b>{s.category || "the whole bank"}</b>
                        {s.includesubcategories ? " and its subcategories" : ""}</span>
                    )}</td>
                    <td>{s.maxmark}{s.kind === "random" && s.randomcount > 1 ? " each" : ""}</td>
                  </tr>,
                ];
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section className="stack-s" aria-label="Settings">
        <h2 className="t-h3">Settings</h2>
        <div className="table-wrap">
          <table className="dtable">
            <tbody>
              {quiz.settings.map((row) => (
                <tr key={row.label}><th scope="row">{row.label}</th><td className="wrap">{row.value}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
        {quiz.feedback.length ? (
          <>
            <h3 className="t-h3">Overall feedback</h3>
            <ul className="prose">
              {quiz.feedback.map((b, i) => <li key={i}>From {b.mingrade} up to {b.maxgrade}: {b.feedbacktext}</li>)}
            </ul>
          </>
        ) : null}
      </section>
    </>
  );
}
