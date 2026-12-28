/*
 * On a batch's question's page: the batch's questions in one row, Q1 to Qn, each with whose turn it is and a
 * way to it (Michele, 2026-12-28: the conversations inside a batch were messy; to go from Q1 to Q4 you went
 * back to the batch's page and found its row again). The question on screen is marked.
 */
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { batchApi, type BatchQuestionView, type BatchView } from "../api";
import { hrefFor } from "../shell/pages";
import { titleWords, turnOf, type Turn } from "./batchParts";

const POLL_MS = 4000;

const TURN_SAID: Record<Turn, string> = { bank: "in your bank", yours: "waiting for you", making: "being made", stopped: "stopped", waiting: "not started" };

/* The batch of issue `number`, read again while it runs; null until read, or when there is none. */
export function useBatchView(bank: string, number: number | undefined): BatchView | null {
  const [batch, setBatch] = useState<BatchView | null>(null);
  const over = !!batch && batch.issue === number && batch.state !== "running" && batch.state !== "draft";
  useEffect(() => {
    if (!number || over) return;
    let live = true;
    const read = () => { batchApi.get(bank, number).then((b) => { if (live) setBatch(b); }, () => undefined); };
    read();
    const timer = window.setInterval(read, POLL_MS);
    return () => { live = false; window.clearInterval(timer); };
  }, [bank, number, over]);
  return batch && batch.issue === number && batch.bank_name === bank ? batch : null;
}

/* Where a question of the batch is to be seen: its conversation, else its page in the bank; "" when neither. */
function placeOf(bank: string, q: BatchQuestionView): string {
  if (q.sitting) return hrefFor("conversation", { bank, sitting: q.sitting });
  return q.stage === "added" && q.path ? hrefFor("question", { bank, path: q.path }) : "";
}

export function BatchSwitcher({ bank, batch, position }: { bank: string; batch: BatchView; position: number }) {
  return (
    <nav className="batch-switch" aria-label="The questions of this batch">
      {batch.questions.map((q) => {
        const turn = turnOf(q);
        const to = placeOf(bank, q);
        const inner = (
          <>
            <span className={`batch-switch__dot batch-bar__part--${turn}`} aria-hidden="true" />
            <b>Q{q.position}</b><span className="batch-switch__title">{titleWords(q.title)}</span>
            <span className="sr-only">, {TURN_SAID[turn]}</span>
          </>
        );
        const said = `${q.title}: ${q.stage_words.toLowerCase()}`;
        return to || q.position === position
          ? <Link key={q.position} className="batch-switch__item" to={to} title={said} aria-current={q.position === position ? "page" : undefined}>{inner}</Link>
          : <span key={q.position} className="batch-switch__item is-off" title={said}>{inner}</span>;
      })}
    </nav>
  );
}
