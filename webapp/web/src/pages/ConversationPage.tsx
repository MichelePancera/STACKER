/*
 * Writing with the AI: a question being written with the AI author (mockup screens/ai.js:
 * plan, build, review): its name, its road (Plan → Build → Review → In your bank), the plan,
 * the draft as a student sees it once it passes STACK's tests, and the Planner's panel beside it.
 *
 *   /banks/<bank>/ai/<sitting>
 *
 * The address names the sitting (a job on the server, plan 5.1), so a reload, or the
 * same address in another tab, attaches to the same sitting.
 *
 * The chat beside it is the tab's chat (issue #6), drawn here in the page's column through
 * <Keep id="chat"> instead of on the right of the page: the same panel, still loaded, with
 * the earlier sittings of the conversation above this one. Opened in a tab whose chat holds
 * another conversation (a fresh tab, an old address), the tab's chat follows this one's
 * conversation when nothing runs in it (walk S1 #1); otherwise, or when the sitting is in no
 * conversation, it gets a panel of its own, for that sitting only.
 *
 * WHAT'S NEXT (docs/ui_restructure.md 4.2, the states in next/conversation.json; stateOf below
 * works out which one the page is in): while the Planner reads, the page says so; when it asks
 * you something, the page says to answer in the chat beside it and puts the cursor there; when
 * the plan is ready, Build it is on the plan card (the chat's own Build it steps aside); the
 * review is decided in the chat column (Add to bank, its one filled button); once it is over, a
 * Next bar: Download for Moodle after Add to bank, Carry on with the AI after Keep or a stop.
 * When the Planner finds similar questions in the banks, they show as cards above the plan
 * (chat/SimilarQuestions.tsx) and the page waits for a choice (similar_choice); a card's question
 * shows in the page's own preview, in the draft's place, until Back to the draft.
 * The title is the question's name ("Changing: …" on a change), never its file's name, and the
 * line under it says truly where it began (New question, an issue, a draft, the chat).
 */
import { CHAT_WIDTH, ResizeHandle, SIDE_CHAT_WIDTH } from "../components/ResizeHandle";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, ApiError, chatApi, planApi, type EventItem, type PlanView, type Prepared, type SittingState } from "../api";
import { forgetBankListing, planHref, useBankQuestions, useBanks } from "../bankData";
import { useChat, useHostChat, useScreen } from "../chat/useChat";
import { ChatDock } from "../chat/ChatDock";
import { ChatAwayLine, CHAT_ID, focusChatWindow, focusWhenDrawn, useChatWindow } from "../chat/chatWindow";
import { ChatPanel, Prose, ReviewOnPage } from "../chat/ChatPanel";
import { useFollowAgentNavigation } from "../shell/agentNavigation";
import { BuildItButton, CarryOnButton, useAiReady } from "../chat/aiParts";
import { isLive, useConversation, type ConversationData } from "../chat/conversation";
import { nameFromPath, originOf, similarOf, type Origin, type SimilarSet } from "../chat/transcript";
import { SimilarQuestions } from "../chat/SimilarQuestions";
import { NextSteps } from "../components/NextSteps";
import { useDrafts } from "../work/workData";
import { useBankBatches } from "../work/todo";
import { titleWords } from "../work/batchParts";
import { BatchSwitcher, useBatchView } from "../work/BatchSwitcher";
import { BackLink, Badge, Button, ErrorCard, Road, type RoadEnd } from "../components/ui";
import { MoodleDownload } from "../moodle/MoodleDownload";
import { SharingToggle } from "../work/sharing";
import { usePreparedRecord } from "../preview/usePreparedRecord";
import { useBuildTimes } from "../work/HowFar";
import { LiveBoard } from "../work/LiveBoard";
import { useLiveWorkShown, useWork } from "../work/liveWorkState";
import { Guarded } from "../shell/Broken";
import { StudentPreview } from "../preview/StudentPreview";
import { Keep } from "../shell/Keep";
import { hrefFor } from "../shell/pages";
import { PreviewPlace, setPreviewHidden } from "../preview/previewPlace";
import { APP_NAME } from "../shell/appName";
import { verbLabel } from "../components/nextActions";

