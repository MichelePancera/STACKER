/*
 * A question's page (mockup screens/question.js; docs/ui_restructure.md 2.4 P4 and 4.2): its
 * title, idnumber and tags; the version menu; its next steps in the head (next/question.json);
 * the road while it is a draft; and the student preview, live on STACK.
 *
 * What it shows, and the steps each offers (one filled):
 *   - the bank's version: Edit · Change with the AI · Download for Moodle;
 *   - an older version (?v=2): Edit, and the line back to the current one;
 *   - the bank's version while a draft of it is open: "A draft of this question is open." See the draft;
 *   - the draft (?v=draft, In progress's See it): its road, its plan folded, its preview, and
 *     Add to bank · Carry on with the AI · Edit;
 *   - a draft holding only its plan: "Only the plan so far", the plan open, NO preview (its
 *     question is an empty stub: previewing it was an error, walk S1 #5), and
 *     Carry on with the AI · Write it myself (or Edit, for a question already in the bank) · Its plan;
 *   - a draft with nothing written yet: Write it myself (or Edit) · Carry on with the AI;
 *   - once its draft is in the bank: a Next bar, "Done. “…” is in your bank." Download for Moodle.
 * What a draft holds comes from the bank's drafts list (work/workData.ts, a GitHub read shared
 * with To do and the Waiting box), so a draft's preview waits for it; when it can't be read,
 * the draft is previewed as before. Its plan, Move and Delete are in the "..." menu.
 *
 * Opening it, or picking another version, sends, bills and creates nothing: the version is put
 * on this tab's sitting for the preview only (no issue, branch or PR: standing rule,
 * 2026-09-29), then prepared for STACK once and referred to by its id (tech plan 8.1).
 *
 * The version shown is in the address (?v=3), so an older version can be linked. A version
 * saved as a draft (not in the bank yet) is listed above the bank's own, and never counted as
 * one of them. Edit opens the version shown in the editor.
 *
 * Under the title, the issues the question belongs to and who else is working on its draft
 * (work/QuestionWork.tsx, issue #5).
 */
import { forgetBankWork } from "../work/workData";
import { ReviewBadge } from "../components/ReviewBadge";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router";
import { api, ApiError, type DescriptionCheckAsk, type Prepared, type Version, workApi } from "../api";
import { categoryOf, draftHref, editHref, fallbackTitle, planHref, versionWords, questionHref, recallVersions, rememberVersions, beingReadAgain,
  shortDate, useBankQuestions, useBanks } from "../bankData";
import { NextSteps } from "../components/NextSteps";
import { BackLink, Badge, Button, ErrorCard, Icon, MenuButton, Road, Tags, type RoadEnd, useToast } from "../components/ui";
import { MoodleDownload } from "../moodle/MoodleDownload";
import { PrintSheet } from "../moodle/PrintSheet";
import { useSitting } from "../sitting";
import { handOverPreview, keepFirstRender, openedBefore, preferredPreviewLanguage, previewKey,
  questionPreviewKey, rememberOpened, versionIdOf } from "../preview/previewMemory";
import { StudentPreview } from "../preview/StudentPreview";
import { putFirst } from "../preview/readyQueue";
import { PreviewPlace } from "../preview/previewPlace";
import { hrefFor, pageById, type RoadMade, nameThisAddress } from "../shell/pages";
import { AddToBank } from "../work/AddToBank";
import { addWaits, useDraftAtWork } from "../work/draftAtWork";
import { ImproveButton } from "../work/Improve";
import { ReadyChip, useReadyToAdd } from "../work/readyToAdd";
import { DescriptionCheck, descriptionChecksOf } from "../work/DescriptionCheck";
import { VersionChangesDialog } from "../work/VersionChanges";
import { SharingToggle } from "../work/sharing";
import { CarryOnButton } from "../chat/aiParts";
import { QuestionWork } from "../work/QuestionWork";
import { holdsOf } from "../work/waiting";
import { personName, useDrafts } from "../work/workData";
import { findDraft } from "../work/todo";
import { PlanCard } from "./ConversationPage";
import { DiscardDraftDialog, QuestionMenu } from "../work/bankDialogs";
import { useChat, useScreen } from "../chat/useChat";
import { APP_NAME } from "../shell/appName";

