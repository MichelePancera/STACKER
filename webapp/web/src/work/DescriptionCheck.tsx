/*
 * Its description, checked after a hand edit goes in (agents/description_keeper.py; Michele,
 * 2026-11-29). When Add to bank put in a question changed by hand that has a description, its
 * answer carries `description_checks`; this card asks the check once (one small AI call, on the
 * server: webapp/server/description_routes.py) and shows what it found, under the page's Next bar:
 *
 *   checking   "Checking whether its description still fits your changes…"
 *   change     what would change, as a small before/after, with Apply and Leave it. Nothing
 *              changes unless the person applies it; Apply is one commit on the bank's main.
 *   applied    "Its description is updated in your bank."   left   "Its description is left as it was."
 *   fine       "Its description still fits your changes."
 *   no_key / failed / unclear   one quiet line saying it wasn't checked, and why. Nothing changed.
 *   no_description / new_question / no_change   nothing shown: there was nothing to check.
 *
 * Kept apart from work/AddToBank.tsx: the pages pass the result's checks here (descriptionChecksOf).
 * Each check is asked once per page load, even when the card is drawn again (asked, below), so a
 * re-render never pays for a second call.
 */
import { useEffect, useState } from "react";
import { ApiError, descriptionApi, type DescriptionCheck as Found, type DescriptionCheckAsk } from "../api";
import { fallbackTitle } from "../bankData";
import { verbLabel } from "../components/nextActions";
import { Button, Icon } from "../components/ui";

/* The checks an Add to bank's answer carries, [] when none (an AI draft, or no description). */
export function descriptionChecksOf(result: unknown): DescriptionCheckAsk[] {
  const checks = (result as { description_checks?: unknown } | null)?.description_checks;
  return Array.isArray(checks)
    ? checks.filter((c): c is DescriptionCheckAsk => !!c && typeof c.path === "string" && typeof c.before === "string") : [];
}

// Each check asked once: the card drawn again (a re-render, React's double run in development) waits for the same answer.
const asked = new Map<string, Promise<Found>>();
function askOnce(bank: string, ask: DescriptionCheckAsk): Promise<Found> {
  const key = `${bank}|${ask.path}|${ask.before}`;
  let found = asked.get(key);
  if (!found) {
    found = descriptionApi.check(bank, ask).catch((e) => ({
      state: "failed" as const, message: `${e instanceof ApiError ? e.detail : String(e)} Its description wasn't checked; nothing changed.`,
    }));
    asked.set(key, found);
  }
  return found;
}

export function DescriptionCheck({ bank, checks, onApplied }: { bank: string; checks: DescriptionCheckAsk[]; onApplied?: () => void }) {
  if (!checks.length) return null;
  return (
    <div className="stack-s">
      {checks.map((ask) => (
        <OneCheck key={`${ask.path}|${ask.before}`} bank={bank} ask={ask} named={checks.length > 1} onApplied={onApplied} />
      ))}
    </div>
  );
}

type Done = "" | "applied" | "left";

function OneCheck({ bank, ask, named, onApplied }: { bank: string; ask: DescriptionCheckAsk; named: boolean; onApplied?: () => void }) {
  const [found, setFound] = useState<Found | null>(null);
  const [done, setDone] = useState<Done>("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  useEffect(() => {
    let live = true;
    askOnce(bank, ask).then((f) => { if (live) setFound(f); });
    return () => { live = false; };
  }, [bank, ask]);
  // "Its description" names the question when several went in together.
  const its = named ? `The description of “${fallbackTitle(ask.path)}”` : "Its description";

  if (!found) {
    return <p className="row-s muted small" role="status"><span className="spinner" aria-hidden="true" />Checking whether {its.charAt(0).toLowerCase() + its.slice(1)} still fits your changes…</p>;
  }
  if (done === "applied") return <p className="row-s small" role="status"><Icon name="check" />{its} is updated in your bank.</p>;
  if (done === "left") return <p className="muted small" role="status">{its} is left as it was.</p>;
  switch (found.state) {
    case "fine":
      return <p className="row-s muted small" role="status"><Icon name="check" />{its} still fits your changes.</p>;
    case "no_key":
    case "failed":
      return <p className="muted small" role="status">{found.message}</p>;
    case "unclear":
      return <p className="muted small" role="status">{its} couldn't be checked this time: {found.problem} Nothing changed.</p>;
    case "change":
      break;
    default:
      return null;  // nothing to check: no description, a question new to the bank, no change
  }

  const apply = () => {
    setBusy(true);
    setProblem("");
    descriptionApi.apply(bank, ask.path, found.base ?? "", found.description ?? "").then(
      () => { setDone("applied"); onApplied?.(); },
      (e) => setProblem(e instanceof ApiError ? e.detail : String(e)),
    ).finally(() => setBusy(false));
  };
  return (
    <section className="card desc-check stack-s" aria-label={`${its}: a proposed change`}>
      <p className="desc-check__head"><b>{its} could change to match your edit</b></p>
      {found.why ? <p className="small">{found.why}</p> : null}
      {(found.changes ?? []).map((change, i) => (
        <div className="desc-change" key={i}>
          {change.before ? <><span className="eyebrow">Now</span><p className="desc-change__old">{change.before}</p></> : null}
          {change.after ? <><span className="eyebrow">{change.before ? "Would read" : "Would add"}</span><p className="desc-change__new">{change.after}</p></>
            : <span className="eyebrow">Would be removed</span>}
        </div>
      ))}
      <p className="muted small">Nothing changes unless you apply it. Apply is one change to your bank on GitHub.</p>
      <div className="row-s">
        <Button kind="secondary" size="sm" icon="check" onClick={apply} loading={busy} loadingLabel="Applying…">{verbLabel("apply_description")}</Button>
        <Button kind="quiet" size="sm" onClick={() => setDone("left")} disabled={busy}>{verbLabel("leave_it")}</Button>
      </div>
      {problem ? <p className="field-error small" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
    </section>
  );
}
