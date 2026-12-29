/*
 * Questions the AI is writing side by side, a line each: waiting, what is going on in it now, done, or why not
 * (agents/written_list.py). What an analysis puts right and what is made from a document are shown the same way, and
 * end the same way: in one draft, to be looked at and added.
 */
import type { ReactNode } from "react";
import { Link } from "react-router";
import type { Written } from "../api";
import { hrefFor } from "../shell/pages";
import { Different } from "../work/VersionChanges";
import { Button, Icon } from "./ui";

export function WrittenList({ label, title, bank, made, stop, next }: {
  label: string; title: (done: number, of: number) => string; bank: string; made: Written; stop: () => void;
  next?: ReactNode;   // in place of "Look at them, and add them", once that is behind
}) {
  const { items, running } = made;
  const done = items.filter((i) => i.state === "done");
  // One cause, such as an account that ran out, fails many lines: said once, under them.
  const failed = items.filter((i) => i.state === "failed" && i.said);
  const shared = [...new Set(failed.map((i) => i.said))].filter((said) => failed.filter((i) => i.said === said).length > 1);
  return (
    <section className="card card--pad stack-s an-fixes" aria-label={label}>
      <div className="spread">
        <h2 className="t-h2 row-s">{running ? <span className="pulse pulse--live" aria-hidden="true" /> : <Icon name="bolt" />}{title(done.length, items.length)}</h2>
        {running ? <Button kind="stop" size="sm" icon="stop" onClick={stop}>Stop</Button> : null}
      </div>
      {running ? <p className="small muted">Usually one to three minutes each, a few at once. You can leave this page: they go on, and wait for you here in a draft.</p> : null}
      <ul className="an-fixlist" role="status">
        {items.map((i) => (
          <li key={i.key} className={`is-${i.state}`}>
            {i.state === "writing" ? <span className="pulse pulse--live" aria-hidden="true" /> : i.state === "done" ? <Icon name="check" /> : i.state === "failed" ? <Icon name="alert" /> : <span className="an-dot" aria-hidden="true" />}
            <span className="an-row__what">
              <span>{i.state === "done" ? <Link to={hrefFor("question", { bank, path: i.file }, { v: "draft" })}>{i.title}</Link> : <b>{i.title}</b>}{i.new ? <span className="small muted"> · new</span> : null}</span>
              <span className="small muted">{[...i.checked, shared.includes(i.said) ? "Not done" : i.state === "done" ? "" : i.said].filter(Boolean).join(". ") || (i.state === "waiting" ? "Waiting its turn" : i.state === "writing" ? "Reading the question…" : "")}</span>
              {/* Done, but not all of it: in its own line, or it reads as one more thing that went well. */}
              {i.state === "done" && i.said ? <span className="small an-notyet"><Icon name="alert" /><span>{i.said}.</span></span> : null}
              {/* One question: what it changed is there to read, not behind a word nobody pressed (tester T29, 2026-12-29). */}
              {i.changes?.parts.length ? <details className="small" open={items.length === 1}><summary>What changed</summary>
                <div className="stack-s an-changes"><Different parts={i.changes.parts} />
                  <p className="muted">{i.changes.others.length ? `Also different: ${i.changes.others.join(", ")}.` : "Nothing else is different."}</p></div></details> : null}
            </span>
          </li>
        ))}
      </ul>
      {shared.map((said) => <p className="small field-error" key={said}><Icon name="alert" /><span>{said}</span></p>)}
      {done.length && !running ? next ?? (
        <div className="spread"><p className="small muted">In one draft, not in your bank yet.</p>
          <Button kind="primary" to={hrefFor("question", { bank, path: done[0].file }, { v: "draft" })}>{done.length === 1 ? "Look at it, and add it" : "Look at them, and add them"}</Button></div>
      ) : null}
    </section>
  );
}
