/*
 * The two dialogs that write to GitHub from To do's issue pages (issue #5; mockup
 * screens/questions.js, "start-working" and "new-request"): New issue, and Start working on
 * this. Each says what will happen on GitHub before the person presses it; nothing is
 * created until they do (standing rule, 2026-09-29).
 */
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router";
import { ApiError, chatApi, workApi, type QuestionItem, type RequestItem } from "../api";
import { categoryOf, editHref, fallbackTitle, fileStem, forgetBankListing, useBankQuestions } from "../bankData";
import { useChat } from "../chat/useChat";
import { useCarryOnWithAI } from "./carryOn";
import { Button, Dialog, ErrorCard, useToast } from "../components/ui";
import { useDesktopSettings } from "../settings/parts";
import { lastNewCategory, rememberNewCategory } from "./newCategory";
import { issueQuestions } from "./todo";
import { forgetBankWork } from "./workData";

/* New issue, or a sub-issue of `parent`: an issue on the bank's GitHub. */
export function NewRequestDialog({ bank, parent, onClose, onMade }:
  { bank: string; parent?: { number: number; title: string }; onClose: () => void; onMade: (n: number) => void }) {
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  // Who it is for (issue #39): optional; the colleagues GitHub lets this bank's issues be assigned to.
  const [forWhom, setForWhom] = useState("");
  const [people, setPeople] = useState<{ people: string[]; me: string }>({ people: [], me: "" });
  useEffect(() => { workApi.people(bank).then(setPeople, () => undefined); }, [bank]);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<ApiError | null>(null);
  const create = () => {
    setBusy(true);
    setProblem(null);
    workApi.newRequest(bank, title, body, parent?.number, forWhom ? [forWhom] : []).then((made) => {
      forgetBankWork(bank);
      onMade(made.number);
    }, (e: ApiError) => { setProblem(e); setBusy(false); });
  };
  return (
    <Dialog title={parent ? "New sub-issue" : "New issue"} onClose={onClose} blocking={busy} foot={
      <>
        <Button kind="quiet" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button kind="primary" onClick={create} loading={busy} loadingLabel="Creating…"
          disabled={!title.trim()} reason={title.trim() ? undefined : "Say what's needed first"}>Create the issue</Button>
      </>
    }>
      <div className="stack">
        {problem ? <ErrorCard title="We couldn't create the issue." safe={<>{problem.detail} What you typed is still here.</>} /> : null}
        <p className="muted small">
          {parent ? <>A part of issue #{parent.number}, “{parent.title}”. </> : null}
          An issue asks for a question. Anyone working on this bank sees it and can pick it up. It is kept on the bank's GitHub.
        </p>
        <div className="field">
          <label className="label" htmlFor="req-title">What's needed, in a line</label>
          <input id="req-title" className="input" value={title} onChange={(e) => setTitle(e.target.value)}
            placeholder={parent ? "Eigenvalues of a 2x2 matrix" : "We need 5 questions on eigenvalues"} />
        </div>
        <div className="field">
          <label className="label" htmlFor="req-body">Details <span className="muted">(optional)</span></label>
          <textarea id="req-body" className="textarea" rows={4} value={body} onChange={(e) => setBody(e.target.value)}
            placeholder="Which unit, what students should practise, anything to avoid…" />
        </div>
        {people.people.length ? (
          <div className="field">
            <label className="label" htmlFor="req-for">For whom <span className="muted">(optional)</span></label>
            <select id="req-for" className="input" value={forWhom} onChange={(e) => setForWhom(e.target.value)}>
              <option value="">Anyone: whoever picks it up</option>
              {people.people.map((login) => (
                <option key={login} value={login}>{login === people.me ? `You (${login})` : login}</option>
              ))}
            </select>
          </div>
        ) : null}
        {/* Here goes the choice of the questions the issue is about (#35, "an issue names its questions";
            work/todo.tsx's issueQuestions): a slot until issues can name them. */}
      </div>
    </Dialog>
  );
}

/* A draft by its question's name, else its file in words. */
function draftName(d: { questions: string[]; titles: Record<string, string> }): string {
  const path = d.questions[0] ?? "";
  return d.titles[path] || fallbackTitle(path);
}

/*
 * A new question's name from its issue (#41): an issue asking for several ("4 derivatives…",
 * "Questions on…", or one with sub-issues) doesn't name one question, and its draft took the
 * issue's title: the reviewer read "4 derivatives no graph next month's test" as four
 * unfinished questions. Then "Question for #N" until its question has a name of its own; a
 * sub-issue's title, or a plain issue's, names it.
 */
export function nameFromIssue(request: { number: number; title: string; parent: unknown; sub_total: number }): string {
  const title = request.title.trim();
  const several = request.sub_total > 0 || /\bquestions\b/i.test(title)
    || /^(\d+|two|three|four|five|six|seven|eight|nine|ten|several|some|a few)\s/i.test(title);
  return request.parent || !several ? title : `Question for #${request.number}`;
}

/*
 * Start working on this (decision 38: the button says it asks for a draft): you're
 * assigned on GitHub, the draft is made (tied to the issue), and you write it with the AI
 * author or by hand. On a new question or one in the bank: the person says which. Nothing is
 * preselected between the two unless the issue names its question (#35, issueQuestions):
 * on 2026-10-30 a fix to an existing question became a new question named after the issue,
 * because "A new question" was the default and the default was taken.
 *
 * With the AI author, the dialog asks the server for an AI key first (ai_ready): without
 * one, the draft would be made on GitHub and only then the Planner refused (build 1, note 6).
 */
export function StartWorkingDialog({ bank, request, onClose }:
  { bank: string; request: RequestItem; onClose: () => void }) {
  const navigate = useNavigate();
  const toast = useToast();
  const { listing } = useBankQuestions(bank);
  const desktop = useDesktopSettings();
  const chat = useChat();
  const questions = useMemo(() => [...(listing?.questions ?? [])].sort((a, b) =>
    (a.title || fallbackTitle(a.path)).localeCompare(b.title || fallbackTitle(b.path))), [listing]);
  const categories = useMemo(() => [...new Set(questions.map((q) => q.category).filter(Boolean))].sort(), [questions]);

  // The question the issue names, when it names one (#35; none today): then, and only then, it is preselected.
  const named = issueQuestions(request)[0] ?? "";
  // The issue's drafts already made (a batch's, a colleague's): carrying one on is the first choice, so a
  // second draft of the same question isn't made by default (team run 3: ben made one; issue #44).
  const madeDrafts = request.drafts.filter((d) => d.questions.length);
  const [draftBranch, setDraftBranch] = useState(madeDrafts[0]?.branch ?? "");
  const draft = madeDrafts.find((d) => d.branch === draftBranch) ?? null;
  const carryOn = useCarryOnWithAI();
  const [chosenWhat, setWhat] = useState<"NEW" | "EDIT" | "DRAFT" | null>(named ? "EDIT" : madeDrafts.length ? "DRAFT" : null);
  // A bank with no question yet has only one choice.
  const what = chosenWhat ?? (listing && !questions.length ? "NEW" : null);
  // A name the issue gives, or none: "Question for #N" became the draft's name before the person could
  // change it (team run 4, cai), so then the box starts empty and Start waits for a name.
  const [name, setName] = useState(() => { const n = nameFromIssue(request); return n.startsWith("Question for #") ? "" : n; });
  // Until the person picks one: the category of the last new question started in this bank (walk V37).
  const [pickedCategory, setCategory] = useState<string | null>(null);
  const category = pickedCategory ?? lastNewCategory(bank, categories);
  const [path, setPath] = useState(named);
  // Adding it finishes the issue when nothing else is planned for it.
  const [closes, setCloses] = useState(!request.drafts.length && !request.sub_total);
  // The AI author needs a key: a key saved in the desktop app's Settings counts at once, else the
  // server's word (GET /api/conversations' ai_ready), asked when the dialog opens.
  const [serverKey, setServerKey] = useState<boolean | null>(null);
  useEffect(() => {
    let live = true;
    // Not answered: taken as there, and the server says so in words if it isn't (shown below).
    chatApi.list().then((r) => { if (live) setServerKey(r.ai_ready); }, () => { if (live) setServerKey(true); });
    return () => { live = false; };
  }, []);
  const desktopKey = desktop.available === true && !!desktop.view?.ai.providers.some((p) => p.saved);
  const keyKnown = desktopKey || serverKey !== null;
  const hasKey = desktopKey || serverKey === true;
  // A chat still working is the server's to refuse, in words (shown below); it is not decided here.
  const aiWhy = keyKnown && !hasKey ? "Needs an AI key: add one in Settings › AI keys, or write it yourself" : "";
  // The person's choice, once made; until then the AI author when it can run. Worked out on
  // every render, not fixed when the dialog opens: the settings may still be loading then
  // (found by the browser test, 2026-10-12: it silently chose "by hand").
  const [chosenRoad, setRoad] = useState<"ai" | "hand" | null>(null);
  const road = aiWhy ? "hand" : chosenRoad ?? "ai";
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<ApiError | null>(null);

  const startWhy = !what ? "Choose a new question or one already in the bank first"
    : what === "DRAFT" && !draft ? "Choose the draft first"
    : what === "NEW" && !name.trim() ? "Give the new question a name first"
      : what === "EDIT" && !path ? "Choose the question first"
        : road === "ai" && aiWhy ? aiWhy
          : road === "ai" && !keyKnown ? "Checking for an AI key…" : undefined;

  const start = async () => {
    setBusy(true);
    setProblem(null);
    try {
      if (!what) return; // the button is off until then
      if (what === "DRAFT") {
        if (!draft) return;
        const path = draft.questions[0];
        if (road === "ai") {
          const refused = await carryOn(bank, draft.branch, path); // joins its batch, if one holds it (agents/work.py)
          if (refused) { setProblem(new ApiError(409, refused)); setBusy(false); }
          return;
        }
        const inBank = questions.some((q) => q.path === path);
        navigate(inBank ? editHref(bank, path) : `/banks/${encodeURIComponent(bank)}/new/write?${new URLSearchParams({ draft: path })}`);
        return;
      }
      const how = what === "NEW" ? { mode: "NEW" as const, category, name: name.trim(), closes } : { mode: "EDIT" as const, path, closes };
      // With the AI author, the chat's conversation goes with the draft's request too: the server refuses a
      // busy chat BEFORE making the draft on GitHub, so a refusal never leaves a draft the page says wasn't made.
      const conversationId = road === "ai" ? await chat.forNewWork() : null;
      const made = await workApi.start(bank, request.number, { ...how, conversation_id: conversationId });
      if (what === "NEW") rememberNewCategory(bank, category);
      forgetBankWork(bank);
      forgetBankListing(bank);
      if (road === "ai") {
        // The sitting joins the tab's chat (made now, free, if there is none yet), or a new one when a
        // Planner is in it: that one goes on, in the top bar's list (issue #38).
        const sitting = await workApi.plan(bank, request.number, made.branch, made.path, conversationId);
        chat.adopt(sitting.id);
        toast(`You're working on issue #${request.number}. A draft was made.`, true);
        navigate(`/banks/${encodeURIComponent(bank)}/ai/${sitting.id}`);
      } else {
        toast(`You're working on issue #${request.number}. A draft was made.`, true);
        if (what === "EDIT") navigate(editHref(bank, made.path));
        else {
          const q = new URLSearchParams({ name: name.trim(), draft: made.path });
          if (category) q.set("cat", category);
          navigate(`/banks/${encodeURIComponent(bank)}/new/write?${q}`);
        }
      }
    } catch (e) {
      setProblem(e instanceof ApiError ? e : new ApiError(0, String(e)));
      setBusy(false);
    }
  };

  return (
    <Dialog title="Start working on this issue?" onClose={onClose} blocking={busy} foot={
      <>
        <span className="muted small grow" role={busy ? "status" : undefined}>{busy ? "Making the draft on GitHub: about 10 to 20 seconds." : ""}</span>
        <Button kind="quiet" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button kind="primary" onClick={start} loading={busy} loadingLabel="Starting…" disabled={!!startWhy} reason={startWhy}>Start working on it</Button>
      </>
    }>
      <div className="stack">
        {problem ? <ErrorCard title="We couldn't make the draft." safe={problem.detail} /> : null}
        <p>{what === "DRAFT"
          ? <>This puts you on the draft already made for issue #{request.number}, so colleagues can see it; no second draft is made. Nothing changes in the bank until it's added.</>
          : <>This marks you as working on issue #{request.number}, so colleagues can see it, and makes a draft for the work. Nothing changes in the bank until it's added.</>}</p>
        <fieldset className="stack-s plain-fieldset">
          <legend className="label">What will you work on?</legend>
          {madeDrafts.length ? (
            <>
              <label className="check"><input type="radio" name="what" checked={what === "DRAFT"} onChange={() => setWhat("DRAFT")} />
                <span><b>{madeDrafts.length === 1 ? "The draft already made for it" : "A draft already made for it"}</b><br />
                  <span className="muted small">{madeDrafts.length === 1
                    ? `${draftName(madeDrafts[0])}${madeDrafts[0].writing ? ` · ${madeDrafts[0].writing}'s assistant is writing it` : ""}`
                    : "Carry one on instead of making another."}</span></span></label>
              {what === "DRAFT" && madeDrafts.length > 1 ? (
                <select className="select indent" aria-label="Which draft" value={draftBranch} onChange={(e) => setDraftBranch(e.target.value)}>
                  {madeDrafts.map((d) => <option key={d.branch} value={d.branch}>{draftName(d)}</option>)}
                </select>
              ) : null}
            </>
          ) : null}
          <label className="check"><input type="radio" name="what" checked={what === "NEW"} onChange={() => setWhat("NEW")} />
            <span><b>A new question</b></span></label>
          {what === "NEW" ? (
            <div className="stack-s indent">
              <div className="field">
                <label className="label" htmlFor="start-name">Its name</label>
                <input id="start-name" className="input" value={name} onChange={(e) => setName(e.target.value)}
                  placeholder="What it asks, e.g. Tangent line from a graph" />
              </div>
              <div className="field">
                <label className="label" htmlFor="start-cat">Category</label>
                <select id="start-cat" className="select" value={category} onChange={(e) => setCategory(e.target.value)}>
                  <option value="">The top of the bank (no category)</option>
                  {categories.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
              </div>
            </div>
          ) : null}
          <label className="check"><input type="radio" name="what" checked={what === "EDIT"} onChange={() => setWhat("EDIT")} disabled={!questions.length} />
            <span><b>A question already in the bank</b></span></label>
          {what === "EDIT" ? <QuestionPicker questions={questions} chosen={path} onChoose={setPath} /> : null}
        </fieldset>
        <label className="check"><input type="checkbox" checked={closes} onChange={(e) => setCloses(e.target.checked)} />
          <span>Adding this to the bank closes the issue<br /><span className="muted small">GitHub then closes issue #{request.number} by itself. Leave it off when more questions are needed for it.</span></span></label>
        <fieldset className="stack-s plain-fieldset">
          <legend className="label">How do you want to write it?</legend>
          <label className="check"><input type="radio" name="road" checked={road === "ai"} onChange={() => setRoad("ai")} disabled={!!aiWhy} />
            <span><b>With the AI author</b><br /><span className="muted small">{aiWhy || "The Planner reads the issue and asks what is unclear. Its replies are the first thing charged."}</span></span></label>
          <label className="check"><input type="radio" name="road" checked={road === "hand"} onChange={() => setRoad("hand")} />
            <span><b>Myself, in the editor</b><br /><span className="muted small">A form shaped like Moodle's, with a live preview. No AI key needed.</span></span></label>
        </fieldset>
      </div>
    </Dialog>
  );
}

/*
 * Which question, among the bank's: found by typing part of its name or its category, each
 * shown with its category (two questions with the same name were told apart only by their
 * file before, on 2026-10-30), and its file name too when even that doesn't tell them apart.
 * The chosen one stays in the list whatever is typed.
 */
function QuestionPicker({ questions, chosen, onChoose }:
  { questions: QuestionItem[]; chosen: string; onChoose: (path: string) => void }) {
  const [find, setFind] = useState("");
  const words = find.trim().toLowerCase();
  const titleOf = (q: QuestionItem) => q.title || fallbackTitle(q.path);
  const shown = questions.filter((q) => !words || q.path === chosen
    || `${titleOf(q)} ${categoryOf(q)}`.toLowerCase().includes(words));
  const sameName = (a: QuestionItem, b: QuestionItem) => titleOf(a) === titleOf(b) && categoryOf(a) === categoryOf(b);
  const twins = new Set(questions.filter((q) => questions.some((o) => o !== q && sameName(o, q))).map((q) => q.path));
  return (
    <fieldset className="stack-s plain-fieldset indent">
      <legend className="label">Which question</legend>
      <input type="search" className="input" aria-label="Find a question by its name or category" value={find}
        placeholder="Find by name or category" onChange={(e) => setFind(e.target.value)} />
      <div className="question-picker">
        {shown.length ? shown.map((q) => (
          <label key={q.path} className="check question-picker__item">
            <input type="radio" name="start-question" checked={chosen === q.path} onChange={() => onChoose(q.path)} />
            <span><b>{titleOf(q)}</b>{" "}<span className="muted small">· {categoryOf(q)}{twins.has(q.path) ? ` · ${fileStem(q.path)}` : ""}
              {q.open_branches.length ? " · a draft is open" : ""}</span></span>
          </label>
        )) : <p className="muted small">No question matches “{find.trim()}”.</p>}
      </div>
    </fieldset>
  );
}
