/*
 * The chat with the agents (issue #6, part A; design agreed with Michele 2026-10-13):
 * one conversation per tab, which travels from page to page in a panel on the right.
 *
 * A CONVERSATION is what the person sees as one chat: the sittings it holds, one after
 * another, of which at most the last is live (webapp/server/conversations.py). A message
 * typed when none is live starts a new sitting, the Concierge, in the same conversation;
 * "Write it with the AI author" and "Start working on this" add their sitting to it too.
 * The transcript is the earlier sittings' saved events (from the server's history) and
 * the live sitting's stream (chat/conversation.tsx), shown as one log.
 *
 * THE TAB'S CONVERSATION: remembered for this tab (sessionStorage), so a reload comes back
 * to it. With none remembered (the app just opened), the panel starts on the list of past
 * conversations, to pick one or start a new chat (Michele, 2026-10-23), unless one is still
 * running: that one opens, so its Stop stays in sight. With none at all, it is made on the
 * first message (never on load: making one is free, but an empty one is clutter).
 *
 * WHAT IS ON SCREEN: every page reports it (useScreen, below), and the server turns it
 * into the "Sees:" line and, only with the person's next message, a note for the agent.
 * Reporting it is free: nothing goes to an agent.
 *
 * AN ENDED CONVERSATION STAYS BEHIND (polish A3, 2026-10-30; chat/subject.ts): opening a page about
 * something else (a new question, another bank, another question) while the tab's conversation has
 * ended starts the dock fresh there; the ended one stays in Past conversations. A live one follows.
 *
 * ON THE HAND EDITOR the dock starts as a narrow rail (polish A2, 2026-10-30; Michele's "item 6"):
 * the form and the preview get the width; one click opens the chat, its X folds it back, and the
 * choice is remembered as Hide is.
 *
 * WHAT THE PAGE NEVER DOES: decide for the server. It sends, and shows the server's
 * refusal in words.
 */
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useLocation } from "react-router";
import { ApiError, chatApi, type ChatConversation, type ChatConversationItem, type EventItem, type HistoryEvent, type ImageText, type Screen } from "../api";
import { useMode } from "../components/Modes";
import { bankOf, pageAt } from "../shell/pages";
import { isLive, useConversation } from "./conversation";
import { aboutSomethingElse, subjectOf } from "./subject";
import { ChatContext, type ChatState, type ComposeTo } from "./useChat";

/* sessionStorage: this tab's conversation, or FRESH after New conversation (the next message makes one). */
const CONVERSATION_KEY = "chat-conversation";
const FRESH = "new";
/* localStorage: whether the panel is open. */
const OPEN_KEY = "chat-open";
/* sessionStorage: whether the person opened the chat in full where it starts as a rail. For this
   sitting of the app only: each start opens on clean pages, and once the chat is in use it stays
   open while the person moves around (an assistant moving the screen doesn't fold it). */
const FULL_OPEN_KEY = "chat-open-in-full";
/* The pages where the conversation is the work, so the dock starts in full: the AI page, a plan, a
   batch. Everywhere else it starts as a narrow rail (the editor's since the polish of 2026-10-30;
   every other page since Michele found the first page clogged, 2026-10-31: the chat took a third of
   it, showing old conversations). */
const FULL_PAGES = new Set(["conversation", "plan", "batch"]);
/* localStorage: whether the person opened the chat in full on the hand editor (a question's, the blank
   form). Its own choice, kept apart from the other pages': the form needs the width whatever the chat
   did elsewhere (the walk of 2026-10-31: using the chat on Questions unfolded it on the editor too). */
const EDITOR_OPEN_KEY = "chat-open-on-editor";
const EDITOR_PAGES = new Set(["editor", "blank_question", "set"]);   // a set has a box of its own beside its question
/* sessionStorage: the bank each conversation's last message was sent from (what a chat with no question is about). */
const SAID_FROM_KEY = "chat-said-from";


