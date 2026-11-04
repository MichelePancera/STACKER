/*
 * The map of the app (issue #7; docs/ui_restructure.md section 2.2): what this app is and
 * where things are, built from the places' own one-line descriptions in the page list
 * (shell/pages.json), so it can't drift from the top bar again.
 *
 * When it opens by itself: once, the first time a bank page opens in this browser (or the
 * desktop app), never over Setup; the desktop's first run shows the same map on Setup's
 * Ready step instead (OverviewMap, and markOverviewSeen so it doesn't open again after).
 * Again any time from ? in the top bar. Seen once is remembered in localStorage; with
 * storage blocked it opens once per page load, the safer side to fail on.
 */
import { useEffect, useState } from "react";
import { useLocation } from "react-router";
import { Button, Dialog } from "../components/ui";
import { bankOf, MAP_WORDS, pageAt, PLACES } from "./pages";

const SEEN_KEY = "overview-seen";
let seenThisLoad = false;

export function overviewSeen(): boolean {
  if (seenThisLoad) return true;
  try { return !!localStorage.getItem(SEEN_KEY); } catch { return false; }
}

/* The map was shown (here, or on Setup's Ready step): it won't open by itself again. */
export function markOverviewSeen(): void {
  seenThisLoad = true;
  try { localStorage.setItem(SEEN_KEY, "1"); } catch { /* storage blocked: once per page load */ }
}

/* The map's state, for the shell: it opens by itself on the first bank page, and from ? any time. */
export function useOverview() {
  const { pathname } = useLocation();
  const [shown, setShown] = useState(false);
  const onBankPage = bankOf(pathname) !== null;
  useEffect(() => {
    if (onBankPage && !overviewSeen()) { markOverviewSeen(); setShown(true); }
  }, [onBankPage]);
  return { shown, open: () => setShown(true), close: () => setShown(false) };
}

/* The map itself: the places in the bar's order, each its name and its one line. Setup's Ready step shows it too. */
export function OverviewMap() {
  return (
    <dl className="overview">
      {PLACES.map((place) => (
        <div key={place.id}><dt>{place.label}</dt><dd>{place.description}</dd></div>
      ))}
    </dl>
  );
}

/*
 * The help for the page on screen: the app's documentation (documentation/docs/pages/<id>.md, issue #47),
 * built by tools/build_docs.py and served by the server under /help/. Every listed page has one
 * (tests/test_documentation.py); an unlisted one gets the help's front page.
 */
export function helpFor(pathname: string, search: string): string {
  const found = pageAt(pathname, search);
  return found && found.page.level !== "unlisted" ? `/help/pages/${found.page.id}/` : "/help/";
}

export function OverviewDialog({ onClose }: { onClose: () => void }) {
  const { pathname, search } = useLocation();
  return (
    <Dialog title={MAP_WORDS.title} onClose={onClose}
      foot={<><span className="muted small grow">{MAP_WORDS.again}</span>
        <Button kind="primary" onClick={onClose}>Got it</Button></>}>
      <p>{MAP_WORDS.intro}</p>
      <OverviewMap />
      <p className="muted">{MAP_WORDS.after}</p>
      <p className="row">
        <a href={helpFor(pathname, search)} target="_blank" rel="noopener">{MAP_WORDS.help_page} ↗</a>
        <a href="/help/" target="_blank" rel="noopener">{MAP_WORDS.help_all} ↗</a>
      </p>
    </Dialog>
  );
}
