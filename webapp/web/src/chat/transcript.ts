/*
 * The conversation's rows, from its events (agents/display_projection.py sends them):
 * who said what, the thinking folded under the message it led to ("Thought for 12 s"),
 * the plan card (the Planner's finalize_plan), one build card per build round (its
 * steps in plain words, with the thinking inside), the review card, and quiet status
 * lines. Pure: the same events always give the same rows.
 *
 * Since the UI restructure (docs/ui_restructure.md 8.6, 2026-10-30): the line where a Planner
 * takes a question ("Writing “…” with the Planner · Open its page", the "started" row), a plan
 * written inside a Planner's message drawn as a short card in plain words (not raw capitals),
 * and each sitting's ending with what its question became, for the chat's next steps.
 *
 * WHAT IS LEFT OUT: the agents' other tool calls (reading the STACK documentation and
 * so on: the build card and the status line say what is happening), the cost of a call
 * (never shown during a run), and the records that only carry data for the page (the
 * question's XML on a draft, which the preview shows).
 */
import type { EventItem, Observation, RuleLayer, SittingState } from "../api";

export type Who = "planner" | "concierge" | "author" | "retriever" | "orchestrator";

export interface Thought { seconds: number | null; text: string }

/* Where a plan is: its question and the draft's branch (the plan editor opens it there). */
export interface PlanPlace { bank: string; path: string; branch: string }

/* "again": an attempt that wasn't right yet, with another one after it. Nothing for the person to do, so never a red cross. */
export type StepState = "done" | "failed" | "again" | "current" | "pending";
export interface Step { key: string; state: StepState; text: string; quote?: string; thought?: Thought; detail?: string; fold?: string; writing?: boolean }   // fold: what the closed detail is called
/* A note the person sent while the build ran (agents/agent_notes.py): who it is for, and whether that agent has read it. */
export interface BuildNote { key: string; number: number; to: "author" | "planner"; text: string; read: boolean;
  /* Who sent it: the person, or the orchestrator of a batch (session 5). */
  by: "person" | "orchestrator" }

/* One remark of a practice student (agents/students.py's as_records). */
export interface TriedFinding { number: string; student_title: string; variant: number; about: string; answers: Record<string, string>; what_happened: string; why_wrong: string }
/* How the message that sends their remarks back begins: a row whose remarks were sent has no button any more. */
export const PUT_RIGHT = "Put right what the practice students found";

export type Row =
  | { kind: "you"; key: string; text: string }
  /* `plan` and `after`: a plan written inside the message, shown as a short card, and the words after it. */
  | { kind: "agent"; key: string; who: Who; text: string; thought?: Thought; plan?: [string, string][]; after?: string; verdict?: boolean }
  | { kind: "thinking"; key: string; who: Who; thought: Thought }
  | { kind: "status"; key: string; text: string; tone?: "ok" | "bad" }
  /* An assistant saved, changed or removed a rule (agents/rules.py): the line, and what Undo puts back. */
  | { kind: "rule"; key: string; text: string; layer: RuleLayer; bank: string; before: string; after: string; url: string }
  /* An assistant changed the person's own copy of a part or a reference page (agents/instructions_tool.py). */
  | { kind: "instructions"; key: string; text: string; target: string; path: string; agent: string; before: string; after: string }
  /* A trivial fix to the assistants' instructions, opened as a pull request for a maintainer (agents/reporting.py). */
  | { kind: "fix"; key: string; url: string; title: string }
  /* The Guide made something ready for Moodle: its Download button (agents/concierge.py's export_to_moodle). */
  | { kind: "sheet"; key: string; text: string; bank: string; paths: string[]; quiz: string; branch: string; title: string; language: string; answers: boolean }
  | { kind: "moodle"; key: string; text: string; bank: string; paths: string[] | null; category: string; branch: string }
  /* What the Guide changed in a question, line by line, folded (agents/guide_work.py). */
  | { kind: "changed"; key: string; text: string; lines: string[] }
  | { kind: "tried"; key: string; text: string; title: string; path: string; findings: TriedFinding[]; sent: boolean }
  /* An assistant asked to go online (agents/web_access.py): what it would look up. */
  | { kind: "web"; key: string; wanted: string; search: boolean; answered: boolean }
  /* A problem reported to the project (agents/reporting.py): filed (its link) or drafted (to file). */
  | { kind: "report"; key: string; filed: boolean; repo: string; title: string; body: string; number: number;
      url: string; upstream: boolean; commented: boolean }
  | { kind: "handoff"; key: string; text: string }
  /* A Planner took a question (the link line to its page). `sitting`: filled by joinedRows, which knows it. */
  | { kind: "started"; key: string; place: PlanPlace; origin: Origin; sitting?: string }
  | { kind: "plan"; key: string; plan: string; sections: [string, string][]; where?: PlanPlace }
  | { kind: "build"; key: string; round: number; startedAt: string | null; endedAt: string | null; steps: Step[]; open: boolean; notes: BuildNote[] }
  /* A question written or changed at once (agents/guide_work.py): its work as it goes. `asked`: the person's own words,
     for a new one, which can still be planned first; `of`: its name in a set (agents/several_now.py); `at`: where the draft is. */
  | { kind: "quick"; key: string; title: string; of: string; changing: boolean; asked: string; startedAt: string | null; endedAt: string | null;
      steps: Step[]; question: string; looked: boolean; at?: PlanPlace }
  | { kind: "review"; key: string; round: number; translation: boolean; buildPassed: boolean; observations: Observation[] }
  | { kind: "error"; key: string; text: string }
  /* `outcome`: "finished", "stopped", "crashed", or "replaced" (stopped by the app when a new question
     started in the conversation: joinedRows says so). `question`: what the sitting's question became. */
  | { kind: "ended"; key: string; outcome: string; question?: QuestionEnding };

/* How a question's sitting began: + New question, Change with the AI, a draft (an issue's, or Carry on),
   or the chat (the Concierge handed it over). `issue`: the issue it is for, when it is one's. */