const ROAD_STEP: Record<string, string> = { planning: "plan", building: "build", review: "review", finishing: "review" };

/* The states that end something: a Next bar instead of steps in the head. */
const ENDINGS = new Set(["added", "kept", "stopped", "crashed", "discarded"]);

/*
 * Which of next/conversation.json's states the page is in, from the sitting's state (null:
 * nothing to say yet). `added`: the conversation put the question in the bank.
 */
function stateOf(state: SittingState | null, events: EventItem[], added: boolean, similar: SimilarSet | null): string | null {
  if (!state) return null;
  if (added) return "added";
  const conv = state.conversation;
  if (state.state === "created") return "starting";
  if (!isLive(state)) {
    const outcome = conv.outcome ?? "";
    if (outcome === "paused") return "kept";
    if (outcome.startsWith("abandoned")) return "discarded";
    return state.state === "crashed" ? "crashed" : "stopped";
  }
  if (state.first_reply_pending) return "starting";
  const waiting = state.state === "waiting_for_user";
  const alone = !!conv.goes_on;
  if (waiting && state.prompt_kind === "build_pause") return "build_pause";
  switch (conv.phase) {
    case "building": return conv.works ? (alone ? "making_fix" : "building_again") : alone ? "making_build" : "building";
    case "review":
      if (conv.on_its_own) return "making_fix"; // about to be sent, in a few seconds
      // The answers to confirm are on the card as soon as the review opens, while the Planner is
      // still writing its review; they can be confirmed already (the server takes a mark then), only
      // Add to bank waits for the Planner's turn to end (polish of 2026-10-30: the page said only
      // "looking at the draft" beside a card asking for an answer).
      if (!waiting) return (conv.review?.observations ?? []).some((o) => !o.verdict) ? "review_reading_answers"
        : conv.review?.build_passed === false ? "review_failed" : "review_reading";
      // One rule with the chat's card (ChatPanel's ReviewDecisions): an answer without a verdict is
      // left to confirm; a "No" asks for changes (the walk round of 2026-10-30: after No the page
      // said "add it to your bank" while Add to bank refused).
      if ((conv.review?.observations ?? []).some((o) => !o.verdict)) return "review";
      if ((conv.review?.observations ?? []).some((o) => o.verdict === "bug")) return "review_fix";
      // Its Planner would change something first: never "add it to your bank" beside "Suggested decision: REJECT" (2026-12-28).
      return conv.review?.planner_says === "objects" ? "review_objects" : "review_clear";
    case "finishing": return "finishing";
    case "planning":
      if (alone && !waiting) return "making_plan";
      if (!waiting) return events.some((e) => e.event === "message" && e.agent === "planner") ? "planner_thinking" : "planner_reading";
      // Similar questions on the page wait for a choice: that comes first, even over a ready plan.
      if (similar && !similar.settled) return "similar_choice";
      return conv.ready_to_build ? "plan_ready" : "planning_your_turn";
    default:
      return null; // the Concierge's part of a conversation: its own page says nothing about it
  }
}

