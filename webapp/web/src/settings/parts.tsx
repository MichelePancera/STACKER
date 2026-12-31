/*
 * Pieces the first run (SetupPage) and Settings (SettingsPage) share: the settings
 * themselves, read once and re-read after a change; a labelled field; choice cards;
 * adding a bank in its three ways (a folder already here, a copy from GitHub, a new
 * one); one AI key; signing in to GitHub. Mockup flow 14 (desktop.js) is the design.
 * Only the desktop app's server has /api/settings: elsewhere useDesktopSettings()
 * answers `available: false` and nothing here is shown.
 */
import { useCallback, useEffect, useId as useReactId, useState, type ReactNode } from "react";
import {
  ApiError, desktopBridge, finishedJob, settingsApi,
  type FolderCheck, type GitHubLoginState, type KeyState, type OpenBankView, type ProviderState, type SettingsView,
} from "../api";
import { forgetBanks } from "../bankData";
import { Button, ErrorCard, Icon } from "../components/ui";
import { DataLink } from "../shell/Overview";

// --- The settings, shared by every page that shows them ---------------------------------

let cached: Promise<SettingsView | null> | null = null;
const listeners = new Set<() => void>();

function load(): Promise<SettingsView | null> {
  if (!cached) {
    // Only the desktop app's server has settings; /api/me says which server this is.
    cached = settingsApi.isDesktop().then((desktop) => (desktop ? settingsApi.read() : null)).then((view) => {
      if (view?.github.asking) window.setTimeout(readAgain, 1500);   // GitHub hasn't said yet who is signed in
      return view;
    }).catch((e) => {
      cached = null;
      throw e;
    });
  }
  return cached;
}

function readAgain(): void {
  cached = null;
  listeners.forEach((l) => l());
}

/* Read the settings again (after a change) and tell every page showing them; the banks list too, which a change may have added to. */
export function reloadSettings(): void {
  readAgain();
  forgetBanks();
}

export function useDesktopSettings() {
  const [state, setState] = useState<{ view: SettingsView | null; available: boolean | null; error: ApiError | null }>(
    { view: null, available: null, error: null });
  const [round, setRound] = useState(0);
  useEffect(() => {
    const again = () => setRound((r) => r + 1);
    listeners.add(again);
    return () => { listeners.delete(again); };
  }, []);
  useEffect(() => {
    let live = true;
    load().then(
      (view) => { if (live) setState({ view, available: view !== null, error: null }); },
      (e) => { if (live) setState({ view: null, available: null, error: e instanceof ApiError ? e : new ApiError(0, String(e)) }); },
    );
    return () => { live = false; };
  }, [round]);
  return { ...state, reload: reloadSettings };
}

/* Whether a bank is on this computer only, with no GitHub to name or link to (agents/computer_banks.py). */
export function useOnThisComputer(bank: string): boolean {
  return !!useDesktopSettings().view?.banks.some((b) => b.name === bank && b.here);
}

// --- Small form pieces -------------------------------------------------------------------

/* A stable id for a label and its control. */
export function useId(prefix: string): string {
  return `${prefix}-${useReactId()}`;
}

export function Field({ label, hint, error, optional, children, id }:
  { label: string; hint?: ReactNode; error?: string; optional?: boolean; children: ReactNode; id: string }) {
  return (
    <div className="field">
      <label className="label" htmlFor={id}>{label}{optional ? <span className="muted small"> (optional)</span> : null}</label>
      {children}
      {hint ? <p className="hint" id={`${id}-hint`}>{hint}</p> : null}
      {error ? <p className="field-error" role="alert"><Icon name="alert" /><span>{error}</span></p> : null}
    </div>
  );
}

