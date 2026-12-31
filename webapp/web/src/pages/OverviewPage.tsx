/*
 * Overview: a bank's main page, what choosing a bank opens (Michele, 2026-11-09: "a main page for
 * each question bank where we go to when we select a question bank ... a dashboard with editable
 * description, and visuals and such. it has to look cool but professional").
 *
 * From the top, since 2026-12-29 (Michele: "anch'io la trovo affollata"), one thing to do and four lines:
 *   - the bank's name, its page on GitHub, and what comes in from Moodle and goes out to it (next/overview.json).
 *     Quizzes and Your materials are on Questions, one click away; on an empty bank, the roads to a first question;
 *   - the box to say what you want (components/AskBox.tsx): the chat's first message; under it the three other ways to
 *     make questions, several together first (components/NewRoads.tsx);
 *   - four folds, each saying on its line what most people open it for (Fold):
 *       About this bank: the description, the bank's README.md (so GitHub shows the same one), read as
 *       Markdown, edited in place and saved as one commit to main (agents/bank_overview.py; refused when
 *       someone else saved meanwhile);
 *       Questions by category: a bar per top category, each a link to the list;
 *       Settings: the bank's own, shared by everyone who uses it (agents/bank_settings.py): the STACK version of
 *       its Moodle, where feedback shows, community or private;
 *       This bank so far: four figures, a year of activity, the latest changes, who made them.
 *
 * Read from the bank's questions (GET /api/banks/{bank}/questions, shared with the other pages),
 * the overview (GET /api/banks/{bank}/overview: README, activity, people) and the settings
 * (GET /api/banks/{bank}/settings). Looking sends,
 * bills and creates nothing; only Save writes.
 */
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router";
import { api, ApiError, type BankActivity, type BankOverview, type BankSettings, type BankSettingsView,
  type FeedbackPlacement, type QuestionItem, type SharingDefault } from "../api";
import { categoryOf, NO_CATEGORY, plural, shortDate, useBankQuestions, useBanks } from "../bankData";
import { AskBox, CheckBox } from "../components/AskBox";
import { WaysToStart } from "../components/NewRoads";
import { BringInButton } from "../work/BringIn";
import { Markdown } from "../components/Markdown";
import { NextSteps } from "../components/NextSteps";
import { Button, ErrorCard, Icon, SkeletonRows, useToast } from "../components/ui";
import { BankDownloadMenu } from "../moodle/BankDownloadMenu";
import { useAiReady } from "../chat/aiParts";
import { useScreen } from "../chat/useChat";
import { useDesktopSettings } from "../settings/parts";
import { BANK_CHANGED } from "../shell/agentNavigation";
import { DataLink, KnowsStack } from "../shell/Overview";
import { hrefFor, lastBank } from "../shell/pages";
import { APP_NAME } from "../shell/appName";
import { AnalyzeButton } from "../work/Analyze";
import { useDrafts } from "../work/workData";

/* The overview as last read in each bank, kept while the app runs: coming back shows it at once. */
const kept = new Map<string, BankOverview>();

function useOverview(bank: string) {
  const [view, setView] = useState<{ bank: string; data: BankOverview } | null>(() => {
    const k = kept.get(bank);
    return k ? { bank, data: k } : null;
  });
  const [error, setError] = useState<{ bank: string; detail: string } | null>(null);
  const [round, setRound] = useState(0);
  useEffect(() => {
    let live = true;
    api.overview(bank).then(
      (data) => { if (!live) return; kept.set(bank, data); setView({ bank, data }); setError(null); },
      (e) => { if (live) setError({ bank, detail: e instanceof ApiError ? e.detail : String(e) }); },
    );
    return () => { live = false; };
  }, [bank, round]);
  const data = view?.bank === bank ? view.data : kept.get(bank) ?? null;
  const replace = (next: BankOverview) => { kept.set(bank, next); setView({ bank, data: next }); };
  return { data, error: error?.bank === bank ? error.detail : null, retry: () => setRound((r) => r + 1), replace };
}

/* The box's place, while whether there is an AI, and what is in the bank, aren't known yet. */
function Opening() {
  return (
    <section className="ask-box card" aria-busy="true" aria-label="What would you like to do?">
      <h2 className="t-h2">What would you like to do?</h2>
      <p className="row-s small muted" role="status"><span className="spinner" aria-hidden="true" />Reading your bank. You can start already:</p>
    </section>
  );
}