export interface Origin { how: "new" | "change" | "draft" | "chat"; issue?: number }

/* What a question's sitting left behind: the next steps after it (next/chat.json, next/conversation.json). */
export type Ending = "added" | "kept" | "stopped" | "crashed" | "discarded";
export interface QuestionEnding { place: PlanPlace; ending: Ending; origin: Origin }

const AGENTS: Who[] = ["planner", "concierge", "author", "retriever", "orchestrator"];
/* Who the person is talking to, from the sitting's state: the Concierge when nothing is live (a message starts it). */
export function talkingTo(state: SittingState | null): Who {
  const live = !!state && (state.state === "working" || state.state === "waiting_for_user" || state.state === "stopping");
  const agent = live ? state.talking_to : "";
  return agent === "planner" || agent === "author" || agent === "retriever" || agent === "orchestrator" ? agent : "concierge";
}

const asWho = (agent?: string): Who => (AGENTS.includes(agent as Who) ? (agent as Who) : "planner");
/* The agents the person talks with (the orchestrator about a batch, session 5); every other one (the AI author,
   the reference picker, the students) works inside the build card. */
const talks = (agent?: string) => agent === "planner" || agent === "concierge" || agent === "orchestrator" || agent === "user";

/* A status record worth a line, in plain words; null to leave it out. */
function statusLine(e: EventItem): { text: string; tone?: "ok" | "bad" } | null {
  const d = e.details ?? {};
  switch (e.event) {
    case "new_question": return { text: "Started a new question: its draft is being made in your bank." };
    case "path_renamed": return { text: e.text ?? "" }; // the name was taken by another draft, so "_2" was added
    case "question_preview": return null; // the preview shows it
    case "draft_ready": return null; // the review card and the preview show it
    // The note itself is written for the agent; the person reads what it was about on the "Sees:" line.
    case "selection_note": return null;
    case "navigation": return null;
    case "show_page": return { text: e.text ?? "" }; // the screen moved: say where (agents/show_page_tool.py)
    case "touching_up": case "touched_up": return { text: e.text ?? "", tone: "ok" }; // agents/guide_work.py: usable, and still looked at
    case "display_changed": return { text: e.text ?? "", tone: "ok" }; // agents/show_page_tool.py
    case "guide_working": return { text: e.text ?? "" }; // a question being written has its own card (the "quick" row)
    case "phase_start": return null;
    case "pr_updated": case "pr_closed": case "branch_kept": return null;
    case "pr_merged": return { text: "Added to your bank.", tone: "ok" };
    // Questions moved or deleted from the chat (issue #31): the words are the server's.
    case "bank_changed": return { text: e.text ?? "", tone: d.merged ? "ok" : undefined };
    case "branch_deleted": return { text: "The draft was deleted. Your bank wasn't changed." };
    case "paused": return { text: "Kept as a draft: it stays in your bank's drafts until you come back to it." };
    case "abandoned": return null; // the ending says it
    case "qtest_expectations_adopted": return { text: "The marks you confirmed are now what its question tests expect.", tone: "ok" };
    case "decision_refused": return { text: e.text ?? "", tone: "bad" };
    case "approve_with_the_button": return { text: e.text ?? "" };
    // Automatic loops are capped (2026-11-01): a retry the Planner sent on its own waits for the person.
    case "version_put_back": case "rounds_alone_held": return { text: e.text ?? "" };
    case "review_decision": return null; // the person's own message says what they pressed
    case "question_session_ended": return null; // the ending row says it
    case "stopped": return { text: e.text ?? "Stopped.", tone: "bad" };
    case "done": return null;
    case "skipped": return null;
    case "multilingual_done": return { text: "Translations added." };
    // The plan file written on the draft (issue #6 part B): the server words it by who saved it.
    case "plan_saved": return { text: e.text || (e.agent === "user" ? "You saved the plan." : "The Planner saved the plan.") };
    case "build_round_pause": return null; // the foot's Continue says it
    // A batch (agents/batch.py, session 5): its start, and a pause at its spending cap.
    case "batch_started": return { text: e.text ?? "" };
    case "batch_paused": return { text: e.text ?? "", tone: "bad" };
    case "batch_talk": return null;
    // The code gives the orchestrator every question's final review to check (its report follows).
    case "batch_cross_check": return { text: e.text ?? "" };
    case "plan_origin": return null; // the Build it button says it (as_is_from)
    // The approval of the batch plan, told to the Coordinator by the code (agents/batch.py, 2026-12-03).
    case "batch_plan_approved": return { text: e.text ?? "", tone: "ok" };
    // A batch the person let go on by itself (agents/batch.py's go_on): it builds the plan, or sends a fix.
    case "batch_went_on": return { text: e.text ?? "" };
    // The one road (issue #46): the Planner's sitting opens with the Guide's hand-over; the Guide's own record ends its part.
    case "handed_over": return { text: e.text ?? "" };
    case "handed_to_planner": return null;
    default:
      void d;
      return null;
  }
}

/* A reference sheet by its name, not its file: "reference/stack-docs/core/answer_tests.md" -> "Answer tests". */
export function sheetName(path: string): string {
  const stem = path.replace(/\\/g, "/").split("/").pop()?.replace(/\.[a-z]+$/i, "") ?? path;
  const words = stem.replace(/[_-]+/g, " ").trim();
  return words ? words[0].toUpperCase() + words.slice(1) : path;
}

/*
 * What STACK found in the last try, as a teacher would say it: the answer typed and the mark it got. From the checks' own words
 * (agents/stack_api_client.py: "input 'ans1': entered '2*x' (...)", "got score 0.5 (expected 1)"); "" when they say something else.
 */
export function wrongInWords(wrong: string): string {
  const first = wrong.split(/; ?Seed \d+:|; variant /)[0];
  const typed = [...first.matchAll(/input '\w+': entered '([^']*)'/g)].map((m) => m[1]).filter(Boolean);
  const mark = /got score ([\d.]+) \(expected ([\d.]+)\)/.exec(first);
  if (!typed.length || !mark) return "";
  const said = (m: string) => (Number(m) >= 1 ? "full marks" : Number(m) === 0 ? "no marks" : `${Math.round(Number(m) * 100)}% of the marks`);
  return `The answer ${typed.join(" and ")} gets ${said(mark[1])}, and should get ${said(mark[2])}.`;
}

