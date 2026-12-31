/*
 * The chat panel that travels from page to page (issue #6, part A): the tab's
 * conversation with the agents (chat/chat.tsx), drawn by the shell on the right of every
 * page, or by the AI author's page in its own column; one at a time, through
 * <Keep id="chat"> (shell/Keep.tsx), so it is never drawn again on a page change: the
 * text being typed, the place it was scrolled to and the stream stay as they were.
 *
 * Its states: open with nothing yet; no AI key (where to add one, no message box);
 * working (thinking in flight, Stop; typing allowed, Send waits); waiting (the message
 * box, or Yes/No, or Continue, as the sitting asks); building (Stop; typing allowed, Send
 * waits); a review (pinned, as on the AI author's page); an error (the red card in the
 * log, and the message box stays: the next message starts a new sitting); reconnecting,
 * and a refusal in the server's words. Hidden and shown again from the top bar; or in a
 * window of its own (chat/chatWindow.tsx), where Back into the app takes Hide's place.
 *
 * Since the UI restructure (docs/ui_restructure.md 8.6): one New chat (in sight, not again in
 * the menu); the list of past conversations steps aside as soon as a new question starts in
 * this tab's chat (walk S1 #1: after Start planning the Planner's message and Build it were
 * hidden behind it); a sitting the app stopped for a new question says so; and, beside any
 * page but the question's own, the last question's next steps after its ending.
 *
 * The polish of 2026-10-30: beside a page about something else, the head says what the
 * conversation is about ("About: <question>, <bank>", chat/subject.ts), so it is never taken for
 * that page; beside the AI page of its own conversation, its plan card leaves Edit the plan to the
 * page's; and the dock starts as a narrow rail (ChatRail, below): on the hand editor first, on every
 * page but the AI page, a plan and a batch since 2026-10-31.
 */
import { useEffect, useMemo, useState } from "react";
import { useLocation } from "react-router";
import { chatApi, type ChatConversationItem } from "../api";
import { bankInAddress, useBankQuestions } from "../bankData";
import { Badge, Button, Icon, MenuButton } from "../components/ui";
import { useDesktopSettings } from "../settings/parts";
import { useOwnWindow } from "../shell/Keep";
import { pageAt } from "../shell/pages";
import { useAiReady } from "./aiParts";
import { isLive } from "./conversation";
import { useChat } from "./useChat";
import { Monogram, NAMES, Panel } from "./ChatPanel";
import { focusWhenDrawn, useBringChatBack, useCompose, useOpenChatWindow } from "./chatWindow";
import { aboutSomethingElse } from "./subject";
import { joinedRows, nameFromPath, talkingTo } from "./transcript";

/* The empty chat's one line (Michele, 2026-10-30, docs/ui_restructure.md 9 Q4): what it can do, no greeting, no buttons. */
export const EMPTY_CHAT_LINE = "Ask me to write a question, change one, make a quiz, or find something in your bank.";

