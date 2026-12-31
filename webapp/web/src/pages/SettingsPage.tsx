/*
 * The desktop app's Settings, /settings/<section> (desktop step 3; mockup flow 14,
 * desktop.js; Michele 2026-10-08: all ten sections). Every setting saves when it is
 * changed. Question defaults are shown, not edited: penalty 0 and full marks for
 * follow-through are fixed in the code and the agents' prompts today (log of that day).
 *
 * The menu shows the sections in three groups (docs/ui_restructure.md 2.4 P19): Basics, the
 * four a newcomer needs (AI keys, Banks, GitHub, Moodle); Yours (Display, Language); For
 * experts (the rest). Each section names its group as the third element of SECTIONS, which
 * stays one array in its old order: tests/test_show_page_tool.py reads the ids from it, in
 * that order, to match the assistants' show_page. The menu's own order is MENU_ORDER.
 */
import { useEffect, useState, type ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import { ApiError, settingsApi, type CommunityBanksView, type MoodleSite, type OpenBankView, type SettingsView, type WebMode } from "../api";
import { useBanks } from "../bankData";
import { BackLink, Button, Dialog, EmptyState, ErrorCard, Icon, useToast } from "../components/ui";
import { forgetKeptRenders, PREVIEW_LANGUAGE_KEY } from "../preview/previewMemory";
import { stackServerChanged } from "../preview/readyQueue";
import {
  BankAdder, BanksProblem, Field, KeyForm, Mono, OpenBankState, OpenFolder, PutOnGitHub, WithGitHub, aKey, reloadSettings,
  useDesktopSettings, useId,
} from "../settings/parts";
import { HERE_SAYS, SHARED_SAYS, StackHereProgress, putStackHere, stackIsAnother, useStackHere } from "../settings/stackHere";
import { TEXT_SIZES, THEME_KEY, applyTheme, chooseTextSize, currentTextSize, currentTheme, type Theme } from "../settings/theme";
import { useScreen } from "../chat/useChat";
import { chooseForm, opensInAllFields } from "../editor/whichForm";
import { enterSends, rememberEnterSends } from "../chat/enterKey";
import { hrefFor, useLastBank } from "../shell/pages";
import { forgetMoodleView } from "../moodle/MoodleDownload";
import { APP_NAME } from "../shell/appName";
import { VersionLine } from "../shell/NewVersion";

/* Each section: its id (its address, and show_page's), its name, and its group in the menu. */
const SECTIONS = [
  ["keys", "AI keys", "basics"], ["assistants", "Assistants", "experts"], ["defaults", "Question defaults", "experts"],
  ["banks", "Banks", "basics"], ["stack", "STACK", "experts"], ["github", "GitHub", "basics"], ["reports", "Reports", "experts"],
  ["moodle", "Moodle", "basics"], ["display", "Display", "yours"], ["language", "Language", "yours"], ["internet", "Internet", "yours"],
  ["computer", "This computer", "experts"],
] as const;
type Section = (typeof SECTIONS)[number][0];
type Group = (typeof SECTIONS)[number][2];

/* The menu's order, every section once (tests/test_webapp_settings.py holds it to SECTIONS). For experts reads
   Assistants, then STACK, Reports, Question defaults, This computer, as the design lists them (docs/ui_restructure.md
   2.4 P19; Michele's design question 12, 2026-10-30: it showed SECTIONS' old order). Assistants leads it since it
   left the top bar for this menu (Michele, 2026-11-11). */
const MENU_ORDER: readonly Section[] = ["keys", "banks", "github", "moodle", "display", "language", "internet",
  "assistants", "stack", "reports", "defaults", "computer"];

/* The menu's groups, in their order: a newcomer sees the four basics first. */
const GROUPS: readonly (readonly [Group, string])[] = [["basics", "Basics"], ["yours", "Yours"], ["experts", "For experts"]];

/* Sections whose address opens another page: the menu links to that page itself. Assistants opens the
   Assistants page (docs/ui_restructure.md 9 Q3, its address redirected in shell/pages.json), where every
   assistant's box and "For all assistants" are, with its tabs. The id stays, for the assistants' show_page. */
const ELSEWHERE: Partial<Record<Section, string>> = { assistants: hrefFor("pipeline") };

export function SettingsPage() {
  const params = useParams();
  const { view, available, error } = useDesktopSettings();
  // Kept in the browser, so there wherever the app runs; the rest is the desktop app's.
  const anywhere: Partial<Record<Section, ReactNode>> = { display: <Display />, language: <Language /> };
  const section = (SECTIONS.some(([id]) => id === params.section) ? params.section : available === false ? "display" : "keys") as Section;
  const title = SECTIONS.find(([id]) => id === section)![1];
  useEffect(() => { document.title = `${title} · Settings · ${APP_NAME}`; }, [title]);
  useScreen({ page: "settings" });

  let content: ReactNode;
  if (anywhere[section]) content = anywhere[section];
  else if (error) content = <ErrorCard title="We couldn't read your settings." safe="Nothing was changed." actions={<Button onClick={reloadSettings}>Try again</Button>} details={error.detail} />;
  // A server that isn't the desktop app (a developer's, the stand-in) has nothing to set here: say
  // where its settings come from, and give a way on (docs/ui_restructure.md 8.10).
  else if (available === false) content = <EmptyState title="These settings live in the desktop app."
    text={<>This server runs from a developer's .env: its keys, banks and STACK server come from that file, and the desktop
      app keeps its settings in your own folder. The assistants' models are shown on the <Link to={hrefFor("pipeline")}>Assistants page</Link>.</>}
    actions={<Button kind="primary" to="/">Go to your questions</Button>} />;
  else if (!view) content = <p className="row-s muted" role="status"><span className="spinner" aria-hidden="true" />Opening…</p>;
  else content = {
    keys: <Keys view={view} />, assistants: null, defaults: <Defaults />, banks: <Banks view={view} />,
    stack: <Stack view={view} />, github: <GitHub view={view} />, reports: <Reports view={view} />, moodle: <Moodle view={view} />, internet: <Internet view={view} />, computer: <Computer view={view} />,
  }[section as Exclude<Section, "display" | "language">];

  return (
    <div className="page">
      <BackLink to="/" label="Overview" />
      <div className="settings">
        <nav className="settings-nav" aria-label="Settings sections">
          {GROUPS.map(([group, name]) => {
            const inMenu = MENU_ORDER.map((id) => SECTIONS.find(([s]) => s === id)!).filter(([, , g]) => g === group);
            return (
              <div key={group} className="settings-nav__group" role="group" aria-label={name}>
                <span className="settings-nav__heading" aria-hidden="true">{name}</span>
                {inMenu.map(([id, label]) => (
                  <Link key={id} to={ELSEWHERE[id] ?? hrefFor("settings", { section: id })} aria-current={id === section ? "page" : undefined}>{label}</Link>
                ))}
              </div>
            );
          })}
        </nav>
        <section className="set-section" aria-labelledby="set-h">
          <h1 className="t-h1" id="set-h">{title}</h1>
          {content}
          {view ? <p className="muted small">Every setting saves when you change it.</p> : null}
        </section>
      </div>
    </div>
  );
}

// --- AI keys -----------------------------------------------------------------------------

function Keys({ view }: { view: SettingsView }) {
  const toast = useToast();
  const [adding, setAdding] = useState<string | null>(null);
  const [testing, setTesting] = useState<string | null>(null);
  const [results, setResults] = useState<Record<string, { state: string; detail: string }>>({});
  const [deleting, setDeleting] = useState<string | null>(null);
  const saved = view.ai.providers.filter((p) => p.saved);
  const short = (id: string) => view.ai.providers.find((p) => p.id === id)?.short ?? id;
  const addingProvider = view.ai.providers.find((p) => p.id === adding);
  const test = (id: string) => {
    setTesting(id);
    settingsApi.testKey(id).then((r) => setResults((x) => ({ ...x, [id]: r })), (e) => setResults((x) => ({ ...x, [id]: { state: "unreachable", detail: (e as ApiError).detail } })))
      .finally(() => setTesting(null));
  };
  const remove = (id: string) => settingsApi.deleteKey(id).then(() => { setDeleting(null); reloadSettings(); toast(`Deleted the ${short(id)} key.`, true); });
  return (
    <>
      {saved.length ? (
        <div className="card divider-list" style={{ padding: 0 }}>
          {view.ai.providers.filter((p) => p.saved).map((p) => {
            const r = results[p.id];
            return (
              <div key={p.id} className="set-row">
                <div><b>{p.name}</b><br /><span className="muted small">Kept safely by this computer</span></div>
                <div className="row-s">
                  {testing === p.id ? <span className="row-s small"><span className="spinner" aria-hidden="true" />Checking…</span>
                    : r?.state === "works" ? <span className="ok small"><Icon name="check" /> Works</span>
                    : r?.state === "refused" ? <span className="bad small"><Icon name="alert" /> Refused</span>
                    : r ? <span className="small" style={{ color: "var(--warning)" }}><Icon name="alert" /> Couldn't reach {p.short}</span> : null}
                  <Button size="sm" onClick={() => test(p.id)}>Check</Button>
                  <Button size="sm" onClick={() => setAdding(p.id)}>Replace</Button>
                  <Button size="sm" kind="quiet" icon="trash" label={`Delete the ${p.name} key`} onClick={() => setDeleting(p.id)}>Delete</Button>
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <EmptyState title="No AI keys." text="You don't need one: writing, editing, checking with STACK and adding to the bank all work without. A key lets the Planner and the AI author help." />
      )}
      <div className="btn-group">
        {view.ai.providers.filter((p) => !p.saved).map((p) => <Button key={p.id} icon="plus" onClick={() => setAdding(p.id)}>Add {aKey(p.short)}</Button>)}
      </div>
      <p className="muted small">One key is enough: every assistant then runs on that provider. With several, they run on the first of Anthropic, xAI, OpenAI and OpenRouter that has a key; change any assistant's model on the Assistants page.</p>
      {addingProvider ? (
        <Dialog title={`${addingProvider.saved ? "Replace" : "Add"} the ${addingProvider.short} key`} onClose={() => setAdding(null)}>
          <KeyForm provider={addingProvider} onSaved={() => { setAdding(null); toast("Works. Saved.", true); }} />
        </Dialog>
      ) : null}
      {deleting ? (
        <Dialog alert title={`Delete your ${short(deleting)} key?`} onClose={() => setDeleting(null)}
          foot={<><Button onClick={() => setDeleting(null)}>Cancel</Button><Button kind="danger" onClick={() => void remove(deleting)}>Delete key</Button></>}>
          <p>Assistants on this provider stop until you add a key or choose another model on the Assistants page. Nothing else changes.</p>
        </Dialog>
      ) : null}
    </>
  );
}

// --- Question defaults (shown, not edited yet) --------------------------------------------

function Defaults() {
  const bank = useLastBank();
  return (
    <>
      <div className="card divider-list" style={{ padding: 0 }}>
        <div className="set-row"><div><b>Penalty for each wrong try</b><br /><span className="muted small">Every question, by hand or by the AI author.</span></div><b>0</b></div>
        <div className="set-row"><div><b>When a later part correctly uses a student's wrong earlier answer</b><br /><span className="muted small">The error counts once.</span></div><b>full marks</b></div>
        <div className="set-row"><div><b>New questions in</b><br /><span className="muted small">Each question can add languages.</span></div><b>English</b></div>
      </div>
      <p>Your own habits (a decimal comma, "Work out" and never "Calculate", no "Well done!") go in {bank ? <Link to={hrefFor("rules", { bank })}>Rules</Link> : "Rules"}, in plain words: every new question follows them.</p>
      <p className="muted small">The three above are built in, for every question.</p>
    </>
  );
}

// --- Banks ---------------------------------------------------------------------------------

function Banks({ view }: { view: SettingsView }) {
  const toast = useToast();
  // ?add=1 (the top bar's bank menu, "Add a bank") opens with the adder already showing.
  const [searchParams, setSearchParams] = useSearchParams();
  const [adding, setAdding] = useState(searchParams.get("add") === "1");
  useEffect(() => {
    if (searchParams.get("add") !== "1") return;
    setAdding(true);
    setSearchParams((p) => { p.delete("add"); return p; }, { replace: true }); // a reload doesn't reopen it
  }, [searchParams, setSearchParams]);
  const [removing, setRemoving] = useState<string | null>(null);
  const [putting, setPutting] = useState<string | null>(null);   // the bank going to GitHub
  const [problem, setProblem] = useState<string | null>(null);
  const act = (p: Promise<unknown>, done: string) => p.then(() => { reloadSettings(); toast(done, true); }, (e) => setProblem((e as ApiError).detail));
  return (
    <>
      <BanksProblem view={view} />
      {view.banks.length ? (
        <div className="card divider-list" style={{ padding: 0 }}>
          {view.banks.map((b) => (
            <div key={b.name} className="set-row">
              <div><b>{b.name}</b>{b.default ? <span className="muted small"> default</span> : null}<br /><Mono>{b.path}</Mono><br />
                <span className="muted small">{b.layout === "gitsync" ? "Moodle Gitsync layout" : "one folder per question"}{b.here ? " · on this computer only" : ""}</span></div>
              <div className="row-s set-row__actions">
                <OpenFolder path={b.path} />
                {b.here ? <Button size="sm" onClick={() => setPutting(b.name)}>Put on GitHub</Button> : null}
                {!b.default ? <Button size="sm" onClick={() => void act(settingsApi.makeDefault(b.name), `${b.name} opens first now.`)}>Make default</Button> : null}
                <Button size="sm" kind="quiet" onClick={() => setRemoving(b.name)}>Remove from the app</Button>
              </div>
            </div>
          ))}
        </div>
      ) : <EmptyState title="No banks yet." text="Start a new one, copy one from GitHub, or add a folder." />}
      {problem ? <ErrorCard title="That didn't work." safe={problem} /> : null}
      {adding ? <BankAdder view={view} onAdded={(name) => { setAdding(false); toast(`Added ${name}.`, true); }} />
        : <div><Button icon="plus" onClick={() => setAdding(true)}>Add a bank</Button></div>}
      {view.open_bank ? <OpenBank bank={view.open_bank} /> : null}
      {view.community_banks ? <CommunityBanks start={view.community_banks} /> : null}
      {removing ? (
        <Dialog alert title={`Remove ${removing} from the app?`} onClose={() => setRemoving(null)}
          foot={<><Button onClick={() => setRemoving(null)}>Cancel</Button><Button kind="danger" onClick={() => { void act(settingsApi.removeBank(removing), `Removed ${removing}. Its folder isn't touched.`); setRemoving(null); }}>Remove</Button></>}>
          <p>The app stops showing it. Its folder on this computer isn't touched, nor the bank on GitHub if it has one; you can add it again any time.</p>
        </Dialog>
      ) : null}
      {putting ? (
        <Dialog title={`Put ${putting} on GitHub`} onClose={() => setPutting(null)}>
          <PutOnGitHub view={view} bank={putting} onDone={(said) => { setPutting(null); toast(said, true); }} />
        </Dialog>
      ) : null}
    </>
  );
}

/*
 * The open bank (agents/open_bank.py): the shared questions and plans every copy of the app reads, which the
 * app copies to this computer and updates by itself. Its address is a setting with a default, IDEMS's repo
 * (Michele, 2026-11-26: "part of Stacker. Editable, of course."); a new address is copied at once, into a
 * folder of its own.
 */
function OpenBank({ bank }: { bank: OpenBankView }) {
  const toast = useToast();
  const urlId = useId("open-bank-url");
  const [url, setUrl] = useState(bank.url);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => { setUrl(bank.url); }, [bank.url]);
  const save = (to: string | null) => {
    setProblem(null);
    settingsApi.setOpenBank(to).then((saved) => {
      setUrl(saved.url);
      reloadSettings();
      toast(to ? "Saved. The app copies the open bank from there now." : "Back to IDEMS's open bank.", true);
    }, (e) => setProblem((e as ApiError).detail));
  };
  return (
    <section className="card stack-s" aria-labelledby={`${urlId}-h`}>
      <h2 className="t-h3" id={`${urlId}-h`}>Open bank</h2>
      <p className="muted small">Shared STACK questions with their plans. The Planner looks in it, with your own banks, for
        questions like the one you ask for, and the AI author takes examples from it. The app keeps a copy of it on this
        computer and updates it once a day.</p>
      <OpenBankState bank={bank} />
      {bank.own ? <p className="muted small">OPEN_BANK_DIR in your settings names a copy of your own, so the app reads that
        one and leaves it as it is. Without it, the app keeps its own copy of the address below.</p> : null}
      {bank.cloned ? <div><OpenFolder path={bank.dir} /></div> : null}
      <Field id={urlId} label="Address" error={problem ?? undefined}
        hint="Where the app copies it from. Leave it blank for IDEMS's open bank.">
        <div className="row-s"><input className="input input--mono grow" id={urlId} value={url} onChange={(e) => setUrl(e.target.value)} />
          <Button kind="primary" onClick={() => save(url.trim() || null)}>Use it</Button></div>
      </Field>
      {bank.default_url && bank.url !== bank.default_url
        ? <div><Button size="sm" kind="quiet" onClick={() => save(null)}>Back to IDEMS's open bank</Button></div> : null}
    </section>
  );
}

/*
 * The community banks (agents/community_banks.py): STACK banks their communities shared, checked by STACKER, read
 * beside the open bank (Michele, 2026-11-28). Each one's state; the list is ours unless the person types their own
 * (one address a line); Update now copies or updates them all at once. While one is being copied, this asks every
 * few seconds how it goes.
 */
function CommunityBanks({ start }: { start: CommunityBanksView }) {
  const toast = useToast();
  const listId = useId("community-banks");
  const [view, setView] = useState(start);
  const shown = (v: CommunityBanksView) => (v.off ? "" : v.banks.map((b) => b.url).join("\n"));
  const [urls, setUrls] = useState(shown(start));
  const [problem, setProblem] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  useEffect(() => { setView(start); setUrls(shown(start)); }, [start]);
  const busy = view.banks.some((b) => b.busy);
  useEffect(() => {
    if (!busy) return;
    const timer = window.setInterval(() => {
      settingsApi.communityBanks().then(setView, () => undefined);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [busy]);
  const save = (to: string[] | null) => {
    setProblem(null);
    settingsApi.setCommunityBanks(to).then((saved) => {
      setView(saved);
      setUrls(shown(saved));
      toast(to === null ? "Back to STACKER's community banks." : to.length ? "Saved. The app copies those banks now." : "No community banks are read now.", true);
    }, (e) => setProblem((e as ApiError).detail));
  };
  const update = () => {
    setAsking(true);
    settingsApi.updateCommunityBanks().then((now) => { setAsking(false); setView(now); },
      (e) => { setAsking(false); setProblem(e instanceof ApiError ? e.detail : String(e)); });
  };
  const read = view.banks.filter((b) => b.found).length;
  return (
    <section className="card stack-s" aria-labelledby={`${listId}-h`}>
      <h2 className="t-h3" id={`${listId}-h`}>Community banks</h2>
      <p className="muted small">STACK banks their communities shared, checked by STACKER: only the questions that passed, one
        copy of each. The Planner and the AI author look in them too, beside the open bank. The app keeps a copy of each
        on this computer and updates it once a day.</p>
      {view.banks.length ? (
        <>
          <p className="small">{read} of {view.banks.length} read.</p>
          <ul className="stack-s small">
            {view.banks.map((b) => (
              <li key={b.dir || b.url}>
                <strong>{b.name}</strong>{" "}
                {b.busy ? <span className="muted">— {b.busy === "copying" ? "copying it to this computer…" : "updating it…"}</span>
                  : b.found ? <span className="muted">— found{b.updated ? `, updated ${b.updated}` : ""}{b.own ? ", your own copy, which the app doesn't update" : ""}</span>
                  : <span className="muted">— not found: {b.problem}</span>}
              </li>
            ))}
          </ul>
        </>
      ) : <p className="muted small">{view.off ? "None are read: the list is empty." : "None."}</p>}
      {view.own_dirs ? <p className="muted small">COMMUNITY_BANK_DIRS in your settings names folders of your own, so the app
        reads those and leaves them as they are.</p> : (
        <>
          {view.banks.length ? <div><Button size="sm" kind="quiet" loading={asking} onClick={update}>Update now</Button></div> : null}
          <Field id={listId} label="Addresses" error={problem ?? undefined}
            hint="One bank a line, where the app copies it from. Empty the box to read none.">
            <textarea className="input input--mono" id={listId} rows={Math.max(3, Math.min(10, urls.split("\n").length + 1))}
              value={urls} onChange={(e) => setUrls(e.target.value)} />
          </Field>
          <div className="row-s">
            <Button kind="primary" onClick={() => save(urls.split("\n").map((u) => u.trim()).filter(Boolean))}>Use them</Button>
            {!view.ours ? <Button size="sm" kind="quiet" onClick={() => save(null)}>Back to STACKER's community banks</Button> : null}
          </div>
        </>
      )}
    </section>
  );
}

// --- STACK ---------------------------------------------------------------------------------

function Stack({ view }: { view: SettingsView }) {
  const toast = useToast();
  const urlId = useId("stack-url");
  // Which server: IDEMS's (the default), Edinburgh's, or one the person types.
  type Choice = "here" | "idems" | "edinburgh" | "own";
  const job = useStackHere();
  const { here } = view.stack;
  const [choice, setChoice] = useState<Choice>(view.stack.is_here ? "here" : view.stack.is_idems ? "idems" : view.stack.is_edinburgh ? "edinburgh" : "own");
  const [url, setUrl] = useState(choice === "own" ? view.stack.url : "http://localhost:3080");
  const [check, setCheck] = useState<{ answered: boolean; seconds: number; problem: string } | "checking" | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const address = (c: Choice) => (c === "own" ? url : c === "edinburgh" ? view.stack.edinburgh_url : null);
  const save = (c: Choice) => {
    setProblem(null);
    // Another STACK server may render a question differently: the previews kept in this page go, and
    // whether it runs on this machine (how much is got ready ahead: preview/readyQueue.ts) is asked again.
    settingsApi.setStack(address(c)).then(() => { forgetKeptRenders(); stackServerChanged(); reloadSettings(); toast("Saved. Checks use it from now on.", true); setCheck(null); },
      (e) => setProblem((e as ApiError).detail));
  };
  const pick = (c: Choice) => {
    if (c === "here") { putStackHere(); return; }
    setChoice(c);
    if (c !== "own") save(c);
  };
  // It ended while this page was open: that is the choice now.
  const [wasHere, setWasHere] = useState(view.stack.is_here);
  if (wasHere !== view.stack.is_here) { setWasHere(view.stack.is_here); if (view.stack.is_here) setChoice("here"); }
  const takeOff = () => { settingsApi.stackNotHere().then(() => { stackIsAnother(); setChoice("idems"); toast("STACK was taken off this computer. IDEMS's server is used.", true); }, (e) => setProblem((e as ApiError).detail)); };
  const idle = (on: boolean) => { settingsApi.setIdleChecks(on).then(() => reloadSettings(), (e) => setProblem((e as ApiError).detail)); };
  const test = () => { setCheck("checking"); settingsApi.testStack(choice === "here" ? undefined : address(choice) ?? view.stack.idems_url).then(setCheck, () => setCheck(null)); };
  return (
    <>
      <fieldset className="card stack-s" style={{ margin: 0 }}><legend className="label">Check questions with</legend>
        {here.offered || view.stack.is_here ? (
          <>
            <label className="check"><input type="radio" name="stack" checked={choice === "here"} disabled={job.state === "running"} onChange={() => pick("here")} />
              <span><b>STACK on this computer</b> <span className="muted small">{here.installed ? "it is here already" : `${here.download_mb} MB to download, ${here.disk_mb} MB on disk`}</span><br /><span className="small">{HERE_SAYS}</span></span></label>
            <StackHereProgress />
          </>
        ) : null}
        <label className="check"><input type="radio" name="stack" checked={choice === "idems"} onChange={() => pick("idems")} />
          <span><b>IDEMS's STACK server</b> <span className="muted small">{SHARED_SAYS}</span><br /><Mono>{view.stack.idems_url}</Mono></span></label>
        <label className="check"><input type="radio" name="stack" checked={choice === "edinburgh"} onChange={() => pick("edinburgh")} />
          <span><b>Edinburgh's STACK server</b> <span className="muted small">the University of Edinburgh's demo server, small on purpose: for trying things out, not to rely on</span><br /><Mono>{view.stack.edinburgh_url}</Mono></span></label>
        <label className="check"><input type="radio" name="stack" checked={choice === "own"} onChange={() => pick("own")} />
          <span><b>My own STACK server</b> <span className="muted small">for example STACK-API in Docker on this computer</span></span></label>
        {choice === "own" ? (
          <Field id={urlId} label="Address" error={problem ?? undefined}>
            <div className="row-s"><input className="input input--mono grow" id={urlId} value={url} onChange={(e) => setUrl(e.target.value)} />
              <Button kind="primary" onClick={() => save("own")}>Use it</Button></div>
          </Field>
        ) : null}
      </fieldset>
      {check === "checking" ? <p className="row-s small" role="status"><span className="spinner" aria-hidden="true" />Asking STACK…</p>
        : check?.answered ? <p className="row-s small" role="status"><span className="ok"><Icon name="check" /></span>Answered in {check.seconds} s.{check.seconds > 5 ? " It may have been asleep; the next checks are usually quicker." : ""}</p>
        : check ? <ErrorCard title="The STACK server isn't answering." safe="Checking with STACK, the student preview and builds wait until it's back; writing and editing by hand work." details={check.problem} /> : null}
      <div className="row-s"><Button size="sm" onClick={test}>Check it answers</Button>
        {here.installed && job.state !== "running" ? <Button size="sm" kind="quiet" onClick={takeOff}>Take STACK off this computer</Button> : null}</div>
      {/* On the two shared servers it never runs, whatever this says (agents/idle_checks.py). */}
      <label className="check"><input type="checkbox" checked={view.stack.idle_checks && choice !== "idems" && choice !== "edinburgh"} disabled={choice === "idems" || choice === "edinburgh"} onChange={(e) => idle(e.target.checked)} />
        <span><b>Check my banks while I'm away</b><br /><span className="muted small">{choice === "idems" || choice === "edinburgh" ? "Not on a server shared with others: it needs STACK on this computer, or your university's."
          : "After five seconds without a key or a click, one question at a time, never on battery. Nothing in your banks changes; the list shows a tick beside each question checked."}</span></span></label>
      <p className="muted small">What goes to the STACK server: the question and test answers, never student data.</p>
    </>
  );
}

// --- GitHub --------------------------------------------------------------------------------

function GitHub({ view }: { view: SettingsView }) {
  const toast = useToast();
  const [confirm, setConfirm] = useState(false);
  if (!view.github.login) {
    return (
      <>
        <p className="muted">GitHub is where a bank goes to be shared, with colleagues or with your other computer. A bank on this computer only doesn't need it.</p>
        <WithGitHub view={view}>{null}</WithGitHub>
      </>
    );
  }
  return (
    <>
      <div className="card divider-list" style={{ padding: 0 }}>
        <div className="set-row"><div><b>@{view.github.login}</b><br /><span className="muted small">Signed in on this computer. git and the gh tool use the same sign-in.</span></div>
          <Button size="sm" onClick={() => setConfirm(true)}>Sign out on this computer</Button></div>
      </div>
      {confirm ? (
        <Dialog alert title="Sign out of GitHub on this computer?" onClose={() => setConfirm(false)}
          foot={<><Button onClick={() => setConfirm(false)}>Cancel</Button><Button kind="danger" onClick={() => settingsApi.logout().then(() => { setConfirm(false); reloadSettings(); toast("Signed out of GitHub on this computer.", true); })}>Sign out</Button></>}>
          <p>The app, git and the gh tool all sign out: saving and sharing stop until you sign in again. Your banks and the questions on this computer aren't touched.</p>
        </Dialog>
      ) : null}
    </>
  );
}

// --- Moodle --------------------------------------------------------------------------------

/*
 * Whether the assistants in the chats may read web pages and search (agents/web_access.py). Asked the first time
 * by default (Michele, 2026-12-28): the chat's card writes the same setting.
 */
function Internet({ view }: { view: SettingsView }) {
  const toast = useToast();
  const [mode, setMode] = useState(view.web.mode);
  const [problem, setProblem] = useState<string | null>(null);
  const pick = (next: WebMode) => {
    const before = mode;
    setMode(next);
    settingsApi.setWeb(next).then(() => { setProblem(null); reloadSettings(); toast("Saved.", true); },
      (e) => { setMode(before); setProblem((e as ApiError).detail); });
  };
  const choice = (value: WebMode, label: string, hint: string) => (
    <label className="check"><input type="radio" name="web" checked={mode === value} onChange={() => pick(value)} />
      <span><b>{label}</b> <span className="muted small">· {hint}</span></span></label>
  );
  return (
    <>
      <p className="muted prose">The Guide, the Planner and the Coordinator can read a web page you name (a syllabus, an exercise
        sheet, STACK's documentation) and search the web for you. They are told never to put anything from your banks in a search.</p>
      <fieldset className="stack-s mat-scope">
        <legend className="label">May they go online?</legend>
        {choice("ask", "Ask me the first time", "the chat shows a card with Allow")}
        {choice("on", "Yes", "when it helps with what you asked")}
        {choice("off", "No", "they say so, and go on without")}
      </fieldset>
      {problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
      <p className="muted small prose">Reading a page is free. {view.web.search
        ? `A search costs about ${view.web.search === "anthropic" ? "1 cent" : "2 cents"}, on your ${view.web.search === "anthropic" ? "Anthropic" : "OpenRouter"} key.`
        : "Searching needs an Anthropic or an OpenRouter key (AI keys); without one they can still read a page you name."}</p>
    </>
  );
}

/*
 * Reports (agents/reporting.py, issue #13 milestone 3): what the assistants do with a problem every
 * user would hit. Automatic by default (Michele, 2026-10-14); STACK's tracker is the one exception,
 * a draft by default, because it is public and other people's.
 */
function Reports({ view }: { view: SettingsView }) {
  const toast = useToast();
  const id = useId("report-repo");
  // The choice shows at once; a save the server refuses puts the last saved one back.
  const [r, setR] = useState(view.reporting);
  const [repo, setRepo] = useState(view.reporting.repo);
  const [problem, setProblem] = useState<string | null>(null);
  const save = (issues: string, upstream: string, where: string, fixes: string = r.fixes) => {
    const before = r;
    setR({ ...r, issues: issues as typeof r.issues, upstream: upstream as typeof r.upstream, fixes: fixes as typeof r.fixes });
    return settingsApi.setReporting(issues, upstream, fixes, where)
      .then(() => { setProblem(null); reloadSettings(); toast("Saved.", true); },
        (e) => { setR(before); setProblem((e as ApiError).detail); });
  };
  const choice = (name: string, value: string, current: string, label: ReactNode, onPick: () => void) => (
    <label className="check"><input type="radio" name={name} checked={current === value} onChange={onPick} /><span>{label}</span></label>
  );
  return (
    <>
      <p className="muted prose">While they work, the assistants may find a problem every user would hit: a bug in this app, a rule
        their shared instructions lack, or a limitation of STACK or Maxima. Reports are public on GitHub, under your GitHub name,
        and never include anything from your banks.</p>
      <fieldset className="stack-s mat-scope">
        <legend className="label">Problems in this app or its assistants</legend>
        {choice("issues", "auto", r.issues, <><b>Report them automatically</b> <span className="muted small">· recommended: the chat shows each one with its link, and you can close it</span></>, () => void save("auto", r.upstream, repo))}
        {choice("issues", "ask", r.issues, <><b>Ask me first</b> <span className="muted small">· the chat shows a draft with File this issue</span></>, () => void save("ask", r.upstream, repo))}
        {choice("issues", "off", r.issues, <><b>Don't report them</b></>, () => void save("off", r.upstream, repo))}
      </fieldset>
      <fieldset className="stack-s mat-scope">
        <legend className="label">Small fixes to the assistants' instructions</legend>
        {choice("fixes", "auto", r.fixes, <><b>Propose them as a pull request automatically</b> <span className="muted small">· recommended: the tests run on it and a maintainer reviews it before anything changes</span></>, () => void save(r.issues, r.upstream, repo, "auto"))}
        {choice("fixes", "off", r.fixes, <><b>Only report them</b> <span className="muted small">· the fix goes in the issue</span></>, () => void save(r.issues, r.upstream, repo, "off"))}
      </fieldset>
      <fieldset className="stack-s mat-scope">
        <legend className="label">Problems in STACK or Maxima</legend>
        {choice("upstream", "draft", r.upstream, <><b>Draft a report for me to file</b> <span className="muted small">· recommended: STACK's GitHub is public, so you read it first</span></>, () => void save(r.issues, "draft", repo))}
        {choice("upstream", "auto", r.upstream, <><b>File them on STACK's GitHub automatically</b> <span className="muted small">· in your name</span></>, () => void save(r.issues, "auto", repo))}
      </fieldset>
      <Field id={id} label="Where reports go" error={problem ?? undefined}
        hint={`The project's repository on GitHub, as owner/name. Normally ${r.default_repo}.`}>
        <div className="row-s"><input className="input grow" id={id} value={repo} onChange={(e) => setRepo(e.target.value)} />
          <Button onClick={() => void save(r.issues, r.upstream, repo)}>Save</Button></div>
      </Field>
    </>
  );
}

/*
 * Your Moodles: each a name and its course's import page, the only thing this app keeps for
 * Moodle (it never connects to Moodle itself, CLAUDE.md "No Moodle connection"). Several since
 * 2026-11-09 (Michele: "we should be able to set up multiple moodles, not just one"): a school's
 * and a university's, or two courses. The first is used first (an assistant's single link); every
 * Download for Moodle offers them all. Said here where the links show, so a person knows what this
 * setting changes (docs/ui_restructure.md 2.4 P19): after every Download for Moodle
 * (moodle/MoodleDownload.tsx, from GET /api/moodle) and in the Download for Moodle menu.
 */
type MoodleRow = MoodleSite & { key: number };
let moodleRowKey = 0;
const asRows = (moodles: MoodleSite[]): MoodleRow[] => moodles.map((m) => ({ ...m, key: ++moodleRowKey }));

function Moodle({ view }: { view: SettingsView }) {
  const toast = useToast();
  const id = useId("moodle");
  const saved = view.moodle.moodles ?? (view.moodle.import_url ? [{ name: "", import_url: view.moodle.import_url }] : []);
  const [rows, setRows] = useState<MoodleRow[]>(() => asRows(saved.length ? saved : [{ name: "", import_url: "" }]));
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { banks } = useBanks();
  const bank = useLastBank(banks);
  const same = JSON.stringify(rows.filter((r) => r.name.trim() || r.import_url.trim()).map(({ name, import_url }) => ({ name: name.trim(), import_url: import_url.trim() })))
    === JSON.stringify(saved.map(({ name, import_url }) => ({ name, import_url })));
  const change = (key: number, part: Partial<MoodleSite>) => setRows(rows.map((r) => (r.key === key ? { ...r, ...part } : r)));
  const remove = (key: number) => { const left = rows.filter((r) => r.key !== key); setRows(left.length ? left : asRows([{ name: "", import_url: "" }])); };
  const first = (key: number) => setRows([...rows.filter((r) => r.key === key), ...rows.filter((r) => r.key !== key)]);
  // forgetMoodleView: every Download for Moodle after this reads the new list, not the one it kept.
  const save = () => {
    setBusy(true);
    settingsApi.setMoodles(rows.map(({ name, import_url }) => ({ name, import_url }))).then(
      (r) => { setProblem(null); setRows(asRows(r.moodles.length ? r.moodles : [{ name: "", import_url: "" }])); forgetMoodleView(); reloadSettings(); toast("Saved.", true); },
      (e) => setProblem((e as ApiError).detail),
    ).finally(() => setBusy(false));
  };
  return (
    <>
      <p className="muted prose">This app doesn't connect to Moodle: you download a file and import it on your Moodle's import
        page. Keep each Moodle you import into here, a course's import page each, and it is one click away.</p>
      <div className="stack-s" role="group" aria-labelledby={`${id}-list`}>
        <h2 className="t-h3" id={`${id}-list`}>Your Moodles</h2>
        <ol className="set-moodles">
          {rows.map((r, i) => (
            <li key={r.key} className="set-moodle">
              <div className="set-moodle__fields">
                <label className="sr-only" htmlFor={`${id}-name-${r.key}`}>Moodle {i + 1}: its name</label>
                <input className="input set-moodle__name" id={`${id}-name-${r.key}`} value={r.name} placeholder="Its name, e.g. Trieste"
                  onChange={(e) => change(r.key, { name: e.target.value })} />
                <label className="sr-only" htmlFor={`${id}-url-${r.key}`}>Moodle {i + 1}: its import page</label>
                <input className="input grow" id={`${id}-url-${r.key}`} value={r.import_url}
                  placeholder="https://moodle.your-school.example/question/bank/importquestions/…"
                  onChange={(e) => change(r.key, { import_url: e.target.value })} />
              </div>
              <div className="row-s set-moodle__acts">
                {i === 0 && rows.length > 1 ? <span className="badge badge--accent">Used first</span> : null}
                {i > 0 ? <Button size="sm" kind="quiet" icon="up" onClick={() => first(r.key)} title="The first one is the one an assistant links to">Use first</Button> : null}
                {rows.length > 1 || r.name || r.import_url
                  ? <Button size="sm" kind="quiet" icon="trash" label={`Remove ${r.name || `Moodle ${i + 1}`}`} onClick={() => remove(r.key)}>Remove</Button> : null}
              </div>
            </li>
          ))}
        </ol>
        <p className="hint">For each: open the course's question bank in Moodle, choose Import, and copy the address. A Moodle
          with no name is named after its site.</p>
        {problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
        <div className="btn-group">
          <Button size="sm" icon="plus" onClick={() => setRows([...rows, ...asRows([{ name: "", import_url: "" }])])}
            disabled={rows.length >= 20}>Add a Moodle</Button>
          <Button size="sm" kind="primary" icon="check" onClick={save} loading={busy} loadingLabel="Saving…" disabled={same}>Save</Button>
        </div>
      </div>
      <div className="stack-s">
        <h2 className="t-h3">Where these links are used</h2>
        <ul className="muted prose set-uses">
          <li>After every <b>Download for Moodle</b>, for a question, ticked questions, a category or a quiz: the message that
            says the file is ready offers each Moodle's import page.</li>
          <li>On {bank ? <Link to={hrefFor("questions", { bank })}>Questions</Link> : "Questions"} and a bank's Overview, in
            the <b>Download for Moodle</b> menu.</li>
          <li>When an assistant hands you a file to import, it names them too.</li>
        </ul>
        <p className="muted small">Without any, those places say how to import the file and offer to set one here.</p>
      </div>
    </>
  );
}

// --- Display, language ------------------------------------------------------------------------

function Display() {
  const [theme, setTheme] = useState<Theme>(currentTheme());
  const choose = (t: Theme) => { setTheme(t); applyTheme(t); try { localStorage.setItem(THEME_KEY, t); } catch { /* kept for this window only */ } };
  const [size, setSize] = useState(currentTextSize());
  const [sends, setSends] = useState(enterSends());
  const [fields, setFields] = useState(opensInAllFields);
  const pickForm = (all: boolean) => { setFields(all); chooseForm(all); };
  const chooseEnter = (s: boolean) => { setSends(s); rememberEnterSends(s); };
  return (
    <div className="card divider-list" style={{ padding: 0 }}>
      <div className="set-row"><b>Theme</b>
        <div className="seg" role="group" aria-label="Theme">
          {(["system", "light", "dark"] as Theme[]).map((t) => (
            <button key={t} type="button" aria-pressed={theme === t} onClick={() => choose(t)}>{t[0].toUpperCase() + t.slice(1)}</button>
          ))}
        </div>
      </div>
      <div className="set-row"><b>Text size</b>
        <div className="seg" role="group" aria-label="Text size">
          {TEXT_SIZES.map(([value, name]) => (
            <button key={value} type="button" aria-pressed={size === value} onClick={() => { setSize(value); chooseTextSize(value); }}>{name}</button>
          ))}
        </div>
      </div>
      <div className="set-row"><div><b>A question opens in</b><br /><span className="muted small">When you edit it by hand. From the text and answers, every field is one click away.</span></div>
        <div className="seg" role="group" aria-label="A question opens in">
          <button type="button" aria-pressed={fields} onClick={() => pickForm(true)}>Every STACK field</button>
          <button type="button" aria-pressed={!fields} onClick={() => pickForm(false)}>Text and answers</button>
        </div>
      </div>
      <div className="set-row"><div><b>Enter in the chat</b><br /><span className="muted small">Ctrl+Enter always sends.</span></div>
        <div className="seg" role="group" aria-label="Enter in the chat">
          <button type="button" aria-pressed={sends} onClick={() => chooseEnter(true)}>Sends</button>
          <button type="button" aria-pressed={!sends} onClick={() => chooseEnter(false)}>New line</button>
        </div>
      </div>
    </div>
  );
}

const LANGUAGES: [string, string][] = [["en", "English"], ["it", "Italiano"], ["es", "Español"], ["fr", "Français"], ["de", "Deutsch"], ["pt", "Português"]];

function Language() {
  const id = useId("preview-lang");
  const [lang, setLang] = useState(() => { try { return localStorage.getItem(PREVIEW_LANGUAGE_KEY) ?? "en"; } catch { return "en"; } });
  const choose = (l: string) => { setLang(l); try { localStorage.setItem(PREVIEW_LANGUAGE_KEY, l); } catch { /* this window only */ } };
  return (
    <div className="card divider-list" style={{ padding: 0 }}>
      <div className="set-row"><div><b>This app in</b><br /><span className="muted small">More languages later.</span></div><span>English</span></div>
      <div className="set-row"><div><label htmlFor={id}><b>Preview multilingual questions in</b></label><br /><span className="muted small">When a question has it; otherwise English, or its first language.</span></div>
        <select className="select input--sm" id={id} value={lang} onChange={(e) => choose(e.target.value)}>
          {LANGUAGES.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
        </select>
      </div>
    </div>
  );
}

// --- This computer ------------------------------------------------------------------------------

function Computer({ view }: { view: SettingsView }) {
  const toast = useToast();
  const [report, setReport] = useState<string | null>(null);
  const copyReport = () => settingsApi.report().then((r) => {
    setReport(r.text);
    navigator.clipboard?.writeText(r.text).then(() => toast("Copied: versions, the STACK server, the end of the log. No keys.", true), () => undefined);
  });
  return (
    <>
      <dl className="kv card">
        <dt>Version</dt><dd>{view.computer.version}</dd>
        <dt>Settings and logs</dt><dd><Mono>{view.computer.data_dir}</Mono></dd>
      </dl>
      <div className="btn-group">
        <OpenFolder path={view.computer.data_dir} label="Open the folder" />
        <Button icon="copy" onClick={() => void copyReport()}>Copy details for a bug report</Button>
      </div>
      {report ? <pre className="report card" aria-label="Details for a bug report">{report}</pre> : null}
      {/* Whether a newer version is out, with Update, which downloads and installs it (since
          0.3.1); the old "installed by hand for now" line under it contradicted that button. */}
      <VersionLine />
    </>
  );
}
