/*
 * A newer version is out (issue #57; Michele, 2026-11-11: only a very easy one, since anastom will
 * bring updates by default): told, never installed.
 *
 * The desktop app's server asks the project's public Releases page once, then at most once a day
 * (webapp/server/update_check.py). When a release is newer than this app, a small line sits by the
 * gear: "0.2.2 is out", Get it (the release's page, in the browser) and x (not now). Closed, that
 * version isn't announced again in this browser; the next version is. Settings > This computer says
 * the same in words (VersionLine). Offline, or outside the desktop app, nothing shows.
 */
import { useEffect, useState } from "react";
import { settingsApi, type UpdateView } from "../api";
import { IconButton } from "../components/ui";

const DISMISSED_KEY = "stacker.newVersionClosed";

function closedVersion(): string | null {
  try { return localStorage.getItem(DISMISSED_KEY); } catch { return null; }
}

/* The server's answer, asked once per page load (the server itself asks Forgejo at most once a day). */
export function useNewVersion(enabled: boolean): UpdateView | null {
  const [view, setView] = useState<UpdateView | null>(null);
  useEffect(() => {
    if (!enabled) return;
    let gone = false;
    settingsApi.update().then((v) => { if (!gone) setView(v); }, () => undefined);
    return () => { gone = true; };
  }, [enabled]);
  return view;
}

export function NewVersion({ enabled }: { enabled: boolean }) {
  const view = useNewVersion(enabled);
  const [closed, setClosed] = useState<string | null>(closedVersion);
  if (!view?.newest || !view.url || closed === view.newest) return null;
  const newest = view.newest;
  const close = () => {
    try { localStorage.setItem(DISMISSED_KEY, newest); } catch { /* storage blocked: gone until the next page load */ }
    setClosed(newest);
  };
  return (
    <span className="new-version" role="status">
      <span>{newest} is out</span>
      <a className="btn btn--sm btn--quiet" href={view.url} target="_blank" rel="noreferrer">Get it ↗</a>
      <IconButton icon="x" label="Not now" onClick={close} />
    </span>
  );
}

/* Settings > This computer: whether this is the newest version, in words. */
export function VersionLine() {
  const view = useNewVersion(true);
  if (!view?.known) return null;
  if (!view.newest || !view.url) return <p className="muted small">This is the newest version.</p>;
  return (
    <p className="small">
      You have {view.version}; {view.newest} is out.{" "}
      <a href={view.url} target="_blank" rel="noreferrer">Get it ↗</a>
    </p>
  );
}