export function ChatDock({ hosted, onEditByHand, buildOnPage, reviewOnPage }: {
  hosted?: boolean;
  onEditByHand?: () => void;
  /* The page this chat sits on shows the review's cards itself (the AI page's ReviewOnPage). */
  reviewOnPage?: boolean;
  /* The page this chat sits on shows Build it itself (the AI page's plan card). */
  buildOnPage?: boolean;
}) {
  const chat = useChat();
  const { pathname, search } = useLocation();
  const bank = bankInAddress(pathname) ?? "";
  const desktop = useDesktopSettings();
  const [past, setPast] = useState<{ list: ChatConversationItem[] | null; problem: string | null } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const own = useOwnWindow();
  const openWindow = useOpenChatWindow();
  const bringBack = useBringChatBack();

  const state = chat.sitting?.state ?? null;
  const running = state && (state.state === "working" || state.state === "stopping") && state.conversation.phase === "building"
    ? chat.sitting!.id : null;
  // The sittings the app stopped because a new question started here (webapp/server/conversations.py).
  const sittings = chat.conversation?.sittings;
  const replaced = useMemo(() => new Set((sittings ?? []).filter((s) => s.replaced).map((s) => s.id)), [sittings]);
  // Recomputed with every event: the rows are pure and cheap next to the drawing.
  const rows = joinedRows(chat.transcript, running, replaced);

  // A key saved in the desktop app's Settings counts at once; otherwise the server's word.
  const aiReady = useAiReady() ?? true;

  // Beside the AI page of one of its own sittings: that page's plan card has Edit the plan (polish A4).
  const at = pageAt(pathname, search);
  const { subject } = chat;
  const planOnPage = hosted && !own && at?.page.id === "conversation" && subject.sittings.includes(at.params.sitting)
    ? `${at.params.sitting}:` : undefined;
  // Beside a page about something else: what the conversation is about, in its head (polish A3).
  const about = subject.path && subject.bank && aboutSomethingElse(pathname, search, subject)
    ? <AboutLine bank={subject.bank} path={subject.path} /> : undefined;
  // Its X folds it to the rail on every page, never away altogether, and the rail takes the focus the X had. (A button in the top
  // bar hid it whole: with the Overview's box it made three ways to one chat, and "which is which?", Michele, 2026-12-31.)
  const foldToRail = () => {
    if (chat.railHere) chat.setRailed(true); else chat.setPanelOpen(false);
    window.setTimeout(() => document.querySelector<HTMLButtonElement>(".chat-rail")?.focus(), 30);
  };

  const showPast = () => {
    setPast({ list: null, problem: null });
    chatApi.list().then((r) => setPast({ list: r.conversations, problem: null }),
      (e) => setPast({ list: null, problem: e instanceof Error ? e.message : String(e) }));
  };
  // The app just opened with no conversation for this tab: an empty chat, ready to type in. The
  // past ones are under "..." > Past conversations; opening on their list (2026-10-23) filled a
  // third of the first page with old conversations (Michele, 2026-10-31).
  // Something new started in this tab's chat (a conversation made or opened, a new sitting: Start
  // planning, Start working on this, Carry on): the list steps aside, so its first words and
  // Build it show (walk S1 #1). Only a new one: a sitting that ends doesn't close a list being read.
  const startedKey = `${chat.conversation?.id ?? ""}|${chat.sitting?.id ?? ""}`;
  const [lastStarted, setLastStarted] = useState(startedKey);
  if (startedKey !== lastStarted) {
    setLastStarted(startedKey);
    const [conversationNow, sittingNow] = startedKey.split("|");
    const [conversationBefore, sittingBefore] = lastStarted.split("|");
    if (past && ((conversationNow && conversationNow !== conversationBefore) || (sittingNow && sittingNow !== sittingBefore))) setPast(null);
  }
  // Asked to put the cursor in the message box (useChat's compose): the list steps aside, then the box takes it.
  const [composeSeen, setComposeSeen] = useState(chat.composeAsked);
  if (chat.composeAsked !== composeSeen) {
    setComposeSeen(chat.composeAsked);
    setPast(null);
  }
  useEffect(() => {
    if (!chat.composeAsked) return;
    // Once the panel and the box are drawn: the panel may only now be opening from the rail, or the chat
    // only now be ready (the app just opened). The dock's box is #composer.
    return focusWhenDrawn("#composer");
  }, [chat.composeAsked]);
  const startNew = () => { setPast(null); setProblem(chat.startNew()); };
  const openOne = async (id: string) => {
    const refused = await chat.open(id);
    if (refused) setPast((p) => (p ? { ...p, problem: refused } : p));
    else setPast(null);
  };

  // New chat in sight, not in a menu (Michele, 2026-10-23), and only there (the restructure: one New chat);
  // while one runs it says why not, in the panel.
  const menu = (
    <>
      <Button kind="quiet" size="sm" icon="plus" onClick={startNew}>New chat</Button>
      <MenuButton id="chat" right
        items={[
          { text: "Past conversations", icon: "clock", onSelect: showPast },
        ]}
        button={(open, toggle) => (
          <button type="button" className="icon-btn" aria-label="Conversations" title="Conversations" onClick={toggle}
            aria-expanded={open} aria-haspopup="menu"><Icon name="more" /></button>
        )} />
    </>
  );

  const noKey = (
    <div className="chat-nokey" role="status">
      {desktop.available === true ? (
        <><p className="small">To chat with the agents, add an AI key in Settings → AI keys.</p>
          <div><Button size="sm" to="/settings/keys">Open Settings</Button></div></>
      ) : <p className="small">No AI key is set up on this server.</p>}
    </div>
  );

  const overlay = past ? (
    <section className="chat-past" aria-label="Past conversations">
      <div className="spread">
        <h2 className="eyebrow">Past conversations</h2>
        {chat.conversation ? <Button kind="quiet" size="sm" icon="chev-left" onClick={() => setPast(null)}>Back</Button> : null}
      </div>
      {past.problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{past.problem}</span></p> : null}
      {!past.list && !past.problem ? <p className="muted small" role="status"><span className="spinner" aria-hidden="true" />Reading your conversations…</p> : null}
      {past.list && !past.list.length ? <p className="muted small">No conversations yet.</p> : null}
      {past.list && past.list.length ? (
        <ul className="chat-past__list">
          {past.list.map((c) => (
            <li key={c.id}>
              <button type="button" className="chat-past__item" data-explain="A conversation" aria-current={c.id === chat.conversation?.id || undefined} onClick={() => openOne(c.id)}>
                <span className="chat-past__title">{c.title || "A conversation with no messages"}</span>
                <span className="row-s small muted">{whenWords(c.updated_at)}{c.live ? <Badge tone="accent">Running</Badge> : null}
                  {c.id === chat.conversation?.id ? <span>· this one</span> : null}</span>
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  ) : null;

  const empty = (
    <div className="panel-empty">
      <p>{EMPTY_CHAT_LINE}</p>
    </div>
  );

  if (!chat.ready) {
    return (
      <aside className="assistant assistant--dock" aria-label="Chat with the agents">
        <div className="assistant__body"><p className="muted small" role="status"><span className="spinner" aria-hidden="true" />Opening the chat…</p></div>
      </aside>
    );
  }

  return (
    <Panel sitting={chat.sitting} rows={rows} who={talkingTo(state)} bank={bank}
      reply={(text, images, materials) => { setPast(null); return chat.send(text, images, materials); }}
      onEditByHand={onEditByHand}
      buildOnPage={buildOnPage}
      planOnPage={planOnPage}
      reviewOnPage={reviewOnPage}
      dock={{
        sees: chat.conversation?.sees ?? "",
        aiReady,
        noKey,
        menu,
        empty,
        overlay,
        onHide: hosted || own ? undefined : foldToRail,
        about,
        onOwnWindow: own ? undefined : () => { if (!openWindow()) setProblem("The window didn't open: this browser blocked it."); },
        onBack: own ? bringBack : undefined,
        // On the question's own page, the page's Next bar says what's next; beside any other, the chat does.
        endings: !hosted,
        problem: problem ?? chat.problem,
      }} />
  );
}

/* What the conversation is about, in the head beside a page about something else: "About: Sum of two integers, Stand-in bank". */
function AboutLine({ bank, path }: { bank: string; path: string }) {
  const { listing } = useBankQuestions(bank);
  const name = listing?.questions.find((q) => q.path === path)?.title || nameFromPath(path);
  return <>About: {name}, {bank}</>;
}

/*
 * The dock folded to a narrow rail: on the hand editor first (polish A2, 2026-10-30; Michele's "item 6",
 * in place of design 9 Q5's three columns: the form had about 270 px between the preview and the
 * chat), on every page but the AI page, a plan and a batch since 2026-10-31 (ChatProvider FULL_PAGES). The form and the preview get the width; one click (or Enter) opens the chat in full, its
 * X folds it back here. It still says what matters: who the chat is with, and a dot while an
 * assistant works or waits for you; while one waits for you, "Waiting for you" in words too, so a
 * question asked isn't missed.
 *
 * On the Overview, whose box is the same chat (components/AskBox.tsx), it isn't drawn while nobody is at work.
 */
export function ChatRail() {
  const chat = useChat();
  const compose = useCompose();
  const state = chat.sitting?.state ?? null;
  const live = isLive(state);
  const waits = live && state!.state === "waiting_for_user";
  const who = talkingTo(state);
  const word = live ? NAMES[who] : "Ask the Guide";
  const doing = waits ? `: the ${NAMES[who]} is waiting for you` : live ? `: the ${NAMES[who]} is working` : "";
  return (
    <button type="button" className={waits ? "chat-rail is-waiting" : "chat-rail"} aria-expanded={false}
      aria-label={`${word}: open the chat${doing}`} title={`Open the chat${doing}`} onClick={() => compose("its conversation")}>
      <Monogram who={who} />
      <Icon name="chat" />
      <span className="chat-rail__word" aria-hidden="true">{word}</span>
      {live ? <span className={waits ? "pulse pulse--wait" : "pulse pulse--live"} aria-hidden="true" /> : null}
      {waits ? <span className="chat-rail__word chat-rail__wait" aria-hidden="true">Waiting for you</span> : null}
    </button>
  );
}

/* "Today, 14:32", "12 Oct": when a conversation was last used. */
function whenWords(iso: string): string {
  const t = new Date(iso);
  if (Number.isNaN(t.getTime())) return "";
  if (t.toDateString() === new Date().toDateString()) return `Today, ${t.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}`;
  return t.toLocaleDateString(undefined, { day: "numeric", month: "short", year: t.getFullYear() === new Date().getFullYear() ? undefined : "numeric" });
}
