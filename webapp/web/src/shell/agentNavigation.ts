/*
 * The page follows the agents (issue #6 point 2; Michele, 2026-10-22: "any page of the app,
 * also go back and similar"). The Concierge, the Planner and the orchestrator have one tool, show_page
 * (agents/show_page_tool.py), which checks the names it is given and writes a "show_page"
 * record with its target; here the record becomes an address, from the app's own routes,
 * and the screen moves. Nothing is changed: it is a navigation like a click.
 *
 * WHICH RECORDS ARE FOLLOWED: only the ones written after this tab opened. A conversation's
 * earlier records arrive again on every load (the transcript), and following them would
 * jump the screen to wherever an agent sent it last week. Records carry the server's clock,
 * and so does the sitting's state (server_time): the tab works out the server's time at its
 * own load from the first state it sees, and follows records from then on. What it followed
 * is remembered per sitting (sessionStorage), so a reload doesn't follow it again.
 */
import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { api, type EventItem } from "../api";
import { bankInAddress, forgetBankListing, useBanks } from "../bankData";
import { useChat } from "../chat/useChat";
import type { ConversationData } from "../chat/conversation";
import { TEXT_SIZES, THEME_KEY, applyTheme, chooseTextSize, type Theme } from "../settings/theme";
import { stepsBackTo, useCameFrom } from "./backTrail";
import { hrefFor, lastBank, pageAt } from "./pages";
import { forgetBankWork } from "../work/workData";
import { tryingFor } from "../preview/trying";

export interface PageTarget {
  page: string;
  bank_name?: string;
  relative_path?: string;
  version?: number;
  branch_name?: string;
  draft?: boolean;
  number?: number;
  search?: string;
  closed?: boolean;
  layer?: string;
  agent?: string;
  part?: string;
  doc_page?: string;
  section?: string;
  quiz?: string;
  quiz_stem?: string;
  run?: string;
}

/*
 * The address of `target`; `bank` is the one to use when it names none, `sitting` the chat's
 * live sitting. null when there is nowhere to go (no bank at all). "back" and "forward" have
 * none. Each case keeps the name the assistants use (agents/show_page_tool.py's PAGES; a test
 * ties the two), and its address comes from the page list (shell/pages.json).
 */
export function addressFor(target: PageTarget, bank: string | null, sitting: string | null): string | null {
  const b = target.bank_name || bank;
  const path = target.relative_path;
  switch (target.page) {
    case "overview": return b ? hrefFor("overview", { bank: b }) : null;
    case "questions": return b ? hrefFor("questions", { bank: b }, { q: target.search }) : null;
    case "question": return b && path ? hrefFor("question", { bank: b, path }, { v: target.draft ? "draft" : target.version }) : null;
    case "editor": return b && path ? hrefFor("editor", { bank: b, path }, { v: target.draft ? "draft" : target.version }) : null;
    case "plan": return b && path ? hrefFor("plan", { bank: b, path }, { branch: target.branch_name }) : null;
    case "new_question": return b ? hrefFor("new_question", { bank: b }) : null;
    case "blank_question": return b ? hrefFor("blank_question", { bank: b }) : null;
    case "conversation": return b && sitting ? hrefFor("conversation", { bank: b, sitting }) : null;
    case "requests": return b ? hrefFor("requests", { bank: b }, { state: target.closed ? "closed" : undefined }) : null;
    case "request": return b && target.number ? hrefFor("request", { bank: b, number: target.number }) : null;
    case "batch": return b && target.number ? hrefFor("batch", { bank: b, number: target.number }) : null;
    case "drafts": return b ? hrefFor("drafts", { bank: b }) : null;
    case "materials": return b ? hrefFor("materials", { bank: b }) : null;
    case "document": return b && target.run ? hrefFor("document", { bank: b, run: target.run }) : null;
    case "set": return b && target.run ? hrefFor("set", { bank: b, run: target.run }) : null;
    case "analysis": return b && target.run ? hrefFor("analysis", { bank: b, run: target.run }) : null;
    case "quizzes": return b ? hrefFor("quizzes", { bank: b }) : null;
    case "quiz": return b && target.quiz_stem ? hrefFor("quiz", { bank: b, quiz: target.quiz_stem }) : null;
    case "quiz_editor":
      if (!b) return null;
      return target.quiz_stem ? hrefFor("quiz_editor", { bank: b, quiz: target.quiz_stem }) : hrefFor("new_quiz", { bank: b });
    case "rules": return b ? hrefFor("rules", { bank: b }, { layer: target.layer }) : null;
    case "agents": return hrefFor("agents", {}, { agent: target.agent, part: target.agent ? target.part : undefined });
    case "pipeline": return hrefFor("pipeline");
    case "documentation": return hrefFor("documentation", {}, { page: target.doc_page });
    case "settings":
      // Settings > Assistants moved (2026-10-30): an assistant's on/off, model and effort are changed on the Pipeline.
      return target.section === "assistants" ? hrefFor("pipeline") : hrefFor("settings", { section: target.section || "keys" });
    case "design": return hrefFor("design");
    default: return null;
  }
}

