/*
 * The batch plan to approve, in the Coordinator's chat (Michele, 2026-12-03: "i want to be able to approve
 * the batch plan in the chat as well"). While the chat is the Coordinator's and its batch plan waits for the
 * person, a strip above the message box shows the plan (folded) and Approve the batch plan. It is the same
 * approval as the batch page's: the person's own button, for the version shown (refused if it changed since),
 * and the server tells the Coordinator, so nobody has to type "approved" (agents/batch.py's tell_plan_approved).
 * Only the person's button approves: the Coordinator has no tool for it (as only Add to bank adds a question).
 *
 * The plan is read from the batch itself, not from the chat's lines: an edit saved on the batch page
 * reaches the batch but not this conversation. It is read again whenever the chat gets a line.
 */
import { useEffect, useState } from "react";
import { batchApi, ApiError, type BatchView } from "../api";
import { Button } from "../components/ui";

export function BatchPlanApproval({ bank, number, seen }: {
  bank: string; number: number;
  /* Changes whenever the chat gets a line or changes state: the moment to read the batch again. */
  seen: string;
}) {
  const [plan, setPlan] = useState<BatchView["batch_plan"] | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    let gone = false;
    batchApi.get(bank, number).then((b) => { if (!gone) setPlan(b.batch_plan ?? null); }, () => { if (!gone) setPlan(null); });
    return () => { gone = true; };
  }, [bank, number, seen]);

  if (!plan?.version || plan.approved) return null;
  const approve = () => {
    setBusy(true);
    setProblem(null);
    batchApi.approvePlan(bank, number, plan.version).then((b) => setPlan(b.batch_plan ?? null),
      // Changed since it was shown here: the newer version is read, to look at again.
      (e: ApiError) => { setProblem(e.detail); batchApi.get(bank, number).then((b) => setPlan(b.batch_plan ?? null), () => {}); })
      .finally(() => setBusy(false));
  };
  return (
    <div className="batch-plan-approval stack-s" role="region" aria-label="The batch plan waits for your approval">
      <details>
        <summary className="small"><b>The batch plan waits for your approval</b> · version {plan.version},{" "}
          {plan.by === "person" ? "yours" : "the Coordinator's"}</summary>
        <p className="batch-plan__text small">{plan.text}</p>
      </details>
      <div className="btn-group">
        <Button kind="primary" size="sm" loading={busy} loadingLabel="Approving…" onClick={approve}>Approve the batch plan</Button>
      </div>
      {problem ? <p className="field-error small" role="alert">{problem}</p> : null}
    </div>
  );
}