export function ChoiceCards<T extends string>({ label, items, value, onChange }:
  { label: string; items: { id: T; title: string; text: string }[]; value: T; onChange: (id: T) => void }) {
  return (
    <div className="choice-cards" role="radiogroup" aria-label={label}>
      {items.map((it) => (
        <button key={it.id} type="button" className="choice" role="radio" aria-checked={it.id === value}
          tabIndex={it.id === value ? 0 : -1} onClick={() => onChange(it.id)}
          onKeyDown={(e) => {
            const at = items.findIndex((x) => x.id === value);
            if (e.key === "ArrowRight" || e.key === "ArrowDown") { e.preventDefault(); onChange(items[(at + 1) % items.length].id); }
            if (e.key === "ArrowLeft" || e.key === "ArrowUp") { e.preventDefault(); onChange(items[(at + items.length - 1) % items.length].id); }
          }}>
          <span className="choice__title"><span className="radio-dot" aria-hidden="true" />{it.title}</span>
          <span className="muted small">{it.text}</span>
        </button>
      ))}
    </div>
  );
}

export const Mono = ({ children }: { children: ReactNode }) => <span className="mono-path">{children}</span>;

/* A folder: opened in Explorer by the desktop shell; in a plain browser, its path to copy. */
export function OpenFolder({ path, label = "Open folder" }: { path: string; label?: string }) {
  const bridge = desktopBridge();
  if (!bridge.openFolder) return null;
  return <Button size="sm" icon="external" onClick={() => void bridge.openFolder?.(path)}>{label}</Button>;
}

/* A link outside the app: the shell opens it in the browser; a plain browser opens a new tab. */
export function ExternalLink({ href, children }: { href: string; children: ReactNode }) {
  const bridge = desktopBridge();
  return (
    <a href={href} target="_blank" rel="noopener" onClick={(e) => {
      if (bridge.openExternal) { e.preventDefault(); void bridge.openExternal(href); }
    }}>{children}<Icon name="external" /><span className="sr-only"> (opens in your browser)</span></a>
  );
}

/* A folder in a folder, with the computer's own separator: "\\" on Windows, "/" on a Mac or Linux. */
const joinPath = (folder: string, name: string) => `${folder.replace(/[\\/]+$/, "")}${folder.includes("\\") ? "\\" : "/"}${name}`;

// --- Signing in to GitHub ----------------------------------------------------------------

export function GitHubSignIn({ onDone }: { onDone: () => void }) {
  const [login, setLogin] = useState<GitHubLoginState | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [starting, setStarting] = useState(false);
  useEffect(() => {
    if (login?.state !== "waiting") return;
    const timer = window.setInterval(() => {
      settingsApi.loginState().then((s) => {
        setLogin(s);
        if (s.state === "done") { reloadSettings(); onDone(); }
      }, () => undefined);
    }, 2000);
    return () => window.clearInterval(timer);
  }, [login?.state, onDone]);
  const start = () => {
    setStarting(true);
    setError(null);
    settingsApi.startLogin().then(setLogin, (e) => setError(e as ApiError)).finally(() => setStarting(false));
  };
  if (!login || login.state === "failed" || !login.code) {
    return (
      <div className="stack-s">
        {login?.state === "failed" ? (
          <ErrorCard title="GitHub didn't finish signing you in." safe="The code may have expired before GitHub saw it. Nothing was changed. Get a new code."
            details={login.message} />
        ) : null}
        {error ? <ErrorCard title="We couldn't start signing in." safe="Check this computer's internet connection, then try again. If it's working, the details say what went wrong." details={error.detail} /> : null}
        <div><Button kind="primary" icon="user" loading={starting} loadingLabel="Asking GitHub…" onClick={start}>
          {login?.state === "failed" ? "Get a new code" : "Sign in with GitHub"}</Button></div>
        <p className="small"><ExternalLink href="https://github.com/signup">No GitHub account? Create one, free</ExternalLink></p>
      </div>
    );
  }
  return (
    <div className="card stack">
      <p>1. Copy this code:</p>
      <div className="row-s">
        <span className="device-code">{login.code}</span>
        <Button size="sm" icon="copy" onClick={() => void navigator.clipboard?.writeText(login.code ?? "").catch(() => undefined)}>Copy</Button>
      </div>
      <p>2. Type it on GitHub's page, and allow access.</p>
      <div><ExternalLinkButton href={login.url}>Open GitHub</ExternalLinkButton></div>
      <p className="row-s small muted" role="status"><span className="spinner" aria-hidden="true" />Waiting for GitHub. This window carries on by itself.</p>
    </div>
  );
}