function rememberedConversation(): string | null {
  try { return sessionStorage.getItem(CONVERSATION_KEY); } catch { return null; }
}
function rememberConversation(id: string) {
  try { sessionStorage.setItem(CONVERSATION_KEY, id); } catch { /* fine: not remembered */ }
}
/* Open unless the person hid it (Michele, 2026-10-13: "chat aperta di default"). */
function rememberedOpen(): boolean {
  try { return localStorage.getItem(OPEN_KEY) !== "0"; } catch { return true; }
}
/* A rail unless the person opened the chat in full in this sitting of the app. */
function rememberedOpenInFull(): boolean {
  try { return sessionStorage.getItem(FULL_OPEN_KEY) === "1"; } catch { return false; }
}
/* On the editor: a rail unless the person opened it in full there. */
function rememberedOpenOnEditor(): boolean {
  try { return localStorage.getItem(EDITOR_OPEN_KEY) === "1"; } catch { return false; }
}
function rememberedSaidFrom(): Record<string, string> {
  try { return JSON.parse(sessionStorage.getItem(SAID_FROM_KEY) ?? "{}") as Record<string, string>; } catch { return {}; }
}

const words = (e: unknown) => (e instanceof ApiError ? e.detail : String(e));

/* The tab's conversation at load: the remembered one, else a running one, else none yet and the list of past ones. */
async function startingConversation(): Promise<{ conversation: ChatConversation | null; aiReady: boolean; past?: ChatConversationItem[] }> {
  const kept = rememberedConversation();
  if (kept && kept !== FRESH) {
    try {
      const conversation = await chatApi.get(kept);
      return { conversation, aiReady: conversation.ai_ready };
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 404)) throw e;
    }
  }
  // Asked even after New conversation: it also says whether an AI key is set up (the dock's no-key line).
  const { conversations, ai_ready } = await chatApi.list();
  if (kept === FRESH || !conversations.length) return { conversation: null, aiReady: ai_ready };
  const running = conversations.find((c) => c.live);
  if (running) return { conversation: await chatApi.get(running.id), aiReady: ai_ready };
  return { conversation: null, aiReady: ai_ready, past: conversations };
}

