/*
 * The Overview's box: say what you want in your own words, pick how it should work, and it starts. The words come first
 * since 2026-12-29: "choosing among four names before I had typed anything" was what a judge of simplicity thought about most.
 *
 * A newcomer's first screen was a dashboard: figures, settings, a calendar, and nothing that said
 * how to start (2026-12-28). What is typed here is the first message of the chat beside the page, so
 * there is one way of asking, not two; the mode picked goes with it (components/Modes.tsx). The
 * examples only fill the box; nothing is sent, or billed, before Ask.
 *
 * Analyze was a way of working here until 2026-12-30: it makes no question, and is now a button in the page's head
 * (work/Analyze.tsx). The other ways to make questions are the three cards under the box (components/NewRoads.tsx).
 */
import { useTyped } from "../shell/useTyped";
import { useRef, useState } from "react";
import { Link } from "react-router";
import type { QuestionItem } from "../api";
import { AttachButton, AttachmentList, pasteAndDrop, useAttachments } from "../chat/attachments";
import { EmptyAccount } from "../chat/aiParts";
import { useThisIsTheAskBox } from "../chat/askBoxShown";
import { Monogram, NAMES } from "../chat/ChatPanel";
import { talkingTo, type Who } from "../chat/transcript";
import { useChatWindow, useCompose } from "../chat/chatWindow";
import { useChat } from "../chat/useChat";
import { hrefFor } from "../shell/pages";
import { ANALYZE, LIGHTNING, ModePicker, PlanFirst, useMode, usePlanFirst } from "./Modes";
import { ModelLine } from "./ModelChoice";
import { AnalyzeChoice } from "../work/Analyze";
import { Button } from "./ui";

/* What the button says, and what it writes in the box. */
const EXAMPLES = [
  ["one question", "Write a question on the derivative of a product, with random numbers"],
  ["multiple choice", "Write a multiple-choice question on the domain of a function, with a reason for each wrong choice"],
  ["three, easy to hard", "Make three short questions on fractions, from easy to hard"],
  ["what is missing here", "What is in this bank, and what is missing?"],
];

/*
 * The box and the chat beside the pages are one conversation with one assistant, the Guide, and now say so: with the chat open the
 * box steps aside, without it the chat's rail does (Michele, 2026-12-31: "it isn't clear what the difference is between the two").
 * With another assistant in the chat (a Planner, a batch's Coordinator) the box stays: what is asked in it goes in a new chat.
 */
export function AskBox({ bank }: { bank: string }) {
  const chat = useChat();
  const away = !!useChatWindow();
  const compose = useCompose();
  if (!otherAtWork(chat) && (away || (chat.panelOpen && !chat.railed))) {
    return (
      <section className="ask-box ask-box--aside card" aria-label="What would you like to do?">
        <p className="row-s"><Monogram who="concierge" /><span>{away ? "The Guide is in its own window: say there what you would like to do." : "The Guide is open on the right: say there what you would like to do."}</span></p>
        <Button kind="primary" size="sm" icon="chat" onClick={() => compose("its conversation")}>Write to the Guide</Button>
      </section>
    );
  }
  return <AskCard bank={bank} />;
}

/* The assistant the chat is with, when it is at work and isn't the Guide. */
function otherAtWork(chat: ReturnType<typeof useChat>): Who | null {
  const who = chat.live ? talkingTo(chat.sitting?.state ?? null) : "concierge";
  return who === "concierge" ? null : who;
}

function AskCard({ bank }: { bank: string }) {
  useThisIsTheAskBox();
  const chat = useChat();
  const compose = useCompose();
  const other = otherAtWork(chat);
  return (
    <section className="ask-box card" aria-label="What would you like to do?">
      <div className="spread">
        <div className="row-s"><Monogram who="concierge" /><h2 className="t-h2">What would you like to do?</h2></div>
        {chat.conversation?.sittings.length && !other ? <Button kind="quiet" size="sm" icon="chat" onClick={() => compose("its conversation")}>Your last conversation</Button> : null}
      </div>
      <p className="small muted">{other ? `The Guide does it, in a new chat. The ${NAMES[other]} goes on with what it is doing: find it in the bar at the top.`
        : "The Guide does it, or starts who does. On every other page it is at the right edge: Ask the Guide."}</p>
      <Ask bank={bank} />
    </section>
  );
}