/* The build card's steps, one record at a time (agents/authoring_loop.py, retrieved_authoring.py). */
function addStep(steps: Step[], e: EventItem, attempts: { n: number; of: number | null }) {
  const key = String(e.seq);
  const finishCurrent = (state: StepState = "done") => {
    const last = steps[steps.length - 1];
    if (last && last.state === "current") last.state = state;
  };
  /* A red cross and STACK's code for each attempt read as a crash (T17, 2026-12-29: "would have closed the page"):
     one calm line, what was wrong folded in it. */
  const tryAgain = (why: string, words: string) => {
    const last = steps[steps.length - 1];
    const said = { state: "again" as const, text: wrongInWords(words) || why, detail: words, fold: "What STACK said, word for word" };
    if (last?.state === "current") Object.assign(last, said);
    else steps.push({ key, ...said });
  };
  const d = e.details ?? {};
  const message = (e.text ?? "").replace(/^(FAILED|PASSED|UNREACHABLE):\s*/, "");
  // The students (agents/students.py): any agent that tries the passing draft, named by its own title.
  if (e.event === "trying" || e.event === "reported" || (e.event === "failed" && d.title)) {
    const name = String(d.title ?? e.agent);
    const mine = steps.find((s) => s.state === "current" && s.text.startsWith(name));
    if (e.event === "trying") steps.push({ key, state: "current", text: `${name} is trying the question as a student` });
    else if (mine) {
      const n = Number(d.findings ?? 0);
      mine.state = e.event === "failed" ? "failed" : "done";
      mine.text = e.event === "failed" ? `${name} couldn't finish` : `${name} tried it: ${n ? `${n} finding${n === 1 ? "" : "s"}` : "nothing wrong found"}`;
      if (e.event === "failed") mine.quote = e.text;
    }
    return;
  }
  switch (`${e.agent}/${e.event}`) {
    case "retriever/selecting":
      steps.push({ key, state: "current", text: "Choosing reference sheets for the AI author" });
      return;
    case "retriever/selected": {
      finishCurrent();
      const chosen = Array.isArray(d.selected) ? (d.selected as string[]) : [];
      const last = steps[steps.length - 1];
      if (last && last.text.startsWith("Choosing")) {
        last.text = chosen.length ? `Chose ${chosen.length} reference sheet${chosen.length === 1 ? "" : "s"}` : "Chose no reference sheets";
        last.detail = chosen.map(sheetName).join("\n");
      }
      return;
    }
    case "retriever/reused": {
      const chosen = Array.isArray(d.selected) ? (d.selected as string[]) : [];
      steps.push({ key, state: "done", text: `Reused the ${chosen.length} reference sheet${chosen.length === 1 ? "" : "s"}`, detail: chosen.map(sheetName).join("\n") });
      return;
    }
    case "pipeline/round_start":
      if (typeof d.max_rounds === "number") {
        attempts.n = typeof d.round === "number" ? d.round : attempts.n + 1;
        attempts.of = d.max_rounds;
      }
      return;
    case "author/proposing":
      finishCurrent();
      steps.push({ key, state: "current", text: attempts.n > 1 ? `Putting it right · try ${attempts.n}${attempts.of ? ` of ${attempts.of}` : ""}` : "Writing the question", writing: true });
      return;
    case "author/invalid_response": case "author/invalid_fields": case "author/scope_violation": case "author/empty_diff":
      tryAgain("It wasn't a complete question yet.", (e.text ?? "").replace(/^not a usable question yet:\s*/, ""));
      return;
    case "stack_api/observing":
      finishCurrent();
      steps.push({ key, state: "current", text: "Trying right answers and usual mistakes in STACK" });
      return;
    case "stack_api/checking":
      finishCurrent();
      steps.push({ key, state: "current", text: "Testing the draft with STACK" });
      return;
    case "stack_api/check_failed":
      tryAgain("STACK found something wrong.", message);
      return;
    case "stack_api/check_passed":
      finishCurrent();
      steps.push({ key, state: "done", text: "Passed STACK's tests: it builds and its question tests ran" });
      return;
    case "stack_api/check_warnings":
      // 2026-11-26: it passed, with imperfections that don't block (a clumsy display, a route no test reaches,
      // variants left out); each line says what and where.
      finishCurrent();
      steps.push({ key, state: "done", text: "Passed, with things to look at", quote: message });
      return;
    case "stack_api/unreachable":
      finishCurrent("failed");
      steps.push({ key, state: "failed", text: "STACK isn't answering, so the draft couldn't be tested", quote: message });
      return;
    case "pipeline/exhausted":
      finishCurrent("failed");
      steps.push({ key, state: "failed", text: `It didn't pass STACK's tests after ${d.max_rounds ?? "all its"} tries` });
      return;
    case "pipeline/stopped":
      finishCurrent("failed");
      steps.push({ key, state: "failed", text: "The build stopped here", quote: e.text });
      return;
    default:
      return;
  }
}

/* One record of a question being written at once: the build's own steps, its thinking and its text. */
function quickStep(row: Extract<Row, { kind: "quick" }>, e: EventItem, tries: { n: number; of: number | null }) {
  // The text with STACK's values in it (agents/first_look.py) takes the place of the text with boxes for them.
  if (e.event === "first_look") { row.question = e.text ?? ""; row.looked = true; return; }
  if (e.event === "question_so_far") { if (!row.looked) row.question = e.text ?? ""; return; }
  if (e.event === "close_by") {
    const found = Array.isArray(e.details?.found) ? (e.details.found as string[]) : [];
    const used = String(e.details?.used ?? "");
    row.steps.push({ key: String(e.seq), state: "done", text: e.text ?? "", detail: [...found, used ? `The AI author may start from “${used}”.` : ""].filter(Boolean).join("\n") });
    return;
  }
  if (e.event === "message") return; // the author's note goes to the Guide, who says what was made
  if (e.event === "thinking") {
    const last = row.steps[row.steps.length - 1];
    if (last) last.thought = { seconds: typeof e.details?.seconds === "number" ? (e.details.seconds as number) : null, text: e.text ?? "" };
    return;
  }
  // Attempts are counted through: a mending starts the build's own count again, and "try 2" twice reads as a restart.
  if (e.event === "round_start") return;
  if (e.agent === "author" && e.event === "proposing") tries.n += 1;
  addStep(row.steps, e, tries);
}