const STORE = "agent-navigation-followed";
const loadedAt = Date.now();
// The server's clock minus this tab's, from the first sitting state seen; null until then.
let serverOffset: number | null = null;

function followedUpTo(sitting: string): number {
  try { return Number(JSON.parse(sessionStorage.getItem(STORE) ?? "{}")[sitting] ?? 0); } catch { return 0; }
}
function rememberFollowed(sitting: string, seq: number) {
  try {
    const all = JSON.parse(sessionStorage.getItem(STORE) ?? "{}");
    all[sitting] = seq;
    sessionStorage.setItem(STORE, JSON.stringify(all));
  } catch { /* storage blocked: a reload may follow the last move again, harmlessly */ }
}

/* The Guide starts writing a new question itself (agents/guide_work.py), on its own and not one of a set. */
const beginsToWrite = (e: EventItem) => e.event === "guide_working" && !!e.details?.card && !!e.details?.new && !e.details?.of_set;

/* Written after this tab opened (server clock; whole seconds, so a second's slack). */
function writtenSinceLoad(event: EventItem): boolean {
  if (serverOffset == null || !event.timestamp) return false;
  return new Date(event.timestamp).getTime() >= loadedAt + serverOffset - 1500;
}

/*
 * Called once, in the shell: the screen follows the agents' show_page records, of the tab's chat; and on an
 * AI page whose conversation isn't the tab's chat (a batch question's Planner beside the Coordinator's dock),
 * of that conversation too (`other`). Before, only the tab's chat was followed: the Planner said "I've opened
 * it on your screen" and nothing moved (Michele's batch, 2026-12-03).
 */
export function useFollowAgentNavigation(other?: ConversationData | null) {
  const chat = useChat();
  const navigate = useNavigate();
  const location = useLocation();
  const from = useCameFrom();
  const { banks } = useBanks();
  const sitting = other === undefined ? chat.sitting : other;
  const handled = useRef(new Map<string, number>());
  const [waited, setWaited] = useState(0);

  const serverTime = sitting?.state?.server_time;
  useEffect(() => {
    if (serverTime && serverOffset == null) serverOffset = new Date(serverTime).getTime() - Date.now();
  }, [serverTime]);

  useEffect(() => {
    if (!sitting?.id || serverOffset == null) return;
    const id = sitting.id;
    const done = handled.current.get(id) ?? followedUpTo(id);
    const writingPage = new URLSearchParams(location.search).has("writing");
    const fresh = sitting.events.filter((e) => (e.event === "show_page" || beginsToWrite(e)) && e.seq > done && writtenSinceLoad(e));
    if (!fresh.length) return;
    if (writingPage && tryingFor()) {   // they are trying the question just written: its editor can wait
      const later = window.setTimeout(() => setWaited((n) => n + 1), tryingFor() + 50);
      return () => window.clearTimeout(later);
    }
    const last = fresh[fresh.length - 1]; // several at once: only where the agent left the screen matters
    handled.current.set(id, last.seq);
    rememberFollowed(id, last.seq);
    const target = (last.details?.target ?? {}) as PageTarget;
    const move = (address: string) => { if (target.page !== "set") chat.bringAlong(address); navigate(address); };   // a set has its own box
    if (beginsToWrite(last)) {
      // A question asked for in the chat fills in on the editor's page, unless the person is in the middle of something else.
      const on = pageAt(location.pathname, location.search)?.page.id ?? "";
      const at = bankInAddress(location.pathname) ?? lastBank(banks);
      if (at && !writingPage && ["overview", "questions", "question", "new_question"].includes(on)) move(hrefFor("blank_question", { bank: at }, { writing: 1 }));
      return;
    }
    // The page that filled in is that question's editor now: the same form, unlocked.
    if (writingPage && target.page === "question" && target.draft) target.page = "editor";
    if (target.page === "back") {
      const steps = from ? stepsBackTo(from) : null;
      if (steps != null) navigate(steps);
      else if (from) navigate(from.path);
      else navigate(-1);
      return;
    }
    if (target.page === "forward") { navigate(1); return; }
    // The bank the target names, else the one on screen, else the sitting's, else the last one opened.
    const bank = bankInAddress(location.pathname) ?? sitting?.state?.conversation.question.bank_name ?? lastBank(banks);
    const address = addressFor(target, bank, id);
    if (address) move(address);
    // A draft just written or changed, perhaps the one on screen already: the same address moves nothing, so it is read again.
    if (target.draft && bank) forgetBankWork(target.bank_name || bank);
    // Only the newest record decides; the location and the back trail are read, not watched.
  }, [sitting?.id, sitting?.events, serverTime, waited]); // eslint-disable-line react-hooks/exhaustive-deps
}