function ExternalLinkButton({ href, children }: { href: string; children: ReactNode }) {
  const bridge = desktopBridge();
  return (
    <a className="btn btn--primary" href={href} target="_blank" rel="noopener" onClick={(e) => {
      if (bridge.openExternal) { e.preventDefault(); void bridge.openExternal(href); }
    }}><Icon name="external" /><span>{children}</span><span className="sr-only"> (opens in your browser)</span></a>
  );
}

// --- One AI key --------------------------------------------------------------------------

/* "an Anthropic key", "a GPT key": the article a provider's short name takes, by its sound: "xAI" is
   said "ex-A-I", so "an xAI key" (the page said "a xAI key" until 2026-12-04). */
export function aKey(short: string): string {
  return `${/^([AEIOU]|xAI)/i.test(short) ? "an" : "a"} ${short} key`;
}

export function KeyForm({ provider: p, onSaved }: { provider: ProviderState; onSaved: () => void }) {
  const provider = p.id;
  const id = useId("key");
  const [key, setKey] = useState("");
  const [state, setState] = useState<KeyState | "testing" | null>(null);
  const [detail, setDetail] = useState("");
  const name = p.short;
  const save = () => {
    setState("testing");
    settingsApi.saveKey(provider, key).then((r) => {
      setState(r.state);
      setDetail(r.detail);
      if (r.state === "works") { setKey(""); reloadSettings(); onSaved(); }
    }, (e) => { setState("unreachable"); setDetail((e as ApiError).detail); });
  };
  return (
    <div className="stack-s">
      <Field id={id} label={`${name} key`} hint="We check it with your provider (a free request), then your computer keeps it safely. It's never shown again.">
        <input className="input" id={id} type="password" placeholder="paste your key here" autoComplete="off" spellCheck={false}
          value={key} onChange={(e) => setKey(e.target.value)} aria-invalid={state === "refused" || undefined} />
      </Field>
      <p className="small"><DataLink /></p>
      {state === "refused" ? <ErrorCard title={`${name} refused this key.`} safe={`It may be mistyped, expired or revoked. Copy it again from your ${name} account. Nothing was saved.`} details={detail} /> : null}
      {state === "unreachable" ? <ErrorCard title={`We couldn't reach ${name}.`} safe="Check this computer's internet connection, then try again. Nothing was saved." details={detail} /> : null}
      <div><Button kind="primary" loading={state === "testing"} loadingLabel="Checking…" disabled={!key.trim()}
        reason={!key.trim() ? "Paste a key first" : undefined} onClick={save}>Check and save</Button></div>
    </div>
  );
}

// --- Adding a bank -----------------------------------------------------------------------

type Way = "new" | "clone" | "folder";
const WAYS: { id: Way; title: string; text: string }[] = [
  { id: "new", title: "Start a new bank", text: "An empty one, on this computer or on GitHub." },
  { id: "clone", title: "Copy a bank from GitHub", text: "One your GitHub account can open. Its copy here keeps in step with it." },
  { id: "folder", title: "Use a folder on this computer", text: "A bank you copied here before, with this app or with git." },
];

export function BankAdder({ view, onAdded, ways = ["new", "clone", "folder"] }:
  { view: SettingsView; onAdded: (name: string) => void; ways?: Way[] }) {
  const [way, setWay] = useState<Way>(ways[0]);
  return (
    <div className="stack">
      <ChoiceCards<Way> label="Where your bank is" value={way} onChange={setWay} items={WAYS.filter((w) => ways.includes(w.id))} />
      {way === "folder" ? <FromFolder onAdded={onAdded} /> : way === "new" ? <NewBank view={view} onAdded={onAdded} />
        : <WithGitHub view={view}><FromGitHub view={view} onAdded={onAdded} /></WithGitHub>}
    </div>
  );
}

