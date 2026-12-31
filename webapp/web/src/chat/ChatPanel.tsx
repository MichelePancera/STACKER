/*
 * The assistant panel (mockup components.js, C.assistant; screens/ai.js): the
 * conversation with the Planner, the plan card, a build card per build round
 * (thinking folds to "Thought for N s"; elapsed time only, never a duration promised
 * or a running cost), the review card with its marks to confirm and the review's
 * buttons, and at the foot whatever the sitting is waiting for: a reply box only when
 * it waits for a reply, Build it while planning, Continue at a build pause, Stop while
 * anything runs.
 *
 * A reply can carry images (the paperclip, paste, drop: chat/attachments.tsx); each is
 * read into text when attached, and only that text goes with the message.
 *
 * Every button is a typed command the server checks (chat/conversation.tsx); the panel
 * shows the server's refusal in words when there is one, and never decides for it.
 *
 * Since the UI restructure (docs/ui_restructure.md 8.6): the head names the assistant with its
 * role; a Planner taking a question is one line with the way to its page; a plan inside a
 * Planner's message is a short card in plain words; the review's one filled button is Add to
 * bank (work/AddToBank.tsx), each answer to confirm asked in plain words ("Should this answer
 * get full marks?"), the test's and PRT's names under Details; and when the last question
 * ended, the chat beside another page offers the same next steps as its page (next/chat.json).
 */
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useTyped } from "../shell/useTyped";
import { markTerms } from "../shell/WordHints";
import { api, ApiError, settingsApi, type Finding, type FindingVerdict, type ImageText, type Observation, type SittingState } from "../api";
import { ModeSelect } from "../components/Modes";
import { OwnWindowButton } from "../shell/OwnWindow";
import { Button, Dialog, Icon } from "../components/ui";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { draftHref, editHref, planHref, useBankQuestions } from "../bankData";
import { verbLabel } from "../components/nextActions";
import { NextSteps } from "../components/NextSteps";
import { MoodleDownload } from "../moodle/MoodleDownload";
import { hrefFor, pageAt } from "../shell/pages";
import { AddToBank } from "../work/AddToBank";
import { useAddedSince } from "../work/adding";
import { useSharingAfterAdd } from "../work/sharing";
import { OnGitHub } from "../work/parts";
import { readDrafts } from "../work/workData";
import { useNow, useServerOffset } from "./clock";
import { CarryOnButton, useAiReady } from "./aiParts";
import { BatchPlanApproval } from "./BatchPlanApproval";
import { Maths } from "../components/Maths";
import { PrintSheet } from "../moodle/PrintSheet";
import { AttachButton, AttachmentList, MaterialPicker, pasteAndDrop, useAttachments, type Attachments } from "./attachments";
import { isLive, type ConversationData } from "./conversation";
import { MessagesBank, PATH_IN_TEXT, QUOTED, QuestionPath, QuestionTitle } from "./QuestionPath";
import { useOwnWindow } from "../shell/Keep";
import { useChatWindow } from "./chatWindow";
import { useChat } from "./useChat";
import { useLiveWorkShown } from "../work/liveWorkState";
import { enterSends, isSendKey } from "./enterKey";
import {
  clock, duration, nameFromPath, originOf, PUT_RIGHT, rowsOf, similarOf, type QuestionEnding, type Row, type Step, type Thought,
  type TriedFinding, type Who,
} from "./transcript";

export const NAMES: Record<Who, string> = { planner: "Planner", concierge: "Guide", author: "AI author", retriever: "Reference picker",
  orchestrator: "Coordinator" };
/* Each assistant's role, shown with its name: the "role" line of its definitions/agents/<agent>/agent.json,
   in the words on screen (the orchestrator's says "issue" there for "request"). */
const ROLES: Record<Who, string> = {
  planner: "plans a question with you and reviews every draft",
  concierge: "does what you ask, or starts who does",
  author: "writes the drafts",
  retriever: "chooses the STACK reference sheets the AI author reads",
  orchestrator: "runs an issue with several questions as a batch",
};

/*
 * The panel, wherever it is drawn: the transcript's rows, the review pinned while it is
 * open, and the foot. Its sources: `sitting`, the live sitting (state, thinking in flight,
 * its commands); `rows`, the transcript; `reply`, where a typed message goes.
 * `dock`: the chat that travels from page to page (chat/ChatDock.tsx): it keeps a message
 * box when nothing is live (the next message starts the Concierge), says what the agent
 * will be told is on screen, and has its own head (menu, its own window, Hide).
 */
export interface DockParts {
  sees: string;
  /* Some AI key is set up: without one there is no message box, only where to add one. */
  aiReady: boolean;
  noKey: ReactNode;
  menu: ReactNode;
  /* Shown in the log's place when there is nothing yet. */
  empty: ReactNode;
  /* Shown in the log's place instead (Past conversations). */
  overlay?: ReactNode;
  onHide?: () => void;
  /* What Hide is called: on the editor it folds the chat to its rail. */
  /* What the conversation is about, when the page beside is about something else (chat/subject.ts): in the head, in place of the role. */
  about?: ReactNode;
  /* On a page: open the chat in a window of its own (chat/chatWindow.tsx). */
  onOwnWindow?: () => void;
  /* Beside a page that isn't the question's own: the last question's next steps after its ending (next/chat.json). */
  endings?: boolean;
  /* In its own window: back into the app, in place of Hide. */
  onBack?: () => void;
  problem?: string | null;
}