export function OverviewPage() {
  const bank = useParams().bank ?? "";
  const { listing, error: listError, loading, retry: retryList } = useBankQuestions(bank);
  const overview = useOverview(bank);
  // An assistant changed the bank's settings or description (agents/guide_work.py's change_bank): read them again.
  const [reads, setReads] = useState(0);
  const { retry } = overview;
  const readAgain = useRef(retry);
  useEffect(() => { readAgain.current = retry; });
  useEffect(() => {
    const changed = (e: Event) => { if ((e as CustomEvent).detail === bank) { readAgain.current(); setReads((n) => n + 1); } };
    window.addEventListener(BANK_CHANGED, changed);
    return () => window.removeEventListener(BANK_CHANGED, changed);
  }, [bank]);
  const { banks } = useBanks();
  const ready = useAiReady();
  const [aiReady, keyless] = [ready === true, ready === false];
  const gitsync = banks?.find((b) => b.name === bank)?.layout === "gitsync";
  useEffect(() => { document.title = `${bank} · ${APP_NAME}`; }, [bank]);
  useScreen({ page: "overview", bank_name: bank });

  const desktop = useDesktopSettings();
  const questions = useMemo(() => listing?.questions ?? [], [listing]);
  const activity = overview.data?.activity ?? null;
  const empty = !!listing && !questions.length;

  // A link to a bank that isn't set up (a stale link): the way out is a bank that is, as on Questions.
  if (listError?.status === 404) {
    const otherBank = lastBank(banks?.filter((b) => b.name !== bank) ?? null);
    return (
      <div className="page">
        <ErrorCard title={`There is no bank called “${bank}”.`} safe="Your questions are safe; nothing was changed."
          actions={otherBank ? <Button to={hrefFor("overview", { bank: otherBank })}>{`Open ${otherBank}`}</Button>
            : desktop.available ? <Button to="/settings/banks">Settings › Banks</Button> : <Button to="/">Go to your questions</Button>}
          details={`${listError.status}: ${listError.detail}`} />
      </div>
    );
  }

  return (
    <div className="page ov">
      <header className="ov-head">
        <div className="ov-head__title">
          {gitsync ? <p className="eyebrow">Synced with Moodle</p> : null}
          <h1 className="ov-head__name">{bank}</h1>
          <p className="ov-head__meta small muted">
            {questions.length ? <><Link to={hrefFor("questions", { bank })}>{plural(questions.length, "question")}</Link><Link to={hrefFor("quizzes", { bank })}>Quizzes</Link></> : null}
            {overview.data?.web_address ? (
              <a href={overview.data.web_address} target="_blank" rel="noreferrer">
                On GitHub ↗<span className="sr-only"> (opens GitHub)</span>
              </a>
            ) : null}
          </p>
        </div>
        {listing ? (
          <NextSteps page="overview" state={empty ? (aiReady ? "empty_with_ai" : "empty") : aiReady ? "at_rest_with_ai" : "at_rest"} params={{ bank }}
            on={{ analyze: <AnalyzeButton bank={bank} questions={questions} />, download_for_moodle: questions.length ? <BankDownloadMenu bank={bank} questions={questions} gitsync={gitsync} /> : false,
              bring_in: <BringInButton bank={bank} categories={[...new Set(questions.map((q) => q.category))].sort()} /> }} />
        ) : null}
      </header>

      {listError ? (
        <ErrorCard title="We couldn't read this bank's questions." safe="Nothing was changed."
          actions={<Button onClick={retryList}>Try again</Button>} details={listError.detail} />
      ) : null}

      <KnowsStack />
      {/* There from the first moment: while the bank was read the page was four folds and nothing to do, and that is the page four
          testers in eight judged, and left within ten seconds (round 64, 2026-12-31). An empty bank has its roads in the head. */}
      {aiReady ? <AskBox bank={bank} /> : keyless && questions.length ? <CheckBox bank={bank} questions={questions} /> : listing || listError ? null : <Opening />}
      {empty || (keyless && listing) || listError ? null : <WaysToStart bank={bank} />}

      <div className="card ov-folds">
        <About bank={bank} overview={overview} />
        <Categories bank={bank} questions={questions} loading={loading} />
        <WhoSees address={overview.data?.web_address ?? ""} known={!!overview.data} />
        <Settings key={reads} bank={bank} />
        <Fold id="ov-history" title="This bank so far" says={[
          activity?.started ? `since ${shortDate(activity.started)}` : "",
          activity ? `${plural(Object.values(activity.days).reduce((a, b) => a + b, 0), "change", "changes")} this year` : "",
          activity?.people.length ? plural(activity.people.length, "person", "people") : ""].filter(Boolean).join(" · ")}>
          <div className="ov-history__body">
            <Figures questions={questions} activity={activity} loading={loading} bank={bank} />
            <Activity activity={activity} problem={overview.error} onRetry={overview.retry} />
            <div className="ov-grid ov-grid--even">
              <Recent activity={activity} />
              <People activity={activity} />
            </div>
          </div>
        </Fold>
      </div>
    </div>
  );
}

