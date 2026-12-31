/*
 * The desktop app's first run: one screen that does something (2026-12-29). Before, four steps came
 * first (GitHub, banks, AI, Ready) and every way past the second needed a GitHub account.
 *
 *   /setup/start   where do you want to start? Each choice ends in the app, with a question on the
 *                  screen: the example bank, your own questions from Moodle, a question of your own,
 *                  or a bank you already have. The first three make a bank on this computer
 *                  (agents/computer_banks.py): no account, no key.
 *   /setup/banks   the fourth: a folder here, or a bank on GitHub (which signs in there, if need be).
 *   /setup/ai      an AI key, for whoever has one at hand; it goes back to the start.
 *
 * Home sends a person here until one of them has been taken (setup_done), and whenever they have no bank.
 * The choices are verbs of next/actions.json, listed in next/setup.json.
 */
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { settingsApi, type ApiError, type SettingsView } from "../api";
import { AlphaTag, BrandMark, Button, EmptyState, ErrorCard, Icon } from "../components/ui";
import { nextState, verbOf } from "../components/nextActions";
import { BankAdder, BanksProblem, ChoiceCards, KeyForm, reloadSettings, useDesktopSettings } from "../settings/parts";
import { WhereStackRuns } from "../settings/stackHere";
import { useScreen } from "../chat/useChat";
import { markOverviewSeen } from "../shell/Overview";
import { hrefFor } from "../shell/pages";
import { APP_NAME } from "../shell/appName";
import { BringInDialog } from "../work/BringIn";

const STEPS = ["start", "banks", "ai"] as const;
type Step = (typeof STEPS)[number];

/* The name of the bank made for a person's own questions; one already made is used again. */
const MINE = "My questions";

export function SetupPage() {
  const params = useParams();
  const step = (STEPS.find((s) => s === params.step) ?? "start") as Step;
  const { view, available, error } = useDesktopSettings();
  const navigate = useNavigate();
  useEffect(() => { document.title = `Welcome · ${APP_NAME}`; }, []);
  useScreen({ page: "other" });
  // The start asks what the person wants to do, so the first bank page doesn't ask it again (shell/Overview.tsx).
  useEffect(() => { if (available) markOverviewSeen(); }, [available]);
  const go = (to: Step) => navigate(hrefFor("setup", { step: to }));
  // Setup is marked done first, so Home no longer sends the person back here.
  const enter = (to: string) => settingsApi.setupDone().then(() => { reloadSettings(); navigate(to, { replace: true }); }, () => navigate(to, { replace: true }));

  let body;
  if (error) body = <ErrorCard title="We couldn't read your settings." safe="Nothing was changed." actions={<Button onClick={reloadSettings}>Try again</Button>} details={error.detail} />;
  // Outside the desktop app there is nothing to set up (docs/ui_restructure.md 8.10): it said
  // "Opening…" for ever (found by the browser test's "every page has a way forward", 2026-10-30).
  else if (available === false) body = <EmptyState title="Setup is part of the desktop app."
    text="This server runs from a developer's .env: its banks and keys come from that file, so there is nothing to set up here."
    actions={<Button kind="primary" to="/">Go to your questions</Button>} />;
  else if (!view) body = <p className="row-s muted" role="status"><span className="spinner" aria-hidden="true" />Opening…</p>;
  else if (step === "banks") {
    body = (
      <>
        <h1 className="t-display">Open a bank you have</h1>
        <BanksProblem view={view} />
        <BankAdder view={view} ways={["clone", "folder"]} onAdded={(name) => void enter(hrefFor("overview", { bank: name }))} />
        <div><Button onClick={() => go("start")}>Back</Button></div>
      </>
    );
  } else if (step === "ai") body = <AiStep view={view} onDone={() => go("start")} />;
  else body = <Start view={view} go={go} enter={enter} />;
  return (
    <div className={step === "start" && view ? "page page--setup page--start" : "page page--setup"}>
      <div className="stack-l">
        <div className="row-s setup-brand"><span className="brand"><BrandMark /><span className="brand__name">{APP_NAME}</span></span><AlphaTag /></div>
        {body}
      </div>
    </div>
  );
}

