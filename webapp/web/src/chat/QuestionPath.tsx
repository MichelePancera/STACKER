/*
 * A question's file named in an assistant's message ("algebra/expand_a_square"), shown as the question: its
 * title, a link to its page. Testers read file names in replies and didn't know what they were (2026-12-28);
 * the assistants are told to use titles, and small models forget. A title in bold or in quotes is a link too
 * (QuestionTitle). Only what names a question of the chat's bank becomes a link; the rest stays as it was written.
 */
import { createContext, useContext, type ReactNode } from "react";
import { Link } from "react-router";
import { questionHref, useBankQuestions } from "../bankData";

/* The bank the messages below are about; "" draws every path as written. */
export const MessagesBank = createContext("");

/* What a message may hold: two parts or more, joined by "/", in backquotes or not, never part of a web address. */
export const PATH_IN_TEXT = /(?<![\w/:.@?=&-])[\w-]+(?:\/[\w-]+)+(?:\.xml)?(?![\w/])/;

/* "questions/algebra/x/x.xml", "algebra/x/x.xml" and "algebra/x" are one question. */
function key(path: string): string {
  const parts = path.replace(/^questions\//, "").replace(/\.xml$/, "").split("/");
  if (parts.length > 1 && parts[parts.length - 1] === parts[parts.length - 2]) parts.pop();
  return parts.join("/").toLowerCase();
}

/* A title as assistants write one: "Expand a square" in either kind of quotes. */
export const QUOTED = /["“]([^"“”]{3,90})["”]/;

export function QuestionTitle({ title, children }: { title: string; children: ReactNode }) {
  const bank = useContext(MessagesBank);
  return bank ? <Titled bank={bank} title={title}>{children}</Titled> : <>{children}</>;
}

function Titled({ bank, title, children }: { bank: string; title: string; children: ReactNode }) {
  const { listing } = useBankQuestions(bank);
  const name = title.trim().replace(/[:.,]$/, "").toLowerCase();
  const named = listing?.questions.filter((q) => q.title.toLowerCase() === name) ?? [];
  return named.length === 1 ? <Link to={questionHref(bank, named[0].path)}>{children}</Link> : <>{children}</>;   // two of one name: which?
}

export function QuestionPath({ path, line, children }: { path: string; line: string; children: ReactNode }) {
  const bank = useContext(MessagesBank);
  return bank ? <Known bank={bank} path={path} line={line}>{children}</Known> : <>{children}</>;
}

function Known({ bank, path, line, children }: { bank: string; path: string; line: string; children: ReactNode }) {
  const { listing } = useBankQuestions(bank);
  const found = listing?.questions.find((q) => key(q.path) === key(path));
  if (!found) return <>{children}</>;
  // "**Expand a square** (algebra/expand_a_square)" says the title already: the path becomes its "open".
  const said = !!found.title && line.toLowerCase().includes(found.title.toLowerCase());
  return <Link to={questionHref(bank, found.path)} title={found.path} aria-label={`Open ${found.title}`}>{said ? "open" : found.title}</Link>;
}