/* What the page is showing: the bank's version (current or older), a draft in one of its shapes, or a draft still being looked up. */
type View = "bank" | "old" | "draft" | "plan_only" | "nothing_yet" | "reading";

export function QuestionPage() {
  const params = useParams();
  const bank = params.bank ?? "";
  const path = params["*"] ?? "";
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const { listing, reread } = useBankQuestions(bank);
  const toast = useToast();
  const chat = useChat();
  const { banks } = useBanks();
  const drafts = useDrafts(bank);
  const item = listing?.questions.find((q) => q.path === path) ?? null;
  // Its category is the current one: its questions are got ready first (preview/readyQueue.ts).
  const category = item ? categoryOf(item) : null;
  useEffect(() => { if (category !== null) putFirst(bank, category); }, [bank, category]);

  // The question's versions, newest first. Read each time the page opens; until the answer comes,
  // the list read last time in this run is shown (bankData.ts's recallVersions), so a question
  // opened before shows at once (2026-11-10), then moves to a version made meanwhile, if any.
  const [versions, setVersions] = useState<{ list: Version[] | null; error: ApiError | null; for: string }>({ list: null, error: null, for: "" });
  const [versionsRound, setVersionsRound] = useState(0);
  useEffect(() => {
    let live = true;
    api.versions(bank, path).then(
      (r) => { rememberVersions(bank, path, r.versions); if (live) setVersions({ list: r.versions, error: null, for: bank + path }); },
      (e) => live && setVersions({ list: null, error: e, for: bank + path }),
    );
    return () => { live = false; };
  }, [bank, path, versionsRound]);
  const readNow = versions.for === bank + path;
  const list = readNow ? versions.list : recallVersions(bank, path);
  const versionsError = readNow ? versions.error : null;

  // The bank's own versions; a draft above them is listed but never counted.
  const count = list?.filter((v) => !v.draft).length ?? 0;
  // ?v=draft: the open draft (In progress's See it), whatever its number.
  const wantsDraft = search.get("v") === "draft";
  const asked = wantsDraft ? list?.find((v) => v.draft)?.number : Number(search.get("v"));
  const shown = list?.find((v) => v.number === asked) ?? list?.find((v) => v.latest) ?? list?.[0] ?? null;
  const isLatest = !!shown?.latest;

  // Its draft changed while it is on screen (the Guide wrote on it): its versions are read again.
  useEffect(() => {
    const changed = (e: Event) => { if ((e as CustomEvent).detail === bank) setVersionsRound((r) => r + 1); };
    window.addEventListener("bank-work-changed", changed);
    return () => window.removeEventListener("bank-work-changed", changed);
  }, [bank]);
  // Opened on a draft made a moment ago: the lists read before it was made don't have it yet, so they are
  // read again, a few times. The page stood at "Preparing the question…" for good.
  const looks = useRef({ for: "", times: 0 });
  const missing = wantsDraft && readNow && !versionsError && !shown?.draft;
  const readDraftsAgain = drafts.reload;
  useEffect(() => {
    if (looks.current.for !== bank + path) looks.current = { for: bank + path, times: 0 };
    if (!missing || looks.current.times >= 5) return;
    const timer = window.setTimeout(() => { looks.current.times += 1; setVersionsRound((r) => r + 1); readDraftsAgain(); }, 1200);
    return () => window.clearTimeout(timer);
  }, [missing, versionsRound, readDraftsAgain, bank, path]);

  const { state: arrived } = useLocation();
  // Written in the short form, it arrives here just added (pages/EditorPage.tsx).
  const [addedFor, setAddedFor] = useState((arrived as { added?: number } | null)?.added ? `${bank}|${path}` : "");
  // In the bank, and its versions not read again yet: the page said "Draft · not in your bank yet" with Add to bank to press
  // for seconds after it had gone in (T11, 2026-12-30).
  const justAdded = addedFor === `${bank}|${path}` && !wantsDraft && !!shown?.draft;
  // The draft this page is about, from the bank's drafts list: what it holds decides what is shown.
  const onDraft = !justAdded && (wantsDraft || !!shown?.draft);
  const draftsKnown = !!(drafts.data || drafts.error);
  const draftItem = findDraft(drafts.data?.drafts ?? [], path, shown?.draft ? shown.ref_label : null);
  const holds = draftItem ? holdsOf(draftItem) : [];
  const written = holds.includes("questions");
  let view: View;
  if (!onDraft) view = !shown || isLatest || justAdded ? "bank" : "old";
  else if (!draftsKnown) view = "reading";
  else if (draftItem && !written) view = holds.includes("plan") ? "plan_only" : "nothing_yet";
  else view = shown?.draft ? "draft" : "bank";   // the draft is gone (added meanwhile): the bank's version
  const draftBranch = draftItem?.branch ?? (shown?.draft ? shown.ref_label : null);
  // Its review is open in the chat: added from here it was refused after the press, twice (T54, 2026-12-30).
  const atWork = useDraftAtWork(bank, view === "draft" ? draftBranch : null, "none");
  // Questions written together (agents/several_now.py): one draft holds them, read one after the other and added at once.
  const set = onDraft && draftItem && draftItem.questions.length > 1 && !holds.includes("quiz") ? inOrder(draftItem.questions, chat.sitting?.events ?? []) : [];
  const nameInSet = (p: string) => draftItem?.titles[p] || fallbackTitle(p);
  const nextInSet = set[set.indexOf(path) + 1] ?? set[0] ?? "";  // round and round: the first one ready opens, wherever it stands
  const newInSet = set.length > 1 && !listing?.questions.some((q) => q.path === path);
  const me = drafts.data?.me ?? "";

  // Only a version with a question in it is previewed (never a draft's empty stub).
  const previewed = view === "bank" || view === "old" || view === "draft" ? shown : null;
  const prepared = usePreparedVersion(bank, path, previewed);
  // Edit opens with this preview at once (see handOverPreview).
  useEffect(() => {
    if (previewed && prepared.prepared) handOverPreview(previewKey(bank, path, previewed.number), prepared.prepared);
  }, [bank, path, previewed, prepared.prepared]);
  // A draft of a new question has no name until it is written: "New question" until then.
  const title = prepared.prepared?.title || item?.title || draftItem?.titles[path] || (onDraft && !item ? "New question" : fallbackTitle(path));

  useEffect(() => { document.title = `${title} · ${APP_NAME}`; }, [title]);
  // A way back here (a back link, a Next bar's Back to…) names the question, not "Question".
  const { pathname } = useLocation();
  useEffect(() => { nameThisAddress(pathname, title); }, [pathname, title]);
  useScreen({ page: "question", bank_name: bank, relative_path: path, title, version: versionWords(shown) });

  // Its draft went into the bank from here: a Next bar until the person goes elsewhere.
  const [discarding, setDiscarding] = useState(false);
  const [comparing, setComparing] = useState<Version | null>(null);
  // The questions that went in with it, for Download for Moodle: a tester added four and was given one (2026-12-28).
  const [addedSet, setAddedSet] = useState<string[]>([]);
  const added = addedFor === `${bank}|${path}` && view === "bank";
  // Changed by hand, its description is checked once it is in (work/DescriptionCheck.tsx); Apply reads it again.
  const [descriptionChecks, setDescriptionChecks] = useState<DescriptionCheckAsk[]>([]);
  const [descriptionRound, setDescriptionRound] = useState(0);

  // The road (D1, decided 2026-10-07): how a question already in the bank was made isn't
  // recorded, so its road starts at In your bank; it ends where the bank is used. A bank
  // Moodle's gitsync plugin manages is used by Moodle. Which book uses a bank isn't known
  // to these screens yet. A road of one dot says nothing the badge doesn't, so it isn't drawn.
  // A draft shows where it stands (docs/ui_restructure.md 4.3): with a plan it is on the AI's
  // road (planned, or built and waiting for your review), else on the hand road (written,
  // checked by STACK when it is added).
  const layout = banks?.find((b) => b.name === bank)?.layout;
  const end: RoadEnd = layout === "gitsync" ? "moodle" : "";
  const draftRoad = view === "draft" || view === "plan_only" || view === "nothing_yet" ? roadOf(holds) : null;

  // What the preview shows, always said (Michele, 2026-10-23).
  const showing = !previewed ? undefined : previewed.draft && !justAdded ? { text: "Draft · not in your bank yet", draft: true }
    : { text: isLatest || justAdded ? "In your bank · current" : `Version ${previewed.number} · not the current one`, draft: false };

  const pickVersion = (v: Version) => {
    setAddedFor("");   // the Next bar was about the moment it went in: another version moves on from it
    navigate(v.draft ? draftHref(bank, path) : questionHref(bank, path, v.latest ? undefined : v.number));
  };
  // The menu lists one draft (its newest save), above the bank's versions.
  const firstDraft = list?.findIndex((v) => v.draft) ?? -1;
  const menuVersions = list?.filter((v, i) => !v.draft || i === firstDraft) ?? [];

  const download = <MoodleDownload target={{ kind: "questions", bank, paths: [path] }} />;
  const edit = shown && !justAdded ? editHref(bank, path, shown.number) : editHref(bank, path);
  const draftName = draftItem?.titles[path] || item?.title || "";
  // A draft with nothing written yet (only a plan, or nothing at all): the AI carries on, or you write it.
  const unwrittenSteps = (branch: string) => ({
    carry_on_with_ai: <CarryOnButton bank={bank} branch={branch} path={path} />,
    // A new question: the blank form fills in the draft's own question. One already in the bank: the editor.
    write_myself: item ? false as const : hrefFor("blank_question", { bank }, { draft: path, name: draftName }),
    edit: item ? editHref(bank, path) : false as const,
    its_plan: planHref(bank, path, branch),
  });
  // Mark as reviewed (#28): the person approves the bank's version they are looking at; the server refuses
  // when the bank holds a newer one than the page showed (its version count).
  const markReviewed = () => {
    return api.markReviewed(bank, path, item?.version_count ?? null).then(
      () => { reread(); toast("Marked as reviewed: this version, in your bank.", true); },
      (e) => toast(e instanceof ApiError ? e.detail : String(e), false),
    );
  };
  const restore = () => {
    if (!shown) return undefined;
    return api.restore(bank, path, shown.number).then(
      () => {
        forgetBankWork(bank);
        reread();
        toast(`Version ${shown.number} is back, as a draft. Add it to your bank when you're happy with it.`, true);
        navigate(`${questionHref(bank, path)}?v=draft`);
      },
      (e) => toast(e instanceof ApiError ? e.detail : String(e), false),
    );
  };
  // Add to bank's check, made while the draft is being read.
  const [ready, readyTests] = useReadyToAdd(view === "draft" && draftBranch && shown && prepared.prepared && !addWaits(atWork) ? `${bank}|${draftBranch}|${shown.commit}` : "",
    () => workApi.draftReady(bank, draftBranch!).then((r) => (r.unreachable || !r.checked ? null : { passed: !r.failing, tests: r.tests })), 1200);
  const steps = added ? (
    <NextSteps page="question" state={addedSet.length ? "added_set" : "added"} vars={{ name: title, count: `${addedSet.length} questions` }} params={{ bank, path }}
      on={{ edit, back_to_origin: (arrived as { added?: number } | null)?.added ? false : undefined,   // Write another is the same page
        download_for_moodle: addedSet.length ? <MoodleDownload target={{ kind: "questions", bank, paths: addedSet }} label={`Download all ${addedSet.length} for Moodle`} /> : download }} />
  ) : view === "bank" && shown ? (
    item?.open_branches.length
      ? <NextSteps page="question" state="draft_open" params={{ bank, path }} on={{ download_for_moodle: download }} />
      : <NextSteps page="question" state="bank" params={{ bank, path }}
          on={{ edit, change_with_ai: hrefFor("new_question", { bank }, { change: path }), improve: <ImproveButton bank={bank} paths={[path]} />, download_for_moodle: download,
                mark_reviewed: item && item.review?.state !== "reviewed" ? markReviewed : false }} />
  ) : view === "old" ? (
    <NextSteps page="question" state="old_version" params={{ bank, path }} on={{ edit, restore_version: restore }} />
  ) : view === "draft" && draftBranch ? (
    <NextSteps page="question" state="draft" params={{ bank, path }}
      on={{
        add_to_bank: <AddToBank target={{ kind: "draft", bank, branch: draftBranch }} titles={set.length ? set.map(nameInSet) : [title]} announce={set.length > 1} disabled={addWaits(atWork)}
          label={set.length ? `Add all ${set.length} to bank` : undefined}
          share={{ bank, paths: set.length ? set : [path] }}
          reading={!draftsKnown} closes={draftItem?.requests.filter((r) => r.closes).map((r) => r.number) ?? []}
          others={draftItem ? draftItem.working.filter((login) => login !== me).map((login) => personName(login, me)) : []}
          onDone={(result) => {
            setDescriptionChecks(descriptionChecksOf(result).filter((c) => c.path === path));
            setAddedFor(`${bank}|${path}`);
            setAddedSet(set);
            setVersionsRound((r) => r + 1);
            navigate(questionHref(bank, path), { replace: true });
          }} />,
        carry_on_with_ai: <CarryOnButton bank={bank} branch={draftBranch} path={path} />,
        improve: <ImproveButton bank={bank} paths={set.length ? set : [path]} />,
        edit,
        // Before it goes in, not after: it was only at the foot of the versions' menu (T58, 2026-12-31).
        what_changed: count && shown ? () => setComparing(shown) : false,
        // The draft's own file, before it is in the bank: a teacher in a hurry wants it in Moodle now (blind test, 2026-12-28).
        download_for_moodle: <MoodleDownload target={{ kind: "questions", bank, paths: set.length ? set : [path], branch: draftBranch }} />,
      }} />
  ) : view === "plan_only" && draftBranch ? (
    <NextSteps page="question" state="draft_plan_only" params={{ bank, path }} on={unwrittenSteps(draftBranch)} />
  ) : view === "nothing_yet" && draftBranch ? (
    <NextSteps page="question" state="draft_empty" params={{ bank, path }} on={unwrittenSteps(draftBranch)} />
  ) : null;

  return (
    <div className="page">
      <div className="qpage qpage--single">
        <div className="qmain">
          <div className="qhead-bar">
            <BackLink to={hrefFor("questions", { bank })} label={pageById("questions").label} />
            <div className="qtitle-row">
              <div className="page-head__title">
                <h1 className="t-h1">{title}</h1>
                <div className="row-s">
                  {/* Beside a draft on screen, the bank's version is the other one: "In your bank" and "not in your bank yet" stood side by side. */}
                  {count ? <Badge tone={view === "draft" ? "" : "success"}>{view === "draft" ? `Your bank keeps v${count} until you add this` : `In your bank · v${count}`}</Badge> : null}
                  {view === "draft" ? <ReadyChip ready={ready} tests={readyTests} failing={set.length ? "STACK's check fails for some of them" : "STACK's check fails: Add to bank says why"} /> : null}
                  {/* Said as a place, on the same line: under the tags, bare, it read as one more of them (2026-12-30). */}
                  {item ? <span className="muted small">{item.category ? `in ${item.category}` : categoryOf(item)}</span> : null}
                  {/* Whether the bank's current version was reviewed (#28). */}
                  {item ? <ReviewBadge review={item.review} /> : null}
                  <span className="muted small">{item ? item.idnumber ?? "" : ""}</span>
                  {item ? <Tags tags={item.tags} inline /> : null}
                </div>
                {/* The bank's version: a Community or a Private question, and the button that changes it (work/sharing.tsx). */}
                {item && view === "bank" ? <SharingToggle bank={bank} path={path} /> : null}
              </div>
              <div className="btn-group">
                {menuVersions.length > 1 && shown && previewed ? (
                  <MenuButton
                    id="versions"
                    right
                    items={[...menuVersions.map((v) => ({
                      text: v.draft ? "Draft · not in your bank yet" : `Version ${v.number}${v.latest ? " · current" : ""}`,
                      hint: shortDate(v.date),
                      checked: v.draft ? !!shown.draft : v.number === shown.number,
                      onSelect: () => pickVersion(v),
                    })), ...(shown.number > 1 ? ["sep" as const, {
                      text: shown.draft ? "What changed in this draft" : `What changed in version ${shown.number}`, icon: "eye", explain: "What changed",
                      onSelect: () => setComparing(shown),
                    }] : [])]}
                    button={(open, toggle) => (
                      <Button size="sm" kind="quiet" icon="clock" onClick={toggle} expanded={open} haspopup="menu">
                        {shown.draft ? "Draft · not in your bank yet"
                          : isLatest ? `History: version ${shown.number} of ${count}` : `History: version ${shown.number} of ${count}, an older one`}
                        <Icon name="chev-down" />
                      </Button>
                    )}
                  />
                ) : count === 1 && view === "bank" ? <Button size="sm" kind="quiet" icon="clock" disabled reason="This is its first version. Each change you add to the bank is kept here, and you can go back to any.">History</Button> : null}
                <QuestionMenu bank={bank} path={path} planTo={planHref(bank, path, onDraft ? draftBranch : null)}
                  shown={shown ? { words: shown.draft ? "The draft, not in your bank yet" : `Version ${shown.number}${isLatest ? ", the current one" : ""}`, commit: shown.commit } : null}
                  draftUrl={onDraft ? draftItem?.url : undefined} draftBranch={view === "draft" ? null : draftItem?.branch}
                  discard={view === "draft" && draftBranch ? () => setDiscarding(true) : undefined} />
                {comparing ? <VersionChangesDialog bank={bank} path={path} commit={comparing.commit} draft={comparing.draft} onClose={() => setComparing(null)} /> : null}
                {discarding && draftBranch ? <DiscardDraftDialog bank={bank} branch={draftBranch} name={title} onlyPath={newInSet ? path : ""} onClose={() => setDiscarding(false)}
                  onStarted={() => navigate(newInSet ? draftHref(bank, nextInSet) : item ? questionHref(bank, path) : hrefFor("questions", { bank }))} /> : null}
              </div>
            </div>
            {steps}
            {set.length && draftBranch ? (
              <nav className="row-s" aria-label="Written together">
                <span className="small muted">{set.length} written together:</span>
                {set.map((p) => p === path ? <b key={p} className="small" aria-current="page">{nameInSet(p)}</b>
                  : <Link key={p} className="small" to={draftHref(bank, p)}>{nameInSet(p)}</Link>)}
                <Button size="sm" onClick={() => navigate(draftHref(bank, nextInSet))}>Next</Button>
                <PrintSheet target={{ bank, paths: set, branch: draftBranch }} kind="quiet" size="sm" />
              </nav>
            ) : null}
            {added ? <DescriptionCheck bank={bank} checks={descriptionChecks} onApplied={() => setDescriptionRound((r) => r + 1)} /> : null}
            {draftRoad ? (
              <div className="road-row"><Road current={draftRoad.current} made={draftRoad.made} end={end} /></div>
            ) : end && (view === "bank" || view === "old") ? (
              <>
                <div className="road-row"><Road current="bank" made="bank" end={end} /></div>
                <RoadNoteOnce />
              </>
            ) : null}
            <QuestionWork bank={bank} path={path} />
            {view === "old" && shown ? (
              <div className="version-bar" role="status">
                <Icon name="clock" />
                <span className="grow">You're looking at version {shown.number}, not the current one.</span>
                {count ? <Button size="sm" onClick={() => navigate(questionHref(bank, path))}>Go to current</Button> : null}
              </div>
            ) : null}
          </div>

          {view === "reading" ? (
            <p className="row-s muted" role="status"><span className="spinner" aria-hidden="true" />Opening the draft…</p>
          ) : null}

          {/* Where a draft stands (2026-10-23): its plan above its preview, folded; open when the plan is all there is. */}
          {(view === "draft" || view === "plan_only") && draftBranch
            ? <PlanCard bank={bank} path={path} branch={draftBranch} open={view === "plan_only"} saves={0} /> : null}
          {/* The bank's version (2026-11-29): what the question is, folded under its first line, above the preview. */}
          {view === "bank" ? <PlanCard key={descriptionRound} bank={bank} path={path} branch={null} open={false} saves={0} description /> : null}

          {versionsError ? (
            <ErrorCard
              title={versionsError.status === 502 ? "We couldn't read this question's history." : "We couldn't open this question."}
              safe="Nothing was changed."
              actions={<Button onClick={() => setVersionsRound((r) => r + 1)}>Try again</Button>}
              details={`${versionsError.status || "no answer"}: ${versionsError.detail}`}
            />
          ) : !list && beingReadAgain(bank, path) ? (
            // The preview kept from before the change stood here with its old mark, as if nothing had gone in (T58, 2026-12-31).
            <p className="row-s muted" role="status"><span className="spinner" aria-hidden="true" />Reading the question as it is in your bank now…</p>
          ) : view === "reading" || view === "plan_only" || view === "nothing_yet" ? null : (
            // Kept by the shell, so Edit moves this same preview into the editor (shell/Keep.tsx);
            // hidden or in its own window, a line instead (preview/previewPlace.tsx).
            <PreviewPlace title={title}>
              <StudentPreview prepared={prepared.prepared} error={prepared.error} onRetry={prepared.retry}
                onExpired={prepared.expired} versionKey={previewed ? previewKey(bank, path, previewed.number) : ""}
                questionKey={questionPreviewKey(bank, path)} typedKey={questionPreviewKey(bank, path)} showing={showing} />
            </PreviewPlace>
          )}
        </div>
      </div>
    </div>
  );
}

