/*
 * The Overview's box: say what you want in your own words, and the chat does it.
 *
 * A newcomer's first screen was a dashboard: figures, settings, a calendar, and nothing that said
 * how to start (2026-12-28). What is typed here is the first message of the chat beside the page, so
 * there is one way of asking, not two: the Guide writes a question at once, finds one, checks one or
 * explains. The examples only fill the box; nothing is sent, or billed, before Ask.
 */
import { useRef, useState } from "react";
import { Link } from "react-router";
import { useCompose } from "../chat/chatWindow";
import { useChat } from "../chat/useChat";
import { ABOUT_WORDS, hrefFor } from "../shell/pages";
import { Button, Icon } from "./ui";

const EXAMPLES = [
  "Write a question on the derivative of a product, with random numbers",
  "Make three short questions on fractions, from easy to hard",
  "What is in this bank, and what is missing?",
];

export function AskBox({ bank }: { bank: string }) {
  const chat = useChat();
  const compose = useCompose();
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const box = useRef<HTMLTextAreaElement>(null);

  const ask = async () => {
    const said = text.trim();
    if (!said || sending) return;
    // A conversation another assistant is in (a Planner's, a batch's) goes on by itself, in the top
    // bar's list: a new wish typed here is never read as an answer to it.
    const talkingTo = chat.sitting?.state?.talking_to;
    if (chat.live && talkingTo && talkingTo !== "concierge") chat.startNew();
    setSending(true);
    const refused = await chat.send(said);
    setSending(false);
    setProblem(refused);
    if (refused) return;
    setText("");
    compose("its conversation");
  };

  return (
    <form className="ask-box card" aria-label="What would you like to do?" onSubmit={(e) => { e.preventDefault(); void ask(); }}>
      <label className="t-h2" htmlFor="ask-box">What would you like to do?</label>
      <div className="ask-box__row">
        <textarea id="ask-box" ref={box} className="textarea" rows={2} value={text}
          placeholder="Describe a question you need, or ask anything about your bank"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void ask(); } }} />
        <Button kind="primary" loading={sending} disabled={!text.trim()} onClick={() => { void ask(); }}>Ask</Button>
      </div>
      <div className="ask-box__examples small">
        <span className="muted">For example:</span>
        {EXAMPLES.map((example) => (
          <button type="button" className="ask-box__example" key={example}
            onClick={() => { setText(example); box.current?.focus(); }}>{example}</button>
        ))}
      </div>
      <p className="small muted"><Icon name="bolt" /> New questions asked for here are written by <b>Lightning</b>: at once, up to 8 together, with no plan.
        To agree a plan first: <Link to={hrefFor("new_question", { bank })}>{ABOUT_WORDS.first.one}</Link>
        {" · "}<Link to={hrefFor("new_question", { bank }, { way: "several" })}>{ABOUT_WORDS.first.several}</Link></p>
      {problem ? <p className="ask-box__problem small" role="alert">{problem}</p> : null}
    </form>
  );
}