/* One line of the page, folded: its name and, beside it, what is inside in a few words. */
function Fold({ id, title, says, className, children }:
  { id: string; title: string; says?: string; className?: string; children: ReactNode }) {
  return (
    <section className={className ? `ov-fold ${className}` : "ov-fold"} aria-labelledby={id}>
      <details>
        <summary className="ov-fold__line">
          <Icon name="chev-right" /><h2 className="ov-fold__title" id={id}>{title}</h2>
          <span className="ov-fold__says small muted">{says}</span>
        </summary>
        <div className="ov-fold__body">{children}</div>
      </details>
    </section>
  );
}

/* Who sees the questions and where they are: six testers of six asked, and nothing answered (2026-12-31). */
function WhoSees({ address, known }: { address: string; known: boolean }) {
  return (
    <Fold id="ov-who" title="Who sees these questions" says={!known ? "" : address ? "whoever has access to the bank on GitHub; the AI, only what you ask it to work on" : "only you: they are on this computer. The AI reads only what you ask it to work on"}>
      <ul className="stack-s">
        <li><b>Your bank.</b> {address ? <>Its questions are files kept on <a href={address} target="_blank" rel="noreferrer">GitHub ↗</a>, with a copy on this computer. Whoever may open that page sees them; if it is public, that is everybody. Who may is chosen there.</>
          : <>Its questions are files on this computer, with every version of each. Nobody else has them until you put the bank on GitHub or send them a file. So if this computer breaks, they go with it: <Link to="/settings/banks">Put on GitHub</Link>, or a download now and then, keeps a copy elsewhere.</>}</li>
        <li><b>Your students.</b> Nobody sees anything until you download questions for Moodle and import them there. The app isn't connected to your Moodle.</li>
        <li><b>The AI.</b> When you ask it for something, what you write, and the questions and files it works on, go to the provider whose key you saved. If you ask for nothing, nothing is sent. <Link to="/settings/keys">AI keys</Link></li>
        <li><b>STACK.</b> To show or check a question, it goes to the STACK server you use, on this computer or shared. <Link to="/settings/stack">STACK</Link></li>
        <li><b>Everybody.</b> Only a question you make a community question goes to the open bank, for others to use. Private is the usual choice.</li>
      </ul>
      <p className="small"><DataLink /></p>
    </Fold>
  );
}

