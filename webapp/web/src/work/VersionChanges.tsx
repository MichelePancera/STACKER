/*
 * What is different between a version of a question and the one before it, part by part, and what else moved by name. A
 * lecturer who changed one sentence wants to see that nothing else did (evals T28, 2026-12-29); agents/version_changes.py
 * compares the whole file, so "Nothing else is different" is said only when it is so.
 */
import { useEffect, useState } from "react";
import { api, type ApiError, type VersionChanges as Changes } from "../api";
import { Button, Dialog } from "../components/ui";

const SIGNS = { "-": "before", "+": "now" } as const;

/* The parts that changed, before and now. Also in the list of what an Improve did (components/WrittenList.tsx). */
export function Different({ parts }: { parts: Changes["parts"] }) {
  return (
    <>
      {parts.map((p) => (
        <section key={p.name} className="stack-s">
          <h3 className="t-h3 v-change__name">{p.name}{p.how === "changed" ? null : <span className="muted small"> · {p.how}</span>}</h3>
          <div className="v-change">{p.lines.map(([sign, line], i) => (
            <p key={i} className={sign === "-" ? "is-before" : sign === "+" ? "is-now" : undefined}>
              <span aria-hidden="true" className="v-change__sign">{sign === "=" ? "" : sign}</span>
              {sign === "-" || sign === "+" ? <span className="sr-only">{SIGNS[sign]}: </span> : null}<span>{line}</span></p>))}</div>
        </section>
      ))}
    </>
  );
}

export function VersionChangesDialog({ bank, path, commit, draft, onClose }:
  { bank: string; path: string; commit: string; draft: boolean; onClose: () => void }) {
  const [found, setFound] = useState<Changes | null>(null);
  const [problem, setProblem] = useState("");
  useEffect(() => {
    let live = true;
    api.versionChanges(bank, path, commit).then((r) => { if (live) setFound(r); }, (e: ApiError) => { if (live) setProblem(e.detail); });
    return () => { live = false; };
  }, [bank, path, commit]);
  const same = found && !found.parts.length && !found.others.length;
  return (
    <Dialog wide title={found ? `${draft ? "This draft" : `Version ${found.number}`}, against version ${found.against}` : "What changed"} onClose={onClose}
      foot={<Button kind="primary" onClick={onClose}>Close</Button>}>
      <div className="stack">
        {problem ? <p className="field-error" role="alert">{problem}</p> : !found ? <p className="muted" role="status">Comparing the two…</p> : null}
        {found ? <Different parts={found.parts} /> : null}
        {found && !same ? <p>{found.others.length ? <><b>{found.parts.length ? "Also different" : "Different"}:</b> {found.others.join(", ")}.</> : <b>Nothing else is different.</b>}</p> : null}
        {same ? <p>The two are the same.</p> : null}
      </div>
    </Dialog>
  );
}
