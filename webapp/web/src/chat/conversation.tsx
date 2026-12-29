/*
 * One sitting with the agents, as the page sees it: the sitting's events (its
 * transcript, from the server's display projection), the thinking in flight, and the
 * sitting's state (who is working, which prompt is open, the conversation's phase and
 * its review). One event stream per sitting, opened here and nowhere else.
 *
 * The chat that holds the sittings, one after another, and travels from page to page
 * (issue #6) is chat/chat.tsx; the sitting it streams is read here.
 *
 * WHAT THE PAGE NEVER DOES: decide anything itself. Every button is a typed command the
 * server checks (Build it, a mark, Add to bank, Keep, Discard, Stop), and the page shows
 * the state the server answers with.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError, type Command, type DraftPart, type EventItem, type LiveThinking, type SittingState } from "../api";

const NO_EVENTS: EventItem[] = [];
const STREAM_KINDS = ["message", "thinking", "tool_call", "status", "waiting", "error", "finished"];
const RECONNECTING = "Reconnecting to the server…";
/* How long the stream may be away before the page says so (the server asks for a reopen within 1 s). */
const RECONNECT_GRACE_MS = 4000;

export interface ConversationData {
  id: string;
  events: EventItem[];
  live: LiveThinking | null;
  /* The question being written, part by part (agents/draft_parts.py). */
  draft: DraftPart[];
  state: SittingState | null;
  /* The stream or the state couldn't be read; the page says so and keeps what it has. */
  trouble: string | null;
  /* Send a typed command; resolves to the server's refusal in words, or null when it was accepted. */
  send: (command: Command) => Promise<string | null>;
  /* The same, answering the refusal itself: its words and what it carries beside them (Add anyway's list). */
  command: (command: Command) => Promise<ApiError | null>;
}

/* The events of sitting `id` (resumable: EventSource sends the last id it saw), and its state, fetched after each. */
export function useConversation(id: string | null): ConversationData | null {
  // Tagged with their sitting: on a change of sitting, the first render must not show the last one's.
  const [owned, setOwned] = useState<{ id: string | null; events: EventItem[] }>({ id: null, events: [] });
  const [live, setLive] = useState<LiveThinking | null>(null);
  const [draft, setDraft] = useState<DraftPart[]>([]);
  const [state, setState] = useState<SittingState | null>(null);
  const [trouble, setTrouble] = useState<string | null>(null);
  const seen = useRef(new Set<number>());
  const stateTimer = useRef<number | null>(null);

  const readState = useCallback(() => {
    if (!id) return;
    api.sitting(id).then((s) => { setState(s); setTrouble(null); },
      (e: ApiError) => setTrouble(e.status === 404 ? "This conversation isn't on the server any more (it was restarted)." : e.detail));
  }, [id]);
  // Many events can arrive at once (a resume): read the state once after them.
  const readStateSoon = useCallback(() => {
    if (stateTimer.current !== null) return;
    stateTimer.current = window.setTimeout(() => { stateTimer.current = null; readState(); }, 120);
  }, [readState]);

  useEffect(() => {
    if (!id) return;
    seen.current = new Set();
    setOwned({ id, events: [] });
    setLive(null);
    setDraft([]);
    setState(null);
    setTrouble(null);
    readState();
    const source = new EventSource(`/api/sittings/${id}/events`);
    const add = (e: MessageEvent) => {
      let item: EventItem;
      try { item = JSON.parse(e.data); } catch { return; }
      if (typeof item.seq !== "number" || seen.current.has(item.seq)) return;
      seen.current.add(item.seq);
      setOwned((all) => ({ id, events: all.id === id ? [...all.events, item] : [item] }));
      setTrouble(null);
      readStateSoon();
    };
    for (const kind of STREAM_KINDS) source.addEventListener(kind, add);
    source.addEventListener("live_thinking", (e) => {
      try { setLive(JSON.parse((e as MessageEvent).data)); } catch { setLive(null); }
    });
    source.addEventListener("live_draft", (e) => {
      try { setDraft(JSON.parse((e as MessageEvent).data)); } catch { setDraft([]); }
    });
    // The server closes the stream every few minutes on purpose, and the browser reopens it
    // within a second (from the last id it saw): say "Reconnecting" only if that takes longer,
    // and stop saying it as soon as the stream is open again, events or not.
    let gapTimer: number | null = null;
    const endGap = () => {
      if (gapTimer !== null) { window.clearTimeout(gapTimer); gapTimer = null; }
      setTrouble((t) => (t === RECONNECTING ? null : t));
    };
    source.onopen = endGap;
    source.onerror = () => {
      // A closed stream after the sitting ended is normal (the server answers 204).
      if (source.readyState === EventSource.CLOSED) { endGap(); readState(); return; }
      if (gapTimer === null) gapTimer = window.setTimeout(() => { gapTimer = null; setTrouble(RECONNECTING); }, RECONNECT_GRACE_MS);
    };
    return () => {
      if (gapTimer !== null) window.clearTimeout(gapTimer);
      source.close();
      if (stateTimer.current !== null) { window.clearTimeout(stateTimer.current); stateTimer.current = null; }
    };
  }, [id, readState, readStateSoon]);

  const command = useCallback(async (c: Command): Promise<ApiError | null> => {
    if (!id) return new ApiError(0, "There's no conversation here.");
    try {
      const r = await api.command(id, c);
      setState(r.state);
      return null;
    } catch (e) {
      readState();
      return e instanceof ApiError ? e : new ApiError(0, String(e));
    }
  }, [id, readState]);
  const send = useCallback(async (c: Command) => (await command(c))?.detail ?? null, [command]);

  const events = owned.id === id ? owned.events : NO_EVENTS;
  // It goes on by itself (Make the question): what waits is the app's own next step, a few seconds, never the person.
  const ownState = useMemo(() => (!state || state.id !== id ? null
    : state.conversation.on_its_own && state.state === "waiting_for_user" ? { ...state, state: "working" as const } : state), [state, id]);
  return useMemo(() => (id ? { id, events, live, draft, state: ownState, trouble, send, command } : null),
    [id, events, live, draft, ownState, trouble, send, command]);
}

/* Whether the sitting is still going: started and not over. */
export const isLive = (s: SittingState | null) =>
  !!s && (s.state === "working" || s.state === "waiting_for_user" || s.state === "stopping");