/* The work is over (or was cut short): nothing in it is under way any more. */
function closeQuick(row: Extract<Row, { kind: "quick" }>, at: string | null) {
  row.endedAt = at ?? "";
  const last = row.steps[row.steps.length - 1];
  if (last?.state === "current") last.state = at ? "done" : "pending";
}

/*
 * The rows. `liveRound`: true while the newest build card is still running (the page
 * knows from the sitting's state), so its last step shows as under way.
 */
export function rowsOf(events: EventItem[], buildRunning: boolean): Row[] {
  const rows: Row[] = [];
  let pendingThought: { who: Who; thought: Thought; key: string } | null = null;
  let build: Extract<Row, { kind: "build" }> | null = null;
  // The newest plan card, and the newest place a record named for the question's draft.
  let plan: Extract<Row, { kind: "plan" }> | null = null;
  let lockedByCall = false;   // the plan row of the finalize_plan call that the next locked plan_saved tells again
  let where: PlanPlace | undefined;
  const attempts = { n: 0, of: null as number | null };
  // The notes by number, so "read" finds its note on whichever build card it is (the Planner reads at the review).
  const notes = new Map<number, BuildNote>();
  // How the sitting began, and the question its Planner took (the first preview it showed).
  const origin = originOf(events);
  let taken: PlanPlace | undefined;
  let bankSeen = "";
  // What became of the question: added, kept, discarded (the ending row says which).
  let added = false, kept = false, discarded = false;
  // A Guide sitting that handed its question to a Planner (the one road, issue #46) ends there: the
  // Planner's sitting goes on in the same chat, opening with its own line, so no "over" line here.
  let handedOn = false;
  // The newest similar questions shown (similar_shown), so a choice names its question.
  let similar: SimilarCandidate[] = [];

  // Questions being written at once: one card each, by its name in a set ("" for one alone).
  const quick = new Map<string, { row: Extract<Row, { kind: "quick" }>; tries: { n: number; of: number | null } }>();
  let asked = "";
  let lastQuick: Extract<Row, { kind: "quick" }> | null = null;

  const flushThought = () => {
    if (!pendingThought) return;
    rows.push({ kind: "thinking", key: pendingThought.key, who: pendingThought.who, thought: pendingThought.thought });
    pendingThought = null;
  };

  for (const e of events) {
    const key = String(e.seq);
    if (e.kind === "waiting" || e.kind === "cost") continue;
    if (e.kind === "error" || e.kind === "finished") {
      for (const { row } of quick.values()) closeQuick(row, null);
      quick.clear();
    }
    if (e.kind === "error") {
      flushThought();
      rows.push({ kind: "error", key, text: e.message ?? "The assistant stopped because of an unexpected error." });
      continue;
    }
    if (e.kind === "finished") {
      flushThought();
      const outcome = e.outcome ?? "finished";
      if (handedOn && outcome === "finished") continue;
      const ending: Ending = added ? "added" : discarded ? "discarded" : kept ? "kept" : outcome === "crashed" ? "crashed" : "stopped";
      rows.push({ kind: "ended", key, outcome, ...(taken ? { question: { place: taken, ending, origin } } : {}) });
      continue;
    }
    const of = typeof e.details?.of_set === "string" ? e.details.of_set : "";
    if (e.event === "guide_working" && e.details?.card) {
      flushThought();
      const row: Extract<Row, { kind: "quick" }> = { kind: "quick", key, title: e.text ?? "", of, changing: !e.details.new && !of, asked: e.details.new ? asked : "",
        startedAt: e.timestamp ?? null, endedAt: null, steps: [], question: "", looked: false };
      quick.set(of, { row, tries: { n: 0, of: null } });
      lastQuick = of ? null : row;
      rows.push(row);
      continue;
    }
    if (e.event === "guide_worked") {
      const done = quick.get(of);
      if (done) closeQuick(done.row, e.timestamp ?? null);
      quick.delete(of);
      continue;
    }
    const writing = quick.get(of);
    if (writing && !talks(e.agent) && e.agent !== "interface") {
      quickStep(writing.row, e, writing.tries);
      continue;
    }
    if (e.event === "question_preview" && e.agent === "concierge" && lastQuick) {
      const d = e.details ?? {};
      lastQuick.at = { bank: String(d.bank_name ?? ""), path: String(d.relative_path ?? ""), branch: String(d.branch_name ?? "") };
      lastQuick = null;
    }
    if (e.agent === "user" && e.event === "message") asked = e.text ?? "";
    if (e.event === "handed_to_planner") handedOn = true;
    if (e.event === "pr_merged") added = true;
    if (e.event === "paused") kept = true;
    if (e.event === "abandoned") discarded = true;
    if (typeof e.details?.bank_name === "string" && e.details.bank_name) bankSeen = e.details.bank_name;
    // The Planner takes the question: one line with the way to its page (no screen move). Its
    // preview names the question and its draft; the bank, an earlier record (new_question, the
    // Concierge's preview), or else the chat's own (the page fills it in, "").
    if (e.event === "question_preview" && e.agent === "planner" && !taken) {
      const d = e.details ?? {};
      if (typeof d.relative_path === "string" && d.relative_path && typeof d.branch_name === "string" && d.branch_name) {
        taken = { bank: typeof d.bank_name === "string" && d.bank_name ? d.bank_name : bankSeen, path: d.relative_path, branch: d.branch_name };
        if (taken.bank) where = taken;
        flushThought();
        rows.push({ kind: "started", key, place: taken, origin });
        continue;
      }
    }
    const who = asWho(e.agent);
    const inBuild = build !== null && build.open;
    if (e.event === "note") {
      const d = e.details ?? {};
      const by = e.agent === "orchestrator" ? "orchestrator" : "person";
      const note: BuildNote = { key, number: Number(d.number ?? 0), to: d.to === "planner" ? "planner" : "author", text: e.text ?? "", read: false, by };
      notes.set(note.number, note);
      if (build) build.notes.push(note);
      else if (by === "orchestrator") rows.push({ kind: "agent", key, who: "orchestrator", text: e.text ?? "" });
      else rows.push({ kind: "you", key, text: e.text ?? "" });
      continue;
    }
    // The orchestrator's words to this Planner (a batch's question, session 5): its own bubble, never the person's.
    if (e.event === "orchestrator_message") {
      flushThought();
      rows.push({ kind: "agent", key, who: "orchestrator", text: e.text ?? "" });
      continue;
    }
    if (e.event === "note_read") {
      const note = notes.get(Number(e.details?.number ?? 0));
      if (note) note.read = true;
      continue;
    }
    const place = placeOf(e);
    if (place) {
      where = place;
      if (plan && !plan.where && e.event === "plan_saved") plan.where = place;
    }
    // Build it on the plan already on the page: locked by code, with no call of the Planner's to draw the card from (2026-12-30).
    if (e.event === "plan_saved" && e.details?.locked === true) {
      if (!lockedByCall && typeof e.details.plan === "string") {
        flushThought();
        plan = { kind: "plan", key, plan: e.details.plan, sections: cardSections(e.details.plan, e.details.sections), where };
        rows.push(plan);
        continue;
      }
      lockedByCall = false;
    }

    if (e.event === "thinking") {
      const thought = { seconds: typeof e.details?.seconds === "number" ? (e.details.seconds as number) : null, text: e.text ?? "" };
      if (inBuild && !talks(e.agent)) {
        const last = build!.steps[build!.steps.length - 1];
        if (last) last.thought = thought;
        continue;
      }
      if (!talks(e.agent)) continue; // the AI author at work for the Guide (agents/guide_work.py): the Guide says what it did
      flushThought();
      pendingThought = { who, thought, key };
      continue;
    }
    // Similar questions found in the banks: the cards are on the question's page; here, one line.
    if (e.event === "similar_shown" && e.agent === "planner") {
      similar = candidatesOf(e);
      if (similar.length) {
        flushThought();
        const n = similar.length;
        rows.push({ kind: "status", key, text: `The Planner found ${n === 1 ? "a similar question" : `${n} similar questions`} in the banks: look at ${n === 1 ? "it" : "them"} on this question's page, then choose.` });
      }
      continue;
    }
    if (e.event === "message") {
      if (e.agent === "user") {
        flushThought();
        // A card's choice reads as a sentence, never as the [[...]] the server reads.
        const choice = similarChoiceIn(e.text ?? "", similar);
        rows.push({ kind: "you", key, text: choice ? similarChoiceSentence(choice) : e.text ?? "" });
        continue;
      }
      if (!talks(e.agent)) {
        // The Author's note on what it changed (its DEVIATIONS): kept with the build.
        if (inBuild && e.text && e.agent === "author") {
          // The note comes with the written draft, so the writing step above it is done:
          // left under way, a finished build still showed it with the running mark (tester D, 2026-12-04).
          const last = build!.steps[build!.steps.length - 1];
          if (last && last.state === "current" && last.writing) last.state = "done";
          build!.steps.push({ key, state: "done", text: "The AI author's note", detail: e.text });
        }
        continue;
      }
      const thought = pendingThought && pendingThought.who === who ? pendingThought.thought : undefined;
      if (thought) pendingThought = null;
      flushThought();
      const words = e.agent === "planner" ? inPlainWords(e.text ?? "") : e.text ?? "";
      const split = e.agent === "planner" ? planInMessage(words) : null;
      rows.push(split ? { kind: "agent", key, who, text: split.before, thought, plan: split.sections, after: split.after }
        : { kind: "agent", key, who, text: words, thought, verdict: e.agent === "planner" && VERDICT.test(e.text ?? "") });
      continue;
    }
    if (e.event === "tool_call") {
      const tool = String(e.details?.tool_name ?? "");
      const input = (e.details?.tool_input ?? {}) as Record<string, unknown>;
      if (tool === "finalize_plan" && typeof input.plan === "string") {
        flushThought();
        plan = { kind: "plan", key, plan: input.plan, sections: cardSections(input.plan, e.details?.plan_sections), where };
        rows.push(plan);
        lockedByCall = true;
      }
      continue;
    }
    if (e.event === "round_start" && typeof e.details?.max_rounds !== "number") {
      flushThought();
      if (build) build.open = false;
      build = { kind: "build", key, round: typeof e.details?.round === "number" ? (e.details.round as number) : 1,
        startedAt: e.timestamp ?? null, endedAt: null, steps: [], open: true, notes: [] };
      attempts.n = 0;
      attempts.of = null;
      rows.push(build);
      continue;
    }
    if (inBuild && e.agent !== "planner" && e.agent !== "user" && e.agent !== "interface"
      && !["review_ready", "question_session_ended"].includes(e.event ?? "")) {
      addStep(build!.steps, e, attempts);
      continue;
    }
    if (e.event === "review_ready") {
      flushThought();
      if (build) { build.open = false; build.endedAt = e.timestamp ?? null; }
      const d = e.details ?? {};
      rows.push({ kind: "review", key, round: Number(d.round ?? 1), translation: !!d.translation, buildPassed: !!d.build_passed,
        observations: (Array.isArray(d.observations) ? d.observations : []) as Observation[] });
      continue;
    }
    if (e.event === "fix_proposed") {
      flushThought();
      const d = e.details ?? {};
      rows.push({ kind: "fix", key, url: String(d.url ?? ""), title: String(d.title ?? "") });
      continue;
    }
    if (e.event === "sheet_ready") {
      flushThought();
      const d = e.details ?? {};
      rows.push({ kind: "sheet", key, text: e.text ?? "", bank: String(d.bank_name ?? ""),
        paths: Array.isArray(d.paths) ? d.paths.map(String) : [], quiz: String(d.quiz ?? ""), branch: String(d.branch ?? ""),
        title: String(d.title ?? ""), language: String(d.language ?? ""), answers: d.answers === true });
      continue;
    }
    if (e.event === "moodle_file") {
      flushThought();
      const d = e.details ?? {};
      rows.push({ kind: "moodle", key, text: e.text ?? "", bank: String(d.bank_name ?? ""),
        paths: Array.isArray(d.paths) ? d.paths.map(String) : null, category: String(d.category ?? ""), branch: String(d.branch ?? "") });
      continue;
    }
    if (e.event === "guide_changed") {
      flushThought();
      rows.push({ kind: "changed", key, text: e.text ?? "", lines: String(e.details?.changed ?? "").split("\n") });
      continue;
    }
    // The practice students on a question already on the screen (agents/guide_work.py's try_afterwards): one line,
    // which what they found takes the place of.
    if (e.event === "students_trying" || e.event === "students_tried") {
      const d = e.details ?? {};
      const path = String(d.relative_path ?? "");
      if (e.event === "students_tried") {
        const at = rows.findIndex((r) => r.kind === "tried" && r.key === `tried-${path}`);
        if (at >= 0) rows.splice(at, 1);
      } else flushThought();
      const findings = Array.isArray(d.findings) ? d.findings as TriedFinding[] : [];
      rows.push({ kind: "tried", key: e.event === "students_tried" ? key : `tried-${path}`, text: e.text ?? "", title: nameFromPath(path), path, findings,
        sent: events.some((o) => o.seq > e.seq && o.agent === "user" && o.event === "message" && (o.text ?? "").startsWith(PUT_RIGHT)) });
      continue;
    }
    if (e.event === "web_permission") {
      flushThought();
      const d = e.details ?? {};
      const later = events.some((o) => o.seq > e.seq && o.agent === "user" && o.event === "message");
      rows.push({ kind: "web", key, wanted: String(d.wanted ?? ""), search: !!d.search, answered: later });
      continue;
    }
    if (e.event === "report_filed" || e.event === "report_drafted") {
      flushThought();
      const d = e.details ?? {};
      rows.push({ kind: "report", key, filed: e.event === "report_filed", repo: String(d.repo ?? ""), title: String(d.title ?? ""),
        body: String(d.body ?? ""), number: Number(d.number ?? 0), url: String(d.url ?? ""), upstream: !!d.upstream, commented: !!d.commented });
      continue;
    }
    if (e.event === "instructions_changed") {
      flushThought();
      const d = e.details ?? {};
      rows.push({ kind: "instructions", key, text: e.text ?? "", target: String(d.target ?? ""), path: String(d.path ?? ""),
        agent: String(d.instructions_of ?? ""), before: String(d.before ?? ""), after: String(d.after ?? "") });
      continue;
    }
    if (e.event === "rule_saved") {
      flushThought();
      const d = e.details ?? {};
      const layer: RuleLayer = d.layer === "bank" || d.layer === "mine_bank" ? d.layer : "mine";
      rows.push({ kind: "rule", key, text: e.text ?? "", layer, bank: String(d.bank_name ?? ""),
        before: String(d.before ?? ""), after: String(d.after ?? ""), url: String(d.url ?? "") });
      continue;
    }
    const line = statusLine(e);
    if (line && line.text) { flushThought(); rows.push({ kind: "status", key, ...line }); }
  }
  flushThought();
  // The newest build card: its last step is under way only while the build runs.
  if (build) {
    if (!buildRunning) {
      const last = build.steps[build.steps.length - 1];
      if (last && last.state === "current" && build.endedAt === null) last.state = "pending";
      build.open = false;
    } else if (build.endedAt === null && !build.steps.some((s) => s.state === "current")) {
      build.steps.push({ key: `${build.key}-next`, state: "current", text: "Getting the next step ready" });
    }
  }
  return oneThoughtATurn(rows);
}