/* The draft on this question: the one on `branch` when the version shown names it, else the first that changes it. */
/* Where a draft stands on its road, from what it holds (see the page's road note above). */
function roadOf(holds: string[]): { made: RoadMade; current: string } | null {
  const written = holds.includes("questions");
  if (holds.includes("plan")) return { made: "ai", current: written ? "review" : "build" };
  // Written, with no plan: whether STACK has checked it isn't in the draft, and "Check with STACK (current step)" over one
  // the AI had just checked read as something left to do (T17, 2026-12-29). Add to bank checks it anyway.
  return written ? null : { made: "hand", current: "write" };
}

/*
 * The road's one line of explanation, shown once (D4, decided 2026-10-07: "the road
 * flag shows once, not on every question"). Remembered in this browser; if the
 * browser can't remember, it simply shows again.
 */
const ROAD_NOTE_KEY = "road-note-seen";
function RoadNoteOnce() {
  const [show] = useState(() => {
    try {
      if (localStorage.getItem(ROAD_NOTE_KEY)) return false;
      localStorage.setItem(ROAD_NOTE_KEY, "1");
    } catch { /* storage blocked: show it */ }
    return true;
  });
  if (!show) return null;
  return (
    <p className="road-note" role="note">
      <Icon name="info" />
      <span>How a question already in your bank was made isn't recorded, so its road starts at In your bank.
        It ends where the bank is used.</span>
    </p>
  );
}

