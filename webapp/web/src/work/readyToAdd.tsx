/*
 * Add to bank's check, made while the question is still being read (Michele, 2026-12-31: "why doesn't it happen before, in the
 * background, so that at the press it is done already?"). The server keeps the answer for this very question, and Add to bank
 * uses it (agents/checked_already.py); a question changed since is checked again. What it found is said before the press.
 */
import { useEffect, useRef, useState } from "react";
import { Icon } from "../components/ui";

export type Ready = "" | "checking" | "passed" | "failed";

/*
 * `what`: names exactly what is to be checked; "" while there is nothing to check yet. `ask` answers whether it can go in as it
 * is, null when STACK didn't answer (nothing is said then). `wait`: how long it must stay as it is first, in ms.
 */
export function useReadyToAdd(what: string, ask: () => Promise<boolean | null>, wait: number): Ready {
  const [state, setState] = useState<{ of: string; is: Ready }>({ of: "", is: "" });
  const asking = useRef(ask);
  useEffect(() => { asking.current = ask; });
  useEffect(() => {
    if (!what) return;
    let live = true;
    const timer = window.setTimeout(() => {
      setState({ of: what, is: "checking" });
      asking.current().then((passed) => { if (live) setState({ of: what, is: passed === null ? "" : passed ? "passed" : "failed" }); },
        () => { if (live) setState({ of: what, is: "" }); });
    }, wait);
    return () => { live = false; window.clearTimeout(timer); };
  }, [what, wait]);
  return what && state.of === what ? state.is : "";
}

/* `failing`: what to say when it fails; pressed, `onSee` shows what STACK found. */
export function ReadyChip({ ready, failing = "STACK's check fails: see why", onSee }: { ready: Ready; failing?: string; onSee?: () => void }) {
  if (!ready) return null;
  if (ready === "checking") return <span className="build-chip build-chip--busy" role="status"><span className="spinner" aria-hidden="true" />Checking…</span>;
  if (ready === "passed") return <span className="build-chip build-chip--ok" role="status"><Icon name="check" />Checked, ready to add</span>;
  return onSee ? <button type="button" className="build-chip build-chip--bad" onClick={onSee}><Icon name="alert" />{failing}</button>
    : <span className="build-chip build-chip--bad" role="status"><Icon name="alert" />{failing}</span>;
}
