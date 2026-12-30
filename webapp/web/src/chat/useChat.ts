/*
 * The tab's chat with the agents, as pages and parts of the shell use it (issue #6): its
 * state (chat/ChatProvider.tsx keeps it), the screen report every page makes, and the
 * AI author page's claim on the panel. See ChatProvider.tsx for how it works.
 */
import { createContext, useContext, useEffect, useLayoutEffect } from "react";
import { useLocation } from "react-router";
import type { ChatConversation, EventItem, ImageText, Screen } from "../api";
import { useBanks } from "../bankData";
import { devStop, fillName, pageAt, placeById, placeLabel } from "../shell/pages";
import type { ConversationData } from "./conversation";
import type { Subject } from "./subject";

/*
 * Where compose() puts the person: "this page" (a page's own "talk about this", the default) or
 * "its conversation" (the run pill, the Chat button and the rail: the tab's conversation, wherever it is about).
 */
export type ComposeTo = "this page" | "its conversation";

export interface ChatState {
  /* The tab's conversation is known (or known to be none yet). */
  ready: boolean;
  /* The conversation couldn't be read: in words. */
  problem: string | null;
  /* Whether the server has an AI key, for a tab with no conversation yet. */
  serverAiReady: boolean;
  conversation: ChatConversation | null;
  /* The transcript, sitting by sitting, in order (history, then the live stream). */
  transcript: { sitting: string; events: EventItem[] }[];
  /* The sitting the panel streams: the live one (its state, thinking in flight, commands). */
  sitting: ConversationData | null;
  /* Send a typed message; resolves to the server's refusal in words, or null when it went. */
  /* `mode`: how it should work, when not the one picked (components/Modes.tsx). */
  send: (text: string, images?: ImageText[], materials?: string[], mode?: string) => Promise<string | null>;
  /* The conversation's id, made now when there is none yet (free). */
  ensure: () => Promise<string>;
  /* Where a new question with the AI goes: this conversation, or a fresh one when a Planner (or the
     orchestrator) is in it, which goes on and stays in the top bar's list (issue #38). `another`: the work isn't
     this conversation's own question, so one that has ended stays behind too. */
  forNewWork: (another?: boolean) => Promise<string>;
  /* A page started a sitting in this conversation (New question, Start working on this). */
  adopt: (sittingId: string) => void;
  /* Start a fresh conversation; answers why not in words, or null. */
  startNew: () => string | null;
  /* Open another of the person's conversations. */
  open: (id: string) => Promise<string | null>;
  /* What is on screen (useScreen calls it). */
  report: (screen: Screen) => void;
  /* The panel: open or hidden in the shell, and whether a page hosts it in its own column. */
  panelOpen: boolean;
  setPanelOpen: (open: boolean) => void;
  hostedByPage: boolean;
  hostHere: () => () => void;
  /*
   * Show the chat and put the cursor in its message box, writing nothing there: the panel opens
   * if hidden (in full, not the rail), and a list of past conversations steps aside (it has no
   * message box). Pages and the top bar ask through this, never by clicking the dock's buttons.
   * `composeAsked` counts the asks; the dock answers each new one. (In its own window the chat is
   * reached with useCompose.)
   * For "this page" (chat/subject.ts): an ended conversation about something else makes way for a
   * fresh chat; a live one about another question is left alone, and compose answers why in words
   * for the page to show (walk finding V12). Otherwise null.
   */
  compose: (to?: ComposeTo) => string | null;
  composeAsked: number;
  /* Just before an assistant moves the screen to `address`: a chat that is open stays open there. */
  bringAlong: (address: string) => void;
  /* What the tab's conversation is about (chat/subject.ts), and whether a sitting of it is running or waiting for you. */
  subject: Subject;
  live: boolean;
  /* The page is one where the dock starts as a narrow rail (the hand editor), and whether it shows as the rail now. */
  railHere: boolean;
  railed: boolean;
  /* Fold the dock to the rail (true) or open it in full (false) on the editor; remembered, as Hide is. */
  setRailed: (railed: boolean) => void;
}

export const ChatContext = createContext<ChatState | null>(null);

export function useChat(): ChatState {
  const chat = useContext(ChatContext);
  if (!chat) throw new Error("useChat outside ChatProvider");
  return chat;
}

/*
 * What this page shows, for the "Sees:" line and the agent's note with the next message.
 * Every page calls it once with what it knows (the address's bank and question, and the
 * title, version and unsaved changes it holds). Free: nothing is sent to an agent.
 *
 * It adds, from the page list (shell/pages.json), the page's place in the top bar and its
 * own name ("In progress", "Issues"), so the chat and the assistants use the bar's words and
 * a rename there reaches them with no new text. In a development build it stops when the
 * page says it is something the list doesn't (its `page` against the list's `screen`).
 */
export function useScreen(screen: Screen) {
  const { report } = useChat();
  const { pathname, search } = useLocation();
  const { banks } = useBanks();
  const at = pageAt(pathname, search);
  if (at && at.page.screen !== screen.page) {
    devStop(`the page at ${pathname} says it is "${screen.page}"; the list says "${at.page.screen}" (${at.page.id})`);
  }
  const place = at ? placeById(at.page.place) : null;
  const destination = banks?.find((b) => b.name === at?.params.bank)?.destination;
  const full: Screen = {
    ...screen,
    ...(place ? { place: placeLabel(place, destination) } : {}),
    ...(at ? { label: fillName(at.page.label, at.params) } : {}),
  };
  const key = JSON.stringify(full);
  useEffect(() => { report(JSON.parse(key) as Screen); }, [key, report]);
}

/* A page that shows the chat in its own column (the AI author's): the shell's panel steps aside meanwhile. */
export function useHostChat() {
  const { hostHere } = useChat();
  useLayoutEffect(() => hostHere(), [hostHere]);
}
