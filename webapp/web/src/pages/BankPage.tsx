/*
 * Questions: a bank's questions (docs/ui_restructure.md 2.2 and 2.4 P3; mockup screens/questions.js).
 * The place "/" opens: the last bank you used.
 *
 * From the top:
 *   - the bank's head (work/parts.tsx BankHead: its name, Your materials, Quizzes and Download for Moodle,
 *     a menu of all questions or one category, with the way to the import page: moodle/BankDownloadMenu.tsx;
 *     the Moodle tab's download, moved here on 2026-11-09);
 *   - Waiting for you (work/WaitingForYou.tsx), only when something waits: at most two lines, one per kind,
 *     drawn beside the list, never before it (its GitHub reads join when they return);
 *   - an empty bank: a start card with both roads instead of the list (next/questions.json);
 *   - the list: rows grouped by category, each group closed until opened (Michele, 2026-10-08),
 *     a closed one showing its count and its first two titles, so the first view isn't a few
 *     grey rows. A bank with one category opens it, without making it the current one.
 *     Opening a category by hand makes it the current category: its questions are got ready
 *     first, in the background (preview/readyQueue.ts), so a question opened from it shows
 *     at once. Every row shows its
 *     idnumber and its tags (Michele, 2026-10-05); the last column is the row's status: a
 *     draft open on it (a link to the draft), its version count, and its review (#28: Reviewed,
 *     Changed since review, Never reviewed; components/ReviewBadge.tsx).
 *     The columns are only those the bank has something to show in (one view, decision 45).
 *
 * The search and the category live in the address (?q=, ?cat=), so a filtered list can be
 * linked and comes back with Back. Looking at the list sends, bills and creates nothing.
 *
 * Tick questions (one by one, or a whole category from its head) and a bar offers their steps:
 * Download for Moodle (one file), Make a quiz from these (the quiz editor, with them in it),
 * Move to… and Delete… (work/bankDialogs.tsx, 2026-10-23).
 */
import { ReviewBadge } from "../components/ReviewBadge";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useParams, useSearchParams } from "react-router";
import { type QuestionItem } from "../api";
import { categoryOf, draftHref, fallbackTitle, justAddedTo, plural, questionHref, shortDate, useBankQuestions, useBanks } from "../bankData";
import { Freshness } from "../components/Freshness";
import { NextSteps } from "../components/NextSteps";
import { Badge, Button, EmptyState, ErrorCard, Icon, SkeletonRows, Tags } from "../components/ui";
import { BankDownloadMenu } from "../moodle/BankDownloadMenu";
import { PrintSheet } from "../moodle/PrintSheet";
import { MoodleDownload } from "../moodle/MoodleDownload";
import { AnalyzeButton } from "../work/Analyze";
import { ImproveButton } from "../work/Improve";
import { BankHead } from "../work/parts";
import { BackgroundNotes, DeleteDialog, DeletedDialog, MoveDialog, TagDialog } from "../work/bankDialogs";
import { useBackground } from "../work/deleting";
import { useAnyAdded } from "../work/adding";
import { CheckedCount, CheckedTick, useChecked } from "../work/Checked";
import { WaitingForYou } from "../work/WaitingForYou";
import { putFirst } from "../preview/readyQueue";
import { useChat, useScreen } from "../chat/useChat";
import { useCompose } from "../chat/chatWindow";
import { BringInButton } from "../work/BringIn";
import { useAiReady } from "../chat/aiParts";
import { hrefFor, lastBank } from "../shell/pages";
import { useDesktopSettings } from "../settings/parts";
import { APP_NAME } from "../shell/appName";

/* The categories opened or closed by hand in each bank, kept while the app runs: Back from a question finds the list as it was left. */
const openedIn = new Map<string, Record<string, boolean>>();

/*
 * The questions ticked, kept in this page's own entry of the browser's history: opening one
 * question and coming Back finds them still ticked (the walk round of 2026-10-30: they were
 * lost), while the list opened afresh starts with none.
 */
type KeptTicks = { ticked?: { bank: string; paths: string[] } };
function readTicked(bank: string): Set<string> {
  const kept = (window.history.state as KeptTicks | null)?.ticked;
  return new Set(kept && kept.bank === bank ? kept.paths : []);
}
function keepTicked(bank: string, paths: Set<string>): void {
  const state = (window.history.state ?? {}) as object;
  window.history.replaceState({ ...state, ticked: { bank, paths: [...paths] } }, "");
}