function Start({ view, go, enter }: { view: SettingsView; go: (to: Step) => void; enter: (to: string) => Promise<void> }) {
  const [busy, setBusy] = useState("");              // the verb being done
  const [problem, setProblem] = useState("");
  const [bringing, setBringing] = useState<{ bank: string; file: File } | null>(null);
  const file = useRef<HTMLInputElement>(null);
  const start = (verb: string, work: () => Promise<void>) => {
    if (busy) return;
    setBusy(verb);
    setProblem("");
    work().catch((e) => setProblem((e as ApiError).detail ?? String(e))).finally(() => setBusy(""));
  };
  const mine = async () => {
    const made = view.banks.find((b) => b.here && b.name === MINE)?.name ?? (await settingsApi.bankHere(MINE)).name;
    reloadSettings();
    return made;
  };
  const acts: Record<string, () => void> = {
    try_the_example: () => start("try_the_example", async () => {
      const bank = await settingsApi.exampleBank();
      await enter(hrefFor("question", { bank: bank.name, path: bank.first }));
    }),
    bring_in_questions: () => file.current?.click(),
    write_a_first_question: () => start("write_a_first_question", async () => { await enter(hrefFor("new_question", { bank: await mine() })); }),
    open_a_bank: () => go("banks"),
  };
  const state = nextState("setup", "start");
  const keys = view.ai.providers.filter((p) => p.saved).map((p) => p.short);
  return (
    <div className="start">
      <div className="stack-l start__main">
        <div className="stack-s">
          <h1 className="start__title">Maths questions that mark the answer, and say why.</h1>
          <p className="muted">{state?.say}</p>
        </div>
        <BanksProblem view={view} />
        {problem ? <ErrorCard title="That didn't work." safe={problem} /> : null}
        <div className="start__ways">
          {[state?.primary ?? "", ...(state?.actions ?? [])].map((id) => {
            const verb = verbOf(id);
            const first = id === state?.primary;
            return verb ? (
              <button key={id} type="button" className={first ? "way way--first" : "way"} disabled={!!busy && busy !== id} aria-busy={busy === id || undefined} onClick={acts[id]}>
                <span className="way__icon" aria-hidden="true">{busy === id ? <span className="spinner" /> : <Icon name={verb.icon ?? "chev-right"} />}</span>
                <span className="way__words"><b>{verb.label}</b><span className="small">{busy === id ? "Making the bank on this computer…" : WAY_SAYS[id]}</span></span>
              </button>
            ) : null;
          })}
        </div>
        <input ref={file} type="file" accept=".xml" className="sr-only" tabIndex={-1} aria-label="The Moodle XML file"
          onChange={(e) => {
            const chosen = e.target.files?.[0];
            e.target.value = "";
            if (chosen) start("bring_in_questions", async () => { setBringing({ bank: await mine(), file: chosen }); });
          }} />
        <WhereStackRuns view={view} />
        <p className="small muted start__foot">
          {keys.length ? <><span className="ok"><Icon name="check" /></span> Your {keys.join(" and ")} key is saved: the AI assistants are ready. </>
            : <>Have a key for an AI provider? <button type="button" className="linklike" onClick={() => go("ai")}>Add it now</button>. It can wait: nothing here needs one.</>}
          {" "}<Link to={hrefFor("settings", { section: "keys" })}>Settings</Link>
        </p>
      </div>
      <ShowsHow />
      {bringing ? (
        <BringInDialog bank={bringing.bank} categories={[""]} file={bringing.file} onClose={() => setBringing(null)}
          onAdded={(_, analysis) => void enter(analysis ?? hrefFor("overview", { bank: bringing.bank }))} />
      ) : null}
    </div>
  );
}

/* What each choice does, under its name. */
const WAY_SAYS: Record<string, string> = {
  try_the_example: "Thirteen questions to answer and take apart. Nothing to set up.",
  bring_in_questions: "Choose a Moodle XML file. STACK tries every question in it.",
  write_a_first_question: "In a new bank, on this computer.",
  open_a_bank: "In a folder here, or on GitHub.",
};

/*
 * What a STACK question does, in one look: a wrong answer gets the reason, a right one its mark. A picture of
 * the example's first question, with STACK's own words for this mistake; it plays once (still for whoever asks
 * for less motion: styles/start.css).
 */
function ShowsHow() {
  return (
    <figure className="shows" aria-label="A student's wrong answer to an integral gets the reason it is wrong; the second try is right.">
      <div aria-hidden="true">
        <p className="shows__ask">Find <span className="shows__int">∫</span> (<i>x</i> − 3)<sup>4</sup> d<i>x</i></p>
        <div className="shows__try shows__try--1">
          <span className="shows__box"><span className="shows__typed">(x-3)^5</span></span>
          <div className="shows__said shows__said--wrong">
            <b>Not yet.</b> The derivative of your answer should be <span className="shows__maths">(<i>x</i> − 3)<sup>4</sup></span>. In fact it is <span className="shows__maths"><b>5</b>(<i>x</i> − 3)<sup>4</sup></span>, so you must have done something wrong.
          </div>
        </div>
        <div className="shows__try shows__try--2">
          <span className="shows__box"><span className="shows__typed">(x-3)^5/5+c</span></span>
          <div className="shows__said shows__said--right"><Icon name="check" /> <b>Correct answer, well done.</b></div>
        </div>
      </div>
    </figure>
  );
}

function AiStep({ view, onDone }: { view: SettingsView; onDone: () => void }) {
  // The providers offered here: those the first run offers, and one whose key is already saved.
  const offered = view.ai.providers.filter((p) => p.first_run || p.saved);
  const [choice, setChoice] = useState(offered.find((p) => p.saved)?.id ?? offered[0]?.id ?? "");
  const setup = offered.find((p) => p.id === choice) ?? null;
  return (
    <>
      <div className="stack-s prose">
        <h1 className="t-display">Add an AI key</h1>
        <p className="muted">The assistants that plan and write questions with you run on your own key with one AI provider, who bills you for what they use. Everything else works without one.</p>
      </div>
      <ChoiceCards label="AI provider" value={choice} onChange={setChoice}
        items={offered.map((p) => ({ id: p.id, title: p.name, text: `One ${p.short} key runs every assistant.` }))} />
      {setup ? (
        <div className="card card--pad-l stack">
          {setup.saved ? <p className="row-s" role="status"><span className="ok"><Icon name="check" /></span><b>Works. Your computer keeps it safely.</b></p> : <KeyForm provider={setup} onSaved={() => undefined} />}
          <dl className="kv small">
            <dt>Planner, AI author, Guide</dt><dd>{setup.main}</dd>
            <dt>Reference picker</dt><dd>{setup.small} <span className="muted">(a small, fast model is enough)</span></dd>
          </dl>
          <p className="muted small">Change the models any time on the Assistants page, and add another provider's key in Settings › AI keys.</p>
        </div>
      ) : null}
      <div>{setup?.saved ? <Button kind="primary" onClick={onDone}>Continue</Button> : <Button onClick={onDone}>Back</Button>}</div>
    </>
  );
}
