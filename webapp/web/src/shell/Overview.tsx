/*
 * About STACKER (issue #7; Michele, 2026-11-30): what the app is, that it can be used by chat or
 * by hand, what is customisable, when a question goes to the open bank, and one link to the
 * documentation. The words are in the page list (shell/pages.json, "about"). The list of the
 * app's places it showed until then is gone: the top bar says where things are.
 *
 * What opens by itself, once, the first time a bank page opens in this browser (or the
 * desktop app), never over Setup nor over the Overview's own box, is shorter: what do you want to do (FirstOpen, 2026-12-28); the desktop's first run shows the same words on Setup's
 * Ready step instead (AboutStacker, and markOverviewSeen so it doesn't open again after).
 * Again any time from ? in the top bar. Seen once is remembered in localStorage; with
 * storage blocked it opens once per page load, the safer side to fail on.
 */
import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router";
import { useAiReady } from "../chat/aiParts";
import { useChat } from "../chat/useChat";
import { Button, Dialog } from "../components/ui";
import { ReportLink } from "./Broken";
import { chooseForm, formChosen } from "../editor/whichForm";
import { ABOUT_WORDS, bankOf, hrefFor, pageAt } from "./pages";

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

/* The dialog's state, for the shell: `first` by itself on the first bank page (what do you want to do?), About from ? any time. */
export function useOverview() {
  const { pathname } = useLocation();
  const [shown, setShown] = useState<"" | "stack" | "first" | "about">("");
  const [asked, setAsked] = useState(0);
  const { search } = useLocation();
  const aiReady = useAiReady();
  const page = pageAt(pathname, search)?.page.id;
  useEffect(() => {
    // Only over a bank's front pages: a link to one question or draft says already what the person came for (2026-12-28).
    if (bankOf(pathname) === null || !["overview", "questions"].includes(page ?? "") || aiReady === null) return;
    // Which form questions open in, asked once and before anything else (editor/whichForm.ts).
    if (!formChosen()) { setShown("stack"); return; }
    if (overviewSeen()) return;
    markOverviewSeen();
    // The bank's Overview asks it itself once there is an AI key (components/AskBox.tsx): a window over it
    // asked the same thing twice, and three blind testers of four were put out by it (2026-12-28).
    if (!(aiReady && page === "overview")) setShown("first");
  }, [pathname, page, aiReady, asked]);
  return {
    shown, open: () => setShown("about"), close: () => setShown(""),
    /* The answer to "Have you written STACK questions before?"; then what comes next the first time. */
    answer: (knowsStack: boolean) => { chooseForm(knowsStack); setShown(""); setAsked((n) => n + 1); },
  };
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
      <p><ReportLink about="">{ABOUT_WORDS.report}</ReportLink></p>
    </>
  );
}

/*
 * The first time: not what the app is, but what you want to do (Michele, 2026-12-28: somebody new met five
 * paragraphs before anything to press). Each choice goes to its page; the last opens the chat. About
 * STACKER's words are one click away, here and behind ?.
 */
function FirstOpen({ onClose, onAbout }: { onClose: () => void; onAbout: () => void }) {
  const { pathname } = useLocation();
  const { compose } = useChat();
  const bank = bankOf(pathname) ?? "";
  const go = (label: string, says: string, to: string) => (
    <Link className="choice" to={to} onClick={onClose}><span className="choice__title">{label}</span><span className="muted small">{says}</span></Link>
  );
  const w = ABOUT_WORDS.first;
  return (
    <Dialog title={w.title} onClose={onClose}
      foot={<><Button kind="quiet" onClick={onAbout}>{ABOUT_WORDS.title}</Button><Button onClick={onClose}>{w.look}</Button></>}>
      <div className="choice-cards">
        {go(w.one, w.one_says, hrefFor("new_question", { bank }))}
        {go(w.several, w.several_says, hrefFor("new_question", { bank }, { way: "several" }))}
        {go(w.browse, w.browse_says, hrefFor("questions", { bank }))}
        <button type="button" className="choice" onClick={() => { onClose(); compose(); }}>
          <span className="choice__title">{w.ask}</span><span className="muted small">{w.ask_says}</span></button>
      </div>
    </Dialog>
  );
}

/*
 * The first thing the app asks, once: whether the person knows STACK. It decides the form every question opens in (Michele,
 * 2026-12-31, in place of the buttons "Just the words" and "All the fields" on each question). Closed without an answer, it is
 * every field, as in Moodle, and it isn't asked again.
 */
export function KnowsStack({ onAnswer }: { onAnswer: (knowsStack: boolean) => void }) {
  const w = ABOUT_WORDS.stack;
  const card = (knows: boolean, title: string, says: string) => (
    <button type="button" className="choice" onClick={() => onAnswer(knows)}><span className="choice__title">{title}</span><span className="muted small">{says}</span></button>
  );
  return (
    <Dialog title={w.title} onClose={() => onAnswer(true)}>
      <div className="stack-s">
        <div className="choice-cards">{card(true, w.yes, w.yes_says)}{card(false, w.no, w.no_says)}</div>
        <p className="muted small">{w.later}</p>
      </div>
    </Dialog>
  );
}

export function OverviewDialog({ first, onClose, onAbout }: { first?: boolean; onClose: () => void; onAbout: () => void }) {
  if (first) return <FirstOpen onClose={onClose} onAbout={onAbout} />;
  return (
    <Dialog title={ABOUT_WORDS.title} onClose={onClose}
      foot={<Button kind="primary" onClick={onClose}>Got it</Button>}>
      <AboutStacker />
    </Dialog>
  );
}
