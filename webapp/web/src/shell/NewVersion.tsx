/*
 * A newer version is out (issue #57), and since 0.4.0 it can be installed from here (Michele, 2026-12-03:
 * "the option in-app to update when new versions come out").
 *
 * The desktop app's server asks the project's public Releases page once, then at most once a day
 * (webapp/server/update_check.py). When a release is newer than this app, a small line sits by the
 * gear: "0.3.2 is out", Update (when the server named this computer's file and its SHA-256, and the
 * shell can install it: desktop/src/update.js), otherwise Get it (the release's page, in the browser),
 * and x (not now). Update shows how far the download is; on Windows the app then closes, installs
 * the new version and opens again; on a Mac the new version opens in the Finder to drag onto
 * Applications. Closed, that version isn't announced again in this browser; the next version is.
 * Settings > This computer says the same in words (VersionLine). Offline, or outside the desktop
 * app, nothing shows.
 */
import { useEffect, useState } from "react";
import { desktopBridge, settingsApi, type UpdateView } from "../api";
import { IconButton } from "../components/ui";

const DISMISSED_KEY = "stacker.newVersionClosed";

function closedVersion(): string | null {
  try { return localStorage.getItem(DISMISSED_KEY); } catch { return null; }
}

const ASK_EVERY_MS = 3 * 3600_000;

/* The server's answer, asked when the page loads and again every few hours, for an app left open for days (Michele, 2026-12-30:
   "shows by itself that there are updates"); the server itself asks Forgejo at most once a day. */
export function useNewVersion(enabled: boolean): UpdateView | null {
  const [view, setView] = useState<UpdateView | null>(null);
  useEffect(() => {
    if (!enabled) return;
    let gone = false;
    const ask = () => settingsApi.update().then((v) => { if (!gone) setView(v); }, () => undefined);
    ask();
    const timer = window.setInterval(ask, ASK_EVERY_MS);
    return () => { gone = true; window.clearInterval(timer); };
  }, [enabled]);
  return view;
}

type UpdateState = { step: "idle" } | { step: "downloading"; percent: number | null } | { step: "closing" } | { step: "failed"; message: string };

/* Update: download, check and install through the desktop shell; null when it can't be done here. */
function useUpdater(view: UpdateView | null) {
  const [state, setState] = useState<UpdateState>({ step: "idle" });
  const bridge = desktopBridge();
  const download = view?.download;
  if (!download || !bridge.update) return null;
  const start = async () => {
    setState({ step: "downloading", percent: null });
    const stop = bridge.onUpdateProgress?.(({ done, total }) =>
      setState({ step: "downloading", percent: total ? Math.floor((done * 100) / total) : null }));
    try {
      await bridge.update!(download);
      setState({ step: "closing" });
    } catch (problem) {
      // Electron puts "Error invoking remote method '...': Error: " before the shell's own words.
      const message = String((problem as Error)?.message ?? problem).replace(/^.*?Error: /, "");
      setState({ step: "failed", message });
    } finally {
      stop?.();
    }
  };
  return { state, start };
}

/* What Update says while it works; null before it starts. */
function UpdateProgress({ state, url }: { state: UpdateState; url: string | null }) {
  if (state.step === "downloading") return <span>Downloading{state.percent === null ? "…" : ` ${state.percent}%`}</span>;
  if (state.step === "closing") return <span>Installing: STACKER closes and opens again</span>;
  if (state.step === "failed") {
    return (
      <span title={state.message}>
        Couldn't update.{" "}
        {url && <a href={url} target="_blank" rel="noreferrer">Get it ↗</a>}
      </span>
    );
  }
  return null;
}

export function NewVersion({ enabled }: { enabled: boolean }) {
  const view = useNewVersion(enabled);
  const updater = useUpdater(view);
  const [closed, setClosed] = useState<string | null>(closedVersion);
  if (!view?.newest || !view.url || closed === view.newest) return null;
  const newest = view.newest;
  const close = () => {
    try { localStorage.setItem(DISMISSED_KEY, newest); } catch { /* storage blocked: gone until the next page load */ }
    setClosed(newest);
  };
  const busy = updater && updater.state.step !== "idle";
  return (
    <span className="new-version" role="status">
      <span>{newest} is out</span>
      {busy ? <UpdateProgress state={updater.state} url={view.url} />
        : updater ? <button type="button" className="btn btn--sm btn--primary" onClick={updater.start}>Update</button>
        : <a className="btn btn--sm btn--quiet" href={view.url} target="_blank" rel="noreferrer">Get it ↗</a>}
      {!busy && <IconButton icon="x" label="Not now" onClick={close} />}
    </span>
  );
}

/* Settings > This computer: whether this is the newest version, in words, with Update or Get it. */
export function VersionLine() {
  const view = useNewVersion(true);
  const updater = useUpdater(view);
  if (!view?.known) return null;
  if (!view.newest || !view.url) return <p className="muted small">This is the newest version.</p>;
  const busy = updater && updater.state.step !== "idle";
  return (
    <p className="small">
      You have {view.version}; {view.newest} is out.{" "}
      {busy ? <UpdateProgress state={updater.state} url={view.url} />
        : updater ? <button type="button" className="btn btn--sm btn--primary" onClick={updater.start}>Update</button>
        : <a href={view.url} target="_blank" rel="noreferrer">Get it ↗</a>}
    </p>
  );
}
