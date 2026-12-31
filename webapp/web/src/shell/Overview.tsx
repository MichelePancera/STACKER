/*
 * About STACKER (issue #7; Michele, 2026-11-30): what the app is, that it can be used by chat or
 * by hand, what is customisable, when a question goes to the open bank, and one link to the
 * documentation. The words are in the page list (shell/pages.json, "about"). The list of the
 * app's places it showed until then is gone: the top bar says where things are.
 *
 * It opens from ? in the top bar, and Setup's Ready step shows the same words. Nothing opens by itself any more: the
 * window "What do you want to do?" (2026-12-28) covered the Questions list of whoever had just chosen to go there, the
 * Overview offers the same ways to start in its page, and four testers of eight were put out by it (2026-12-31).
 */
import { useState } from "react";
import { useLocation } from "react-router";
import { Button, Dialog } from "../components/ui";
import { ReportLink } from "./Broken";
import { chooseForm, formChosen } from "../editor/whichForm";
import { ABOUT_WORDS, pageAt } from "./pages";

/* The dialog's state, for the shell. */
export function useOverview() {
  const [shown, setShown] = useState(false);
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

/* Where one's work is kept and what leaves the computer, to whom: asked by two newcomers of eight, who found it said nowhere (2026-12-31). */
export const DataLink = () => <a href="/help/concepts/your-data/" target="_blank" rel="noopener">Where your work is kept, and what leaves this computer ↗</a>;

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
      <p><DataLink /></p>
      <p><ReportLink about="">{ABOUT_WORDS.report}</ReportLink></p>
    </>
  );
}

/*
 * The first thing the app asks, once: whether the person knows STACK. It decides the form every question opens in (Michele,
 * 2026-12-31, in place of the buttons "Just the words" and "All the fields" on each question). On the Overview, not over it: as a
 * window it hid the first thing they saw, and six testers of six were put out by it (that evening). Never answered: every field.
 */
export function KnowsStack() {
  const [open, setOpen] = useState(() => !formChosen());
  const w = ABOUT_WORDS.stack;
  if (!open) return null;
  const answer = (knows: boolean, words: string, says: string) => (
    <Button size="sm" title={says} onClick={() => { chooseForm(knows); setOpen(false); }}>{words}</Button>
  );
  return (
    <section className="card knows-stack" aria-label={w.title}>
      <div><b>{w.title}</b> <span className="muted small">{w.later}</span></div>
      <div className="btn-group">{answer(true, w.yes, w.yes_says)}{answer(false, w.no, w.no_says)}</div>
    </section>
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
