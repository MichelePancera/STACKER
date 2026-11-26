/*
 * A check's code, in its step's side panel on the Assistants page (issue #66 part 4, 2026-11-26): folded until
 * opened, since a module is long. Where a person's code may run (the desktop app), Change the code opens it in a
 * box; Save as yours puts the copy through the gate (agents/my_code.py: it must load and answer on every sample
 * draft) and then says where it disagrees with ours. Back to ours deletes the copy. An assistant's change, asked
 * for in the chat, waits here as a proposal until Accept (through the same gate) or Discard. Elsewhere (a server)
 * the code is shown, and a change is a pull request to the project.
 */
import { useState } from "react";
import { api, ApiError, type StepCode } from "../api";
import { Badge, Button, Icon } from "../components/ui";

export function StepCodeBox({ step }: { step: string }) {
  const [code, setCode] = useState<StepCode | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const load = () => { api.stepCode(step).then(setCode, (e: ApiError) => setProblem(e.detail)); };
  const act = (call: Promise<StepCode>) => {
    setBusy(true);
    setProblem("");
    call.then((next) => { setCode(next); setEditing(null); setBusy(false); },
      (e: ApiError) => { setProblem(e.detail); setBusy(false); });
  };
  return (
    <details className="pipe-list small" onToggle={(e) => { if ((e.target as HTMLDetailsElement).open && !code) load(); }}>
      <summary><b>Its code</b>{code?.mine ? <> <Badge tone="accent">Yours</Badge></> : null}
        {code?.proposed ? <> <Badge tone="warning">A change proposed</Badge></> : null}</summary>
      {!code ? (problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p>
        : <p className="muted">Loading…</p>) : (
        <div className="stack-s">
          <p className="muted">
            {code.mine ? "Your copy runs in ours' place on this computer." : "Ours runs."}{" "}
            <code>{code.module.split(".").join("/")}.py</code>, its function <code>{code.function}()</code>: it takes
            the draft and gives the problems it finds, in words.
          </p>
          {code.differences ? (
            <p className="small" role="status">{code.differences.length
              ? <>Kept. On the sample drafts yours says otherwise than ours: {code.differences.join("; ")}.</>
              : <>Kept. It agrees with ours on every sample draft.</>}</p>
          ) : null}
          {code.proposed ? (
            <div className="pipe-moment is-waits stack-s">
              <p><b>An assistant proposes a change.</b> It doesn't run until you accept it.</p>
              <pre className="pipe-list__show">{code.proposed}</pre>
              {code.available ? (
                <div className="row-s">
                  <Button size="sm" kind="primary" loading={busy} loadingLabel="Checking…"
                    onClick={() => act(api.acceptStepCode(step))}>Accept</Button>
                  <Button size="sm" kind="quiet" onClick={() => act(api.discardStepCode(step))}>Discard</Button>
                </div>
              ) : null}
            </div>
          ) : null}
          {editing !== null ? (
            <div className="stack-s">
              <textarea className="textarea pipe-list__text pipe-code__text" rows={18} value={editing} spellCheck={false}
                aria-label={`The code of ${code.function}()`} onChange={(e) => setEditing(e.target.value)} />
              <div className="row-s">
                <Button size="sm" kind="primary" loading={busy} loadingLabel="Checking…"
                  onClick={() => act(api.saveStepCode(step, editing))}>Save as yours</Button>
                <Button size="sm" kind="quiet" onClick={() => { setEditing(null); setProblem(""); }}>Cancel</Button>
              </div>
              <p className="muted">Before it is kept, it must load and answer on every sample draft; then you see where it
                says otherwise than ours. It runs on this computer only.</p>
            </div>
          ) : (
            <>
              <details>
                <summary>See the code</summary>
                <pre className="pipe-list__show">{code.source}</pre>
              </details>
              {code.available ? (
                <div className="row-s">
                  <Button size="sm" kind="quiet" icon="edit" onClick={() => setEditing(code.source)}>Change the code</Button>
                  {code.mine ? <Button size="sm" kind="quiet" icon="undo" loading={busy} loadingLabel="Putting ours back…"
                    onClick={() => act(api.resetStepCode(step))}>Back to ours</Button> : null}
                </div>
              ) : (
                <p className="muted">A check's code is changed in the desktop app, where it runs on your own computer; here a
                  change is a pull request to the project.</p>
              )}
            </>
          )}
          {problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
        </div>
      )}
    </details>
  );
}
