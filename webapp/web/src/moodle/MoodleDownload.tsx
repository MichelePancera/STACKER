/*
 * Download for Moodle: the one piece that hands the person a file for their Moodle, in all
 * five places (a question, ticked questions or a category, the hand editor, a finished
 * batch, a quiz; docs/ui_restructure.md sections 4.2 and 6.1). The app never connects to
 * Moodle (CLAUDE.md, "No Moodle connection, by design"): it gives a file, then says how to
 * import it and links to the person's own import page (Settings › Moodle).
 *
 * What it downloads, by kind:
 *   { kind: "questions", bank, paths } or { kind: "questions", bank, category }  one file, the categories kept
 *   { kind: "edit", sitting, seq, sections }   the hand editor's question, saved or not
 *   { kind: "quiz", bank, quiz }               a quiz's questions (Moodle can't import a quiz itself)
 * After the download, its dialog gives the import line and the import page; for a quiz, the
 * two numbered steps (import its questions, then build the quiz in Moodle by the steps).
 * "Set your import page" shows only where it can be set (the desktop app).
 * The Questions page starts it from its own menu, by category (useMoodleDownload, moodle/BankDownloadMenu.tsx).
 */
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { api, ApiError, desktopBridge, moodleApi, type MoodleSite, type MoodleView, type Section, type SinceMoodle } from "../api";
import { verbLabel } from "../components/nextActions";
import { Button, Dialog, Icon } from "../components/ui";
import { hrefFor } from "../shell/pages";
import { Different } from "../work/VersionChanges";
import { plural } from "../bankData";

export type MoodleTarget =
  | { kind: "questions"; bank: string; paths: string[]; branch?: string; drafts?: string[] }   // drafts: others, each for what was changed in it
  | { kind: "questions"; bank: string; category: string; branch?: string }
  | { kind: "edit"; sitting: string; seq: number; sections: () => Section[] | Promise<Section[]> }
  | { kind: "quiz"; bank: string; quiz: string };

/* The import page, read once per page load (it changes only in Settings, which reloads the app's settings). */
let moodleView: Promise<MoodleView> | null = null;
export function readMoodleView(): Promise<MoodleView> {
  if (!moodleView) {
    // An older server without the route: no import page known, nothing to set here.
    moodleView = moodleApi.view().catch(() => ({ import_url: null, can_set: false }));
  }
  return moodleView;
}
/* Settings › Moodle changed the import pages: the next dialog reads them again. */
export function forgetMoodleView(): void { moodleView = null; }

/* The person's Moodles, the first used first (an older server sends only the one import page). */
export function moodlesOf(view: MoodleView | null): MoodleSite[] {
  if (!view) return [];
  return view.moodles ?? (view.import_url ? [{ name: "", import_url: view.import_url }] : []);
}

/* An import page, in the person's browser (the desktop app opens it outside itself). */
export function openImportPage(url: string): void {
  const bridge = desktopBridge();
  if (bridge.openExternal) void bridge.openExternal(url);
  else window.open(url, "_blank", "noreferrer");
}

const asked = (target: MoodleTarget & { kind: "questions" }) => ({
  ...("paths" in target ? { paths: target.paths } : { category: target.category }), ...(target.branch ? { branch: target.branch } : {}),
  ...("paths" in target && target.drafts?.length ? { drafts: target.drafts } : {}) });

async function fetchFile(target: MoodleTarget): Promise<string> {
  switch (target.kind) {
    case "questions":
      return moodleApi.exportQuestions(target.bank, asked(target));
    case "edit":
      const sections = await target.sections();   // first: its number can change while this waits
      return api.exportFile(target.sitting, target.seq, sections);
    case "quiz":
      return api.quizExport(target.bank, target.quiz, "xml");
  }
}

/*
 * The download itself, for a page that starts it from somewhere else than this button (the
 * Questions page's Download for Moodle menu, pages/BankPage.tsx): start(target) makes the file,
 * and `shown` is what to draw meanwhile and after (the problem, then the import dialog).
 */