/*
 * What needs GitHub, once this computer is signed in: until then, the sign-in in its place. Not signed in and
 * GitHub out of reach are two things: the first said "We can't reach GitHub" until 2026-12-29.
 */
export function WithGitHub({ view, children }: { view: SettingsView; children: ReactNode }) {
  const [asking, setAsking] = useState(false);
  if (view.github.login) return <>{children}</>;
  if (view.github.asking) return <p className="row-s muted" role="status"><span className="spinner" aria-hidden="true" />Asking GitHub who you are…</p>;
  const again = () => { setAsking(true); settingsApi.github().then(reloadSettings, reloadSettings).finally(() => setAsking(false)); };
  if (view.github.problem) {
    return <ErrorCard title="We can't reach GitHub." safe="Check this computer's internet connection, then try again. If it's working, the details say what went wrong."
      actions={<Button loading={asking} loadingLabel="Asking GitHub…" onClick={again}>Try again</Button>} details={view.github.problem} />;
  }
  return (
    <div className="card stack">
      <p>This needs your GitHub account. Sign in once: the app remembers it.</p>
      <GitHubSignIn onDone={() => undefined} />
    </div>
  );
}

function FromFolder({ onAdded }: { onAdded: (name: string) => void }) {
  const pathId = useId("folder");
  const nameId = useId("bank-name");
  const [path, setPath] = useState("");
  const [check, setCheck] = useState<FolderCheck | null>(null);
  const [checking, setChecking] = useState(false);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const inspect = useCallback((p: string) => {
    if (!p.trim()) return;
    setChecking(true);
    setError(null);
    settingsApi.inspect(p).then((c) => { setCheck(c); setName(c.name ?? ""); }, (e) => setError((e as ApiError).detail)).finally(() => setChecking(false));
  }, []);
  const pick = async () => {
    const chosen = await desktopBridge().pickFolder?.();
    if (chosen) { setPath(chosen); inspect(chosen); }
  };
  const add = () => {
    if (!check) return;
    setAdding(true);
    setError(null);
    settingsApi.addBank(check.path, name).then((b) => { reloadSettings(); onAdded(b.name); setCheck(null); setPath(""); },
      (e) => setError((e as ApiError).detail)).finally(() => setAdding(false));
  };
  return (
    <div className="card stack">
      <p className="small">The app reads it where it is; it doesn't move or copy it.</p>
      <Field id={pathId} label="Folder">
        <div className="row-s">
          <input className="input input--mono grow" id={pathId} value={path} placeholder="C:\Users\you\question-banks\my-bank"
            onChange={(e) => { setPath(e.target.value); setCheck(null); }} onKeyDown={(e) => { if (e.key === "Enter") inspect(path); }} />
          {desktopBridge().pickFolder ? <Button icon="file" onClick={() => void pick()}>Choose…</Button> : null}
          <Button loading={checking} loadingLabel="Looking…" disabled={!path.trim()} onClick={() => inspect(path)}>Look inside</Button>
        </div>
      </Field>
      {check?.state === "notfound" ? <ErrorCard title="There's no such folder." safe="Check the path, or choose the folder." /> : null}
      {check?.state === "notbank" ? <ErrorCard title="This folder isn't a bank." safe="It isn't a git copy of a repository, so there's nothing to save versions to. Choose the folder of a bank's copy, or copy the bank from GitHub instead. Nothing was changed." /> : null}
      {check?.state === "nogithub" ? <ErrorCard title="This bank isn't on GitHub." safe="Its git copy has no GitHub address, so saving and sharing can't work. Add one with git (git remote add origin …), or choose another folder. Nothing was changed." /> : null}
      {check?.state === "found" ? (
        <div className="card card--accent stack-s" role="status">
          <p className="row-s"><span className="ok"><Icon name="check" /></span><b>Found {check.count} question{check.count === 1 ? "" : "s"}.</b></p>
          <dl className="kv">
            <dt>Folder</dt><dd><Mono>{check.path}</Mono></dd>
            <dt>On GitHub</dt><dd>{!check.repo ? "no, on this computer only" : <>{check.repo} · {check.can_save === false ? "read-only for you" : check.can_save ? "you can save" : "couldn't ask GitHub"}</>}</dd>
            <dt>Layout</dt><dd>{check.layout === "gitsync" ? "Moodle Gitsync layout (one file per question)" : "one folder per question"}</dd>
          </dl>
          {check.can_save === false ? <p className="small">You can read and try its questions; saving needs write access, which the bank's owner can give you on GitHub.</p> : null}
          <Field id={nameId} label="Name here"><input className="input" id={nameId} value={name} onChange={(e) => setName(e.target.value)} /></Field>
          <p className="small">Nothing in the folder is changed by adding it.</p>
          <div><Button kind="primary" loading={adding} loadingLabel="Adding…" disabled={!name.trim()} onClick={add}>Add this bank</Button></div>
        </div>
      ) : null}
      {error ? <ErrorCard title="We couldn't add it." safe={error} /> : null}
    </div>
  );
}

/** A list of banks that exists but can't be read: the server changes nothing until it is mended (review, 2026-10-08). */
/*
 * The open bank (agents/open_bank.py), for Setup's recap and Settings › Banks: found (and when it was last
 * updated), being copied or updated, or what keeps it from being read, with Try again or Update now. A copy
 * the app keeps is copied and updated by the server in the background: while it works, this asks every few
 * seconds how it goes (the open bank's view alone, no GitHub call), then reads the settings again once. A copy of the person's own (OPEN_BANK_DIR) has
 * no buttons: the app only reads it.
 */
export function OpenBankState({ bank }: { bank: OpenBankView }) {
  const [live, setLive] = useState(bank);
  const [asking, setAsking] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => { setLive(bank); }, [bank]);
  useEffect(() => {
    if (!live.busy) return;
    const timer = window.setInterval(() => {
      settingsApi.openBank().then((now) => {
        setLive(now);
        if (!now.busy) reloadSettings();
      }, () => undefined);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [live.busy]);
  const again = () => {
    setAsking(true);
    setProblem(null);
    settingsApi.updateOpenBank().then((view) => { setAsking(false); setLive(view); },
      (e) => { setAsking(false); setProblem(e instanceof ApiError ? e.detail : String(e)); });
  };
  if (live.busy) {
    return <span className="row-s" role="status"><span className="spinner" aria-hidden="true" />
      {live.busy === "copying" ? "Copying it to this computer…" : "Updating it…"}</span>;
  }
  const button = live.own ? null : (
    <Button size="sm" kind={live.problem ? "secondary" : "quiet"} loading={asking} onClick={again}>
      {live.problem ? "Try again" : "Update now"}</Button>);
  return (
    <span className="stack-s" style={{ display: "block" }}>
      {live.problem
        ? <span>not found <span className="muted small">— {live.problem}</span></span>
        : <span>found, at <Mono>{live.dir}</Mono>
            {live.updated ? <span className="muted small"> · updated {live.updated}</span> : null}
            {live.own ? <span className="muted small"> · your own copy, which the app doesn't update</span> : null}</span>}
      {!live.problem && live.update_problem ? <span className="small" style={{ display: "block" }}>{live.update_problem}</span> : null}
      {problem ? <span className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></span> : null}
      {button ? <span style={{ display: "block" }}>{button}</span> : null}
    </span>
  );
}

export function BanksProblem({ view }: { view: SettingsView }) {
  if (!view.banks_problem) return null;
  return <ErrorCard title="Your list of banks can't be read." safe="Nothing was changed, and no bank can be added or removed until it's mended. Fix the file, or move it away to start a new list, then reopen the app." details={view.banks_problem} />;
}

function FromGitHub({ view, onAdded }: { view: SettingsView; onAdded: (name: string) => void }) {
  const folderId = useId("clone-folder");
  const nameId = useId("clone-name");
  const findId = useId("find-repo");
  const [find, setFind] = useState("");
  const [repos, setRepos] = useState<{ repo: string; private: boolean; can_save: boolean }[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [repo, setRepo] = useState("");
  const [folder, setFolder] = useState("");
  const [name, setName] = useState("");
  const [running, setRunning] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const [refused, setRefused] = useState<string | null>(null);   // turned down before anything was copied
  const choose = (r: string) => { setRepo(r); setName(r.split("/")[1]); setRefused(null); setFolder(joinPath(view.computer.bank_folder, r.split("/")[1])); };
  useEffect(() => {
    settingsApi.repos().then((r) => {
      setRepos(r.repos);
      const first = r.repos[0]?.repo;
      if (first) { setRepo(first); setName(first.split("/")[1]); setFolder(joinPath(view.computer.bank_folder, first.split("/")[1])); }
    }, (e) => setProblem((e as ApiError).detail));
  }, [view.computer.bank_folder]);
  const copy = () => {
    setRunning(true);
    setFailed(null);
    setRefused(null);
    settingsApi.cloneBank(repo, folder, name.trim()).then((j) => finishedJob(j.job).then((job) => {
      if (job.state === "done" && job.bank) { reloadSettings(); onAdded(job.bank.name); }
      else setFailed(job.message ?? "The copy stopped.");
    }, (e) => setFailed((e as ApiError).detail)), (e) => setRefused((e as ApiError).detail)).finally(() => setRunning(false));
  };
  if (problem) return <ErrorCard title="We can't reach GitHub." safe="A bank already on this computer still works: choose its folder. Copying one from GitHub needs the connection." details={problem} />;
  if (!repos) return <p className="row-s muted" role="status"><span className="spinner" aria-hidden="true" />Asking GitHub for your repositories…</p>;
  if (!repos.length) return <p className="muted">Your GitHub account can't open any repository yet. Start a new bank, or ask a colleague to share theirs on GitHub.</p>;
  const shown = repos.filter((r) => r.repo.toLowerCase().includes(find.trim().toLowerCase()));
  return (
    <div className="card stack">
      {repos.length > 8 ? (
        <Field id={findId} label="Find a repository" hint={`${repos.length} repositories your account can open.`}>
          <input className="input" id={findId} type="search" value={find} placeholder="Part of its name" onChange={(e) => setFind(e.target.value)} />
        </Field>
      ) : null}
      <div className="stack-s" role="radiogroup" aria-label="Banks on GitHub" style={{ maxHeight: 280, overflow: "auto" }}>
        {shown.length ? null : <p className="muted small">No repository has “{find}” in its name.</p>}
        {shown.map((r) => (
          <label key={r.repo} className="check"><input type="radio" name="clone-repo" checked={r.repo === repo} onChange={() => choose(r.repo)} />
            <span><b>{r.repo}</b> <span className="muted small">{r.private ? "private" : "public"} · {r.can_save ? "you can save" : "read-only for you"}</span></span></label>
        ))}
      </div>
      <Field id={nameId} label="Its name in this app">
        <input className="input" id={nameId} value={name} onChange={(e) => { setName(e.target.value); setRefused(null); }} />
      </Field>
      <Field id={folderId} label="Copy it into" hint="A new folder. Your other folders aren't touched.">
        <input className="input input--mono" id={folderId} value={folder} onChange={(e) => { setFolder(e.target.value); setRefused(null); }} />
      </Field>
      {refused ? <ErrorCard title="We didn't start the copy." safe={`${refused} Nothing was copied.`} /> : null}
      {running ? <div role="status" className="stack-s"><p className="row-s"><span className="spinner" aria-hidden="true" />Copying {repo}…</p>
        <p className="muted small">Every version of every question comes too, so a large bank takes a minute.</p></div> : null}
      {failed ? <ErrorCard title="The copy stopped before it finished." safe="Nothing was added. Try again; if a half-made folder is left, choose another folder." details={failed} /> : null}
      <div><Button kind="primary" loading={running} loadingLabel="Copying…" disabled={!repo || !folder.trim() || !name.trim()} onClick={copy}>Copy it</Button></div>
    </div>
  );
}

/* Whose repository, its name and who sees it: a new bank on GitHub, and one of this computer put there. */
function useRepository(view: SettingsView, startName: string) {
  const [orgs, setOrgs] = useState<string[]>([]);
  const me = view.github.login ?? "";
  const [chosen, setOwner] = useState("");
  const [name, setName] = useState(startName);
  const [isPrivate, setPrivate] = useState(true);
  const [taken, setTaken] = useState(false);
  useEffect(() => { if (me) settingsApi.repos().then((r) => setOrgs(r.orgs), () => undefined); }, [me]);
  return { me, orgs, owner: chosen || me, setOwner, name, setName: (n: string) => { setName(n); setTaken(false); }, isPrivate, setPrivate, taken, setTaken };
}

function RepositoryFields({ it }: { it: ReturnType<typeof useRepository> }) {
  const ownerId = useId("owner");
  const nameId = useId("new-name");
  return (
    <>
      <div className="grid-form">
        <Field id={ownerId} label="Owner" hint="You, or an organization where you may create repositories.">
          <select className="select" id={ownerId} value={it.owner} onChange={(e) => it.setOwner(e.target.value)}>
            <option value={it.me}>{it.me} (you)</option>
            {it.orgs.map((o) => <option key={o} value={o}>{o}</option>)}
          </select>
        </Field>
        <Field id={nameId} label="Name on GitHub" error={it.taken ? `${it.owner} already has a repository called ${it.name}: type another name.` : undefined}>
          <input className="input" id={nameId} value={it.name} onChange={(e) => it.setName(e.target.value)} aria-invalid={it.taken || undefined} />
        </Field>
      </div>
      <fieldset className="stack-s" style={{ border: 0, padding: 0, margin: 0 }}><legend className="label">Who can see it</legend>
        <label className="check"><input type="radio" name="new-vis" checked={it.isPrivate} onChange={() => it.setPrivate(true)} />
          <span><b>Private</b> <span className="muted small">only you and the people you invite on GitHub</span></span></label>
        <label className="check"><input type="radio" name="new-vis" checked={!it.isPrivate} onChange={() => it.setPrivate(false)} />
          <span><b>Public</b> <span className="muted small">anyone can read it; only you and your invitees can change it</span></span></label>
      </fieldset>
    </>
  );
}

function NewBank({ view, onAdded }: { view: SettingsView; onAdded: (name: string) => void }) {
  const [here, setHere] = useState(true);
  return (
    <div className="card stack">
      <fieldset className="stack-s" style={{ border: 0, padding: 0, margin: 0 }}><legend className="label">Where it is kept</legend>
        <label className="check"><input type="radio" name="new-where" checked={here} onChange={() => setHere(true)} />
          <span><b>On this computer</b> <span className="muted small">no account needed; you can put it on GitHub later</span></span></label>
        <label className="check"><input type="radio" name="new-where" checked={!here} onChange={() => setHere(false)} />
          <span><b>On GitHub</b> <span className="muted small">to share it with colleagues, and to have it on another computer</span></span></label>
      </fieldset>
      {here ? <NewBankHere onAdded={onAdded} /> : <WithGitHub view={view}><NewBankOnGitHub view={view} onAdded={onAdded} /></WithGitHub>}
    </div>
  );
}

function NewBankHere({ onAdded }: { onAdded: (name: string) => void }) {
  const nameId = useId("here-name");
  const [name, setName] = useState("");
  const [making, setMaking] = useState(false);
  const [refused, setRefused] = useState("");
  const make = () => {
    setMaking(true);
    setRefused("");
    settingsApi.bankHere(name).then((b) => { reloadSettings(); onAdded(b.name); }, (e) => setRefused((e as ApiError).detail)).finally(() => setMaking(false));
  };
  return (
    <>
      <Field id={nameId} label="Name">
        <input className="input" id={nameId} value={name} placeholder="Algebra 1" onChange={(e) => { setName(e.target.value); setRefused(""); }}
          onKeyDown={(e) => { if (e.key === "Enter" && name.trim() && !making) make(); }} />
      </Field>
      {refused ? <ErrorCard title="We didn't make it." safe={refused} /> : null}
      <div><Button kind="primary" loading={making} loadingLabel="Making it…" disabled={!name.trim()} reason={!name.trim() ? "Type a name first" : undefined} onClick={make}>Make it</Button></div>
    </>
  );
}

function NewBankOnGitHub({ view, onAdded }: { view: SettingsView; onAdded: (name: string) => void }) {
  const folderId = useId("new-folder");
  const it = useRepository(view, "stack-questions");
  const [typed, setTyped] = useState<string | null>(null);   // the folder, once the person changed it
  const folder = typed ?? joinPath(view.computer.bank_folder, it.name || "stack-questions");
  const [running, setRunning] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const [refused, setRefused] = useState<string | null>(null);   // turned down before GitHub was asked
  const create = () => {
    setRunning(true);
    setFailed(null);
    setRefused(null);
    settingsApi.createBank(it.owner, it.name, it.isPrivate, folder).then((j) => finishedJob(j.job).then((job) => {
      if (job.taken) it.setTaken(true);
      else if (job.state === "done" && job.bank) { reloadSettings(); onAdded(job.bank.name); }
      else setFailed(job.message ?? "GitHub didn't create it.");
    }, (e) => setFailed((e as ApiError).detail)), (e) => setRefused((e as ApiError).detail)).finally(() => setRunning(false));
  };
  const lacks = !it.name.trim() ? "Type a name first" : !folder.trim() ? "Type the folder first" : undefined;
  return (
    <>
      <RepositoryFields it={it} />
      <Field id={folderId} label="Its copy on this computer">
        <input className="input input--mono" id={folderId} value={folder} onChange={(e) => { setTyped(e.target.value); setRefused(null); }} />
      </Field>
      {refused ? <ErrorCard title="We didn't make it." safe={`${refused} Nothing was created on GitHub.`} /> : null}
      {failed ? <ErrorCard title="The bank wasn't made." safe="Nothing was added here. Try again." details={failed} /> : null}
      <div><Button kind="primary" loading={running} loadingLabel="Creating…" disabled={!!lacks} reason={lacks} onClick={create}>Create it</Button></div>
    </>
  );
}

/* Settings › Banks, a bank on this computer only: put it on GitHub, its drafts and issues too (agents/computer_banks.py's publish). */
export function PutOnGitHub({ view, bank, onDone }: { view: SettingsView; bank: string; onDone: (said: string) => void }) {
  const it = useRepository(view, bank.normalize("NFD").replace(/[^A-Za-z0-9._ -]/g, "").trim().replace(/ +/g, "-") || "stack-questions");
  const [running, setRunning] = useState(false);
  const [problem, setProblem] = useState("");
  const put = () => {
    setRunning(true);
    setProblem("");
    settingsApi.publishBank(bank, it.owner, it.name, it.isPrivate).then((j) => finishedJob(j.job)).then((job) => {
      if (job.taken) it.setTaken(true);
      else if (job.published) {
        reloadSettings();
        onDone(job.published.left.length ? `${bank} is on GitHub. Not taken there: ${job.published.left.join(", ")}.` : `${bank} is on GitHub, as ${it.owner}/${it.name}.`);
      } else setProblem(job.message ?? "GitHub didn't take it.");
    }).catch((e) => setProblem((e as ApiError).detail ?? String(e))).finally(() => setRunning(false));
  };
  return (
    <WithGitHub view={view}>
      <div className="stack">
        <p>Every question goes, with every version, and its drafts and issues. Then you can invite colleagues to it on GitHub.</p>
        <RepositoryFields it={it} />
        {problem ? <ErrorCard title="It isn't all on GitHub." safe="The bank on this computer is as it was. Try again; if GitHub now has an empty repository of this name, delete it there or type another name." details={problem} /> : null}
        <div><Button kind="primary" loading={running} loadingLabel="Putting it on GitHub…" disabled={!it.name.trim()} reason={!it.name.trim() ? "Type a name first" : undefined} onClick={put}>Put it on GitHub</Button></div>
      </div>
    </WithGitHub>
  );
}
