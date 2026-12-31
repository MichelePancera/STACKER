/*
 * In progress (issue #5; docs/ui_restructure.md 2.4 P9, 4.2, 8.8): unfinished work,
 * by anyone. A place of its own in the top bar (it and Issues were To do's two tabs until 2026-11-09).
 *
 *   /banks/<bank>/drafts
 *
 * In this order:
 *   1. Waiting for you (work/waiting.ts): what needs you and has no row below (a batch, an issue of yours),
 *      one work card each, the first one's step filled. A draft that waits for you is the table's first row
 *      instead, its step filled when there is no card (2026-12-28: it was both a card and a row);
 *   2. the question this tab's chat is writing with the AI, while that work is open (unless
 *      it is already a Waiting line);
 *   3. the bank's batches still going, each a link to its page (Michele, 2026-10-28: there
 *      was no way back to a batch's page by hand once you had left it);
 *   4. the drafts, what waits for you first, then yours (a batch's own are folded under its line). A draft is work that isn't in the bank yet: a question
 *      changed or new, its plan, a quiz, or the bank's rules. Each row says which question or
 *      quiz, the issue it is for, who is working on it and since when, and its own steps in
 *      words: See it (the question's page showing the draft), Add to bank (work/AddToBank.tsx),
 *      Carry on with the AI (a draft with only its plan); a quiz draft: Open the quiz, Add to
 *      bank. After Add to bank, a Next bar says it is in the bank and offers Download for Moodle.
 *      One whose conversation goes on here says where it stands in the batch page's words, and Open it goes there.
 *
 * "Working on it" is GitHub's assignee, else whoever opened the draft: a soft flag. Mark
 * yourself on a draft, or take yourself off, from here.
 */
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { analysisApi, ApiError, documentApi, setApi, workApi, type AnalysisRow, type AtWorkHere, type BatchBrief, type DescriptionCheckAsk, type DocumentRow, type DraftItem, type SetRow } from "../api";
import { draftHref, plural, useBankQuestions } from "../bankData";
import { NextSteps } from "../components/NextSteps";
import { verbLabel } from "../components/nextActions";
import { Badge, Button, ErrorCard, Icon, MenuButton, SkeletonRows } from "../components/ui";
import { BackgroundNotes } from "../work/bankDialogs";
import { DiscardDraftDialog } from "../work/bankDialogs";
import { useBackground } from "../work/deleting";
import { MoodleDownload } from "../moodle/MoodleDownload";
import { useChat, useScreen } from "../chat/useChat";
import { hrefFor } from "../shell/pages";
import { AddToBank } from "../work/AddToBank";
import { DescriptionCheck, descriptionChecksOf } from "../work/DescriptionCheck";
import { useCarryOnWithAI } from "../work/carryOn";
import { OnGitHub, WorkFlag } from "../work/parts";
import { batchOfDraft, draftConfirm, GOING, TodoHead, useBankWorkHere } from "../work/todo";
import { STAGE_TONE } from "../work/batchParts";
import { draftTarget, holdsOf, isYours, nameFromFile, quizDraftHref, quizName, quizOf, sameAsBank, useWaiting, type WorkLine } from "../work/waiting";
import { WorkCard } from "../work/WorkCard";
import { forgetBankWork, requestHref, sinceWords, useDrafts, useRequests } from "../work/workData";
import { APP_NAME } from "../shell/appName";

const ENDED = new Set(["finished", "stopped", "crashed"]);

/* How often where each draft stands is read again: from the server's memory, no GitHub call. */
const HERE_EVERY_MS = 5000;
const A_WEEK = 7 * 24 * 3600 * 1000;

/* What was just added from this page, for its Next bar. */
type Added = { kind: "questions"; paths: string[]; titles: string[]; checks?: DescriptionCheckAsk[] } | { kind: "quiz"; name: string; stem: string };

