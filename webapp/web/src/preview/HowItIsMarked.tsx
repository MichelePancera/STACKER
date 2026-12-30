/*
 * "How it is marked", folded under a question's preview: each response tree as a table, a row a node: what it compares,
 * and what a yes and a no give (marks, the next node, the words the student gets). Read from the question itself by
 * agents/marking_table.py, when it is opened; the way to read a tree without opening the editor (2026-12-30).
 */
import { useEffect, useState } from "react";
import { api, type ApiError, type MarkingTree } from "../api";

type Side = MarkingTree["nodes"][number]["yes"];

function Outcome({ side }: { side: Side }) {
  return (
    <>
      <p>{side.marks ? <><b>{side.marks}</b> · </> : null}{side.next ? `then node ${side.next}` : "stops"}</p>
      {side.feedback ? <p className="muted">“{side.feedback}”</p> : null}
    </>
  );
}

function Tree({ tree }: { tree: MarkingTree }) {
  return (
    <section className="stack-s">
      <h3 className="t-h3">{tree.name} <span className="muted small">· worth {tree.value}</span></h3>
      {tree.variables ? <pre className="marking__vars">{tree.variables}</pre> : null}
      <div className="table-wrap">
        <table className="dtable marking">
          <caption className="sr-only">The nodes of {tree.name}</caption>
          <thead><tr><th scope="col">Node</th><th scope="col">Checks</th><th scope="col">If yes</th><th scope="col">If no</th></tr></thead>
          <tbody>
            {tree.nodes.map((n) => (
              <tr key={n.number}>
                <td>{n.number}</td>
                <td>{n.description ? <p>{n.description}</p> : null}
                  <p><code>{n.test}({n.student}, {n.right}{n.options ? `, ${n.options}` : ""})</code></p></td>
                <td><Outcome side={n.yes} /></td>
                <td><Outcome side={n.no} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function HowItIsMarked({ previewId }: { previewId: string }) {
  const [open, setOpen] = useState(false);
  const [found, setFound] = useState<{ id: string; trees: MarkingTree[]; problem: string } | null>(null);
  useEffect(() => {
    if (!open) return;
    let live = true;
    api.marking(previewId).then((r) => { if (live) setFound({ id: previewId, trees: r.trees, problem: "" }); },
      (e: ApiError) => { if (live) setFound({ id: previewId, trees: [], problem: e.detail }); });
    return () => { live = false; };
  }, [open, previewId]);
  const now = found?.id === previewId ? found : null;
  return (
    <details className="fold fold--boxed" open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>How it is marked <span className="fold__sum">what each answer is compared with, and what it gets</span></summary>
      <div className="fold__body">
        {!open ? null : !now ? <p className="muted small" role="status">Reading the trees…</p>
          : now.problem ? <p className="field-error" role="alert">{now.problem}</p>
            : now.trees.length ? now.trees.map((t) => <Tree key={t.name} tree={t} />) : <p className="muted">Nothing in it is marked.</p>}
      </div>
    </details>
  );
}
