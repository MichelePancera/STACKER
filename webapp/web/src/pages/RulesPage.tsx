/*
 * Pipeline › Rules (issue #13, the "onion"; agents/rules.py), a tab of the Pipeline area since
 * the restructure of 2026-10-30 (docs/ui_restructure.md 2.4 P16), in the last bank opened:
 *
 *   /banks/<bank>/rules?layer=mine|bank
 *
 * The rules added after the assistants' own instructions, in layers that look the same here,
 * each a set of rules to read and edit (Michele, 2026-10-14: "the same kind of thing, but with
 * a different name"). Underneath they are kept very differently:
 *   - The assistants' own instructions are on Pipeline › Instructions (pages/AgentsPage.tsx)
 *     since 2026-10-15, where each person can keep their own copy of any part. ?layer=everyone
 *     goes there.
 *   - My rules: files on this computer, for every bank or for one bank (the dropdown; 2026-10-15).
 *   - This bank's rules: a file in the bank on GitHub. A change is a pull request on the person's
 *     own branch, applied once someone with write access merges it (Michele, 2026-10-15). On
 *     screen: "proposed", "Accept the change", and a small On GitHub link (no git words, 2.6).
 *   - An issue and its plan: the last layer, edited on their own pages. It has no tab here (an
 *     empty tab only pointed elsewhere, 2.5); it keeps its line in "Which wins".
 * The order of the layers is the person's own (drag and drop, or Up/Down): where two disagree,
 * the later one wins; the Planner says so the first time it happens in a conversation.
 */
import { useCallback, useEffect, useRef, useState, type DragEvent } from "react";
import { Link, Navigate, useParams, useSearchParams } from "react-router";
import { api, ApiError, type RuleLayer, type RulesLayers } from "../api";
import { BackLink, Badge, Button, ErrorCard, Icon, SkeletonRows, useToast } from "../components/ui";
import { useChat, useScreen } from "../chat/useChat";
import { LeaveDialog } from "../shell/LeaveDialog";
import { useLeaveGuard } from "../shell/leaveGuard";
import { useKeptTexts } from "../shell/useTyped";
import { hrefFor } from "../shell/pages";
import { OnGitHub } from "../work/parts";
import { APP_NAME } from "../shell/appName";

type Tab = "mine" | "bank";

/* The layers with a tab: an old ?layer=request address opens My rules. */
const TABS: { id: Tab; label: string }[] = [
  { id: "mine", label: "My rules" },
  { id: "bank", label: "This bank's rules" },
];

const PLACEHOLDER = "One rule per line, for example:\nWrite the worked solution in Italian.\nUse a dropdown, not radio buttons, for true/false parts.";

/* A draft's key: "mine" (every bank), "mine:<bank>" (one bank), or "bank". */
const mineKey = (scope: string) => (scope ? `mine:${scope}` : "mine");

/* What a draft starts from: the text as saved (for the bank, the person's proposal if they have one). */
function savedText(r: RulesLayers, key: string): string {
  if (key === "bank") return r.proposal ? r.proposal.text : r.bank;
  if (key === "mine") return r.mine;
  return r.mine_by_bank[key.slice("mine:".length)] ?? "";
}

/* The drafts without one key's. */
const without = (drafts: Record<string, string>, key: string) => Object.fromEntries(Object.entries(drafts).filter(([k]) => k !== key));

