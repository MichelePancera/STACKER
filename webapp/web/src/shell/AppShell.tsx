/*
 * The frame every page sits in: the top bar (docs/ui_restructure.md section 2.1), the page
 * below it, and the chat with the agents on its right (issue #6: about 30% of the width, the
 * page narrowing beside it, never covered).
 * Parts of a page that outlive it (the student preview, from a question to its editor; the
 * chat, from page to page) are drawn here and moved into the place showing them (Keep.tsx),
 * or into a window of their own. The top bar is inside that too: Chat and the run pill reach
 * the chat in its window (chat/chatWindow.tsx).
 *
 * THE TOP BAR, from the page list (shell/pages.json):
 *   [mark] STACKER ALPHA  [bank][v] | Questions  In progress (2)  Issues   [run pill]  Chat  [+ New question] | ?  (gear)
 *   - the bank's name is the way to its Overview (the place "overview" of pages.json, drawn as the
 *     name rather than a fourth word: as a word it cut the run pill's words at 1440 px, 2026-11-09);
 *     v beside it lists your banks;
 *   - your work: three places, always in sight, the current one marked on every page (a
 *     question, the editor, the AI page, your materials and the quizzes sit under Questions; an
 *     issue and a batch under Issues). There was a Moodle place too until 2026-11-09 (Michele:
 *     its Download for Moodle went to Questions, its setup is Settings › Moodle, its quizzes
 *     sit under Questions). In progress's number: what waits for you, as last read (work/waiting.ts).
 *     In progress and Issues were the two tabs of one "To do" place until 2026-11-09 (Michele: one
 *     click less, and no tab strip under the bar);
 *   - beside them: the run pill (what this tab's conversation is doing, its Stop; "Finish
 *     later" while it waits for you), Chat (show or hide the dock), + New question, the bar's
 *     only filled button;
 *   - after a thin line, how the app works: "0.2.2 is out · Get it" while a newer version is
 *     out (NewVersion.tsx, desktop only, #57), ? (About STACKER, Overview.tsx) and the gear
 *     (Settings, on every server). The Assistants page (Instructions, Reference pages and Rules
 *     are its tabs) was a word here until 2026-11-11, when Michele moved it into Settings' menu,
 *     For experts; the gear is lit on its pages too.
 * Outside a bank (Pipeline, Settings) the places and + New question use the last bank you
 * opened. Choosing a bank in the switcher opens its Overview, from any page (Michele, 2026-11-09:
 * "a main page for each question bank where we go to when we select a question bank"); until then
 * it kept you in the same place (Issues in one bank -> Issues in the other).
 *
 * Below the bar, on a page that is one of an area's tabs (the Pipeline's), the area's tabs
 * (AreaTabs.tsx).
 */