/* The description's first words that aren't its title or markup, for its line. */
const firstWords = (markdown: string) => {
  const lines = markdown.split("\n").map((l) => l.trim()).filter(Boolean);
  const line = lines.find((l) => /^[\p{L}*_"“(]/u.test(l)) ?? lines[0] ?? "";
  return line.replace(/\[([^\]]*)\]\([^)]*\)/g, "$1").replace(/[#*_`]/g, "").trim();
};

// --- The four figures -----------------------------------------------------------------------------

function Figures({ questions, activity, loading, bank }:
  { questions: QuestionItem[]; activity: BankActivity | null; loading: boolean; bank: string }) {
  const cats = new Set(questions.map(categoryOf)).size;
  const versions = questions.reduce((n, q) => n + (q.version_count ?? 0), 0);
  // Every open draft, a new question's too (it said 0 with five of them being written, 2026-12-28).
  const open = useDrafts(bank).data?.drafts.length;
  const drafts = open ?? questions.filter((q) => q.open_branches.length).length;
  const changes = activity ? Object.values(activity.days).reduce((a, b) => a + b, 0) : null;
  const last = activity?.recent[0]?.date;
  const dash = loading ? "…" : "0";
  return (
    <section className="ov-figures" aria-label="This bank in figures">
      <Figure value={questions.length || dash} label="Questions" sub={questions.length ? `in ${plural(cats, "category", "categories")}` : undefined} />
      <Figure value={versions || dash} label="Versions" sub={questions.length && versions ? `${(versions / questions.length).toFixed(1)} a question` : undefined} />
      <Figure value={drafts || dash} label="Drafts open" sub={drafts ? <Link to={hrefFor("drafts", { bank })}>See In progress</Link> : "none waiting"} />
      <Figure value={changes ?? "…"} label="Changes this year" sub={last ? `latest ${shortDate(last)}` : undefined} />
    </section>
  );
}

function Figure({ value, label, sub }: { value: ReactNode; label: string; sub?: ReactNode }) {
  return (
    <div className="ov-figure card">
      <span className="ov-figure__label small muted">{label}</span>
      <span className="ov-figure__value">{value}</span>
      <span className="ov-figure__sub small muted">{sub ?? " "}</span>
    </div>
  );
}

// --- About this bank: the description -------------------------------------------------------------

const DESCRIPTION_HINT = "Markdown: # a heading, **bold**, - a list, [a link](https://…). Saved as the bank's README.md: "
  + "everyone who opens the bank sees it, and GitHub shows it on the bank's page.";

function About({ bank, overview }: { bank: string; overview: ReturnType<typeof useOverview> }) {
  const toast = useToast();
  const saved = overview.data?.description ?? "";
  const [editing, setEditing] = useState<{ bank: string; text: string; openedAs: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const open = editing?.bank === bank ? editing : null;

  const start = () => { setEditing({ bank, text: saved, openedAs: saved }); setProblem(null); };
  const save = () => {
    if (!open) return;
    setBusy(true);
    api.saveDescription(bank, open.text, open.openedAs).then(
      (next) => { overview.replace(next); setEditing(null); setProblem(null); toast("Saved: the bank's description.", true); },
      (e) => setProblem(e instanceof ApiError ? e.detail : String(e)),
    ).finally(() => setBusy(false));
  };

  return (
    <Fold id="ov-about" className="ov-about" title="About this bank" says={overview.data ? firstWords(saved) || "not described yet" : ""}>
      {open ? (
        <div className="ov-about__edit">
          <label className="sr-only" htmlFor="ov-description">The bank's description</label>
          <textarea id="ov-description" className="textarea ov-about__text" value={open.text} rows={14} autoFocus
            placeholder={"What this bank is for, who it's for, and how its categories are laid out."}
            aria-describedby="ov-description-hint" aria-invalid={problem ? true : undefined}
            onChange={(e) => setEditing({ ...open, text: e.target.value })} />
          <p className="small muted" id="ov-description-hint">{DESCRIPTION_HINT}</p>
          {problem ? <p className="small ov-about__problem" role="alert"><Icon name="alert" />{problem}</p> : null}
          <div className="btn-group">
            <Button kind="primary" size="sm" icon="check" onClick={save} loading={busy} loadingLabel="Saving…"
              disabled={open.text.trim() === open.openedAs.trim()}>Save</Button>
            <Button size="sm" kind="quiet" onClick={() => { setEditing(null); setProblem(null); }}>Cancel</Button>
          </div>
        </div>
      ) : !overview.data ? (
        overview.error ? <p className="muted small">The description couldn't be read. Nothing was changed.</p> : <SkeletonRows n={4} />
      ) : saved.trim() ? (
        <>
          <div className="ov-about__body"><Markdown source={saved} /></div>
          <Button size="sm" kind="quiet" icon="edit" onClick={start}>Edit</Button>
        </>
      ) : (
        <div className="ov-about__empty">
          <p className="prose">No description yet. Say what this bank is for, who it's for and how its categories are laid out:
            everyone who opens the bank sees it, and GitHub shows it on the bank's page.</p>
          <Button size="sm" icon="edit" onClick={start}>Write a description</Button>
        </div>
      )}
    </Fold>
  );
}

// --- Questions by category ------------------------------------------------------------------------

const MOST_BARS = 8;

/* "algebra / linear" -> "algebra": the bars count by top category, the tooltip lists what is inside. */
function topOf(category: string): string {
  return category.split("/")[0].trim() || NO_CATEGORY;
}

function Categories({ bank, questions, loading }: { bank: string; questions: QuestionItem[]; loading: boolean }) {
  const groups = useMemo(() => {
    const by = new Map<string, { n: number; inside: Map<string, number> }>();
    for (const q of questions) {
      const cat = categoryOf(q);
      const top = topOf(cat);
      const g = by.get(top) ?? { n: 0, inside: new Map() };
      g.n++;
      g.inside.set(cat, (g.inside.get(cat) ?? 0) + 1);
      by.set(top, g);
    }
    const sorted = [...by.entries()].sort((a, b) => b[1].n - a[1].n || a[0].localeCompare(b[0]));
    if (sorted.length <= MOST_BARS) return sorted.map(([name, g]) => ({ name, ...g, other: false }));
    const shown = sorted.slice(0, MOST_BARS - 1).map(([name, g]) => ({ name, ...g, other: false }));
    const rest = sorted.slice(MOST_BARS - 1);
    shown.push({ name: `${rest.length} other categories`, n: rest.reduce((a, [, g]) => a + g.n, 0), inside: new Map(), other: true });
    return shown;
  }, [questions]);
  const exact = useMemo(() => new Set(questions.map(categoryOf)), [questions]);
  const most = Math.max(1, ...groups.map((g) => g.n));

  return (
    <Fold id="ov-cats" className="ov-cats" title="Questions by category"
      says={loading ? "" : questions.length ? `${plural(questions.length, "question")} in ${plural(exact.size, "category", "categories")}` : "none yet"}>
      {loading ? <SkeletonRows n={5} /> : !groups.length ? (
        <p className="muted small">No questions yet: each category gets a bar here.</p>
      ) : (
        <ul className="ov-bars">
          {groups.map((g) => {
            const inside = [...g.inside.entries()].sort((a, b) => b[1] - a[1]);
            const tip = inside.length > 1 ? inside.map(([c, n]) => `${c}: ${n}`).join("\n") : `${g.name}: ${plural(g.n, "question")}`;
            const to = g.other ? hrefFor("questions", { bank })
              : hrefFor("questions", { bank }, exact.has(g.name) && g.name !== NO_CATEGORY ? { cat: g.name } : { q: g.name === NO_CATEGORY ? "" : g.name });
            return (
              <li key={g.name}>
                <Link className="ov-bar" to={to} title={tip}>
                  <span className="ov-bar__name">{g.name}</span>
                  <span className="ov-bar__track" aria-hidden="true">
                    <span className="ov-bar__fill" style={{ width: `${Math.max(2, (g.n / most) * 100)}%` }} />
                  </span>
                  <span className="ov-bar__n">{g.n}<span className="sr-only"> {g.n === 1 ? "question" : "questions"}</span></span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </Fold>
  );
}

// --- Settings: the bank's own, for everyone who uses it ---------------------------------------------

const SETTINGS_HINT = "Saved in the bank on GitHub, as you: everyone who uses this bank gets them.";
const VERSION_HINT = "Moodle runs a question's tests only when the question carries its STACK version, so every "
  + "question saved here and every download for Moodle carries this one. It also decides how detailed the tests "
  + "can be: from STACK 4.13 a test checks every step an answer takes through the marking; before that, only the last one.";
const PLACEMENTS: { value: FeedbackPlacement; label: string; hint: string }[] = [
  { value: "inline", label: "Next to its answer box", hint: "The student sees it right under the part they answered." },
  { value: "end", label: "All together after the question", hint: "Every part's feedback in one place, below the whole question." },
];

/* What Add to bank does about the open bank (work/sharing.tsx; DRAFT wording for Michele). */
const SHARING_DEFAULTS: { value: SharingDefault; label: string; hint: string }[] = [
  { value: "ask", label: "Ask each time", hint: "Add to bank asks whether it is a community or a private question, with Private picked." },
  { value: "private", label: "Always private", hint: "Every question added stays in this bank only, without asking; one already shared stays shared." },
  { value: "community", label: "Always community", hint: "Every question added goes to the open bank too, with its description, without asking." },
];

const sameSettings = (a: BankSettings, b: BankSettings) =>
  a.stack_version === b.stack_version && a.feedback_placement === b.feedback_placement
  && (a.sharing ?? "ask") === (b.sharing ?? "ask");

function Settings({ bank }: { bank: string }) {
  const toast = useToast();
  const [view, setView] = useState<{ bank: string; data: BankSettingsView } | null>(null);
  const [loadProblem, setLoadProblem] = useState<{ bank: string; detail: string } | null>(null);
  const [round, setRound] = useState(0);
  const [choice, setChoice] = useState<{ bank: string; settings: BankSettings } | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<{ detail: string; conflict: boolean } | null>(null);

  useEffect(() => {
    let live = true;
    api.bankSettings(bank).then(
      (data) => { if (!live) return; setView({ bank, data }); setLoadProblem(null); setChoice(null); setProblem(null); },
      (e) => { if (live) setLoadProblem({ bank, detail: e instanceof ApiError ? e.detail : String(e) }); },
    );
    return () => { live = false; };
  }, [bank, round]);

  const data = view?.bank === bank ? view.data : null;
  const failed = loadProblem?.bank === bank ? loadProblem.detail : null;
  const saved = data?.settings ?? null;
  const shown = choice?.bank === bank ? choice.settings : saved;
  const changed = !!saved && !!shown && !sameSettings(saved, shown);
  const pick = (next: Partial<BankSettings>) => { if (shown) { setChoice({ bank, settings: { ...shown, ...next } }); setProblem(null); } };

  const save = () => {
    if (!data || !shown) return;
    setBusy(true);
    api.saveBankSettings(bank, shown, data.settings).then(
      (next) => {
        setView({ bank, data: { ...data, settings: next.settings } });
        setChoice(null); setProblem(null);
        toast("Saved: this bank's settings.", true);
      },
      (e) => setProblem({ detail: e instanceof ApiError ? e.detail : String(e), conflict: e instanceof ApiError && e.status === 409 }),
    ).finally(() => setBusy(false));
  };

  // A number the list doesn't name (set by hand, or a release newer than this app) is still offered, as it is.
  const releases = data?.releases ?? [];
  const versionShown = shown?.stack_version ?? "";
  const unlisted = !!versionShown && !releases.some((r) => r.stack_version === versionShown);
  const releaseName = (version: string) => {
    const release = releases.find((r) => r.stack_version === version)?.release;
    return release ? `STACK ${release}` : `STACK version ${version}`;
  };
  const suggested = data?.suggested ?? null;
  const suggestedName = suggested ? (suggested.release ? `STACK ${suggested.release}` : `STACK version ${suggested.stack_version}`) : "";

  return (
    <Fold id="ov-settings" className="ov-settings" title="Settings"
      says={saved ? `${saved.stack_version ? releaseName(saved.stack_version) : "your Moodle's STACK version isn't set"}, for everyone in this bank` : "for everyone in this bank"}>
      {!data || !shown ? (
        failed ? (
          <div className="row-s"><p className="muted small">The bank's settings couldn't be read. Nothing was changed.</p>
            <Button size="sm" icon="refresh" onClick={() => setRound((r) => r + 1)}>Try again</Button></div>
        ) : <SkeletonRows n={3} />
      ) : (
        <div className="ov-settings__form">
          <div className="field">
            <label className="label" htmlFor="ov-stack-version">STACK version on your Moodle</label>
            <select id="ov-stack-version" className="select" value={versionShown} aria-describedby="ov-stack-version-hint"
              onChange={(e) => pick({ stack_version: e.target.value })}>
              <option value="">Not set</option>
              {unlisted ? <option value={versionShown}>{`STACK version ${versionShown}`}</option> : null}
              {releases.map((r) => <option key={r.stack_version} value={r.stack_version}>{`STACK ${r.release}`}</option>)}
            </select>
            {suggested && suggested.stack_version !== versionShown ? (
              <div className="ov-settings__suggest">
                <p className="small">{`Questions exported from your Moodle carry ${suggestedName} (${plural(suggested.questions, "question")}).`}</p>
                <Button size="sm" kind="quiet" icon="check" onClick={() => pick({ stack_version: suggested.stack_version })}>
                  {`Use ${suggestedName}`}</Button>
              </div>
            ) : null}
            <p className="hint" id="ov-stack-version-hint">{VERSION_HINT}</p>
          </div>

          <fieldset className="ov-settings__choices">
            <legend className="label">Feedback for each part</legend>
            {PLACEMENTS.map((o) => (
              <label key={o.value} className="check">
                <input type="radio" name="ov-feedback" checked={shown.feedback_placement === o.value}
                  onChange={() => pick({ feedback_placement: o.value })} />
                <span>{o.label}<br /><span className="small muted">{o.hint}</span></span>
              </label>
            ))}
          </fieldset>

          <fieldset className="ov-settings__choices">
            <legend className="label">New questions at Add to bank</legend>
            {SHARING_DEFAULTS.map((o) => (
              <label key={o.value} className="check">
                <input type="radio" name="ov-sharing" checked={(shown.sharing ?? "ask") === o.value}
                  onChange={() => pick({ sharing: o.value })} />
                <span>{o.label}<br /><span className="small muted">{o.hint}</span></span>
              </label>
            ))}
          </fieldset>

          {problem ? (
            <div className="ov-settings__problem" role="alert">
              <p className="small ov-about__problem"><Icon name="alert" /><span>{problem.detail}</span></p>
              {problem.conflict ? (
                <Button size="sm" icon="refresh" onClick={() => { setProblem(null); setRound((r) => r + 1); }}>See their settings</Button>
              ) : null}
            </div>
          ) : null}
          <p className="small muted">{SETTINGS_HINT}</p>
          <div className="btn-group">
            {/* Filled only once there is a change: at rest the page's one filled button is See the questions. */}
            <Button kind={changed || busy ? "primary" : "secondary"} size="sm" icon="check" onClick={save} loading={busy}
              loadingLabel="Saving…" disabled={!changed} reason={changed || busy ? undefined : "Nothing changed yet"}>Save</Button>
            {changed && !busy ? <Button size="sm" kind="quiet" onClick={() => { setChoice(null); setProblem(null); }}>Undo changes</Button> : null}
          </div>
        </div>
      )}
    </Fold>
  );
}

// --- Activity: the calendar of the year -----------------------------------------------------------

const DAY_MS = 86_400_000;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function isoDay(d: Date): string {
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}-${String(d.getUTCDate()).padStart(2, "0")}`;
}

/* The calendar's weeks (Monday first), from the Monday on or before `since` to today; null = a day outside the range. */
function weeksOf(activity: BankActivity, today: Date): { day: string; n: number }[][] {
  const since = new Date(`${activity.since}T00:00:00Z`);
  const start = new Date(since.getTime() - ((since.getUTCDay() + 6) % 7) * DAY_MS);
  const end = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  const weeks: { day: string; n: number }[][] = [];
  for (let t = start.getTime(); t <= end; t += DAY_MS) {
    const d = new Date(t);
    if ((d.getUTCDay() + 6) % 7 === 0) weeks.push([]);
    weeks[weeks.length - 1].push({ day: isoDay(d), n: t < since.getTime() ? -1 : activity.days[isoDay(d)] ?? 0 });
  }
  return weeks;
}

/* 0 for none, else 1-4 by the share of the busiest day: a few busy days don't wash the rest out (square root). */
function levelOf(n: number, most: number): number {
  if (n <= 0) return 0;
  return Math.min(4, Math.max(1, Math.ceil(Math.sqrt(n / most) * 4)));
}

function Activity({ activity, problem, onRetry }: { activity: BankActivity | null; problem: string | null; onRetry: () => void }) {
  const box = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<{ x: number; y: number; text: string } | null>(null);
  const weeks = useMemo(() => (activity ? weeksOf(activity, new Date()) : []), [activity]);
  const counts = activity ? Object.values(activity.days) : [];
  const total = counts.reduce((a, b) => a + b, 0);
  const most = Math.max(1, ...counts);
  const activeDays = counts.length;
  const busiestMonth = useMemo(() => {
    if (!activity) return null;
    const by = new Map<string, number>();
    for (const [day, n] of Object.entries(activity.days)) by.set(day.slice(0, 7), (by.get(day.slice(0, 7)) ?? 0) + n);
    const top = [...by.entries()].sort((a, b) => b[1] - a[1])[0];
    return top ? { month: `${MONTHS[Number(top[0].slice(5, 7)) - 1]} ${top[0].slice(0, 4)}`, n: top[1] } : null;
  }, [activity]);

  const show = (e: React.MouseEvent | React.FocusEvent, day: string, n: number) => {
    const cell = (e.currentTarget as HTMLElement).getBoundingClientRect();
    const outer = box.current?.getBoundingClientRect();
    if (!outer) return;
    const words = `${n ? plural(n, "change") : "No changes"} · ${shortDate(day)}`;
    setTip({ x: cell.left - outer.left + cell.width / 2, y: cell.top - outer.top, text: words });
  };

  return (
    <section className="card card--pad-l ov-activity" aria-labelledby="ov-activity">
      <div className="card__head">
        <h2 className="t-h2" id="ov-activity">Activity</h2>
        {activity ? (
          <p className="small muted ov-activity__sum">
            <b className="ov-ink">{plural(total, "change")}</b> on {plural(activeDays, "day")} in the last year
            {busiestMonth ? <> · busiest month {busiestMonth.month} ({busiestMonth.n})</> : null}
          </p>
        ) : null}
      </div>
      {problem && !activity ? (
        <div className="row-s"><p className="muted small">The bank's history couldn't be read. Nothing was changed.</p>
          <Button size="sm" icon="refresh" onClick={onRetry}>Try again</Button></div>
      ) : !activity ? <SkeletonRows n={3} /> : (
        <div className="ov-cal" ref={box} onMouseLeave={() => setTip(null)}>
          {/* The squares share the card's width: one column a week (--weeks), each square as tall as it is wide. */}
          <div className="ov-cal__scroll" style={{ "--weeks": weeks.length } as React.CSSProperties}>
            <div className="ov-cal__months" aria-hidden="true">
              {weeks.map((w, i) => {
                const first = w.find((d) => d.day.endsWith("-01"));
                const label = first && i < weeks.length - 2 ? MONTHS[Number(first.day.slice(5, 7)) - 1] : i === 0 ? MONTHS[Number(w[w.length - 1].day.slice(5, 7)) - 1] : "";
                return <span key={i}>{label}</span>;
              })}
            </div>
            <div className="ov-cal__body">
              <div className="ov-cal__days small muted" aria-hidden="true"><span>Mon</span><span /><span>Wed</span><span /><span>Fri</span><span /><span /></div>
              <div className="ov-cal__grid" role="img"
                aria-label={`${plural(total, "change")} on ${plural(activeDays, "day")} in the last year, one square a day`}>
                {weeks.map((w, i) => (
                  <div className="ov-cal__week" key={i}>
                    {w.map((d) => d.n < 0 ? <span key={d.day} className="ov-cal__cell is-out" /> : (
                      <span key={d.day} className={`ov-cal__cell ov-lv${levelOf(d.n, most)}`}
                        onMouseEnter={(e) => show(e, d.day, d.n)} />
                    ))}
                  </div>
                ))}
              </div>
            </div>
          </div>
          <div className="ov-cal__key small muted" aria-hidden="true">
            <span>Less</span>{[0, 1, 2, 3, 4].map((l) => <span key={l} className={`ov-cal__cell ov-lv${l}`} />)}<span>More</span>
          </div>
          {tip ? <div className="ov-tip" style={{ left: tip.x, top: tip.y }} role="presentation">{tip.text}</div> : null}
        </div>
      )}
    </section>
  );
}

// --- Latest changes and people --------------------------------------------------------------------

function Recent({ activity }: { activity: BankActivity | null }) {
  return (
    <section className="card card--pad-l" aria-labelledby="ov-recent">
      <div className="card__head"><h2 className="t-h2" id="ov-recent">Latest changes</h2></div>
      {!activity ? <SkeletonRows n={4} /> : !activity.recent.length ? (
        <p className="muted small">No change reached the bank in the last year.</p>
      ) : (
        <ol className="ov-recent">
          {activity.recent.map((c, i) => (
            <li key={i}>
              <span className="ov-recent__dot" aria-hidden="true" />
              <span className="ov-recent__what">{c.subject}</span>
              <span className="ov-recent__who small muted">{c.author} · {shortDate(c.date)}</span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function initials(name: string): string {
  const parts = name.replace(/[^\p{L}\p{N}\s.-]/gu, " ").split(/[\s._-]+/).filter(Boolean);
  return ((parts[0]?.[0] ?? "?") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

function People({ activity }: { activity: BankActivity | null }) {
  const most = Math.max(1, ...(activity?.people.map((p) => p.changes) ?? [1]));
  return (
    <section className="card card--pad-l" aria-labelledby="ov-people">
      <div className="card__head"><h2 className="t-h2" id="ov-people">People</h2><span className="small muted">changes this year</span></div>
      {!activity ? <SkeletonRows n={3} /> : !activity.people.length ? (
        <p className="muted small">Nobody changed the bank in the last year.</p>
      ) : (
        <ul className="ov-people">
          {activity.people.map((p) => (
            <li key={p.name}>
              <span className="ov-avatar" aria-hidden="true">{initials(p.name)}</span>
              <span className="ov-people__name">{p.name}</span>
              <span className="ov-bar__track" aria-hidden="true"><span className="ov-bar__fill" style={{ width: `${(p.changes / most) * 100}%` }} /></span>
              <span className="ov-bar__n">{p.changes}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
