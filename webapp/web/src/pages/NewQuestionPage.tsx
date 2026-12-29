/*
 * + New question: say what you want, and how it should work.
 *
 *   /banks/<bank>/new                  (?way=several, ?way=document, ?way=write open it that way; ?describe= fills the box)
 *   /banks/<bank>/new?change=<path>    Change with the AI: the same page, for a question in the bank
 *
 * With the AI there is one box, one choice and one button (Michele, 2026-12-29: "the UI is getting crowded"; the page
 * had three cards, three buttons and a paragraph on each):
 *
 * - How should it work (components/Modes.tsx): Lightning, Deep, Small steps, or another pipeline. Not Analyze, which
 *   makes no question.
 * - Lightning: the Guide writes it at once (agents/guide_work.py), several in one draft (agents/several_now.py).
 * - Any other way: planned, built and tried by the practice students. "Show me the plan first" agrees the plan with the
 *   Planner before anything is written; without it, straight to the finished question (go_on, agents/batch.py).
 *   Several: the description becomes an issue, run as a batch, and the Coordinator agrees the list first.
 * - A change (?change=): the same choice; a fresh draft of that question, no issue filed (POST /api/new-question's
 *   change_path).
 * - From a document (components/FromDocument.tsx): an exercise sheet or a chapter, its questions listed to choose from.
 * - Write it myself: a blank form shaped like Moodle's (the editor, /new/write). Nothing is saved until Save draft; no
 *   AI key needed, nothing charged.
 *
 * The category starts as the last one used for a new question in this bank, else the top
 * (work/newCategory.ts; both roads, and the issue's Start dialog too).
 *
 * The road picked at first (docs/ui_restructure.md 8.6): ?way= when the address says it; else
 * Write it myself when no AI key is set up (the AI road then says why it can't start, and where
 * to add a key on the desktop; the server checks the key too); else the road this browser picked
 * last time, and the AI road the first time (Michele, 2026-10-31: a tester who never uses the AI
 * found the AI road picked for them on every visit).
 *
 * The description can carry images (a photo of a paper exercise, a screenshot): each is
 * read into text when attached (chat/attachments.tsx), and only that text goes to the
 * Planner. Your materials are one click away (the head) and in the box's book menu.
 *
 * Starting joins the tab's chat: a chat that only waits for you ends (the page says so first,
 * in one line); one whose assistant is still working must be stopped or waited for first.
 */
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router";
import { api, ApiError, batchApi, workApi } from "../api";
import { markOverviewSeen } from "../shell/Overview";
import { editHref, useBankQuestions } from "../bankData";
import { BringInButton } from "../work/BringIn";
import { useAiReady } from "../chat/aiParts";
import { AttachButton, AttachmentList, isMoodleFile, MaterialPicker, pasteAndDrop, useAttachments } from "../chat/attachments";
import { isLive } from "../chat/conversation";
import { nameFromPath, talkingTo } from "../chat/transcript";
import { useCompose } from "../chat/chatWindow";
import { useChat, useScreen } from "../chat/useChat";
import { FromDocument } from "../components/FromDocument";
import { ANALYZE, LIGHTNING, ModePicker, useMode } from "../components/Modes";
import { NextSteps } from "../components/NextSteps";
import { BackLink, Button, ErrorCard } from "../components/ui";
import { useDesktopSettings } from "../settings/parts";
import { hrefFor } from "../shell/pages";
import { lastNewCategory, rememberNewCategory } from "../work/newCategory";
import { forgetBankWork } from "../work/workData";
import { APP_NAME } from "../shell/appName";

type RoadChoice = "ai" | "several" | "document" | "write";

const NAMES: Record<string, string> = { planner: "Planner", concierge: "Guide", orchestrator: "Coordinator" };

/* The road this browser picked last time on + New question: it is picked again on the next visit. */
const LAST_ROAD = "stack-authoring.new-question-road";
const PLAN_FIRST = "stack-authoring.plan-first";

