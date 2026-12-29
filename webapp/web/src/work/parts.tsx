/*
 * The pieces the bank's pages share (issue #5; mockup screens/questions.js): the bank's
 * head, the "who is working on it" flag, the menu that assigns people, and the link out to
 * GitHub.
 *
 * The bank's head (since the UI restructure, docs/ui_restructure.md 2.4 P3): the bank's
 * name, and on Questions the way to Your materials. Its old tabs and its Rules and Quizzes
 * links went: the places are in the top bar now (Questions, In progress, Issues), the Pipeline's
 * tabs are drawn by the shell (shell/AreaTabs.tsx),
 * and Rules is a Pipeline tab. Issues is still always there, even empty: it is where a first
 * issue is written (Michele, 2026-10-12: every action by hand or through the agents).
 */
import type { ReactNode } from "react";
import { Link } from "react-router";
import { Icon, MenuButton, type MenuEntry } from "../components/ui";
import { hrefFor, pageById } from "../shell/pages";
import { personName, sinceWords } from "./workData";

export type BankTab = "questions" | "drafts" | "requests";

/* `extra`: the page's own buttons beside Your materials and Quizzes (Questions' Download for Moodle). */
export function BankHead({ bank, tab, extra }: { bank: string; tab: BankTab; extra?: ReactNode }) {
  return (
    <div className="page-head">
      <div className="page-head__title"><h1 className="t-h1">{bank}</h1></div>
      {tab === "questions" ? (
        <div className="btn-group">
          <Link className="btn btn--sm btn--quiet" to={hrefFor("materials", { bank })}><Icon name="book" /><span>{pageById("materials").label}</span></Link>
          <Link className="btn btn--sm btn--quiet" to={hrefFor("quizzes", { bank })}><Icon name="layout" /><span>{pageById("quizzes").label}</span></Link>
          {extra}
        </div>
      ) : null}
    </div>
  );
}

/* A small link out to GitHub ("On GitHub ↗"), its number in the tooltip: the number means nothing inside the app. */
/* Whether an address opens in a browser: a bank on this computer only has drafts and issues with none (agents/local_github.py). */
export const onTheWeb = (url: string | null | undefined): url is string => /^https?:/.test(url ?? "");

export function OnGitHub({ url, number }: { url: string; number?: number }) {
  if (!onTheWeb(url)) return number ? <span className="small muted">#{number}</span> : null;
  return (
    <a href={url} target="_blank" rel="noreferrer" className="small on-github" title={number ? `#${number} on GitHub` : "On GitHub"}>
      On GitHub ↗<span className="sr-only"> (opens GitHub{number ? `, number ${number}` : ""})</span>
    </a>
  );
}

/* "You are working on it · since today", "anna is working on it", or "Nobody yet". */
const STAGE_WORDS: Record<string, string> = {
  ready: "Ready for review",
  changes_asked: "Changes asked: not rebuilt yet",
  failed: "Didn't pass STACK's checks",
};

export function WorkFlag({ logins, me, since, writing, stage }:
  { logins: string[]; me: string; since?: string; writing?: string; stage?: string }) {
  // Whose assistant is writing the draft right now, on whichever computer (agents/draft_mark.py): the team's
  // "who is doing what" (issue #39; team run 3: every row said whoever's batch had opened it). Otherwise where
  // it stands (team run 4: "writing it" didn't say when a draft was ready to review).
  const now = writing ? <span className="small writing-now"><span className="pulse pulse--live" aria-hidden="true" />
    {personName(writing, me) === "You" ? "Your assistant is writing it" : `${writing}'s assistant is writing it`}</span>
    : stage ? <span className={`small draft-stage draft-stage--${stage}`}>{STAGE_WORDS[stage] ?? ""}</span> : null;
  if (!logins.length) return now ?? <span className="muted small">Nobody yet</span>;
  const names = logins.map((l) => personName(l, me));
  const youToo = logins.includes(me);
  const who = names.length === 1 ? names[0] : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
  const verb = names.length === 1 && !youToo ? "is" : "are";
  return (
    <span className="work-flag">
      <span className="mini-avatars" aria-hidden="true">
        {logins.slice(0, 3).map((l) => <span className="mini-avatar" key={l}>{(personName(l, me)[0] ?? "?").toUpperCase()}</span>)}
      </span>
      <span>{who} {verb} working on it{since ? ` · since ${sinceWords(since)}` : ""}</span>
      {now ? <><br />{now}</> : null}
    </span>
  );
}

/* Assign people: a menu of everyone GitHub lets this bank's work be assigned to, ticked when on it. */
export function PeopleMenu({ id, people, me, assigned, onToggle, label = "Assign" }:
  { id: string; people: string[]; me: string; assigned: string[]; onToggle: (login: string, on: boolean) => void; label?: string }) {
  const items: MenuEntry[] = people.length
    ? [{ label: "Working on it" }, ...people.map((login) => ({
        text: personName(login, me) === "You" ? `You (${login})` : login,
        checked: assigned.includes(login),
        explain: "Somebody in this bank",
        onSelect: () => onToggle(login, !assigned.includes(login)),
      }))]
    : [{ label: "Nobody can be assigned here" }];
  return (
    <MenuButton id={id} right items={items} button={(open, toggle) => (
      <button type="button" className="btn btn--sm" aria-expanded={open} aria-haspopup="menu" onClick={toggle}>
        <Icon name="user" /><span>{label}</span>
      </button>
    )} />
  );
}

/* A link out to GitHub, saying so. */
export function GitHubLink({ url, children }: { url: string; children: React.ReactNode }) {
  return <a href={url} target="_blank" rel="noreferrer" className="small">{children}<span className="sr-only"> (opens GitHub)</span></a>;
}
