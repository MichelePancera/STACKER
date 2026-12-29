/*
 * The plan editor (issue #6 part B; design agreed with Michele 2026-10-13): a question's
 * plan as folding sections, one per heading the Planner writes, each under plain words,
 * with its own Undo and Back to last save, and Save.
 *
 *   /banks/<bank>/plan/<path>            → the plan on the question's one draft, else in the bank
 *   /banks/<bank>/plan/<path>?branch=<b> → the plan on that draft
 *
 * WHAT THE PLAN IS: one file of the question (webapp/server/plan_routes.py). On a draft
 * it is the working plan the Planner writes and the person edits; in the bank it is the
 * question's description. A save on the bank's version makes a draft, as Save draft does
 * in the hand editor.
 *
 * FOLLOWING THE PLANNER: the chat's transcript (chat/useChat.ts) carries a "plan_saved"
 * record whenever the Planner writes the plan. With nothing unsaved here, the page reads
 * the plan again; with unsaved edits, it asks: Keep mine (saved over the Planner's) or
 * Take the Planner's. The Planner sees a hand save with the person's next message (its
 * resync, agents/planning_session.py): the page only says so.
 *
 * Nothing runs or is billed here: Save is one commit.
 *
 * WHAT'S NEXT (docs/ui_restructure.md 4.2, the states in next/plan.json): a question with no
 * plan offers Plan it with the AI; a plan on a draft, Build it with the AI (a Planner on the
 * draft, which builds it when you say so), and after a save the same in a Next bar; a Planner
 * already working on the draft in this chat is gone back to, never started twice. Each starts
 * a Planner, so each is offered only with an AI key. Done is the back link: to the page you
 * came from (the question, its draft, the conversation), else the question.
 */
import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router";
import { ApiError, planApi, type PlanSection, type PlanView } from "../api";
import { draftHref, fallbackTitle, forgetBankListing, planHref, questionHref, useBankQuestions } from "../bankData";
import { CarryOnButton, useAiReady } from "../chat/aiParts";
import { isLive } from "../chat/conversation";
import { NextSteps } from "../components/NextSteps";
import { Badge, Button, Dialog, EmptyState, ErrorCard, Icon, useToast } from "../components/ui";
import { useChat, useScreen } from "../chat/useChat";
import { labelFor, stepsBackTo, useCameFrom } from "../shell/backTrail";
import { useLeaveGuard } from "../shell/leaveGuard";
import { hrefFor } from "../shell/pages";
import { BroughtBackLine } from "../editor/BroughtBack";
import { useKeptEdits } from "../editor/keptEdits";
import { editReducer, isChanged, type Box, type EditAction } from "../editor/editState";
import { EditorSection } from "../editor/EditorSection";
import { ProseBox } from "../editor/fields";
import { APP_NAME } from "../shell/appName";

/* A box's label is the section's place in the plan: headings can repeat, places can't. */
const labelOf = (i: number) => String(i);
const boxesFrom = (sections: PlanSection[]) => sections.map((s, i) => ({ label: labelOf(i), body: s.body }));
/* Two plans with the same headings in the same order: a save can keep each box's history. */
const sameShape = (a: PlanSection[], b: PlanSection[]) => a.length === b.length && a.every((s, i) => s.head === b[i].head);
/* "REFERENCE POINTERS (optional): " -> "optional": the Planner's note on a heading, if any. */
const noteOf = (head: string) => /\(([^)]*)\)/.exec(head)?.[1] ?? "";
/* A section's first line, for its folded row. */
const firstLine = (body: string) => {
  const line = body.split("\n").find((l) => l.trim())?.trim() ?? "";
  return line.length > 90 ? `${line.slice(0, 88)}…` : line || "empty";
};

/* A plan that changed elsewhere while this page had unsaved edits: the words, and the plan as it is now. */
interface Conflict { message: string; current: PlanView | null }

