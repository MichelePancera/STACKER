/* In the corner of every page: what is on its way into your bank, and what couldn't go in, with why (work/adding.ts). */
import { useLocation } from "react-router";
import { Button, Icon, IconButton } from "../components/ui";
import { forgetAdding, useAllAdding } from "./adding";

export function AddingTray() {
  const all = useAllAdding();
  const { pathname, search } = useLocation();
  if (!all.length) return null;
  return (
    <section className="adding" aria-label="On its way into your bank">
      {all.map((a) => (
        <div key={a.key} className={a.problem ? "adding__one is-refused" : "adding__one"} role={a.problem ? "alert" : "status"}>
          {a.problem ? <Icon name="alert" /> : <span className="spinner" aria-hidden="true" />}
          <div className="grow stack-xs">
            <b className="adding__what">{a.problem ? `${a.what} isn't in your bank` : `Adding ${a.what} to your bank`}</b>
            {a.problem ? (
              <>
                <span className="small">{a.problem}</span>
                {a.problems?.length ? <ul className="small">{a.problems.map((p) => <li key={p}>{p}</li>)}</ul> : null}
                <span className="btn-group">
                  {pathname + search === a.href ? null : <Button size="sm" kind="primary" to={a.href}>Open it</Button>}
                  {a.anyway ? <Button size="sm" onClick={a.anyway}>Add anyway</Button> : null}
                </span>
              </>
            ) : (
              <><span className="small muted">What changed since its last check goes through STACK first. You can go on working.</span><span className="bar-going" aria-hidden="true" /></>
            )}
          </div>
          {a.problem ? <IconButton icon="x" label="Close" onClick={() => forgetAdding(a.key)} /> : null}
        </div>
      ))}
    </section>
  );
}