/* Stops the review; the page opens the draft once it has stopped (`taking`): until then the server keeps the draft for the review. */
function TakeItNow({ conversation, taking, setTaking, noted }: { conversation: ConversationData; taking: boolean; setTaking: (on: boolean) => void; noted: boolean }) {
  const [problem, setProblem] = useState("");
  const take = async () => {
    setTaking(true);
    setProblem("");
    const refused = await conversation.send({ type: "stop" });
    if (refused) { setTaking(false); setProblem(refused); }
  };
  return (
    <>
      <Button onClick={take} loading={taking} loadingLabel="Stopping…"
        title="Stops the assistants: nothing more is billed. The question opens as a draft, to edit or add to your bank">{verbLabel("take_it_now")}</Button>
      {noted && !taking ? <span className="muted small">Your last note isn't in this draft yet.</span> : null}
      {problem ? <span className="field-error small" role="alert">{problem}</span> : null}
    </>
  );
}

/* "1 answer", "2 answers": the review's answers still to confirm. */
function answersLeft(state: SittingState | null): string {
  const n = (state?.conversation.review?.observations ?? []).filter((o) => !o.verdict).length;
  return `${n} answer${n === 1 ? "" : "s"}`;
}

/* Where it began, in words, for the line under the title ("From New question", "For issue #12", a batch's). */
function OriginLine({ origin, bank }: { origin: Origin & { batch?: number }; bank: string }) {
  if (origin.batch) return <>In the batch for <Link to={hrefFor("batch", { bank, number: origin.batch })}>issue #{origin.batch}</Link></>;
  if (origin.issue) return <>For <Link to={hrefFor("request", { bank, number: origin.issue })}>issue #{origin.issue}</Link></>;
  switch (origin.how) {
    case "new": return <>From New question</>;
    case "change": return <>Changing a question in your bank</>;
    case "draft": return <>Carried on from its draft</>;
    default: return <>Started in the chat</>;
  }
}

export function ConversationPage() {
  const params = useParams();
  const bank = params.bank ?? "";
  const sittingId = params.sitting ?? "";
  const chat = useChat();
  const { banks } = useBanks();
  const { listing } = useBankQuestions(bank);
  const aiReady = useAiReady();
  // The chat's live sitting when it is this one; otherwise this page reads the sitting itself.
  const streamed = chat.sitting?.id === sittingId ? chat.sitting : null;
  const own = useConversation(streamed || !chat.ready ? null : sittingId);
  // When the chat lets go of it (it ended), what it last streamed shows until this page's own read has it: no blink.
  const [lastStreamed, setLastStreamed] = useState<ConversationData | null>(null);
  if (streamed && streamed !== lastStreamed) setLastStreamed(streamed);
  const held = lastStreamed?.id === sittingId ? lastStreamed : null;
  const ownCaughtUp = !!own?.state && own.events.length >= (held?.events.length ?? 0);
  const ours = streamed ?? (ownCaughtUp || !held ? own : held);
  const inChat = !!chat.conversation?.sittings.some((s) => s.id === sittingId) || !!streamed;
  useFollowConversation(sittingId, inChat);
  // This conversation's show_page, when it isn't the tab's chat (the shell follows that one).
  useFollowAgentNavigation(inChat ? null : ours ?? null);
  const state = ours?.state ?? null;
  const conv = state?.conversation;
  const path = conv?.question.relative_path ?? "";
  const branch = conv?.question.branch_name ?? null;
  const added = !!conv?.added;
  const events = ours?.events;
  const told = useMemo(() => originOf(events ?? []), [events]);
  // Where it came from, from the bank's own records, not only the first message (the walk round of
  // 2026-10-30: a batch's question never named its batch, and one from an issue read "Carried on from
  // its draft" until the first message came): the batch whose draft this is, else the draft's issue.
  const drafts = useDrafts(bank);
  const batches = useBankBatches(bank);
  const ofBatch = batches?.find((b) => (b.sittings ?? []).includes(sittingId) || (!!branch && (b.branches ?? []).includes(branch)));
  // The batch itself, for this question's place in it (Q3) and the way to the others.
  const batch = useBatchView(bank, ofBatch?.issue);
  const inBatch = batch?.questions.find((q) => q.sitting === sittingId || (!!branch && q.branch === branch));
  const draftIssue = branch ? drafts.data?.drafts.find((d) => d.branch === branch)?.requests[0]?.number : undefined;
  const origin = useMemo(() => (ofBatch ? { ...told, issue: undefined, batch: ofBatch.issue }
    : { ...told, issue: told.issue ?? draftIssue }), [told, ofBatch, draftIssue]);

  // The newest draft on the transcript (a build that passed, or a hand edit). Before there is one,
  // the question as the Planner opened it, when it had one (a change: the bank's version; a draft
  // carried on: the draft as it was).
  const draftSeq = [...(events ?? [])].reverse()
    .find((e) => e.has_xml && ["draft_ready", "human_edit", "added_to_bank"].includes(e.event ?? ""))?.seq ?? null;
  const openedSeq = (events ?? []).find((e) => e.has_xml && e.event === "question_preview" && e.agent === "planner")?.seq ?? null;
  // Before the first draft passes: the question's text with its values, a few seconds into the build (agents/first_look.py).
  const lookSeq = draftSeq !== null ? null : [...(events ?? [])].reverse().find((e) => e.has_xml && e.event === "first_look")?.seq ?? null;
  const previewSeq = draftSeq ?? lookSeq ?? openedSeq;
  const preview = usePreparedRecord(sittingId, previewSeq);
  const work = useWork(ours ?? null);
  const panel = useLiveWorkShown(inChat ? ours ?? null : null);
  const onPanel = panel === "question" || (panel === "work" && draftSeq === null);
  // Similar questions the Planner found in the banks (chat/SimilarQuestions.tsx), and the one whose
  // question the page's preview shows instead of the draft (See the question), if any.
  const similar = useMemo(() => similarOf(events ?? []), [events]);
  const [lookingAt, setLookingAt] = useState<{ set: number; id: string } | null>(null);
  // A new draft takes the preview back: it is what the person came to see.
  const [draftSeen, setDraftSeen] = useState(draftSeq);
  if (draftSeq !== draftSeen) { setDraftSeen(draftSeq); setLookingAt(null); }
  const looked = similar && lookingAt?.set === similar.seq
    ? similar.candidates.find((c) => c.id === lookingAt.id && c.xml) ?? null : null;
  const lookedPreview = usePreparedXml(looked?.xml ?? "");
  const previewRef = useRef<HTMLDivElement>(null);
  const look = (id: string | null) => {
    setLookingAt(id && similar ? { set: similar.seq, id } : null);
    if (!id) return;
    setPreviewHidden(false); // a hidden preview would make See the question do nothing
    window.setTimeout(() => previewRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 0);
  };

  // Its name: the draft's, else the bank's (a change), else none yet. A change reads "Changing: …".
  const inBank = listing?.questions.find((q) => q.path === path) ?? null;
  const changing = !added && (!!conv?.question?.change || origin.how === "change"
    || (origin.how === "draft" && !!inBank));
  const name = (lookSeq === null ? preview.prepared?.title : "") || inBank?.title || conv?.name || "";
  const named = name || (path ? nameFromPath(path) : "");
  // In a batch, the title it was asked for under, from the start: "Q3. How many real solutions" (2026-12-28:
  // the page said "New question" while planning, then a name made from the file's).
  const heading = inBatch ? `Q${inBatch.position}. ${titleWords(inBatch.title)}`
    : changing ? `Changing: ${named}` : added ? named : name || "New question";

  useScreen({ page: "ai", bank_name: bank, relative_path: path || undefined, title: name || undefined });
  // Builds take minutes: the tab itself says when it waits for the person (T31, 2026-12-30: no sign from another tab).
  const yourTurn = state?.state === "waiting_for_user" && !added;
  useBuildTimes(ours?.events);
  useEffect(() => { document.title = `${yourTurn ? "● Your turn: " : ""}${heading} · ${APP_NAME}`; }, [heading, yourTurn]);
  // Added: the server lists the bank again (it reads it once, then locally), and so does this page.
  useEffect(() => {
    if (!added) return;
    api.refresh(bank).catch(() => undefined).finally(() => forgetBankListing(bank));
  }, [added, bank]);

  const layout = banks?.find((b) => b.name === bank)?.layout;
  const end: RoadEnd = layout === "gitsync" ? "moodle" : "";
  const roadAt = added ? "bank" : ROAD_STEP[conv?.phase ?? ""] ?? (draftSeq === null ? "plan" : "review");
  const now = stateOf(state, events ?? [], added, similar);
  useCursorInTheChatWhenAsked(now);
  const navigate = useNavigate();
  const [taking, setTaking] = useState(false);
  const taken = taking && !!state && !isLive(state) && path ? hrefFor("question", { bank, path }, { v: "draft" }) : "";
  useEffect(() => { if (taken) navigate(taken); }, [taken, navigate]);

  if (ours?.trouble && !state) {
    return (
      <div className="page">
        <BackLink to={hrefFor("questions", { bank })} label="Questions" />
        <ErrorCard title="We couldn't open this conversation." safe={<>{ours.trouble} Nothing in your bank was changed.</>}
          actions={<Button to={hrefFor("new_question", { bank })}>Start a new question</Button>} />
      </div>
    );
  }

  const planShown = !!(path && branch && !added);
  // Build it, when the plan is ready: on the plan card (or in the head while there is no card).
  const buildIt = now === "plan_ready" ? (
    <NextSteps page="conversation" state="plan_ready" on={{ build_it: ours ? <BuildItButton send={ours.send} asIsFrom={conv?.as_is_from || undefined} /> : false }} />
  ) : null;

  // While it is built, the work is what there is to follow, and the plan stands folded under it (2026-12-31: how far it was
  // could only be seen by scrolling past the plan).
  const planFirst = draftSeq === null && lookSeq === null && !(inChat && work);
  const planCard = planShown ? (
            <PlanCard bank={bank} path={path} branch={branch!} open={(draftSeq === null && !work) || !!buildIt} next={buildIt}
              saves={(events ?? []).filter((e) => e.event === "plan_saved").length} untilSaved={origin.how === "change"} />
          ) : null;

  return (
    <div className="page">
      {/* qpage--conv: the chat column takes the width its handle sets (--chat-w). The plain qpage held
          it at --panel-w, so dragging the handle here changed nothing (Michele, 2026-11-29). */}
      <div className={inChat ? "qpage qpage--conv" : "qpage qpage--side"}>
        <div className="qmain">
          <div className="qhead-bar">
            {ofBatch ? <BackLink to={hrefFor("batch", { bank, number: ofBatch.issue })} label={`All of “${ofBatch.title}”`} />
              : <BackLink to={hrefFor("questions", { bank })} label="Questions" />}
            {batch && inBatch ? <BatchSwitcher bank={bank} batch={batch} position={inBatch.position} /> : null}
            <div className="qtitle-row">
              <div className="page-head__title">
                <h1 className="t-h1">{heading}</h1>
                <div className="row-s">
                  {added ? <Badge tone="success">In your bank</Badge>
                    : <Badge tone="draft">Draft · not in your bank yet</Badge>}
                  <span className="muted small"><OriginLine origin={origin} bank={bank} /></span>
                </div>
                {/* In the bank now: a Community or a Private question, and the button that changes it (work/sharing.tsx). */}
                {added && path ? <SharingToggle bank={bank} path={path} /> : null}
              </div>
            </div>
            <div className="road-row"><Road current={roadAt} made="ai" end={end} /></div>
            {now && !ENDINGS.has(now) && now !== "plan_ready" ? (
              <NextSteps page="conversation" state={now} vars={{ left: answersLeft(state) }} params={{ bank, path }}
                on={{ edit_by_hand: path && draftSeq !== null && !state?.build_running ? undefined : false,
                  take_it_now: ours && path && draftSeq !== null && (conv?.review ? conv.review.build_passed : conv?.works)
                    ? <TakeItNow conversation={ours} taking={taking} setTaking={setTaking}
                      noted={(events ?? []).some((e) => e.event === "note" && e.agent !== "orchestrator" && (e.seq ?? 0) > draftSeq)} /> : false }} />
            ) : null}
            {buildIt && !planShown ? buildIt : null}
          </div>

          {now && ENDINGS.has(now) ? (
            <NextSteps page="conversation" state={now} vars={{ name: named, number: origin.issue }}
              params={{ bank, path, number: origin.issue }}
              on={{
                download_for_moodle: path ? <MoodleDownload target={{ kind: "questions", bank, paths: [path] }} /> : false,
                carry_on_with_ai: aiReady && branch && path ? <CarryOnButton bank={bank} branch={branch} path={path} /> : false,
                see_draft: branch && path ? undefined : false,
                // A new question that never went in isn't in the bank to open.
                open_in_bank: path && (now === "added" || changing || !!inBank) ? undefined : false,
                back_to_issue: origin.issue ? undefined : false,
                // A batch's question: the way back to its batch (docs/ui_restructure.md 4.1).
                open_batch: ofBatch ? hrefFor("batch", { bank, number: ofBatch.issue }) : false,
              }} />
          ) : null}

          {similar && (similar.settled || conv?.phase === "planning") ? (
            <SimilarQuestions set={similar} looking={looked?.id ?? null} onLook={look}
              canChoose={state?.state === "waiting_for_user" && state.prompt_kind === "chat"}
              send={ours?.send ?? (async () => "There's no conversation here.")}
              backLabel={previewSeq === null ? "Hide it" : "Back to the draft"} />
          ) : null}

          {/* The plan leads while it is what there is to read; once the question is there, the question does. */}
          {planFirst ? planCard : null}

          {/* The review's answers to confirm, the students' findings and the decision, here rather than in the chat. */}
          {ours ? <ReviewOnPage conversation={ours} /> : null}

          {inChat && ours && work ? <Guarded><LiveBoard sitting={ours} work={work} narrow /></Guarded> : null}

          <div ref={previewRef} className="preview-anchor" />
          {looked ? (
            <PreviewPlace title={looked.title}>
              <StudentPreview prepared={lookedPreview.prepared} error={lookedPreview.error} onRetry={lookedPreview.retry}
                onExpired={lookedPreview.retry} versionKey={`similar:${similar!.seq}:${looked.id}`}
                showing={{ text: `A similar question: “${looked.title}”, not your draft`, draft: false }} />
            </PreviewPlace>
          ) : onPanel ? null : previewSeq === null ? (
            <section className="preview-frame" aria-label="The draft">
              <div className="preview-frame__bar"><span className="eyebrow">The draft</span></div>
              <div className="preview-frame__body"><p className="muted">The question's text and values appear here a few seconds after it starts being written, and the whole draft as soon as it passes STACK's tests.</p></div>
            </section>
          ) : (
            <PreviewPlace title={named || heading}>
              <StudentPreview prepared={preview.prepared} error={preview.error} onRetry={preview.retry} onExpired={preview.retry}
                versionKey={`${sittingId}@${previewSeq}`} typedKey={sittingId}
                showing={lookSeq !== null ? { text: "First look: its text and values. The answer boxes and the marking are being written.", draft: true } : added ? { text: "In your bank", draft: false }
                  : draftSeq === null && origin.how === "change" ? { text: "In your bank: the draft starts from it", draft: false }
                    : { text: "Draft · not in your bank yet", draft: true }} />
            </PreviewPlace>
          )}
          {planFirst ? null : planCard}
        </div>
        {inChat ? <HostedChat buildOnPage={!!buildIt} reviewOnPage />
          : ours && chat.ready ? (
            // Its own column, with a handle of its own (--side-chat-w): the dock beside it keeps its width.
            <div className="chat-host-col">
              <ResizeHandle panel={SIDE_CHAT_WIDTH} />
              <div className="chat-host"><ChatPanel conversation={ours} buildOnPage={!!buildIt} reviewOnPage /></div>
            </div>
          )
            : <p className="muted small" role="status"><span className="spinner" aria-hidden="true" />Connecting…</p>}
      </div>
    </div>
  );
}

/*
 * Opened in a tab whose chat is another conversation (a fresh tab, an old address): the tab's
 * chat follows this sitting's conversation, so the column beside the page shows it whole, with
 * its message box (walk S1 #1). Also while the tab's own conversation runs: that one goes on in
 * the top bar's list of what is at work, with its Stop (issue #38). Asked once per sitting; the
 * list names each conversation's sittings.
 */
function useFollowConversation(sittingId: string, inChat: boolean) {
  const chat = useChat();
  const asked = useRef("");
  const here = useRef(sittingId);
  useEffect(() => { here.current = sittingId; }, [sittingId]);
  const { ready, open } = chat;
  const currentId = chat.conversation?.id ?? null;
  useEffect(() => {
    if (!ready || inChat || !sittingId || asked.current === sittingId) return;
    asked.current = sittingId;
    chatApi.list().then(({ conversations }) => {
      const holder = conversations.find((c) => (c.sittings ?? []).includes(sittingId));
      // Still on this sitting's page, and it is another conversation: follow it.
      if (holder && holder.id !== currentId && here.current === sittingId) open(holder.id);
    }, () => undefined);
  }, [ready, inChat, sittingId, currentId, open]);
}

/*
 * When the Planner asks you something, the cursor goes to the chat's message box beside the
 * page (into the chat's own window, when it is in one), once each time it asks.
 */
function useCursorInTheChatWhenAsked(now: string | null) {
  const chatWindow = useChatWindow();
  const before = useRef<string | null>(null);
  useEffect(() => {
    const was = before.current;
    before.current = now;
    if (now !== "planning_your_turn" || was === now) return;
    if (chatWindow) { focusChatWindow(chatWindow); return; }
    // The chat beside the page may only now be drawn (it came from the rail, or the tab just opened).
    return focusWhenDrawn("#main #composer, #main #composer-sitting");
  }, [now, chatWindow]);
}

/*
 * The plan on the draft, to read here without opening the plan editor: read again each
 * time the transcript gains a plan save (`saves` counts them). Open while there is no
 * draft yet (the plan is what there is to look at), folded once the draft shows: folded, it
 * looks like the preview's own folds (Worked solution, Teacher's view), with their marker and
 * how many parts it holds, so a folded card never reads as an empty bar. Parts saying only
 * "(none)" are left out, as the chat's own plan card leaves them out, so both count the same. `next`:
 * what to do with it now (Build it, when the plan is ready), at its foot. `untilSaved`: read
 * only after the first save (Change with the AI: its fresh draft is listed as open only once
 * something is saved on it, and asking before answers 404, an error in the browser's console).
 */
export function PlanCard({ bank, path, branch, open, saves, next, untilSaved, description }: {
  bank: string; path: string; branch: string | null; open: boolean; saves: number; next?: ReactNode; untilSaved?: boolean;
  /* The question page's bank version (2026-11-29): its description, from the bank or, when the bank has none, the
     one this computer holds (saying so), folded under its first line. Edit opens the plan page, whose Save puts
     it into a draft. */
  description?: boolean;
}) {
  const [plan, setPlan] = useState<PlanView | null>(null);
  const wait = !!untilSaved && saves === 0;
  useEffect(() => {
    if (wait) return;
    let live = true;
    planApi.get(bank, path, branch, !!description).then((v) => live && setPlan(v), () => undefined);
    return () => { live = false; };
  }, [bank, path, branch, saves, wait, description]);
  const shown = (plan?.sections ?? []).filter((s) => s.body.trim() && s.body.trim().toLowerCase() !== "(none)");
  if (!shown.length && !next) return null;
  const count = shown.length;
  const glance = description ? glanceOf(shown[0]?.body ?? "") : "";
  return (
    <div className="plan-card-wrap">
    <details className={`preview-frame plan-card fold${description ? " plan-card--described" : ""}`} open={open}>
      <summary>
        {description ? "Description" : "The plan"}
        {description ? (glance ? <span className="plan-card__count">· {glance}</span> : null)
          : count ? <span className="plan-card__count">· {count === 1 ? "1 part" : `${count} parts`}</span> : null}
      </summary>
      <div className="preview-frame__body">
        {plan?.here ? <p className="muted small plan-card__here">{plan.here}</p> : null}
        {shown.map((s, i) => (
          <div key={i} className="plan-card__section">
            <h3 className="eyebrow">{s.label}</h3>
            {/* Read as the chat's plan card reads it: "- " lines as a list, not raw dashes (tester D, 2026-12-04). */}
            <div className="plan-card__text"><Prose text={s.body} /></div>
          </div>
        ))}
        {next ? <div className="plan-card__next">{next}</div> : null}
      </div>
    </details>
    <span className="plan-card__edit"><Button size="sm" kind="quiet" icon="plan" to={planHref(bank, path, branch)}>{description ? "Edit the description" : "Edit the plan"}</Button></span>
    </div>
  );
}

/* A description's first line, for its folded row: what the question is, at a glance. */
function glanceOf(body: string): string {
  const line = body.split("\n").find((l) => l.trim())?.trim() ?? "";
  return line.length > 90 ? `${line.slice(0, 88)}…` : line;
}

/* A question's XML that is on no record of the sitting (a similar question's), prepared for the student preview. */
function usePreparedXml(xml: string) {
  const [state, setState] = useState<{ prepared: Prepared | null; error: ApiError | null; key: string }>({ prepared: null, error: null, key: "" });
  const [round, setRound] = useState(0);
  const key = xml ? `${round}|${xml}` : "";
  useEffect(() => {
    if (!xml) return;
    let live = true;
    api.prepareXml(xml).then(
      (prepared) => live && setState({ prepared, error: null, key }),
      (error) => live && setState({ prepared: null, error: error instanceof ApiError ? error : new ApiError(0, String(error)), key }),
    );
    return () => { live = false; };
  }, [key, xml]);
  const current = state.key === key;
  return { prepared: current ? state.prepared : null, error: current ? state.error : null, retry: () => setRound((r) => r + 1) };
}

/*
 * The tab's chat, in this page's column. Only while it is drawn here does the shell's dock
 * step aside: a sitting outside the tab's conversation (an older address, another tab's)
 * gets its own panel, and the tab's chat stays reachable in the dock (review of 2026-10-13:
 * claimed unconditionally, the dock vanished and the Chat button focused nothing).
 * `buildOnPage`: the page shows Build it on its plan card, so the chat's foot doesn't again.
 */
export function HostedChat({ title = "Chat · the AI author", buildOnPage, reviewOnPage }: { title?: string; buildOnPage?: boolean; reviewOnPage?: boolean }) {
  useHostChat();
  // In its own window (issue #18), the column gives its room back to the page and its line floats
  // in the corner, as the dock's does (Michele, 2026-10-23: the empty column kept the chat's width,
  // with no handle left to change it); the slot stays, hidden, for its way back.
  const away = !!useChatWindow();
  return (
    <div className={away ? "chat-host-col is-away" : "chat-host-col"}>
      {away ? <ChatAwayLine floating /> : <ResizeHandle panel={CHAT_WIDTH} />}
      <Keep id={CHAT_ID} className={away ? "chat-host is-away" : "chat-host"} title={title}><ChatDock hosted buildOnPage={buildOnPage} reviewOnPage={reviewOnPage} /></Keep>
    </div>
  );
}