/* Called once, in the shell: the look an assistant was asked for (agents/show_page_tool.py's change_display). */
export function useFollowDisplayChanges() {
  const { sitting } = useChat();
  const done = useRef(new Set<string>());
  useEffect(() => {
    if (!sitting?.id || serverOffset == null) return;
    for (const e of sitting.events) {
      const id = `${sitting.id}:${e.seq}`;
      if (e.event !== "display_changed" || done.current.has(id) || !writtenSinceLoad(e)) continue;
      done.current.add(id);
      const size = String(e.details?.text_size ?? ""), theme = String(e.details?.theme ?? "");
      if (TEXT_SIZES.some(([known]) => known === size)) chooseTextSize(size);
      if (theme) {
        applyTheme(theme as Theme);
        try { localStorage.setItem(THEME_KEY, theme); } catch { /* this window only */ }
      }
    }
  }, [sitting?.id, sitting?.events, sitting?.state?.server_time]);
}

/*
 * Called once, in the shell: when an assistant moved or deleted questions (the Concierge's
 * apply_bank_change, issue #31: a `bank_changed` record), or a draft went into the bank (the
 * Planner's merge after Add to bank: `pr_merged`), the bank is read again, on the server and on
 * this page, so the list, its drafts and the question on screen show the change without Read the bank again. Here, not on the AI page:
 * added from the chat beside Questions, the new question stayed out of the list (blind trial,
 * 2026-10-31).
 */
export const BANK_CHANGED = "stacker:bank-changed";
export function useFollowBankChanges() {
  const chat = useChat();
  const sitting = chat.sitting;
  const handled = useRef(new Map<string, number>());
  const drafted = useRef(new Map<string, number>());
  useEffect(() => {
    if (!sitting?.id || serverOffset == null) return;
    const done = handled.current.get(sitting.id) ?? -1;
    // A question the Guide just saved on a draft: In progress reads its drafts again. It said "Nothing in progress"
    // until Read it again was pressed, when the person had gone there to wait (T11, T17, 2026-12-29).
    const saved = sitting.events.filter((e) => e.event === "question_preview" && !!e.details?.branch_name && !!e.details?.bank_name
      && e.seq > (drafted.current.get(sitting.id!) ?? -1) && writtenSinceLoad(e));
    if (saved.length) {
      drafted.current.set(sitting.id, saved[saved.length - 1].seq);
      for (const bank of new Set(saved.map((e) => String(e.details?.bank_name)))) forgetBankWork(bank);
    }
    const fresh = sitting.events.filter((e) => (e.event === "bank_changed" || e.event === "pr_merged") && e.seq > done && writtenSinceLoad(e));
    if (!fresh.length) return;
    handled.current.set(sitting.id, fresh[fresh.length - 1].seq);
    // A merge names no bank: it is the sitting's question's.
    const ownBank = sitting.state?.conversation.question.bank_name ?? "";
    const bankOf = (e: typeof fresh[number]) => e.event === "pr_merged" ? ownBank : String(e.details?.bank_name ?? "");
    for (const bank of new Set(fresh.map(bankOf).filter(Boolean))) {
      api.refresh(bank).catch(() => undefined).finally(() => {
        forgetBankListing(bank);
        forgetBankWork(bank);
        window.dispatchEvent(new CustomEvent(BANK_CHANGED, { detail: bank }));  // the Overview reads its settings and description again
      });
    }
  }, [sitting?.id, sitting?.events]);
}
