/*
 * The editor's page while an assistant writes the question at once (Quick), from New question or from a word in the
 * chat: work/LiveBoard.tsx fills it in. The draft saved, the page becomes that question's editor (shell/agentNavigation.ts).
 * Stopped, or opened when nothing is being written: what to do next.
 */
import { useEffect } from "react";
import { useParams } from "react-router";
import { useNow, useServerOffset } from "../chat/clock";
import { clock } from "../chat/transcript";
import { useChat, useScreen } from "../chat/useChat";
import { BackLink, Badge, Button, EmptyState } from "../components/ui";
import { APP_NAME } from "../shell/appName";
import { hrefFor } from "../shell/pages";
import { doingNow, LiveBoard } from "../work/LiveBoard";
import { useWork } from "../work/liveWorkState";

export function WritingPage() {
  const bank = useParams().bank ?? "";
  const { sitting, ready } = useChat();
  const work = useWork(sitting);
  const busy = sitting?.state?.state === "working" || !ready || (!!sitting && !sitting.state);
  const passing = useNow(!!work) + useServerOffset(sitting?.state ?? null);
  const began = work?.since ? Date.parse(work.since) : NaN;
  useScreen({ page: "editor", bank_name: bank });
  useEffect(() => { document.title = `Writing a question · ${APP_NAME}`; }, []);
  if (!work || !sitting) {
    return (
      <div className="page">
        <BackLink to={hrefFor("questions", { bank })} label="Questions" />
        {busy ? <p className="row-s muted" role="status"><span className="spinner" aria-hidden="true" />Getting ready to write it: the assistant is reading what you asked…</p>
          : <EmptyState title="Nothing is being written now." text="If a question was, the chat says how it ended, and any draft it left is in In progress."
            actions={<><Button kind="primary" to={hrefFor("new_question", { bank })}>New question</Button><Button to={hrefFor("drafts", { bank })}>In progress</Button></>} />}
      </div>
    );
  }
  return (
    <div className="page editor-page">
      <div className="editor-head">
        <div className="editor-head__row">
          <div className="row">
            <BackLink to={hrefFor("questions", { bank })} label="Questions" />
            <h1 className="t-h2">{work.title.replace(/…$/, "") || "Writing the question"}</h1>
            <Badge tone={work.passed !== null ? "success" : "draft"}>{work.passed !== null ? "It works in STACK" : "Being written"}</Badge>
          </div>
          <span className="muted small"><span role="status">{doingNow(work)}</span>
            {Number.isFinite(began) ? <> · <span className="run-pill__time">{clock((passing - began) / 1000)}</span>{work.passed === null ? ", usually two to four minutes" : ". Add to bank and Download for Moodle are here as soon as they're done"}</> : null}</span>
        </div>
      </div>
      <LiveBoard sitting={sitting} work={work} />
    </div>
  );
}