import { useEffect, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { useBanks } from "../bankData";
import { useChat } from "../chat/useChat";
import { ROADS } from "../components/NewRoads";
import { ChatDock, ChatRail } from "../chat/ChatDock";
import { isLive } from "../chat/conversation";
import { api, ApiError, chatApi, type ChatConversationItem, type SittingState } from "../api";
import { ChatAwayLine, CHAT_ID, useChatWindow, useCompose } from "../chat/chatWindow";
import { AlphaTag, BrandMark, Button, Dialog, Icon, IconButton, MenuButton, type MenuEntry } from "../components/ui";
import { useDesktopSettings } from "../settings/parts";
import { AddingTray } from "../work/AddingTray";
import { useWaitingCount } from "../work/waiting";
import { Keep, KeepProvider, KeepWarm } from "./Keep";
import { GetReady } from "../preview/readyQueue";
import { PREVIEW_ID } from "../preview/previewPlace";
import { StudentPreview } from "../preview/StudentPreview";

const noop = () => undefined;
import { OverviewDialog, useOverview } from "./Overview";
import { WordHints } from "./WordHints";
import { ModelAndCost } from "./ModelAndCost";
import { NewVersion } from "./NewVersion";
import { useRecordBackTrail } from "./backTrail";
import { useScrollToTopOnNewPage } from "./scrollReset";
import { useFollowAgentNavigation, useFollowBankChanges, useFollowDisplayChanges } from "./agentNavigation";
import { ShellAreaTabs } from "./AreaTabs";
import { useWork } from "../work/liveWorkState";
import { ABOUT_WORDS, bankOf, hrefFor, lastBank, navFor, pageAt, placeLabel, PLACES, rememberBank, type PlaceEntry, useLastBank } from "./pages";
import { CHAT_WIDTH, ResizeHandle } from "../components/ResizeHandle";
import { APP_NAME } from "./appName";

function TopBar({ onHelp }: { onHelp: () => void }) {
  const { pathname, search } = useLocation();
  const at = pageAt(pathname, search);
  const { banks } = useBanks();
  const navigate = useNavigate();
  const last = useLastBank(banks);
  // A bank in the address that isn't set up (a stale link) is never the switcher's current bank (the walk round of 2026-10-30).
  const inAddress = at?.params.bank;
  const current = (inAddress && (!banks || banks.some((b) => b.name === inAddress)) ? inAddress : null) ?? last ?? "";
  const destination = banks?.find((b) => b.name === current)?.destination;
  const here = at?.page.place ?? null;
  const desktop = useDesktopSettings().available;
  const switchTo = (bank: string) => {
    rememberBank(bank);
    navigate(hrefFor("overview", { bank }));
  };
  // The gear is lit in Settings and on the Assistants pages, which are opened from Settings' menu.
  const inSettings = here === "settings" || here === "pipeline";
  return (
    <header className="topbar">
      <Link className="brand" to="/">
        <BrandMark /><span className="brand__name">{APP_NAME}</span><span className="sr-only"> (home, your questions)</span>
      </Link>
      <AlphaTag />
      <span className="topbar__sep" aria-hidden="true" />
      {banks && banks.length ? (
        <div className="topbar__bank bank-switch-group">
          {/* The bank's name: its Overview, marked while you are on it. */}
          <Link className="bank-switch bank-switch--home" to={hrefFor("overview", { bank: current })} title={`${current}: its Overview`}
            aria-current={here === "overview" ? "page" : undefined}>
            <span className="bank-switch__name">{current}</span>
          </Link>
          <MenuButton
            id="bank"
            items={[
              { label: "Your banks" },
              ...banks.map((b) => ({
                text: b.name,
                hint: b.layout === "gitsync" ? "linked to Moodle" : "",
                checked: b.name === current, explain: "One of your banks",
                onSelect: () => switchTo(b.name),
              })),
              // The way to another bank: Settings > Banks with its adder already open (desktop only,
              // where Settings is; a developer's server takes its banks from .env).
              ...(desktop ? ["sep" as const, {
                text: "Add a bank", icon: "plus", hint: "a new one, one on GitHub, or a folder here", hintBelow: true,
                onSelect: () => navigate(`${hrefFor("settings", { section: "banks" })}?add=1`),
              }] : []),
            ]}
            button={(open, toggle) => (
              <button type="button" className="bank-switch bank-switch--menu" title="Your banks" onClick={toggle}
                aria-expanded={open} aria-haspopup="menu" aria-label={`Bank: ${current}. Your banks`}>
                <Icon name="chev-down" />
              </button>
            )}
          />
        </div>
      ) : null}
      {current ? (
        <>
          <span className="topbar__sep" aria-hidden="true" />
          <nav className="places" aria-label="Your work">
            {/* The Overview is the bank's name, before this list. */}
            {PLACES.filter((p) => p.side === "work" && p.id !== "overview").map((place) => (
              <PlaceLink key={place.id} place={place} bank={current} label={placeLabel(place, destination)}
                current={here === place.id ? (at?.page.id === place.home ? "page" : "location") : undefined} />
            ))}
          </nav>
        </>
      ) : null}
      <span className="topbar__spacer" />
      <RunPill />
      <AlsoAtWork />
      <ChatToggle />
      {current ? <NewButton bank={current} /> : null}
      <span className="topbar__sep" aria-hidden="true" />
      <ModelAndCost />
      {/* A newer version is out (#57): told, never installed; desktop only. */}
      <NewVersion enabled={desktop === true} />
      <IconButton icon="help" label={ABOUT_WORDS.title} onClick={onHelp} />
      {/* On every server, not only the desktop app: Assistants is in its menu (2026-11-11). A developer's
          server shows the menu and says its settings come from .env. */}
      <Link className={inSettings ? "icon-btn is-on" : "icon-btn"} to={hrefFor("settings", { section: "keys" })}
        aria-label="Settings" title="Settings, and the Assistants" aria-current={inSettings ? "location" : undefined}><Icon name="settings" /></Link>
    </header>
  );
}

/* + New question, and beside it the four ways to start, several together among them: on the page behind the button alone,
   Michele didn't find that a batch was a thing (2026-12-30). */
function NewButton({ bank }: { bank: string }) {
  const navigate = useNavigate();
  return (
    <div className="split-btn">
      <Button size="sm" kind="primary" icon="plus" to={hrefFor("new_question", { bank })}>New question</Button>
      <MenuButton id="new" right
        items={ROADS.map((r) => ({ text: r.name, icon: r.icon, hint: r.says, hintBelow: true, explain: r.name,
          onSelect: () => navigate(hrefFor("new_question", { bank }, { way: r.id })) }))}
        button={(open, toggle) => (
          <button type="button" className="btn btn--primary btn--sm split-btn__more" onClick={toggle} aria-expanded={open} aria-haspopup="menu"
            aria-label="Several questions, and other ways to start" title="Several questions, and other ways to start"><Icon name="chev-down" /></button>
        )} />
    </div>
  );
}

/* One of the places of your work: a tab-like link, underlined when you are in it. */
function PlaceLink({ place, bank, label, current }:
  { place: PlaceEntry; bank: string; label: string; current: "page" | "location" | undefined }) {
  const to = navFor(place.id, bank);
  // In progress's number: what waits for you, as last read (no read of its own).
  const waiting = useWaitingCount(place.id === "in_progress" ? bank : null);
  if (!to) return null;
  return (
    <Link className="place" to={to} aria-current={current} title={place.description}>
      {label}
      {waiting ? <span className="place__count" aria-hidden="true">{waiting}</span> : null}
      {waiting ? <span className="sr-only">, {waiting} waiting for you</span> : null}
    </Link>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const { pathname, search } = useLocation();
  // The first run has no top bar: there is nothing to switch to or start yet.
  const bare = pathname.startsWith("/setup");
  const overview = useOverview();
  const at = pageAt(pathname, search);
  const bank = at?.params.bank ?? null;
  const { banks } = useBanks();
  // The last bank you opened (pages.ts); one that isn't set up is never remembered.
  useEffect(() => { if (bank && banks?.some((b) => b.name === bank)) rememberBank(bank); }, [bank, banks]);
  useRecordBackTrail(); // where every page's back link goes (issue #23)
  useScrollToTopOnNewPage(); // a page opened starts at its top, not as far down as the last one was
  useFollowAgentNavigation(); // the screen follows an agent's show_page (issue #6)
  useFollowDisplayChanges();
  useFollowBankChanges(); // and the bank list an assistant's move or delete (issue #31)
  // The bank's questions got ready for the preview while nothing else is asked (preview/readyQueue.ts).
  const readyFor = bank ?? lastBank(banks);
  return (
    <div className="app">
      <a className="skip-link" href="#main">Skip to the page</a>
      {!bare && readyFor && banks?.some((b) => b.name === readyFor) ? <GetReady bank={readyFor} /> : null}
      <KeepProvider>
        {/* The student preview's frame, loading MathJax off screen from the start: the first question opened takes it over warm. */}
        {bare ? null : <KeepWarm id={PREVIEW_ID}><StudentPreview prepared={null} error={null} onRetry={noop} onExpired={noop} versionKey="" /></KeepWarm>}
        {bare ? null : <TopBar onHelp={overview.open} />}
        <div className="workspace">
          <main id="main" tabIndex={-1}>
            {bare ? null : <ShellAreaTabs page={at?.page.id ?? null} bank={bank ?? lastBank(banks)} />}
            {children}
          </main>
          {bare ? null : <DockSlot />}
        </div>
      </KeepProvider>
      {overview.shown && !bare ? <OverviewDialog first={overview.shown === "first"} onClose={overview.close} onAbout={overview.open} /> : null}
      <AddingTray />
      {bare ? null : <WordHints />}
    </div>
  );
}

/*
 * Where this tab's conversation is working: the batch's page while the orchestrator talks
 * about one, the question's page while a Planner works on one, else nowhere (the Concierge
 * alone has no page of its own). The run pill goes there (Michele, 2026-10-28: it looked
 * like the way back to the batch, and only opened the chat).
 */
function workPageOf(id: string, state: SittingState): { href: string; what: string } | null {
  const conv = state.conversation;
  if (state.talking_to === "orchestrator" && conv.batch?.bank_name && conv.batch.number) {
    return { href: hrefFor("batch", { bank: conv.batch.bank_name, number: conv.batch.number }), what: "the batch" };
  }
  const bank = conv.question.bank_name;
  if (state.talking_to === "planner" && bank && conv.phase && conv.phase !== "ended") {
    return { href: hrefFor("conversation", { bank, sitting: id }), what: "the question" };
  }
  return null;
}

/* What ending the conversation keeps, in words that fit who you are talking to (2.1). */
function finishLaterWords(talkingTo: string): { title: string; text: string } {
  if (talkingTo === "planner") {
    return { title: "End this conversation?", text: "The draft stays in In progress, and you can carry on with the AI from there." };
  }
  if (talkingTo === "orchestrator") return { title: "End this chat?", text: "The batch waits on its page." };
  return { title: "End this chat?", text: "It stays in Past conversations." };
}

/* A chat with nothing held for the person: the Guide's or the Coordinator's (a Planner holds a plan or a draft). */
function plainChat(state: SittingState): boolean {
  return state.talking_to === "concierge" || state.talking_to === "orchestrator";
}

/* Who the pill names, from the sitting's talking_to. */
const PILL_NAMES: Record<string, string> = { planner: "Planner", concierge: "Guide", orchestrator: "Coordinator" };

/*
 * What the pill says, in a few words, and the full sentence behind them (its hover and its
 * accessible name). The pill used to show the full status line ("The draft passed STACK's checks;
 * the Planner is reviewing it (build round 1)…") over two lines, which cut it and squeezed the
 * bank's name to "Stand-…" at 1440 px: now the few words, on one line, and the pill gives way
 * before the bank's name does (Michele's yes, 2026-10-30; it reverses the night's item 16).
 */
function pillWords(state: SittingState): { short: string; full: string } {
  const name = PILL_NAMES[state.talking_to];
  const { phase, round } = state.conversation;
  if (state.state === "stopping") return { short: "Stopping after this step…", full: "Stopping after this step…" };
  if (state.state === "waiting_for_user") {
    if (phase === "review") return { short: "Review ready", full: "The draft is ready for your review" };
    // A chat with the Guide or the Coordinator only waits for your next message: nothing is held for you
    // (Michele, 2026-12-03: "there is still the finish later while i approved everything", the batch done).
    if (plainChat(state)) return { short: "Chat open", full: `The ${name ?? "assistant"}'s chat is open: it answers when you write` };
    return { short: "Waiting for you", full: name ? `The ${name} is waiting for you` : "The assistant is waiting for you" };
  }
  // While working: the server's own status line is the full sentence (agents/run_status.py).
  const full = (state.activity || "").replace(/…$/, "");
  const short = phase === "building" ? (round > 1 ? `Building, build ${round}` : "Building")
    : phase === "review" ? "Planner reviewing the draft"
      : phase === "planning" ? "Planner working on the plan"
        : phase === "finishing" ? "Finishing up"
          : `${name ?? "Assistant"} working`;
  return { short, full: full || short };
}

/*
 * The run pill (mockup components.js, C.runPill): what this tab's conversation is doing,
 * a click away from it (the page it works on, see workPageOf, and the chat). While an
 * assistant works: a red Stop that asks nothing (Ctrl+. too; Esc never stops). While it
 * waits for you: a quiet "Finish later", which asks once, in words that fit who you are
 * talking to (the draft, the batch or the chat stays). Both send the server's stop command,
 * accepted in every state. Its words are a few, on one line (pillWords).
 */
function RunPill() {
  const chat = useChat();
  const chatWindow = useChatWindow();
  const compose = useCompose();
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  const { banks } = useBanks();
  const conversation = chat.sitting;
  const being = useWork(conversation);
  const [problem, setProblem] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  const state = conversation?.state ?? null;
  const live = isLive(state);
  const waiting = state?.state === "waiting_for_user";
  const stop = () => {
    setAsking(false);
    if (!conversation) return;
    conversation.send({ type: "stop" }).then(setProblem);
  };
  useEffect(() => {
    if (!live) return;
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === ".") { e.preventDefault(); if (waiting) setAsking(true); else stop(); }
    };
    // Ctrl+. works in the chat's own window too.
    const wins = chatWindow ? [window, chatWindow] : [window];
    wins.forEach((w) => w.addEventListener("keydown", onKey));
    return () => wins.forEach((w) => w.removeEventListener("keydown", onKey));
  });
  if (!conversation || !state || !live) return null;
  // A chat that only waits for your next message, with its panel in sight, needs no second notice up
  // here ("Chat open · End chat" sat over every page after one question to the Guide, 2026-12-28).
  if (waiting && plainChat(state) && chat.panelOpen && !chat.railed) return null;
  const { short, full } = pillWords(state);
  const dot = state.state === "stopping" ? "pulse--idle" : waiting ? "pulse--wait" : "pulse--live";
  const writing = being && state.talking_to === "concierge" ? hrefFor("blank_question", { bank: bankOf(pathname) ?? lastBank(banks) ?? "" }, { writing: 1 }) : null;
  const work = writing ? { href: writing, what: "the question being written" } : workPageOf(conversation.id, state);
  const away = !!work && pathname + (writing ? search : "") !== work.href;
  const open = () => {
    if (away) navigate(work!.href);
    // After the move, so the chat's place on the new page is drawn before the cursor goes in.
    // "its conversation": the pill opens the conversation it shows, whatever page this is.
    window.setTimeout(() => compose("its conversation"), away ? 120 : 0);
  };
  const opens = away ? `Open ${work!.what} and the chat` : "Open the chat";
  const words = finishLaterWords(state.talking_to);
  return (
    <div className={`run-pill run-pill--${waiting ? "waiting" : "working"}`} role="group" aria-label="The assistant">
      <button type="button" className="run-pill__text" title={`${full}\n${opens}`} aria-label={`${full.replace(/[.…]+$/, "")}. ${opens}`} onClick={open}>
        <span className={`pulse ${dot}`} aria-hidden="true" /><span className="run-pill__label">{short}</span>
      </button>
      {state.state === "stopping" ? null : waiting ? (
        <button type="button" className="run-pill__later" onClick={() => setAsking(true)}
          aria-label={plainChat(state) ? "End chat" : "Finish later"} title={`${plainChat(state) ? "End chat" : "Finish later"}: ${words.text}`}>
          <Icon name="x" />
        </button>
      ) : (
        <button type="button" className="btn btn--stop btn--sm btn--pill" onClick={stop} title="Stop the assistant (Ctrl+.)">
          <Icon name="stop" /><span>Stop</span>
        </button>
      )}
      {asking ? (
        <Dialog title={words.title} onClose={() => setAsking(false)}
          foot={<>
            <Button kind="quiet" onClick={() => setAsking(false)}>Keep talking</Button>
            <Button kind="primary" onClick={stop}>End it</Button>
          </>}>
          <p>{words.text}</p>
        </Dialog>
      ) : null}
      {problem ? <span className="sr-only" role="alert">{problem}</span> : null}
    </div>
  );
}

