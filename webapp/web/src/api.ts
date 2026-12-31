/*
 * The web app's one way to talk to its server (webapp/server/app.py lists the routes).
 * Every call is same-origin: in development Vite forwards /api to the server
 * (vite.config.ts). A failed call throws an ApiError carrying the HTTP status and
 * the server's plain-words "detail", which the pages show as they are.
 */

import type { ModelChoice } from "./components/ModelOptions";

export class ApiError extends Error {
  status: number;
  detail: string;
  /* The server's "detail" when it is more than words: a save's choice to make (409) carries its options. */
  data: unknown;
  constructor(status: number, detail: string, data?: unknown) {
    super(detail);
    this.status = status;
    this.detail = detail;
    this.data = data;
  }
}

/*
 * How many requests the pages are waiting on now. The background queue that gets questions
 * ready before they are opened (preview/readyQueue.ts, 2026-11-11) sends its next few only
 * when this is 0, so it never takes one of the six connections the browser opens to the
 * server while a click waits for one; its own requests (`background`) aren't counted.
 */
let waitingOn = 0;
export function pagesAreWaiting(): boolean { return waitingOn > 0; }

export async function call<T>(method: string, path: string, body?: unknown, options?: { background?: boolean }): Promise<T> {
  const counted = !options?.background;
  if (counted) waitingOn += 1;
  try {
    let response: Response;
    try {
      response = await fetch(path, {
        method,
        headers: body === undefined ? {} : { "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch {
      // The server itself isn't answering (stopped, or not started yet).
      throw new ApiError(0, "The app's server isn't answering. Is it running?");
    }
    if (!response.ok) throw await failure(response);
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  } finally {
    if (counted) waitingOn -= 1;
  }
}

/* What a failed call says: the server's own words, and its structured detail when it has one. */
async function failure(response: Response): Promise<ApiError> {
  let detail = response.statusText;
  let data: unknown;
  try {
    const body = await response.json();
    // A plan save's 409 carries the plan as it is now beside its words ({"detail", "current"}): keep it all.
    data = typeof body.detail === "string" && Object.keys(body).length > 1 ? body : body.detail;
    if (typeof body.detail === "string") detail = body.detail;
    else if (body.detail && typeof body.detail.message === "string") detail = body.detail.message;
  } catch {
    // No JSON body: the answer isn't the app's server's. A gateway's (the development proxy, with the
    // server stopped behind it) said only "Bad Gateway" (the walk round of 2026-10-30): said in words,
    // as the server not answering at all is.
    if (response.status === 502 || response.status === 503 || response.status === 504) {
      return new ApiError(0, "The app's server isn't answering. Nothing was changed.");
    }
  }
  return new ApiError(response.status, detail, data);
}

/* A file the server hands over as a download (Download for Moodle), saved by the browser under its name. No body: a GET. */
async function download(path: string, body?: unknown): Promise<string> {
  let response: Response;
  let blob: Blob;
  waitingOn += 1;   // counted as call() counts (pagesAreWaiting)
  try {
    try {
      response = await fetch(path, body === undefined ? { method: "GET" }
        : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    } catch {
      throw new ApiError(0, "The app's server isn't answering. Is it running?");
    }
    if (!response.ok) throw await failure(response);
    blob = await response.blob();
  } finally {
    waitingOn -= 1;
  }
  const name = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") ?? "")?.[1] ?? "question.xml";
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
  return name;
}

// --- Shapes the server answers with -----------------------------------------------

export interface Bank {
  name: string;
  /* "native" or "gitsync" (a bank Moodle's gitsync plugin manages: its road ends In Moodle). */
  layout?: string;
  /* Where the bank's questions go, naming the top bar's third place (shell/pages.json "destinations"):
     absent or "moodle" for every bank today; "book" for a PreTeXt book's bank, later. */
  destination?: string;
}

/* A bank's Overview (GET /api/banks/{bank}/overview; agents/bank_overview.py). */
export interface BankActivity {
  since: string;                          // the first day `days` covers, "YYYY-MM-DD"
  days: Record<string, number>;           // a day with changes -> how many (a day not listed had none)
  people: { name: string; changes: number }[];
  recent: { date: string; author: string; subject: string }[];
  started: string | null;                 // the bank's first commit
}
export interface BankOverview { description: string; web_address: string | null; activity: BankActivity }

/* A bank's settings (GET/PUT /api/banks/{bank}/settings; agents/bank_settings.py): its bank_settings.json on main. */
export type FeedbackPlacement = "inline" | "end";
/* What Add to bank does about the open bank (agents/question_sharing.py): ask each time, or always one choice. */
export type SharingDefault = "ask" | Sharing;
export interface BankSettings {
  stack_version: string;                  // STACK's 10-digit version number of the bank's Moodle, "" when not set
  feedback_placement: FeedbackPlacement;  // each part's feedback next to its answer box, or all after the question
  sharing?: SharingDefault;               // "ask" when the bank has none
}

/*
 * Community or private (GET/PUT /api/banks/{bank}/sharing; agents/question_sharing.py): a Community question
 * goes to the open bank, its question and its description; a Private one stays in the bank. No mark: private.
 */
export type Sharing = "private" | "community";
export interface Contribution {
  /* prepared on this computer; being sent; sent as a pull request on the open bank; the try failed (words say why) */
  state: "waiting" | "sending" | "sent" | "not_sent";
  words: string;                          // the state in the server's words
  pull_request: string;                   // the pull request's address, once sent
  sent: string;                           // when it was sent (ISO), once sent
  queued: string;                         // when it was prepared (ISO)
  target: string;                         // its folder in the open bank
  has_description: boolean;
}
export interface SharingView { sharing: Sharing; default: SharingDefault; contribution: Contribution | null }
export interface StackRelease { release: string; stack_version: string }
export interface BankSettingsView {
  settings: BankSettings;
  releases: StackRelease[];               // newest first
  /* The newest STACK version found in the bank's own questions (exported from the person's Moodle), or null. */
  suggested: { stack_version: string; release: string; questions: number } | null;
}

export interface QuestionItem {
  path: string;
  title: string;
  category: string;
  idnumber: string;
  tags: string[];
  /* Branches with an unfinished session on this question: a draft is open. */
  open_branches: string[];
  version_count?: number;
  changed?: string;
  /* Deployed variants; 0 when it draws values and has none; null when it is the same for everybody. */
  variants?: number | null;
  /* Whether the bank's current version was reviewed (issue #28; agents/question_review.py). */
  review?: QuestionReview;
}

/* What STACK made of the question as it stands in the bank (agents/checked_marks.py); `at` in seconds. */
export interface CheckedMark { state: "some" | "all" | "found"; tried: number; variants: number; at: number; wrong: string[] }

/* "reviewed": the version in the bank is the one approved; "changed": approved once, changed since. */
export interface QuestionReview { state: "reviewed" | "changed" | "never"; by: ("planner" | "person")[]; when: string | null }

export interface Version {
  index: number; // its place in the list, newest first (what /preview takes)
  number: number; // as Moodle numbers them: v1 is the oldest; a draft is numbered on from the bank's
  latest: boolean; // the bank's current version (never a draft)
  draft: boolean; // saved as a draft, not in the bank yet
  label: string;
  date: string;
  ref_label: string;
  subject: string;
  commit: string;
}

/* What is different between a version and the one before it (agents/version_changes.py). `others`: what the parts don't show, by name. */
export interface VersionChanges {
  number: number; against: number; others: string[];
  parts: { name: string; how: "changed" | "added" | "removed"; lines: ["=" | "-" | "+" | "…", string][] }[];
}

export interface Prepared {
  preview_id: string;
  seeds: number[];
  languages: string[];
  title: string;
}

/* One response tree as agents/marking_table.py reads it: `marks` is "" when that way changes none; `next` null: it stops. */
export interface MarkingTree {
  name: string; value: string; variables: string;
  nodes: { number: string; description: string; test: string; options: string; student: string; right: string;
    yes: MarkingSide; no: MarkingSide }[];
}
interface MarkingSide { marks: string; next: string | null; feedback: string }

/* The STACK-API's reply to a render, passed through by our server (plots already rewritten). */
export type StackReply = Record<string, unknown>;

/* The first render, sent with a question opened for the preview (openVersion): its variant and language, and
   STACK's reply, or the error a /render would have answered (`status`, `detail`). */
export type FirstRender = { seed: number; language: string | null } &
  ({ reply: StackReply } | { status: number; detail: string });

/* A question got ready before it is opened (api.ready): its versions as /versions lists them, the commit a
   page opens first (the bank's newest), and what opening that version answers. */
export interface ReadyQuestion { versions: Version[]; commit: string; prepared: Prepared; render: FirstRender }

/* One section of the hand editor: "QUESTIONTEXT", "INPUT ans1", "PRT prt1", "QTEST 2"... and its text. */
export interface Section {
  label: string;
  body: string;
}

export interface ReadOnlyItem { key: string; label: string; value: string | null }
export interface OptionItem extends ReadOnlyItem { default: string; choices: [string, string][] }

/* The question's own settings as the file has them (webapp/server/editor.py, question_settings). The options,
   the standard feedback, the name and the default mark are changed through the SETTINGS section. */
export interface QuestionSettings {
  name: string;
  idnumber: string;
  defaultmark: string | null;
  penalty: string;
  penalty_declared: boolean;
  specificfeedback: string | null;
  questiondescription: string | null;
  tags: string[];
  options: OptionItem[];
  standard_feedback: ReadOnlyItem[];
  hints: string[];
  deployed_seeds: string[];
}

export interface Fields {
  relative_path: string;
  bank_name: string | null;
  event: string | null; // "question_preview", "human_edit" (a saved draft), "added_to_bank"
  branch_name: string | null;
  version_number: number | null;
  version_count: number | null;
  /* A question not in the bank yet (the blank form): its first save makes its draft. */
  new_question?: boolean;
  sections: Section[];
  settings: QuestionSettings;
}

/* The short form of "Write it myself" (agents/short_form.py), as the person writes it, and what it makes. */
export type ShortBox = {
  kind: "expression" | "choice"; answer: string; check: string; otherwise: string; nearly: string;
  mistakes: { answer: string; says: string }[]; options: { text: string; right: boolean; says: string }[];
};
export type ShortFormData = { text: string; values: Record<string, string>; only_if: string; boxes: ShortBox[]; solution: string };
export type ShortProblem = { where: "text" | "numbers" | "only_if" | "answer" | "check" | "mistake" | "option" | "solution" | "stack" | "form"; box: number; number: number; says: string };
export type ShortFormMade = { names: string[]; sections?: Section[]; seeds?: string[]; variants?: number; notes?: string[]; problems?: ShortProblem[] };

/* "Check with STACK": the question builds, its question tests run. */
export interface CheckResult {
  passed: boolean;
  unreachable: boolean;
  messages: string[];
  observations: string[];
  /* The variants it deploys, as the question note tells them apart, and the ones that come out the same (agents/seed_choice.py). */
  variants: { seed: number; note: string }[];
  alike: number[][];
  /* Every question test on every variant the check ran (agents/tests_tried.py). */
  tried: TestsTried;
}
export interface TriedOn {
  seed: number; as_expected: boolean; typed: [string, string][]; refused: string[];
  marks: { tree: string; mark: string; expected: string; as_expected: boolean; route: string[]; feedback: string }[];
}
export interface TestsTried { variants: number[]; tests: { number: string; what: string; on: TriedOn[] }[] }

/* A save that needs the person's choice first (409): where it can go. */
export interface SaveOption { branch_name: string | null; different_version: boolean }
export interface SaveChoice { branch_name: string | null; replace: boolean }

/* The PRT form, from the server's parser (agents/prt_form.py's prt_form). */
export interface Branch {
  scoremode: string;
  score: string;
  default_score: string;
  penalty: string;
  next: number | null; // a node NAME (Moodle's number minus one), or null: it stops
  answernote: string;
  automatic_note: string;
  feedback: string;
}
export interface PrtNode {
  number: number;
  test: string;
  sans: string;
  tans: string;
  testoptions: string;
  testoptions_needed: string;
  quiet: boolean;
  description: string;
  true: Branch;
  false: Branch;
}
export interface TreeNode {
  number: number;
  caption: string;
  described: boolean;
  unreachable: boolean;
  branches: Record<"T" | "F", { next: number | null; change: string }>; // next: a POSITION in the list
}
export interface PrtForm {
  body: string;
  settings: { value: string; autosimplify: string; feedbackstyle: string; feedbackvariables: string };
  nodes: PrtNode[];
  names: number[];
  tree: { nodes: TreeNode[] };
  unreachable: number[];
  undescribed: number[];
  answer_tests: [string, string][];
  score_modes: string[];
  feedback_styles: [string, string][];
}
export type PrtChange =
  | { kind: "node"; index: number; attr: string; value: string | number | boolean | null }
  | { kind: "setting"; attr: string; value: string }
  | { kind: "add_node"; after?: number; attr?: string }
  | { kind: "delete_node"; index: number };

/* The INPUT and QTEST forms (agents/keyed_form.py's keyed_form). */
export interface KeyedRow {
  key: string;
  label: string;
  value: string;
  position: number;
  choices: [string, string][];
  default: string | null;
  required: boolean;
  hidden: boolean;
}
export interface KeyedForm {
  body: string;
  rows: KeyedRow[];
  addable: { key: string; label: string; choices: [string, string][]; default: string | null }[];
}
export type KeyedChange = { kind: "set"; position: number; value: string } | { kind: "add"; key: string; value: string };

// --- The agents: a sitting, its events, its conversation -----------------------------

/* A mark to confirm (a question test expecting less than full marks whose mark differed), in the engine's numbers. */
export interface Observation {
  testcase: string;
  prt_name: string;
  entered: string;
  expected_score: string | null;
  observed_score: string | null;
  expected_note: string;
  observed_note: string;
  invalid: boolean;
  /* The test's own description in the question, in the author's words ("The expanded form (right
     value, not factorised)"): what the card asks about first. "" when the test has none. */
  description?: string;
  /* What the person answered: "intended" (keep STACK's mark), "bug" (fix it), "" (not yet). */
  verdict: "intended" | "bug" | "";
}

export interface Review {
  /* Which review this is: marks and decisions name it, so they can't land on another. */
  id: number;
  round: number;
  /* The translations' review, after the question itself was approved. */
  translation: boolean;
  build_passed: boolean;
  /* What its Planner says of adding it, read from its closing words (agents/planner_verdict.py); "" before it spoke. */
  planner_says?: "" | "fine" | "objects" | "unsure";
  observations: Observation[];
  /* What the students found (agents/students.py), with the Planner's verdict and the person's. */
  findings: Finding[];
}

export type FindingVerdict = "defect" | "not_a_defect" | "";
export interface Finding {
  number: string;
  student: string;
  /* The student's name, from its agent.json (agents/agent_registry.py). */
  student_title: string;
  variant: number;
  answers: Record<string, string>;
  what_happened: string;
  why_wrong: string;
  /* The answers re-submitted by the app: STACK's own reply. */
  engine: string;
  planner_verdict: FindingVerdict;
  planner_reason: string;
  person_verdict: FindingVerdict;
  /* The one that stands: the person's, else the Planner's. */
  verdict: FindingVerdict;
}

/* Where a question's conversation is (webapp/server/run_host.py, conversation_state). */
export interface Conversation {
  phase: "" | "planning" | "building" | "review" | "finishing" | "ended";
  round: number;
  /* `change`: the sitting changes a question already in the bank (Change with the AI, POST /api/new-question's change_path). */
  question: { bank_name?: string | null; relative_path?: string | null; branch_name?: string | null; change?: boolean };
  review: Review | null;
  outcome: string | null; // the question session's stopped_reason once it ended ("approved", "paused", ...)
  added: boolean;
  /* A version of it passed STACK's checks: usable while a better one is written. */
  works?: boolean;
  /* While planning: the Planner saved its newest plan as agreed and ready to build (the Build it button shows it). */
  ready_to_build?: boolean;
  /* What the Planner calls a new question ("" before it has a name). */
  name?: string;
  /* The person asked for the finished question: nothing waits for them before the review. */
  goes_on?: boolean;
  /* While it plans: it waits for the app's own next step, not for the person (chat/conversation.tsx reads it as working). */
  on_its_own?: boolean;
  /* While planning: the plan is still a found question's, unchanged; Build it uses that question as it is (its title). */
  as_is_from?: string;
  /* The batch the orchestrator last talked about in this conversation: where the run pill goes. */
  batch?: { bank_name: string; number: number } | null;
}

export type SittingStateName = "created" | "working" | "waiting_for_user" | "stopping" | "finished" | "stopped" | "crashed";

export interface SittingState {
  id: string;
  state: SittingStateName;
  prompt_kind: "chat" | "build_pause" | "yes_no" | null;
  created_at: string;
  talking_to: string;
  build_running: boolean;
  activity: string;
  working_since: string | null; // while working: since when (the newest record's time, the server's clock)
  crash: string;
  last_seq: number;
  conversation: Conversation;
  first_reply_pending: boolean;
  server_time: string;
}

/* One event of a sitting, as the server's display projection sends it (agents/display_projection.py). */
export interface EventItem {
  seq: number;
  kind: string; // "message", "thinking", "tool_call", "waiting", "error", "finished", ...
  agent?: string;
  event?: string;
  show?: "bubble" | "thinking" | "pause" | "status";
  text?: string;
  timestamp?: string;
  has_xml?: boolean;
  details?: Record<string, unknown>;
  // WAITING / ERROR / FINISHED
  waiting?: boolean;
  prompt_kind?: string | null;
  message?: string;
  outcome?: string;
}

export interface LiveThinking { agent: string; text: string }
/* One part of the question being written (agents/draft_parts.py): its label in the fields, and whether it is finished. */
export interface DraftPart { label: string; text: string; done: boolean }

/* An attached image as a message carries it: its name and its text (plan decision 41: agents read text only). */
export type ImageText = { name: string; text: string };

/* One of the person's materials (agents/materials.py): shared with the bank, or private on this computer. */
export type MaterialItem = {
  name: string;                   // what the assistants call it: "shared/cap3.pdf", "private/notes.md"
  scope: "shared" | "private";
  filename: string;
  size: number;
  pages: number;
  state: "ready" | "no_text" | "unreadable";
};
/* The layers of rules on top of the assistants' own instructions (agents/rules.py, issue #13). */
export type RuleLayer = "bank" | "mine" | "mine_bank";
export type RulesLayers = {
  mine: string;                            // My rules, in every bank
  mine_by_bank: Record<string, string>;    // My rules for one bank, per bank name
  bank: string;                            // this bank's, as on main: what the assistants read
  proposal: { number: number; url: string; text: string } | null;  // the person's open pull request for them
  proposal_problem: string;                // why GitHub couldn't be asked about it ("" when it could)
  order: RuleLayer[];                      // first to last: the last wins where two disagree
};
/* One part of an assistant's instructions (agents/definitions.py): `text` is what the assistant
   reads, the person's own copy when `changed`, else the app's `default`. */
export type AgentPart = { name: string; path: string; text: string; default: string; changed: boolean;
  whose?: "app" | "yours" | "pipeline" };   // whose text it is (agents/definitions.py)
/* The agents' reference material (agents/reference_files.py): a folder's pages, and one page in full. */
/* `title`: the page's own title (a cheat-sheet's, its first heading, an example's name), "" if none; to find it by. */
export type ReferencePageItem = { path: string; title?: string; changed: boolean; added: boolean; off: boolean };
export type ReferenceFolder = { folder: string; name: string; pages: ReferencePageItem[] };
export type ReferencePage = ReferencePageItem & { text: string; default: string };
export type AgentInstructions = {
  agent: string;
  name: string;
  role: string;
  can_switch_off: boolean;
  off_means: string;                     // for a switchable one, what happens when it is off
  hands_to: { to: string; what: string }[];  // the Pipeline page's arrows (agent.json)
  placeholders: Record<string, string>;  // {bank_list} -> "the list of your banks": kept in any edit
  parts: AgentPart[];
};
/* How a pipeline plans or builds (agents/pipelines.py's block_view, 2026-11-09): its steps in words, settings filled in. */
export type PipelineBlock = { block: string; title: string; steps: string[]; settings: { name: string; value: string }[] };
/* One pipeline as the Pipeline page draws it (agents/pipelines.py's view, 2026-11-09): ours by default. */
export type PipelineView = {
  name: string;
  kind?: "build" | "analysis";           // an analysis pipeline also analyses a set of questions (agents/pipelines.py, 2026-12-01)
  organize?: PipelineBlock;              // its bank organizer, before the planning
  analyze?: PipelineBlock;               // its analysis
  title: string;
  description: string;
  ours: boolean;
  in_use: boolean;                       // new conversations use it
  agents: string[];
  arrows: { from: string; to: string; what: string }[];
  plan: PipelineBlock;
  build: PipelineBlock;
  tools: { name: string; title: string; what: string }[];   // the code between the assistants it turns on
  steps?: PipelineSteps;                  // the code on each box and arrow, and the person's moments (issue #66)
  /* Its own choice for some assistants, over the person's settings (agents/pipelines.py, 2026-12-29). */
  assistants: Record<string, PipelineAssistant>;
  readers?: OwnReader[];                  // readers of the person's own: each reads every draft that passes
  /* What can be changed, in one of the person's own (agents/my_pipelines.py), and the folder it is kept in. */
  edit?: { plan: PipelineSetting[]; build: PipelineSetting[]; analyze: PipelineSetting[]; tools: PipelineOption[]; rules: PipelineOption[] };
  folder?: string;
};
/* A reader of the person's own (agents/pipelines.py's readers): its name, and what it looks for, in their words. */
export type OwnReader = { name: string; looks_for: string };
export type PipelineAssistant = { model?: string; effort?: string; on?: boolean };
export type PipelineSetting = {
  name: string; label: string; kind: "int" | "count" | "flag" | "types" | "models" | "block"; value: unknown;
  choices: string[] | { name: string; title: string }[];
};
export type PipelineOption = { name: string; title: string; what: string; on: boolean };
/* What a change sends: only what changed; a null puts an assistant's choice back to the person's usual one. */
export type PipelineChange = {
  title?: string; description?: string; plan?: Record<string, unknown>; build?: Record<string, unknown>; analyze?: Record<string, unknown>;
  tools?: string[]; steps_off?: string[]; readers?: OwnReader[];
  assistants?: Record<string, { model?: string | null; effort?: string | null; on?: boolean | null }>;
};
/* A model a pipeline can give an assistant; `ready`: its key is here. */
export type AssistantModel = ModelChoice & { ready: boolean };
/* The steps on the pipeline's arrows (agents/pipeline_steps.py, issue #66). */
export type PipelineStep = {
  name: string; title: string; what: string;
  kind: string; kind_words: string;       // mends, sends_back, warns, calls_stack, records, writes
  module: string; function: string;       // where its code is
  tool: string; on: boolean; when: string; // the code tool that turns it on ("" when always on)
  switched_off: boolean;                  // a house rule this pipeline's file switches off ("steps_off")
  can_switch_off: boolean;                // a house rule a pipeline may switch off
  every_build: boolean;                   // one of the checks every pipeline's builds run (EVERY_BUILD, 2026-11-29)
  lists: CheckList[];                     // the lists it checks against (agents/check_lists.py, issue #66 part 3)
  code: boolean;                          // its code is one a person may change (agents/my_code.py, part 4)
};
/* A check's code (agents/my_code.py): ours, the person's copy in use, an assistant's proposal. */
export type StepCode = {
  step: string; available: boolean;       // false: not on this computer (a server): there, a change is a pull request
  module: string; function: string;
  mine: boolean; proposed: string | null;
  ours: string; source: string;           // ours as shipped; what runs now (theirs, or ours)
  differences?: string[];                 // after a save or an accept: the sample drafts where theirs says otherwise
};
/* A list a check knows: ours as shipped, and the person's own copy, used instead on their computer. */
export type CheckList = {
  name: string; title: string; about: string; step: string;
  ours: unknown; mine: unknown | null;    // the value, in the list's own shape
  problem: string;                        // why the person's copy isn't used ("" when there is none, or it is)
};
export type PipelineMoment = {
  name: string; title: string; what: string;
  state: "waits" | "step_in"; state_words: string;
  buttons: string[];                      // verbs of next/actions.json
};
export type PipelinePlace = {
  at: string;                             // a box ("author") or an arrow ("author>planner")
  groups: { group: string; title: string; steps: PipelineStep[] }[];
  steps: number;
  moments: PipelineMoment[];
};
export type PipelineSteps = { listed: boolean; places: PipelinePlace[] };
/* The pipeline in use (2026-11-02): its assistants and arrows are the Pipeline page's unless another is shown. */
export type PipelineInUse = PipelineView & {
  problem: string;                       // why the one chosen couldn't be used (then this is ours)
};
/* A quiz in a bank (agents/quiz.py): on its main, in an open draft (a pull request), or both. */
export interface QuizDraft { number: number | null; url: string; branch: string }
export interface QuizListing { stem: string; name: string; on_main: boolean; draft: QuizDraft | null }
export type QuizSlot =
  | { kind: "question"; slot: number; page: number; maxmark: number; question: string; title: string;
      in_quiz_folder: boolean; requireprevious: boolean }
  | { kind: "random"; slot: number; page: number; maxmark: number; category: string; randomcount: number;
      includesubcategories: boolean };
export interface QuizView {
  stem: string; name: string; intro: string; draft: QuizDraft | null; layout: string; files: string[];
  /* The bank has it too, so its draft (if any) holds changes to it. Optional: an older server doesn't say. */
  on_main?: boolean;
  slots: QuizSlot[];
  sections: { firstslot: number; heading: string; shufflequestions: boolean }[];
  feedback: { feedbacktext: string; mingrade: number; maxgrade: number }[];
  settings: { label: string; value: string }[];
  problems: string[];                           // what keeps it from being built; empty when nothing
  edit: QuizEdit;                               // the same quiz in the shape a save takes, every setting filled in
}
/* A quiz as the editor holds and saves it: agents/quiz.py's quiz_from_request shape (the Concierge's save_quiz too). */
export type QuizEditSlot =
  | { question: string; title?: string; page?: number; maxmark: number; requireprevious?: boolean; in_quiz_folder?: boolean }
  | { category: string; randomcount: number; includesubcategories?: boolean; page?: number; maxmark: number };
export type QuizReview = Record<string, boolean>;   // review time ("during", ...) -> ticked
export interface QuizEdit {
  name: string; intro: string; grade: number; navmethod: string; questionsperpage: number;
  slots: QuizEditSlot[];
  sections: { firstslot: number; heading: string; shufflequestions: boolean }[];
  feedback: { feedbacktext: string; mingrade: number; maxgrade: number }[];
  settings: Record<string, number | string | boolean | QuizReview>;
}
export interface QuizForm {
  behaviours: Record<string, string>; grade_methods: Record<string, string>; overdue_handling: Record<string, string>;
  review_fields: Record<string, string>; review_times: Record<string, string>;
  defaults: QuizEdit["settings"];
}
export interface QuizSaved { stem: string; number: number | null; url: string; branch: string; changed: boolean }

export type MaterialHit = { name: string; page: number; excerpt: string; words_found: number; words_asked: number };

export type Command =
  | { type: "reply"; text: string; images?: ImageText[]; materials?: string[] }
  | { type: "continue" }
  | { type: "stop" }
  | { type: "build" }
  | { type: "mark"; review: number; testcase: string; prt: string; verdict: "intended" | "bug" | "" }
  | { type: "mark"; review: number; finding: string; verdict: FindingVerdict }
  /* `anyway`: Add anyway, after the server listed the question's own tests that fail (agents/own_tests.py). */
  | { type: "decide"; review: number; decision: "add" | "keep" | "discard"; anyway?: boolean }
  /* A note while a build runs, to the AI author or the Planner (agents/agent_notes.py). */
  | { type: "note"; text: string; agent: "author" | "planner" };

let commandCount = 0;
/* A client_id unique per command: a POST the browser retries is applied once. */
const clientId = () => `${Date.now().toString(36)}-${(commandCount++).toString(36)}-${Math.random().toString(36).slice(2, 8)}`;

// --- The calls -----------------------------------------------------------------------

export const api = {
  banks: () => call<{ banks: Bank[] }>("GET", "/api/banks"),
  overview: (bank: string) => call<BankOverview>("GET", `/api/banks/${encodeURIComponent(bank)}/overview`),
  saveDescription: (bank: string, text: string, openedAs: string) =>
    call<BankOverview>("PUT", `/api/banks/${encodeURIComponent(bank)}/description`, { text, opened_as: openedAs }),
  bankSettings: (bank: string) => call<BankSettingsView>("GET", `/api/banks/${encodeURIComponent(bank)}/settings`),
  saveBankSettings: (bank: string, settings: BankSettings, openedAs: BankSettings) =>
    call<{ settings: BankSettings }>("PUT", `/api/banks/${encodeURIComponent(bank)}/settings`, { settings, opened_as: openedAs }),
  checkedMarks: (bank: string) => call<{ checked: Record<string, CheckedMark> }>("GET", `/api/banks/${encodeURIComponent(bank)}/checked`),
  questions: (bank: string) => call<{ questions: QuestionItem[] }>("GET", `/api/banks/${encodeURIComponent(bank)}/questions`),
  versionChanges: (bank: string, path: string, commit: string) =>
    call<VersionChanges>("GET", `/api/banks/${encodeURIComponent(bank)}/versions/changes?path=${encodeURIComponent(path)}&commit=${encodeURIComponent(commit)}`),
  versions: (bank: string, path: string) =>
    call<{ versions: Version[] }>("GET", `/api/banks/${encodeURIComponent(bank)}/versions?path=${encodeURIComponent(path)}`),
  refresh: (bank: string) => call<{ refreshed: boolean }>("POST", `/api/banks/${encodeURIComponent(bank)}/refresh`),
  /* Community or private (agents/question_sharing.py): no path, the bank's default alone. */
  sharing: (bank: string, path: string) =>
    call<SharingView>("GET", `/api/banks/${encodeURIComponent(bank)}/sharing?path=${encodeURIComponent(path)}`),
  setSharing: (bank: string, path: string, sharing: Sharing) =>
    call<SharingView>("PUT", `/api/banks/${encodeURIComponent(bank)}/sharing`, { path, sharing }),
  /* Send again: a community question's current version sent to the open bank once more (in the background). */
  sendAgain: (bank: string, path: string) =>
    call<SharingView>("POST", `/api/banks/${encodeURIComponent(bank)}/sharing/send`, { path, sharing: "community" }),
  /* Mark as reviewed (#28): the bank's current version, as the page showed it (its version count). */
  markReviewed: (bank: string, path: string, seenVersions: number | null) =>
    call<{ review: QuestionReview }>("POST", `/api/banks/${encodeURIComponent(bank)}/review`, { path, seen_versions: seenVersions }),
  /* An older version of a question, back on its draft (Restore this version). */
  restore: (bank: string, path: string, version: number) =>
    call<{ branch: string }>("POST", `/api/banks/${encodeURIComponent(bank)}/restore`, { path, version }),
  /* Questions got ready before they are opened, a few at a time (preview/readyQueue.ts); no paths: only stack_local. */
  ready: (bank: string, paths: string[], language: string | null) =>
    call<{ stack_local: boolean; stack_failed?: boolean; questions: Record<string, ReadyQuestion> }>(
      "POST", `/api/banks/${encodeURIComponent(bank)}/ready`, { paths, language }, { background: true }),

  createSitting: () => call<{ id: string }>("POST", "/api/sittings"),
  sitting: (id: string) => call<SittingState>("GET", `/api/sittings/${id}`),
  /* One typed command; the server refuses one that doesn't fit, in words (409/422). */
  command: (id: string, command: Command) =>
    call<{ accepted: boolean; state: SittingState }>("POST", `/api/sittings/${id}/commands`, { ...command, client_id: clientId() }),
  /* + New question with the AI author: a sitting of its own, straight to the Planner. */
  /* `conversationId`: the chat conversation the new sitting joins (issue #6), when there is one.
     `changePath`: Change with the AI, a fresh draft on this question already in the bank (no issue
     filed). The server refuses without an AI key (422, in words). */
  newQuestion: (bank: string, category: string, description: string, images: ImageText[] = [], materials: string[] = [],
    conversationId: string | null = null, changePath: string | null = null, goOn = false, mode = "") =>
    call<SittingState>("POST", "/api/new-question", { bank_name: bank, category, description, images, materials,
      conversation_id: conversationId, go_on: goOn, mode, ...(changePath ? { change_path: changePath } : {}) }),
  /* The rules: every layer; save the person's own; save the bank's (a commit to its main), from the text opened. */
  rules: (bank: string) => call<RulesLayers>("GET", `/api/banks/${encodeURIComponent(bank)}/rules`),
  saveMyRules: (bank: string, text: string, openedAs: string, forBank = "") =>
    call<RulesLayers>("PUT", `/api/banks/${encodeURIComponent(bank)}/rules/mine`, { text, opened_as: openedAs, for_bank: forBank || null }),
  /* A change to the bank's rules is a pull request on the person's own branch, merged by someone with write access. */
  saveBankRules: (bank: string, text: string, openedAs: string) =>
    call<RulesLayers>("PUT", `/api/banks/${encodeURIComponent(bank)}/rules/bank`, { text, opened_as: openedAs }),
  mergeBankRules: (bank: string) => call<RulesLayers>("POST", `/api/banks/${encodeURIComponent(bank)}/rules/bank/merge`),
  withdrawBankRules: (bank: string) => call<RulesLayers>("POST", `/api/banks/${encodeURIComponent(bank)}/rules/bank/withdraw`),
  saveRulesOrder: (order: RuleLayer[]) => call<{ order: RuleLayer[] }>("PUT", "/api/rules/order", { order }),
  /* Reports to the project (agents/reporting.py): file a drafted one, close a filed one. */
  fileReport: (repo: string, title: string, body: string) =>
    call<{ number: number; url: string }>("POST", "/api/reports/file", { repo, title, body }),
  /* The address of a new issue on the project's GitHub, filled in for the person to read and send. */
  blankReport: (about: string, details: string) => call<{ url: string }>("POST", "/api/reports/blank", { about, details }),
  closeReport: (repo: string, number: number) => call<{ closed: number }>("POST", "/api/reports/close", { repo, number }),
  /* The assistants' own instructions, part by part; keep your own copy of a part, or go back to the app's. */
  /* With a pipeline's name, as its assistants read them; saved with it, they are that pipeline's own. */
  agents: (pipeline = "") => call<{ agents: AgentInstructions[]; pipeline: PipelineInUse; pipelines: PipelineView[]; pipelines_problem: string;
    models: AssistantModel[] }>("GET", `/api/agents${pipeline ? `?pipeline=${encodeURIComponent(pipeline)}` : ""}`),
  saveAgentPart: (agent: string, path: string, text: string, openedAs: string, pipeline = "") =>
    call<AgentInstructions>("PUT", `/api/agents/${encodeURIComponent(agent)}/part?path=${encodeURIComponent(path)}&pipeline=${encodeURIComponent(pipeline)}`,
      { text, opened_as: openedAs }),
  stepCode: (step: string) => call<StepCode>("GET", `/api/step-code/${encodeURIComponent(step)}`),
  saveStepCode: (step: string, source: string) =>
    call<StepCode>("PUT", `/api/step-code/${encodeURIComponent(step)}`, { source }),
  resetStepCode: (step: string) => call<StepCode>("DELETE", `/api/step-code/${encodeURIComponent(step)}`),
  acceptStepCode: (step: string) => call<StepCode>("POST", `/api/step-code/${encodeURIComponent(step)}/accept`),
  discardStepCode: (step: string) => call<StepCode>("DELETE", `/api/step-code/${encodeURIComponent(step)}/proposal`),
  saveCheckList: (name: string, value: unknown) =>
    call<CheckList>("PUT", `/api/check-lists/${encodeURIComponent(name)}`, { value }),
  resetCheckList: (name: string) => call<CheckList>("DELETE", `/api/check-lists/${encodeURIComponent(name)}`),
  resetAgentPart: (agent: string, path: string, pipeline = "") =>
    call<AgentInstructions>("DELETE", `/api/agents/${encodeURIComponent(agent)}/part?path=${encodeURIComponent(path)}&pipeline=${encodeURIComponent(pipeline)}`),
  /* The reference pages: your own copy of one (blank switches it off), one you add, back to the app's. */
  referencePages: () => call<{ folders: ReferenceFolder[] }>("GET", "/api/reference"),
  referencePage: (path: string) => call<ReferencePage>("GET", `/api/reference/page?path=${encodeURIComponent(path)}`),
  saveReferencePage: (path: string, text: string, openedAs: string) =>
    call<ReferencePage>("PUT", `/api/reference/page?path=${encodeURIComponent(path)}`, { text, opened_as: openedAs }),
  addReferencePage: (path: string, text: string) =>
    call<ReferencePage>("POST", `/api/reference/page?path=${encodeURIComponent(path)}`, { text }),
  resetReferencePage: (path: string) =>
    call<ReferencePage | { path: string; deleted: true }>("DELETE", `/api/reference/page?path=${encodeURIComponent(path)}`),
  /* Undo an assistant's edit_instructions (the chat's notice): the person's copy of a part or a page. */
  undoInstructions: (target: string, path: string, before: string, after: string) =>
    call<{ undone: boolean }>("POST", "/api/agents/undo", { target, path, before, after }),
  /* Undo an assistant's remember_rule (the chat's notice): My rules, or a bank's. */
  undoRule: (layer: RuleLayer, bank: string, before: string, after: string) =>
    call<Record<string, unknown>>("POST", layer === "bank" ? `/api/banks/${encodeURIComponent(bank)}/rules/undo` : "/api/rules/mine/undo",
      { before, after, bank_name: layer === "mine_bank" ? bank : null }),
  /* The bank's quizzes, one quiz, and its two downloads for Moodle (the questions; the steps to build it by hand). */
  quizzes: (bank: string) => call<{ quizzes: QuizListing[] }>("GET", `/api/banks/${encodeURIComponent(bank)}/quizzes`),
  quiz: (bank: string, stem: string) =>
    call<QuizView>("GET", `/api/banks/${encodeURIComponent(bank)}/quizzes/${encodeURIComponent(stem)}`),
  quizExport: (bank: string, stem: string, part: "xml" | "steps") =>
    download(`/api/banks/${encodeURIComponent(bank)}/quizzes/${encodeURIComponent(stem)}/export?part=${part}`),
  /* The quiz editor: what its boxes offer, and a save (a new quiz, or a change), each a draft on GitHub. */
  quizForm: (bank: string) => call<QuizForm>("GET", `/api/banks/${encodeURIComponent(bank)}/quiz-form`),
  saveQuiz: (bank: string, stem: string | null, quiz: QuizEdit) =>
    stem
      ? call<QuizSaved>("PUT", `/api/banks/${encodeURIComponent(bank)}/quizzes/${encodeURIComponent(stem)}`, quiz)
      : call<QuizSaved>("POST", `/api/banks/${encodeURIComponent(bank)}/quizzes`, quiz),
  /* The person's materials for this bank: its shared ones, then their private ones. */
  materials: (bank: string) => call<{ materials: MaterialItem[] }>("GET", `/api/banks/${encodeURIComponent(bank)}/materials`),
  /* `keep`: another file of the same name stays, and this one takes a number (the chat's paperclip). */
  addMaterial: (bank: string, filename: string, data: string, scope: "shared" | "private", keep = false) =>
    call<{ name: string }>("POST", `/api/banks/${encodeURIComponent(bank)}/materials`, { filename, data, scope, keep }),
  removeMaterial: (bank: string, name: string) =>
    call<{ removed: string }>("DELETE", `/api/banks/${encodeURIComponent(bank)}/materials?name=${encodeURIComponent(name)}`),
  materialText: (bank: string, name: string) =>
    call<{ name: string; pages: string[] }>("GET", `/api/banks/${encodeURIComponent(bank)}/materials/text?name=${encodeURIComponent(name)}`),
  searchMaterials: (bank: string, q: string) =>
    call<{ total: number; hits: MaterialHit[] }>("GET", `/api/banks/${encodeURIComponent(bank)}/materials/search?q=${encodeURIComponent(q)}`),
  /* An attached image's text, read by the server's image reader (one billed call). */
  transcribe: (filename: string, data: string) => call<ImageText>("POST", "/api/transcribe", { filename, data }),
  /* + New question by hand: a blank question on this tab's sitting, for the editor. */
  /* `draftPath`: the empty question of a draft made from a request, which the first save fills in. */
  blank: (sitting: string, bank: string, category: string, name: string, draftPath = "", copyPath = "", copyCommit = "") =>
    call<{ seq: number; relative_path: string }>("POST", `/api/sittings/${sitting}/blank`, { bank_name: bank, category, name, draft_path: draftPath, copy_path: copyPath, copy_commit: copyCommit }),
  /* Put one version of a bank question on the sitting, for a preview: no issue, branch or PR. */
  previewVersion: (sitting: string, bank: string, path: string, index: number) =>
    call<{ seq: number }>("POST", `/api/sittings/${sitting}/preview`, { bank_name: bank, relative_path: path, index }),
  /* The same, prepared and with its first variant rendered, in one request (2026-11-10: opening a question was
     four requests in a row, each waiting for a free connection behind slower reads). */
  openVersion: (sitting: string, bank: string, path: string, commit: string, language: string | null) =>
    call<{ seq: number; prepared: Prepared; render: FirstRender }>("POST", `/api/sittings/${sitting}/preview`,
      { bank_name: bank, relative_path: path, commit, prepare: true, language }),

  /* The STACK preview: prepared once, then referred to by its id (tech plan 8.1). */
  prepare: (sitting: string, seq: number) => call<Prepared>("POST", "/api/preview/prepare", { reference: { sitting_id: sitting, seq } }),
  /* An edit's XML, not saved anywhere, prepared for the preview the same way. */
  prepareXml: (xml: string) => call<Prepared>("POST", "/api/preview/prepare", { xml }),
  /* The question's response trees, as rows to read (preview/HowItIsMarked.tsx). */
  marking: (previewId: string) =>
    call<{ trees: MarkingTree[]; variables: string }>("GET", `/api/preview/marking?preview_id=${encodeURIComponent(previewId)}`),
  /* What STACK's check of it tried, and what each answer got (preview/WhatWasChecked.tsx). */
  checked: (previewId: string) =>
    call<Omit<CheckResult, "variants" | "alike">>("GET", `/api/preview/checked?preview_id=${encodeURIComponent(previewId)}`),
  render: (previewId: string, seed: number, language: string | null) =>
    call<StackReply>("POST", "/api/preview/render", { preview_id: previewId, seed, language }),
  validate: (previewId: string, seed: number, language: string | null, answers: Record<string, string>, inputName: string) =>
    call<StackReply>("POST", "/api/preview/validate", { preview_id: previewId, seed, language, answers, inputName }),
  grade: (previewId: string, seed: number, language: string | null, answers: Record<string, string>) =>
    call<StackReply>("POST", "/api/preview/grade", { preview_id: previewId, seed, language, answers }),

  /* The hand editor: the question on record `seq` (the server looks the record up; the page only names it). */
  fields: (sitting: string, seq: number) => call<Fields>("GET", `/api/sittings/${sitting}/records/${seq}/fields`),
  shortForm: (form: ShortFormData) => call<ShortFormMade>("POST", "/api/forms/short", form),
  build: (sitting: string, seq: number, sections: Section[]) =>
    call<{ xml: string; new_sections: Section[] }>("POST", `/api/sittings/${sitting}/edits/build`, { seq, sections }),
  check: (sitting: string, seq: number, sections: Section[]) =>
    call<CheckResult>("POST", `/api/sittings/${sitting}/edits/validate`, { seq, sections }),
  save: (sitting: string, seq: number, sections: Section[], choice?: SaveChoice) =>
    call<{ saved: boolean; branch_name?: string; seq?: number; status?: { kind: string; message: string } }>(
      "POST", `/api/sittings/${sitting}/edits/save`, { seq, sections, choice }),
  add: (sitting: string, seq: number, sections: Section[], choice?: SaveChoice, anyway = false) =>
    call<{ added: boolean; seq: number }>("POST", `/api/sittings/${sitting}/edits/add`, { seq, sections, choice, anyway }),
  /* Add to bank's check of the edit, made ahead of the press: nothing is written (agents/checked_already.py). */
  readyToAdd: (sitting: string, seq: number, sections: Section[]) =>
    call<{ passed: boolean; unreachable: boolean; messages: string[]; failing_tests: string[]; tests?: [number, number] }>("POST", `/api/sittings/${sitting}/edits/ready`, { seq, sections }),
  /* Download for Moodle: the edit, saved or not, in the full import-safe form. Answers the file's name. */
  exportFile: (sitting: string, seq: number, sections: Section[]) => download(`/api/sittings/${sitting}/edits/export`, { seq, sections }),

  /* The editor's forms, from the server's parser (one parser, no copy of it here). */
  prtForm: (name: string, body: string, change?: PrtChange) => call<PrtForm>("POST", "/api/forms/prt", { name, body, change }),
  keyedForm: (kind: "INPUT" | "QTEST", body: string, change?: KeyedChange, inputNames: string[] = [], prtNames: string[] = []) =>
    call<KeyedForm>("POST", "/api/forms/keyed", { kind, body, change, input_names: inputNames, prt_names: prtNames }),
};

// --- A question's plan (webapp/server/plan_routes.py): on its draft's branch, or main ------------

/* One section of a plan: its heading as written ("GOAL (non-negotiable): "), its plain words, its text. */
export interface PlanSection { head: string; label: string; body: string }
/* A plan as the server reads it. `branch` null: main (the question's description). `base`: a token of what was read. */
/* `here`: on the bank's version with no description in the bank, the one this computer holds was sent, and this says
   where it is from ("Written from the question by Claude Opus on 2026-11-29, on this computer only."); "" otherwise. */
export interface PlanView { path: string; branch: string | null; plan: string; sections: PlanSection[]; base: string; drafts?: string[]; here?: string }

export const planApi = {
  /* `ofBank`: the bank's version (its description), even with a draft open: the question page's card. */
  get: (bank: string, path: string, branch: string | null, ofBank = false) =>
    call<PlanView>("GET", `/api/banks/${encodeURIComponent(bank)}/plan?path=${encodeURIComponent(path)}${branch ? `&branch=${encodeURIComponent(branch)}` : ""}${ofBank ? "&of_bank=true" : ""}`),
  /* Commits the plan; 409 with `current` when it changed since `base` (ApiError.data). `planner_sees`: the chat's Planner is on it.
     `message`: set when nothing was committed ("Nothing changed."). */
  save: (bank: string, path: string, branch: string | null, base: string, sections: { head: string; body: string }[], conversationId: string | null) =>
    call<PlanView & { planner_sees: boolean; message?: string }>("PUT", `/api/banks/${encodeURIComponent(bank)}/plan`,
      { path, branch, base, sections, conversation_id: conversationId }),
};

// --- After a hand edit goes in: its description, checked (webapp/server/description_routes.py) ---

/* What an Add to bank answers for each question changed by hand that has a description: the page asks the check with it. */
export interface DescriptionCheckAsk { path: string; before: string }
/* The check's answer. "change": `description` the new text, `changes` the small before/after, `base` the text read.
   "fine": nothing to change. "unclear": its answer couldn't be used. No call made: "no_description", "new_question",
   "no_change", "no_key" (`message`). "failed": git or the AI service didn't answer (`message`). */
export interface DescriptionCheck {
  state: "change" | "fine" | "unclear" | "no_description" | "new_question" | "no_change" | "no_key" | "failed";
  why?: string; description?: string; changes?: { before: string; after: string }[]; base?: string; problem?: string; message?: string;
}

export const descriptionApi = {
  check: (bank: string, ask: DescriptionCheckAsk) =>
    call<DescriptionCheck>("POST", `/api/banks/${encodeURIComponent(bank)}/description-check`, ask, { background: true }),
  /* Apply: one commit on the bank's main; 409 when the description changed since `base`. */
  apply: (bank: string, path: string, base: string, description: string) =>
    call<{ applied: boolean }>("POST", `/api/banks/${encodeURIComponent(bank)}/description-apply`, { path, base, description }),
};

// --- The chat with the agents: one conversation across pages and sittings (issue #6) ------------
// (webapp/server/conversations.py). A conversation is the sittings one chat holds, in order; at most
// the last is live. A message when none is live starts a new sitting (the Concierge) in it.

export interface ChatConversation {
  id: string;
  title: string;                                // the first message, cut; "" until there is one
  created_at: string;
  updated_at: string;
  /* In order. `replaced`: the app stopped it because a new question started in this chat ("Ended when
     you started a new question"), not the person. */
  sittings: { id: string; live: boolean; replaced?: boolean }[];
  current_sitting: string | null;               // the last sitting, while it is live in this server
  sees: string;                                 // the "Sees:" line: what the agent will be told is on screen ("" = nothing)
  ai_ready: boolean;                            // some AI key is set up
}

/* `sittings`: the conversation's sitting ids, so a question's page opened in a fresh tab finds the conversation that holds it.
   `now`: what its live sitting is doing, for the top bar's list of everything at work (issue #38); null when none is live. */
export interface ChatConversationItem {
  id: string; title: string; created_at: string; updated_at: string; live: boolean; sittings?: string[];
  now?: { sitting: string; state: string; talking_to: string; phase: string; bank_name: string; question: string } | null;
}

/* One event of an earlier sitting, from the server's saved transcript: the stream's shape, plus its sitting. */
export type HistoryEvent = EventItem & { sitting: string };

/* What is on screen, as the page tells the server (free: nothing goes to an agent until the next message). */
export type ScreenPage = "home" | "overview" | "bank" | "question" | "editor" | "plan" | "ai" | "new" | "requests" | "request" | "drafts"
  | "materials" | "document" | "set" | "analysis" | "rules" | "agents" | "pipeline" | "settings" | "quizzes" | "quiz" | "batch" | "other";
export interface Screen {
  page: ScreenPage;
  bank_name?: string;
  relative_path?: string;
  title?: string;
  version?: string;          // the label the page shows, e.g. "v3 (the latest)"
  unsaved?: boolean;         // the editor: changes not saved yet
  request_number?: number;
  /* Added by useScreen from the page list (shell/pages.json), never by a page: the top bar's
     place ("Questions", "In progress", "Issues", "Moodle", "Pipeline", "Settings") and the page's own name
     ("In progress", "Issues", "Instructions"), so the "Sees:" line and the assistants use the
     bar's words. Absent on a page outside the map; the server then words it as before. */
  place?: string;
  label?: string;
  run?: string;   // a set's page: which one, so the Guide knows its questions by number
}

export const chatApi = {
  list: () => call<{ conversations: ChatConversationItem[]; ai_ready: boolean }>("GET", "/api/conversations"),
  /* The AI accounts known to have no credit left, by name (agents/ai_account.py). */
  aiAccount: () => call<{ empty: string[] }>("GET", "/api/ai-account"),
  create: () => call<ChatConversation>("POST", "/api/conversations"),
  get: (id: string) => call<ChatConversation>("GET", `/api/conversations/${id}`),
  /* Every event of the conversation's sittings except the live one (that one streams), oldest first. */
  history: (id: string) => call<{ events: HistoryEvent[] }>("GET", `/api/conversations/${id}/history`),
  screen: (id: string, screen: Screen) => call<{ sees: string }>("PUT", `/api/conversations/${id}/screen`, screen),
  /* A message: a reply to the live sitting when it waits for one, or a new sitting when none is live. */
  message: (id: string, text: string, images: ImageText[] = [], materials: string[] = [], mode = "") =>
    call<{ conversation: ChatConversation; state: SittingState }>("POST", `/api/conversations/${id}/messages`,
      { text, images, materials, mode, client_id: clientId() }),
};

// --- Analyze: a bank's questions looked at as a set (webapp/server/analysis_routes.py) ------
export interface AnalysisTried { typed: string; coincides?: boolean; said: "right" | "wrong"; why: string; full: number; variants: number; invalid: boolean }
export interface AnalysisQuestion { path: string; file: string; name: string; where: string; tried: AnalysisTried[]; detail: string; seed: number | null; decision: string }
/* Questions being written side by side, a line each (agents/written_list.py). */
export interface Written { running: boolean; branch: string; started?: string; items: WrittenLine[] }
export interface WrittenLine {
  key: string; path: string; file: string; title: string; new: boolean; state: "waiting" | "writing" | "done" | "failed"; said: string; checked: string[]; branch?: string; changes?: Pick<VersionChanges, "parts" | "others">;
}
/* `of_question`: putting it right changes what students are asked, so an Improve leaves it unticked. */
export interface AnalysisFinding { id: string; title: string; level: "fix" | "doubt" | "better"; of_question: boolean; questions: AnalysisQuestion[] }
/* The set studied as teaching (agents/teaching_study.py). */
export interface AnalysisTeaching {
  picture: string; total: number; asks: { says: string; n: number }[]; strong: string[];
  learns: Record<string, { can: string; unseen: string }>;
  mistakes: { what: string; answered: boolean; told: string; where: string[] }[];
  advice: { id: string; decision: string; kind: string; what: string; change: string; where: string[] }[];
}
export interface AnalysisPart { id: "check" | "variants" | "groups" | "reading" | "group_review" | "missing" | "teaching"; state: "waiting" | "running" | "done" | "failed" | "stopped"; said: string }
export interface AnalysisView {
  run: string; bank: string; only: string[]; created: string; started: string; total: number; checked: number; unchecked: number; read: number;
  ai: boolean; running: boolean; stopping: boolean; parts: AnalysisPart[]; headline: string; conclusion: string;
  many_variants: number; variants_left: number;
  now: { name: string; share: number }[];   // the questions STACK is working on at this moment, and how much of each is done
  all_tried: { questions: number; variants: number; wrong: number } | null;   // every variant was asked for and tried: how it went
  more: { questions: number; tried: number; minutes: number } | null;   // tried on a few random variants, not on all: offered
  step: string; minutes_left: number | null;   // which step it is at, in words, while it runs
  counts: { fix: number; doubt: number; better: number; fine: number; fixed: number };
  level_of: Record<string, AnalysisFinding["level"]>;
  questions: { path: string; file: string; name: string; where: string; checked: boolean }[];
  fixes: Written;
  findings: AnalysisFinding[];
  teaching: AnalysisTeaching | null;
  missing: { id: string; what: string; why: string; group: string; similar: string[]; decision: string }[];
  groups: { id: string; title: string; goal: string; kind: string; questions: string[]; works: string; issues: { what: string; change: string }[] }[];
  chosen: number; cannot_fix_here: string; handed_over: number | null; cost_usd: number;
  /* Improve: the questions with no plan (one is written unless unticked), and those read on their draft. */
  improve: { plans: { path: string; name: string; state: "write" | "later" | "done" }[]; drafts: string[] } | null;
}
export interface AnalysisRow { run: string; created: string; total: number; checked: number; only: string[]; running: boolean; step: string; unfinished: boolean; improve?: boolean; fixing?: boolean }

const analysesPath = (bank: string, run = "") => `/api/banks/${encodeURIComponent(bank)}/analyses${run ? `/${encodeURIComponent(run)}` : ""}`;

export const analysisApi = {
  list: (bank: string) => call<{ analyses: AnalysisRow[] }>("GET", analysesPath(bank)),
  begin: (bank: string, only: string[], ai: boolean, outline: string) => call<AnalysisView>("POST", analysesPath(bank), { only, ai, outline }),
  /* The same on these questions as they stand now, each on its draft when it has one; what is found comes ticked (agents/improve.py). */
  improve: (bank: string, questions: string[]) => call<AnalysisView>("POST", `${analysesPath(bank)}/improve`, { questions }),
  view: (bank: string, run: string) => call<AnalysisView>("GET", analysesPath(bank, run)),
  go: (bank: string, run: string, ai?: boolean, every = false) => call<AnalysisView>("POST", `${analysesPath(bank, run)}/go`, { ai: ai ?? null, every }),
  stop: (bank: string, run: string) => call<AnalysisView>("POST", `${analysesPath(bank, run)}/stop`),
  /* `fine`: the person says it is fine as it is (or takes that back). */
  choose: (bank: string, run: string, finding: string, path: string, on: boolean, fine = false) =>
    call<AnalysisView>("POST", `${analysesPath(bank, run)}/choose`, { finding, path, on, fine }),
  question: (bank: string, run: string, path: string, now = false) =>
    call<{ xml: string }>("GET", `${analysesPath(bank, run)}/question?path=${encodeURIComponent(path)}${now ? "&now=true" : ""}`),
  fixNow: (bank: string, run: string) => call<AnalysisView>("POST", `${analysesPath(bank, run)}/fix-now`),
  fixStop: (bank: string, run: string) => call<AnalysisView>("POST", `${analysesPath(bank, run)}/fix-stop`),
  fix: (bank: string, run: string) => call<{ number: number }>("POST", `${analysesPath(bank, run)}/fix`),
  reportHref: (bank: string, run: string) => `${analysesPath(bank, run)}/report`,
};

// --- Questions from a document of the teacher's (webapp/server/document_routes.py) ----------
export interface DocumentQuestion {
  id: string; name: string; place: string; page: number; fit: "yes" | "partly" | "no"; why: string;
  student: string; text: string; answer: string; picked: boolean; made: boolean;
}
export interface DocumentView {
  run: string; bank: string; material: string; name: string; created: string; total_pages: number; vary: boolean; category: string;
  running: boolean; stopping: boolean; pages_read: number; pages_asked: number;
  parts: { id: string; wish: string; first: number; last: number; state: "waiting" | "running" | "done" | "failed" | "stopped"; said: string }[];
  questions: DocumentQuestion[]; to_make: number; making: Written; cost_usd: number;
}
export interface DocumentRow { run: string; name: string; material: string; created: string; questions: number; running: boolean; making: boolean; written: number; to_write: number }

const documentsPath = (bank: string, run = "") => `/api/banks/${encodeURIComponent(bank)}/documents${run ? `/${encodeURIComponent(run)}` : ""}`;

export const documentApi = {
  list: (bank: string) => call<{ documents: DocumentRow[] }>("GET", documentsPath(bank)),
  begin: (bank: string, material: string, wish: string, pages: string) => call<DocumentView>("POST", documentsPath(bank), { material, wish, pages }),
  view: (bank: string, run: string) => call<DocumentView>("GET", documentsPath(bank, run)),
  go: (bank: string, run: string) => call<DocumentView>("POST", `${documentsPath(bank, run)}/go`),
  stop: (bank: string, run: string) => call<DocumentView>("POST", `${documentsPath(bank, run)}/stop`),
  more: (bank: string, run: string, wish: string) => call<DocumentView>("POST", `${documentsPath(bank, run)}/more`, { wish }),
  /* The person's tick or correction; id "*": every question. */
  question: (bank: string, run: string, id: string, changes: { picked?: boolean; name?: string; text?: string; student?: string }) =>
    call<DocumentView>("POST", `${documentsPath(bank, run)}/question`, { id, ...changes }),
  settle: (bank: string, run: string, changes: { vary?: boolean; category?: string }) => call<DocumentView>("POST", `${documentsPath(bank, run)}/settle`, changes),
  make: (bank: string, run: string) => call<DocumentView>("POST", `${documentsPath(bank, run)}/make`),
  makeStop: (bank: string, run: string) => call<DocumentView>("POST", `${documentsPath(bank, run)}/make-stop`),
};

// --- A set of questions made together (webapp/server/set_routes.py) ------------------------
export interface SetFinding { number: string; student_title: string; about: string; answers: Record<string, string>; what_happened: string; why_wrong: string }
export interface SetQuestion {
  id: string; name: string; asks: string; out: boolean; file: string; now: number; in_bank: number; alone?: string; tried: boolean;
  state: "listed" | "waiting" | "writing" | "trying" | "ready" | "failed"; said: string; detail?: string; calm?: boolean; again?: object | null; look: string; text: string;   // look: while it is written; text: as a student reads it
  versions: { n: number; from?: number; what: string; changed: string; others?: string[]; at: string }[]; notes: string[]; findings: SetFinding[];
}
export interface SetView {
  run: string; bank: string; name: string; shared: string; category: string; deep: boolean; branch: string; created: string; running: boolean;
  stopping: boolean;   // Stop was pressed: what is being written is finished first
  questions: SetQuestion[]; talk: { you: string; about: string; answer: string; state: "thinking" | "done" | "failed"; came?: { what: "working" | "done" | "same" | "failed"; numbers: number[]; changed?: string[] }[]; taken_out?: string[] }[];
  listing: string[]; wait_s: number; cost_usd: number;
  quiz: { name?: string; questions?: string[]; marks?: number[]; grade?: number };   // the quiz these are for, in its order; {} for none
}
export interface SetRow { run: string; name: string; created: string; branch: string; running: boolean; questions: number; ready: number; refused?: number }   // refused: changes STACK didn't accept, not tried again

const setsPath = (bank: string, run = "") => `/api/banks/${encodeURIComponent(bank)}/sets${run ? `/${encodeURIComponent(run)}` : ""}`;

export const setApi = {
  list: (bank: string) => call<{ sets: SetRow[] }>("GET", setsPath(bank)),
  begin: (bank: string, wish: string, category: string, deep: boolean) => call<SetView>("POST", setsPath(bank), { wish, category, deep }),
  /* `fresh`: its draft is looked at first, for changes made by hand (slower: one fetch). */
  view: (bank: string, run: string, fresh = false) => call<SetView>("GET", setsPath(bank, run) + (fresh ? "?fresh=true" : "")),
  question: (bank: string, run: string, id: string, n: number) => call<{ xml: string }>("GET", `${setsPath(bank, run)}/question?id=${encodeURIComponent(id)}&n=${n}`),
  /* The one box; `about`: a question's id, "" for all of them. */
  say: (bank: string, run: string, words: string, about: string) => call<SetView>("POST", `${setsPath(bank, run)}/say`, { words, about }),
  write: (bank: string, run: string) => call<SetView>("POST", `${setsPath(bank, run)}/write`),
  stop: (bank: string, run: string) => call<SetView>("POST", `${setsPath(bank, run)}/stop`),
  tryThem: (bank: string, run: string, id: string) => call<SetView>("POST", `${setsPath(bank, run)}/try`, { id }),
  mend: (bank: string, run: string, id: string) => call<SetView>("POST", `${setsPath(bank, run)}/mend`, { id }),
  fine: (bank: string, run: string, id: string) => call<SetView>("POST", `${setsPath(bank, run)}/fine`, { id }),
  again: (bank: string, run: string, id: string) => call<SetView>("POST", `${setsPath(bank, run)}/again`, { id }),
  out: (bank: string, run: string, id: string, out: boolean) => call<SetView>("POST", `${setsPath(bank, run)}/out`, { id, out }),
  order: (bank: string, run: string, ids: string[]) => call<SetView>("POST", `${setsPath(bank, run)}/order`, { ids }),
  describe: (bank: string, run: string, id: string, name: string, asks: string) => call<SetView>("POST", `${setsPath(bank, run)}/describe`, { id, name, asks }),
  back: (bank: string, run: string, id: string, n: number) => call<SetView>("POST", `${setsPath(bank, run)}/back`, { id, n }),
  added: (bank: string, run: string, id = "") => call<SetView>("POST", `${setsPath(bank, run)}/added`, { id }),
  alone: (bank: string, run: string, id: string) => call<SetView>("POST", `${setsPath(bank, run)}/alone`, { id }),
};

// --- Requests and drafts: the bank's GitHub issues and pull requests (issue #5) -----------
// (webapp/server/requests_routes.py, agents/bank_requests.py). Logins are GitHub's; `me` is
// the person's own, "" when GitHub couldn't be asked.

/* A draft as a request lists it: its branch, its questions, who is on it; and, as the drafts list has
   them (agents/bank_requests.py request_from_issue), who opened it, the issues it names, what it holds
   and its quiz. Optional so an older server is still read. */
export interface DraftBrief {
  branch: string; number: number; url: string; questions: string[]; titles: Record<string, string>; working: string[];
  writing?: string; stage?: "ready" | "changes_asked" | "failed" | ""; author?: string; requests?: { number: number; closes: boolean }[]; holds?: DraftHolds[]; quiz?: string;
}

export interface RequestItem {
  number: number;
  title: string;
  url: string;
  state: "OPEN" | "CLOSED";
  state_reason: string;            // "COMPLETED", "NOT_PLANNED", "REOPENED", or ""
  opened_by: string;
  opened: string;                  // ISO dates
  updated: string;
  closed: string;
  assignees: string[];
  parent: { number: number; title: string } | null;
  sub_total: number;
  sub_done: number;
  drafts: DraftBrief[];
}

export interface RequestFull extends RequestItem {
  body: string;
  sub_requests: { number: number; title: string; state: string }[];
  comments: { by: string; at: string; body: string }[];
  me: string;
}

/* What a draft holds (the server's drafts list, since the UI restructure): questions, only a
   plan (the question isn't written yet), a quiz, or the bank's rules. */
export type DraftHolds = "questions" | "plan" | "quiz" | "rules";

export interface DraftItem {
  branch: string;
  number: number;
  title: string;
  url: string;
  /* Who opened it, as GitHub names them ("yours" on To do: you opened it or are assigned).
     Optional only so an older server is still read (then opened_by stands in): work/waiting.ts authorOf. */
  author?: string;
  /* What it holds; optional for the same reason (work/waiting.ts holdsOf works it out then). */
  holds?: DraftHolds[];
  opened_by: string;
  assignees: string[];
  working: string[];               // the assignees, else whoever opened it
  writing?: string;                // whose assistant is writing it right now, on any computer ("" for nobody's)
  /* Where it stands, from its questions' history: "ready" for a review, "changes_asked" (not rebuilt yet),
     "failed" STACK's checks, "" not built yet. */
  stage?: "ready" | "changes_asked" | "failed" | "";
  since: string;
  updated: string;
  questions: string[];
  titles: Record<string, string>;  // each question's name as the draft has it ("" for an empty new one)
  requests: { number: number; closes: boolean }[];
  /* A quiz draft: the file name (stem) of the quiz it changes, its page's address part; "" on any other draft. */
  quiz?: string;
}

export interface RequestChange {
  title?: string;
  body?: string;
  state?: "open" | "closed";
  reason?: "completed" | "not planned";
  add_assignees?: string[];
  remove_assignees?: string[];
}

export type StartWorking =
  | { mode: "NEW"; category: string; name: string; closes: boolean; conversation_id?: string | null }
  | { mode: "EDIT"; path: string; closes: boolean; conversation_id?: string | null };

const bankPath = (bank: string) => `/api/banks/${encodeURIComponent(bank)}`;

export const workApi = {
  requests: (bank: string, state: "open" | "closed" = "open") =>
    call<{ requests: RequestItem[]; me: string }>("GET", `${bankPath(bank)}/requests?state=${state}`),
  request: (bank: string, n: number) => call<RequestFull>("GET", `${bankPath(bank)}/requests/${n}`),
  drafts: (bank: string) => call<{ drafts: DraftItem[]; me: string }>("GET", `${bankPath(bank)}/drafts`),
  /* The conversation on a draft's branch (issue #63): its sitting, and whether it is working now
     rather than waiting for you. `but`: the editor's own sitting. */
  draftAtWork: (bank: string, branch: string, but: string) => call<{ sitting: string | null; working: boolean }>(
    "GET", `${bankPath(bank)}/drafts/at-work?branch=${encodeURIComponent(branch)}&but=${encodeURIComponent(but)}`),
  people: (bank: string) => call<{ people: string[]; me: string }>("GET", `${bankPath(bank)}/people`),
  questionRequests: (bank: string, path: string) =>
    call<{ requests: { number: number; title: string; state: string; url: string }[]; drafts: DraftItem[]; me: string }>(
      "GET", `${bankPath(bank)}/question-requests?path=${encodeURIComponent(path)}`),
  /* `assignees`: who it is for (issue #39), GitHub logins; none is fine. */
  newRequest: (bank: string, title: string, body: string, parent?: number, assignees: string[] = []) =>
    call<{ number: number }>("POST", `${bankPath(bank)}/requests`, { title, body, parent: parent ?? null, assignees }),
  comment: (bank: string, n: number, body: string) => call<{ commented: boolean }>("POST", `${bankPath(bank)}/requests/${n}/comments`, { body }),
  change: (bank: string, n: number, change: RequestChange) => call<{ changed: boolean }>("PATCH", `${bankPath(bank)}/requests/${n}`, change),
  start: (bank: string, n: number, how: StartWorking) =>
    call<{ branch: string; path: string }>("POST", `${bankPath(bank)}/requests/${n}/start`, how),
  /* The Planner on a request's draft (made by start), the request as its first message.
     `conversationId`: the chat conversation the sitting joins (issue #6). */
  plan: (bank: string, n: number, branch: string, path: string, conversationId: string | null = null) =>
    call<SittingState>("POST", `${bankPath(bank)}/requests/${n}/plan`, { branch, path, conversation_id: conversationId }),
  assignDraft: (bank: string, branch: string, add: string[], remove: string[]) =>
    call<{ changed: boolean }>("POST", `${bankPath(bank)}/drafts/assign`, { branch, add, remove }),
  /* Discard a draft: its pull request closed unmerged, its branch deleted; `left`: what GitHub kept, in words. */
  /* `path`: only that question of a draft that holds several. */
  discardDraft: (bank: string, branch: string, path = "") =>
    call<{ discarded: boolean; left: string[] }>("POST", `${bankPath(bank)}/drafts/discard`, { branch, path }),
  /* Delete an issue for good (GitHub allows only the bank's admins). */
  deleteRequest: (bank: string, n: number) => call<{ deleted: boolean }>("DELETE", `${bankPath(bank)}/requests/${n}`),
  /* Add a draft to the bank (the server checks it with STACK first, and refuses while an assistant works on it).
     A quiz draft too, after the quiz's own check; a draft holding only a plan is refused, in words. */
  mergeDraft: (bank: string, branch: string, anyway = false) =>
    call<{ merged: boolean; questions: string[]; holds?: DraftHolds[] }>("POST", `${bankPath(bank)}/drafts/merge`, { branch, anyway }),
  /* Add to bank's check of a draft's questions, ahead of the press; `failing`: how many wouldn't go in as they are. */
  draftReady: (bank: string, branch: string) =>
    call<{ checked: number; unreachable: boolean; failing: number; tests?: [number, number] }>("POST", `${bankPath(bank)}/drafts/ready`, { branch }),
  /* Carry on with the AI: a Planner sitting on a draft (its plan, its question), with no issue.
     `conversationId`: the chat conversation the sitting joins (issue #6). */
  continueDraft: (bank: string, branch: string, path: string, conversationId: string | null = null) =>
    call<SittingState>("POST", `${bankPath(bank)}/drafts/continue`, { branch, path, conversation_id: conversationId }),
};

// --- Moodle: the bank's questions as one file to import (webapp/server/moodle_routes.py) ----------

/* What to download: some questions by path, or a whole category ("" for all), from the bank or a draft. */
export interface SinceMoodle { same: string[]; changed: { path: string; parts: VersionChanges["parts"]; others: string[] }[]; made_here: number }
export type MoodleExport = { paths: string[]; branch?: string } | { category: string; branch?: string };

/* The import page's link (Settings › Moodle), and whether it can be set on this computer (desktop only). */
/* One of the person's Moodles: a name and its course's import page (agents/moodle_sites.py). */
export interface MoodleSite { name: string; import_url: string }
export interface MoodleView { import_url: string | null; moodles?: MoodleSite[]; can_set: boolean }

export const moodleApi = {
  view: () => call<MoodleView>("GET", "/api/moodle"),
  /* One Moodle XML file, every question in its import-safe form, the categories kept. Answers the file's name. */
  exportQuestions: (bank: string, what: MoodleExport) => download(`${bankPath(bank)}/moodle-export`, what),
  /* The same questions, against what came in from a Moodle file (agents/since_moodle.py). */
  compared: (bank: string, what: MoodleExport) => call<SinceMoodle>("POST", `${bankPath(bank)}/moodle-export/compared`, what),
};

/* Questions from a Moodle XML file into the bank (webapp/server/bring_in_routes.py). */
export interface FileQuestion {
  number: number; name: string; kind: string; category: string; problem: string;
  /* The question of the bank it is, and what the file has otherwise; null when the bank has none like it. */
  here: { path: string; category?: string; same: boolean; what: string[]; parts: VersionChanges["parts"]; others: string[] } | null;
  /* The files it carries (pictures), and the ones its texts show that the file doesn't have. */
  pictures?: { come: number; missing: string[] };
}
export const bringInApi = {
  read: (bank: string, xml: string) => call<{ questions: FileQuestion[] }>("POST", `${bankPath(bank)}/bring-in/read`, { xml }),
  check: (bank: string, xml: string, numbers: number[]) =>
    call<{ checked: { number: number; tried: boolean; works: boolean; words: string }[] }>("POST", `${bankPath(bank)}/bring-in/check`, { xml, numbers }),
  add: (bank: string, xml: string, numbers: number[], category: string | null, copies = false) =>
    call<{ paths: Record<string, string>; updated: number }>("POST", `${bankPath(bank)}/bring-in/add`, { xml, numbers, category, copies }),
};

// --- A request run as a batch (agents/batch.py; webapp/server/batch_routes.py; session 5) ---

export type BatchStage = "waiting" | "queued" | "problem" | "planning" | "your_reply" | "plan_ready" | "approved" | "building" | "review"
  | "added" | "kept" | "abandoned" | "stopped" | "crashed" | "interrupted";
export interface BatchQuestionView {
  position: number; issue: number; title: string; mode: "NEW" | "EDIT"; path: string; branch: string; pr_url: string;
  /* Its Planner conversation, "" when there is none to open (not started, or lost to a restart). */
  sitting: string;
  stage: BatchStage; stage_words: string; since: string; follows: number[];
  /* What its Planner is doing now, in the chat's words, and when that was logged; "" while it waits. */
  doing: string; doing_since: string;
  approved: boolean; can_approve: boolean;
  /* Which plan its conversation shows now (how many it saved): sent back with an approval, which
     holds only for that one, never for a plan saved after this page last read it. */
  plan_version: number;
  /* The person wrote to its Planner: the orchestrator only proposes to it until handed back. */
  taken_over: boolean;
  problem: string;
  /* Its Add to bank stopped on an error before the merge: the row offers to add it again. */
  add_failed: boolean;
  /* The Coordinator's cross-check: what it suggests changing, when it was sent, and why it can't go now ("" when it can). Issue #45. */
  suggested: string;
  suggestion_sent_at: string;
  /* Sent before its Planner started: its first message ends with it. */
  starts_with_suggestion?: boolean;
  why_not_send: string;
  /* Why its conversation stopped on an error, in the person's words ("" unless it did): a colleague saved first, ... */
  ended_why: string;
  /* What the person can settle from the batch's page (agents/batch.py's _for_the_page): what its Planner asks;
     whether it can go into the bank as it is, and what is left to decide; its place in Add all that passed. */
  asks?: string;
  can_add?: boolean; why_not_add?: string;
  adding?: "" | "asked" | "sent"; add_refused?: string;
}
export interface BatchView {
  id: string; bank_name: string; issue: number; title: string;
  state: "draft" | "running" | "done" | "ended" | "discarded"; paused: "" | "restart"; category: string;
  created_at: string; started_at: string; server_time: string;
  /* In euros; shown only when the batch is paused at its cap. */
  max_runs: number; running: number;
  trial: number; trial_held: boolean; closed_request: boolean;
  /* Abandoned by the person: when, what they asked to go on GitHub, and whether that is still under way. */
  abandoned_at: string; delete_drafts: boolean; close_issues: boolean; discard_pending: boolean;
  questions: BatchQuestionView[];
  /* What waits for the person, in words. */
  needs: string[];
  orchestrator_on: boolean;
  /* The orchestrator's cross-check of the final reviews against the batch's plan (agents/batch.py). */
  cross_check: { state: "" | "waiting" | "due" | "done" | "again"; at: string; text: string };
  /* The scheduler's last step that failed, "" once one goes through; it tries again every few seconds. */
  scheduler_problem: { text: string; at: string };
  /* The batch plan (agents/batch.py, 2026-11-26): what every question shares, then a row each ("Q1 ...").
     Approved holds only for the version approved; optional only so an older server is still read. */
  batch_plan?: { text: string; version: number; by: string; approved: boolean; approved_version: number;
    /* It waits for the person: not in a batch that goes on by itself, nor once it is over (agents/batch.py). */
    asks_approval: boolean };
  /* The documents the batch works from, by their names in the materials. */
  sources?: string[];
  /* The Coordinator's check of the plans while they are made, and the changes it sends by itself: on unless switched off. */
  auto_coordinate?: boolean;
  /* The person let it go on by itself: each plan builds once ready, and what the students find is fixed. */
  go_on?: boolean;
  /* What the Coordinator did by itself, newest last. */
  coordination?: { at: string; text: string }[];
  plan_check?: { due: boolean; checks: number; most: number };
}

const batchPath = (bank: string, n: number) => `/api/banks/${encodeURIComponent(bank)}/requests/${n}/batch`;

/* One of a bank's batches, as the bank's list of them has it (read from the batch files, not GitHub). */
export interface BatchBrief {
  id: string; issue: number; title: string; state: BatchView["state"]; paused: BatchView["paused"]; questions: number;
  /* Its questions' drafts (their branches); optional only so an older server is still read. */
  branches?: string[];
  /* Its questions' conversations, for the switcher on their pages. */
  sittings?: string[];
}

/* A draft's conversation on this computer: where it stands, in the batch page's words, and what it does now. */
export interface AtWorkHere { sitting: string; stage: BatchStage; stage_words: string; doing: string }

export const batchApi = {
  /* The bank's batches: the way back to one from the In progress tab. */
  list: (bank: string) => call<{ batches: BatchBrief[]; here?: Record<string, AtWorkHere>; changing?: string[] }>("GET", `/api/banks/${encodeURIComponent(bank)}/batches`),
  get: (bank: string, n: number) => call<BatchView>("GET", batchPath(bank, n)),
  /* `mode`: the way of working picked for it (components/Modes.tsx). */
  make: (bank: string, n: number, mode = "") => call<BatchView>("POST", batchPath(bank, n) + (mode ? `?mode=${encodeURIComponent(mode)}` : "")),
  start: (bank: string, n: number, category: string, goOn: boolean) =>
    call<BatchView>("POST", `${batchPath(bank, n)}/start`, { category, go_on: goOn }),
  /* It goes on by itself, or each plan waits for the person again. */
  setGoOn: (bank: string, n: number, on: boolean) => call<BatchView>("POST", `${batchPath(bank, n)}/go-on`, { on }),
  /* The person's answer to what a question's Planner asked before writing its plan. */
  answer: (bank: string, n: number, position: number, text: string) =>
    call<BatchView>("POST", `${batchPath(bank, n)}/answer`, { position, text }),
  /* Every question with nothing left to decide goes into the bank, one after the other. */
  addPassed: (bank: string, n: number) => call<BatchView>("POST", `${batchPath(bank, n)}/add-passed`),
  /* `versions`: each plan's plan_version as this page shows it; a plan changed since is named back in `changed`. */
  approve: (bank: string, n: number, positions: number[] | "all", versions: Record<number, number>) =>
    call<BatchView & { approved: number[]; not_ready: number[]; changed: number[] }>("POST", `${batchPath(bank, n)}/approve`,
      positions === "all" ? { all: true, versions } : { positions, versions }),
  release: (bank: string, n: number) => call<BatchView>("POST", `${batchPath(bank, n)}/release`),
  resume: (bank: string, n: number) => call<BatchView>("POST", `${batchPath(bank, n)}/resume`),
  handBack: (bank: string, n: number, position: number) => call<BatchView>("POST", `${batchPath(bank, n)}/hand-back`, { position }),
  /* A question waiting for the plan it follows starts without it. */
  stopWaiting: (bank: string, n: number, position: number) => call<BatchView>("POST", `${batchPath(bank, n)}/stop-waiting`, { position }),
  /* The cross-check's suggested changes, each to its Planner as your own request (issue #45); none named: all that can go. */
  sendSuggestions: (bank: string, n: number, positions: number[] = []) =>
    call<BatchView>("POST", `${batchPath(bank, n)}/send-suggestions`, { positions }),
  addAgain: (bank: string, n: number, position: number) => call<BatchView>("POST", `${batchPath(bank, n)}/add-again`, { position }),
  /* Every Planner stops; the drafts deleted and the issues closed only as asked. */
  abandon: (bank: string, n: number, deleteDrafts: boolean, closeIssues: boolean) =>
    call<BatchView>("POST", `${batchPath(bank, n)}/abandon`, { delete_drafts: deleteDrafts, close_issues: closeIssues }),
  /* The person's edit of the batch plan, onto the version they opened (refused when it moved since). */
  savePlan: (bank: string, n: number, text: string, version: number) =>
    call<BatchView>("POST", `${batchPath(bank, n)}/plan`, { text, version }),
  /* The person approves the batch plan as the version the page showed. */
  approvePlan: (bank: string, n: number, version: number) =>
    call<BatchView>("POST", `${batchPath(bank, n)}/plan/approve`, { version }),
  /* The documents the batch works from: materials by name. */
  setSources: (bank: string, n: number, materials: string[]) =>
    call<BatchView>("POST", `${batchPath(bank, n)}/sources`, { materials }),
  /* The Coordinator's check of the plans, on or off. */
  setCoordination: (bank: string, n: number, on: boolean) =>
    call<BatchView>("POST", `${batchPath(bank, n)}/coordination`, { on }),
  /* A conversation with the orchestrator about the batch, in the chat's conversation. */
  talk: (bank: string, n: number, conversationId: string | null) =>
    call<SittingState>("POST", `${batchPath(bank, n)}/talk`, { conversation_id: conversationId }),
};

// --- The desktop app's Settings and first run (webapp/server/settings.py) -----------------

/* One AI provider whose key Settings can hold (webapp/server/settings.py's PROVIDERS): `short` is its name in a
   sentence, `env` the key's variable (the Assistants page maps a model's key to its provider by it), `first_run`
   whether the first-run setup offers it, `main`/`small` the models one key of it gives. */
export interface ProviderState {
  id: string; name: string; short: string; env: string; first_run: boolean; saved: boolean; main: string; small: string;
}
export type WebMode = "ask" | "on" | "off";

export interface SettingsView {
  setup_done: boolean;
  ai: { providers: ProviderState[]; setup: Record<string, { model: string; effort: string }> };
  github: { login: string | null; problem: string | null; asking?: boolean };   // asking: GitHub hasn't said yet who is signed in
  banks: { name: string; path: string; layout: string; default: boolean; here?: boolean }[];   // here: on this computer only (agents/computer_banks.py)
  banks_problem: string | null;   // the list of banks exists but can't be read: nothing is saved over it
  /* `here`: STACK put on this computer by the app (agents/local_stack.py), `is_here`: it is the one in use. */
  stack: { url: string; idems_url: string; is_idems: boolean; edinburgh_url: string; is_edinburgh: boolean; is_here: boolean; idle_checks: boolean;
    here: { offered: boolean; installed: boolean; download_mb: number; disk_mb: number } };
  /* The open bank (agents/open_bank.py): the shared questions and plans the Planner and the AI author start
     from. The app copies it from `url` by itself and updates it once a day; `own` when the folder is the
     person's own copy (OPEN_BANK_DIR), which the app only reads. `problem` says what keeps it from being
     read and how to fix it, "" when it is there; `update_problem`, why the last update failed (the copy is
     still used); `busy`, a copy or an update under way; `updated`, when one last worked. */
  open_bank?: OpenBankView;
  /* The community banks read beside it (agents/community_banks.py). */
  community_banks?: CommunityBanksView;
  moodle: { import_url: string; moodles: MoodleSite[] };
  /* A batch's limits (agents/batch.py): questions at once, and a new batch's spending cap in euros,
     checked at the ECB's dollars-per-euro rate ("none": never read, a euro counts as a dollar). */
  batches: { max_runs: number; default_max_runs: number };
  /* Settings > Internet (agents/web_access.py); search: whose key a web search uses, "" for none. */
  web: { mode: WebMode; search: "anthropic" | "openrouter" | "" };
  /* Settings > Reports (agents/reporting.py): automatic by default. */
  reporting: { issues: "auto" | "ask" | "off"; upstream: "draft" | "auto"; fixes: "auto" | "off"; repo: string; default_repo: string };
  computer: { version: string; data_dir: string; logs: string; bank_folder: string };
}
export interface OpenBankView {
  dir: string; url: string; default_url?: string; own: boolean; cloned: boolean; has_index: boolean; has_catalog: boolean;
  busy: "" | "copying" | "updating"; updated: string; update_problem: string; problem: string;
}
/* The community banks (agents/community_banks.py): STACK banks their communities shared, checked, read beside the
   open bank. Each is copied from its address and updated once a day; `found` when it is read, else `problem` says
   why (often: no login while its repo is private). `ours` when the list is STACKER's own; `own_dirs` when the
   settings name folders of the person's own (COMMUNITY_BANK_DIRS), which the app only reads. */
export interface CommunityBank {
  name: string; url: string; dir: string; own: boolean; found: boolean; busy: "" | "copying" | "updating"; updated: string; problem: string;
}
export interface CommunityBanksView {
  banks: CommunityBank[]; own_dirs: boolean; ours: boolean; off: boolean; default: { name: string; url: string }[];
}
export type KeyState = "works" | "refused" | "unreachable";
export interface GitHubLoginState { state: "waiting" | "done" | "failed"; code: string | null; url: string; message: string }
export interface FolderCheck {
  state: "notfound" | "notbank" | "nogithub" | "found";
  path: string;
  repo?: string;
  layout?: string;
  count?: number;
  can_save?: boolean | null;
  name?: string;
}
export interface Job { state: "running" | "done" | "failed"; message?: string; says?: string; share?: number; taken?: boolean; bank?: FolderCheck & { name: string };
  published?: { drafts: number; issues: number; left: string[] } }
export interface AssistantRow {
  agent: string; name: string; role: string; model: string; effort: string; efforts: string[];
  recommended: { model: string; effort: string };
  can_switch_off: boolean; enabled: boolean; off_means: string;
}
export interface TypicalCost { usd: number; models: string[] }
export interface AssistantsView {
  agents: AssistantRow[];
  models: (ModelChoice & { key: string })[];
  prices_checked: string;   // the day the providers' lists were last read, "" when never (agents/live_prices.py)
  typical: Record<string, TypicalCost>;   // way of working -> what one question costs on the models chosen
  suggested: { id: string; kind: "recommended" | "cheapest" | "strongest"; typical: Record<string, TypicalCost> }[];
  author_enabled: boolean;
  cache_ttl: string;
  cache_ttls: string[];
}

export interface ReaderTried { findings: { saw: string; says: string; variant: number; answers: string }[]; silent: string; cost_usd: number }

/* A person's own pipelines (webapp/server/pipeline_routes.py). */
export const pipelineApi = {
  copy: (name: string) => call<PipelineView>("POST", "/api/pipelines", { copy_of: name }),
  bringIn: (text: string) => call<PipelineView & { left_out: string }>("POST", "/api/pipelines/bring", { text }),
  change: (name: string, changes: PipelineChange) => call<PipelineView>("PATCH", `/api/pipelines/${encodeURIComponent(name)}`, changes),
  /* One reader on one question of a bank, now: what it finds and what it cost. Billed. */
  tryReader: (bank: string, path: string, reader: OwnReader) =>
    call<ReaderTried>("POST", `/api/pipelines/try-reader/${encodeURIComponent(bank)}`, { path, ...reader }),
  remove: (name: string) => call<{ removed: string }>("DELETE", `/api/pipelines/${encodeURIComponent(name)}`),
  file: (name: string) => call<unknown>("GET", `/api/pipelines/${encodeURIComponent(name)}/file`).then((data) => JSON.stringify(data, null, 2) + "\n"),
};

export const settingsApi = {
  isDesktop: () => call<{ desktop?: boolean }>("GET", "/api/me").then((me) => !!me.desktop),
  read: () => call<SettingsView>("GET", "/api/settings"),
  saveKey: (provider: string, key: string) => call<{ state: KeyState; detail: string }>("POST", "/api/settings/keys", { provider, key }),
  testKey: (provider: string) => call<{ state: KeyState; detail: string }>("POST", `/api/settings/keys/${provider}/test`),
  deleteKey: (provider: string) => call<{ deleted: boolean }>("DELETE", `/api/settings/keys/${provider}`),
  github: () => call<{ login: string | null; problem: string | null }>("GET", "/api/settings/github"),
  startLogin: () => call<GitHubLoginState>("POST", "/api/settings/github/login"),
  loginState: () => call<GitHubLoginState>("GET", "/api/settings/github/login"),
  logout: () => call<{ login: null }>("POST", "/api/settings/github/logout"),
  repos: () => call<{ repos: { repo: string; private: boolean; can_save: boolean }[]; orgs: string[] }>("GET", "/api/settings/github/repos"),
  inspect: (path: string) => call<FolderCheck>("POST", "/api/settings/banks/inspect", { path }),
  addBank: (path: string, name: string) => call<FolderCheck & { name: string }>("POST", "/api/settings/banks", { path, name }),
  removeBank: (name: string) => call<{ removed: string }>("DELETE", `/api/settings/banks/${encodeURIComponent(name)}`),
  makeDefault: (name: string) => call<{ default: string }>("POST", `/api/settings/banks/${encodeURIComponent(name)}/default`),
  /* Banks on this computer only, with no account: the example (`first`, the question to open), a new empty one, and one put on GitHub. */
  exampleBank: () => call<{ name: string; path: string; first: string }>("POST", "/api/settings/banks/example"),
  bankHere: (name: string) => call<{ name: string; path: string }>("POST", "/api/settings/banks/here", { name }),
  publishBank: (name: string, owner: string, repo: string, isPrivate: boolean) =>
    call<{ job: string }>("POST", `/api/settings/banks/${encodeURIComponent(name)}/publish`, { owner, repo, private: isPrivate }),
  cloneBank: (repo: string, folder: string, name: string) => call<{ job: string }>("POST", "/api/settings/banks/clone", { repo, folder, name }),
  createBank: (owner: string, name: string, isPrivate: boolean, folder: string) =>
    call<{ job: string }>("POST", "/api/settings/banks/create", { owner, name, private: isPrivate, folder }),
  job: (id: string) => call<Job>("GET", `/api/settings/jobs/${id}`),
  setStack: (url: string | null) => call<SettingsView["stack"]>("PUT", "/api/settings/stack", { url }),
  stackHere: () => call<{ job: string }>("POST", "/api/settings/stack/here"),
  stackNotHere: () => call<SettingsView["stack"]>("DELETE", "/api/settings/stack/here"),
  setIdleChecks: (on: boolean) => call<SettingsView["stack"]>("PUT", "/api/settings/stack/idle-checks", { on }),
  here: () => call<void>("POST", "/api/here"),
  /* The open bank's address (blank: IDEMS's), and copying or updating it now: both answer its view. */
  openBank: () => call<OpenBankView>("GET", "/api/settings/open-bank"),
  setOpenBank: (url: string | null) => call<OpenBankView>("PUT", "/api/settings/open-bank", { url }),
  updateOpenBank: () => call<OpenBankView>("POST", "/api/settings/open-bank/update"),
  /* The community banks: their state; which ones (null: ours, []: none); copying or updating them now. */
  communityBanks: () => call<CommunityBanksView>("GET", "/api/settings/community-banks"),
  setCommunityBanks: (urls: string[] | null) => call<CommunityBanksView>("PUT", "/api/settings/community-banks", { urls }),
  updateCommunityBanks: () => call<CommunityBanksView>("POST", "/api/settings/community-banks/update"),
  testStack: (url?: string) => call<{ answered: boolean; seconds: number; problem: string }>("POST", "/api/settings/stack/test", url ? { url } : undefined),
  assistants: () => call<AssistantsView>("GET", "/api/settings/assistants"),
  saveAssistants: (body: { agents: Record<string, { model: string; effort?: string }>; enabled: Record<string, boolean>; cache_ttl?: string }) =>
    call<AssistantsView>("PUT", "/api/settings/assistants", body),
  resetAssistants: () => call<AssistantsView>("POST", "/api/settings/assistants/reset"),
  /* One model for every assistant, on the conversations open now too. */
  setModel: (model: string) => call<AssistantsView>("PUT", "/api/settings/model", { model }),
  spending: () => call<{ today: number; month: number }>("GET", "/api/settings/spending"),
  setWeb: (mode: WebMode) => call<{ mode: WebMode }>("PUT", "/api/settings/web", { mode }),
  setReporting: (issues: string, upstream: string, fixes: string, repo: string) =>
    call<{ issues: string; upstream: string; fixes: string; repo: string }>("PUT", "/api/settings/reporting", { issues, upstream, fixes, repo }),
  setMoodle: (importUrl: string) => call<{ import_url: string }>("PUT", "/api/settings/moodle", { import_url: importUrl }),
  setMoodles: (moodles: MoodleSite[]) => call<{ moodles: MoodleSite[] }>("PUT", "/api/settings/moodles", { moodles }),
  setBatches: (maxRuns: number) => call<{ max_runs: number }>("PUT", "/api/settings/batches", { max_runs: maxRuns }),
  /* The Pipeline page's Use this one (2026-11-09): the pipeline new conversations use. */
  setPipeline: (name: string) => call<{ name: string }>("PUT", "/api/settings/pipeline", { name }),
  /* The same in a browser, which has no settings.env (2026-12-28). */
  usePipeline: (name: string) => call<{ name: string }>("PUT", "/api/pipeline", { name }),
  setupDone: () => call<{ setup_done: boolean }>("POST", "/api/settings/setup/done"),
  report: () => call<{ text: string }>("GET", "/api/settings/computer/report"),
  /* Is a newer version on the Releases page? (#57; webapp/server/update_check.py) */
  update: () => call<UpdateView>("GET", "/api/settings/update"),
};

/* The answer of /api/settings/update: `known` false when the page couldn't be asked (offline). `download`: this
   computer's file in the newest release and its SHA-256, which Update installs (null: the release's page only). */
export interface UpdateDownload { name: string; url: string; sha256: string }
export interface UpdateView { version: string; newest: string | null; url: string | null; download: UpdateDownload | null; known: boolean }

/* Wait for a background job (copying or creating a bank) to finish. */
export async function finishedJob(id: string, everyMs = 700): Promise<Job> {
  for (;;) {
    const job = await settingsApi.job(id);
    if (job.state !== "running") return job;
    await new Promise((r) => window.setTimeout(r, everyMs));
  }
}

/*
 * What the desktop shell offers the pages (step 5, Electron's preload), when it is
 * there: Windows' folder picker, opening a folder in Explorer, a link in the browser.
 * In a plain browser (development) it is absent and the pages fall back: a typed
 * path, the path shown to copy, a normal link.
 */
export interface DesktopBridge {
  pickFolder?: (startIn?: string) => Promise<string | null>;
  openFolder?: (path: string) => Promise<void>;
  openExternal?: (url: string) => Promise<void>;
  /* Update (desktop/src/update.js): downloads, checks and installs; the app closes when it's ready. */
  update?: (download: UpdateDownload) => Promise<string>;
  onUpdateProgress?: (callback: (progress: { done: number; total: number }) => void) => () => void;
}
export const desktopBridge = (): DesktopBridge => (window as unknown as { stackDesktop?: DesktopBridge }).stackDesktop ?? {};

/*
 * Moving and deleting a bank's questions by hand (webapp/server/bank_admin_routes.py,
 * 2026-10-23). `check` changes nothing: what would happen and every reason it can't;
 * `apply` makes it, one pull request merged at once (`merged` false: it waits In progress).
 */
export type BankChangeAction = "move" | "delete" | "tag" | "restore" | "rename";
export interface BankChangeTags { add_tags?: string[]; remove_tags?: string[]; title?: string }
export interface DeletedQuestion { path: string; title: string; category: string; when: string; by: string; commit: string }
export interface BankChangeCheck {
  action: BankChangeAction;
  questions: string[];
  category: string;
  moves: { from: string; to: string }[];
  deletes: string[];
  refusals: string[];
  notes: string[];
  moved: Record<string, string>;   // question path -> its new path
}
export interface BankChangeDone { branch: string; url: string; merged: boolean; problem: string; moved: Record<string, string> }

export const bankAdminApi = {
  check: (bank: string, action: BankChangeAction, paths: string[], category = "") =>
    call<BankChangeCheck>("POST", `/api/banks/${encodeURIComponent(bank)}/manage/check`, { action, paths, category }),
  apply: (bank: string, action: BankChangeAction, paths: string[], category = "", tags?: BankChangeTags) =>
    call<BankChangeDone>("POST", `/api/banks/${encodeURIComponent(bank)}/manage/apply`, { action, paths, category, ...tags }),
  /* What was taken out of the bank and can come back, the last first. */
  deleted: (bank: string) => call<{ questions: DeletedQuestion[] }>("GET", `/api/banks/${encodeURIComponent(bank)}/manage/deleted`),
};