export function DraftsPage() {
  const bank = useParams().bank ?? "";
  const draftList = useDrafts(bank);
  const { data, error, reload } = draftList;
  // Each issue by its title in the For column (team run 4: two rows' "Issue #6" read as the same link twice).
  const openIssues = useRequests(bank).data?.requests ?? [];
  const issueTitle = (n: number) => openIssues.find((r) => r.number === n)?.title ?? "";
  const { listing } = useBankQuestions(bank);
  const waiting = useWaiting(bank);
  const { batches: allBatches, here, changing } = useBankWorkHere(bank, HERE_EVERY_MS);
  const batches = (allBatches ?? []).filter((b) => GOING.has(b.state));
  // The sets of questions made together (pages/SetPage.tsx): their draft leads back to their page, and one with no draft yet has a line.
  const [sets, setSets] = useState<SetRow[]>([]);
  useEffect(() => { setApi.list(bank).then((r) => setSets(r.sets), () => setSets([])); }, [bank]);
  // The questions being made from a document (pages/DocumentPage.tsx) have no draft until the first is written, and "Nothing in
  // progress" read as lost work: a tester made them twice (T15, 2026-12-30).
  const [documents, setDocuments] = useState<DocumentRow[]>([]);
  useEffect(() => {
    const read = () => documentApi.list(bank).then((r) => setDocuments(r.documents.filter((d) => d.making || d.running)), () => setDocuments([]));
    read();
    const timer = window.setInterval(() => { if (!document.hidden) read(); }, HERE_EVERY_MS);
    return () => window.clearInterval(timer);
  }, [bank]);
  // An analysis goes on when its page is left, and what it found stays: nothing led back to it, and its report was lost (T52, 2026-12-30).
  const [analyses, setAnalyses] = useState<AnalysisRow[]>([]);
  useEffect(() => {
    const read = () => analysisApi.list(bank).then((r) => setAnalyses(r.analyses.filter((a, i) => a.running || a.fixing || (i < 3 && Date.now() - Date.parse(a.created) < A_WEEK)).slice(0, 5)), () => setAnalyses([]));
    read();
    const timer = window.setInterval(() => { if (!document.hidden) read(); }, HERE_EVERY_MS);
    return () => window.clearInterval(timer);
  }, [bank]);
  const [busy, setBusy] = useState("");
  const [problem, setProblem] = useState<ApiError | null>(null);
  // What was just added, for the Next bar; kept with its bank, so another bank's page doesn't show it.
  const [added, setAdded] = useState<{ bank: string; what: Added } | null>(null);
  const chat = useChat();
  useEffect(() => { document.title = `In progress · ${bank} · ${APP_NAME}`; }, [bank]);
  useScreen({ page: "drafts", bank_name: bank });

  const me = data?.me ?? "";
  const titleOf = (path: string) => listing?.questions.find((q) => q.path === path)?.title || nameFromFile(path);
  const inBank = (path: string) => !!listing?.questions.some((q) => q.path === path);
  const mark = (d: DraftItem, on: boolean) => {
    setBusy(d.branch);
    setProblem(null);
    workApi.assignDraft(bank, d.branch, on ? ["@me"] : [], on ? [] : ["@me"])
      .then(() => forgetBankWork(bank), (e: ApiError) => setProblem(e))
      .finally(() => setBusy(""));
  };
  // A draft made meanwhile (Improve, a colleague) comes in by itself: a tester pressed Refresh to find theirs (T29, 2026-12-29).
  const readAgain = draftList.reload;
  useEffect(() => {
    const timer = window.setInterval(() => { if (!document.hidden) readAgain(); }, 20_000);
    return () => window.clearInterval(timer);
  }, [readAgain]);
  const justAdded = added?.bank === bank ? added.what : null;

  // The question this tab's chat is writing with the AI author, while its work is open; not twice
  // when it is already a Waiting line (its plan or its review is ready).
  const live = chat.sitting;
  const question = live?.state?.conversation.question;
  // The Guide writes a question at once (Quick): it has no draft yet, and "Nothing in progress" read as a failure (T17, 2026-12-29).
  const guideAtWork = live?.state?.state === "working" && live.state.talking_to === "concierge";
  const inTable = new Set((data?.drafts ?? []).map((d) => d.branch));
  const writing: WorkLine | null = live?.id && live.state && !ENDED.has(live.state.state) && live.state.conversation.phase !== "ended"
    && question?.relative_path && question.bank_name
    && !(question.bank_name === bank && inTable.has(question.branch_name ?? ""))
    && !waiting.lines.some((l) => l.id === `conversation-${live.id}`)
    ? { kind: "conversation", id: `writing-${live.id}`, verb: "open_it", local: true,
        text: `“${titleOf(question.relative_path)}” is being written with the AI, in this chat`
          + (question.bank_name === bank ? "" : ` (in ${question.bank_name})`),
        href: hrefFor("conversation", { bank: question.bank_name, sitting: live.id }) }
    : null;

  // Yours first, the newest first within each (the server's order; the sort keeps it).
  // A draft that waits for you says so in its own row, first in the table, with its step: the cards above are for
  // what has no row (a batch, an issue). The same draft was a card and a row saying "Waiting for you, above".
  const waitingFor = new Map(waiting.lines.flatMap((l) => (l.branch && inTable.has(l.branch) ? [[l.branch, l] as const] : [])));
  const cards = waiting.lines.filter((l) => !l.branch || !inTable.has(l.branch));
  // Drafts being discarded in the background (work/deleting.ts): greyed; once discarded, hidden until the list is read again.
  const background = useBackground(bank, "draft");
  const drafts = data ? [...data.drafts].filter((d) => !background.goneAs(d.branch))
    .sort((a, b) => Number(waitingFor.has(b.branch)) - Number(waitingFor.has(a.branch)) || Number(isYours(b, me)) - Number(isYours(a, me))) : [];
  // A batch's drafts are under its own line: five rows of them hid the rest, all with the one step "Open the batch".
  const ownDrafts = drafts.filter((d) => !batchOfDraft(allBatches, d.branch));
  const [discarding, setDiscarding] = useState<DraftItem | null>(null);
  // The draft in a few words, for the Discard dialog and its notes.
  const draftName = (d: DraftItem) => holdsOf(d).includes("quiz") ? `the quiz ${quizName(d.title)}`
    : d.questions.length ? d.questions.map((p) => d.titles[p] || titleOf(p)).join(", ")
    : draftTarget(d) || sameAsBank(d) ? titleOf(draftTarget(d) || sameAsBank(d)) : d.title || "a draft with no question yet";

  const openSets = sets.filter((s) => s.running || s.refused || (!s.ready && s.questions > 0)).slice(0, 5);
  // The head's steps. When something waits, the first Waiting card is the page's filled step instead; and
  // nothing is said while the Waiting lines are still being read (an issue of yours may join them).
  const headState = waiting.lines.length || justAdded || waiting.loading ? null
    : data && !drafts.length ? (batches.length || openSets.length || documents.length ? "batch_going" : guideAtWork ? "guide_at_work" : "empty") : data ? "nothing_for_you" : null;

  const table = (rows: DraftItem[], caption: string) => (
    <div className="table-wrap">
      <table className="dtable todo-table">
        <caption className="sr-only">{caption}</caption>
        <thead><tr><th scope="col">Draft</th><th scope="col">For</th><th scope="col">Where it stands</th><th scope="col">Last saved</th><th scope="col"><span className="sr-only">Steps</span></th></tr></thead>
        <tbody>{rows.map((d, i) => row(d, i === 0))}</tbody>
      </table>
    </div>
  );
  const row = (d: DraftItem, first: boolean) => {
    const onIt = d.assignees.includes(me);
    const isQuiz = holdsOf(d).includes("quiz");
    // A batch's draft: its Planner is the batch's, so its step is the batch's page (the walk round of 2026-10-30).
    const ofBatch = batchOfDraft(allBatches, d.branch);
    const ofSet = sets.find((s) => s.branch && s.branch === d.branch);
    const at = here[d.branch];  // its conversation on this computer, if one goes on
    // A draft with no question in it yet: the question it is for, named from its file, not the raw title.
    const target = d.questions.length ? "" : draftTarget(d);
    const same = sameAsBank(d);
    // Being discarded now: greyed, its steps replaced by what is happening.
    const busyWord = background.busyWord(d.branch);
    return (
      <tr key={d.branch} className={busyWord ? "is-going" : undefined} aria-busy={busyWord ? true : undefined}>
        <td className="wrap">
          {isQuiz ? <div><Link to={quizDraftHref(bank, d)}><b>{quizName(d.title)}</b></Link><span className="muted small"> · quiz</span></div>
            : d.questions.length ? d.questions.map((p) => (
              <div key={p}><Link to={draftHref(bank, p)}><b>{d.titles[p] || titleOf(p)}</b></Link>{inBank(p) ? null : <span className="muted small"> · new question</span>}</div>
            )) : target ? <div><b>{titleOf(target)}</b><span className="muted small"> · new question, not written yet</span></div>
              : same ? <div><b>{titleOf(same)}</b><span className="muted small"> · the same as in your bank</span></div>
                : <span className="muted">{d.title || "No question changed yet"}</span>}
          {ofBatch ? <div className="muted small">In the batch for <Link to={hrefFor("batch", { bank, number: ofBatch.issue })}>issue #{ofBatch.issue}</Link></div> : null}
          {ofSet ? <div className="muted small">Made together: <Link to={hrefFor("set", { bank, run: ofSet.run })}>{ofSet.name}</Link></div> : null}
          <OnGitHub url={d.url} number={d.number} />
        </td>
        <td className="wrap">{d.requests.length
          ? d.requests.map((r) => <div key={r.number}><Link to={requestHref(bank, r.number)}>
            {issueTitle(r.number) ? <>#{r.number} {issueTitle(r.number)}</> : <>Issue #{r.number}</>}</Link></div>)
          : <span className="muted small">No issue</span>}</td>
        <td>{at ? <WhereItIs at={at} /> : null}
          {/* You on your own draft goes without saying; a colleague on it, or what isn't known here, is said. */}
          {at && d.working.every((l) => l === me) ? null
            : <WorkFlag logins={d.working} me={me} since={d.since} writing={at ? "" : changing.includes(d.branch) ? me : d.writing} stage={at ? "" : d.stage} />}</td>
        <td>{sinceWords(d.updated)}</td>
        <td className="todo-steps-cell">
          {busyWord ? <span className="row-s small"><span className="spinner" aria-hidden="true" />{busyWord}</span> : (
          <div className="todo-steps">
            {ofBatch ?<Link className="btn btn--sm" to={hrefFor("batch", { bank, number: ofBatch.issue })}><span>{verbLabel("open_batch")}</span></Link>
              : ofSet ? <Button size="sm" kind={first && waitingFor.has(d.branch) && !cards.length && !justAdded ? "primary" : "secondary"} to={hrefFor("set", { bank, run: ofSet.run })}>{verbLabel("open_it")}</Button>
              : <DraftSteps bank={bank} draft={d} me={me} titleOf={titleOf} at={at} filled={first && waitingFor.has(d.branch) && !cards.length && !justAdded}
                onAdded={(what) => { setAdded({ bank, what }); reload(); }} />}
            {/* Shown as working on it only because you opened it: nothing to mark. */}
            {!onIt && d.working.includes(me) ? null : (
              <Button size="sm" kind="quiet" loading={busy === d.branch} loadingLabel="Saving…" onClick={() => mark(d, !onIt)}>
                {onIt ? verbLabel("stop_working") : "I'm working on it"}
              </Button>
            )}
            {/* A batch's draft is abandoned from the batch's page, which knows its other questions. */}
            {/* In a "⋯", as on Issues and a question's page: the steps column stays narrow. */}
            {ofBatch ? null : same ? <Button size="sm" icon="trash" onClick={() => setDiscarding(d)}>{verbLabel("discard_draft")}</Button> : (
              <MenuButton id={`draft-more-${d.number}`} right
                items={[{ text: verbLabel("discard_draft"), icon: "trash", onSelect: () => setDiscarding(d) }]}
                button={(open, toggle) => (
                  <button type="button" className="icon-btn" aria-label={`More for the draft ${draftName(d)}`} title="Discard"
                    onClick={toggle} aria-expanded={open} aria-haspopup="menu"><Icon name="more" /></button>
                )} />
            )}
          </div>
          )}
        </td>
      </tr>
    );
  };

  let body;
  if (error) {
    body = <ErrorCard title="We couldn't read the drafts from GitHub." safe="Nothing was changed; every draft is still there."
      actions={<Button onClick={reload}>Try again</Button>} details={`${error.status || "no answer"}: ${error.detail}`} />;
  } else if (!data) {
    body = <><p className="row-s muted" role="status"><span className="spinner" aria-hidden="true" />Reading the drafts…</p><SkeletonRows n={3} /></>;
  } else if (!drafts.length) {
    // With nothing waiting either, the head says it ("Nothing in progress…").
    body = !waiting.lines.length || batches.length ? null : <p className="muted small">No drafts. A draft appears here when anyone saves an edit or starts working on an issue.</p>;
  } else {
    body = ownDrafts.length ? table(ownDrafts, "Drafts in progress in this bank") : null;
  }

  return (
    <div className="page">
      <div className="stack">
        <TodoHead page="drafts" bank={bank} list={draftList}>
          {headState ? <NextSteps page="drafts" state={headState} params={{ bank }}
            vars={{ count: plural(drafts.length, "draft") }} /> : null}
        </TodoHead>
        {justAdded ? <AddedBar bank={bank} added={justAdded} /> : null}
        {problem ? <ErrorCard title="GitHub didn't take the change." safe={problem.detail} /> : null}
        {/* A discard that didn't go through: said here, where it happened. */}
        <BackgroundNotes bank={bank} what="draft" />
        {discarding ? <DiscardDraftDialog bank={bank} name={draftName(discarding)} others={draftConfirm(discarding, me).others}
          branch={discarding.branch} onClose={() => setDiscarding(null)} /> : null}
        {cards.length ? (
          <section className="stack-s" aria-labelledby="waiting-h">
            <h2 className="eyebrow" id="waiting-h">Waiting for you</h2>
            {cards.map((line, i) => <WorkCard key={line.id} line={line} bank={bank} filled={i === 0 && !justAdded} />)}
          </section>
        ) : null}
        {writing ? (
          <section className="stack-s" aria-label="With the AI author">
            <h2 className="eyebrow">With the AI author, in this chat</h2>
            <WorkCard line={writing} bank={bank} />
          </section>
        ) : null}
        {batches.length ? (
          <section className="card stack-s" aria-label="Batches">
            <h2 className="eyebrow">Batches</h2>
            {batches.map((b) => (
              <div key={b.id} className="stack-xs">
                <p className="row-s">
                  <Icon name="layout" /><Link to={hrefFor("batch", { bank, number: b.issue })}><b>{b.title}</b></Link>
                  <span className="muted small">Issue #{b.issue} · {plural(b.questions, "question")} · {batchWords(b)}</span>
                </p>
                {drafts.some((d) => (b.branches ?? []).includes(d.branch)) ? (
                  <details className="more-section">
                    <summary>Its drafts</summary>
                    {table(drafts.filter((d) => (b.branches ?? []).includes(d.branch)), `The drafts of ${b.title}`)}
                  </details>
                ) : null}
              </div>
            ))}
          </section>
        ) : null}
        {openSets.length ? (
          <section className="card stack-s" aria-label="Questions made together">
            <h2 className="eyebrow">Questions made together</h2>
            {openSets.map((s) => (
              <p key={s.run} className="row-s"><Icon name="layout" /><Link to={hrefFor("set", { bank, run: s.run })}><b>{s.name}</b></Link>
                <span className="muted small">{s.running ? `${s.ready} of ${s.questions} written` : s.refused ? `${plural(s.refused, "change")} not made: open it to see why` : "the list is ready, nothing written yet"}</span></p>
            ))}
          </section>
        ) : null}
        {documents.length ? (
          <section className="card stack-s" aria-label="From a document">
            <h2 className="eyebrow">From a document</h2>
            {documents.map((d) => (
              <p key={d.run} className="row-s"><Icon name="file" /><Link to={hrefFor("document", { bank, run: d.run })}><b>{d.name}</b></Link>
                <span className="muted small row-s"><span className="pulse pulse--live" aria-hidden="true" />{d.making ? `${d.written} of ${plural(d.to_write, "question")} written` : "being read"}</span></p>
            ))}
          </section>
        ) : null}
        {analyses.length ? (
          <section className="card stack-s" aria-label="Analyses">
            <h2 className="eyebrow">What was analysed</h2>
            {analyses.map((a) => (
              <p key={a.run} className="row-s"><Icon name="search" /><Link to={hrefFor("analysis", { bank, run: a.run })}><b>{a.improve ? "Improving" : "Analysis of"} {plural(a.total, "question")}</b></Link>
                <span className="muted small row-s">{a.running || a.fixing ? <span className="pulse pulse--live" aria-hidden="true" /> : null}
                  {a.fixing ? "being put right" : a.running ? a.step : a.unfinished ? `${sinceWords(a.created)}: stopped before the end, open it to carry on` : `${sinceWords(a.created)}: what it found, and what was put right`}</span></p>
            ))}
          </section>
        ) : null}
        {ownDrafts.length || !data ? <h2 className="eyebrow">Drafts</h2> : null}
        {body}
        <p className="muted small">Drafts never leave your bank: colleagues, downloads and anything else that uses the bank get its current version until a draft is added.</p>
      </div>
    </div>
  );
}

/* Where a draft with a conversation on this computer stands: the batch page's words for it. */
function WhereItIs({ at }: { at: AtWorkHere }) {
  return (
    <span className="stack-xs">
      <Badge tone={at.doing ? "accent" : STAGE_TONE[at.stage]}>{at.stage_words}</Badge>
      {at.doing ? <span className="small muted row-s"><span className="pulse pulse--live" aria-hidden="true" />{at.doing}</span> : null}
    </span>
  );
}

/*
 * A draft's own steps, in words: what it holds decides them (the server's `holds`).
 *   a question written      See it · Add to bank
 *   only its plan           See it · Carry on with the AI
 *   a quiz                  Open the quiz · Add to bank
 *   nothing yet             See it
 *   the bank's rules        See it in Rules (accepted there, as a change to the rules)
 * `at`: a conversation on it goes on, here: Open it goes there, in place of See it and Carry on with
 * the AI (one Planner a draft). `filled`: it is the page's first thing waiting for you.
 */
function DraftSteps({ bank, draft, me, titleOf, at, filled, onAdded }: {
  bank: string; draft: DraftItem; me: string; titleOf: (path: string) => string; at?: AtWorkHere; filled?: boolean; onAdded: (what: Added) => void;
}) {
  const carryOn = useCarryOnWithAI();
  const [starting, setStarting] = useState(false);
  const [refused, setRefused] = useState("");
  const holds = holdsOf(draft);
  const path = draft.questions[0];
  const titles = draft.questions.map((p) => draft.titles[p] || titleOf(p));
  const confirm = draftConfirm(draft, me);
  const kind = filled ? "primary" : "secondary";
  if (at) return <Button size="sm" kind={kind} to={hrefFor("conversation", { bank, sitting: at.sitting })}>{verbLabel("open_it")}</Button>;
  if (holds.includes("quiz")) {
    const name = quizName(draft.title);
    return (
      <>
        <Button size="sm" kind={kind} to={quizDraftHref(bank, draft)}>{verbLabel("open_quiz")}</Button>
        <AddToBank target={{ kind: "draft", bank, branch: draft.branch }} titles={[name]} {...confirm}
          kind="secondary" size="sm" announce={false} onDone={() => onAdded({ kind: "quiz", name, stem: quizOf(draft) })} />
      </>
    );
  }
  if (holds.includes("rules") && !path) {
    return <Link className="btn btn--sm" to={hrefFor("rules", { bank })}><span>See it in Rules</span></Link>;
  }
  if (!path) return null;
  const planOnly = holds.length === 1 && holds[0] === "plan";
  const seeIt = <Button size="sm" kind={planOnly ? "secondary" : kind} to={draftHref(bank, path)}>{verbLabel("see_it")}</Button>;
  if (holds.includes("questions")) {
    return (
      <>
        {seeIt}
        <AddToBank target={{ kind: "draft", bank, branch: draft.branch }} titles={titles} {...confirm} share={{ bank, paths: draft.questions }}
          kind="secondary" size="sm" announce={false}
          onDone={(result) => onAdded({ kind: "questions", paths: draft.questions, titles, checks: descriptionChecksOf(result) })} />
      </>
    );
  }
  if (planOnly) {
    const start = () => {
      setStarting(true);
      setRefused("");
      carryOn(bank, draft.branch, path).then((why) => { if (why) setRefused(why); }).finally(() => setStarting(false));
    };
    return (
      <>
        {seeIt}
        <Button size="sm" kind={kind} icon="chat" loading={starting} loadingLabel="Starting…" onClick={start}>{verbLabel("carry_on_with_ai")}</Button>
        {refused ? <span className="field-error small" role="alert"><Icon name="alert" /><span>{refused}</span></span> : null}
      </>
    );
  }
  return seeIt;
}

/* After Add to bank on a row: it is in the bank, and Download for Moodle is the next step. */
function AddedBar({ bank, added }: { bank: string; added: Added }) {
  if (added.kind === "quiz") {
    return (
      <NextSteps page="drafts" state="quiz_added" vars={{ name: added.name }} params={{ bank, quiz: added.stem || undefined }}
        on={{ download_for_moodle: added.stem ? <MoodleDownload target={{ kind: "quiz", bank, quiz: added.stem }} /> : false }} />
    );
  }
  const what = added.titles.length === 1 ? `“${added.titles[0]}” is` : `${added.titles.length} questions are`;
  return (
    <>
      <NextSteps page="drafts" state="added" vars={{ what }} params={{ bank, path: added.paths[0] }}
        on={{ download_for_moodle: <MoodleDownload target={{ kind: "questions", bank, paths: added.paths }} /> }} />
      {/* Changed by hand: each one's description, checked once it is in (work/DescriptionCheck.tsx). */}
      <DescriptionCheck bank={bank} checks={added.checks ?? []} />
    </>
  );
}

/* Where a batch stands, in a few words. */
function batchWords(b: BatchBrief): string {
  if (b.state === "draft") return "its list is being agreed";
  if (b.paused === "restart") return "paused by a restart: Resume on its page";
  return "running";
}