/* A chat left with no work in it, only waiting for a next message: not "at work" (it is in Past conversations). */
function idleChat(now: NonNullable<ChatConversationItem["now"]>): boolean {
  return now.state === "waiting_for_user" && (!now.phase || now.phase === "ended");
}

/* Everything else at work, beside the run pill (issue #38): a question started while another was
   with the AI gets its own conversation, and the one left goes on here, with Open and Stop, so
   nothing runs (and bills) out of sight. Read every few seconds from the conversation list. */
function AlsoAtWork() {
  const chat = useChat();
  const navigate = useNavigate();
  const [others, setOthers] = useState<ChatConversationItem[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const mine = chat.conversation?.id ?? null;
  useEffect(() => {
    let live = true;
    const read = () => chatApi.list().then(({ conversations }) => {
      if (live) setOthers(conversations.filter((c) => c.now && c.id !== mine && !idleChat(c.now)));
    }, () => undefined);
    read();
    const timer = window.setInterval(read, 5000);
    return () => { live = false; window.clearInterval(timer); };
  }, [mine]);
  if (!others.length) return null;
  const open = (c: ChatConversationItem) => {
    const now = c.now!;
    // A question in progress: its page, whose chat column is that conversation. Anything else: the chat.
    // Not by who spoke last: a Planner just started hasn't spoken yet (talking_to is still the Guide's).
    if (now.bank_name && now.phase && now.phase !== "ended") {
      navigate(hrefFor("conversation", { bank: now.bank_name, sitting: now.sitting }));
    } else {
      chat.open(c.id).then(setProblem);
    }
  };
  const stop = (c: ChatConversationItem) => {
    api.command(c.now!.sitting, { type: "stop" }).then(() => setProblem(null),
      (e) => setProblem(e instanceof ApiError ? e.detail : String(e)));
  };
  const items: MenuEntry[] = others.flatMap((c, i) => [
    ...(i ? ["sep" as const] : []),
    { label: c.title || "A conversation" },
    { text: "Open", hint: atWorkWords(c.now!), onSelect: () => open(c) },
    ...(c.now!.state === "working" ? [{ text: "Stop", icon: "stop", onSelect: () => stop(c) }] : []),
  ]);
  const count = others.length;
  return (
    <>
      <MenuButton id="also-at-work" right items={items} button={(isOpen, toggle) => (
        <button type="button" className="btn btn--quiet btn--sm btn--pill also-at-work" aria-expanded={isOpen}
          aria-haspopup="menu" onClick={toggle} title={`${count} more at work: your other conversations with the assistants, still going`}>
          <span className="pulse pulse--live" aria-hidden="true" /><span>{count} more<span className="also-at-work__rest"> at work</span></span>
        </button>
      )} />
      {problem ? <span className="sr-only" role="alert">{problem}</span> : null}
    </>
  );
}

function atWorkWords(now: NonNullable<ChatConversationItem["now"]>): string {
  if (now.state === "stopping") return "Stopping";
  if (now.state === "waiting_for_user") return now.phase === "review" ? "Review ready" : "Waiting for you";
  return now.phase === "building" ? "Building" : now.phase === "review" ? "Reviewing" : "Working";
}

/* Show the chat and put the cursor in its message box (on the AI author's page it is already
   there; in its own window, that window comes to the front). */

/* Chat: open or hide the panel; in its own window, go to it; folded to the rail, open it.
   A dot while the agents wait for you and the panel isn't shown in full. */
function ChatToggle() {
  const chat = useChat();
  const chatWindow = useChatWindow();
  const compose = useCompose();
  const state = chat.sitting?.state ?? null;
  const railed = chat.panelOpen && chat.railed;
  const shown = (chat.panelOpen && !chat.railed) || chat.hostedByPage || !!chatWindow;
  const waits = !shown && isLive(state) && state!.state === "waiting_for_user";
  const toggle = () => {
    if (chatWindow || chat.hostedByPage || railed) { compose("its conversation"); return; }
    chat.setPanelOpen(!chat.panelOpen);
    if (!chat.panelOpen && chat.railHere) chat.setRailed(false); // asked for: in full, not the rail
  };
  return (
    <button type="button" className={shown ? "btn btn--sm chat-toggle is-on" : "btn btn--sm chat-toggle"} aria-pressed={shown}
      title={chatWindow ? "The chat is in its own window: go to it" : chat.hostedByPage ? "The chat is on this page" : shown ? "Hide the chat" : "Show the chat"}
      onClick={toggle}>
      <Icon name="chat" /><span>Chat</span>
      {waits ? <span className="chat-toggle__dot" aria-hidden="true" /> : null}
      {waits ? <span className="sr-only"> (waiting for you)</span> : null}
    </button>
  );
}

/*
 * Where the chat shows on every page: on the right, while it is open and no page shows it in
 * its own column. In its own window, the page takes the whole width and a line floats in the
 * corner; the slot stays (hidden), so the chat follows the page and comes back here. On the
 * pages but the AI page, a plan and a batch it starts as a narrow rail (chat/ChatDock.tsx ChatRail): the chat itself waits
 * off screen meanwhile, still alive, with what was typed in it.
 */
function DockSlot() {
  const chat = useChat();
  const away = !!useChatWindow();
  const { pathname } = useLocation();
  const bank = pageAt(pathname)?.params.bank ?? null;
  if (chat.hostedByPage || (!chat.panelOpen && !away)) return null;
  if (chat.railed && !away) return <div className="chat-dock chat-dock--rail"><ChatRail /></div>;
  return (
    <div className={away ? "chat-dock is-away" : "chat-dock"}>
      {away ? <ChatAwayLine floating /> : <ResizeHandle panel={CHAT_WIDTH} />}
      <Keep id={CHAT_ID} className={away ? "chat-dock__slot is-away" : "chat-dock__slot"}
        title={bank ? `Chat · ${bank}` : "Chat with the agents"}><ChatDock /></Keep>
    </div>
  );
}