export function PlanPage() {
  const params = useParams();
  const bank = params.bank ?? "";
  const path = params["*"] ?? "";
  const [search] = useSearchParams();
  const asked = search.get("branch");
  const navigate = useNavigate();
  const toast = useToast();
  const chat = useChat();
  const { listing } = useBankQuestions(bank);
  const item = listing?.questions.find((q) => q.path === path) ?? null;
  const title = item?.title || fallbackTitle(path);

  // --- The plan as last read or saved, and the boxes being edited.
  const [shown, setView] = useState<PlanView | null>(null);
  // What was read for another question stays on screen only until this one's arrives.
  const view = shown && shown.path === path ? shown : null;
  const [loadError, setLoadError] = useState<ApiError | null>(null);
  const [boxes, reactDispatch] = useReducer(editReducer, [] as Box[]);
  const boxesNow = useRef<Box[]>([]);
  // What the last save said: `real` when it saved something (a Next bar), else a line ("Nothing to save").
  const [saved, setSaved] = useState<{ text: string; real: boolean; plannerSees: boolean } | null>(null);
  const dispatch = useCallback((action: EditAction) => {
    boxesNow.current = editReducer(boxesNow.current, action); // the reducer is pure: same result as React's
    reactDispatch(action);
    if (action.type !== "load" && action.type !== "saved") setSaved(null); // a new edit makes the last "Saved." old news
  }, []);
  // What was typed here and never saved, kept on this computer (editor/keptEdits.ts).
  // By its headings too: the boxes go by place, and another shape would put a text under another heading.
  const keptId = view ? `${bank}|plan|${path}|${asked ?? ""}|${view.sections.map((s) => s.head).join("/")}` : "";
  const kept = useKeptEdits(keptId, boxes);
  const { bringBack } = kept;
  useEffect(() => { if (keptId) bringBack(boxesNow.current, dispatch); }, [keptId, bringBack, dispatch]);
  const show = useCallback((v: PlanView) => {
    setView(v);
    dispatch({ type: "load", sections: boxesFrom(v.sections) });
  }, [dispatch]);
  const read = useCallback(() => planApi.get(bank, path, asked), [bank, path, asked]);
  useEffect(() => {
    let live = true;
    read().then((v) => { if (live) { show(v); setLoadError(null); } }, (e: ApiError) => { if (live) setLoadError(e); });
    return () => { live = false; };
  }, [read, show]);

  const changes = boxes.filter(isChanged).length;
  const dirty = changes > 0;
  useScreen({ page: "plan", bank_name: bank, relative_path: path || undefined, title, unsaved: dirty });
  // Any way out with unsaved changes asks first (shell/leaveGuard.tsx), read from the boxes at the move.
  const guard = useLeaveGuard(() => boxesNow.current.some(isChanged));
  useEffect(() => { document.title = `Plan: ${title} · ${APP_NAME}`; }, [title]);

  // --- Save.
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [conflict, setConflict] = useState<Conflict | null>(null);
  // Each box's text and its section's heading, as the server takes them.
  const sectionsToSend = useCallback((shape: PlanSection[]) =>
    shape.map((s, i) => ({ head: s.head, body: boxesNow.current.find((b) => b.label === labelOf(i))?.body ?? s.body })), []);

  const save = async (over?: PlanView, then?: () => void) => {
    const on = over ?? view;
    if (!view || !on) return;
    setBusy(true);
    setFailure(null);
    const sent = sectionsToSend(view.sections);
    try {
      const r = await planApi.save(bank, path, on.branch, on.base, sent, chat.conversation?.id ?? null);
      setConflict(null);
      kept.forget();
      const stored = boxesFrom(r.sections);
      if (sameShape(view.sections, r.sections)) {
        dispatch({ type: "saved", sent: sent.map((s, i) => ({ label: labelOf(i), body: s.body })), stored });
        setView(r);
      } else {
        show(r); // a heading typed into a box made a new section: the plan is read as it now is
      }
      setSaved(r.message ? { text: r.message, real: false, plannerSees: false } : { text: "", real: true, plannerSees: !!r.planner_sees });
      if (r.branch && r.branch !== on.branch) {
        // The bank's version was edited: the save made a draft, and the page follows it.
        forgetBankListing(bank);
        toast("Saved as a draft of this question.", true);
        guard.letGo();
        navigate(planHref(bank, path, r.branch), { replace: true });
      }
      then?.();
    } catch (e) {
      const error = e instanceof ApiError ? e : new ApiError(0, String(e));
      const current = (error.data as { current?: PlanView } | undefined)?.current;
      if (error.status === 409 && current) setConflict({ message: error.detail, current });
      else setFailure(error);
    } finally {
      setBusy(false);
    }
  };

  // --- Following the Planner: its newest save of this plan, from the chat's transcript.
  const plannerSave = useMemo(() => {
    let newest: string | null = null;
    for (const group of chat.transcript) {
      for (const e of group.events) {
        const d = e.details ?? {};
        if (e.event === "plan_saved" && e.agent === "planner" && d.relative_path === path
          && (!view?.branch || d.branch_name === view.branch)) newest = `${group.sitting}:${e.seq}`;
      }
    }
    return newest;
  }, [chat.transcript, path, view?.branch]);
  // The Planner's saves made before the page opened are already in what it read.
  const seen = useRef<string | null | undefined>(undefined);
  const dirtyNow = useRef(dirty);
  useEffect(() => { dirtyNow.current = dirty; }, [dirty]);
  // The version the page holds: a Planner save it already has (read or saved over since) is no news.
  const baseNow = useRef<string | null>(null);
  useEffect(() => { baseNow.current = view?.base ?? null; }, [view?.base]);
  const opened = !!view;
  useEffect(() => {
    if (!opened) return;
    if (seen.current === undefined) { seen.current = plannerSave; return; }
    if (!plannerSave || plannerSave === seen.current) return;
    seen.current = plannerSave;
    let live = true;
    read().then((now) => {
      if (!live) return;
      if (!dirtyNow.current) { show(now); setSaved(null); return; }
      if (now.base === baseNow.current) return; // a late record of a save the page already has
      setConflict({ message: "The Planner changed the plan while you were editing.", current: now });
    }, () => undefined);
    return () => { live = false; };
  }, [plannerSave, opened, read, show]);

  // Ctrl+S saves; leaving with unsaved changes asks the browser to check first.
  const saveRef = useRef(save);
  useEffect(() => { saveRef.current = save; });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); if (dirty && !busy) saveRef.current(); }
    };
    const onLeave = (e: BeforeUnloadEvent) => { if (dirty) e.preventDefault(); };
    window.addEventListener("keydown", onKey);
    window.addEventListener("beforeunload", onLeave);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("beforeunload", onLeave); };
  }, [dirty, busy]);

  const [open, setOpen] = useState<Record<string, boolean>>({});
  // Done is the back link: the page you came from, else the question (its draft, when the plan is a draft's).
  const from = useCameFrom();
  const parent = view?.branch ? draftHref(bank, path) : item ? questionHref(bank, path) : hrefFor("questions", { bank });
  const backTo = from?.path ?? parent;
  const back = () => {
    const steps = from ? stepsBackTo(from) : null;
    if (steps != null) navigate(steps); else navigate(backTo);
  };

  // What's next, besides Save. A Planner in this tab's chat working on this draft: its page.
  const aiReady = useAiReady();
  const live = chat.sitting && isLive(chat.sitting.state) ? chat.sitting : null;
  const plannerPage = live && view?.branch && live.state?.conversation.question.branch_name === view.branch
    ? hrefFor("conversation", { bank, sitting: live.id }) : null;

  if (loadError) {
    return (
      <div className="page">
        <ErrorCard title={loadError.status === 404 ? "There is no such plan to open." : "We couldn't open the plan."}
          safe={<>{loadError.detail} Nothing was changed.</>}
          actions={<Button onClick={back}>Back</Button>} />
      </div>
    );
  }
  if (!view) {
    return <div className="page"><p className="row-s muted" role="status"><span className="spinner" aria-hidden="true" />Opening the plan…</p></div>;
  }

  const onDraft = !!view.branch;
  // Starting a Planner here: on the draft (Carry on), or for the bank's version, New question in its change mode.
  const startOnDraft = (verb: "plan_with_ai" | "build_with_ai") =>
    aiReady && onDraft ? <CarryOnButton bank={bank} branch={view.branch!} path={path} verb={verb} /> : false;
  const changeHref = aiReady && !onDraft && item ? hrefFor("new_question", { bank }, { change: path }) : false;
  // The head's steps, when nothing is being edited or was just saved.
  const quiet = !dirty && !conflict && !saved && !failure;
  const headState = !quiet ? null : plannerPage ? "planner_on_it"
    : !view.sections.length ? "none" : onDraft ? "on_draft" : severalDraftsOf(view) ? null : "in_bank";
  const headSteps = headState ? (
    <NextSteps page="plan" state={headState} params={{ bank, path }}
      on={{
        plan_with_ai: onDraft ? startOnDraft("plan_with_ai") : changeHref,
        build_with_ai: startOnDraft("build_with_ai"),
        change_with_ai: changeHref,
        carry_on_with_ai: plannerPage ?? false,
        back: backTo,
      }} />
  ) : null;
  // After a save: the Next bar (Build it with the AI, or back to the Planner that sees it).
  const savedSteps = saved?.real && onDraft ? (
    <NextSteps page="plan" state={saved.plannerSees ? "saved_planner_sees" : "saved"} params={{ bank, path }}
      on={{ build_with_ai: plannerPage ? false : startOnDraft("build_with_ai"), carry_on_with_ai: plannerPage ?? false }} />
  ) : null;
  // The bank's plan shown while the question has several drafts: a save there is refused, so the page offers each draft's plan.
  const severalDrafts = (view.drafts?.length ?? 0) > 1;
  const badge = dirty ? <Badge tone="unsaved">Your edit · not saved yet</Badge>
    : onDraft ? <Badge tone="draft">On the draft · not in your bank yet</Badge>
      : <Badge tone="success">In your bank</Badge>;

  return (
    <div className="page editor-page plan-page">
      <div className="editor-head">
        <div className="editor-head__row">
          <div className="row">
            <a className="back-link" href={backTo} aria-label={`Done: back to ${labelFor(backTo)}`}
              onClick={(e) => { e.preventDefault(); back(); }}>
              <Icon name="chev-left" />Done
            </a>
            <h1 className="t-h2">{title}</h1>
            <span className="eyebrow">Plan</span>
            {badge}
          </div>
        </div>
        {view.sections.length ? (
          <div className="editor-head__row">
            <div className="row-s">
              {dirty ? <>
                <span className="muted small">{changes === 1 ? "1 section changed since the last save" : `${changes} sections changed since the last save`}</span>
                <Button kind="quiet" size="sm" onClick={() => dispatch({ type: "restoreAll" })}>All back to last save</Button>
              </> : saved && !saved.real ? (
                <span className="plan-saved small" role="status"><Icon name="check" />{saved.text}</span>
              ) : !onDraft && severalDrafts ? (
                <span className="row-s muted small">
                  This question has several drafts: open the plan of the one you mean.
                  {view.drafts!.map((d, i) => (
                    <Button key={d} kind="quiet" size="sm" to={planHref(bank, path, d)} label={`The plan on draft ${i + 1} (${d})`}>
                      Draft {i + 1}
                    </Button>
                  ))}
                </span>
              ) : !onDraft && view.here ? (
                // The bank has no description: this one is on this computer only (2026-11-29). Save, even unchanged, puts it in a draft.
                <span className="muted small">{view.here} Save puts it in a draft of this question, to add to your bank.</span>
              ) : !onDraft ? (
                <span className="muted small">Saving makes a draft of this question: your bank keeps its version until the draft is added.</span>
              ) : null}
            </div>
            <div className="btn-group">
              <Button size="sm" kind={dirty || (!onDraft && view.here) ? "primary" : "secondary"} loading={busy} loadingLabel="Saving…"
                disabled={!dirty && !(!onDraft && view.here)} onClick={() => save()}>Save</Button>
            </div>
          </div>
        ) : null}
        {conflict ? (
          <div className="banner banner--warning" role="alert">
            <Icon name="alert" />
            <div className="banner__text">{conflict.message} Your changes are still in the boxes.</div>
            <div className="btn-group">
              <Button size="sm" disabled={!conflict.current || busy} loading={busy} loadingLabel="Saving…"
                onClick={() => save(conflict.current!)}>Keep mine</Button>
              <Button size="sm" disabled={!conflict.current || busy}
                onClick={() => { show(conflict.current!); setConflict(null); setSaved(null); }}>Take the Planner's</Button>
            </div>
          </div>
        ) : null}
        {kept.back && dirty ? <BroughtBackLine at={kept.back.at} clashes={kept.back.clashes} names={Object.fromEntries(view.sections.map((s, i) => [labelOf(i), `“${s.head}”`]))}
          onThrowAway={() => { dispatch({ type: "restoreAll" }); kept.forget(); }} /> : null}
        {failure ? (
          <ErrorCard title="We couldn't save the plan." safe={<>{failure.detail} Your changes are still in the boxes; nothing was lost.</>}
            actions={<Button size="sm" onClick={() => setFailure(null)}>OK</Button>} />
        ) : null}
        {savedSteps}
        {headSteps}
      </div>

      {view.sections.length ? (
        <div className="editor editor--solo">
          <div className="editor__form">
            <div className="ed-sections">
              {view.sections.map((s, i) => {
                const b = boxes.find((x) => x.label === labelOf(i));
                if (!b) return null;
                const key = labelOf(i);
                return (
                  <EditorSection key={key} id={`plan-${i}`} name={s.label} hint={firstLine(b.body)} summary={noteOf(s.head)}
                    open={!!open[key]} onToggle={(o) => setOpen((all) => ({ ...all, [key]: o }))} boxes={[b]} dispatch={dispatch}>
                    <ProseBox value={b.body} label={s.label} minRows={2}
                      onType={(body) => dispatch({ type: "type", label: key, body })}
                      onLeave={(before) => dispatch({ type: "record", label: key, before })} />
                  </EditorSection>
                );
              })}
            </div>
          </div>
        </div>
      ) : (
        // No plan: said in the head; the page says what one is, so it doesn't look as if it failed to
        // load (a cold reviewer, 2026-10-31: "feels like something didn't load").
        <EmptyState title="What a plan is"
          text={<>A plan says in words what a question is for, how it is built, what changes between students, how
            answers are marked and what students are told. The AI writes one before it builds a question, so a question
            written by hand has none. Nothing is missing: a plan only matters when the AI works on the question.</>} />
      )}

      {guard.asking ? (
        <Dialog title={changes === 1 ? "You have 1 unsaved change" : `You have ${changes} unsaved changes`} onClose={guard.stay}
          foot={<>
            <Button kind="quiet" onClick={() => { dispatch({ type: "restoreAll" }); kept.forget(); guard.leave(); }}>Throw them away</Button>
            <Button onClick={guard.stay}>Keep editing</Button>
            <Button kind="primary" loading={busy} loadingLabel="Saving…" onClick={() => save(undefined, guard.leave)}>Save</Button>
          </>}>
          <p>They're only in this page until you save them.</p>
        </Dialog>
      ) : null}
    </div>
  );
}

/* The bank's plan shown while the question has several drafts: the page offers each draft's plan instead. */
function severalDraftsOf(view: PlanView): boolean {
  return (view.drafts?.length ?? 0) > 1;
}