/* Writing with the AI can start: the chat's own rule (chat/aiParts.tsx); not known yet counts as no. */
function useAiCanStart(): boolean {
  return useAiReady() === true;
}

export function BankPage() {
  const bank = useParams().bank ?? "";
  const { listing, error, loading, refreshing, refreshFailed, reread, retry } = useBankQuestions(bank);
  useAnyAdded(reread);
  // Questions being deleted in the background (work/deleting.ts): greyed in the list, never ticked.
  const background = useBackground(bank, "question");
  const [params, setParams] = useSearchParams();
  const search = params.get("q") ?? "";
  const cat = params.get("cat") ?? "";
  const [, redraw] = useState(0);
  const [pickedIn, setPickedIn] = useState<{ bank: string; paths: Set<string> }>(() => ({ bank, paths: readTicked(bank) }));
  if (pickedIn.bank !== bank) setPickedIn({ bank, paths: readTicked(bank) }); // another bank: its own ticks
  const picked = pickedIn.paths;
  const setPicked = (paths: Set<string>) => setPickedIn({ bank, paths });
  // Written again after every move of the address (a search, a category): the router's own writes replace the entry's state.
  const location = useLocation();
  useEffect(() => { keepTicked(bank, picked); }, [bank, picked, location]);
  const [dialog, setDialog] = useState<"move" | "delete" | "tag" | "deleted" | null>(null);
  const aiReady = useAiCanStart();
  // A link to a bank that isn't set up (404): the way out is a bank that is (the walk round of 2026-10-30).
  const { banks } = useBanks();
  const desktop = useDesktopSettings();
  const otherBank = lastBank(banks?.filter((b) => b.name !== bank) ?? null);
  // "Tell the chat what you need": the chat, or, while a conversation about another question is
  // running or waiting for you, why not and a way to it (compose refuses then; walk finding V12).
  const compose = useCompose();
  const chat = useChat();
  const [tellRefused, setTellRefused] = useState<{ bank: string; why: string } | null>(null);
  const tellTheChat = () => { const why = compose(); setTellRefused(why ? { bank, why } : null); };
  const elsewhere = chat.subject.sittings[chat.subject.sittings.length - 1];
  const elsewhereHref = chat.subject.bank && elsewhere ? hrefFor("conversation", { bank: chat.subject.bank, sitting: elsewhere }) : null;
  const opened = openedIn.get(bank) ?? {};
  const setOpened = (next: Record<string, boolean>) => { openedIn.set(bank, next); redraw((n) => n + 1); };

  useEffect(() => { document.title = `${bank} · ${APP_NAME}`; }, [bank]);
  useScreen({ page: "bank", bank_name: bank });

  const all = useMemo(() => listing?.questions ?? [], [listing]);
  const cats = useMemo(() => [...new Set(all.map(categoryOf))].sort(), [all]);
  const catShown = cats.includes(cat) ? cat : "";
  // Only what is still in the list counts as ticked (a reread may have moved some away).
  const deleting = new Set(all.filter((q) => background.busyWord(q.path)).map((q) => q.path));
  // In the order they were ticked: a quiz made from them, or a printed sheet, keeps it (tester, 2026-12-28).
  const here = new Set(all.map((q) => q.path));
  const ticked = [...picked].filter((path) => here.has(path) && !deleting.has(path));
  const titles = Object.fromEntries(all.map((q) => [q.path, q.title || fallbackTitle(q.path)]));
  // The one category every ticked question is in, if they share one: not offered as where to move them.
  const tickedFrom = new Set(all.filter((q) => picked.has(q.path)).map((q) => q.category));
  const pick = (paths: string[], on: boolean) => {
    const next = new Set(picked);
    pickable(paths).forEach((p) => (on ? next.add(p) : next.delete(p)));
    setPicked(next);
  };
  const changed = () => { setDialog(null); setPicked(new Set()); reread(); };
  const pickable = (paths: string[]) => paths.filter((p) => !deleting.has(p));
  const deleteStarted = () => { setDialog(null); setPicked(new Set()); };
  const needle = search.trim().toLowerCase();
  const shown = all.filter((q) =>
    (!catShown || categoryOf(q) === catShown) &&
    (!needle || [q.title, q.idnumber, ...q.tags].some((t) => (t || "").toLowerCase().includes(needle))));
  const empty = !!listing && !all.length;

  // Choosing a category in the menu opens it too, and makes it the current one.
  useEffect(() => {
    if (catShown) putFirst(bank, catShown);
  }, [bank, catShown]);

  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    setParams(next, { replace: true });
  };

  // A category is open when opened by hand; a bank with one category starts with it open
  // (there is nothing else to choose from), and no previews are rendered ahead for it.
  const openByDefault = cats.length === 1;
  // Questions just brought in: their categories open too, unless they came by the dozen.
  const added = justAddedTo(bank);
  const addedCats = new Set(all.filter((q) => added.has(q.path)).map(categoryOf));
  const isOpenByHand = (c: string) => opened[c] ?? (openByDefault || (added.size <= 12 && addedCats.has(c)));

  let body;
  if (loading) {
    body = (
      <>
        <p className="row-s muted" role="status"><span className="spinner" aria-hidden="true" />Opening your bank…</p>
        <SkeletonRows n={6} />
      </>
    );
  } else if (error) {
    body = (
      <ErrorCard
        title={error.status === 404 ? `There is no bank called “${bank}”.` : `We couldn't open ${bank}.`}
        safe="Your questions are safe; nothing was changed."
        actions={error.status === 404
          ? (otherBank ? <Button to={hrefFor("questions", { bank: otherBank })}>{`Open ${otherBank}`}</Button>
            : desktop.available ? <Button to="/settings/banks">Settings › Banks</Button> : <Button to="/">Go to your questions</Button>)
          : <Button onClick={retry}>Try again</Button>}
        details={`${error.status || "no answer"}: ${error.detail}`}
      />
    );
  } else if (empty) {
    // The start card: both roads, the AI's filled only when there is a key (docs/ui_restructure.md 4.2).
    body = (
      <section className="start-card" aria-label="Your first question">
        {aiReady
          ? <NextSteps page="questions" state="empty_with_ai" params={{ bank }} on={{ tell_the_chat: tellTheChat, bring_in: <BringInButton bank={bank} categories={[]} /> }} />
          : <NextSteps page="questions" state="empty" params={{ bank }} on={{ tell_the_chat: tellTheChat, bring_in: <BringInButton bank={bank} categories={[]} /> }} />}
        {tellRefused && tellRefused.bank === bank && chat.live
          ? <p className="muted small" role="status">{tellRefused.why}{elsewhereHref ? <> <Link to={elsewhereHref}>Open it</Link></> : null}</p>
          : null}
      </section>
    );
  } else if (!shown.length) {
    body = (
      <EmptyState
        title={needle ? `No question matches “${search.trim()}”.` : "No question in this category."}
        actions={<Button onClick={() => setParams(new URLSearchParams(), { replace: true })}>{needle ? "Clear search" : "Show all categories"}</Button>}
      />
    );
  } else {
    // A search or a chosen category shows its questions open: nothing found is ever hidden.
    const allOpen = !!needle || !!catShown;
    body = <QuestionList bank={bank} questions={shown} isOpen={(c) => allOpen || isOpenByHand(c)} canFold={!allOpen}
      picked={picked} onPick={pick} deleting={deleting}
      onFold={(c) => {
        const opening = !isOpenByHand(c);
        if (opening) putFirst(bank, c);
        setOpened({ ...opened, [c]: opening });
      }} />;
  }

  return (
    <div className="page">
      <BankHead bank={bank} tab="questions" extra={listing ? (
        <>
          {all.length ? <AnalyzeButton bank={bank} questions={all} size="sm" /> : null}
          <BringInButton bank={bank} size="sm" categories={[...new Set(all.map((q) => q.category))].sort()} />
          {all.length ? <BankDownloadMenu bank={bank} questions={all} gitsync={banks?.find((b) => b.name === bank)?.layout === "gitsync"} /> : null}
        </>
      ) : null} />
      <div className="stack">
        {/* One filled button on the page: the ticked questions' bar or the start card's, else the first waiting line's. */}
        <WaitingForYou bank={bank} filled={!ticked.length && !empty} />
        {listing && all.length ? (
          <div className="toolbar" role="search">
            <label className="sr-only" htmlFor="q-search">Search questions</label>
            <input className="input" id="q-search" type="search" placeholder="Search questions, ID numbers, tags…"
              value={search} onChange={(e) => setParam("q", e.target.value)} autoComplete="off" spellCheck={false} />
            <select className="select" aria-label="Category" value={catShown} onChange={(e) => setParam("cat", e.target.value)}>
              <option value="">Category: All</option>
              {cats.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <Freshness at={listing.readAt} refreshing={refreshing} failed={refreshFailed?.detail} onRefresh={reread}
              label="Read the bank again" title="When the list was read from your bank" />
          </div>
        ) : null}
        {ticked.length ? (
          <div className="bulk-bar" role="region" aria-label="Ticked questions">
            <NextSteps page="questions" state="ticked" vars={{ ticked: plural(ticked.length, "question") }} params={{ bank }}
              on={{
                download_for_moodle: <MoodleDownload target={{ kind: "questions", bank, paths: ticked }} />,
                improve: <ImproveButton bank={bank} paths={ticked} />,
                analyze: <AnalyzeButton bank={bank} questions={all} ticked={ticked} />,
                print_sheet: <PrintSheet size="sm" target={{ bank, paths: ticked }} />,
                // The quiz editor starts with them in it: their paths, comma-separated, in one ?questions=.
                make_quiz: hrefFor("new_quiz", { bank }, { questions: ticked.join(",") }),
                tag: () => setDialog("tag"),
                move_to: () => setDialog("move"),
                delete: () => setDialog("delete"),
              }} />
            <Button size="sm" kind="quiet" onClick={() => setPicked(new Set())}>Clear</Button>
          </div>
        ) : null}
        {dialog === "move" ? <MoveDialog bank={bank} paths={ticked} titles={titles} categories={[...new Set(all.map((q) => q.category))].sort()}
          current={tickedFrom.size === 1 ? [...tickedFrom][0] : undefined} onClose={() => setDialog(null)} onDone={changed} /> : null}
        {dialog === "tag" ? <TagDialog bank={bank} paths={ticked} titles={titles} tagsNow={[...new Set(all.filter((q) => picked.has(q.path)).flatMap((q) => q.tags))].sort()}
          onClose={() => setDialog(null)} onDone={changed} /> : null}
        {dialog === "deleted" ? <DeletedDialog bank={bank} onClose={() => setDialog(null)} /> : null}
        {dialog === "delete" ? <DeleteDialog bank={bank} paths={ticked} titles={titles} onClose={() => setDialog(null)} onStarted={deleteStarted} /> : null}
        {/* How a background delete ended, when it didn't go through: said here, where it happened. */}
        <BackgroundNotes bank={bank} what="question" />
        {/* A search says how many it found (WCAG 4.1.3). */}
        <p className="live-status" role="status">{listing && needle ? (shown.length ? `${plural(shown.length, "question")} found.` : `No question matches ${search.trim()}.`) : ""}</p>
        {body}
        {listing ? <div><Button size="sm" kind="quiet" icon="undo" onClick={() => setDialog("deleted")}>Deleted questions</Button></div> : null}
      </div>
    </div>
  );
}