/* A review that says what it would do: its reasons fold away (chat/ChatPanel.tsx). One that asks the person something doesn't. */
const VERDICT = /suggested decision:?[*_`\s]*(approve|reject)\b[*_`.]*\s*$/i;

/* The closing line code reads at a review (agents/planner_verdict.py), as a person would say it. */
function inPlainWords(text: string): string {
  return text.replace(/\n*[*_`]*suggested decision:?[*_`\s]*(approve|reject|yours)\b[*_`.]*\s*$/i, (_all, said: string) => (
    { approve: "\n\n**I'd add it to your bank.**", reject: "\n\n**I'd change it first.**" }[said.toLowerCase()] ?? ""));
}

/* A Planner that looks things up before it answers thinks several times: one fold, not a column of empty ones. */
function oneThoughtATurn(rows: Row[]): Row[] {
  const out: Row[] = [];
  const joined = (a: Thought, b: Thought): Thought => ({
    seconds: a.seconds === null && b.seconds === null ? null : (a.seconds ?? 0) + (b.seconds ?? 0),
    text: [a.text, b.text].filter((t) => t.trim()).join("\n\n") });
  for (const row of rows) {
    const last = out[out.length - 1];
    if (last?.kind === "thinking" && (row.kind === "thinking" || row.kind === "agent") && row.who === last.who) {
      out[out.length - 1] = { ...row, key: last.key, thought: row.thought ? joined(last.thought, row.thought) : last.thought } as Row;
    } else out.push(row);
  }
  return out;
}

/*
 * The rows of a conversation of several sittings (issue #6), one sitting after another:
 * each sitting's own rows, their keys prefixed with its id (rowsOf numbers them by the
 * sitting's own seq, so two sittings would clash), and, where a new sitting begins, only
 * a quiet line with its time. `running`: the sitting whose build is under way, if any.
 */
export function joinedRows(groups: { sitting: string; events: EventItem[] }[], running: string | null,
  replaced: ReadonlySet<string> = new Set()): Row[] {
  const out: Row[] = [];
  for (const g of groups) {
    if (!g.events.length) continue;
    if (out.length) {
      const when = g.events.find((e) => e.timestamp)?.timestamp;
      out.push({ kind: "handoff", key: `${g.sitting}:start`, text: when ? sittingTime(when) : "Later" });
    }
    for (const row of rowsOf(g.events, g.sitting === running)) {
      const keyed = { ...row, key: `${g.sitting}:${row.key}` };
      if (keyed.kind === "started") keyed.sitting = g.sitting;
      // Stopped by the app when a new question started here (webapp/server/conversations.py), not by the person.
      if (keyed.kind === "ended" && keyed.outcome === "stopped" && replaced.has(g.sitting)) keyed.outcome = "replaced";
      out.push(keyed);
    }
  }
  return out;
}

/*
 * How a sitting began, from its first records: the pipeline says new_question (+ New question),
 * change_question (Change with the AI) or draft_question (a draft: an issue's Start working, or
 * Carry on with the AI); none of them is the chat (the Concierge handed the question over). An
 * issue's sitting starts with the issue itself as the person's first message ("Issue #12: ...",
 * webapp/server/requests_routes.py), which names its number.
 */
export function originOf(events: EventItem[]): Origin {
  let how: Origin["how"] = "chat";
  for (const e of events) {
    if (e.event === "new_question") { how = "new"; break; }
    if (e.event === "change_question") { how = "change"; break; }
    if (e.event === "draft_question") { how = "draft"; break; }
  }
  if (how !== "draft") return { how };
  const first = events.find((e) => e.event === "message" && e.agent === "user");
  const issue = /^Issue #(\d+):/.exec(first?.text ?? "")?.[1];
  return issue ? { how, issue: Number(issue) } : { how };
}

/* A question's name from its file, while it has no other: "factorise_monic_quadratic.xml" -> "Factorise monic quadratic". */
export function nameFromPath(path: string): string {
  const stem = (path.split("/").pop() ?? path).replace(/\.xml$/i, "").replace(/[_-]+/g, " ").trim();
  return stem ? stem.charAt(0).toUpperCase() + stem.slice(1) : "";
}

// --- Similar questions found in the banks (Michele, 2026-11-26) -------------------------------

/*
 * One question the Planner found that is close to what was asked (its similar_shown record):
 * `id` the plan library's id (opaque: spaces and slashes allowed), `where` where it comes from
 * as the person is told, `why` and `differs` in a few words ("" when not said), `plan` its plan
 * as text (GOAL:, STRUCTURE:, ...), `xml` its question for the preview ("" when not on this machine).
 */
export interface SimilarCandidate { id: string; title: string; where: string; why: string; differs: string; plan: string; xml: string;
  quality?: number }   // its rough quality, 1 to 5; 0 or absent when not scored yet
export type SimilarChoiceKind = "start_from" | "build_as_is" | "none";
/*
 * The newest set of similar questions and what became of it. `seq`: its record. `choice`: the
 * person's first choice after it (the candidate, when it named one this set has). `saved`: a plan
 * was saved after the person answered in words (the Planner went on without the cards). `settled`: either
 * of those, so the cards fold away.
 */
export interface SimilarSet {
  seq: number; candidates: SimilarCandidate[];
  choice: { kind: SimilarChoiceKind; candidate?: SimilarCandidate } | null;
  saved: boolean; settled: boolean;
}

/* The message a card's button sends: the server reads it exactly (agents/: the Planner's side of the contract). */
export function similarChoiceMessage(kind: SimilarChoiceKind, id = ""): string {
  return kind === "none" ? "[[none_of_these]]" : `[[${kind}:${id}]]`;
}

function candidatesOf(e: EventItem): SimilarCandidate[] {
  const list = e.details?.candidates;
  if (!Array.isArray(list)) return [];
  const text = (v: unknown) => (typeof v === "string" ? v : "");
  return list.filter((c) => c && typeof c === "object" && text((c as Record<string, unknown>).id))
    .map((c) => {
      const r = c as Record<string, unknown>;
      return { id: text(r.id), title: text(r.title) || text(r.id), where: text(r.where), why: text(r.why),
        differs: text(r.differs), plan: text(r.plan), xml: text(r.xml) };
    });
}

/*
 * A person's message that is a card's choice, read against the cards they chose from: which
 * choice, and the candidate. The ids are compared whole (never a pattern: they are opaque); a
 * choice naming an id these cards don't have is still a choice, without its candidate.
 */
function similarChoiceIn(text: string, candidates: SimilarCandidate[]): SimilarSet["choice"] {
  const said = text.trim();
  if (said === similarChoiceMessage("none")) return { kind: "none" };
  for (const kind of ["start_from", "build_as_is"] as const) {
    const candidate = candidates.find((c) => said === similarChoiceMessage(kind, c.id));
    if (candidate) return { kind, candidate };
    if (said.startsWith(`[[${kind}:`) && said.endsWith("]]")) return { kind };
  }
  return null;
}

/* The choice in plain words, for the chat: never the [[...]] the server reads. */
function similarChoiceSentence(choice: NonNullable<SimilarSet["choice"]>): string {
  const title = choice.candidate?.title;
  if (choice.kind === "none") return "You chose none of the similar questions.";
  if (choice.kind === "start_from") return title ? `You chose to start from “${title}”.` : "You chose to start from a similar question.";
  return title ? `You chose to build “${title}” as it is.` : "You chose to build a similar question as it is.";
}

/* The newest set of similar questions in the sitting, and whether the person chose (null: none shown). */
export function similarOf(events: EventItem[]): SimilarSet | null {
  let set: SimilarSet | null = null;
  let answered = false; // the person wrote something else after the cards
  for (const e of events) {
    if (e.event === "similar_shown" && e.agent === "planner") {
      const candidates = candidatesOf(e);
      set = candidates.length ? { seq: e.seq, candidates, choice: null, saved: false, settled: false } : null;
      answered = false;
      continue;
    }
    if (!set) continue;
    if (!set.choice && e.event === "message" && e.agent === "user") {
      set.choice = similarChoiceIn(e.text ?? "", set.candidates);
      if (!set.choice) answered = true;
    }
    // A plan saved in the Planner's own turn that showed the cards (its draft) leaves them waiting;
    // one saved after the person answered in words means the Planner went on without them.
    if (e.event === "plan_saved" && answered) set.saved = true;
    set.settled = !!set.choice || set.saved;
  }
  return set;
}

/* "Today, 14:32", "12 Oct, 09:05": when a sitting began, as the line between two sittings says it. */
function sittingTime(iso: string): string {
  const t = new Date(iso);
  if (Number.isNaN(t.getTime())) return "Later";
  const time = t.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  if (t.toDateString() === new Date().toDateString()) return `Today, ${time}`;
  return `${t.toLocaleDateString(undefined, { day: "numeric", month: "short" })}, ${time}`;
}

/* "52 s", "1 min 12 s": a duration in plain words. */
export function duration(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60);
  return `${m} min${s % 60 ? ` ${s % 60} s` : ""}`;
}

/* "1:32": elapsed time on a running card (elapsed only, never a promise of how long). */
export function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

// --- The plan, in plain words --------------------------------------------------------------

/* Where a record says the question's draft is, when it names all three (a plan_saved record, a preview of the draft). */
function placeOf(e: EventItem): PlanPlace | undefined {
  const d = e.details ?? {};
  const bank = d.bank_name, path = d.relative_path, branch = d.branch_name;
  return typeof bank === "string" && bank && typeof path === "string" && path && typeof branch === "string" && branch
    ? { bank, path, branch } : undefined;
}

/*
 * The plan card's rows, [plain words, text], from the sections the server sends with the
 * plan (agents/question_plan.py's plan_sections: the labels live there). A transcript
 * saved before the server sent them is split here by the same rule, under its headings.
 * Sections saying only "(none)" are left out.
 */
function cardSections(plan: string, sent: unknown): [string, string][] {
  const rows: [string, string][] = Array.isArray(sent)
    ? (sent as { label?: string; body?: string }[]).map((x) => [x.label ?? "", (x.body ?? "").trim()])
    : planSections(plan);
  return rows.filter(([, text]) => text && text.toLowerCase() !== "(none)");
}

/*
 * The Planner's plan headings in plain words: a copy of agents/question_plan.py's PLAN_LABELS
 * (tests/test_webapp_conversations.py keeps the two the same). A heading not here reads in
 * sentence case, as there.
 */
export const PLAN_LABELS: Record<string, string> = {
  "GOAL": "What it's for",
  "DESCRIPTION": "What students see",
  "STRUCTURE": "How it's built",
  "RANDOMIZATION": "What changes",
  "RANDOMISATION": "What changes",
  "ANSWER TESTS": "How it's marked",
  "FEEDBACK": "What they're told",
  "PRT/QTEST SUGGESTIONS": "Answers we'll test",
  "QTEST SUGGESTIONS": "Answers we'll test",
  "ADDITIONAL LANGUAGES": "Other languages",
  "REFERENCE POINTERS": "Reference sheets",
  "IMPLEMENTATION NOTES": "Notes",
  "KEYWORDS": "Search words",
  "QUALITY": "Rough quality",
};
const planLabel = (heading: string) => PLAN_LABELS[heading] ?? heading.charAt(0) + heading.slice(1).toLowerCase();
/* A heading line: "GOAL:", or a heading with a note after it, "REFERENCE POINTERS (optional):" (the server's rule). */
const HEADING = /^\s*([A-Z][A-Z /&-]{2,40}?)\s*(?:\([^)]*\))?:\s*(.*)$/;

/*
 * A plan written inside a Planner's message ("Here is the plan:" then GOAL:, STRUCTURE:, ...):
 * the words before it, its sections in plain words (none saying only "(none)"), and the words
 * after it (the first paragraph after a blank line that isn't one of its headings). null when
 * the message holds no plan (fewer than three headings: a lone "NOTE:" isn't one).
 */
export function planInMessage(text: string): { before: string; sections: [string, string][]; after: string } | null {
  const lines = text.replace(/\r/g, "").split("\n");
  const start = lines.findIndex((l) => HEADING.test(l));
  if (start < 0) return null;
  let end = lines.length;
  for (let i = start + 1; i < lines.length; i++) {
    if (lines[i].trim() !== "" || lines[i - 1].trim() === "") continue;
    const next = lines.slice(i + 1).find((l) => l.trim() !== "");
    if (next !== undefined && !HEADING.test(next)) { end = i; break; }
  }
  if (lines.slice(start, end).filter((l) => HEADING.test(l)).length < 3) return null;
  return {
    before: lines.slice(0, start).join("\n").trim(),
    sections: planSections(lines.slice(start, end).join("\n")).filter(([, body]) => body && body.toLowerCase() !== "(none)"),
    after: lines.slice(end).join("\n").trim(),
  };
}

/* The plan's sections as [plain words, text], in its own order: the fallback of cardSections. */
export function planSections(plan: string): [string, string][] {
  const out: [string, string][] = [];
  let current: [string, string[]] | null = null;
  for (const line of plan.split("\n")) {
    const m = HEADING.exec(line);
    if (m) {
      if (current) out.push([current[0], current[1].join("\n").trim()]);
      current = [planLabel(m[1].trim()), m[2] ? [m[2]] : []];
    } else if (current) {
      current[1].push(line);
    } else if (line.trim()) {
      current = ["The plan", [line]];
    }
  }
  if (current) out.push([current[0], current[1].join("\n").trim()]);
  return out;
}
