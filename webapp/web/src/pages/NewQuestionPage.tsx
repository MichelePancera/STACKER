/*
 * + New question: two roads, both first-class (plan 3.3; mockup screens/ai.js, "new").
 *
 *   /banks/<bank>/new                  pick a road (?way=ai, ?way=several or ?way=write picks it for you)
 *   /banks/<bank>/new?change=<path>    Change with the AI: the same road, for a question in the bank
 *
 * - Write it myself: a blank form shaped like Moodle's (the editor, /new/write). Nothing
 *   is saved until Save draft; no AI key needed, nothing charged.
 * - With the AI: the description and the category, then Make the question: the draft is made in
 *   your bank, planned, built and tried by the practice students with nobody asked anything, and
 *   its page shows the finished question (go_on, agents/batch.py). Show me the plan first agrees
 *   the plan with the Planner before anything is written. Michele, 2026-12-28: a question described
 *   in full opened on "is that the right topic?".
 * - Several together, Lightning: the Guide writes them all at once into one draft (agents/several_now.py).
 * - Several together (?way=several; Michele, 2026-12-28: a newcomer started five questions one by one, each
 *   with its own chat): the description of the set becomes an issue, run as a batch, and the Coordinator
 *   opens beside it to agree the list. No question is written before Start there.
 * - Change with the AI (?change=): what should change, then Make the change: a fresh draft of
 *   that question, no issue filed (POST /api/new-question's change_path). Only with the AI.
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
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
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
import { NextSteps } from "../components/NextSteps";
import { BackLink, Button, ErrorCard } from "../components/ui";
import { useDesktopSettings } from "../settings/parts";
import { hrefFor } from "../shell/pages";
import { lastNewCategory, rememberNewCategory } from "../work/newCategory";
import { forgetBankWork } from "../work/workData";
import { APP_NAME } from "../shell/appName";

type RoadChoice = "ai" | "several" | "write";

const NAMES: Record<string, string> = { planner: "Planner", concierge: "Guide", orchestrator: "Coordinator" };

/* The road this browser picked last time on + New question: it is picked again on the next visit. */
const LAST_ROAD = "stack-authoring.new-question-road";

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
  const [picked, setPickedNow] = useState<RoadChoice | null>(asked === "ai" || asked === "several" || asked === "write" ? asked : null);
  const setPicked = (choice: RoadChoice) => { setPickedNow(choice); localStorage.setItem(LAST_ROAD, choice === "several" ? "ai" : choice); };
  const remembered = localStorage.getItem(LAST_ROAD);
  // Until the person picks: the AI road with a key, by hand without one (and while it isn't known yet, the AI).
  const road: RoadChoice = changePath ? "ai" : picked ?? (aiReady === false || remembered === "write" ? "write" : "ai");
  const [description, setDescription] = useState(search.get("describe") ?? ""); // the words of a question to plan, from the chat
  const [name, setName] = useState("");
  const [pickedCategory, setCategory] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<ApiError | null>(null);
  // Another way of working than ours is named where it will be used: a tester who had just chosen Ben Davies's saw no sign of it here (2026-12-28).
  const [way, setWay] = useState("");
  useEffect(() => { api.agents().then((a) => setWay(a.pipeline.name === "standard" ? "" : a.pipeline.title), () => undefined); }, []);
  // "Make a question from this" on the Materials page arrives with ?material=<name>.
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
      attachments.materials, conversationId, changePath, goOn))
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
    const refused = await chat.send(said, attachments.images, attachments.materials);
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
      await batchApi.make(bank, number);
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
        <div className="choice-cards" role="radiogroup" aria-label="How do you want to write it?">
          <RoadCard id="ai" current={road} onPick={setPicked} title="With the AI"
            text={aiReady === false ? "Needs an AI key, which isn't set up here yet. Describe it; the AI writes and tests it."
              : "Describe it in your own words; the AI writes and tests it."} />
          <RoadCard id="several" current={road} onPick={setPicked} title="Several together"
            text="Describe a set, or attach an exercise sheet: at once, or with a list you agree first." />
          <RoadCard id="write" current={road} onPick={setPicked} title="Write it myself"
            text="A form like Moodle's, with a live preview. Nothing charged." />
        </div>
      )}
      {changePath ? null : <div className="row-s"><span className="small muted">Have it in Moodle already?</span><BringInButton bank={bank} categories={categories} /></div>}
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
      </section>
      {failure ? (
        <ErrorCard title={changePath ? "We couldn't start the change." : "We couldn't start the new question."}
          safe={<>{failure.detail} {/nothing was (started|created)/i.test(failure.detail) ? "" : "Nothing was created and nothing was charged. "}What you wrote is still here.</>} />
      ) : null}
      {withAI ? (
        <div className="spread">
          <div className="stack-s">
            <p className="muted small" role={busy ? "status" : undefined}>
              {busy ? (changePath ? "Starting…"
                : road === "several" ? "Starting: the set gets its page, then the Coordinator reads your description."
                : "Starting: its draft is made first.")
                : road === "several" ? "Lightning: up to 8 questions in two or three minutes, in one draft, checked by STACK; practice students try them while you look. Agree the list first: the Coordinator proposes it, then each question is planned, tried and mended; it makes an issue for the set in your bank."
                : moodleFile ? "STACK checks the question in the file, and the AI puts right what stops it: about a minute. It goes into your bank only when you add it."
                : changePath ? "Make the change: about a minute, checked by STACK. Change and test it: 3 to 10 minutes, tried by practice students too. Your bank keeps its version until you add the new one."
                  : "Lightning: 1 to 4 minutes, no plan, checked by STACK; practice students try it while you look. Make the question: 3 to 10 minutes, planned, tried and mended before you see it. It goes into your bank only when you add it."}
            </p>
            {way && !moodleFile ? <p className="small" role="note">Planned and written with <b>{way}</b>, except by Lightning{changePath ? " or Make the change" : ""}. <Link to={hrefFor("pipeline")}>Another way of working</Link></p> : null}
            {chatLine ? <p className="small" role="note">{chatLine}</p> : null}
          </div>
          {/* Without a key the hand road is the filled one; the AI road's button stays, off, with the reason beside it. */}
          <div className="row-s">
            {busy || moodleFile ? null
              : road === "several" ? <Button disabled={!!startWhy} onClick={() => { void startSeveral(); }} title="The Coordinator proposes the list; once you agree, each question is planned, tried by practice students and reviewed">Agree the list first</Button>
              : <>
                <Button kind="quiet" disabled={!!startWhy} onClick={() => startWriting(false)} title="The Planner shows you its plan, and asks what is unclear, before anything is written">Show me the plan first</Button>
                {changePath
                  ? <Button disabled={!!startWhy} onClick={() => startWriting(true)} title="Planned, then tried by practice students and reviewed: 3 to 10 minutes">Change and test it</Button>
                  : <Button icon="bolt" disabled={!!startWhy} onClick={() => { void startQuick(); }} title="One assistant writes it at once and STACK checks it; the practice students try it afterwards">Lightning: 1 to 4 minutes</Button>}
              </>}
            <Button kind={aiReady === false && !changePath ? "secondary" : "primary"} disabled={!!startWhy} reason={startWhy}
              loading={busy} loadingLabel="Starting…" icon={road === "several" ? "bolt" : undefined}
              title={road === "several" ? "One assistant writes them all at once and STACK checks them; the practice students try them afterwards" : undefined}
              onClick={road === "several" || changePath || moodleFile ? () => { void startQuick(); } : () => startWriting(true)}>
              {road === "several" ? "Lightning: two or three minutes" : changePath ? "Make the change" : moodleFile ? "Put it right" : "Make the question"}</Button>
          </div>
        </div>
      ) : (
        <div className="spread">
          <p className="muted small">Nothing is saved until you press Save draft in the form.</p>
          <Button kind="primary" onClick={openForm}>Open the form</Button>
        </div>
      )}
    </div>
  );
}

/* The cards, in the order they are drawn. */
const ROADS: RoadChoice[] = ["ai", "several", "write"];

/* A set's title, from how it was described: its first sentence, cut at a word ("Five questions on parabolas…"). */
function setTitle(text: string): string {
  const first = text.split(/[\n:;.!?]/).map((s) => s.trim()).find(Boolean) ?? "Several questions";
  if (first.length <= 70) return first;
  return `${first.slice(0, 70).replace(/\s+\S*$/, "")}…`;
}

function RoadCard({ id, current, onPick, title, text }: { id: RoadChoice; current: RoadChoice; onPick: (r: RoadChoice) => void; title: string; text: string }) {
  const on = id === current;
  const step = (by: number) => onPick(ROADS[(ROADS.indexOf(id) + by + ROADS.length) % ROADS.length]);
  return (
    <button type="button" className="choice" role="radio" aria-checked={on} tabIndex={on ? 0 : -1} onClick={() => onPick(id)}
      onKeyDown={(e) => { if (["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key)) { e.preventDefault(); step(e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : -1); } }}>
      <span className="choice__title"><span className="radio-dot" aria-hidden="true" />{title}</span>
      <span className="muted small">{text}</span>
    </button>
  );
}
