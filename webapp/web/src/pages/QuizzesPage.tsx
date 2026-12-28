/*
 * Quizzes, under Questions, and a quiz (docs/ui_restructure.md 2.4 P13a-b, 4.2, 8.9):
 *
 *   /banks/<bank>/quizzes          the bank's quizzes, with New quiz
 *   /banks/<bank>/quizzes/<quiz>   one quiz: its questions in order and its settings; Add to bank
 *                                  while it is a draft, Download for Moodle once it is in the bank
 *
 * Until 2026-11-09 this was the Moodle page, a place of its own in the top bar, with a Download
 * for Moodle card above the quizzes. Michele took the tab away: the download is on Questions
 * now (moodle/BankDownloadMenu.tsx), the import page's setup in Settings › Moodle.
 *
 * The app never connects to Moodle (CLAUDE.md, "No Moodle connection, by design"). Moodle can't
 * import a quiz, only its questions, so a quiz's download dialog gives two numbered steps:
 * import the questions, then build the quiz in Moodle by the steps (moodle/MoodleDownload.tsx).
 *
 * What each state says and offers is in next/quizzes.json and next/quiz.json; the buttons are
 * the shared pieces (MoodleDownload, AddToBank) drawn by NextSteps, so one act has one name.
 * A quiz is made or changed in the quiz editor (pages/QuizEditor.tsx) or by asking in the chat;
 * either makes a draft, like a question's. Looking sends, bills and creates nothing.
 */
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { api, ApiError, type QuizListing, type QuizView } from "../api";
import { plural } from "../bankData";
import { NextSteps } from "../components/NextSteps";
import { BackLink, Badge, Button, ErrorCard, Icon, SkeletonRows } from "../components/ui";
import { useScreen } from "../chat/useChat";
import { forgetJustSaved, wasJustSaved } from "../moodle/justSaved";
import { PrintSheet } from "../moodle/PrintSheet";
import { MoodleDownload } from "../moodle/MoodleDownload";
import { hrefFor, pageById } from "../shell/pages";
import { AddToBank } from "../work/AddToBank";
import { OnGitHub } from "../work/parts";
import { APP_NAME } from "../shell/appName";

// --- Quizzes -----------------------------------------------------------------------------------

/* A quiz's place, in words: in the bank, a draft, or in the bank with changes in a draft. */
function QuizStatus({ listing }: { listing: Pick<QuizListing, "on_main" | "draft"> }) {
  if (!listing.draft) return <Badge tone="success">In your bank</Badge>;
  return <Badge tone="warning">{listing.on_main ? "Changes in a draft" : "Draft"}</Badge>;
}

export function QuizzesPage() {
  const bank = useParams().bank ?? "";
  const pageName = pageById("quizzes").label;
  const [items, setItems] = useState<QuizListing[] | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  useEffect(() => { document.title = `${pageName} · ${bank} · ${APP_NAME}`; }, [bank, pageName]);
  useScreen({ page: "quizzes", bank_name: bank });

  const load = useCallback(() => {
    setFailure(null);
    api.quizzes(bank).then((r) => setItems(r.quizzes), (e: ApiError) => setFailure(e));
  }, [bank]);
  useEffect(load, [load]);

  return (
    <div className="page page--narrow stack-l">
      <BackLink to={hrefFor("questions", { bank })} label={pageById("questions").label} />
      <div className="page-head">
        <div className="page-head__title"><h1 className="t-h1">{pageName}</h1></div>
      </div>
      {failure ? <ErrorCard title="We couldn't list the quizzes." safe="Nothing was changed."
        actions={<Button size="sm" onClick={load}>Try again</Button>} details={failure.detail} /> : null}
      {items === null && !failure ? <SkeletonRows n={2} /> : null}
      {items ? (
        <NextSteps page="quizzes" state={items.length ? "list" : "empty"} params={{ bank }} />
      ) : null}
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
      <BackLink to={hrefFor("quizzes", { bank })} label={pageById("quizzes").label} />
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
            print_sheet: shown.slots.some((s) => s.kind === "question") ? <PrintSheet target={{ bank, quiz: stem }} /> : false,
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