export function RulesPage() {
  const bank = useParams().bank ?? "";
  const [params, setParams] = useSearchParams();
  const tab = (TABS.find((l) => l.id === params.get("layer"))?.id ?? "mine") as Tab;
  const [data, setData] = useState<RulesLayers | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [drafts, setDrafts] = useKeptTexts(`rules|${bank}`);
  const [scope, setScope] = useState("");   // My rules: "" for every bank, or a bank's name
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<{ key: string; text: string } | null>(null);
  const show = useToast();

  const key = tab === "bank" ? "bank" : mineKey(scope);
  const draftOf = (k: string) => drafts[k] ?? (data ? savedText(data, k) : "");
  const unsavedKey = (k: string) => data !== null && drafts[k] !== undefined && drafts[k] !== savedText(data, k);
  const dirty = Object.keys(drafts).some(unsavedKey);
  useEffect(() => { document.title = `Rules · ${APP_NAME}`; }, []);
  useScreen({ page: "rules", bank_name: bank, unsaved: dirty });

  // A read that lands after the person started typing (a slow answer, or React's development
  // double run) keeps their drafts: a draft is dropped only when it equals what was saved before.
  const shownRef = useRef<RulesLayers | null>(null);
  const showLayers = useCallback((r: RulesLayers) => {
    const before = shownRef.current;
    shownRef.current = r;
    setData(r);
    setDrafts((d) => Object.fromEntries(Object.entries(d).filter(([k, v]) => !before || v !== savedText(before, k))));
  }, []);
  const load = useCallback(() => {
    api.rules(bank).then((r) => { setFailure(null); showLayers(r); }, (e: ApiError) => setFailure(e));
  }, [bank, showLayers]);
  useEffect(load, [load]);
  // An assistant saved a rule from the chat (on this page's dock): read the layers again.
  // A layer the person is editing keeps their draft, and Save then refuses to overwrite the
  // new rule unseen (the server compares with what the page opened).
  const chat = useChat();
  const rulesSaved = chat.sitting?.events.filter((e) => e.event === "rule_saved").length ?? 0;
  useEffect(() => { if (rulesSaved) load(); }, [rulesSaved, load]);

  // What each draft started from: the layer's text as the page showed it at the first keystroke.
  // Save sends it as opened_as, so a rule an assistant saved meanwhile is refused, not overwritten
  // unseen. Taken from the layers as they are at Save, a re-read landing in between (after the
  // chat's save) matched the new rule, and the typed text replaced it (build 1, 2026-10-30).
  const [openedAs, setOpenedAs] = useKeptTexts(`rules from|${bank}`);
  const startDraft = (k: string, text: string) => {
    if (drafts[k] === undefined && data) { const now = savedText(data, k); setOpenedAs((o) => ({ ...o, [k]: now })); }
    setDrafts((d) => ({ ...d, [k]: text }));
  };

  // After a save, the saved text is what the page shows for that layer; the others keep their drafts.
  const act = (k: string, call: () => Promise<RulesLayers>, done: (r: RulesLayers) => string) => {
    setBusy(k);
    setProblem(null);
    call().then((r) => {
      shownRef.current = r;
      setData(r);
      setDrafts((d) => without(d, k));
      setOpenedAs((o) => without(o, k));
      show(done(r), true);
    }, (e: ApiError) => setProblem({ key: k, text: e.detail })).finally(() => setBusy(null));
  };
  const save = () => {
    if (!data || !unsavedKey(key)) return;
    const text = draftOf(key);
    const opened = openedAs[key] ?? savedText(data, key);
    if (key === "bank") {
      act(key, () => api.saveBankRules(bank, text, opened),
        (r) => (r.proposal ? "Proposed: it applies once someone who can change the bank accepts it."
          : "Nothing left to propose: the proposal is closed."));
    } else {
      act(key, () => api.saveMyRules(bank, text, opened, scope),
        () => (scope ? `Your rules for ${scope} saved.` : "My rules saved."));
    }
  };

  // The bank's rules in one press, for whoever may accept them anyway (T46, 2026-12-30: a head of department proposed a
  // change to herself, then accepted it). A bank that asks for a colleague's yes keeps it as a proposal, and says so.
  const saveForAll = () => {
    if (!data || !unsavedKey("bank")) return;
    act("bank", async () => {
      const proposed = await api.saveBankRules(bank, draftOf("bank"), openedAs.bank ?? savedText(data, "bank"));
      if (!proposed.proposal) return proposed;
      return api.mergeBankRules(bank).catch(() => proposed);
    }, (r) => (r.proposal ? "Proposed: this bank wants somebody else's yes before it applies." : "Saved: everyone on the bank follows them now."));
  };

  // Ctrl+S saves the layer on screen; leaving with unsaved changes asks the browser to check first.
  const saveRef = useRef(save);
  useEffect(() => { saveRef.current = save; });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        if (!busy) saveRef.current();
      }
    };
    const onLeave = (e: BeforeUnloadEvent) => { if (dirty) e.preventDefault(); };
    window.addEventListener("keydown", onKey);
    window.addEventListener("beforeunload", onLeave);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("beforeunload", onLeave); };
  }, [tab, busy, dirty]);

  // Leaving the page with unsaved changes asks first (its tabs keep their drafts).
  const guard = useLeaveGuard(dirty);

  // The old Everyone tab's address: the assistants' own instructions are on Pipeline › Instructions now.
  if (params.get("layer") === "everyone") return <Navigate to={hrefFor("agents")} replace />;

  const tabUnsaved = (id: Tab) =>
    id === "bank" ? unsavedKey("bank") : Object.keys(drafts).some((k) => k.startsWith("mine") && unsavedKey(k));
  const editor = (label: string, id: string) => (
    <>
      <label className="sr-only" htmlFor={id}>{label}</label>
      <textarea id={id} className="textarea rules-text" rows={14} value={draftOf(key)} placeholder={PLACEHOLDER}
        disabled={busy === key} onChange={(e) => startDraft(key, e.target.value)} />
      {problem && problem.key === key ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem.text}</span></p> : null}
    </>
  );
  const discard = () => { setProblem(null); setDrafts((d) => without(d, key)); setOpenedAs((o) => without(o, key)); };
  const banks = data ? Object.keys(data.mine_by_bank) : [];

  return (
    <div className="page page--narrow stack-l">
      <BackLink to={hrefFor("questions", { bank })} label="Questions" />
      <div className="page-head">
        <div className="page-head__title">
          <h1 className="t-h1">Rules</h1>
          <p className="muted prose">What the assistants follow on top of their own instructions, in layers. Where two disagree,
            the lower one in your order wins; the assistant tells you the first time that happens. Each assistant's own
            instructions are under <Link to={hrefFor("agents")}>Instructions</Link>, where you can change any part for yourself.
            An issue's own rules are the issue and its plan, on the issue's page.</p>
        </div>
      </div>

      {failure ? <ErrorCard title="We couldn't read the rules." safe={<>{failure.detail}</>}
        actions={<Button size="sm" onClick={() => { setFailure(null); load(); }}>Try again</Button>} /> : null}
      {!data && !failure ? <SkeletonRows n={4} /> : null}

      {data ? <LayerOrder order={data.order} onSaved={(order) => setData((d) => (d ? { ...d, order } : d))} /> : null}

      <div className="tabs" role="tablist" aria-label="Layers of rules">
        {TABS.map((l) => (
          <button key={l.id} type="button" role="tab" className="tab" aria-selected={l.id === tab}
            onClick={() => { setProblem(null); setParams({ layer: l.id }, { replace: true }); }}>
            {l.label}
            {tabUnsaved(l.id) ? <span className="rules-tab__dot" aria-hidden="true" /> : null}
            {tabUnsaved(l.id) ? <span className="sr-only">, not saved</span> : null}
          </button>
        ))}
      </div>

      {data ? (
        <section className="card card--pad-l stack" role="tabpanel" aria-label={TABS.find((l) => l.id === tab)?.label}>
          {tab === "mine" ? (
            <>
              <div className="spread">
                <h2 className="t-h3">My rules</h2>
                <label className="row-s small">
                  <span className="muted">Where they apply</span>
                  <select className="select input--sm" aria-label="Where my rules apply" value={scope}
                    onChange={(e) => { setProblem(null); setScope(e.target.value); }}>
                    <option value="">In every bank</option>
                    {banks.map((b) => <option key={b} value={b}>In {b} only</option>)}
                  </select>
                </label>
              </div>
              <p className="hint">{scope
                ? <>Yours only, kept on this computer, used in {scope} only. The Planner, the AI author and the Coordinator follow them there.</>
                : <>Yours only, kept on this computer, used in every bank. The Guide, the Planner, the AI author and the Coordinator follow them.</>}</p>
              {editor(scope ? `My rules for ${scope}` : "My rules", scope ? "rules-mine-bank" : "rules-mine")}
              <div className="spread">
                <p className="hint">{unsavedKey(key) ? "Not saved yet." : draftOf(key) ? "Saved." : "No rules yet."}</p>
                <div className="btn-group">
                  {unsavedKey(key) ? <Button kind="quiet" disabled={busy === key} onClick={discard}>Discard changes</Button> : null}
                  <Button kind="primary" disabled={!unsavedKey(key)} loading={busy === key} loadingLabel="Saving…" onClick={save}>Save</Button>
                </div>
              </div>
            </>
          ) : null}

          {tab === "bank" ? (
            <>
              <div className="stack-s">
                <h2 className="t-h3">{bank}'s rules</h2>
                <p className="hint"><b>A file shared with everyone working on {bank}.</b> <b>Save for everyone</b> puts your
                  change in use now; <b>Propose the change</b> lets a colleague read it first, and until it is accepted the
                  assistants follow the rules in use. The Planner, the AI author and the Coordinator follow them in this bank.</p>
              </div>
              {data.proposal_problem ? <p className="hint"><Icon name="info" /> We couldn't ask GitHub about proposals, so one you
                have open isn't shown. <span className="muted small">{data.proposal_problem}</span></p> : null}
              {data.proposal ? (
                <div className="card stack-s rules-proposal">
                  <div className="spread">
                    <span className="row-s"><Badge tone="warning">Waiting for review</Badge> Your proposal
                      <OnGitHub url={data.proposal.url} number={data.proposal.number} /></span>
                    <div className="btn-group">
                      <Button size="sm" disabled={!!busy} onClick={() => act("bank", () => api.mergeBankRules(bank), () => "Accepted: everyone on the bank follows them now.")}>Accept the change</Button>
                      <Button size="sm" kind="quiet" disabled={!!busy} onClick={() => act("bank", () => api.withdrawBankRules(bank), () => "Proposal withdrawn.")}>Withdraw</Button>
                    </div>
                  </div>
                  <details>
                    <summary className="small">In use now</summary>
                    <pre className="rules-in-use small">{data.bank || "(none)"}</pre>
                  </details>
                </div>
              ) : null}
              {editor(`${bank}'s rules`, "rules-bank")}
              <div className="spread">
                <p className="hint">{unsavedKey("bank") ? "Not proposed yet." : data.proposal ? "Proposed." : draftOf("bank") ? "In use." : "No rules yet."}</p>
                <div className="btn-group">
                  {unsavedKey("bank") ? <Button kind="quiet" disabled={busy === "bank"} onClick={discard}>Discard changes</Button> : null}
                  <Button disabled={!unsavedKey("bank") || !!busy} onClick={save}>
                    {data.proposal ? "Update the proposal" : "Propose the change"}</Button>
                  <Button kind="primary" disabled={!unsavedKey("bank")} loading={busy === "bank"} loadingLabel="Saving…" onClick={saveForAll}>Save for everyone</Button>
                </div>
              </div>
            </>
          ) : null}

        </section>
      ) : null}
      <LeaveDialog guard={guard} />
    </div>
  );
}