export function Panel({ sitting, rows, who, reply, bank, dock, inputId = "composer", wide, inset, onEditByHand, buildOnPage, planOnPage, reviewOnPage }: {
  sitting: ConversationData | null;
  rows: Row[];
  who: Who;
  reply: (text: string, images: ImageText[], materials: string[]) => Promise<string | null>;
  /* The bank whose materials the paperclip offers. */
  bank: string;
  dock?: DockParts;
  inputId?: string;
  wide?: boolean;
  inset?: boolean;
  /* Open the draft in the editor (shown once there is a draft to edit). */
  onEditByHand?: () => void;
  /* The page beside it shows Build it (on its plan card): the foot doesn't show it again. */
  buildOnPage?: boolean;
  /*
   * Beside the AI page of this conversation: the start of the keys of the rows whose plan that page
   * shows ("<sitting>:", or "" for every row). Their plan cards leave out Edit the plan, which the
   * page's own plan card has (polish A4, 2026-10-30: the AI page showed it twice).
   */
  planOnPage?: string;
  /* The page beside it shows the review's cards and buttons itself (ReviewOnPage): the chat doesn't pin them too. */
  reviewOnPage?: boolean;
}) {
  const live = sitting?.live ?? null;
  const state = sitting?.state ?? null;
  // An AI review's Add to bank: its Community or Private choice, made once the question is in (work/sharing.tsx).
  useSharingAfterAdd(sitting);
  const now = useNow(!!state && state.state !== "finished" && state.state !== "stopped" && state.state !== "crashed");
  const offset = useServerOffset(state);
  const [composerText, setComposerText] = useTyped(`chat|${inputId}`);
  const composerRef = useRef<HTMLTextAreaElement>(null);
  // Kept here, with the text, so a redraw of the foot (the sitting's state changing) keeps them.
  const attachments = useAttachments([], bank);
  // Ask for changes pressed on the page's review (ReviewOnPage): the words go into this chat's box.
  const sittingId = sitting?.id ?? "";
  useEffect(() => {
    if (!reviewOnPage) return;
    const take = (e: Event) => {
      const { sitting: to, text } = (e as CustomEvent<{ sitting: string; text: string }>).detail;
      if (to !== sittingId) return;
      if (text) setComposerText(text);
      window.setTimeout(() => composerRef.current?.focus(), 30);
    };
    window.addEventListener(ASK_FOR_CHANGES_EVENT, take);
    return () => window.removeEventListener(ASK_FOR_CHANGES_EVENT, take);
  }, [reviewOnPage, sittingId, setComposerText]);

  // Follow the newest line, unless the person has scrolled up to read.
  const body = useRef<HTMLDivElement>(null);
  const atBottom = useRef(true);
  // Where the person last left the transcript: a move to another window puts it back to the top.
  const scrolledTo = useRef(0);
  // True from a move to or from the chat's own window until it is put back where it was (the effect below).
  const moving = useRef(false);
  useLayoutEffect(() => {
    const el = body.current;
    if (el && atBottom.current) el.scrollTop = el.scrollHeight;
  }, [rows.length, live?.text, dock?.overlay, state?.state]);
  // The person has scrolled up to read only when the transcript moved UP away from the newest line.
  // Measuring the gap alone wasn't enough (tester, 2026-12-04): the scroll event of the jump to the
  // bottom arrives a moment later, and if a line has grown meanwhile (a build step, "Thought for 3 s")
  // the gap is already over 40 px, so the panel believed the person had scrolled up and stopped
  // following: the review's last messages, and the reply that Fix these and build again sends, stayed
  // out of sight below. A move down, or the browser pulling it back when lines shrink, never stops it.
  const onBodyScroll = (el: HTMLDivElement) => {
    // While it moves to another window the browser starts it at the top: that is not the person scrolling up.
    if (moving.current) return;
    const gap = el.scrollHeight - el.scrollTop - el.clientHeight;
    if (gap < 40) atBottom.current = true;
    else if (el.scrollTop < scrolledTo.current) atBottom.current = false;
    scrolledTo.current = el.scrollTop;
  };
  // Into its own window and back (shell/Keep.tsx), the transcript leaves one document for another,
  // and the browser starts it again at the top, with no scroll event: the panel still believed it was
  // at the bottom, so the next line jumped it there from the top (issue #62, Santiago, 2026-11). Put
  // it back where it was: at the newest line if it was there, else where the person was reading.
  // A turn later: going into the window, this runs before the move.
  const ownWindow = useOwnWindow();
  // The browser's own jump to the top during the move came as a scroll event at times, which read as the person
  // scrolling up: the chat stayed at the top (seen 2026-12-04, once in three runs of the browser test).
  useEffect(() => {
    moving.current = true;
    let gone = false;
    const t = window.setTimeout(() => {
      const el = body.current;
      if (el) el.scrollTop = atBottom.current ? el.scrollHeight : scrolledTo.current;
      moving.current = false;
      // The other window loads its own fonts, and the text can grow by a line after this: the newest one
      // was then just out of sight (2026-12-28).
      el?.ownerDocument.fonts?.ready.then(() => { if (!gone && atBottom.current) el.scrollTop = el.scrollHeight; });
    }, 0);
    return () => { gone = true; window.clearTimeout(t); moving.current = false; };
  }, [ownWindow]);

  const liveInBuild = !!live && (live.agent === "author" || live.agent === "retriever");
  // A Concierge or Planner turn under way: its box shows from the start, with the time it has
  // taken, even before (or without) any thinking text. A build card shows its own steps and time.
  // A question being written at once has its own card, with the thinking and its text in it.
  const quickLive = state?.state === "working" || state?.state === "stopping"
    ? rows.filter((r) => r.kind === "quick" && r.endedAt === null) : [];
  const turnRunning = !quickLive.length && state?.state === "working" && !state.first_reply_pending && !state.build_running;
  // Whose turn it is: the agent streaming its thinking, else the one the person talks to. The orchestrator
  // is its own (it showed as the Concierge before 2026-10-23); the build's agents have their own card.
  const turnOf = (agent?: string): Who => (agent === "concierge" || agent === "orchestrator" ? agent : "planner");
  const thinker: Who = turnOf(live ? live.agent : who === "planner" ? "planner" : who === "orchestrator" ? "orchestrator" : "concierge");
  const since = state?.working_since ? Date.parse(state.working_since) : NaN;
  const thinkingSeconds = Number.isFinite(since) ? Math.max(0, (now + offset - since) / 1000) : null;
  // "Plan it first": the fast road stops (nothing more is billed) and + New question opens with the same words.
  const navigate = useNavigate();
  const planFirst = async (asked: string, running: boolean) => {
    if (running) await sitting?.send({ type: "stop" });
    if (bank) navigate(hrefFor("new_question", { bank }, { way: "ai", describe: asked }));
  };
  const review = state?.conversation.phase === "review" ? state.conversation.review : null;
  const trouble = sitting?.trouble ?? null;
  const nothingYet = !rows.length && !live && !trouble;
  // Added from its page after (or while) the answer above was written, which still calls it a draft.
  const addedSince = useAddedSince(rows.filter((r) => r.kind === "you").length);
  // The conversation's last row, when it is a question's ending and nothing runs after it: its next steps.
  const lastRow = rows[rows.length - 1];
  const ending = dock?.endings && !isLive(state) && lastRow?.kind === "ended" && lastRow.question ? lastRow.key : null;
  // The page shows the plan's card only until the question is in the bank: after that, the chat's is the way to the plan.
  const pagePlan = planOnPage !== undefined && !state?.conversation.added
    && !rows.some((r) => r.kind === "ended" && r.key.startsWith(planOnPage) && r.question?.ending === "added")
    ? planOnPage : null;

  return (
    <aside className={["assistant", wide && "assistant--wide", inset && "assistant--inset", dock && "assistant--dock"].filter(Boolean).join(" ")}
      id="assistant" aria-label={dock ? "Chat with the agents" : `Assistant: ${NAMES[who]}`}>
      <div className="assistant__head">
        <span className="assistant__who"><Monogram who={who} />
          <span className="assistant__name" title={ROLES[who]}><b>{NAMES[who]}</b>{dock?.about
            ? <span className="assistant__role assistant__about small">{dock.about}</span>
            : null}</span></span>
        <span className="assistant__state small muted">{dock && !isLive(state) ? "" : stateWords(state)}</span>
        {dock ? <span className="assistant__tools">{dock.menu}
          {dock.onOwnWindow ? <OwnWindowButton what="chat" onOpen={dock.onOwnWindow} /> : null}
          {dock.onBack ? <Button kind="quiet" size="sm" icon="external" onClick={dock.onBack}>Back into the app</Button> : null}
          {dock.onHide ? (
            <button type="button" className="icon-btn" aria-label="Narrow the chat" title="Narrow the chat"
              onClick={dock.onHide}><Icon name="x" /></button>
          ) : null}</span> : null}
      </div>
      <div className="assistant__body" ref={body} tabIndex={0} aria-label="Conversation"
        onScroll={(e) => onBodyScroll(e.currentTarget)}>
        {dock?.overlay ? dock.overlay : (
          <div className="assistant__log" role="log" aria-label="Messages">
            {dock && nothingYet ? dock.empty : null}
            {rows.map((row) => (
              <RowView key={row.key} row={row} state={state} now={now + offset} bank={bank} withSteps={row.key === ending} reply={reply}
                planFirst={row.kind === "quick" && row.asked ? (running) => planFirst(row.asked, running) : undefined}
                planOnPage={pagePlan !== null && row.key.startsWith(pagePlan)}
                live={row.kind === "quick" ? (quickLive.length === 1 && quickLive[0] === row ? live : null) : row.kind === "build" && row.steps.some((s) => s.state === "current") && liveInBuild ? live : null} />
            ))}
            {quickLive.length ? null
              // Once the run waits for you nobody is thinking, whatever thinking came last (2026-12-29).
              : state?.state !== "waiting_for_user" && ((live && !liveInBuild) || (!live && turnRunning) || (liveInBuild && turnRunning)) ? (
              <div className="msg"><Monogram who={thinker} />
                <div className="msg__main"><LiveThinking who={thinker} text={live?.text ?? ""} said={liveInBuild} seconds={thinkingSeconds}
                  activity={state?.activity ?? ""} /></div></div>
            ) : null}
            {addedSince ? <p className="status-line" role="status"><Icon name="check" />
              <span>You added {addedSince === "it" ? "the question" : <b>{addedSince}</b>} to your bank: it's no longer a draft.</span></p> : null}
            {trouble ? <p className="status-line status-line--bad" role="status"><Icon name="alert" /><span>{trouble}</span></p> : null}
            {dock?.problem ? <p className="status-line status-line--bad" role="alert"><Icon name="alert" /><span>{dock.problem}</span></p> : null}
          </div>
        )}
      </div>
      {review && state && sitting && !dock?.overlay && !reviewOnPage ? (
        <div className="assistant__pinned" role="region" aria-label="The review: what needs you">
          <ReviewDecisions conversation={sitting} state={state}
            onAskForChanges={(text) => { if (text) setComposerText(text); window.setTimeout(() => composerRef.current?.focus(), 30); }}
            onEditByHand={onEditByHand} />
        </div>
      ) : null}
      {/* The Coordinator's batch plan, while it waits for the person: approved here as on the batch page. */}
      {state?.talking_to === "orchestrator" && state.conversation.batch?.bank_name && !dock?.overlay ? (
        <BatchPlanApproval bank={state.conversation.batch.bank_name} number={Number(state.conversation.batch.number)}
          seen={`${rows.length}:${state.state}`} />
      ) : null}
      {dock?.overlay ? null : (
        <div className="assistant__foot">
          <Foot sitting={sitting} who={who} reply={reply} dock={dock} bank={bank} inputId={inputId} buildOnPage={buildOnPage}
            text={composerText} setText={setComposerText} composerRef={composerRef} attachments={attachments} />
        </div>
      )}
    </aside>
  );
}

/* The AI author's panel for one sitting on its own (a sitting outside the tab's chat: an older address). */
export function ChatPanel({ conversation, wide, inset, onEditByHand, buildOnPage, reviewOnPage }: {
  conversation: ConversationData;
  wide?: boolean;
  inset?: boolean;
  onEditByHand?: () => void;
  buildOnPage?: boolean;
  reviewOnPage?: boolean;
}) {
  const { events, state } = conversation;
  const bank = useParams().bank ?? "";
  const buildRunning = !!state && (state.state === "working" || state.state === "stopping") && state.conversation.phase === "building";
  const rows = useMemo(() => rowsOf(events, buildRunning), [events, buildRunning]);
  const reply = (text: string, images: ImageText[], materials: string[]) => conversation.send({ type: "reply", text, images, materials });
  // Always beside this sitting's own AI page, whose plan card has Edit the plan.
  return <Panel sitting={conversation} rows={rows} who="planner" reply={reply} bank={bank} inputId="composer-sitting"
    wide={wide} inset={inset} onEditByHand={onEditByHand} buildOnPage={buildOnPage} planOnPage="" reviewOnPage={reviewOnPage} />;
}

/* Ask for changes pressed on the page's review: the chat of that sitting puts the words in its box. */
const ASK_FOR_CHANGES_EVENT = "stacker:ask-for-changes";

/*
 * The review's cards and buttons on the AI page itself, outside the chat (Michele, 2026-12-03: the students'
 * findings, to say whether each is a real problem, were hard to read in the narrow chat). The same
 * ReviewDecisions as the chat pinned; the chat beside it leaves them out (reviewOnPage). Ask for changes
 * puts its words in that chat's box, where the person finishes and sends them.
 */
export function ReviewOnPage({ conversation }: { conversation: ConversationData }) {
  const state = conversation.state;
  if (!state || state.conversation.phase !== "review" || !state.conversation.review) return null;
  const ask = (text?: string) => window.dispatchEvent(new CustomEvent(ASK_FOR_CHANGES_EVENT,
    { detail: { sitting: conversation.id, text: text ?? "" } }));
  return (
    <section className="card review-on-page" aria-label="The review: what needs you">
      {/* No Edit by hand here: the AI page's own Next bar has it just above (Michele, 2026-12-04: "Edit by hand
          should not appear twice"). In the chat on any other page, the card keeps it. */}
      <ReviewDecisions conversation={conversation} state={state} onAskForChanges={ask} withEditByHand={false} />
    </section>
  );
}

/* What the sitting is doing, in a few words, beside the agent's name. */
function stateWords(s: SittingState | null): string {
  if (!s) return "Connecting…";
  switch (s.state) {
    case "created": return "Not started";
    case "working": return s.conversation.phase === "building" ? "Building" : s.conversation.phase === "review" ? "Reviewing" : "Working";
    case "waiting_for_user": return s.conversation.phase === "review" ? "Review ready" : "Waiting for you";
    case "stopping": return "Stopping…";
    case "stopped": return "Stopped";
    case "crashed": return "Stopped by an error";
    default: return "Over";
  }
}

// --- One row of the conversation ----------------------------------------------------------

function RowView({ row, state, now, live, bank, withSteps, planOnPage, planFirst, reply }: {
  row: Row; state: SittingState | null; now: number; live: { agent: string; text: string } | null; bank?: string;
  /* This ending is the conversation's last: its next steps follow it. */
  withSteps?: boolean;
  /* The page beside shows this plan's card, with its Edit the plan. */
  planOnPage?: boolean;
  /* A new question written at once: plan it instead (true while it is being written). */
  planFirst?: (running: boolean) => void;
  /* Sends a message as the person: a card's buttons answer with it. */
  reply: (text: string, images: ImageText[], materials: string[]) => Promise<string | null>;
}) {
  switch (row.kind) {
    case "you":
      return <div className="msg msg--you"><div className="msg__main"><div className="msg__bubble msg__text"><Said text={row.text} /></div></div><Monogram who="you" /></div>;
    case "agent":
      return (
        <MessagesBank.Provider value={bank ?? ""}><div className="msg"><Monogram who={row.who} />
          <div className="msg__main">
            <div className="msg__name" title={`${NAMES[row.who]}: ${ROLES[row.who]}`}>{NAMES[row.who]} <span className="ai-tag" title="Written by an AI model">AI</span></div>
            {row.thought ? <ThoughtFold thought={row.thought} /> : null}
            {row.text ? <div className="msg__text">{row.verdict ? <Verdict text={row.text} /> : <Prose text={row.text} />}</div> : null}
            {row.plan?.length ? <PlanInMessage sections={row.plan} /> : null}
            {row.after ? <div className="msg__text"><Prose text={row.after} /></div> : null}
            {(row.text + (row.after ?? "")).length > 400 ? <CopyMessage text={[row.text, row.after].filter(Boolean).join("\n\n")} /> : null}
          </div>
        </div></MessagesBank.Provider>
      );
    case "thinking":
      return <div className="msg"><Monogram who={row.who} /><div className="msg__main"><div className="msg__name">{NAMES[row.who]} <span className="ai-tag">AI</span></div><ThoughtFold thought={row.thought} /></div></div>;
    case "status":
      return <p className={row.tone === "bad" ? "status-line status-line--bad" : "status-line"}><Icon name={row.tone === "bad" ? "alert" : row.tone === "ok" ? "check" : "info"} /><span>{row.text}</span></p>;
    case "rule":
      return <RuleNotice row={row} bank={bank} />;
    case "instructions":
      return <InstructionsNotice row={row} />;
    case "moodle":
      return (
        <div className="status-line rule-notice"><Icon name="download" /><span>{row.text}</span>
          <span className="rule-notice__actions"><MoodleDownload size="sm" target={row.paths
            ? { kind: "questions", bank: row.bank, paths: row.paths, ...(row.branch ? { branch: row.branch } : {}) } : { kind: "questions", bank: row.bank, category: row.category }} /></span>
        </div>
      );
    case "sheet":
      return (
        <div className="status-line rule-notice"><Icon name="print" /><span>{row.title ? `${row.title}: ${row.text}` : row.text}</span>
          <span className="rule-notice__actions"><PrintSheet size="sm" target={{ bank: row.bank, title: row.title, language: row.language, answers: row.answers, branch: row.branch,
            ...(row.quiz ? { quiz: row.quiz } : { paths: row.paths }) }} /></span>
        </div>
      );
    case "changed":
      return <WhatChanged lines={row.lines} title={row.text} />;
    case "tried":
      return row.findings.length ? <StudentsTried row={row} reply={reply} />
        : <p className="status-line"><Icon name={/found nothing/.test(row.text) ? "check" : "info"} /><span>{row.text}</span></p>;
    case "web":
      return <WebPermission row={row} reply={reply} />;
    case "report":
      return <ReportNotice row={row} />;
    case "fix": {
      const number = row.url.match(/\/pull\/(\d+)/)?.[1];
      return (
        <p className="status-line"><Icon name="external" />
          <span>Proposed the fix as <a href={row.url} target="_blank" rel="noreferrer">{number ? `pull request #${number}` : "a pull request"}</a>: the tests run on it and a maintainer reviews it.</span></p>
      );
    }
    case "handoff":
      return <p className="handoff">{row.text}</p>;
    case "started":
      return <StartedLine row={row} chatBank={bank ?? ""} />;
    case "plan":
      return <PlanCard row={row} editOnPage={planOnPage} />;
    case "build":
      return <BuildCard row={row} now={now} live={live} stopping={state?.state === "stopping"} />;
    case "quick":
      return <QuickCard row={row} now={now} live={live} bank={bank ?? ""} running={isLive(state) && state?.state !== "waiting_for_user" && row.endedAt === null} planFirst={planFirst} />;
    case "review":
      return <ReviewCard row={row} />;
    case "error":
      return (
        <div className="err-card" role="alert">
          <p className="err-card__title"><Icon name="alert" /><span>{row.text}</span></p>
          <p className="small">Nothing was lost: what was saved before it stopped stays on the question's draft.</p>
        </div>
      );
    case "ended":
      return (
        <>
          <p className="status-line"><Icon name={row.outcome === "crashed" ? "alert" : "check"} /><span>{endedWords(row.outcome, state)}</span></p>
          {withSteps && row.question ? <ChatEnding question={row.question} chatBank={bank ?? ""} /> : null}
        </>
      );
  }
}

/*
 * A Planner took a question: what it is writing, and the way to its page. The screen doesn't
 * move (the person may be reading something else); on the question's own page the link is left out.
 */
/* `chatBank`: the chat's own bank, when the records didn't name the question's. */
function StartedLine({ row, chatBank }: { row: Extract<Row, { kind: "started" }>; chatBank: string }) {
  const { pathname } = useLocation();
  const { path } = row.place;
  const bank = row.place.bank || chatBank;
  // The question's own name when the bank has it (the page says "Changing: <its name>"), else its file in words.
  const { listing } = useBankQuestions(bank);
  const name = listing?.questions.find((q) => q.path === path)?.title || nameFromPath(path);
  const words = row.origin.how === "new" ? "Writing a new question with the Planner"
    : row.origin.how === "change" ? `Changing “${name}” with the Planner`
      : `Writing “${name}” with the Planner`;
  const href = row.sitting && bank ? hrefFor("conversation", { bank, sitting: row.sitting }) : null;
  return (
    <p className="status-line started-line"><Icon name="chat" />
      <span>{words}{href && href !== pathname ? <> · <Link to={href}>{verbLabel("open_its_page")}</Link></> : null}</span>
    </p>
  );
}

/* The last question's next steps in the chat (next/chat.json): the same as on its page, in the same words. */
function ChatEnding({ question, chatBank }: { question: QuestionEnding; chatBank: string }) {
  const { path, branch } = question.place;
  const bank = question.place.bank || chatBank;
  const { listing } = useBankQuestions(bank);
  const aiReady = useAiReady();
  const name = listing?.questions.find((q) => q.path === path)?.title || nameFromPath(path);
  if (!bank) return null; // nowhere to say which bank: no steps rather than steps that go nowhere
  return (
    <div className="chat-ending">
      <NextSteps page="chat" state={question.ending} vars={{ name }} params={{ bank, path }}
        on={{
          download_for_moodle: <MoodleDownload target={{ kind: "questions", bank, paths: [path] }} />,
          carry_on_with_ai: aiReady ? <CarryOnButton bank={bank} branch={branch} path={path} /> : false,
          // A discarded new question was never in the bank.
          open_in_bank: question.ending === "added" || question.origin.how === "change" ? undefined : false,
        }} />
    </div>
  );
}

function endedWords(outcome: string, state: SittingState | null): string {
  if (outcome === "replaced") return "Ended when you started a new question. Anything saved stays on its draft.";
  if (outcome === "stopped") return "Stopped by you. Nothing more runs or is billed; anything saved before stopping stays on the question's draft.";
  if (outcome === "crashed") return "The conversation stopped because of an error.";
  const done = state?.conversation.outcome;
  if (done === "approved") return "Done: the question is in your bank. This conversation is over.";
  if (done === "paused") return "Kept as a draft. This conversation is over; the draft stays in your bank's drafts.";
  if (done?.startsWith("abandoned")) return "Discarded. Your bank wasn't changed. This conversation is over.";
  return "This conversation is over.";
}

/* Finished thinking: one line, opens in full, stays in the transcript. */
/* An assistant saved a rule (issue #13): the line, Undo, and where the rules are. Undo is refused
   by the server when the rules changed since, so an old notice never wipes a later edit. */
function RuleNotice({ row, bank }: { row: Extract<Row, { kind: "rule" }>; bank?: string }) {
  const [state, setState] = useState<"idle" | "busy" | "undone">("idle");
  const [problem, setProblem] = useState<string | null>(null);
  // A bank's rule names its bank; My rules show on any bank's Rules page: the chat's own bank.
  const pageBank = row.bank || bank || "";
  const undo = () => {
    setState("busy");
    setProblem(null);
    api.undoRule(row.layer, row.bank, row.before, row.after)
      .then(() => setState("undone"), (e: ApiError) => { setState("idle"); setProblem(e.detail); });
  };
  return (
    <div className="status-line rule-notice">
      <Icon name={state === "undone" ? "undo" : "check"} />
      <span>{state === "undone" ? <>Undone: {row.text.charAt(0).toLowerCase() + row.text.slice(1)}</> : row.text}</span>
      <span className="rule-notice__actions">
        {state === "undone" ? null
          : <Button size="sm" kind="quiet" loading={state === "busy"} loadingLabel="Undoing…" onClick={undo}>Undo</Button>}
        {row.url ? <OnGitHub url={row.url} /> : null}
        {pageBank ? <Link className="btn btn--sm btn--quiet" to={`/banks/${encodeURIComponent(pageBank)}/rules?layer=${row.layer === "bank" ? "bank" : "mine"}`}>See rules</Link> : null}
      </span>
      {problem ? <p className="field-error rule-notice__problem" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
    </div>
  );
}

/* An assistant changed the person's own copy of a part or a reference page (issue #13, step 8): the
   line, Undo (refused by the server when it changed since), and where it is on the Agents page. */
function InstructionsNotice({ row }: { row: Extract<Row, { kind: "instructions" }> }) {
  const [state, setState] = useState<"idle" | "busy" | "undone">("idle");
  const [problem, setProblem] = useState<string | null>(null);
  const where = row.target === "part"
    ? `/agents?agent=${encodeURIComponent(row.agent)}&part=${encodeURIComponent(row.path)}`
    // A list a check knows (issue #66): the panel of the step that uses it, on the Assistants page.
    : row.target === "list" ? `/pipeline?list=${encodeURIComponent(row.path)}`
    : `/agents?agent=documentation&page=${encodeURIComponent(row.path)}`;
  const undo = () => {
    setState("busy");
    setProblem(null);
    api.undoInstructions(row.target, row.path, row.before, row.after)
      .then(() => setState("undone"), (e: ApiError) => { setState("idle"); setProblem(e.detail); });
  };
  return (
    <div className="status-line rule-notice">
      <Icon name={state === "undone" ? "undo" : "check"} />
      <span>{state === "undone" ? <>Undone: {row.text.charAt(0).toLowerCase() + row.text.slice(1)}</> : row.text}</span>
      <span className="rule-notice__actions">
        {state === "undone" ? null
          : <Button size="sm" kind="quiet" loading={state === "busy"} loadingLabel="Undoing…" onClick={undo}>Undo</Button>}
        <Link className="btn btn--sm btn--quiet" to={where}>See it</Link>
      </span>
      {problem ? <p className="field-error rule-notice__problem" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
    </div>
  );
}

/*
 * What the practice students found in a question already on the screen: the person ticks what is right, and the Guide
 * mends it. Doubts about the marking are in sight and ticked; the rest (long, often fussy: the first live try had four
 * for a sound question) is folded and unticked.
 */
function StudentsTried({ row, reply }: { row: Extract<Row, { kind: "tried" }>; reply: (text: string, images: ImageText[], materials: string[]) => Promise<string | null> }) {
  const marking = row.findings.filter((f) => f.about === "marking");
  const small = row.findings.filter((f) => f.about !== "marking");
  const [ticked, setTicked] = useState<string[]>(() => marking.map((f) => f.number));
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const typed = (f: TriedFinding) => {
    const answers = Object.entries(f.answers ?? {}).map(([k, v]) => `${k} = ${v}`).join(", ");
    return answers ? `Typed ${answers} (variant ${f.variant}). ` : "";
  };
  const send = async () => {
    setBusy(true);
    setProblem(null);
    const chosen = row.findings.filter((f) => ticked.includes(f.number));
    const refused = await reply(`${PUT_RIGHT} in ${row.path}:\n${chosen.map((f) => `- ${typed(f)}${f.what_happened} ${f.why_wrong}`).join("\n")}`, [], []);
    setBusy(false);
    if (refused) setProblem(refused);
  };
  // One line each: what was typed and what came of it; the reasoning behind Why ("three long ticked paragraphs", T17, 2026-12-30).
  const line = (f: TriedFinding) => {
    const whole = f.about === "marking" ? `${f.what_happened} ${f.why_wrong}` : f.why_wrong;
    const first = firstSentence(whole);
    return (<div className="stack-s" key={f.number}><label className="check small">
      <input type="checkbox" checked={ticked.includes(f.number)} disabled={row.sent || busy}
        onChange={() => setTicked((all) => (all.includes(f.number) ? all.filter((n) => n !== f.number) : [...all, f.number]))} />
      <span>{typed(f) ? <b>{typed(f)}</b> : null}{first}</span>
    </label>
    {first.length < whole.trim().length ? <details className="thinking tried-why"><summary>Why</summary><p className="small">{whole.trim().slice(first.length).trim()}</p></details> : null}</div>);
  };
  return (
    <div className="stack-s" role="group" aria-label="What the practice students found">
      <p className="status-line"><Icon name={marking.length ? "info" : "check"} /><span>{row.text}</span></p>
      {marking.map(line)}
      {small.length ? (
        <details className="thinking"><summary>{small.length} smaller remark{small.length === 1 ? "" : "s"}</summary>
          <div className="stack-s">{small.map(line)}</div></details>
      ) : null}
      {row.sent || !ticked.length ? null : (
        <div><Button size="sm" kind="secondary" loading={busy} loadingLabel="Sending…" onClick={() => { void send(); }}>Put right what is ticked</Button></div>
      )}
      {problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
    </div>
  );
}

/*
 * An assistant would like to go online (agents/web_access.py): asked once, answered with a button. Allow is
 * remembered (Settings > Internet); where the setting can't be written, the yes holds for this conversation.
 */
function WebPermission({ row, reply }: { row: Extract<Row, { kind: "web" }>; reply: (text: string, images: ImageText[], materials: string[]) => Promise<string | null> }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const answer = async (yes: boolean) => {
    setBusy(true);
    setProblem(null);
    if (yes) await settingsApi.setWeb("on").catch(() => undefined);
    const refused = await reply(yes ? "Yes, you can go online." : "No, go on without the internet.", [], []);
    setBusy(false);
    if (refused) setProblem(refused);
  };
  const what = row.search ? `search the web for “${row.wanted}”` : `read ${row.wanted}`;
  if (row.answered) return <p className="status-line"><Icon name="info" /><span>Asked to {what}</span></p>;
  return (
    <div className="card web-permission stack-s" role="group" aria-label="May the assistants go online?">
      <p><b>May the assistants go online?</b> This one would {what}. They are told never to send anything from your banks.</p>
      <div className="row-s">
        <Button size="sm" kind="primary" loading={busy} loadingLabel="One moment…" onClick={() => answer(true)}>Allow</Button>
        <Button size="sm" kind="quiet" disabled={busy} onClick={() => answer(false)}>Not now</Button>
        <span className="muted small">You can change this in Settings › Internet.</span>
      </div>
      {problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
    </div>
  );
}

/*
 * A problem an assistant reported to the project (agents/reporting.py; issue #13 milestone 3).
 * Filed: its number and link, and Close it. Drafted (Settings > Reports, "Ask me first"): the
 * text, and File this issue. A STACK report is always the person's to file: Open on STACK's
 * GitHub opens GitHub's form with the text filled in.
 */
function ReportNotice({ row }: { row: Extract<Row, { kind: "report" }> }) {
  const [filed, setFiled] = useState<{ number: number; url: string } | null>(row.filed ? { number: row.number, url: row.url } : null);
  const [state, setState] = useState<"idle" | "busy" | "closed">("idle");
  const [problem, setProblem] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const act = (call: () => Promise<void>) => {
    setState("busy");
    setProblem(null);
    call().catch((e: ApiError) => { setState("idle"); setProblem(e.detail); });
  };
  const file = () => act(() => api.fileReport(row.repo, row.title, row.body).then((r) => { setFiled(r); setState("idle"); }));
  const close = () => act(() => api.closeReport(row.repo, filed!.number).then(() => setState("closed")));
  return (
    <div className="status-line rule-notice">
      <Icon name={filed ? "external" : "info"} />
      <span>
        {filed
          ? <>{row.commented ? "Added to" : "Reported to the project as"} <a href={filed.url} target="_blank" rel="noreferrer">#{filed.number}</a>: {row.title}{state === "closed" ? " (closed)" : ""}</>
          : <>{row.upstream ? "A report for STACK's GitHub, for you to file" : "A report for the project, not filed yet"}: {row.title}</>}
      </span>
      <span className="rule-notice__actions">
        {!filed ? <Button size="sm" kind="quiet" expanded={open} onClick={() => setOpen(!open)}>{open ? "Hide text" : "Show text"}</Button> : null}
        {!filed && !row.upstream ? <Button size="sm" kind="quiet" loading={state === "busy"} loadingLabel="Filing…" onClick={file}>File this issue</Button> : null}
        {!filed && row.upstream ? <a className="btn btn--sm btn--quiet" href={row.url} target="_blank" rel="noreferrer">Open on STACK's GitHub</a> : null}
        {filed && !row.commented && !row.upstream && state !== "closed"
          ? <Button size="sm" kind="quiet" loading={state === "busy"} loadingLabel="Closing…" onClick={close}>Close it</Button> : null}
      </span>
      {open ? <div className="thinking__text rule-notice__problem">{row.body}</div> : null}
      {problem ? <p className="field-error rule-notice__problem" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
    </div>
  );
}

function ThoughtFold({ thought }: { thought: Thought }) {
  return (
    <details className="thinking">
      <summary>{thought.seconds ? `Thought for ${duration(thought.seconds)}` : "Thought it over"}</summary>
      <div className="thinking__text">{thought.text}</div>
    </details>
  );
}

/*
 * Thinking in flight: a fixed-height box that follows the newest line, not read out line by
 * line; "Show all" opens the whole of it so far, still growing (Michele, 2026-10-13: the
 * thinking must open, also while it runs). Shown from the start of the turn: until text comes
 * it says so (some models send their thinking only as a short summary at the end).
 * `seconds`: elapsed time, when known.
 */
function LiveThinking({ who, text, seconds = null, activity = "", said = false }: {
  who: Who; text: string; seconds?: number | null; activity?: string; said?: boolean;   // said: the activity names the work, not the thinker
}) {
  const [open, setOpen] = useState(false);
  const lines = text.split("\n").filter((l) => l.trim());
  // What the run is doing when no thinking streams (a tool on GitHub can take a minute): the
  // sitting's own status line, e.g. "Concierge is filing the issue on GitHub…" (2026-10-23: a
  // 67-second tool looked stuck behind "is thinking"). Its thinking, when it streams, says more.
  // "Planner is thinking (a first plan takes about a minute)…": how long, all the while it thinks (T13, 2026-12-30).
  const howLong = / is \w+ \([^)]*(minute|minutes)\)/.test(activity);
  const label = howLong || ((said || !lines.length) && activity && !activity.includes("is thinking")) ? activity : `${NAMES[who]} is thinking…`;
  return (
    <div>
      <div className="thinking-live__label"><span className="pulse pulse--live" aria-hidden="true" />{label}
        {seconds !== null ? <span className="run-pill__time" style={{ marginLeft: 8 }}>{clock(seconds)}</span> : null}
        {lines.length ? <button type="button" className="link-btn thinking-live__toggle" aria-expanded={open}
          onClick={() => setOpen(!open)}>{open ? "Show less" : "Show all"}</button> : null}</div>
      {!lines.length ? <p className="small muted" style={{ marginTop: 4 }}>Its thinking shows here as it comes. Some models send it only at the end, as a short summary.</p>
        : open ? <div className="thinking__text thinking-live__all" aria-live="off">{text.trim()}</div>
        : <div className="thinking-live" aria-live="off">{lines.slice(-8).map((l, i) => <div key={i}>{l}</div>)}</div>}
    </div>
  );
}

/* Once it is added, said here too: the words under it, "a draft, not yet in the bank", were true when they were written, and
   two testers read them after Add to bank and doubted it had worked (T01, T42, 2026-12-31). */
function NowInBank({ bank, path }: { bank: string; path: string }) {
  const found = useBankQuestions(bank).listing?.questions.find((q) => q.path === path);
  return found && !found.open_branches.length ? <p className="row-s small" role="status"><Icon name="check" /><span>In your bank now.</span></p> : null;
}

/*
 * A question written at once, as it is written: which road this is, each attempt, STACK's word, the thinking, the
 * question's text. Folded when it is done. It was one line for four minutes, "no question plan, no edit by hand and
 * no thinking" (Michele, 2026-12-29). In a set each question has its own, folded: its line says where it is.
 */
function QuickCard({ row, now, live, bank, running, planFirst }: {
  row: Extract<Row, { kind: "quick" }>; now: number; live: { agent: string; text: string } | null; bank: string; running: boolean;
  planFirst?: (running: boolean) => void;
}) {
  const [picked, setPicked] = useState<boolean | null>(null);
  // The work is over the page meanwhile (work/LiveWork.tsx): here only its line, unless opened.
  const onPanel = useLiveWorkShown(useChat().sitting) !== "" && running;
  const open = picked ?? (running && !row.of && !onPanel);
  const started = row.startedAt ? Date.parse(row.startedAt) : NaN;
  const ended = row.endedAt ? Date.parse(row.endedAt) : running ? now : NaN;
  const seconds = Number.isFinite(started) && Number.isFinite(ended) ? Math.max(0, (ended - started) / 1000) : null;
  const text = live?.agent === "question" && !row.looked ? live.text : row.question;
  const thinking = live && live.agent !== "question" ? live : null;
  const step = row.steps[row.steps.length - 1];
  return (
    <section className={running ? "card-kind card-kind--live" : "card-kind"} aria-label={`Quick: ${row.title}`}>
      <div className="card-kind__head"><span className="eyebrow row-s"><Icon name="bolt" />Quick{row.of ? "" : " · no plan"}</span>
        {seconds !== null ? <span className="run-pill__time">{clock(seconds)}</span> : null}</div>
      <div className="card-kind__body">
        <p className="row-s">{running ? <span className="pulse pulse--live" aria-hidden="true" /> : null}
          <b className="small">{running || row.of ? row.title : "How it was written"}</b></p>
        {running && step ? <p className="small muted" role="status">{step.text}</p> : null}
        {/* It is saved only once it passes (agents/guide_work.py's _change), and nothing said so (T17, 2026-12-30). */}
        {running && row.changing ? <p className="small">Your question stays as it is until the change passes in STACK. You can stop at any time.</p> : null}
        {open ? <>
          {text && !onPanel ? <div className="quick-question" aria-live="off">
            {text.split("\n").map((line, i) => <p key={i}>{inline(line)}</p>)}
            {/\\square|□/.test(text) ? <p className="small muted">STACK puts its values where the boxes □ are.</p> : null}
          </div> : null}
          {row.steps.length ? <ol className="steps">
            {row.steps.map((s) => <StepView key={s.key} step={s} live={running && s.state === "current" ? thinking : null} stopping={false} />)}
          </ol> : <p className="small muted">Starting…</p>}
        </> : null}
        {row.at?.path && !running ? <NowInBank bank={row.at.bank || bank} path={row.at.path} /> : null}
        <div className="row-s">
          <Button size="sm" kind="quiet" expanded={open} onClick={() => setPicked(!open)}>{open ? "Hide the work" : "Show the work"}</Button>
          {row.at?.path && !running ? <Button size="sm" kind="quiet" icon="edit" to={editHref(row.at.bank || bank, row.at.path)}>Edit by hand</Button> : null}
          {planFirst ? <Button size="sm" kind="quiet" icon="plan" onClick={() => planFirst(running)}
            title={running ? "Stops this, and opens New question with your words, to agree a plan before anything is written" : "Opens New question with your words, to agree a plan before anything is written"}>
            {running ? "Stop, and plan it first" : "Make it again, with a plan"}</Button> : null}
        </div>
      </div>
    </section>
  );
}

/* A change to a question, folded: what was there and what is there now, a line each. */
function WhatChanged({ lines, title }: { lines: string[]; title: string }) {
  return (
    <details className="thinking what-changed">
      <summary>{title}</summary>
      <div className="thinking__text">
        {lines.slice(1).filter((l) => l.trim() && !/^(---|\+\+\+|@@)/.test(l)).map((l, i) =>
          <div key={i} className={l.startsWith("+") ? "is-new" : l.startsWith("-") ? "is-old" : undefined}>
            {l.startsWith("+") ? <><span className="sr-only">Now: </span>{l}</> : l.startsWith("-") ? <><span className="sr-only">Before: </span>{l}</> : l}</div>)}
      </div>
    </details>
  );
}

export function Monogram({ who }: { who: Who | "you" }) {
  const letter = who === "you" ? "Y" : NAMES[who][0] === "A" ? "A" : NAMES[who][0];
  return <span className={`monogram monogram--${who}`} aria-hidden="true">{letter}</span>;
}

// How a message carries its files (agents/materials.py's material_pointer, agents/attachments.py's image_block, agents/bring_in.py).
const CARRIED = /\[Material "([^"\n]*)": read it with read_material\]|\[Image "([^"\n]*)", transcribed by AI\]\n([\s\S]*?)\n\[End of image\]|\[Attached: the Moodle file “([^”\n]*)”[^\n]*\]/g;

/* The first sentence of a remark: a stop followed by a space and a capital, so "1.0 of 1" and "e.g. 2x" don't end one. */
export function firstSentence(text: string): string {
  const words = text.trim();
  const end = /[.!?]['"”’)]?\s+(?=[A-Z"“'(])/.exec(words);
  return end ? words.slice(0, end.index + end[0].length).trim() : words;
}

/* A review in two lines: what it found first, what it would do; the rest is one press away. Nine testers in ten met a page of it (2026-12-30). */
function Verdict({ text }: { text: string }) {
  const parts = text.split(/\n{2,}/).filter((p) => p.trim());
  const rest = parts.slice(1, -1).join("\n\n");
  if (parts.length < 3 || rest.length < 160) return <Prose text={text} />;
  return (
    <>
      <Prose text={parts[0]!} />
      <Prose text={parts[parts.length - 1]!} />
      <details className="thinking"><summary>Its reasons</summary><Prose text={rest} /></details>
    </>
  );
}

/* What the person said, with their files as the chips they attached, not as the lines the assistant is sent. */
function Said({ text }: { text: string }) {
  const files = [...text.matchAll(CARRIED)];
  if (text.startsWith(PUT_RIGHT)) {   // sent by a button: what it says is on the card just above
    const [head, ...lines] = text.split("\n");
    return <><p>{PUT_RIGHT}: {lines.length === 1 ? "1 thing" : `${lines.length} things`}.</p>
      <details className="thinking"><summary>What was sent</summary><Prose text={[head, ...lines].join("\n")} /></details></>;
  }
  const words = text.replace(CARRIED, "").trim();
  return (
    <>
      {words ? <Prose text={words} /> : null}
      {files.map((f, n) => f[1] || f[4] ? (
        <span key={n} className="chip chip--file" title={f[1] || f[4]}><Icon name={f[1] ? "book" : "file"} /><span className="chip__text">{(f[1] || f[4]).replace(/^(shared|private)\//, "")}</span></span>
      ) : (
        <details key={n} className="thinking attachments__text"><summary>{f[2]}: the text read from it</summary><Prose text={f[3]} /></details>
      ))}
    </>
  );
}

/*
 * An agent's words: paragraphs, "- " and "1. " lists, tables, headings, **bold**, `code` and \(maths\) (or
 * $maths$), nothing else. Built as elements, never as HTML, so an agent's text can't put markup on the page.
 */
export function Prose({ text }: { text: string }) {
  // HTML comments are hidden, as GitHub hides them (the batch brief's markers showed raw on the issue's page).
  // A list may follow its sentence with no blank line between, as assistants often write it: each run of
  // bullets, numbers or plain lines is a block of its own.
  // "## Words" and "| a | b |" too: a report's table came out as bars and dashes (blind tester, 2026-12-28).
  const kind = (l: string) => /^\s*[-*•]\s+/.test(l) ? "-" : /^\s*\d+[.)]\s+/.test(l) ? "1" : /^\s*\|.*\|\s*$/.test(l) ? "|"
    : /^#{1,6}\s/.test(l) ? l : "";
  const blocks = text.replace(/\r/g, "").replace(/<!--[\s\S]*?-->/g, "").trim().split(/\n{2,}/).flatMap((block) => {
    const runs: string[][] = [];
    for (const line of block.split("\n").filter((l) => l.trim() !== "")) {
      const last = runs[runs.length - 1];
      // An indented line under a bullet goes on with it.
      if (last && (kind(line) === kind(last[0]))) last.push(line);
      else if (last && kind(last[0]) && !kind(line) && /^\s/.test(line)) last[last.length - 1] += ` ${line.trim()}`;
      else runs.push([line]);
    }
    return runs.map((lines) => lines.join("\n"));
  });
  return (
    <>
      {blocks.map((block, i) => {
        const lines = block.split("\n").filter((l) => l.trim() !== "");
        if (lines.length && lines.every((l) => /^\s*[-*•]\s+/.test(l))) {
          return <ul key={i}>{lines.map((l, j) => <li key={j}>{inline(l.replace(/^\s*[-*•]\s+/, ""))}</li>)}</ul>;
        }
        if (lines.length && lines.every((l) => /^\s*\d+[.)]\s+/.test(l))) {
          // Numbered from its own first number: an agent often leaves a blank line between
          // "1. …" and "2. …", which makes each item a list of its own, and every one showed
          // as "1." (tester D, 2026-12-04, the Planner's review).
          const start = parseInt(lines[0].trim(), 10) || 1;
          return <ol key={i} start={start}>{lines.map((l, j) => <li key={j}>{inline(l.replace(/^\s*\d+[.)]\s+/, ""))}</li>)}</ol>;
        }
        if (lines.length > 1 && lines.every((l) => kind(l) === "|") && cells(lines[1]).every((c) => /^:?-+:?$/.test(c))) {
          return (
            <div key={i} className="table-wrap"><table className="dtable">
              <thead><tr>{cells(lines[0]).map((c, j) => <th key={j}>{inline(c)}</th>)}</tr></thead>
              <tbody>{lines.slice(2).map((l, r) => <tr key={r}>{cells(l).map((c, j) => <td key={j}>{inline(c)}</td>)}</tr>)}</tbody>
            </table></div>
          );
        }
        if (lines.length === 1 && /^#{1,6}\s/.test(lines[0])) return <p key={i}><b>{inline(lines[0].replace(/^#+\s*/, "").replace(/\*\*/g, ""))}</b></p>;
        if (lines.length === 1 && /^\s*(-{3,}|\*{3,})\s*$/.test(lines[0])) return <hr key={i} />;
        return <p key={i}>{lines.map((l, j) => <span key={j}>{j ? <br /> : null}{inline(l.replace(/^#+\s*/, ""))}</span>)}</p>;
      })}
    </>
  );
}

/* The cells of one line of a table: "| a | b |" -> a, b (a bar written \| or inside maths is no edge). */
function cells(line: string): string[] {
  const kept: string[] = [];
  const held = line.trim().replace(/\\\(.+?\\\)|\$[^$]+\$|\\\|/g, (m) => `\u0000${kept.push(m === "\\|" ? "|" : m) - 1}\u0000`);
  return held.replace(/^\||\|$/g, "").split("|").map((c) => c.trim().replace(/\u0000(\d+)\u0000/g, (_, n) => kept[Number(n)]));
}

/* A long reply taken elsewhere (an email, a document): drawn as it is here, tables included, or its plain text. */
function CopyMessage({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  const place = useRef<HTMLDivElement>(null);
  const copy = async () => {
    const drawn = [...(place.current?.parentElement?.querySelectorAll(":scope > .msg__text") ?? [])].map((el) => el.innerHTML).join("");
    try {
      await navigator.clipboard.write([new ClipboardItem({
        "text/html": new Blob([drawn], { type: "text/html" }), "text/plain": new Blob([text], { type: "text/plain" }),
      })]);
    } catch {
      await navigator.clipboard?.writeText(text).catch(() => undefined);
    }
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  };
  return <div ref={place}><Button size="sm" kind="quiet" icon={copied ? "check" : "copy"} onClick={() => void copy()}>{copied ? "Copied" : "Copy"}</Button></div>;
}

/* A line of a message: **bold**, `code`, and STACK's words with their hover line (shell/WordHints.tsx). */
/* "It isn't in the bank yet" stays in the chat after it is (three testers of three, 2026-12-31): said so that it holds before and after. */
const NOT_YET = /\b(?:It|This)(?: is not|'s not|’s not| isn't| isn’t) in (?:the|your) bank yet\b/g;

export function inline(said: string, line = said): ReactNode[] {
  const text = said.replace(NOT_YET, "It goes in the bank when you press Add to bank");
  const out: ReactNode[] = [];
  // \x60 is the backquote: written so, the file's backquotes all pair up as template strings, which
  // the word check (tests/test_page_registry.py) relies on to tell words on screen from code.
  // Maths before bold: a * inside a formula is no mark.
  // $x^2$ too, by the usual rule: no space inside the dollars and no digit after them, so "$5 and $6" stays money.
  const re = /(\\\(.+?\\\)|\\\[.+?\\\]|\$\$.+?\$\$|\$(?=[^\s$])[^$\n]*?[^\s$\\]\$(?!\d)|\$[^\s$\d]\$|\*\*(?:[^*]|\\\(.+?\\\))+\*\*|\x60[^\x60]+\x60)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(...plain(text.slice(last, m.index), last, line));
    const t = m[0];
    if (/^(\\[([]|\$\$)/.test(t)) out.push(<Maths key={m.index} tex={t.slice(2, -2)} display={!t.startsWith("\\(")} />);
    else if (t.startsWith("$")) out.push(<Maths key={m.index} tex={t.slice(1, -1)} />);
    else if (t.startsWith("**")) out.push(<b key={m.index}><QuestionTitle title={t.slice(2, -2)}>{inline(t.slice(2, -2), line)}</QuestionTitle></b>);
    else {
      const code = t.slice(1, -1);
      const drawn = <code>{code}</code>;
      out.push(PATH_IN_TEXT.exec(code)?.[0] === code ? <QuestionPath key={m.index} path={code} line={line}>{drawn}</QuestionPath>
        : <code key={m.index}>{code}</code>);
    }
    last = m.index + t.length;
  }
  if (last < text.length) out.push(...plain(text.slice(last), last, line));
  return out;
}

/* The words between the marks: a question's file is shown as the question, its title in quotes is a link (QuestionPath.tsx). */
function plain(text: string, at: number, line: string): ReactNode[] {
  const quoted = QUOTED.exec(text);
  if (quoted) {
    const end = quoted.index + quoted[0].length;
    return [...plain(text.slice(0, quoted.index), at, line),
      <QuestionTitle key={`title-${at + quoted.index}`} title={quoted[1]}>{quoted[0]}</QuestionTitle>,
      ...plain(text.slice(end), at + end, line)];
  }
  const out: ReactNode[] = [];
  let rest = text;
  for (let m = PATH_IN_TEXT.exec(rest); m; m = PATH_IN_TEXT.exec(rest)) {
    const from = at + text.length - rest.length;
    if (m.index) out.push(...markTerms(unescapeMarks(rest.slice(0, m.index)), from));
    out.push(<QuestionPath key={`path-${from + m.index}`} path={m[0]} line={line}>{m[0]}</QuestionPath>);
    rest = rest.slice(m.index + m[0].length);
  }
  if (rest) out.push(...markTerms(unescapeMarks(rest), at + text.length - rest.length));
  return out;
}

/* Markdown's escapes outside `code`: an agent writes "42\*x^5" so the star isn't read as italics, and
   the backslash showed (tester D, 2026-12-04). Only \* \_ \#: a backslash before anything else stays,
   so LaTeX's \( \) and Maxima's own backslashes are untouched. */
function unescapeMarks(text: string): string {
  return text.replace(/\\([*_#])/g, "$1");
}

// --- The cards ------------------------------------------------------------------------------

function KindCard({ kind, right, live, aria, children }: { kind: string; right?: ReactNode; live?: boolean; aria?: string; children: ReactNode }) {
  return (
    <section className={live ? "card-kind card-kind--live" : "card-kind"} aria-label={aria ?? kind}>
      <div className="card-kind__head"><span className="eyebrow">{kind}</span>{right}</div>
      <div className="card-kind__body">{children}</div>
    </section>
  );
}

/* The plan the Planner locked in, in plain words, with the plan as it wrote it one click away, and its editor
   (`editOnPage`: the page beside has the way to it, so not twice). */
function PlanCard({ row, editOnPage }: { row: Extract<Row, { kind: "plan" }>; editOnPage?: boolean }) {
  return (
    <KindCard kind="Plan" aria="The Planner's plan" right={<span className="small muted">locked in</span>}>
      <dl className="plan-rows">
        {row.sections.map(([label, text], i) => <PlanRow key={i} label={label} text={text} />)}
      </dl>
      <details className="thinking"><summary>The plan as the Planner wrote it</summary><div className="thinking__text">{row.plan}</div></details>
      {row.where && !editOnPage ? (
        <div className="row-s"><Button size="sm" kind="quiet" icon="plan" to={planHref(row.where.bank, row.where.path, row.where.branch)}>Edit the plan</Button></div>
      ) : null}
    </KindCard>
  );
}

function PlanRow({ label, text }: { label: string; text: string }) {
  return <><dt>{label}</dt><dd><Prose text={text} /></dd></>;
}

/* A plan the Planner wrote inside its message: a short card, folded, its parts in plain words (not the raw headings). */
function PlanInMessage({ sections }: { sections: [string, string][] }) {
  return (
    <details className="plan-in-message">
      <summary><Icon name="plan" /><span>The plan, in {sections.length} part{sections.length === 1 ? "" : "s"}</span></summary>
      <dl className="plan-rows">{sections.map(([label, text], i) => <PlanRow key={i} label={label} text={text} />)}</dl>
    </details>
  );
}

/* One build round: its steps, the thinking folded inside them, and elapsed time while it runs. */
function BuildCard({ row, now, live, stopping }: { row: Extract<Row, { kind: "build" }>; now: number; live: { agent: string; text: string } | null; stopping: boolean }) {
  const running = row.steps.some((s) => s.state === "current");
  const started = row.startedAt ? Date.parse(row.startedAt) : NaN;
  const ended = row.endedAt ? Date.parse(row.endedAt) : NaN;
  const seconds = Number.isFinite(started) ? ((Number.isFinite(ended) ? ended : now) - started) / 1000 : null;
  const failed = !running && row.steps.length > 0 && row.steps[row.steps.length - 1].state === "failed";
  return (
    <KindCard kind={row.round > 1 ? `Build ${row.round}` : "The build"} live={running} aria={`Build ${row.round}${running ? ", in progress" : ""}`}
      right={<span className="row-s">{seconds !== null ? <span className="run-pill__time">{clock(seconds)}</span> : null}
        {running ? (stopping ? <span className="muted small">Stopping after this step…</span> : null) : failed ? <span className="small bad">didn't pass</span> : null}</span>}>
      {row.steps.length ? (
        <ol className="steps">
          {row.steps.map((s) => <StepView key={s.key} step={s} live={s.state === "current" ? live : null} stopping={stopping} />)}
        </ol>
      ) : <p className="muted small">Starting the build…</p>}
      {row.notes.length ? (
        <ul className="build-notes" aria-label="Your notes">
          {row.notes.map((n) => (
            <li key={n.key} className="small">
              <b>{n.by === "orchestrator" ? "The Coordinator's" : "Your"} note to the {n.to === "author" ? "AI author" : "Planner"}</b>{" "}
              <span className="muted">· {n.read ? "read" : n.to === "author" ? "it reads it at its next step" : "it reads it with the review"}</span>
              <div className="build-note__text">{n.text}</div>
            </li>
          ))}
        </ul>
      ) : null}
    </KindCard>
  );
}

function StepView({ step, live, stopping }: { step: Step; live: { agent: string; text: string } | null; stopping: boolean }) {
  return (
    <li className={`step step--${step.state}`}>
      <span className="step__icon" aria-hidden="true">{step.state === "done" ? "✓" : step.state === "failed" ? "✕" : step.state === "again" ? "↻" : ""}</span>
      <div>
        <span>{step.text}</span>
        <span className="sr-only">{step.state === "current" ? " (under way)" : step.state === "failed" ? " (failed)" : step.state === "done" ? " (done)" : ""}</span>
        {step.quote ? <StepQuote text={step.quote} /> : null}
        {step.thought ? <ThoughtFold thought={step.thought} /> : null}
        {step.detail ? <details className="thinking"><summary>{step.fold ?? "Show"}</summary><div className="thinking__text">{step.detail}</div></details> : null}
        {step.state === "current" && stopping ? <p className="small muted">Stopping after this step</p> : null}
        {live && !stopping ? <div style={{ marginTop: 6 }}><LiveThinking who={live.agent === "retriever" ? "retriever" : "author"} text={live.text} /></div> : null}
      </div>
    </li>
  );
}

/*
 * STACK's words on a step that failed: a few lines, the rest behind Show all (Michele, 2026-11-25:
 * the question tests that failed, on every deployed variant, filled the chat round after round).
 */
const QUOTE_SHORT = 240;
function StepQuote({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  const long = text.length > QUOTE_SHORT;
  return (
    <div className={long && !open ? "step__quote step__quote--short" : "step__quote"}>
      <span>{text}</span>
      {long ? (
        <div className="step__quote-more">
          <Button kind="quiet" size="sm" expanded={open} onClick={() => setOpen(!open)}>{open ? "Show less" : "Show all"}</Button>
        </div>
      ) : null}
    </div>
  );
}

/* A score in a few words, for a question: "full marks", "no marks", "0.5 of 1". */
function marksShort(score: string | null): string {
  if (score === null || score === undefined || score === "") return "no marks (it refuses the answer as invalid)";
  const n = Number(score);
  if (n === 1) return "full marks";
  if (n === 0) return "no marks";
  return Number.isFinite(n) ? `${n} of 1` : score;
}

/* A score in words: 1 is full marks, 0 is no marks. */
export function marksWords(score: string | null): string {
  if (score === null || score === undefined || score === "") return "nothing (the answer was refused as invalid)";
  const n = Number(score);
  if (n === 1) return "full marks (1)";
  if (n === 0) return "no marks (0)";
  return Number.isFinite(n) ? `${n} of 1` : score;
}

/* STACK's facts about the draft under review. The Planner's own words follow as its messages. */
function ReviewCard({ row }: { row: Extract<Row, { kind: "review" }> }) {
  const n = row.observations.length;
  return (
    <KindCard kind={row.translation ? "Review of the translations" : `Review of draft ${row.round}`}
      aria={row.translation ? "Review of the translations" : `Review of draft ${row.round}`}>
      <h3 className="eyebrow">From STACK</h3>
      <ul className="fact-list">
        <li><span className={row.buildPassed ? "ok" : "bad"}><Icon name={row.buildPassed ? "check" : "alert"} /></span>
          {row.buildPassed ? "It builds, and its question tests ran" : "It didn't pass STACK's tests"}</li>
        {row.buildPassed ? (
          <li><span className={n ? "bad" : "ok"}><Icon name={n ? "alert" : "check"} /></span>
            {n ? `${n} question test${n === 1 ? "" : "s"} got a different mark from the one planned: ${n === 1 ? "it needs" : "they need"} your decision`
              : "Every question test got the mark planned"}</li>
        ) : null}
      </ul>
    </KindCard>
  );
}

// --- The review's marks and buttons (pinned while the review is open) ----------------------------

function ReviewDecisions({ conversation, state, onAskForChanges, onEditByHand, withEditByHand = true }: {
  conversation: ConversationData; state: SittingState; onAskForChanges: (text?: string) => void; onEditByHand?: () => void;
  withEditByHand?: boolean;
}) {
  const review = state.conversation.review!;
  const navigate = useNavigate();
  // Edit by hand: a page's own way if it gives one, else the editor on this question, which opens
  // its open draft (Michele, 2026-10-28: no page ever gave one, so after three failed rounds the
  // only way on was another round).
  const { bank_name: bank, relative_path: path } = state.conversation.question;
  const editByHand = !withEditByHand ? undefined : onEditByHand ?? (bank && path ? () => navigate(editHref(bank, path)) : undefined);
  // See the draft: its page, with the preview (Michele, 2026-11-09: in the chat's own window there was
  // no way to the question being reviewed). Left out on that page itself; from the chat's own window it
  // moves the app's window there and brings that window forward (this code runs in the app's window).
  const location = useLocation();
  const away = !!useChatWindow();
  const draftPage = bank && path ? draftHref(bank, path) : null;
  const onDraftPage = !!draftPage && !away && location.pathname + location.search === draftPage;
  // Nor on the AI page, which shows it just below.
  const seeDraft = draftPage && !onDraftPage && withEditByHand ? () => { navigate(draftPage); if (away) window.focus(); } : undefined;
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [dialog, setDialog] = useState<"discard" | null>(null);
  const waiting = state.state === "waiting_for_user" && state.prompt_kind === "chat";
  const closes = useIssuesItCloses(conversation, bank ?? "", state.conversation.question.branch_name ?? "");
  const obs = review.observations;
  // One rule with the page's line (ConversationPage's stateOf): an answer is left while it has no
  // verdict; a "No" is answered, and asks for changes instead.
  const left = obs.filter((o) => !o.verdict).length;
  const bugs = obs.filter((o) => o.verdict === "bug").length;
  const findings = review.findings ?? [];
  const unjudged = findings.filter((f) => !f.verdict).length;
  const defects = findings.filter((f) => f.verdict === "defect").length;
  const addReason = !review.build_passed ? "It didn't pass STACK's tests: ask for changes, or keep it as a draft"
    : bugs ? "A marking mistake can't go into the bank. Send it to be fixed, or say it's right after all"
      : left ? `Confirm ${left} answer${left === 1 ? "" : "s"} first`
        : defects ? "A student found a real problem. Send it to be fixed, or say it isn't one"
          : unjudged ? `Wait for the Planner's verdict on ${unjudged} finding${unjudged === 1 ? "" : "s"}, or give yours`
            : !waiting ? "Wait until the Planner has answered" : undefined;
  // Nothing in them for the person (every finding judged, none a problem): one line, so the question comes first.
  const settled = !left && !bugs && !defects && !unjudged;
  const [folded, setFolded] = useReviewFolded(review.id, settled);
  const hideButton = <Button kind="quiet" size="sm" expanded onClick={() => setFolded(true)}
    label="Hide the answers to confirm and the students' findings">Hide</Button>;
  const judge = async (f: Finding, verdict: FindingVerdict) => {
    setProblem(null);
    const refused = await conversation.send({ type: "mark", review: review.id, finding: f.number, verdict });
    if (refused) setProblem(refused);
  };

  const mark = async (o: Observation, verdict: "intended" | "bug" | "") => {
    setProblem(null);
    const refused = await conversation.send({ type: "mark", review: review.id, testcase: o.testcase, prt: o.prt_name, verdict });
    if (refused) setProblem(refused);
  };
  // What the person marked to fix, as words to the Planner: the marks they said No to and the findings
  // standing as real problems (theirs, or the Planner's not overruled).
  const toFix = [...obs.filter((o) => o.verdict === "bug").map(fixText),
    ...findings.filter((f) => f.verdict === "defect").map(findingText)];
  const fixMessage = toFix.length ? changesText(toFix) : "";
  // Fix these and build again (Michele, 2026-12-04: "when I've finished marking the problems I shouldn't
  // have to write in the chat to go on; buttons should be enough"). It sends the message above as the
  // person's reply, at once: the Planner still writes the AI author's fix (a REJECT's feedback is its
  // words, agents/interface_decision.py), so this is a reply, not a button decision. Ask for changes
  // stays, for the person's own words, and starts from the same message.
  const sendFixes = async () => {
    setBusy("fix");
    setProblem(null);
    const refused = await conversation.send({ type: "reply", text: fixMessage, images: [], materials: [] });
    setBusy(null);
    if (refused) setProblem(refused);
  };
  // The Planner itself would change something first: one press agrees, instead of typing yes in the chat.
  const plannerObjects = review.planner_says === "objects" && !toFix.length && review.build_passed;
  const makeItsChange = async () => {
    setBusy("change");
    setProblem(null);
    const refused = await conversation.send({ type: "reply", text: SEND_IT_BACK, images: [], materials: [] });
    setBusy(null);
    if (refused) setProblem(refused);
  };
  const decide = async (decision: "keep" | "discard") => {
    setBusy(decision);
    setProblem(null);
    const refused = await conversation.send({ type: "decide", review: review.id, decision });
    setBusy(null);
    setDialog(null);
    if (refused) setProblem(refused);
  };

  return (
    <div className="stack-s">
      {seeDraft ? (
        <p className="review-see small row-s"><span className="muted">The draft under review:</span>
          <Button kind="quiet" size="sm" icon="eye" onClick={seeDraft}>{verbLabel("see_draft")}</Button></p>
      ) : null}
      {/* The cards fold away under one line, so the conversation keeps the panel (Michele, 2026-11-25: the
          answers to confirm filled the chat). Folded, the line still says how many wait, and Add to bank's
          reason says what is left. */}
      {folded && (obs.length || findings.length) ? (
        <div className="review-fold row-s">
          {settled ? <span className="small muted">{[obs.length ? `${obs.length} answer${obs.length === 1 ? "" : "s"} confirmed` : "",
            findings.length ? `The practice students tried it: ${findings.length} remark${findings.length === 1 ? "" : "s"}, ${plannerObjects
              ? "and the Planner would change something first: its last words say what" : "none a real problem"}` : ""]
            .filter(Boolean).join(" · ")}.</span> : <span className="eyebrow">{[obs.length ? `Answers to confirm (${left} left)` : "",
            findings.length ? `What the students found (${unjudged} without a verdict)` : ""].filter(Boolean).join(" · ")}</span>}
          <Button kind="quiet" size="sm" expanded={false} onClick={() => setFolded(false)}>Show</Button>
        </div>
      ) : null}
      {!folded && obs.length ? (
        <div className="review-fold row-s"><h2 className="eyebrow">Answers to confirm ({left} left)</h2>{hideButton}</div>
      ) : null}
      {folded ? null : obs.map((o) => <MarkCard key={`${o.testcase}|${o.prt_name}`} o={o} onMark={(v) => mark(o, v)} />)}
      {!folded && findings.length ? (
        <div className="review-fold row-s"><h2 className="eyebrow">What the practice students found{unjudged ? ` (${unjudged} still to judge)` : ""}</h2>
          {obs.length ? null : hideButton}</div>
      ) : null}
      {folded ? null : findings.map((f) => <FindingCard key={f.number} f={f} onJudge={(v) => judge(f, v)} />)}
      <div className="decision-bar">
        {/* The review is the decision: Add to bank asks again only when it has something to say (it closes an issue). */}
        <div className="btn-group">
          {plannerObjects ? (
            <Button kind="primary" onClick={makeItsChange} disabled={!waiting} loading={busy === "change"} loadingLabel="Sending…"
              title="The Planner sends the change it proposes to the AI author, and a new build starts">
              {verbLabel("make_its_change")}</Button>
          ) : null}
          {/* A build that didn't pass can't go in: no Add to bank beside it, and asking for changes is the
              way on (team run 2, 2026-11-01: the two side by side read as a contradiction). */}
          {review.build_passed ? (
            <AddToBank target={{ kind: "review", sitting: conversation.id, review: review.id, send: conversation.command, bank: bank ?? undefined }}
              kind={plannerObjects ? "secondary" : undefined}
              disabled={addReason} closes={closes ?? []} reading={!closes} announce={false} share={bank && path ? { bank, paths: [path] } : undefined} />
          ) : null}
          {toFix.length ? (
            <Button kind="primary" onClick={sendFixes} disabled={!waiting} reason={waiting || busy === "fix" ? undefined : "Wait until the Planner has answered"} loading={busy === "fix"} loadingLabel="Sending…"
              title="The Planner sends what you marked to the AI author, and a new build starts">
              {verbLabel("fix_and_build")}</Button>
          ) : null}
          <Button kind={review.build_passed || toFix.length ? undefined : "primary"} onClick={() => onAskForChanges(fixMessage || undefined)}
            disabled={!waiting}>{verbLabel("ask_for_changes")}</Button>
        </div>
        <p className="small row-s">
          <Button kind="quiet" size="sm" disabled={!waiting} loading={busy === "keep"} loadingLabel="Keeping…" onClick={() => decide("keep")}>{verbLabel("keep_as_draft")}</Button>
          <span aria-hidden="true">·</span>
          <Button kind="quiet" size="sm" disabled={!waiting} onClick={() => setDialog("discard")}>Discard this draft</Button>
          {editByHand ? <><span aria-hidden="true">·</span><Button kind="quiet" size="sm" icon="edit" onClick={editByHand}>{verbLabel("edit_by_hand")}</Button></> : null}
        </p>
        {problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
      </div>
      {dialog === "discard" ? (
        <Dialog title="Discard this draft?" alert onClose={() => setDialog(null)}
          foot={<><Button onClick={() => setDialog(null)}>Keep it</Button>
            <Button kind="danger" loading={busy === "discard"} loadingLabel="Discarding…" onClick={() => decide("discard")}>Discard</Button></>}>
          <p>Your bank keeps its current version. The draft's work is deleted.</p>
        </Dialog>
      ) : null}
    </div>
  );
}

/*
 * Whether a review's cards are folded away: per review, and the same for every panel drawing it
 * (the chat beside a page, the AI author's page, the chat's own window), so moving the chat
 * keeps it. Only for this tab's run. `atFirst`: folded until the person says otherwise.
 */
const foldedReviews = new Map<string | number, boolean>();
const foldListeners = new Set<() => void>();
function useReviewFolded(review: string | number, atFirst: boolean): [boolean, (folded: boolean) => void] {
  const [, redraw] = useState(0);
  useEffect(() => {
    const listener = () => redraw((n) => n + 1);
    foldListeners.add(listener);
    return () => { foldListeners.delete(listener); };
  }, []);
  const set = (folded: boolean) => {
    foldedReviews.set(review, folded);
    foldListeners.forEach((l) => l());
  };
  return [foldedReviews.get(review) ?? atFirst, set];
}

/*
 * The issues adding this draft closes, said in Add to bank's confirm: only for a sitting that
 * began from an issue, read from the bank's drafts (the 5-second store To do uses).
 */
function useIssuesItCloses(conversation: ConversationData, bank: string, branch: string): number[] | null {
  // Any question on a draft: the draft says which issues it closes. Not only one whose first message names
  // an issue: a batch question's first message is the Coordinator's, and its dialog lost "It closes issue #N" (2026-12-04).
  const onDraft = useMemo(() => originOf(conversation.events).how === "draft", [conversation.events]);
  const [closes, setCloses] = useState<number[] | null>(null);   // null: not read yet
  useEffect(() => {
    if (!onDraft || !bank || !branch) return;
    let live = true;
    readDrafts(bank).then(({ drafts }) => {
      const draft = drafts.find((d) => d.branch === branch);
      if (live) setCloses((draft?.requests ?? []).filter((r) => r.closes).map((r) => r.number));
    }, () => { if (live) setCloses([]); });
    return () => { live = false; };
  }, [onDraft, bank, branch]);
  return onDraft && bank && branch ? closes : [];
}

/*
 * A test's answer as the student typed it, a little closer to how maths is written: the input's
 * name and quotes left out, "*" as a dot and "^2" raised. It stays what the test typed: a test can
 * type an expression of the question's own variables (ev(expand(ta1),simp)), which only STACK can
 * turn into the variant's numbers.
 */
function AnswerAsMaths({ entered }: { entered: string }) {
  const values = [...entered.matchAll(/(\w+)='((?:[^'\\]|\\.)*)'/g)].map((m) => m[2]);
  const shown = values.length ? values : [entered];
  return (
    <span className="mark-answer">
      {shown.map((value, i) => (
        <span key={i}>{i ? <span className="muted"> and </span> : null}{mathsPieces(value)}</span>
      ))}
    </span>
  );
}

function mathsPieces(value: string): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /\^(\([^()]*\)|[A-Za-z0-9.]+)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  const plain = (text: string) => text.replace(/\*/g, "·");
  while ((m = re.exec(value))) {
    if (m.index > last) out.push(plain(value.slice(last, m.index)));
    out.push(<sup key={m.index}>{plain(m[1].replace(/^\((.*)\)$/, "$1"))}</sup>);
    last = m.index + m[0].length;
  }
  if (last < value.length) out.push(plain(value.slice(last)));
  return out;
}

/* The answer's values without the input's names and quotes: "ans1='x^2+1'" -> "x^2+1". */
function answerValues(entered: string): string {
  const values = [...entered.matchAll(/(\w+)='((?:[^'\\]|\\.)*)'/g)].map((m) => m[2]);
  return values.length ? values.join(" and ") : entered;
}

/* The test's own words, as the middle of a sentence: "The expanded form (…)" -> "the expanded form (…)". */
function asPhrase(description: string): string {
  const text = description.trim().replace(/[.\s]+$/, "");
  return /^[A-Z][a-z]/.test(text) ? text.charAt(0).toLowerCase() + text.slice(1) : text;
}

/* A student's finding the person (or the Planner) holds a real problem, in a line of the message to fix. */
function findingText(f: Finding): string {
  return `${f.number} (${f.student_title}): ${f.why_wrong.trim()}`;
}

/* What Make the Planner's change sends (agents/batch.py's SEND_IT_BACK, the same words). */
const SEND_IT_BACK = "Yes, send it back with the change you propose, keeping the draft, and build it again.";

/* The message Fix these and build again sends, and Ask for changes starts from: what was marked, then the ask. */
function changesText(problems: string[]): string {
  return ["Please fix what I marked, and build it again:", ...problems.map((p) => `- ${p}`),
    "If you proposed a fix above, send it to the AI author."].join("\n");
}

/*
 * One mark the person said No to, as a line of the message to fix (it used to go into the reply box on
 * No; since 2026-12-04 Fix these and build again sends it, with the rest). In the teacher's words: the
 * test's description when it has one, else the answer as typed; no test number or tree name (the walk
 * round of 2026-10-30).
 */
function fixText(o: Observation): string {
  const who = o.description ? `A student who gives ${asPhrase(o.description)}`
    : `A student who answers ${o.entered ? answerValues(o.entered) : "nothing"}`;
  // The marking was right and the test typed another answer, reduced by STACK: three rounds went by on it (T20, 2026-12-30).
  const typed = o.description && o.entered ? ` Its question test types ${answerValues(o.entered)}: if that isn't the answer described, mend the test, not the marking.` : "";
  return `${who} should get ${marksWords(o.expected_score)}, but STACK gives ${marksWords(o.observed_score)}.${typed}`;
}

/*
 * One answer to confirm (walk S1 #2: "A student types ans1='ev(expand(ta1), simp)' (test 4,
 * prt_ans1) ... Is STACK's mark what you want?" was a question a teacher couldn't answer). Now:
 * the answer as maths, what STACK gives it and what was planned, and the question in plain
 * words; the test's and PRT's names under Details. Yes keeps STACK's mark ("intended"), No sends
 * it back to be fixed ("bug"), as before. The walk round of 2026-10-30: an answer the test types
 * as STACK code (ev(expand(ta1), simp)) still asked a teacher to judge code, so the test's own
 * description comes first when it has one, and the code goes under Details.
 */
function MarkCard({ o, onMark }: { o: Observation; onMark: (v: "intended" | "bug" | "") => void }) {
  const gets = marksShort(o.observed_score);
  const answer = o.description ? <>A student gives <b>{asPhrase(o.description)}</b></>
    : <>A student answers {o.entered ? <AnswerAsMaths entered={o.entered} /> : <span className="muted">nothing</span>}</>;
  // Answered: one line, so the chat above keeps its room (Michele, 2026-11-09: the judged cards
  // filled the chat's window); the rest under Details.
  if (o.verdict === "intended" || o.verdict === "bug") {
    const yes = o.verdict === "intended";
    return (
      <div className={["mark-card mark-card--folded", yes ? "is-yes" : "is-no"].join(" ")}>
        <p className="row-s small"><span className={yes ? "ok" : "bad"}><Icon name={yes ? "check" : "alert"} /></span>
          <span>{answer}: {yes ? <>yes, it gets {gets}.</> : <>no, this goes back to the AI author with Fix these and build again, or Ask for changes.</>}</span>
          <Button kind="quiet" size="sm" onClick={() => onMark("")}>Undo</Button></p>
        <details className="small mark-card__details">
          <summary>Details</summary>
          <p className="muted">STACK gives it {gets}; the plan expected {marksShort(o.expected_score)}. Question test {o.testcase},
            marked by {o.prt_name}. As the test types it: <code>{o.entered || "(nothing)"}</code>.</p>
        </details>
      </div>
    );
  }
  return (
    <div className="mark-card">
      <p>{answer}.</p>
      <p className="small">STACK gives it <b>{gets}</b>; the plan expected {marksShort(o.expected_score)}.</p>
      {o.invalid ? (
        <>
          <p className="small">STACK refuses this answer as invalid, so this can only be fixed.</p>
          <div className="btn-group"><Button size="sm" onClick={() => onMark("bug")}>Fix it</Button></div>
        </>
      ) : (
        <>
          <p className="small"><b>Should this answer get {gets}?</b></p>
          <div className="btn-group">
            <Button size="sm" onClick={() => onMark("intended")} label={`Yes, that mark is right: ${gets}`}>Yes, that mark is right</Button>
            <Button size="sm" onClick={() => onMark("bug")} >No, fix the marking</Button>
          </div>
        </>
      )}
      <details className="small mark-card__details">
        <summary>Details</summary>
        <p className="muted">Question test {o.testcase}, marked by {o.prt_name}. As the test types it: <code>{o.entered || "(nothing)"}</code>
          {o.description ? <> (<AnswerAsMaths entered={o.entered} />)</> : null}.
          The test expected {marksWords(o.expected_score)}; STACK gave {marksWords(o.observed_score)}.</p>
      </details>
    </div>
  );
}

/* One student's finding: what it tried, what STACK did, the Planner's verdict, and the person's say. */
function FindingCard({ f, onJudge }: { f: Finding; onJudge: (v: FindingVerdict) => void }) {
  const answers = Object.entries(f.answers ?? {});
  const said = (v: FindingVerdict) => (v === "defect" ? "a real problem" : "not a problem");
  // Judged by the person: one line, the finding itself under Details (as MarkCard's answered card).
  if (f.person_verdict) {
    const fine = f.person_verdict === "not_a_defect";
    return (
      <div className={["mark-card mark-card--folded", fine ? "is-yes" : "is-no"].join(" ")}>
        <p className="row-s small"><span className={fine ? "ok" : "bad"}><Icon name={fine ? "check" : "alert"} /></span>
          <span><b>{f.number}</b> <span className="muted">({f.student_title})</span>: you said {said(f.person_verdict)}.</span>
          <Button kind="quiet" size="sm" onClick={() => onJudge("")}>Undo</Button></p>
        <details className="small mark-card__details">
          <summary>Details</summary>
          {answers.length ? <p>Answered {answers.map(([k, v]) => <span key={k}><code>{v}</code> <span className="muted">({k})</span> </span>)}</p> : null}
          <p>{f.why_wrong}</p>
          {f.engine ? <pre className="mono small">{f.engine}</pre> : null}
          {f.planner_verdict ? <p>Planner: <b>{said(f.planner_verdict)}</b>{f.planner_reason ? ` — ${f.planner_reason}` : ""}</p> : null}
        </details>
      </div>
    );
  }
  return (
    <div className={["mark-card", f.verdict === "not_a_defect" && "is-yes", f.verdict === "defect" && "is-no"].filter(Boolean).join(" ")}>
      <p><b>{f.number}</b> <span className="muted small">(tried by an AI student, the {f.student_title}, on variant {f.variant})</span></p>
      {answers.length ? <p className="small">Answered {answers.map(([k, v]) => <span key={k}><code>{v}</code> <span className="muted">({k})</span> </span>)}</p> : null}
      <p className="small">{f.why_wrong}</p>
      {f.engine ? <details className="small"><summary>What STACK did</summary><pre className="mono small">{f.engine}</pre></details> : null}
      <p className="small">{f.planner_verdict
        ? <>Planner: <b>{said(f.planner_verdict)}</b>{f.planner_reason ? ` — ${f.planner_reason}` : ""}</>
        : <span className="muted">The Planner hasn't judged it yet.</span>}</p>
      {f.person_verdict ? (
        <p className="row-s small">You said: {said(f.person_verdict)}.
          <Button kind="quiet" size="sm" onClick={() => onJudge("")}>Undo</Button></p>
      ) : (
        <div className="btn-group">
          <Button size="sm" onClick={() => onJudge("defect")}>It's a real problem</Button>
          <Button size="sm" onClick={() => onJudge("not_a_defect")}>It isn't</Button>
        </div>
      )}
    </div>
  );
}

// --- The foot: whatever the sitting waits for ---------------------------------------------------

/* Pages Build it doesn't leave: the question's own, and those with fields to type in. */
const TYPING_PAGES = new Set(["conversation", "plan", "editor", "blank_question", "quiz_editor", "new_quiz", "rules", "settings", "setup"]);

function Foot({ sitting, who, reply, dock, bank, inputId, text, setText, composerRef, attachments, buildOnPage }: {
  sitting: ConversationData | null; who: Who; dock?: DockParts; bank: string; inputId: string; buildOnPage?: boolean;
  reply: (text: string, images: ImageText[], materials: string[]) => Promise<string | null>;
  text: string; setText: (t: string) => void; composerRef: React.RefObject<HTMLTextAreaElement | null>;
  attachments: Attachments;
}) {
  const state = sitting?.state ?? null;
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [problem, setProblem] = useState<string | null>(null);
  const [queued, setQueued] = useState(false);   // sent too early: it goes when it can (WhenReady)
  const [busy, setBusy] = useState(false);
  // Stop means everything: a message waiting its turn went as soon as the first had stopped, and a second press stopped
  // it too, unread (T25, 2026-12-29). It stays in the box, and the page says so.
  const [held, setHeld] = useState(false);
  const [early, setEarly] = useState(false);   // Enter pressed while nothing can be sent: said why, once (2026-12-30)
  const stopped = state?.state === "stopping" || state?.state === "stopped";
  const [wasStopped, setWasStopped] = useState(stopped);   // at the moment it stops: what is written to a stopped one later goes
  if (stopped !== wasStopped) {
    setWasStopped(stopped);
    if (stopped && queued) { setQueued(false); setHeld(true); }
  }
  // Similar questions wait for the person's choice on the question's page (chat/SimilarQuestions.tsx):
  // no Build it beside them, one decision at a time (it comes back after the choice).
  const events = sitting?.events;
  // A plan to build: one saved here, or the draft opened with its own. Before that, no Build it (2026-12-28:
  // it stood under the Planner's first question, with nothing written yet).
  const hasPlan = useMemo(() => (events ?? []).some((e) => e.event === "plan_saved" || e.event === "question_preview"), [events]);
  const choosing = useMemo(() => { const set = similarOf(events ?? []); return !!set && !set.settled; }, [events]);
  // Stop is the run pill's while this is the tab's conversation (docs/ui_restructure.md 2.5; the walk
  // round of 2026-10-30 found two Stops); in its own window the chat keeps its own, away from the bar.
  const tabs = useChat().sitting;
  const away = !!useChatWindow();
  const pillStops = !!sitting && tabs?.id === sitting.id && !away;
  // The cursor stays in the box once a message has gone (issue #61, Santiago, 2026-11: "I often find
  // myself typing nowhere"). While it is sent the box is disabled, and then drawn again as the
  // conversation moves on (no box while the first reply starts, a note box during a build), and each
  // time the cursor fell out of it; nothing gave it back. Given back whenever the box can take it and
  // the cursor is nowhere (or still on the Send just pressed, which stays focusable while it sends),
  // until the person clicks anywhere else or moves to another field or button.
  // In the box's own document: in the chat's own window, that window's.
  const cursorWanted = useRef(false);
  const ownWindow = useOwnWindow();
  useEffect(() => {
    const box = composerRef.current;
    if (!cursorWanted.current || !box || box.disabled) return;
    const at = box.ownerDocument.activeElement;
    if (at === box) return;
    const onSend = !!at && at.matches(".composer__send") && at.closest(".composer") === box.closest(".composer");
    if (at && at !== box.ownerDocument.body && !onSend) { cursorWanted.current = false; return; }
    box.focus({ preventScroll: true }); // never moves the page (an agent may just have opened another one)
  });
  useEffect(() => {
    const doc = ownWindow?.document ?? document;
    const elsewhere = (e: PointerEvent) => { if (e.target !== composerRef.current) cursorWanted.current = false; };
    doc.addEventListener("pointerdown", elsewhere, true);
    return () => doc.removeEventListener("pointerdown", elsewhere, true);
  }, [ownWindow, composerRef]);
  const live = isLive(state);
  if (!state && !dock) return <p className="muted small" role="status">Connecting…</p>;
  // No AI key: where to add one, and no message box (a live sitting still shows its own foot).
  if (dock && !live && !dock.aiReady) return <>{dock.noKey}</>;

  const run = async (go: () => Promise<string | null>, after?: () => void) => {
    setBusy(true);
    setProblem(null);
    const refused = await go();
    setBusy(false);
    if (refused) setProblem(refused);
    else after?.();
  };
  const command = (c: Parameters<ConversationData["send"]>[0]) => run(() => sitting!.send(c));
  // The question is seen being written on its own page. Pressed beside another page, three minutes went by with nothing to
  // look at (tester T55, 2026-12-30). A page where something may be half typed stays where it is.
  const build = () => run(() => sitting!.send({ type: "build" }), () => {
    const inBank = state?.conversation.question.bank_name || bank;
    if (inBank && !TYPING_PAGES.has(pageAt(pathname)?.page.id ?? "")) navigate(hrefFor("conversation", { bank: inBank, sitting: sitting!.id }));
  });
  const stopButton = <Button kind="stop" size="sm" icon="stop" onClick={() => command({ type: "stop" })}>Stop</Button>;
  const error = problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null;

  // While it works: what it does, and Stop. The dock keeps the message box (Send waits for its turn).
  let working: ReactNode = null;
  let sendWhy: string | undefined;
  let plannerWorks = false;
  // A message typed in the dock that started the Concierge: no draft and no Planner involved (yet).
  const plainChat = !!dock && !!state && !state.conversation.phase;
  if (state && (state.state === "working" || state.state === "created")) {
    const building = state.conversation.phase === "building";
    working = (
      <div className="spread">
        <p className="row-s small" role="status"><span className="pulse pulse--live" aria-hidden="true" />
          <span>{state.first_reply_pending ? (plainChat ? "Sending your message…" : "Making the draft, then the Planner reads your description…")
            : building ? (dock ? "Building." : state.activity || "Building…")
              : dock ? "Working…" : state.activity || "Working…"}</span></p>
        {pillStops ? null : stopButton}
      </div>
    );
    // While a build runs the box sends notes: the agents can't take a reply then.
    if (building && sitting) {
      return <>{working}<NoteComposer inputId={inputId} text={text} setText={(t) => { setText(t); setQueued(false); }} composerRef={composerRef}
        send={(note) => { cursorWanted.current = true; run(() => sitting.send(note), () => { setText(""); setQueued(false); }); }} waits={queued && !!text.trim()} busy={busy} problem={problem} setProblem={setProblem} /></>;
    }
    // While the Planner plans or reviews, a card beside may already ask the person for an answer
    // (confirm it there): the wait is for the Planner's reply, not theirs (polish B2).
    const plannerTurn = state.conversation.phase === "planning" || state.conversation.phase === "review";
    plannerWorks = plannerTurn;
    sendWhy = plannerTurn ? "Wait for the Planner's reply" : "Wait for the answer";
    if (!dock) return <>{working}{error}</>;
  } else if (state?.state === "stopping") {
    working = <p className="row-s small" role="status"><span className="pulse pulse--idle" aria-hidden="true" />Stopping after this step…</p>;
    sendWhy = "Wait until it has stopped";
    if (!dock) return working;
  } else if (state && !live && !dock) {
    return <p className="small muted">{state.state === "crashed" ? state.crash || "It stopped because of an error." : "This conversation is over."}</p>;
  } else if (live && state) {
    if (state.first_reply_pending) {
      return <p className="row-s small" role="status"><span className="pulse pulse--live" aria-hidden="true" />{plainChat ? "Sending your message…" : "Sending your description to the Planner…"}</p>;
    }
    if (state.prompt_kind === "build_pause") {
      return (
        <div className="continue-bar" role="group" aria-label="The next build waits">
          <p><b>The next build starts</b> when you say so, with the settings you agreed with the Planner.</p>
          <div className="btn-group"><Button kind="primary" loading={busy} onClick={() => command({ type: "continue" })}>Continue</Button>{stopButton}</div>
          {error}
        </div>
      );
    }
    if (state.prompt_kind === "yes_no") {
      return (
        <div className="stack-s">
          <p className="small"><b>Give this question up?</b> Your bank isn't changed, whatever you choose.</p>
          <div className="btn-group">
            <Button kind="primary" onClick={() => command({ type: "reply", text: "Keep the draft" })} loading={busy}>Keep the draft</Button>
            {originOf(sitting!.events).how !== "new"   // a new question was nothing before
              ? <Button onClick={() => command({ type: "reply", text: "Put it back as it was" })} disabled={busy}>Put it back as it was</Button> : null}
            <Button onClick={() => command({ type: "reply", text: "Delete the draft" })} disabled={busy}>Delete the draft</Button>
          </div>
          {error}
        </div>
      );
    }
  }

  // The message box: a reply when the sitting waits for one; in the dock, also the message that starts the next sitting.
  const waitingChat = live && state?.state === "waiting_for_user";
  const phase = waitingChat ? state!.conversation.phase : "";
  const review = phase === "review";
  const name = NAMES[who];
  const submit = () => {
    // Enter a moment too early did nothing, and said nothing (2026-12-28): the message goes when it can. To a Planner at work
    // too: "STOP: this is the wrong question" had nowhere to go for a minute (T36, 2026-12-31). Typing on takes it back.
    if (sendWhy) { if ((who === "concierge" || plannerWorks) && text.trim()) setQueued(true); else setEarly(true); return; }
    setEarly(false);
    if (attachments.reading) { setQueued(true); return; }
    setQueued(false);
    setHeld(false);
    if (!text.trim() && !attachments.images.length && !attachments.materials.length) { setProblem("Type a message first. Nothing was sent."); return; }
    cursorWanted.current = true;
    run(() => reply(text, attachments.images, attachments.materials), () => { setText(""); attachments.clear(); });
  };
  const dropZone = pasteAndDrop(attachments);
  return (
    <div className="composer">
      {working}
      {phase === "planning" && !choosing && !(buildOnPage && state!.conversation.ready_to_build) ? (
        // Building starts only from this button (or the orchestrator's press of it): it stands out
        // once the Planner says the plan is agreed and ready (2026-10-23).
        // The plan is a found question's, unchanged: Build it writes nothing, it uses that question (2026-12-03).
        state!.conversation.as_is_from ? (
          <div className="spread build-it build-it--ready" role="status">
            <span className="small row-s"><Icon name="check" /><span><b>“{state!.conversation.as_is_from}”, as it is.</b> Nothing new is
              written: STACK's checks and the students try it, then you review it.</span></span>
            <Button kind="primary" size="sm" loading={busy} loadingLabel="Starting…" onClick={build}>Use it as it is</Button>
          </div>
        ) : state!.conversation.ready_to_build ? (
          <div className="spread build-it build-it--ready" role="status">
            <span className="small row-s"><Icon name="check" /><span><b>The plan is ready.</b> Build it when you are.</span></span>
            <Button kind="primary" size="sm" loading={busy} loadingLabel="Starting…" onClick={build}>Build it</Button>
          </div>
        ) : !hasPlan ? null : (
          <div className="spread build-it build-it--quiet">
            <span className="small muted">Happy with the plan? The AI author builds it.</span>
            <Button kind="secondary" size="sm" loading={busy} loadingLabel="Starting…" onClick={build}>Build it</Button>
          </div>
        )
      ) : null}
      <AttachmentList attachments={attachments} />
      {dock?.sees ? <p className="chat-sees small" title="What the agent will be told is on your screen, with your next message">
        <span className="muted">Sees:</span> <span className="chat-sees__what">{dock.sees}</span></p> : null}
      <div className="composer__box" onDragOver={dropZone.onDragOver} onDrop={dropZone.onDrop}>
        <label className={review ? "label" : "sr-only"} htmlFor={inputId}>{review ? "Ask for changes" : `Message to the ${name}`}</label>
        <textarea id={inputId} ref={composerRef} className="textarea" rows={3} value={text} disabled={busy}
          placeholder={review ? "What should change?" : phase === "planning" ? `Reply to the ${name}…` : `Message to the ${name}…`}
          aria-invalid={problem === "Type a message first. Nothing was sent." || undefined}
          onChange={(e) => { setText(e.target.value); setQueued(false); setHeld(false); if (problem) setProblem(null); }} onPaste={dropZone.onPaste}
          onKeyDown={(e) => { if (isSendKey(e)) { e.preventDefault(); submit(); } }} />
      </div>
      {queued ? <WhenReady ready={!sendWhy && !attachments.reading} go={submit}
        why={attachments.reading ? "It goes as soon as the file is read." : plannerWorks ? "It goes as soon as the Planner has answered. Type on to take it back." : "It goes as soon as the answer is here."} /> : null}
      {early && sendWhy && text.trim() ? <p className="small muted" role="status">Not sent yet: {sendWhy[0].toLowerCase() + sendWhy.slice(1)}. Your words stay here.</p> : null}
      {held && text.trim() ? <p className="small muted" role="status">Stopped. This message wasn't sent: send it when you want.</p> : null}
      {error}
      <div className="composer__row">
        <span className="composer__tools"><AttachButton attachments={attachments} disabled={busy} /><MaterialPicker bank={bank} attachments={attachments} />
          {who === "concierge" ? <ModeSelect /> : null}<span className="small muted">{enterSends() ? "Enter sends" : "Ctrl+Enter sends"}</span></span>
        {/* Never the filled button in a review: that is Add to bank (one obvious step, walk S1 #2). */}
        <Button kind="secondary" size="sm" icon="send" className="composer__send" loading={busy} loadingLabel="Sending…" onClick={submit}
          disabled={!!sendWhy && !((who === "concierge" || plannerWorks) && text.trim()) || queued} reason={queued ? "It goes as soon as the answer is here" : sendWhy}>
          {review ? `Send to the ${name}` : "Send"}</Button>
      </div>
    </div>
  );
}

/* A message sent a moment too early: said under the box, and sent once `ready`. Typing on takes it back. */
function WhenReady({ ready, go, why }: { ready: boolean; go: () => void; why: string }) {
  const now = useRef(go);
  useEffect(() => { now.current = go; });
  useEffect(() => { if (ready) now.current(); }, [ready]);
  return <p className="row-s small muted" role="status"><span className="pulse pulse--live" aria-hidden="true" />{why}</p>;
}

/* While a build runs: a note to the AI author (read at its next step) or to the Planner (read with the review). */
function NoteComposer({ inputId, text, setText, composerRef, send, waits, busy, problem, setProblem }: {
  inputId: string; text: string; setText: (t: string) => void; composerRef: React.RefObject<HTMLTextAreaElement | null>;
  send: (note: { type: "note"; text: string; agent: "author" | "planner" }) => void;
  waits: boolean;   // written to the Planner a moment before the author took over: it goes with the review, unless sent now
  busy: boolean; problem: string | null; setProblem: (p: string | null) => void;
}) {
  const [to, setTo] = useState<"author" | "planner">("author");
  const empty = "Type a note first. Nothing was sent.";
  const submit = () => {
    if (!text.trim()) { setProblem(empty); return; }
    send({ type: "note", text, agent: to });
  };
  return (
    <div className="composer">
      <div className="composer__box">
        <label className="label" htmlFor={inputId}>Note to the {to === "author" ? "AI author" : "Planner"}</label>
        <textarea id={inputId} ref={composerRef} className="textarea" rows={2} value={text} disabled={busy}
          placeholder={to === "author" ? "It reads it at its next step, without stopping." : "It reads it with the review."}
          aria-invalid={problem === empty || undefined}
          onChange={(e) => { setText(e.target.value); if (problem) setProblem(null); }}
          onKeyDown={(e) => { if (isSendKey(e)) { e.preventDefault(); submit(); } }} />
      </div>
      {waits ? <p className="small muted" role="status">The author has started again: your message goes to the Planner after this build. Send it as a note to have it read now.</p> : null}
      {problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
      <div className="composer__row">
        <div className="seg" role="group" aria-label="Who the note is for">
          <button type="button" aria-pressed={to === "author"} onClick={() => setTo("author")}>AI author</button>
          <button type="button" aria-pressed={to === "planner"} onClick={() => setTo("planner")}>Planner</button>
        </div>
        <Button kind="secondary" size="sm" icon="send" className="composer__send" loading={busy} loadingLabel="Sending…" onClick={submit}>Send note</Button>
      </div>
    </div>
  );
}