/*
 * The shown version, put on this tab's sitting and prepared for STACK. Each step
 * needs the one before: the sitting (made when the tab opened), the version on
 * it (a record number), then the prepared preview (an id, its variants and
 * languages). Nothing at all while `version` is null.
 *
 * One request does all three and brings the first variant's render too (2026-11-10:
 * they were three requests in a row, each waiting for a free connection while slower
 * reads held them, and a question took up to 70 s to show). The render waits in
 * previewMemory.ts for StudentPreview, which then shows it without asking again.
 *
 * A version opened before in this run is shown at once, from previewMemory.ts (2026-11-10: going
 * back to a question waited on these requests again, 1-2.7 s), and still opened on the server
 * meanwhile: that puts it on the sitting, so the chat hears what is on screen.
 */
function usePreparedVersion(bank: string, path: string, version: Version | null) {
  const sitting = useSitting();
  const [state, setState] = useState<{ prepared: Prepared | null; error: ApiError | null; key: string }>({ prepared: null, error: null, key: "" });
  // The server forgot the prepared question (410): prepare it again, once per version. A
  // second 410 for the same version is shown as an error, never a loop of re-prepares.
  const expiredFor = useRef("");
  const [expiredTwice, setExpiredTwice] = useState("");
  const versionId = version ? versionIdOf(bank, path, version.commit) : "";
  // How many times this version was prepared again (Try again, a 410). Counted for the version it
  // was for: the page stays mounted from one question to the next, and another question starts at 0.
  const [retried, setRetried] = useState({ versionId: "", times: 0 });
  const round = retried.versionId === versionId ? retried.times : 0;
  const prepareAgain = () => setRetried((r) => ({ versionId, times: (r.versionId === versionId ? r.times : 0) + 1 }));
  const key = version ? `${versionId}|${round}` : "";
  // Not after a retry or a 410: those must prepare it afresh, and draw it again.
  const before = round === 0 && versionId ? openedBefore(versionId) : null;
  useEffect(() => {
    if (!version || !sitting.id) return;
    let live = true;
    // By its commit, not its place in the list: a draft made or discarded meanwhile moves the places, and the page showed the
    // discarded draft as "In your bank" (tester T29, 2026-12-31).
    api.openVersion(sitting.id, bank, path, version.commit, preferredPreviewLanguage())
      .then(
        ({ prepared, render }) => {
          keepFirstRender(prepared.preview_id, render);
          // The same question as shown already (opened before, or back from the editor): the same
          // object, so the preview on screen isn't drawn again.
          const shown = before?.preview_id === prepared.preview_id ? before : prepared;
          rememberOpened(versionId, shown);
          if (live) setState({ prepared: shown, error: null, key });
        },
        (error) => live && setState({ prepared: null, error: error instanceof ApiError ? error : new ApiError(0, String(error)), key }),
      );
    return () => { live = false; };
    // `key` names everything this depends on.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, sitting.id]);
  const current = state.key === key;
  return {
    prepared: current ? state.prepared : before,
    error: sitting.error ?? (expiredTwice === versionId && versionId
      ? new ApiError(410, "The preview keeps expiring on the server. Try again in a moment.")
      : current ? state.error : null),
    retry: () => { expiredFor.current = ""; setExpiredTwice(""); prepareAgain(); },
    expired: () => {
      if (expiredFor.current === versionId) { setExpiredTwice(versionId); return; }
      expiredFor.current = versionId;
      prepareAgain();
    },
  };
}

/* A set's questions as they were asked for ("getting harder"), from the chat that wrote them; without it, by name. */
function inOrder(questions: string[], events: { event?: string | null; details?: Record<string, unknown> | null }[]): string[] {
  const told = events.findLast((e) => e.event === "bank_changed" && Array.isArray(e.details?.set) && e.details.set.some((p) => questions.includes(String(p))));
  const asked = ((told?.details?.set ?? []) as unknown[]).map(String);
  const place = (p: string) => (asked.includes(p) ? asked.indexOf(p) : asked.length);
  return [...questions].sort((a, b) => place(a) - place(b));
}