/* A category's tick: ticked when all its questions are, a dash when only some are (set on the element: HTML has no attribute for it). */
function CategoryTick({ all, some, onChange, label }: { all: boolean; some: boolean; onChange: () => void; label: string }) {
  const box = useRef<HTMLInputElement>(null);
  useLayoutEffect(() => { if (box.current) box.current.indeterminate = some; });
  return <input ref={box} type="checkbox" className="qtick" checked={all} onChange={onChange} aria-label={label} />;
}

function QuestionList({ bank, questions, isOpen, canFold, onFold, picked, onPick, deleting }:
  { bank: string; questions: QuestionItem[]; isOpen: (cat: string) => boolean; canFold: boolean; onFold: (cat: string) => void;
    picked: Set<string>; onPick: (paths: string[], on: boolean) => void; deleting: Set<string> }) {
  const checked = useChecked(bank);
  const showDates = questions.some((q) => q.changed);
  // The list's columns: only those this bank has something to show in.
  const lg = ["minmax(0, 1fr)", "160px", "150px", ...(showDates ? ["110px"] : [])].join(" ");
  const md = ["minmax(0, 1fr)", "140px", "150px"].join(" ");
  const span = 3 + (showDates ? 1 : 0);
  const cats = [...new Set(questions.map(categoryOf))].sort();
  const added = justAddedTo(bank);
  return (
    <>
    <CheckedCount questions={questions} checked={checked} bar />
    <div className="qlist" role="table" aria-label={`Questions in ${bank}`}
      style={{ "--qcols": lg, "--qcols-md": md } as React.CSSProperties}>
      <div role="rowgroup">
        <div className="qhead" role="row">
          <span role="columnheader">Question</span>
          <span role="columnheader" className="col-id">ID number</span>
          <span role="columnheader" className="col-status">Status</span>
          {showDates ? <span role="columnheader" className="col-date">Changed</span> : null}
        </div>
      </div>
      {cats.map((cat) => {
        const rows = questions.filter((q) => categoryOf(q) === cat);
        const isFolded = !isOpen(cat);
        // A question being deleted can't be ticked, so the category's tick counts only the others.
        const tickable = rows.filter((q) => !deleting.has(q.path));
        const allTicked = tickable.length > 0 && tickable.every((q) => picked.has(q.path));
        // Some but not all ticked: the box shows a dash (the walk round of 2026-10-30), as Moodle's bank does.
        const someTicked = !allTicked && tickable.some((q) => picked.has(q.path));
        // A closed category shows what is in it: its first two titles.
        const peek = rows.slice(0, 2).map((q) => q.title || fallbackTitle(q.path)).join(", ") + (rows.length > 2 ? ", …" : "");
        return (
          <div className="qgroup" role="rowgroup" key={cat} aria-label={`${cat}, ${plural(rows.length, "question")}`}>
            <div className="qgroup__head" role="row">
              <div role="rowheader" aria-colspan={span} className="qgroup__cell">
                <CategoryTick all={allTicked} some={someTicked} onChange={() => onPick(rows.map((q) => q.path), !allTicked)}
                  label={`Tick every question in ${cat}`} />
                <button type="button" aria-expanded={!isFolded} disabled={!canFold} onClick={() => onFold(cat)}>
                  <Icon name={isFolded ? "chev-right" : "chev-down"} />
                  <span>{cat}</span><span className="muted">· {plural(rows.length, "question")}</span>
                  <CheckedCount questions={rows} checked={checked} />
                  {/* Closed, its rows can't show they are being deleted: the head says it. */}
                  {isFolded && rows.length > tickable.length
                    ? <span className="row-s small muted"><span className="spinner" aria-hidden="true" />Deleting {rows.length - tickable.length}…</span> : null}
                  {isFolded && rows.some((q) => added.has(q.path)) ? <Badge tone="accent">Just added</Badge> : null}
                  {isFolded ? <span className="qgroup__peek">{peek}</span> : null}
                </button>
              </div>
            </div>
            {isFolded ? null : rows.map((q) => {
              // Being deleted (work/deleting.ts): greyed, not tickable, not a link, "Deleting…" as its status.
              const going = deleting.has(q.path);
              const title = q.title || fallbackTitle(q.path);
              return (
              <div className={going ? "qrow qrow--deleting" : "qrow"} role="row" key={q.path} aria-busy={going || undefined}>
                <div role="rowheader" className="qrow__title">
                  <span className="qrow__pick">
                    <input type="checkbox" className="qtick" checked={!going && picked.has(q.path)} disabled={going}
                      onChange={() => onPick([q.path], !picked.has(q.path))} aria-label={`Tick ${title}`} />
                    {going ? <span>{title}</span> : <Link to={questionHref(bank, q.path)}>{title}</Link>}
                  </span>
                  <Tags tags={q.tags} />
                  {q.variants == null ? null : <span className="muted small" title={q.variants ? "Its numbers change from student to student" : "Its numbers change, and no variants are deployed: deploy some, or Moodle gives students variants nobody has looked at"}>
                    {q.variants ? plural(q.variants, "variant") : "random, no variants deployed"}</span>}
                </div>
                <span role="cell" className="col-meta col-id">{q.idnumber || <span className="muted">no ID number</span>}</span>
                {/* The row's status: its review (#28, components/ReviewBadge.tsx), a draft open on it, and how many versions the bank holds. */}
                <span role="cell" className="col-status qrow__status">
                  {going ? <span className="row-s small"><span className="spinner" aria-hidden="true" />Deleting…</span> : <>
                  <CheckedTick bank={bank} path={q.path} mark={checked[q.path]} />
                  {added.has(q.path) ? <Badge tone="accent">Just added</Badge> : <ReviewBadge review={q.review} short />}
                  {q.open_branches.length ? (
                    <Link className="badge badge--draft qrow__draft" to={draftHref(bank, q.path)}
                      title="See the draft: saved, not in your bank yet">Draft open</Link>
                  ) : null}
                  {q.version_count ? (
                    <span className="muted small" title={`${plural(q.version_count, "version")} in your bank`}>v{q.version_count}</span>
                  ) : null}
                  </>}
                </span>
                {showDates ? <span role="cell" className="col-meta col-date">{shortDate(q.changed)}</span> : null}
              </div>
              );
            })}
          </div>
        );
      })}
    </div>
    </>
  );
}