export function useMoodleDownload(onDone?: (fileName: string) => void) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [done, setDone] = useState<{ file: string; target: MoodleTarget } | null>(null);
  const start = (target: MoodleTarget) => {
    setBusy(true);
    setProblem("");
    fetchFile(target).then(
      (file) => { setDone({ file, target }); onDone?.(file); },
      (e) => {
        // The server's refusals already end "so nothing was downloaded": said once, not twice (tester, 2026-12-04).
        const words = e instanceof ApiError ? e.detail : String(e);
        setProblem(/nothing was downloaded/i.test(words) ? words : `${words} Nothing was downloaded.`);
      },
    ).finally(() => setBusy(false));
  };
  const shown = (
    <>
      {problem ? <span className="field-error small" role="alert"><Icon name="alert" /><span>{problem}</span></span> : null}
      {done ? <AfterDownload file={done.file} target={done.target} onClose={() => setDone(null)} /> : null}
    </>
  );
  return { start, busy, shown };
}

export function MoodleDownload({ target, label, kind = "secondary", size, disabled, onDone }: {
  target: MoodleTarget;
  /* Another name where the page needs one ("Download all for Moodle" on a finished batch). */
  label?: string;
  kind?: "primary" | "secondary" | "quiet";
  size?: "sm";
  /* Why it can't be downloaded now, in words, shown beside it. */
  disabled?: string;
  onDone?: (fileName: string) => void;
}) {
  const { start, busy, shown } = useMoodleDownload(onDone);
  const name = label ?? verbLabel("download_for_moodle");
  return (
    <span className="moodle-download">
      <Button kind={kind} size={size} icon="download" onClick={() => start(target)} disabled={!!disabled} reason={disabled}
        loading={busy} loadingLabel="Making the file…">{name}</Button>
      {shown}
    </span>
  );
}

/* What to do with the file in Moodle, and the way to the person's import page. */
function AfterDownload({ file, target, onClose }: { file: string; target: MoodleTarget; onClose: () => void }) {
  const [view, setView] = useState<MoodleView | null>(null);
  const [steps, setSteps] = useState<{ busy: boolean; problem: string; file: string }>({ busy: false, problem: "", file: "" });
  useEffect(() => { readMoodleView().then(setView); }, []);
  const moodles = moodlesOf(view);
  // One Moodle: its link, as before. Several: a link each, by name, the first filled (Michele, 2026-11-09).
  const importLink = moodles.length === 1 ? <ImportLink url={moodles[0].import_url} filled={target.kind !== "quiz"} />
    : moodles.length > 1 ? (
      <div className="btn-group moodle-pages" role="group" aria-label="Your Moodles' import pages">
        {moodles.map((m, i) => <ImportLink key={m.import_url + i} url={m.import_url} name={m.name}
          filled={i === 0 && target.kind !== "quiz"} small={target.kind === "quiz"} />)}
      </div>
    ) : null;
  const several = moodles.length > 1;
  const setIt = !moodles.length && view?.can_set
    ? <Link className="btn btn--sm" to={hrefFor("settings", { section: "moodle" })} onClick={onClose}>{verbLabel("set_import_page")}</Link>
    : null;
  if (target.kind === "quiz") {
    const downloadSteps = () => {
      setSteps({ busy: true, problem: "", file: "" });
      api.quizExport(target.bank, target.quiz, "steps").then(
        (name) => setSteps({ busy: false, problem: "", file: name }),
        (e) => setSteps({ busy: false, problem: e instanceof ApiError ? e.detail : String(e), file: "" }),
      );
    };
    return (
      <Dialog title={`Downloaded ${file}`} onClose={onClose}
        foot={<Button kind="quiet" onClick={onClose}>Close</Button>}>
        <div className="stack">
          <p>Moodle can't import a quiz, only its questions.</p>
          <ol className="moodle-steps">
            <li>
              <p>Import this file: <b>Question bank › Import › Moodle XML</b>.</p>
              {importLink ?? setIt}
            </li>
            <li>
              <p>Build the quiz in Moodle by the steps.</p>
              <Button kind="primary" size="sm" icon="download" loading={steps.busy} loadingLabel="Making the steps…"
                onClick={downloadSteps}>{verbLabel("download_steps")}</Button>
              {steps.file ? <p className="muted small" role="status">Downloaded {steps.file}.</p> : null}
              {steps.problem ? <p className="field-error small" role="alert"><Icon name="alert" /><span>{steps.problem}</span></p> : null}
            </li>
          </ol>
        </div>
      </Dialog>
    );
  }
  return (
    <Dialog title={`Downloaded ${file}`} onClose={onClose}
      foot={<>{importLink ? null : setIt}<Button kind={importLink ? "quiet" : "primary"} onClick={onClose}>Close</Button>{several ? null : importLink}</>}>
      <p>In Moodle: <b>Question bank › Import › Moodle XML</b>, then this file.</p>
      <p className="muted small">Moodle adds these as new questions and leaves the ones it already has.</p>
      {/* Three of eight testers wouldn't trust the file until they saw one go in (2026-12-31): 150 did (PROJECT_LOG.md, tools/test_moodle.py). */}
      <p className="muted small">We put 150 questions through files like this one: a real Moodle (4.5, with STACK 4.15) took them all, and they came back the same. Still, try one there as a student first.</p>
      {target.kind === "questions" ? <Since target={target} /> : null}
      {several ? <div className="stack-s"><p className="muted small">Open the import page of the course it is for:</p>{importLink}</div> : null}
    </Dialog>
  );
}

