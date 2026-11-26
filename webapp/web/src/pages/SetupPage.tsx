/*
 * The desktop app's first run (desktop step 3; mockup flow 14, desktop.js):
 *   /setup/github → /setup/banks → /setup/ai → /setup/ready
 * GitHub through gh's sign-in (usually already done on a git user's computer), at
 * least one bank, an AI provider or none (one key is enough, Michele 2026-10-08),
 * then Ready. Home sends a person here until Ready has been reached once.
 *
 * Ready (docs/ui_restructure.md 2.2): what was set up, the map of the app in the same words
 * as ? in the top bar (shell/Overview.tsx, which then doesn't open again by itself), and a
 * Next bar (next/setup.json) whose first button follows the AI choice: Write it with the AI
 * after a key was saved, else Write it myself. Before, "Make my first question" opened New
 * question, which picked the AI road even after "Without AI for now".
 */
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router";
import { settingsApi, type SettingsView } from "../api";
import { NextSteps } from "../components/NextSteps";
import { AlphaTag, BrandMark, Button, EmptyState, ErrorCard, Icon } from "../components/ui";
import { BankAdder, BanksProblem, ChoiceCards, GitHubSignIn, KeyForm, Mono, PROVIDER_SETUP, reloadSettings, useDesktopSettings } from "../settings/parts";
import { useScreen } from "../chat/useChat";
import { markOverviewSeen, OverviewMap } from "../shell/Overview";
import { hrefFor, lastBank, MAP_WORDS } from "../shell/pages";
import { APP_NAME } from "../shell/appName";

/* The AI step's choice: no AI, or one provider. */
type AiChoice = "none" | "anthropic" | "xai";

/*
 * Which road the first question takes: with the AI only when a key is saved and the person
 * didn't choose "Without AI for now" (`chosen` is null when Ready was opened directly, say
 * after a reload: then a saved key decides).
 */
function firstQuestionWay(keySaved: boolean, chosen: AiChoice | null): "ai" | "write" {
  return keySaved && chosen !== "none" ? "ai" : "write";
}

const STEPS = [["github", "GitHub"], ["banks", "Your banks"], ["ai", "AI (optional)"], ["ready", "Ready"]] as const;
type Step = (typeof STEPS)[number][0];

function Stepper({ step }: { step: Step }) {
  const at = STEPS.findIndex(([id]) => id === step);
  return (
    <ol className="road" aria-label="Setup steps">
      {STEPS.map(([id, name], i) => (
        <li key={id} className={`road__step ${i < at ? "is-done" : i === at ? "is-current" : ""}`} aria-current={i === at ? "step" : undefined}>
          <span className="road__dot" aria-hidden="true" />{name}
          <span className="sr-only">{i < at ? " (done)" : i === at ? " (current step)" : ""}</span>
          {i < STEPS.length - 1 ? <span className={`road__line ${i < at ? "is-done" : ""}`} aria-hidden="true" /> : null}
        </li>
      ))}
    </ol>
  );
}