/* Said with the wish, in the person's own message, so the Guide passes it on and the Planner waits. */
const PLAN_WORDS = "If you write or change a question: show me the plan first, and wait for my yes.";

/* Without an AI key: what works all the same, and what a key would add. The Overview offered neither, so whoever came
   with their Moodle questions and no key found figures and no next step (2026-12-29). */
export function CheckBox({ bank, questions }: { bank: string; questions: QuestionItem[] }) {
  return (
    <section className="ask-box card" aria-label="Are they all right?">
      <h2 className="t-h2">Are they all right?</h2>
      <p className="small muted">STACK types the model answers and the usual slips into each question, and a report says what to fix. Free, with no AI.</p>
      <AnalyzeChoice bank={bank} questions={questions} free />
      <p className="small">With <Link to={hrefFor("settings", { section: "keys" })}>an AI key</Link> you also say here what you want, in your own words, and the question is written. Or <Link to={hrefFor("new_question", { bank }, { way: "write" })}>write one yourself</Link>, from a text and its right answer.</p>
    </section>
  );
}

function Ask({ bank }: { bank: string }) {
  const chat = useChat();
  const compose = useCompose();
  const [mode] = useMode(ANALYZE);
  const [planFirst, setPlanFirst] = usePlanFirst();
  const [text, setText] = useTyped(`ask|${bank}`);
  const [sending, setSending] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  // A sheet or a photo goes with the wish, as in the chat (2026-12-29): the first box anybody sees took words only.
  const attachments = useAttachments([], bank);
  const attached = attachments.images.length + attachments.materials.length > 0;

  const plans = mode !== LIGHTNING;

  const ask = async () => {
    const said = text.trim();
    if ((!said && !attached) || sending || attachments.reading) return;
    // A conversation another assistant is in (a Planner's, a batch's) goes on by itself, in the top
    // bar's list: a new wish typed here is never read as an answer to it.
    if (otherAtWork(chat)) chat.startNew();
    setSending(true);
    const refused = await chat.send(plans && planFirst ? `${said}\n\n${PLAN_WORDS}`.trim() : said, attachments.images, attachments.materials);
    setSending(false);
    setProblem(refused);
    if (refused) return;
    setText("");
    attachments.clear();
    compose("its conversation");
  };

  return (
    <form className="stack-s" onSubmit={(e) => { e.preventDefault(); void ask(); }} {...pasteAndDrop(attachments)}>
      <EmptyAccount bank={bank} />
      <div className="ask-box__row">
        <textarea id="ask-box" aria-label="Say it in your own words" ref={box} className="textarea" rows={2} value={text}
          placeholder="Describe a question you need, or several, ask anything about your bank, or drop an exercise sheet here"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void ask(); } }} />
        <AttachButton attachments={attachments} disabled={sending} />
        <Button kind="primary" loading={sending} disabled={(!text.trim() && !attached) || attachments.reading} onClick={() => { void ask(); }}>Ask</Button>
      </div>
      <ModePicker without={ANALYZE} />
      <ModelLine mode={mode} />
      {plans ? <PlanFirst on={planFirst} onChange={setPlanFirst} /> : null}
      <AttachmentList attachments={attachments} />
      <div className="ask-box__examples small">
        <span className="muted">Try:</span>
        {EXAMPLES.map(([name, words]) => (
          <button type="button" className="ask-box__example" key={name} title={words}
            onClick={() => { setText(words); box.current?.focus(); }}>{name}</button>
        ))}
      </div>
      {problem ? <p className="ask-box__problem small" role="alert">{problem}</p> : null}
    </form>
  );
}