const LAYER_NAMES: Record<RuleLayer, string> = {
  bank: "This bank's rules",
  mine: "My rules, in every bank",
  mine_bank: "My rules for this bank",
};

/*
 * The person's order of the layers (agents/rules.py read_rules_order): drag a row, or use Up and
 * Down. The assistants' own instructions always come first and the request last.
 */
function LayerOrder({ order, onSaved }: { order: RuleLayer[]; onSaved: (order: RuleLayer[]) => void }) {
  const show = useToast();
  const [dragging, setDragging] = useState<number | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const move = (from: number, to: number) => {
    if (to < 0 || to >= order.length || from === to) return;
    const next = [...order];
    const [layer] = next.splice(from, 1);
    next.splice(to, 0, layer);
    onSaved(next);
    api.saveRulesOrder(next).then(() => { setProblem(null); show("Order saved. The next message follows it.", true); },
      (e: ApiError) => { onSaved(order); setProblem(e.detail); });
  };
  return (
    <section className="card stack-s" aria-labelledby="order-h">
      <h2 className="t-h3" id="order-h">Which wins</h2>
      <p className="hint">Read top to bottom; where two disagree, the lower one wins. Drag a layer, or use Up and Down.</p>
      <ol className="rules-order">
        <li className="rules-order__fixed muted small">The assistants' own instructions</li>
        {order.map((layer, i) => (
          <li key={layer} className={["rules-order__row", dragging === i ? "is-dragging" : ""].join(" ")} draggable
            onDragStart={(e: DragEvent) => { setDragging(i); e.dataTransfer.effectAllowed = "move"; }}
            onDragOver={(e: DragEvent) => e.preventDefault()}
            onDrop={(e: DragEvent) => { e.preventDefault(); if (dragging !== null) move(dragging, i); setDragging(null); }}
            onDragEnd={() => setDragging(null)}>
            <span className="rules-order__grip" aria-hidden="true">⋮⋮</span>
            <span className="grow">{LAYER_NAMES[layer]}</span>
            <Button size="sm" kind="quiet" label={`Move ${LAYER_NAMES[layer]} up`} disabled={i === 0} onClick={() => move(i, i - 1)}>Up</Button>
            <Button size="sm" kind="quiet" label={`Move ${LAYER_NAMES[layer]} down`} disabled={i === order.length - 1} onClick={() => move(i, i + 1)}>Down</Button>
          </li>
        ))}
        <li className="rules-order__fixed muted small">This issue: its plan</li>
      </ol>
      {problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
    </section>
  );
}