export function SetupPage() {
  const params = useParams();
  const step = (STEPS.some(([id]) => id === params.step) ? params.step : "github") as Step;
  const { view, available, error } = useDesktopSettings();
  const navigate = useNavigate();
  // What the person chose on the AI step, kept while they move between the steps.
  const [aiChosen, setAiChosen] = useState<AiChoice | null>(null);
  useEffect(() => { document.title = `Set up · ${APP_NAME}`; }, []);
  useScreen({ page: "other" });
  // Ready shows the map, so it won't open by itself over the first bank page as well.
  useEffect(() => { if (step === "ready") markOverviewSeen(); }, [step]);
  const go = (to: Step) => navigate(hrefFor("setup", { step: to }));

  let body;
  if (error) body = <ErrorCard title="We couldn't read your settings." safe="Nothing was changed." actions={<Button onClick={reloadSettings}>Try again</Button>} details={error.detail} />;
  // Outside the desktop app there is nothing to set up (docs/ui_restructure.md 8.10): it said
  // "Opening…" for ever (found by the browser test's "every page has a way forward", 2026-10-30).
  else if (available === false) body = <EmptyState title="Setup is part of the desktop app."
    text="This server runs from a developer's .env: its banks and keys come from that file, so there is nothing to set up here."
    actions={<Button kind="primary" to="/">Go to your questions</Button>} />;
  else if (!view) body = <p className="row-s muted" role="status"><span className="spinner" aria-hidden="true" />Opening…</p>;
  else if (step === "github") {
    body = (
      <>
        <div className="stack-s prose">
          <h1 className="t-display">Write, check and share STACK questions.</h1>
          <p className="muted">Your questions live in your own banks on GitHub, with every version. This app works on copies of them on this computer and uses your GitHub account to save and share.</p>
        </div>
        {view.github.login ? (
          <>
            <div className="card card--accent stack-s">
              <p className="row-s"><span className="ok"><Icon name="check" /></span><b>This computer is signed in to GitHub as @{view.github.login}.</b></p>
              <p className="small">The app uses the same sign-in as git and the gh tool on this computer.</p>
            </div>
            <div className="spread"><span />
              <Button kind="primary" onClick={() => go("banks")}>Continue as @{view.github.login}</Button></div>
          </>
        ) : (
          <>
            {view.github.problem ? <ErrorCard title="We can't reach GitHub." safe="Check this computer's internet connection, then try again. If it's working, the details say what went wrong." details={view.github.problem} /> : null}
            <GitHubSignIn onDone={() => go("banks")} />
            {/* (review) offline, behind a proxy or with gh broken there was no way on: a bank on this computer still works */}
            <div className="spread"><span className="muted small">Saving to GitHub and sharing wait until you sign in, in Settings › GitHub.</span>
              <Button kind="quiet" onClick={() => go("banks")}>Continue without signing in</Button></div>
          </>
        )}
      </>
    );
  } else if (step === "banks") {
    body = (
      <>
        <div className="stack-s prose">
          <h1 className="t-display">Which banks do you use?</h1>
          <p className="muted">A bank is a GitHub repository of STACK questions, with every version. Add one now; add more any time in Settings.</p>
        </div>
        <BanksProblem view={view} />
        {view.banks.length ? (
          <div className="card stack-s" role="status">
            {view.banks.map((b) => <p key={b.name} className="row-s"><span className="ok"><Icon name="check" /></span><b>{b.name}</b> <Mono>{b.path}</Mono></p>)}
          </div>
        ) : null}
        <BankAdder view={view} onAdded={() => undefined} />
        <div className="spread">
          <Button onClick={() => go("github")}>Back</Button>
          <Button kind="primary" disabled={!view.banks.length} reason={!view.banks.length ? "Add a bank first" : undefined} onClick={() => go("ai")}>Continue</Button>
        </div>
      </>
    );
  } else if (step === "ai") {
    body = <AiStep view={view} onBack={() => go("banks")} onNext={(choice) => { setAiChosen(choice); go("ready"); }} />;
  } else {
    const saved = view.ai.providers.filter((p) => p.saved).map((p) => p.name);
    // Setup is marked done first, so Home no longer sends the person back here.
    const finish = (to: string) => settingsApi.setupDone().then(() => { reloadSettings(); navigate(to); }, () => navigate(to));
    const bank = lastBank(view.banks);
    const way = firstQuestionWay(saved.length > 0, aiChosen);
    const write = (w: "ai" | "write") => (bank ? () => void finish(hrefFor("new_question", { bank }, { way: w })) : false);
    body = (
      <>
        <h1 className="t-display">You're set up.</h1>
        {/* The map first, then the way on: what was set up is a recap, after them. */}
        <section className="card stack" aria-labelledby="setup-map-h">
          <h2 className="t-h3" id="setup-map-h">{MAP_WORDS.title}</h2>
          <p>{MAP_WORDS.intro}</p>
          <OverviewMap />
          <p className="muted">{MAP_WORDS.after}</p>
        </section>
        {bank ? <NextSteps page="setup" state={way === "ai" ? "ready_ai" : "ready_by_hand"}
          on={{ write_with_ai: write("ai"), write_myself: write("write") }} /> : null}
        <div className="spread">
          <Button onClick={() => go("ai")}>Back</Button>
          <Button kind={bank ? "quiet" : "primary"} onClick={() => void finish("/")}>Look around first</Button>
        </div>
        <section className="stack-s" aria-labelledby="setup-done-h">
          <h2 className="t-h3" id="setup-done-h">What you set up</h2>
          <dl className="kv card">
            <dt>GitHub</dt><dd>{view.github.login ? `@${view.github.login}` : "not signed in"}</dd>
            <dt>Banks</dt><dd>{view.banks.map((b) => b.name).join(", ") || "none yet"}</dd>
            <dt>AI</dt><dd>{saved.length ? `${saved.join(" and ")} key` : "none yet (optional)"}</dd>
            {/* The shared questions and plans the assistants start from (agents/open_bank.py): without it they
                plan and write from scratch, so a missing one is said here rather than nowhere. */}
            {view.open_bank ? <><dt>Open bank</dt><dd>{view.open_bank.problem
              ? <>not found <span className="muted small">— {view.open_bank.problem}</span></>
              : <>found, at <Mono>{view.open_bank.dir}</Mono></>}</dd></> : null}
            <dt>Checked with</dt><dd>{view.stack.is_idems ? "IDEMS's STACK server" : view.stack.is_edinburgh ? "Edinburgh's STACK server" : view.stack.url} <span className="muted small">(change it in Settings › STACK)</span></dd>
            <dt>Your settings and logs</dt><dd><Mono>{view.computer.data_dir}</Mono></dd>
          </dl>
        </section>
      </>
    );
  }
  return (
    <div className="page page--setup">
      <div className="stack-l">
        <div className="row-s setup-brand"><span className="brand"><BrandMark /><span className="brand__name">{APP_NAME}</span></span><AlphaTag /></div>
        {available === false ? null : <Stepper step={step} />}
        {body}
      </div>
    </div>
  );
}