/*
 * Against what came in from Moodle: how many go back as they came, and what is different in the others. A lecturer won't trust 200
 * of their own questions to a promise (evals T28, 2026-12-30). Nothing for questions made here: there is nothing to compare.
 */
function Since({ target }: { target: MoodleTarget & { kind: "questions" } }) {
  const [found, setFound] = useState<SinceMoodle | null | "failed">(null);
  useEffect(() => {
    let live = true;
    moodleApi.compared(target.bank, asked(target)).then((r) => { if (live) setFound(r); }, () => { if (live) setFound("failed"); });
    return () => { live = false; };
  }, [target]);
  if (found === "failed") return <p className="muted small">What you didn't change here goes back as it came. (They couldn't be compared just now.)</p>;
  if (!found) return <p className="muted small" role="status">Comparing them with what came in…</p>;
  const { same, changed, made_here } = found;
  if (!same.length && !changed.length) return null;
  const parts = [same.length ? `${plural(same.length, "question")} as ${same.length === 1 ? "it" : "they"} came in from Moodle` : "",
    changed.length ? `${changed.length} changed since` : "", made_here ? `${made_here} made here` : ""].filter(Boolean);
  return (
    <section className="stack-s" aria-label="Since they came in from Moodle">
      <p><b>{parts.join(", ")}.</b></p>
      {changed.length ? <div className="folds">{changed.map((q) => (
        <details key={q.path} className="fold">
          <summary data-explain="What changed since Moodle">{nameOf(q.path)}: {[...q.parts.map((p) => p.name), ...q.others].join(", ")}</summary>
          <div className="fold__body"><Different parts={q.parts} />
            <p className="small">{q.others.length ? <><b>{q.parts.length ? "Also different" : "Different"}:</b> {q.others.join(", ")}.</> : <b>Nothing else is different.</b>}</p></div>
        </details>
      ))}</div> : null}
    </section>
  );
}

const nameOf = (path: string) => (path.split("/").pop() ?? path).replace(/\.xml$/, "").replace(/_/g, " ");

/* The person's own import page, in their browser (the desktop app opens it outside itself); named when they have several. */
function ImportLink({ url, filled, name, small }: { url: string; filled: boolean; name?: string; small?: boolean }) {
  const open = (e: React.MouseEvent) => {
    const bridge = desktopBridge();
    if (bridge.openExternal) { e.preventDefault(); bridge.openExternal(url); }
  };
  return (
    <a className={filled ? (small ? "btn btn--primary btn--sm" : "btn btn--primary") : "btn btn--sm"} href={url} target="_blank" rel="noreferrer" onClick={open}>
      <span>{name ? `${name} ↗` : verbLabel("open_import_page")}</span><span className="sr-only"> (opens {name ? `${name}'s import page ` : ""}in your browser)</span>
    </a>
  );
}