export function ChatProvider({ children }: { children: ReactNode }) {
  const [conversation, setConversation] = useState<ChatConversation | null>(null);
  const [ready, setReady] = useState(false);
  // Whether the server has an AI key, for a tab with no conversation yet (a conversation says it itself).
  const [serverAiReady, setServerAiReady] = useState(true);
  const [problem, setProblem] = useState<string | null>(null);
  const [history, setHistory] = useState<{ id: string; events: HistoryEvent[] }>({ id: "", events: [] });
  const [adopted, setAdopted] = useState<string | null>(null);
  const [panelOpen, setOpen] = useState(rememberedOpen);
  const [openInFull, setOpenInFull] = useState(rememberedOpenInFull);
  // The conversation page (its address) where the person opened the tab's chat in full beside that page's own.
  const [openBeside, setOpenBeside] = useState("");
  const [openOnEditor, setOpenOnEditor] = useState(rememberedOpenOnEditor);
  const [saidFrom, setSaidFrom] = useState(rememberedSaidFrom);
  const [hosts, setHosts] = useState(0);
  const [composeAsked, setComposeAsked] = useState(0);
  // The conversation's id for callbacks; set at once when one is made or opened, before React draws it.
  const idRef = useRef<string | null>(null);
  const conversationId = conversation?.id ?? null;
  useLayoutEffect(() => { idRef.current = conversationId; }, [conversationId]);
  // The page on screen, for callbacks that run after a move (the run pill's compose, a message sent).
  const { pathname, search } = useLocation();
  const whereRef = useRef({ pathname, search });
  useLayoutEffect(() => { whereRef.current = { pathname, search }; }, [pathname, search]);

  useEffect(() => {
    let live = true;
    startingConversation().then(
      ({ conversation: c, aiReady: ready }) => {
        if (!live) return;
        setReady(true);
        setServerAiReady(ready);
        // A message sent while this was loading already made (or chose) the tab's conversation: that one
        // stays, or the new sitting would land in a conversation the tab no longer shows (review of 2026-10-13).
        if (idRef.current) return;
        setConversation(c);
        if (c) rememberConversation(c.id);
      },
      (e) => { if (!live) return; setProblem(words(e)); setReady(true); },
    );
    return () => { live = false; };
  }, []);

  // The server's latest word on the conversation (its sittings, which one is live, the Sees: line).
  const refresh = useCallback(async () => {
    const id = idRef.current;
    if (!id) return;
    try {
      const c = await chatApi.get(id);
      setConversation((cur) => (cur && cur.id === c.id ? c : cur));
    } catch { /* kept as it was: the stream says when the server is away */ }
  }, []);

  // The earlier sittings' events, read again whenever the sittings change (one ended, one started).
  const historyKey = conversation ? `${conversation.id}|${conversation.current_sitting ?? ""}|${conversation.sittings.map((s) => s.id).join(",")}` : "";
  useEffect(() => {
    if (!historyKey) return;
    const id = historyKey.split("|")[0];
    let live = true;
    chatApi.history(id).then((r) => { if (live) setHistory({ id, events: r.events }); }, () => undefined);
    return () => { live = false; };
  }, [historyKey]);
  const bySitting = useMemo(() => {
    const map = new Map<string, EventItem[]>();
    if (history.id !== conversation?.id) return map;
    for (const e of history.events) {
      const list = map.get(e.sitting);
      if (list) list.push(e); else map.set(e.sitting, [e]);
    }
    return map;
  }, [history, conversation?.id]);

  // The live sitting streams (until the server lists one a page just started: that one). One that
  // ended keeps streaming until the history has its events, so nothing blinks out when it ends.
  const current = conversation?.current_sitting ?? adopted;
  const [lastStreamed, setLastStreamed] = useState<string | null>(null);
  if (current && current !== lastStreamed) setLastStreamed(current);
  const keepLast = !!lastStreamed && !!conversation?.sittings.some((s) => s.id === lastStreamed) && !bySitting.has(lastStreamed);
  const streamId = current ?? (keepLast ? lastStreamed : null);
  const sitting = useConversation(streamId);

  // The streamed sitting ended, or the server no longer has it: ask where the conversation is now.
  const sittingState = sitting?.state ?? null;
  const ended = !!sitting && (!!sitting.trouble?.startsWith("This conversation isn't on the server")
    || (!!sittingState && sittingState.state !== "created" && !isLive(sittingState)));
  const sittingId = sitting?.id ?? null;
  useEffect(() => { if (ended) refresh(); }, [sittingId, ended, refresh]);

  const transcript = useMemo(() => {
    const order = [...(conversation?.sittings.map((s) => s.id) ?? [])];
    for (const id of bySitting.keys()) if (!order.includes(id)) order.push(id);
    if (streamId && !order.includes(streamId)) order.push(streamId);
    return order.map((id) => {
      const streaming = sitting && sitting.id === id && sitting.events.length ? sitting.events : null;
      return { sitting: id, events: streaming ?? bySitting.get(id) ?? [] };
    }).filter((g) => g.events.length);
  }, [bySitting, conversation, streamId, sitting]);

  // --- What is on screen: reported after a short pause, only when it changed ---
  const screen = useRef<Screen | null>(null);
  const told = useRef("");
  const timer = useRef<number | null>(null);
  const sendScreen = useCallback(async (id: string) => {
    const now = screen.current;
    if (!now) return;
    const key = `${id}|${JSON.stringify(now)}`;
    if (key === told.current) return;
    told.current = key;
    try {
      const r = await chatApi.screen(id, now);
      setConversation((cur) => (cur && cur.id === id ? { ...cur, sees: r.sees } : cur));
    } catch {
      told.current = ""; // tried again with the next report
    }
  }, []);
  const report = useCallback((next: Screen) => {
    screen.current = next;
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => {
      timer.current = null;
      if (idRef.current) sendScreen(idRef.current);
    }, 250);
  }, [sendScreen]);
  // Another conversation opened: tell it what is on screen.
  useEffect(() => { if (conversationId) sendScreen(conversationId); }, [conversationId, sendScreen]);

  // --- Making one, sending, switching ---
  // The page the check below (an ended conversation left behind) was last made for: once per page opened.
  const checkedFor = useRef<string | null>(null);
  const making = useRef<Promise<string> | null>(null);
  const ensure = useCallback(async () => {
    // Used on this page (a message, Start planning, a batch's talk): it is the one this page goes on with,
    // so the check below doesn't replace it under a sitting just starting in it.
    checkedFor.current = whereRef.current.pathname + whereRef.current.search;
    if (idRef.current) return idRef.current;
    if (!making.current) {
      making.current = chatApi.create().then(async (c) => {
        idRef.current = c.id;
        setConversation(c);
        rememberConversation(c.id);
        await sendScreen(c.id); // so the first message carries what is on screen
        return c.id;
      });
      making.current.then(() => { making.current = null; }, () => { making.current = null; });
    }
    return making.current;
  }, [sendScreen]);

  const [picked] = useMode();
  const send = useCallback(async (text: string, images: ImageText[] = [], materials: string[] = [], mode = picked) => {
    try {
      const id = await ensure();
      // The bank it was said from: what a chat with no question is about (chat/subject.ts).
      const bank = bankOf(whereRef.current.pathname);
      if (bank) {
        setSaidFrom((all) => {
          if (all[id] === bank) return all;
          const next = { ...all, [id]: bank };
          try { sessionStorage.setItem(SAID_FROM_KEY, JSON.stringify(next)); } catch { /* fine: not remembered */ }
          return next;
        });
      }
      const r = await chatApi.message(id, text, images, materials, mode);
      setConversation((cur) => (cur && cur.id !== r.conversation.id ? cur : r.conversation));
      return null;
    } catch (e) {
      refresh();
      return words(e);
    }
  }, [ensure, refresh, picked]);

  const adopt = useCallback((sittingId: string) => {
    setAdopted(sittingId);
    refresh().finally(() => setAdopted((a) => (a === sittingId ? null : a)));
  }, [refresh]);

  const busy = isLive(sitting?.state ?? null);
  // What the conversation is about, and whether it has ended: nothing live, nothing starting (chat/subject.ts).
  const sittings = conversation?.sittings;
  const sittingIds = useMemo(() => sittings?.map((s) => s.id) ?? [], [sittings]);
  const saidHere = conversation ? saidFrom[conversation.id] ?? null : null;
  const subject = useMemo(() => subjectOf(sittingIds, transcript, sittingState, saidHere), [sittingIds, transcript, sittingState, saidHere]);
  const starting = !!sitting && (!sitting.state || sitting.state.state === "created");
  const live = !!conversation && (!!conversation.current_sitting || !!adopted || busy || starting);
  const endedConversation = !!conversation && conversation.sittings.length > 0 && !live;
  const fresh = useCallback(() => {
    idRef.current = null;
    setConversation(null);
    setHistory({ id: "", events: [] });
    rememberConversation(FRESH);
  }, []);

  // A running conversation no longer holds the chat: it goes on in the top bar's list of what is at
  // work (AlsoAtWork), with its Stop, so switching away hides nothing (issue #38).
  const startNew = useCallback(() => {
    fresh();
    return null;
  }, [fresh]);

  // A question started while this conversation's assistant works gets a conversation of its own
  // (issue #38: the blind team's authors couldn't start a second one). The running one goes on
  // and stays reachable, with its Stop, in the top bar's list of what is at work (AlsoAtWork).
  // Only a Guide waiting for the person is ended instead (as before): nothing of it is lost.
  const keepsGoing = busy && !(sittingState?.state === "waiting_for_user" && sittingState.talking_to === "concierge");
  // `another`: a question that isn't this conversation's own (New question). One that has ended makes way for it, asked of the
  // server now: the effect below does the same on opening the page, but only once the history is read, and whoever pressed
  // Make the question sooner had it filed under the last question's name (the browser test, 2026-12-30).
  const forNewWork = useCallback(async (another = false) => {
    if (keepsGoing) fresh();
    else if (another && idRef.current) {
      const now = await chatApi.get(idRef.current).catch(() => null);
      if (now && now.sittings.length > 0 && !now.current_sitting) fresh();
    }
    return ensure();
  }, [keepsGoing, fresh, ensure]);

  const open = useCallback(async (id: string) => {
    // As New conversation: one running here goes on in the top bar's list (issue #38).
    try {
      const c = await chatApi.get(id);
      idRef.current = c.id;
      // Opened by choice (Past conversations, a question's own page): it stays on this page, ended or not.
      checkedFor.current = whereRef.current.pathname + whereRef.current.search;
      setConversation(c);
      rememberConversation(c.id);
      return null;
    } catch (e) {
      return words(e);
    }
  }, []);

  // An ended conversation doesn't follow you onto a page about something else (chat/subject.ts): once
  // per page opened, as soon as it is known (its history read), the dock starts fresh there. Only on
  // opening a page: one that ends while you look at it stays, and so does one you open from the list.
  // The AI page of another conversation opens that one itself (pages/ConversationPage.tsx).
  // A running one doesn't follow you onto ANOTHER QUESTION's page either (its page, editor or plan; team
  // run 3: the chat beside one question kept another's review, "About: Chain rule"): the dock takes that
  // question's own running conversation, or starts fresh, and the other goes on in the top bar's list
  // (AlsoAtWork). Elsewhere (a list, another bank, New question) a running one still follows you.
  const historyFor = history.id;
  useEffect(() => {
    if (!ready) return;
    const page = pathname + search;
    if (checkedFor.current === page) return;
    if (!conversation) { checkedFor.current = page; return; }
    const at = pageAt(pathname, search);
    const otherQuestion = !!at?.params.path && !!subject.path && at.params.path !== subject.path;
    if (!endedConversation) {
      checkedFor.current = page;
      if (!otherQuestion || at?.page.id === "conversation") return;
      const path = at!.params.path;
      chatApi.list().then(({ conversations }) => {
        if (checkedFor.current !== page) return; // moved on meanwhile
        const its = conversations.find((c) => c.now && c.now.question === path && c.id !== conversation.id);
        if (its) open(its.id); else startNew();
      }, () => undefined);
      return;
    }
    if (historyFor !== conversation.id) return; // what it is about isn't known yet
    checkedFor.current = page;
    if (at?.page.id === "conversation") return;
    if (aboutSomethingElse(pathname, search, subject)) startNew();
  }, [ready, pathname, search, endedConversation, historyFor, conversation, subject, startNew, open]);

  const setPanelOpen = useCallback((next: boolean) => {
    setOpen(next);
    try { localStorage.setItem(OPEN_KEY, next ? "1" : "0"); } catch { /* fine: not remembered */ }
  }, []);
  // The rail: on every page but those where the conversation is the work, unless the person opened the
  // chat in full (on the editor, there; elsewhere, in this sitting of the app).
  const pageId = pageAt(pathname, search)?.page.id ?? "";
  // A question's page that shows a conversation of its own (a batch's question): the tab's chat is a second
  // one, so it starts as the rail there too, each time (Michele, 2026-12-28: two chats side by side, each with
  // a Send). A page that shows the tab's own chat takes it into its column.
  const hostedByPage = hosts > 0;
  const besideAnother = pageId === "conversation" && !hostedByPage;
  const railHere = !FULL_PAGES.has(pageId) || besideAnother;
  // Opened by the app for a message, on an editor page: for that address only. It was remembered as the person's own choice, and
  // after one Quick question every blank form opened with half its width gone (the whole browser run, 2026-12-29).
  const railed = railHere && !(besideAnother ? openBeside === pathname : EDITOR_PAGES.has(pageId) ? openOnEditor || openBeside === pathname + search : openInFull);
  // For the page on screen when it is called (whereRef: compose runs after a move too).
  const setRailed = useCallback((next: boolean) => {
    const { pathname: now, search: query } = whereRef.current;
    const at = pageAt(now, query)?.page.id ?? "";
    if (at === "conversation") setOpenBeside(next ? "" : now);
    else if (EDITOR_PAGES.has(at)) {
      setOpenBeside("");
      setOpenOnEditor(!next);
      try { localStorage.setItem(EDITOR_OPEN_KEY, next ? "0" : "1"); } catch { /* fine: not remembered */ }
    } else {
      setOpenInFull(!next);
      try { sessionStorage.setItem(FULL_OPEN_KEY, next ? "0" : "1"); } catch { /* fine: not remembered */ }
    }
  }, []);
  // An assistant moves the screen to an editor page while the chat is open: it stays open there. It folded as soon as the question
  // began to fill in, in the middle of the conversation about it (Michele, 2026-12-30).
  const comesAlong = useRef(false);
  comesAlong.current = panelOpen && !railed;
  const bringAlong = useCallback((address: string) => { if (comesAlong.current) setOpenBeside(address); }, []);
  const hostHere = useCallback(() => {
    setHosts((n) => n + 1);
    return () => setHosts((n) => n - 1);
  }, []);
  // A page hosting the chat shows it already; otherwise the panel opens (in full, on the editor). The dock does the rest.
  const waitsForYou = sittingState?.state === "waiting_for_user";
  const compose = useCallback((to: ComposeTo = "this page") => {
    // A page's own "talk about this" never lands in a conversation about something else (walk
    // finding V12): an ended one makes way for a fresh chat; a live one about another question is
    // left as it is, and the page hears why (chat/subject.ts).
    const { pathname: now, search: query } = whereRef.current;
    if (to !== "its conversation" && conversation && aboutSomethingElse(now, query, subject)) {
      if (live && subject.path) {
        const where = subject.bank ?? "another bank";
        return waitsForYou ? `Your question in ${where} is waiting for you.` : `The Planner is still working on your question in ${where}.`;
      }
      if (!live) startNew();
    }
    if (!hostedByPage) setPanelOpen(true);
    const at = pageAt(now, query)?.page.id ?? "";
    if (!hostedByPage && EDITOR_PAGES.has(at)) setOpenBeside(now + query);
    else if (!hostedByPage && !["plan", "batch"].includes(at)) setRailed(false);
    setComposeAsked((n) => n + 1);
    return null;
  }, [hostedByPage, setPanelOpen, setRailed, conversation, subject, live, waitsForYou, startNew]);

  const value = useMemo<ChatState>(() => ({
    ready, problem, serverAiReady, conversation, transcript, sitting, send, ensure, forNewWork, adopt, startNew, open, report,
    panelOpen, setPanelOpen, hostedByPage, hostHere, compose, composeAsked, bringAlong, subject, live, railHere, railed, setRailed,
  }), [ready, problem, serverAiReady, conversation, transcript, sitting, send, ensure, forNewWork, adopt, startNew, open, report, panelOpen, setPanelOpen,
    hostedByPage, hostHere, compose, composeAsked, bringAlong, subject, live, railHere, railed, setRailed]);
  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
}
