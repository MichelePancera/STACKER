/*
 * About STACKER (issue #7; Michele, 2026-11-30): what the app is, that it can be used by chat or
 * by hand, what is customisable, when a question goes to the open bank, and one link to the
 * documentation. The words are in the page list (shell/pages.json, "about"). The list of the
 * app's places it showed until then is gone: the top bar says where things are.
 *
 * When it opens by itself: once, the first time a bank page opens in this browser (or the
 * desktop app), never over Setup; the desktop's first run shows the same words on Setup's
 * Ready step instead (AboutStacker, and markOverviewSeen so it doesn't open again after).
 * Again any time from ? in the top bar. Seen once is remembered in localStorage; with
 * storage blocked it opens once per page load, the safer side to fail on.
 */
import { useEffect, useState } from "react";
import { useLocation } from "react-router";
import { Button, Dialog } from "../components/ui";
import { ABOUT_WORDS, bankOf, pageAt } from "./pages";

const SEEN_KEY = "overview-seen";
let seenThisLoad = false;

export function overviewSeen(): boolean {
  if (seenThisLoad) return true;
  try { return !!localStorage.getItem(SEEN_KEY); } catch { return false; }
}

/* It was shown (here, or on Setup's Ready step): it won't open by itself again. */
export function markOverviewSeen(): void {
  seenThisLoad = true;
  try { localStorage.setItem(SEEN_KEY, "1"); } catch { /* storage blocked: once per page load */ }
}

/* The dialog's state, for the shell: it opens by itself on the first bank page, and from ? any time. */
export function useOverview() {
  const { pathname } = useLocation();
  const [shown, setShown] = useState(false);
  const onBankPage = bankOf(pathname) !== null;
  useEffect(() => {
    if (onBankPage && !overviewSeen()) { markOverviewSeen(); setShown(true); }
  }, [onBankPage]);
  return { shown, open: () => setShown(true), close: () => setShown(false) };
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

/* The words and the one link: the ? dialog's body, and Setup's Ready step. */
export function AboutStacker() {
  const { pathname, search } = useLocation();
  return (
    <>
      <p>{ABOUT_WORDS.what}</p>
      <p>{ABOUT_WORDS.how}</p>
      <p>{ABOUT_WORDS.custom}</p>
      <p className="muted"><b>{ABOUT_WORDS.sharing_title}.</b> {ABOUT_WORDS.sharing}</p>
      <p><a href={helpFor(pathname, search)} target="_blank" rel="noopener">{ABOUT_WORDS.docs} ↗</a></p>
    </>
  );
}

export function OverviewDialog({ onClose }: { onClose: () => void }) {
  return (
    <Dialog title={ABOUT_WORDS.title} onClose={onClose}
      foot={<Button kind="primary" onClick={onClose}>Got it</Button>}>
      <AboutStacker />
    </Dialog>
  );
}