export function NewQuestionPage() {
  const bank = useParams().bank ?? "";
  const navigate = useNavigate();
  const [search] = useSearchParams();
  const { listing } = useBankQuestions(bank);
  // The new sitting joins the tab's chat. While the chat's assistant is still working the server
  // refuses, in words (shown below); one waiting for you is stopped, and the new one follows it.
  const chat = useChat();
  const compose = useCompose();
  useScreen({ page: "new", bank_name: bank });
  const aiReady = useAiReady();
  const desktop = useDesktopSettings().available === true;
  // Change with the AI: the question in the bank it changes.
  const changePath = search.get("change");
  const changing = changePath ? listing?.questions.find((q) => q.path === changePath) ?? null : null;
  const asked = search.get("way");
  const [picked, setPickedNow] = useState<RoadChoice | null>(ROADS.find((r) => r === asked) ?? null);
  const setPicked = (choice: RoadChoice) => { setPickedNow(choice); localStorage.setItem(LAST_ROAD, choice === "write" ? choice : "ai"); };
  const remembered = localStorage.getItem(LAST_ROAD);
  // Until the person picks: the AI road with a key, by hand without one (and while it isn't known yet, the AI).
  const road: RoadChoice = changePath ? "ai" : picked ?? (aiReady === false || remembered === "write" ? "write" : "ai");
  const [description, setDescription] = useState(search.get("describe") ?? ""); // the words of a question to plan, from the chat
  const [name, setName] = useState("");
  const [pickedCategory, setCategory] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [mode] = useMode(ANALYZE);
  const atOnce = mode === LIGHTNING;
  // The plan is agreed first, unless the person said to go straight to the question the last time.
  const [planFirst, setPlanFirstNow] = useState(localStorage.getItem(PLAN_FIRST) !== "no");
  const setPlanFirst = (on: boolean) => { setPlanFirstNow(on); localStorage.setItem(PLAN_FIRST, on ? "yes" : "no"); };
  // "Make questions from this" on the Materials page arrives with ?material=<name>.
  const fromMaterial = search.get("material");
  const attachments = useAttachments(fromMaterial ? [fromMaterial] : [], bank);
  const dropZone = pasteAndDrop(attachments);
  // A question written elsewhere is the Guide's to put right (agents/guide_work.py): the Planner can't open the
  // file, and made up another question (blind test, 2026-12-28).
  const moodleFile = !changePath && road === "ai" && attachments.images.some(isMoodleFile);
  const title = changePath ? "Change with the AI" : "New question";
  useEffect(() => { document.title = `${title} · ${APP_NAME}`; }, [title]);

  // The bank's categories, as its questions name them ("algebra / linear").
  const categories = useMemo(() => [...new Set((listing?.questions ?? []).map((q) => q.category).filter(Boolean))].sort(), [listing]);
  // Until the person picks one: the category of the last new question started in this bank (walk V37).
  const category = pickedCategory ?? lastNewCategory(bank, categories);

  // The tab's chat, if something in it is going on: a Guide waiting for you ends; anything else goes
  // on in its own chat, and this question gets a new one (chat.forNewWork, issue #38).
  const chatState = chat.sitting?.state ?? null;
  const chatLive = isLive(chatState);
  const guideWaits = chatLive && chatState!.state === "waiting_for_user" && talkingTo(chatState) === "concierge";
  const chatWith = NAMES[talkingTo(chatState)] ?? "assistant";

  /* `goOn`: straight to the finished question; false: the plan is agreed first. */
  const startWriting = (goOn: boolean) => {
    setBusy(true);
    setFailure(null);
    // The new sitting joins the tab's chat (made now, free, if there is none yet).
    chat.forNewWork().then((conversationId) => api.newQuestion(bank, changePath ? "" : category, description, attachments.images,
      attachments.materials, conversationId, changePath, goOn, mode))
      .then((s) => {
        if (!changePath) rememberNewCategory(bank, category);
        chat.adopt(s.id);
        navigate(hrefFor("conversation", { bank, sitting: s.id }));
      }, (e) => { setFailure(e instanceof ApiError ? e : new ApiError(0, String(e))); setBusy(false); });
  };
  /* At once: the Guide writes or changes it itself, checked by STACK, with no practice
     students (agents/guide_work.py). Its page opens by itself when the draft is there. */
  const startQuick = async () => {
    markOverviewSeen();  // it opened over the question being written, on the way through Questions (live try, 2026-12-28)
    setBusy(true);
    setFailure(null);
    const words = description.trim();
    const title = changing?.title || (changePath ? nameFromPath(changePath) : "");
    const said = changePath ? `Change “${title}” now (${changePath}): ${words}`
      : moodleFile ? `Check the question in this file and put it right${category ? `, in the category “${category}”` : ""}.${words ? ` ${words}` : ""}`
      : road === "several" ? `Write these questions now, all together: ${words}`
      : `Write this question now${category ? `, in the category “${category}”` : ""}: ${words}`;
    await chat.forNewWork();
    if (chatLive && talkingTo(chatState) !== "concierge") chat.startNew();
    const refused = await chat.send(said, attachments.images, attachments.materials, LIGHTNING);
    setBusy(false);
    if (refused) { setFailure(new ApiError(0, refused)); return; }
    if (!changePath) rememberNewCategory(bank, category);
    navigate(changePath ? hrefFor("question", { bank, path: changePath }) : hrefFor("questions", { bank }));
    compose("its conversation");
  };
  const startSeveral = async () => {
    setBusy(true);
    setFailure(null);
    // The issue holds the set as it was described; the Coordinator reads it when it opens (agents/orchestrator.py).
    const words = description.trim();
    const read = attachments.images.map((image) => image.text.trim()).filter(Boolean);
    let number: number;
    try {
      ({ number } = await workApi.newRequest(bank, setTitle(words || read[0] || attachments.materials[0] || ""),
        [words, ...read, attachments.materials.length ? `From: ${attachments.materials.join(", ")}` : ""].filter(Boolean).join("\n\n")));
      await batchApi.make(bank, number, mode);
    } catch (e) {
      setFailure(e instanceof ApiError ? e : new ApiError(0, String(e)));
      setBusy(false);
      return;
    }
    forgetBankWork(bank);
    // From here the batch's page says what is wrong and offers it again (Choose documents, Talk to the Coordinator).
    if (attachments.materials.length) await batchApi.setSources(bank, number, attachments.materials).catch(() => undefined);
    await chat.forNewWork().then((id) => batchApi.talk(bank, number, id)).then((st) => chat.adopt(st.id)).catch(() => undefined);
    navigate(hrefFor("batch", { bank, number }));
  };
  /* The page's one button: what it starts is the way picked above it. */
  const start = () => {
    if (atOnce || moodleFile) void startQuick();
    else if (road === "several") void startSeveral();
    else startWriting(!planFirst);
  };
  const openForm = () => {
    rememberNewCategory(bank, category);
    const q = new URLSearchParams();
    if (category) q.set("cat", category);
    if (name.trim()) q.set("name", name.trim());
    navigate(`${hrefFor("blank_question", { bank })}${q.size ? `?${q}` : ""}`);
  };
  const startWhy = aiReady === false ? (changePath ? "Changing it with the AI needs an AI key" : "Writing with the AI needs an AI key")
    : attachments.reading ? "Wait until the image is read"
        : !description.trim() && !attachments.images.length && !attachments.materials.length
          ? (changePath ? "Say what should change first" : road === "several" ? "Describe the questions first, or attach the exercises" : "Describe the question first, or attach a photo of the exercise") : undefined;

  // The steps in the head: your materials; without a key, where to add one (on the desktop).
  const head = changePath ? (aiReady === false ? "change_no_key" : "change") : aiReady === false ? "no_key" : "choose";
  const steps = (
    <NextSteps page="new_question" state={head} params={{ bank, path: changePath ?? undefined }}
      on={{ add_ai_key: desktop ? undefined : false, edit: changePath ? editHref(bank, changePath) : false }} />
  );

  // The line that says what starting does to the chat, when something in it is going on.
  const chatLine = !chatLive ? null
    : guideWaits ? `Starting here ends your chat with the ${chatWith}.`
      : "Your other question goes on in its own chat (it's in the top bar); this one starts in a new chat.";

  if (changePath && listing && !changing) {
    return (
      <div className="page page--narrow stack-l">
        <BackLink to={hrefFor("questions", { bank })} label="Questions" />
        <ErrorCard title="That question isn't in your bank." safe={<>There is nothing to change: “{nameFromPath(changePath)}” isn't in {bank}. Nothing was started.</>}
          actions={<Button to={hrefFor("new_question", { bank })}>New question</Button>} />
      </div>
    );
  }

  const withAI = road !== "write";
  return (
    <div className="page page--narrow stack-l">
      <BackLink to={changePath ? hrefFor("question", { bank, path: changePath }) : hrefFor("questions", { bank })}
        label={changePath ? "Question" : "Questions"} />
      <div className="stack-s">
        <h1 className="t-h1">{title}</h1>
        {changing ? <p className="muted">{changing.title || nameFromPath(changing.path)}</p> : null}
      </div>
      {steps}
      {changePath ? null : (
        <div className="spread">
          <div className="modes__row" role="radiogroup" aria-label="What do you want to do?">
            <Road id="ai" current={road} onPick={setPicked}>One question</Road>
            <Road id="several" current={road} onPick={setPicked}>Several together</Road>
            <Road id="document" current={road} onPick={setPicked}>From a document</Road>
            <Road id="write" current={road} onPick={setPicked}>Write it myself</Road>
          </div>
          <BringInButton bank={bank} size="sm" categories={categories} />
        </div>
      )}
      {road === "document" ? <FromDocument bank={bank} material={fromMaterial} aiReady={aiReady} /> : <>
      <section className="card card--pad-l stack-l" aria-label={withAI ? (changePath ? "What should change" : "Describe it") : "Start from"}>
        {withAI ? (
          <div className="field">
            <label className="label" htmlFor="describe">{changePath ? "What should change?" : road === "several" ? "Which questions do you want?" : "What question do you want?"}</label>
            <p className="hint">{changePath
              ? "Say it the way you'd tell a colleague."
              : road === "several" ? "The topic, how many, the level, and anything they should share. A list, a sheet of exercises or a photo of one works too."
              : "Say it the way you'd tell a colleague, or attach a photo or PDF of an exercise, or a question from Moodle or an AI chat (.xml). What you leave out, the AI decides and tells you."}</p>
            <div onDragOver={dropZone.onDragOver} onDrop={dropZone.onDrop}>
              <textarea id="describe" className="textarea" rows={4} value={description} onChange={(e) => setDescription(e.target.value)}
                onPaste={dropZone.onPaste} placeholder={changePath ? "For example: the expanded form shouldn't get the mark; it must be factorised."
                  : road === "several" ? "For example: five questions on parabolas for first-year students: vertex, factorising, number of solutions, a graph and a word problem. Short feedback."
                  : "For example: students factorise a monic quadratic with two random whole-number roots…"} />
            </div>
            <div className="row-s"><AttachButton attachments={attachments} disabled={busy} /><MaterialPicker bank={bank} attachments={attachments} /><span className="small muted">Attach a photo, a PDF or Word file, or a Moodle .xml file, or drop one in the box.</span></div>
            <AttachmentList attachments={attachments} />
          </div>
        ) : (
          <div className="field">
            <label className="label" htmlFor="new-name">Question name</label>
            <p className="hint">Its name in your bank and in Moodle. Optional: you can change it later.</p>
            <input id="new-name" className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="Factorise a monic quadratic" />
          </div>
        )}
        {changePath || road === "several" ? null : (
          <div className="field">
            <label className="label" htmlFor="new-cat">Where it goes in your bank</label>
            <select id="new-cat" className="select" value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="">The top of the bank (no category)</option>
              {categories.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
        )}
        {withAI && !moodleFile ? (
          <div className="field">
            <span className="label" aria-hidden="true">How should it work?</span>
            <ModePicker without={ANALYZE} />
            {atOnce || road === "several" ? null : (
              <label className="row-s"><input type="checkbox" checked={planFirst} onChange={(e) => setPlanFirst(e.target.checked)} />
                <span>Show me the plan first, and wait for me</span></label>
            )}
          </div>
        ) : null}
      </section>
      {failure ? (
        <ErrorCard title={changePath ? "We couldn't start the change." : "We couldn't start the new question."}
          safe={<>{failure.detail} {/nothing was (started|created)/i.test(failure.detail) ? "" : "Nothing was created and nothing was charged. "}What you wrote is still here.</>} />
      ) : null}
      {withAI ? (
        <div className="spread">
          <div className="stack-s">
            <p className="muted small" role={busy ? "status" : undefined}>
              {busy ? "Starting…"
                : moodleFile ? "STACK checks the question in the file, and the AI puts right what stops it: about a minute."
                : road === "several" && !atOnce ? "The Coordinator proposes the list first. It makes an issue for the set in your bank."
                : changePath ? "Your bank keeps its version until you add the new one."
                : "Nothing goes into your bank until you add it."}
            </p>
            {chatLine ? <p className="small" role="note">{chatLine}</p> : null}
          </div>
          <Button kind={aiReady === false && !changePath ? "secondary" : "primary"} disabled={!!startWhy} reason={startWhy}
            loading={busy} loadingLabel="Starting…" icon={atOnce && !moodleFile ? "bolt" : undefined} onClick={start}>
            {moodleFile ? "Put it right" : changePath ? "Make the change" : road === "several" ? "Make the questions" : "Make the question"}</Button>
        </div>
      ) : (
        <div className="spread">
          <p className="muted small">Nothing is saved until you press Save draft in the form.</p>
          <Button kind="primary" onClick={openForm}>Open the form</Button>
        </div>
      )}
      </>}
    </div>
  );
}

/* The choices, in the order they are drawn. */
const ROADS: RoadChoice[] = ["ai", "several", "document", "write"];

/* A set's title, from how it was described: its first sentence, cut at a word ("Five questions on parabolas…"). */
function setTitle(text: string): string {
  const first = text.split(/[\n:;.!?]/).map((s) => s.trim()).find(Boolean) ?? "Several questions";
  if (first.length <= 70) return first;
  return `${first.slice(0, 70).replace(/\s+\S*$/, "")}…`;
}

function Road({ id, current, onPick, children }: { id: RoadChoice; current: RoadChoice; onPick: (r: RoadChoice) => void; children: string }) {
  const on = id === current;
  const step = (by: number) => onPick(ROADS[(ROADS.indexOf(id) + by + ROADS.length) % ROADS.length]);
  return (
    <button type="button" className="mode" role="radio" aria-checked={on} tabIndex={on ? 0 : -1} onClick={() => onPick(id)}
      onKeyDown={(e) => { if (["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key)) { e.preventDefault(); step(e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : -1); } }}>
      {children}
    </button>
  );
}
