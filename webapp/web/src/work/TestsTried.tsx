/*
 * What Check with STACK tried (agents/tests_tried.py): a row for each question test, a column for each variant, the mark
 * in each square; one pressed says what was typed, the way it took through the tree and what the student reads.
 * "It passed" was all the page said, and a STACK expert asked three times what that had checked (2026-12-30).
 */
import { useState } from "react";
import type { TestsTried as Tried, TriedOn } from "../api";
import { inline } from "../chat/ChatPanel";
import { plural } from "../bankData";

const markOf = (one: TriedOn) => one.marks.map((m) => m.mark || "–").join(" · ") || "–";

export function TestsTried({ tried, opened }: { tried: Tried; opened?: boolean }) {
  const [open, setOpen] = useState<{ test: string; seed: number } | null>(null);
  const all = tried.tests.flatMap((t) => t.on);
  if (!all.length) return null;
  const right = all.filter((one) => one.as_expected).length;
  return (
    <details open={opened || right < all.length || undefined}>
      <summary>{`What it tried: ${plural(tried.tests.length, "answer")} on ${plural(tried.variants.length, "variant")}, `}
        {right === all.length ? `all ${all.length} marked as expected` : `${right} of ${all.length} marked as expected`}</summary>
      <div className="table-wrap">
        <table className="dtable dtable--tried">
          <caption className="sr-only">Each question test on each variant: the mark it got</caption>
          <thead><tr><th scope="col">Answer tried</th>{tried.variants.map((seed, i) => <th scope="col" key={seed}><span className="sr-only">Variant </span>{i + 1}</th>)}</tr></thead>
          <tbody>
            {tried.tests.map((test) => {
              const shown = open?.test === test.number ? test.on.find((one) => one.seed === open.seed) : undefined;
              const name = test.what || `Question test ${test.number}`;
              return [
                <tr key={test.number}>
                  <th scope="row">{name}</th>
                  {tried.variants.map((seed, i) => {
                    const one = test.on.find((o) => o.seed === seed);
                    const now = !!one && shown === one;
                    return <td key={seed}>{one ? (
                      <button type="button" className={`tried${one.as_expected ? "" : " tried--off"}`} aria-expanded={now} data-explain="A mark the check gave"
                        aria-label={`${name}, variant ${i + 1}: ${markOf(one)}, ${one.as_expected ? "as expected" : "not as expected"}`}
                        onClick={() => setOpen(now ? null : { test: test.number, seed })}>{markOf(one)}{one.as_expected ? "" : " ✗"}</button>) : null}</td>;
                  })}
                </tr>,
                shown ? <tr key={`${test.number}-shown`} className="is-open"><td colSpan={tried.variants.length + 1}><Shown one={shown} variant={tried.variants.indexOf(shown.seed) + 1} /></td></tr> : null,
              ];
            })}
          </tbody>
        </table>
      </div>
      <p className="hint">The numbers across are the variants. Press a mark to see what was typed and why it got that mark.</p>
    </details>
  );
}

function Shown({ one, variant }: { one: TriedOn; variant: number }) {
  return (
    <div className="stack-s tried__why">
      <p>Variant {variant}, typed: {one.typed.map(([box, answer], i) => <span key={box}>{i ? "; " : ""}{one.typed.length > 1 ? `${box} ` : ""}<code>{answer || "nothing"}</code></span>)}
        {one.refused.length ? <b>{` STACK refused ${one.refused.join(", ")} before marking.`}</b> : null}</p>
      {one.marks.map((m) => (
        <p key={m.tree}>{one.marks.length > 1 ? <b>{m.tree}: </b> : null}
          {m.mark === "" ? "no mark" : `mark ${m.mark}`}{m.as_expected ? "" : m.expected === "" ? ", and the test expects none" : `, and the test expects ${m.expected}`}
          {m.route.length ? <>, by <code>{m.route.join(" → ")}</code></> : null}{m.feedback ? <>. The student reads: “{inline(m.feedback)}”</> : ". No feedback of its own."}</p>
      ))}
    </div>
  );
}