// The parent's view, already loaded: a view of its own would be empty on the first render, so a saved key looked unchosen (review).
function AiStep({ view, onBack, onNext }: { view: SettingsView; onBack: () => void; onNext: (choice: AiChoice) => void }) {
  const already = view.ai.providers.find((p) => p.saved)?.id;
  const [choice, setChoice] = useState<AiChoice>(already ?? "none");
  const saved = choice !== "none" && view.ai.providers.some((p) => p.id === choice && p.saved);
  const setup = choice === "none" ? null : PROVIDER_SETUP[choice];
  return (
    <>
      <div className="stack-s prose">
        <h1 className="t-display">Do you want the AI assistants?</h1>
        <p className="muted">The Planner and the AI author run on your own key with one AI provider. They're optional: everything else works without them.</p>
      </div>
      <ChoiceCards label="AI provider" value={choice} onChange={setChoice} items={[
        { id: "none", title: "Without AI for now", text: "Write and edit by hand, check with STACK, add to your bank. Add a key any time in Settings." },
        { id: "anthropic", title: "Anthropic (Claude)", text: "One Anthropic key runs every assistant." },
        { id: "xai", title: "xAI (Grok)", text: "One xAI key runs every assistant." },
      ]} />
      {setup && choice !== "none" ? (
        <div className="card card--pad-l stack">
          {saved ? <p className="row-s" role="status"><span className="ok"><Icon name="check" /></span><b>Works. Windows keeps it on this computer.</b></p> : <KeyForm provider={choice} onSaved={() => undefined} />}
          <dl className="kv small">
            <dt>Planner, AI author, Guide</dt><dd>{setup.main}</dd>
            <dt>Reference picker</dt><dd>{setup.small} <span className="muted">(a small, fast model is enough)</span></dd>
          </dl>
          <p className="muted small">Change the models any time on the Assistants page, and add another provider's key in Settings › AI keys.</p>
        </div>
      ) : null}
      <div className="spread">
        <Button onClick={onBack}>Back</Button>
        {choice === "none" ? <Button kind="primary" onClick={() => onNext("none")}>Continue without AI</Button>
          : <Button kind="primary" disabled={!saved} reason={!saved ? "Check and save the key first" : undefined} onClick={() => onNext(choice)}>Continue</Button>}
      </div>
    </>
  );
}
