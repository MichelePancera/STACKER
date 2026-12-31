/*
 * Edit by hand (plan 3.3; mockup screens/editor.js): the question as a form with Moodle's
 * sections in Moodle's order, each folded with a summary; the question tests folded
 * together; Undo and Back to last save on every box; the student preview beside it,
 * built from the edit as it stands (not saved anywhere); Check with STACK; Save draft;
 * Add to bank; Download for Moodle. Its road: Write → Check with STACK → In your
 * bank (→ In Moodle, for a bank Moodle's gitsync plugin manages).
 *
 * WHAT'S NEXT (docs/ui_restructure.md 4.2 and 8.7): the page's states are in next/editor.json.
 * Add to bank (the shared AddToBank) is the one filled button in the head, drawn off with its
 * reason in words while there is nothing it can add (no question text, it doesn't build,
 * nothing changed). After Add the page stays and shows a Next bar: Download for Moodle, back
 * to where you came from, Write another. "Done editing" and the unsaved-changes dialog go back
 * where you came from too (an issue, the question, New question), as the back link does. Any
 * other way out with unsaved changes (the top bar, the browser's Back, the chat) asks the same
 * question first (shell/leaveGuard.tsx).
 * A blank form opens calm: the question text, the model answer and node 1 open, and no red
 * until something is really wrong.
 *
 * WHAT THE PAGE HOLDS AND WHAT IT DOESN'T: the page keeps each section's text (the editor
 * store's boxes, agents/editor_store.py) and sends them with the record number the server
 * gave it; the server looks the question up, builds, checks and saves. The PRT and
 * INPUT/QTEST forms are the server's (webapp/server/editor.py). Nothing is saved, sent or
 * billed until Save draft or Add to bank, and no AI runs here.
 *
 * The ID number, specific feedback, description, tags and deployed variants aren't in the
 * fields view: they travel as sections of their own (agents/question_details.py).
 *
 * The address names the question and the version opened (?v=3), as the question page's.
 */
import { PREVIEW_WIDTH, ResizeHandle } from "../components/ResizeHandle";
import { useCallback, useEffect, useLayoutEffect, useMemo, useReducer, useRef, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router";
import { api, ApiError, type CheckResult, type Fields, type Prepared, type SaveChoice, type SaveOption, type Section, type Version, type DescriptionCheckAsk } from "../api";
import { categoryOf, draftHref, editHref, fallbackTitle, versionWords, forgetBankListing, questionHref, rememberAdded, rememberName, useBankQuestions, useBanks } from "../bankData";
import { NextSteps } from "../components/NextSteps";
import { verbLabel } from "../components/nextActions";
import { BackLink, Badge, Button, Dialog, ErrorCard, Icon, IconButton, MenuButton, Road, useToast, type RoadEnd } from "../components/ui";
import { editReducer, isChanged, nameIn, sectionsOf, type Box, type EditAction } from "../editor/editState";
import { BroughtBackLine } from "../editor/BroughtBack";
import { handOverEdits, useKeptEdits } from "../editor/keptEdits";
import { EditorSection } from "../editor/EditorSection";
import { formChangesSettled } from "../editor/forms";
import { CodeBox, CommitInput, CommitTextarea, Field, ReadOnly } from "../editor/fields";
import { OptionsForm, SettingField, settingsEdit } from "../editor/SettingsForm";
import { InputSection, QuestionTests } from "../editor/KeyedSection";
import { PrtSection } from "../editor/PrtSection";
import { NameAndPlace, nameFrom } from "../editor/NameAndPlace";
import { rememberRoad } from "../components/NewRoads";
import { rememberNewCategory } from "../work/newCategory";
import { formChosen, opensInAllFields, useAllFields } from "../editor/whichForm";
import { WhichFields } from "../editor/WhichFields";
import { FormPlace, openFormWindow, useFormWindow } from "../editor/formWindow";
import { OwnWindowButton, OwnWindowTip } from "../shell/OwnWindow";
import { ImproveButton } from "../work/Improve";
import { ReadyChip, useReadyToAdd } from "../work/readyToAdd";
import { useDesktopSettings } from "../settings/parts";
import { inline } from "../chat/ChatPanel";
import { TestsTried } from "../work/TestsTried";
import { WordsForm } from "../editor/WordsForm";
import type { ShortFormData } from "../api";
import { EMPTY_FORM, hasWords, ShortForm, type ShortFormState } from "../editor/ShortForm";
import { formWords, hasQuestionText, undefinedAnswers } from "../editor/words";
import { MoodleDownload, useMoodleDownload } from "../moodle/MoodleDownload";
import { handedOverPreview, previewKey, questionPreviewKey } from "../preview/previewMemory";
import type { TriedAnswer } from "../preview/SeveralAnswers";
import { notAnswering, StudentPreview, type Drawn } from "../preview/StudentPreview";
import { stepsBackTo, useCameFrom } from "../shell/backTrail";
import { VersionChangesDialog } from "../work/VersionChanges";
import { Keep, useKeptWindows } from "../shell/Keep";
import { useLeaveGuard } from "../shell/leaveGuard";
import { hrefFor, pageAt } from "../shell/pages";
import { PREVIEW_ID, setPreviewHidden, usePreviewPlace } from "../preview/previewPlace";
import { useSitting } from "../sitting";
import { useScreen } from "../chat/useChat";
import { AddToBank, offersAnyway } from "../work/AddToBank";
import { DescriptionCheck, descriptionChecksOf } from "../work/DescriptionCheck";
import { draftConfirm, findDraft } from "../work/todo";
import { addWaits, saveWaits, sendWaits, SENT_TO_PLANNER, useDraftAtWork } from "../work/draftAtWork";
import { useSecondLook } from "../work/secondLook";
import { personName, useDrafts } from "../work/workData";
import { APP_NAME } from "../shell/appName";


/* The blank form's "version": a question that isn't in the bank yet. */
const BLANK_VERSION: Version = { index: -1, number: 0, latest: false, draft: false, label: "", date: "", ref_label: "", subject: "", commit: "" };

/* What the address carries when Add to bank moved a blank form to its question's own editor. */
/* `open`, `checked`: a new question's form moves to its draft's own page once saved; what was unfolded and STACK's answer
   go with it (a STACK expert had to open Deployed variants again after each save, 2026-12-30). */
interface Arrived { added?: number; open?: Record<string, boolean>; checked?: { key: string; result: CheckResult } }

/* A refusal in the form's words, with `keep` added only when it doesn't already say nothing was changed or lost. */
function refusalLine(detail: string, keep: string): string {
  detail = formWords(detail);
  return /nothing was (changed|lost)/i.test(detail) ? detail : `${detail} ${keep}`;
}

/*
 * `blank`: the hand road of + New question (/banks/<bank>/new/write?cat=&name=): a blank
 * question shaped as Moodle's form starts one (agents/new_question.py). Its first Save
 * draft makes its draft in the bank, and the page moves to that draft's own editor; Add to
 * bank moves it there too, with its Next bar.
 * It opens on the short form (editor/ShortForm.tsx, 2026-12-29): text, right answer, usual
 * mistakes; code writes the sections below, which "All the fields" shows. Once something is
 * changed there, the short form can't be gone back to: it would write over it.
 * With &copy=<path> (Make a copy, in a question's menu) it starts as that question, under a name of its own, with
 * Just the words and All the fields in place of the short form.
 * With &draft=<path> (Start working on this on an issue), the draft already exists with
 * an empty question at <path>, and the first save fills that one in.
 */
export function EditorPage({ blank = false }: { blank?: boolean }) {
  const params = useParams();
  const bank = params.bank ?? "";
  // A blank question's path is the server's choice, from its category and name.
  const [blankPath, setBlankPath] = useState("");
  const path = blank ? blankPath : params["*"] ?? "";
  const [search, setSearch] = useSearchParams();
  const copying = blank ? search.get("copy") ?? "" : "";
  const location = useLocation();
  const navigate = useNavigate();
  const toast = useToast();
  // Where "Done editing" goes: the page you came from (an issue, the question, New question), as the back link does.
  const cameFrom = useCameFrom();
  const sitting = useSitting();
  const { listing } = useBankQuestions(bank);
  const { banks } = useBanks();
  const item = listing?.questions.find((q) => q.path === path) ?? null;
  const layout = banks?.find((b) => b.name === bank)?.layout;
  const end: RoadEnd = layout === "gitsync" ? "moodle" : "";

  // Its author's second look put details right while it was open here: read again (below), unless something is typed in it.
  const secondLook = useSecondLook(bank, path);
  const secondLookNow = useRef(secondLook.written);
  useEffect(() => { secondLookNow.current = secondLook.written; });
  const readAt = useRef(0);   // how far it had written when the versions were asked for: what it wrote while they came counts as new

  // --- Which version is edited: the one asked for (?v=), else the open draft, else the current one.
  const [versions, setVersions] = useState<Version[] | null>(null);
  const [versionsError, setVersionsError] = useState<ApiError | null>(null);
  const readVersions = useCallback(() => {
    readAt.current = secondLookNow.current;
    return blank ? Promise.resolve(setVersions([])).then(() => [] as Version[]) : api.versions(bank, path).then(
      (r) => { setVersions(r.versions); setVersionsError(null); return r.versions; },
      (e) => { setVersionsError(e); return null; },
    );
  }, [bank, path, blank]);
  useEffect(() => { readVersions(); }, [readVersions]);
  const asked = Number(search.get("v"));
  const opened = blank ? BLANK_VERSION : versions ? versions.find((v) => v.number === asked) ?? versions[0] ?? null : null;
  const inBank = versions?.filter((v) => !v.draft).length ?? 0;
  // An older version of the bank's, opened from its page (?v=1): added as it is, it becomes the
  // current one again (the walk round of 2026-10-30: it said "no change from the bank's version").
  const current = versions?.find((v) => v.latest && !v.draft) ?? null;
  const older = !blank && !!opened && !opened.draft && !opened.latest && !!current;

  // --- The question on the sitting, and its sections in the editor.
  const [record, setRecord] = useState<{ seq: number; fields: Fields } | null>(null);
  const [loadError, setLoadError] = useState<ApiError | null>(null);
  const [boxes, reactDispatch] = useReducer(editReducer, [] as Box[]);
  const boxesNow = useRef<Box[]>([]);
  const dispatch = useCallback((action: EditAction) => {
    boxesNow.current = editReducer(boxesNow.current, action); // the reducer is pure: same result as React's
    reactDispatch(action);
  }, []);
  // Whether what's open is a draft (saved, not in the bank yet), and whether it was just added (as which version).
  const [onDraft, setOnDraft] = useState(false);
  // The draft Add to bank would add, when this edit is on one (or a blank form fills in an issue's
  // draft, ?draft=): its issues and the others on it, from the drafts list To do and the question
  // page read too, so Add to bank says "It closes issue #N" as it does there.
  const drafts = useDrafts(bank);
  const intoDraft = onDraft || (blank && !!search.get("draft"));
  const draftItem = intoDraft ? findDraft(drafts.data?.drafts ?? [], path, opened?.draft ? opened.ref_label : null) : null;
  const confirm = draftItem ? draftConfirm(draftItem, drafts.data?.me ?? "") : { closes: [], others: [] };
  // The conversation on this draft, if any (issue #63): while it works, Save draft waits; while it
  // is on the draft at all, Add to bank waits (add from its review). The server refuses the same way.
  const atWork = useDraftAtWork(bank, draftItem?.branch, sitting.id);
  const saveWait = saveWaits(atWork);
  const arrived = (location.state as Arrived | null)?.added;
  const [namingNow, setNamingNow] = useState(false);   // named in Add to bank's own question, which stays until it is in
  const [justAdded, setJustAdded] = useState(typeof arrived === "number");
  // Changed by hand, its description is checked once it is in (work/DescriptionCheck.tsx), under the Next bar.
  const [descriptionChecks, setDescriptionChecks] = useState<DescriptionCheckAsk[]>([]);
  const [comparing, setComparing] = useState(false);
  const [addedNumber, setAddedNumber] = useState(arrived ?? 0);
  // Which sections are unfolded: the question text always; on a blank form also Question
  // variables (where ta1 goes), the first input and the first tree, so its model answer and
  // node 1 show at once: the things to fill in first.
  const [open, setOpen] = useState<Record<string, boolean>>((location.state as Arrived | null)?.open ?? { text: true });
  // The record's number and the file's path as they are at this moment, for a save that waited (see `placing`).
  const seqNow = useRef(0);
  const pathNow = useRef("");
  if (!blank) pathNow.current = path;
  const show = useCallback((seq: number, fields: Fields) => { seqNow.current = seq; setRecord({ seq, fields }); }, []);
  /* `keep` is asked when the fields arrive: what the person wrote meanwhile, to put back over them. */
  const load = useCallback((seq: number, keep: () => Section[] | null = () => null) => api.fields(sitting.id!, seq).then((fields) => {
    const kept = keep();
    show(seq, fields);
    dispatch({ type: "load", sections: fields.sections });
    if (kept) dispatch({ type: "fill", sections: kept });
    setLoadError(null);
    return fields;
  }), [sitting.id, dispatch, show]);
  // A new question's name and category are in its address, and a change of either makes its file's path again. What is
  // written while that is on its way stays, and a save waits for it: it took the old name (found 2026-12-29).
  const placing = useRef<{ done: Promise<void>; end: () => void } | null>(null);
  const started = useRef("");
  // The short form, on a blank question: what the person wrote in it, and the question it makes.
  // Who said they write STACK questions starts where Moodle does: one never opened "All the fields", and took the short form for all there is (T30, 2026-12-31).
  const [shortPicked, setShort] = useState(() => !(formChosen() && opensInAllFields()));
  const [shortForm, setShortForm] = useState(EMPTY_FORM);
  const named = useRef(!!search.get("name"));   // by the person: until then its text names it
  // What was typed here and never saved, kept on this computer (editor/keptEdits.ts).
  const shortWords = blank && !copying && hasWords(shortForm);
  const kept = useKeptEdits<{ short: boolean; form: ShortFormData; name: string; cat: string }>(
    blank ? `${bank}|new|${copying}|${search.get("draft") ?? ""}` : `${bank}|${path}`, boxes,
    shortWords ? { short: shortPicked, form: shortForm, name: search.get("name") ?? "", cat: search.get("cat") ?? "" } : undefined);
  const { bringBack } = kept;
  useEffect(() => {
    if (!opened || !sitting.id) return;
    // A blank question is made once per visit: its path arriving must not make another.
    const which = blank ? `blank|${bank}|${search.toString()}` : `${bank}|${path}|${search.get("v") ?? ""}`;
    if (started.current === which) return;
    started.current = which;
    setOnDraft(opened.draft);
    // Another question (the chat can open one in this same page): "just added" only when Add to
    // bank brought the page here (a blank form, moved to its question's own editor).
    const added = (location.state as Arrived | null)?.added;
    setJustAdded(typeof added === "number");
    setAddedNumber(added ?? 0);
    setDescriptionChecks([]);  // they were about the question added before
    if (blank) {
      api.blank(sitting.id, bank, search.get("cat") ?? "", search.get("name") ?? "", search.get("draft") ?? "", copying, search.get("at") ?? "")
        .then(async (r) => {
          const placed = !!placing.current;
          if (started.current !== which) return;   // named or placed again meanwhile: the last one counts
          const fields = await load(r.seq, () => (!placed || !boxesNow.current.some(isChanged) ? null
            : sectionsOf(boxesNow.current).map((s) => (s.label === "SETTINGS" ? { ...s, body: s.body.replace(/^name:.*\n?/m, "") } : s))));
          if (started.current !== which) return;
          pathNow.current = r.relative_path;
          setBlankPath(r.relative_path);
          placing.current?.end();
          if (placed) return;   // the page is as the person has it
          const back = await bringBack(boxesNow.current, dispatch);
          if (back?.extra) {
            setShort(back.extra.short);
            setShortForm(back.extra.form);
            if (back.extra.name) named.current = true;
            place({ name: back.extra.name, cat: back.extra.cat || (search.get("cat") ?? "") });
          } else if (back) setShort(false);   // written in all the fields
          if (copying) return;   // written already: nothing to unfold for it
          const first = (kind: string) => fields.sections.map((s) => nameIn(s.label, kind)).find(Boolean);
          const input = first("INPUT"), prt = first("PRT");
          setOpen((all) => ({ ...all, vars: true, text: true, ...(input ? { [`in-${input}`]: true } : {}), ...(prt ? { [`prt-${prt}`]: true } : {}) }));
        })
        .catch((e) => { setLoadError(e); placing.current?.end(); });
      return;
    }
    api.previewVersion(sitting.id, bank, path, opened.index).then((r) => load(r.seq)).then(() => { if (started.current === which) return bringBack(boxesNow.current, dispatch); }).catch((e) => setLoadError(e));
    // `which` names what was asked for; it is checked above.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [opened, sitting.id, bank, path, load, search]);

  // The second look's own version is read again, unless something is typed in this one (a save then asks). One that arrived while
  // the page was opening was taken for the one on it, and Add to bank was then refused (T42, 2026-12-31).
  const shownAt = useRef({ path: "", written: 0 });
  const typing = boxes.some(isChanged);
  useEffect(() => {
    if (blank || !record) return;
    const before = shownAt.current;
    if (before.path !== path) shownAt.current = { path, written: readAt.current };
    if (secondLook.written <= shownAt.current.written || typing) return;
    shownAt.current = { path, written: secondLook.written };
    started.current = "";
    readVersions();
  }, [blank, path, record, secondLook.written, typing, readVersions]);

  const moodleFile = useMoodleDownload();
  // A question already written opens on its words, until the person picks All the fields; the choice is remembered.
  const [allFields, showFields] = useAllFields();
  const short = blank && shortPicked && !copying;   // saved or added, the page goes on as that question's own editor
  const words = !blank && !allFields;                 // "Just the words" on a question there is: one button, as the short form
  const [shortWaits, setShortWaits] = useState("Write the question first");
  const filled = useRef("");
  const onMade = useCallback((made: ShortFormState) => {
    setShortWaits(made.waits);
    if (!made.sections) return;
    dispatch({ type: "fill", sections: made.sections });
    filled.current = JSON.stringify(sectionsOf(boxesNow.current));
  }, [dispatch]);
  const place = (change: { name?: string; cat?: string }) => {
    const next = new URLSearchParams(search);
    for (const [k, v] of Object.entries(change)) { if (v) next.set(k, v); else next.delete(k); }
    if (next.toString() === search.toString()) return;
    if (!placing.current) {
      let end = () => {};
      const done = new Promise<void>((resolve) => { end = () => { placing.current = null; resolve(); }; });
      placing.current = { done, end };
    }
    setSearch(next, { replace: true });
  };
  const shortNow = useRef(false);
  shortNow.current = short && hasWords(shortForm);

  const sections = useMemo(() => sectionsOf(boxes), [boxes]);
  const key = useMemo(() => JSON.stringify(sections), [sections]);
  const changes = boxes.filter(isChanged).length;
  // A copy can be saved as it is: none of it is anywhere yet.
  const dirty = changes > 0 || (!!copying && !!record && !justAdded);

  // --- The preview, built from the edit as it stands.
  const addSections = useCallback((added: Section[]) => dispatch({ type: "add", sections: added }), [dispatch]);
  // The question page's preview of this version, shown until the edit's own is ready (see handOverPreview).
  // Its key is the question page's, so the preview it moves in keeps its variant (shell/Keep.tsx).
  const versionKey = previewKey(bank, path, search.get("v") ?? "");
  const typedKey = questionPreviewKey(bank, path);
  const handed = useMemo(() => blank ? null : handedOverPreview(versionKey), [blank, versionKey]);
  const preview = useEditPreview(sitting.id, record?.seq ?? null, sections, key, addSections, handed);
  const [drawn, setDrawn] = useState<Drawn>(null);

  // A blank form nobody has touched shows no build chip: a green "Builds" on an empty question read as
  // approval of it (polish A5, 2026-10-30). The first edit or the first Check with STACK brings it back,
  // for good on this form. The server still builds the blank form, so the preview shows.
  const [touched, setTouched] = useState(false);
  if (dirty && !touched) setTouched(true);

  // --- Check with STACK.
  const [check, setCheck] = useState<{ key: string; running: boolean; result?: CheckResult; error?: ApiError } | null>(() => {
    const checked = (location.state as Arrived | null)?.checked;
    return checked ? { ...checked, running: false } : null;
  });
  const checkNow = check && check.key === key ? check : null;
  const runCheck = () => {
    if (!record || !sitting.id) return;
    const asked = key;
    setTouched(true);
    setCheck({ key: asked, running: true });
    api.check(sitting.id, record.seq, sections).then(
      (result) => setCheck({ key: asked, running: false, result }),
      (error) => setCheck({ key: asked, running: false, error }),
    );
  };

  // --- Save draft, Add to bank, Download for Moodle.
  const [busy, setBusy] = useState<"save" | "add" | null>(null);
  const [failure, setFailure] = useState<{ what: string; error: ApiError } | null>(null);
  const [choosing, setChoosing] = useState<{ action: "save" | "add"; options: SaveOption[] } | null>(null);
  // Send to the Planner on its way (a hook, so above the page's early returns).
  const [sending, setSending] = useState(false);
  // Any way out with unsaved changes asks first; the boxes are read at the moment of the move
  // (boxesNow), so a save or "Throw them away" just before it lets it through.
  /* While the question is being added the page can be left: it goes on by itself (work/adding.ts), and what was typed is kept
     on this computer until it is in, so a refusal loses nothing. */
  const adding = useRef(false);
  const guard = useLeaveGuard(() => !adding.current && (boxesNow.current.some(isChanged) || shortNow.current));
  const gone = useRef(false);
  useEffect(() => { gone.current = false; return () => { gone.current = true; }; }, []);
  // Asked, and there is nothing left to lose (what was typed is as it was saved): on it goes. It said "You have 0 unsaved changes" (T41, 2026-12-31).
  const nothingLeft = guard.asking && !busy && !changes && !shortNow.current;
  useEffect(() => { if (nothingLeft) guardNow.current.leave(); }, [nothingLeft]);
  const guardNow = useRef(guard);
  useLayoutEffect(() => { guardNow.current = guard; });

  // Back where you came from: a step back through the history (the page comes back as it was
  // left), else its address; opened by address, the question (or, for a new one, your questions).
  const fallback = blank || !path ? hrefFor("questions", { bank }) : questionHref(bank, path);
  const backTo = cameFrom?.path ?? fallback;
  const goBack = () => {
    const steps = cameFrom ? stepsBackTo(cameFrom) : null;
    if (steps != null) navigate(steps);
    else navigate(backTo);
  };

  const after409 = (action: "save" | "add", e: ApiError) => {
    const data = e.data as { options?: SaveOption[] } | undefined;
    if (e.status === 409 && data?.options) { setChoosing({ action, options: data.options }); return true; }
    return false;
  };
  /* The question now on record `seq` becomes the last save; boxes changed since `sent` keep their text. */
  const settle = async (seq: number, sent: Section[]) => {
    const fields = await api.fields(sitting.id!, seq);
    show(seq, fields);
    dispatch({ type: "saved", sent, stored: fields.sections });
  };
  /* Wait for form changes still on their way (a box left by clicking the button), then what to send. */
  const ready = async () => {
    await formChangesSettled();
    while (placing.current) await placing.current.done;
    return sectionsOf(boxesNow.current);
  };
  /* What Add to bank and Download take: its number is read once `ready` has answered. */
  const target = <T extends object>(more: T) => ({ kind: "edit" as const, sitting: sitting.id!, get seq() { return seqNow.current; }, ...more });
  const asItIs = (): Arrived => ({ open, ...(checkNow?.result ? { checked: { key: checkNow.key, result: checkNow.result } } : {}) });
  const save = async (choice?: SaveChoice, then?: () => void) => {
    if (!record || !sitting.id) return;
    setBusy("save");
    setFailure(null);
    const sent = await ready();
    api.save(sitting.id, seqNow.current, sent, choice).then(async (r) => {
      if (!r.saved) { toast(r.status?.message || "Nothing changed: nothing to save."); return; }
      forgetBankListing(bank);
      // What is on the page is the newest there is: the second look, over meanwhile, was read again over the words just saved, and
      // they looked lost (T25, 2026-12-31).
      shownAt.current = { path, written: secondLookNow.current };
      await settle(r.seq!, sent);
      setOnDraft(true);
      setJustAdded(false);
      kept.forget();
      if (blank) {
        toast("Saved as a draft · just now", true);
        // Saved on the way out (the unsaved-changes dialog): leave, as asked. It used to move to
        // the draft's editor instead, so "Save draft" there never left the page.
        if (then) { then(); return; }
        // Its draft exists now: carry on in that draft's own editor.
        guard.letGo();
        rememberName(pathNow.current, title);
        const more = handOverEdits(`${bank}|${pathNow.current}`, boxesNow.current);
        navigate(short && !more ? draftHref(bank, pathNow.current) : editHref(bank, pathNow.current), { replace: true, state: asItIs() });
        return;
      }
      readVersions();
      // In a line, not a dialog to close: it opened over the work on the first save (testers, 2026-12-29).
      toast(inBank ? "Saved as a draft. Your bank keeps its version until Add to bank." : "Saved as a draft · just now", true);
      then?.();
    }).catch((e: ApiError) => { if (!after409("save", e)) setFailure({ what: "save your draft", error: e }); })
      .finally(() => setBusy(null));
  };
  /*
   * Add to bank: the shared AddToBank sends the form as it is now (sectionsForAdd keeps what it
   * sent, so the last-save mark can move to it). One click adds: the server checks with STACK
   * first and refuses in words; the page then stays and shows its Next bar. The confirm it
   * used to ask every time ("It becomes version 3…") is gone: the Next bar says the version.
   */
  const sentForAdd = useRef<Section[]>([]);
  const sectionsForAdd = async () => { const sent = await ready(); sentForAdd.current = sent; return sent; };
  const afterAdded = async (seq: number, sent: Section[]) => {
    forgetBankListing(bank);
    setFailure(null);
    kept.forget();
    if (blank) {
      rememberAdded(bank, [pathNow.current]);
      await settle(seq, sent).catch(() => {});   // so the page doesn't say "not saved yet" while the next one loads
      if (gone.current) return;
      const more = handOverEdits(`${bank}|${pathNow.current}`, boxesNow.current);
      // In the bank now as version 1: on to its own editor, as a save does (this address would
      // start a new blank question on a reload), where the Next bar shows.
      setJustAdded(true);
      setAddedNumber(1);
      guard.letGo();
      rememberName(pathNow.current, title);
      // From the short form, the question as students see it: a tester who had written two lines landed on 22 of
      // Maxima and wondered whether it was saved (2026-12-29). From all the fields, those fields.
      navigate(short && !more ? questionHref(bank, pathNow.current) : editHref(bank, pathNow.current), { replace: true, state: { added: 1, ...asItIs() } satisfies Arrived });
      return;
    }
    if (gone.current) return;
    await settle(seq, sent);
    setOnDraft(false);
    const listed = await readVersions();
    setAddedNumber(listed?.filter((v) => !v.draft).length ?? inBank + 1);
    setJustAdded(true);
  };
  /* A refusal of Add to bank: the "which draft?" choice, or the reason, in the form's words, above the form. */
  const addRefused = (e: ApiError) => {
    guardNow.current.stay();   // the reason is on this page
    if (after409("add", e)) return true;
    if (offersAnyway(e)) return false;  // its own tests fail: Add to bank lists them, with Add anyway
    setFailure({ what: "add it to your bank", error: e });
    // The merge failed after the draft was saved: reopen the draft from the bank, so the
    // next save goes to it (this page's record points at a branch folder the merge removed).
    // Or the draft moved on while it was open here, untouched: the draft as it is now is put on the page.
    const data = e.data as { committed?: boolean; moved?: boolean } | undefined;
    if (data && (data.moved || typeof data.committed === "boolean")) {
      const sent = sentForAdd.current;
      (async () => {
        forgetBankListing(bank);
        const listed = await readVersions();
        const draft = listed?.find((v) => v.draft);
        if (draft && sitting.id) {
          const opened = await api.previewVersion(sitting.id, bank, path, draft.index);
          await settle(opened.seq, data.committed ? sent : sectionsOf(boxesNow.current));
          setOnDraft(true);
        }
      })().catch(() => undefined); // the refusal is already on screen; reopening the draft is a bonus

    }
    return true;
  };
  /* Add to bank again, with the draft picked in the "which draft?" dialog. */
  const addChosen = async (choice: SaveChoice) => {
    if (!record || !sitting.id) return;
    setBusy("add");
    setFailure(null);
    const sent = await sectionsForAdd();
    api.add(sitting.id, seqNow.current, sent, choice).then((r) => afterAdded(r.seq, sent), (e: ApiError) => { addRefused(e); })
      .finally(() => setBusy(null));
  };

  const nameOnRecord = record?.fields.settings.name || item?.title || fallbackTitle(path);
  const formWindow = useFormWindow(nameOnRecord);
  // Ctrl+S saves the draft; leaving the page with unsaved changes asks the browser to check first.
  const saveRef = useRef(save);
  const dirtyNow = useRef(dirty);
  useEffect(() => { saveRef.current = save; dirtyNow.current = dirty; });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== "s") return;
      e.preventDefault();
      if (busy) return;
      // A box keeps its words until it is left, and the hand is still in it: left and entered again, so they are saved too.
      const at = (e.view?.document ?? document).activeElement as HTMLElement | null;
      if (at?.matches("input, textarea")) { at.blur(); at.focus(); }
      formChangesSettled().then(() => window.setTimeout(() => { if (dirtyNow.current || boxesNow.current.some(isChanged)) saveRef.current(); }));
    };
    const onLeave = (e: BeforeUnloadEvent) => { if (changes || shortNow.current) e.preventDefault(); };
    window.addEventListener("keydown", onKey);
    formWindow?.addEventListener("keydown", onKey);
    window.addEventListener("beforeunload", onLeave);
    return () => { window.removeEventListener("keydown", onKey); formWindow?.removeEventListener("keydown", onKey); window.removeEventListener("beforeunload", onLeave); };
  }, [dirty, changes, busy, formWindow]);

  // The header's height, so the preview column sits below it (--ed-head-h).
  const head = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const el = head.current;
    if (!el) return;
    const set = () => document.documentElement.style.setProperty("--ed-head-h", `${el.offsetHeight}px`);
    set();
    const watch = new ResizeObserver(set);
    watch.observe(el);
    return () => watch.disconnect();
  });

  // Hidden, or in its own window: the form takes the whole width (preview/previewPlace.tsx).
  const previewPlace = usePreviewPlace();
  const previewShown = previewPlace === "page";
  const previewDrawn = previewShown || previewPlace === "window";   // hidden: STACK isn't asked to draw it
  const keptWindows = useKeptWindows();
  const [renaming, setRenaming] = useState(!!search.get("rename"));
  const nameBefore = useRef("");   // for Escape: the name counts as it is typed (Add to bank waited for Enter: two testers, 2026-12-30)
  const title = settingsEdit(boxes.find((b) => b.label === "SETTINGS"), dispatch).get("name") || record?.fields.settings.name || item?.title || fallbackTitle(path);
  useEffect(() => { document.title = `Editing: ${title} · ${APP_NAME}`; }, [title]);
  useScreen({ page: "editor", bank_name: bank, relative_path: path || undefined, title,
    version: blank ? undefined : versionWords(opened), unsaved: dirty });

  // Add to bank's check, made as soon as the question can be drawn and the hand has rested: later on a form being written, and only
  // on the saved draft where STACK is Edinburgh's demonstration server, which many share.
  const edinburgh = !!useDesktopSettings().view?.stack.is_edinburgh;
  const settledNow = preview.for === key && !!preview.prepared && !preview.buildError && !preview.prepareError && (!previewDrawn || drawn === true);
  const mayBeAdded = !!record && !!sitting.id && settledNow && !busy && !justAdded && !secondLook.looking && !(short && shortWaits)
    && (dirty ? !edinburgh : onDraft || older) && !(checkNow?.running || checkNow?.result) && hasQuestionText(boxes.find((b) => b.label === "QUESTIONTEXT")?.body ?? "");
  const [addReady, readyTests] = useReadyToAdd(mayBeAdded ? key : "", () => api.readyToAdd(sitting.id!, seqNow.current, sections)
    .then((r) => (r.unreachable ? null : { passed: r.passed && !r.failing_tests.length, tests: r.tests })), dirty ? 3000 : 1200);

  if (versionsError || loadError || sitting.error) {
    const e = versionsError ?? loadError ?? sitting.error!;
    return (
      <div className="page">
        <BackLink to={fallback} label={blank ? "Questions" : title} />
        <ErrorCard title={e.status === 422 ? "This question can't be edited here." : "We couldn't open this question for editing."}
          safe={refusalLine(e.detail, "Nothing was changed.")}
          actions={<Button onClick={goBack}>{blank ? "Back" : "Back to the question"}</Button>} />
      </div>
    );
  }
  if (!record || !opened) {
    return <div className="page"><p className="row-s muted" role="status"><span className="spinner" aria-hidden="true" />Opening the editor…</p></div>;
  }

  const settings = record.fields.settings;
  const buildFails = !!preview.buildError && preview.for === key;
  const silent = previewDrawn ? drawn === "no answer" : !!preview.prepareError && notAnswering(preview.prepareError);
  const cantShow = preview.for === key && !buildFails && !silent && !!(preview.prepareError || (previewDrawn && drawn === false));
  const buildWhy = buildFails ? formWords(preview.buildError!.detail) : "";
  const checkPassed = !!checkNow?.result?.passed;
  const checkFailed = !!checkNow?.result && !checkNow.result.passed && !checkNow.result.unreachable;

  // The boxes, by kind, in the order the question has them.
  const box = (label: string) => boxes.find((b) => b.label === label);
  const inputs = boxes.filter((b) => nameIn(b.label, "INPUT"));
  const prts = boxes.filter((b) => nameIn(b.label, "PRT"));
  const tests = boxes.filter((b) => nameIn(b.label, "QTEST"));
  // What the student reads, and a model answer named ta1 that Question variables doesn't define yet.
  const written = hasQuestionText(box("QUESTIONTEXT")?.body ?? "");
  const undefinedNames = undefinedAnswers([box("QUESTIONVARIABLES")?.body ?? "", ...prts.map((b) => b.body)].join("\n"),
    [...inputs, ...prts].map((b) => b.body));

  /*
   * Where the page is, by next/editor.json: just added (a Next bar: on a bank Moodle syncs, it
   * says Moodle gets it at the next sync), the untouched blank form (a calm line, never red),
   * then what keeps it out of the bank, then a draft, an older version opened unchanged (no
   * Download for Moodle: it would hand over the older one while the bank holds the newer), or an
   * edit.
   */
  const linked = layout === "gitsync";
  const state = justAdded && !dirty ? (linked ? "added_linked" : "added")
    : short && (shortWaits || !dirty) ? "short"
    : short && !buildFails && written ? "short_ready"
    : blank && !dirty ? "blank"
      // An AI conversation on this draft: the way on is back to its Planner, not Add to bank (issue #63).
      : atWork.sitting ? "with_ai"
      : buildFails ? "doesnt_build"
        : !written ? "no_text"
          : undefinedNames.length ? "answer_undefined"
            : onDraft && !dirty ? (words ? "words" : "draft")
              : older && !dirty ? "older"
                : words && dirty ? "words" : "editing";
  const ended = state === "added" || state === "added_linked";
  /*
   * Send to the Planner (Michele, 2026-11-25: after editing the AI's draft, the way back to the
   * Planner wasn't clear among Save draft, Add to bank and the review's buttons). Saves the edit
   * when there is one, says so to the Planner in the chat (it gets exactly what changed), and
   * opens its conversation, where its answer comes.
   */
  const sendReason = busy === "save" ? "Saving the draft…" : sendWaits(atWork)
    ?? (buildFails ? "Fix what doesn't build first" : !written ? "Write the question text first" : undefined);
  const sendToPlanner = async () => {
    const to = atWork.sitting;
    if (!to) return;
    const tell = () => {
      setSending(true);
      api.command(to, { type: "reply", text: SENT_TO_PLANNER })
        .then(() => { guard.letGo(); navigate(hrefFor("conversation", { bank, sitting: to })); })
        .catch((e: ApiError) => setFailure({ what: "send your changes to the Planner", error: e }))
        .finally(() => setSending(false));
    };
    if (dirty) await save(undefined, tell);
    else tell();
  };
  // Why Add to bank is off, said beside it (the server refuses these too).
  const addReason = busy === "save" ? "Saving the draft…"
    : busy === "add" ? "Adding…"
      : addWaits(atWork) ? addWaits(atWork)
      : short && shortWaits ? shortWaits
      : buildFails ? "Fix what doesn't build first"
        // It came back on after Save draft, over "STACK can't show it", and was refused at the press (T25, 2026-12-30).
        : cantShow ? "STACK can't show it: fix that first"
        : !written ? "Write the question text first"
          : checkFailed ? "Fix what STACK's check found first"
            : !dirty && !onDraft && !older ? "Nothing to add: no change from the bank's version"
              : undefined;
  const roadAt = justAdded && !dirty ? "bank" : checkPassed ? "check" : "write";
  // The short form has one thing to do: the road's three steps are for the whole form.
  // Nor while writing: a strip whose first step is the one you are at says nothing, and beside "STACK accepts it" it read
  // as "not checked yet" (T17, 2026-12-30). It comes with the first step that is behind.
  const showRoad = !short && !words && roadAt !== "write" && (blank || dirty || onDraft || justAdded);
  // The Next bar's way back: not when it would lead where another step already goes (the
  // question: Open it in your bank; New question: Write another).
  const fromPage = cameFrom ? pageAt(cameFrom.path.split(/[?#]/)[0])?.page.id : undefined;
  const backStep = fromPage === "question" || fromPage === "new_question" || fromPage === "blank_question" || fromPage === "editor" ? false : undefined;
  // What Add to bank did, where a lecturer looks for it: right after (T28, 2026-12-30: "did it touch anything else?").
  const newest = versions?.findIndex((v) => !v.draft) ?? -1;
  // It went into the bank as "New question", and nothing had said so (T53, 2026-12-30).
  const unnamed = !short && (title.trim() === "New question" || namingNow);
  const steps = (
    <NextSteps page="editor" state={state} primaryLast={!ended}
      vars={{ reason: buildWhy, name: undefinedNames[0], number: addedNumber || inBank }}
      params={{ bank, path }}
      on={{
        add_to_bank: (
          <AddToBank target={target({ sections: sectionsForAdd, bank })}
            titles={[title]} disabled={addReason} announce={false} share={bank && path ? { bank, paths: [path] } : undefined}
            reading={intoDraft && !drafts.data && !drafts.error} closes={confirm.closes} others={confirm.others.map((login) => personName(login, drafts.data?.me ?? ""))}
            warning={undefinedNames.length || unnamed ? <>{undefinedNames.length ? <p>{`${undefinedNames[0]} isn't defined in Question variables, so students' answers would be compared with the bare name ${undefinedNames[0]}.`}</p> : null}
              {unnamed ? <NameNow name={namingNow ? title : ""} onName={(name) => { named.current = true; setNamingNow(true); if (nameAndPlace) place({ name }); else settingsNow.set("name", name); }} /> : null}</> : undefined}
            onDone={(result) => {
              if (result.kind !== "edit") return;
              setNamingNow(false);
              setDescriptionChecks(descriptionChecksOf(result));
              afterAdded(result.seq, sentForAdd.current);
            }}
            onAdding={(now) => { adding.current = now; }} onRefused={addRefused} />
        ),
        send_to_planner: (
          <Button kind="primary" icon="chat" loading={sending} loadingLabel="Sending…" disabled={!!sendReason}
            reason={sendReason} onClick={sendToPlanner}>{verbLabel("send_to_planner")}</Button>
        ),
        // What is only on this page is saved first: Improve reads the draft.
        improve: blank ? false : <ImproveButton bank={bank} paths={[path]} before={dirty ? (then) => { void save(undefined, () => { guard.letGo(); then(); }); } : undefined}
          wait={busy ? "One moment: the draft is being saved" : secondLook.looking ? "Its author is still taking a second look at it" : dirty && buildFails ? "Fix what doesn't build first" : dirty ? saveWait : undefined} />,
        download_for_moodle: <MoodleDownload target={target({ sections: ready })} />,
        see_changes: newest >= 0 && inBank > 1 ? () => setComparing(true) : false,
        back_to_origin: backStep,
      }} />
  );
  const badge = justAdded && !dirty ? <Badge tone="success">{`In your bank · v${inBank}`}</Badge>
    : dirty ? <Badge tone="unsaved">Your edit · not saved yet</Badge>
      : onDraft ? <Badge tone="draft">Draft · not in your bank yet</Badge>
        : blank ? <Badge tone="unsaved">New · not saved yet</Badge>
          : <Badge>{`Editing version ${opened.number}${opened.latest ? ", the current one" : older ? ` (the current one is ${current!.number})` : ""}`}</Badge>;
  // What the preview shows, in the same words as the badge (Michele, 2026-10-23).
  const showing = justAdded && !dirty ? { text: "In your bank", draft: false }
    : dirty ? { text: "Your edit · not saved yet", draft: true }
      : onDraft ? { text: "Draft · not in your bank yet", draft: true }
        : blank ? { text: "New · not saved yet", draft: true }
          : { text: opened.latest ? "In your bank · current" : `Version ${opened.number} · not the current one`, draft: false };
  const chip = blank && !touched ? null
    : checkNow?.running ? <span className="build-chip build-chip--busy"><span className="spinner" aria-hidden="true" />Checking…</span>
    : buildFails ? <span className="build-chip build-chip--bad"><Icon name="alert" />Doesn't build</span>
      // Put together is not accepted: STACK had refused to draw it, under this green tick (T25, 2026-12-29).
      : preview.for === key && silent ? <span className="build-chip build-chip--busy"><Icon name="alert" />STACK isn't answering</span>
      : cantShow ? <span className="build-chip build-chip--bad"><Icon name="alert" />STACK can't show it</span>
      : preview.for === key && preview.prepared && !previewDrawn ? <span className="build-chip build-chip--ok"><Icon name="check" />Builds</span>
      : addReady || checkNow?.result?.passed ? <ReadyChip ready={addReady || "passed"} tests={readyTests} onSee={runCheck} />
      : preview.for === key && drawn ? <span className="build-chip build-chip--ok"><Icon name="check" />Runs in STACK</span>
        : <span className="build-chip build-chip--busy">Building…</span>;

  const known = new Set(["QUESTIONVARIABLES", "QUESTIONTEXT", "GENERALFEEDBACK", "QUESTIONNOTE", "PENALTY", "SETTINGS", "IDNUMBER", "DESCRIPTION", "SPECIFICFEEDBACK", "TAGS", "DEPLOYED"]);
  const others = boxes.filter((b) => !known.has(b.label) && !nameIn(b.label, "INPUT") && !nameIn(b.label, "PRT") && !nameIn(b.label, "QTEST"));
  const typeInto = (label: string) => (body: string) => dispatch({ type: "type", label, body });
  const leave = (label: string) => (before: string) => dispatch({ type: "record", label, before });
  const change = (label: string) => (body: string) => dispatch({ type: "change", label, body });
  const addTest = () => {
    // The first test is most often the right answer; one more, a mistake: it ends on the tree's other side.
    const end = tests.some((t) => /EXPECT \w+: NODE0-T/.test(t.body)) ? "NODE0-F" : "NODE0-T";
    const numbers = tests.map((t) => Number(nameIn(t.label, "QTEST"))).filter((n) => Number.isFinite(n));
    const label = `QTEST ${Math.max(0, ...numbers) + 1}`;
    const body = ["DESCRIPTION: ", ...inputs.map((b) => `INPUT ${nameIn(b.label, "INPUT")}: `),
      ...prts.filter((p) => p.body.trim()).map((p) => `EXPECT ${nameIn(p.label, "PRT")}: ${end}`)].join("\n");
    dispatch({ type: "add", sections: [{ label, body }] });
    return label;
  };
  // Answers tried under the preview, as tests that expect what STACK said of them just now (T43, T48, 2026-12-30: "nothing is broken" had
  // only their own list of answers behind it). One already there is left alone.
  const keepAnswers = (tried: TriedAnswer[]) => {
    const inputsOf = (t: TriedAnswer) => Object.entries(t.answers).map(([name, typed]) => `INPUT ${name}: ${typed}`);
    const has = (t: TriedAnswer) => tests.some((b) => inputsOf(t).every((line) => b.body.split("\n").some((l) => l.trim() === line.trim())));
    const fresh = tried.filter((t) => !has(t));
    const last = Math.max(0, ...tests.map((t) => Number(nameIn(t.label, "QTEST"))).filter((n) => Number.isFinite(n)));
    if (fresh.length) dispatch({ type: "add", sections: fresh.map((t, i) => ({ label: `QTEST ${last + 1 + i}`, body: [`DESCRIPTION: ${t.typed}`, ...inputsOf(t),
      ...Object.entries(t.ended).map(([prt, e]) => `EXPECT ${prt}: ${e ? `NOTE=${e.note} SCORE=${e.score} PENALTY=${e.penalty}` : "NULL"}`)].join("\n") })) });
    toast(fresh.length ? `${fresh.length === 1 ? "1 question test" : `${fresh.length} question tests`} added: every Check with STACK tries ${fresh.length === 1 ? "it" : "them"} again.` : "They are question tests already.", true);
  };
  const textBox = (label: string, name: string, minRows = 3) => {
    const b = box(label);
    return b ? <CodeBox value={b.body} onType={typeInto(label)} onLeave={leave(label)} label={name} minRows={minRows}
      syntax={label === "QUESTIONVARIABLES" ? "cas" : "text"} /> : null;
  };
  const sec = (k: string, name: string, hint: string, summary: ReactNode, body: ReactNode, boxLabels: string[] = []) => (
    <EditorSection key={k} id={k} name={name} hint={hint} summary={summary} open={!!open[k]}
      onToggle={(o) => setOpen((all) => ({ ...all, [k]: o }))}
      boxes={boxLabels.map(box).filter((b): b is Box => !!b)} dispatch={dispatch}>{body}</EditorSection>
  );
  const lines = (label: string) => {
    const b = box(label);
    const n = b && b.body.trim() ? b.body.split("\n").length : 0;
    return n ? `${n} line${n === 1 ? "" : "s"}` : "empty";
  };
  // Beside the question's fields: its tags, ID number, variants... (agents/question_details.py).
  const detail = (label: string, name: string, stored: string, hint: string, long = false) => {
    const set = (v: string) => (box(label) ? dispatch({ type: "change", label, body: v }) : v.trim() ? dispatch({ type: "add", sections: [{ label, body: v }] }) : undefined);
    const value = box(label)?.body ?? stored;
    return <Field label={name} hint={hint}>{(id, d) => long ? <CommitTextarea id={id} describedBy={d} value={value} onCommit={set} /> : <CommitInput id={id} describedBy={d} value={value} onCommit={set} />}</Field>;
  };
  const settingsNow = settingsEdit(box("SETTINGS"), dispatch);
  // A new question's name and place, asked once: at the foot of a blank one, at the head of a copy, whose name is the first thing to change.
  const nameAndPlace = blank && !search.get("draft") ? (
    <NameAndPlace name={search.get("name") ?? ""} category={search.get("cat") ?? ""} questions={listing?.questions ?? []}
      onName={(name) => { named.current = !!name; place({ name }); }} onCategory={(cat) => { rememberNewCategory(bank, cat); place({ cat }); }} />
  ) : null;
  // The variants the short form made, until they are in the file.
  const seeds = box("DEPLOYED")?.body.split(" ").filter(Boolean) ?? settings.deployed_seeds;
  const dropVariant = (seed: number, shown: number[]) => {
    const body = (seeds.length ? seeds.map(Number) : shown).filter((s) => s !== seed).join(" ");
    if (box("DEPLOYED")) dispatch({ type: "change", label: "DEPLOYED", body });
    else dispatch({ type: "add", sections: [{ label: "DEPLOYED", body }] });
  };

  return (
    <div className="page editor-page">
      <div className="editor-head" ref={head}>
        <div className="editor-head__row">
          <div className="row">
            <DoneLink onBack={goBack} to={backTo} />
            {renaming && record && !nameAndPlace ? (
              <input className="input editor-head__name" aria-label="Question name" defaultValue={title} autoFocus onFocus={(e) => { nameBefore.current = title; e.target.select(); }}
                onChange={(e) => { const to = e.target.value.trim(); if (to) settingsNow.set("name", to); }}
                onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); if (e.key === "Escape") { settingsNow.set("name", nameBefore.current); e.currentTarget.blur(); } }}
                onBlur={() => setRenaming(false)} />
            ) : <h1 className="t-h2">{title}</h1>}
            {record && !nameAndPlace && !renaming ? <IconButton icon="edit" label="Rename" onClick={() => setRenaming(true)} /> : null}
            {badge}{secondLook.looking ? <span className="build-chip build-chip--busy" role="status" title="It works in STACK and is yours to use. Its author is putting some details right: they come in by themselves, unless you have started changing it."><span className="spinner" aria-hidden="true" />A second look is going on; you can use it now</span> : null}
            {changes && !short ? <>
              <span className="muted small">{changes === 1 ? "1 section changed" : `${changes} sections changed`}</span>
              <Button kind="quiet" size="sm" onClick={() => dispatch({ type: "restoreAll" })}>All back to last save</Button>
            </> : null}
          </div>
          <div className="row-s">{chip}</div>
        </div>
        {/* The form's own tools, then what's next (next/editor.json): its line on the left, Add to bank filled. */}
        <div className="editor-head__row editor-head__steps">
          <div className="btn-group">
            {previewPlace === "hidden" ? <Button size="sm" icon="eye" onClick={() => setPreviewHidden(false)}>Show preview</Button> : null}
            {previewPlace === "window" ? <Button size="sm" icon="eye" onClick={() => keptWindows?.bringBack(PREVIEW_ID)}>Bring the preview back</Button> : null}
            {short || state === "words" ? null : <Button kind="quiet" size="sm" loading={checkNow?.running} loadingLabel="Checking…" onClick={runCheck} disabled={buildFails}>Check with STACK</Button>}
            {!dirty && busy !== "save" ? null : <Button size="sm" loading={busy === "save"} loadingLabel="Saving…" disabled={!dirty || !!saveWait || (short && !!shortWaits)}
              reason={dirty ? saveWait : undefined} onClick={() => save()}>Save draft</Button>}
            {atWork.sitting ? <Button kind="quiet" size="sm" to={hrefFor("conversation", { bank, sitting: atWork.sitting })}>Open its conversation</Button> : null}
          </div>
          {/* The rest waits behind the dots, so that Add to bank stands out (Michele, 2026-12-31). */}
          {["short_ready", "words"].includes(state) ? (
            <MenuButton id="short-more" right items={[{ text: "Check with STACK, without adding it", icon: "check", onSelect: runCheck }]} button={(open, toggle) => (
              <button type="button" className="icon-btn" aria-label="More for this question" title="More" aria-haspopup="menu" aria-expanded={open} onClick={toggle}><Icon name="more" /></button>
            )} />
          ) : null}
          {/* An icon, and in sight: who wants only the file looked for it, behind the dots (T02, 2026-12-31). */}
          {["short_ready", "words", "editing", "draft", "answer_undefined"].includes(state)
            ? <IconButton icon="download" label={verbLabel("download_for_moodle")} onClick={() => moodleFile.start(target({ sections: ready }))} /> : null}
          {ended ? null : steps}
          {moodleFile.shown}
        </div>
        {showRoad ? <div className="road-row"><Road current={roadAt} passed={roadAt === "check"} made="hand" end={end} /></div> : null}
        {ended ? steps : null}
        {comparing && versions?.[newest] ? <VersionChangesDialog bank={bank} path={path} commit={versions[newest].commit} draft={false} onClose={() => setComparing(false)} /> : null}
        {ended ? <DescriptionCheck bank={bank} checks={descriptionChecks} /> : null}
        {kept.back && (dirty || shortWords) ? <BroughtBackLine at={kept.back.at} clashes={kept.back.clashes}
          onThrowAway={() => { dispatch({ type: "restoreAll" }); setShortForm(EMPTY_FORM); kept.forget(); }} /> : null}
        {failure ? (
          <ErrorCard title={`We couldn't ${failure.what}.`}
            safe={refusalLine(failure.error.detail, "Your edits are still here; nothing was lost.")}
            actions={<Button size="sm" onClick={() => setFailure(null)}>OK</Button>}
            details={(failure.error.data as { technical?: string } | undefined)?.technical} />
        ) : null}
        {checkNow && !checkNow.running ? <CheckBanner check={checkNow} tests={tests.filter((t) => t.body.trim()).length} /> : null}
      </div>

      {short ? null : <OwnWindowTip />}
      <div className={previewShown && !formWindow ? "editor" : "editor editor--solo"}>
        <FormPlace><div className="editor__form">
          {blank && !copying ? (
            <div className="row-s short-form__which" role="radiogroup" aria-label="Which form">
              <button type="button" className="mode" role="radio" aria-checked={short} disabled={!short && key !== filled.current && dirty}
                title={!short && key !== filled.current && dirty ? "You changed the fields themselves: the short form would write over them" : undefined}
                onClick={() => setShort(true)}>Short form</button>
              <button type="button" className="mode" role="radio" aria-checked={!short} onClick={() => { setShort(false); showFields(true); }}>All the fields</button>
              <span className="muted small">{short ? "No AI: STACK makes the question as you write." : "As in Moodle's own form."}</span>
              {/* The four roads stood here in full, over a form somebody had just chosen (T17, 2026-12-29). */}
              {search.get("draft") ? null : <Link className="small short-form__ai" replace to={hrefFor("new_question", { bank }, { way: "ai" })}
                onClick={() => rememberRoad("ai")}>Make it with the AI instead</Link>}
            </div>
          ) : null}
          {blank && !copying && short ? null : (
            <div className="editor__bar">
              {blank && !copying ? null : <WhichFields all={allFields} show={showFields} />}
              <span className="grow" />
              {formWindow ? null : <OwnWindowButton what="form" onOpen={openFormWindow} />}
            </div>
          )}
          {copying ? nameAndPlace : null}
          {/* An "exam" tag went along unseen, and the copy would have gone out with the exam (T38, T26, 2026-12-31). */}
          {copying && !allFields && settings.tags.length
            ? detail("TAGS", "Tags", settings.tags.join(", "), "Copied with the question: take out any this one shouldn't have.") : null}
          {(!blank || copying) && !allFields ? <WordsForm boxes={boxes} prts={prts} settings={settings} edit={settingsNow} dispatch={dispatch} name={nameAndPlace ? undefined : settings.name} />
            : short ? <ShortForm value={shortForm} onChange={setShortForm} onMade={onMade}
            onTextLeft={(text) => { if (!named.current && !search.get("draft")) place({ name: nameFrom(text) }); }} /> : <div className="ed-sections">
            {sec("general", "General", "name, category, default mark", [item ? categoryOf(item) : "", settings.name || "no name"].filter(Boolean).join(" · "), <>
              <div className="grid-form">
                {nameAndPlace ? null : <>
                  <ReadOnly plain label="Category" value={item ? categoryOf(item) : search.get("cat") ?? ""} />
                  <SettingField label="Question name" name="name" value={settings.name} edit={settingsNow} />
                </>}
                <SettingField label="Default mark" name="defaultgrade" value={String(Number(settings.defaultmark ?? "1") || 1)} edit={settingsNow} />
                {detail("IDNUMBER", "ID number", settings.idnumber, "Moodle tells questions apart by it: no two in a category can share one.")}
              </div>
            </>)}
            {sec("vars", "Question variables", "random values and calculations, in Maxima", lines("QUESTIONVARIABLES"), <>
              {textBox("QUESTIONVARIABLES", "Question variables")}
              {undefinedNames.length ? (
                <p className="hint">The model answer is <code>{undefinedNames[0]}</code>{undefinedNames.length > 1 ? ` (and ${undefinedNames.slice(1).join(", ")})` : ""}:
                  {" "}define it here, for example <code>{`${undefinedNames[0]}: 2*x;`}</code></p>
              ) : null}
            </>, ["QUESTIONVARIABLES"])}
            {sec("text", "Question text", "what students see", `${inputs.length} answer box${inputs.length === 1 ? "" : "es"}`,
              <>{textBox("QUESTIONTEXT", "Question text", 5)}
                <p className="hint"><code>{"{@a@}"}</code> shows the value of a. Typing <code>[[input:ans2]]</code> here adds an answer box, ans2, below; <code>[[feedback:prt2]]</code> adds a tree.</p></>,
              ["QUESTIONTEXT"])}
            {sec("specific", "Specific feedback", "where each tree's feedback appears",
              settings.specificfeedback?.trim() ? "set" : "empty", <>
                {detail("SPECIFICFEEDBACK", "Specific feedback", settings.specificfeedback ?? "", "Where a tree's [[feedback:prt1]] can go when it isn't in the question text.", true)}</>, ["SPECIFICFEEDBACK"])}
            {sec("general-fb", "General feedback", "the worked solution students see after answering", lines("GENERALFEEDBACK"),
              textBox("GENERALFEEDBACK", "General feedback"), ["GENERALFEEDBACK"])}
            {sec("description", "Question description", "for teachers: what the question is meant to test",
              settings.questiondescription?.trim() ? "set" : "empty", <>
                {detail("DESCRIPTION", "Question description", settings.questiondescription ?? "", "Only teachers see it.", true)}</>, ["DESCRIPTION"])}
            {sec("note", "Question note", "tells random variants apart", lines("QUESTIONNOTE"),
              textBox("QUESTIONNOTE", "Question note", 2), ["QUESTIONNOTE"])}
            {inputs.map((b) => {
              const n = nameIn(b.label, "INPUT");
              return sec(`in-${n}`, `Input: ${n}`, "an answer box", b.saved === null ? "new" : "",
                <InputSection name={n} body={b.body} onChange={change(b.label)} onType={typeInto(b.label)} onLeave={leave(b.label)} />, [b.label]);
            })}
            {prts.map((b) => {
              const n = nameIn(b.label, "PRT");
              return sec(`prt-${n}`, `Potential response tree: ${n}`, "how an answer is marked: a chain of tests, each true or false",
                b.body.trim() ? "" : "deleted",
                <PrtSection name={n} body={b.body} onChange={change(b.label)} onType={typeInto(b.label)} onLeave={leave(b.label)}
                  questionPenalty={settings.penalty || "0"} />, [b.label]);
            })}
            {sec("options", "Options", "question-wide settings and the standard feedback",
              settings.options.every((o) => (settingsNow.get(o.key) ?? o.value ?? o.default) === o.default) ? "STACK's defaults" : "some set for this question",
              <OptionsForm settings={settings} edit={settingsNow} />, ["SETTINGS"])}
            {sec("tries", "Multiple tries", "penalty and hints", `Penalty ${settings.penalty}`, <>
              <Field label="Penalty for each incorrect try"
                hint={settings.penalty_declared || box("PENALTY") ? "Its question tests follow it." : `Not set in the file: STACK charges ${settings.penalty}.`}>
                {(id, d) => <CommitInput id={id} describedBy={d} mono value={box("PENALTY")?.body.trim() ?? ""} placeholder={settings.penalty}
                  onCommit={(v) => box("PENALTY") ? dispatch({ type: "change", label: "PENALTY", body: v.trim() })
                    : v.trim() ? dispatch({ type: "add", sections: [{ label: "PENALTY", body: v.trim() }] }) : undefined} />}
              </Field>
              <p className="hint">{settings.hints.length ? `${settings.hints.length} hint(s).` : "Hints: none."}</p>
            </>)}
            {sec("tags", "Tags", "for finding questions", box("TAGS")?.body.trim() || (box("TAGS") ? "none" : settings.tags.join(", ") || "none"),
              detail("TAGS", "Tags", settings.tags.join(", "), "With commas between: algebra, first year."), ["TAGS"])}
            {sec("tests", `Question tests (${tests.filter((t) => t.body.trim()).length})`, "answers STACK tries at every check",
              checkNow?.result ? (checkNow.result.passed ? "as expected at the last check" : "the last check failed") : "",
              <QuestionTests tests={tests} prts={prts.filter((p) => p.body.trim()).map((p) => ({ name: nameIn(p.label, "PRT"), body: p.body }))}
                inputNames={inputs.map((b) => nameIn(b.label, "INPUT"))}
                onChange={(l, b) => dispatch({ type: "change", label: l, body: b })}
                onType={(l, b) => dispatch({ type: "type", label: l, body: b })}
                onLeave={(l, b) => dispatch({ type: "record", label: l, before: b })}
                onAdd={() => { const label = addTest(); setOpen((all) => ({ ...all, tests: true })); return label; }} />,
              tests.map((t) => t.label))}
            {sec("deployed", "Deployed variants", "the fixed random variants students get, if any",
              seeds.length ? `${seeds.length}` : "none",
              detail("DEPLOYED", "Seeds", settings.deployed_seeds.join(" "), "Whole numbers: 1, 2, 3, or 1-10 for the first ten. None: STACK picks a random variant for each student."), ["DEPLOYED"])}
            {others.map((b) => sec(`other-${b.label}`, b.label, "a section this form doesn't know", "",
              <CodeBox value={b.body} onType={typeInto(b.label)} onLeave={leave(b.label)} label={b.label} />, [b.label]))}
          </div>}
          {copying ? null : nameAndPlace}
        </div></FormPlace>
        {previewShown ? (
          <div className="editor__side">
            {formWindow ? null : <ResizeHandle panel={PREVIEW_WIDTH} />}
            {buildFails && preview.prepared ? (
              <p className="preview-note preview-note--bad" role="status">Showing your last edit that built. {buildWhy}</p>
            ) : null}
            {buildFails && !preview.prepared ? (
              <ErrorCard title="This edit doesn't build yet, so there's nothing to show." safe={buildWhy} />
            ) : (
              <Keep id={PREVIEW_ID} title={`Preview: ${title}`}>
                <StudentPreview prepared={preview.prepared} error={preview.prepareError} onRetry={preview.retry}
                  onExpired={preview.retry} versionKey={versionKey} typedKey={typedKey} showing={showing} saidAbove proof={onDraft && !dirty} treesShown={!short && !words} onDrawn={setDrawn} onKeepAnswers={short ? undefined : keepAnswers} onDropVariant={short ? undefined : dropVariant} />
              </Keep>
            )}
          </div>
        ) : null}
      </div>
      {/* In its own window the preview still follows the edits: the page draws it, into an empty slot. */}
      {previewPlace === "window" ? (
        <Keep id={PREVIEW_ID} title={`Preview: ${title}`}>
          <StudentPreview prepared={preview.prepared} error={preview.prepareError} onRetry={preview.retry}
            onExpired={preview.retry} versionKey={versionKey} typedKey={typedKey} showing={showing} saidAbove proof={onDraft && !dirty} treesShown={!short && !words} onDrawn={setDrawn} onKeepAnswers={short ? undefined : keepAnswers} onDropVariant={short ? undefined : dropVariant} />
        </Keep>
      ) : null}

      {guard.asking && !nothingLeft ? (
        <Dialog title={short ? "This question isn't saved" : changes === 1 ? "You have 1 unsaved change" : `You have ${changes} unsaved changes`} onClose={guard.stay}
          foot={<>
            <Button kind="quiet" onClick={() => { dispatch({ type: "restoreAll" }); kept.forget(); guard.leave(); }}>{short ? "Throw it away" : "Throw them away"}</Button>
            <Button onClick={guard.stay}>Keep editing</Button>
            {short && shortWaits ? null : <Button kind="primary" loading={busy === "save"} loadingLabel="Saving…"
              onClick={() => save(undefined, guard.leave)}>Save draft</Button>}
          </>}>
          <p>{short && shortWaits ? "It can't be saved as a draft yet: the form doesn't make a question so far." : short ? "It's only in this page until you save it as a draft."
            : "They're only in this page until you save them as a draft."}</p>
        </Dialog>
      ) : null}
      {choosing ? (
        <ChoiceDialog options={choosing.options} action={choosing.action} onClose={() => setChoosing(null)}
          from={blank || onDraft ? undefined : opened.number} current={current?.number}
          onChoose={(choice) => { const action = choosing.action; setChoosing(null); if (action === "save") save(choice); else addChosen(choice); }} />
      ) : null}
    </div>
  );
}

/* "Done editing": back where you came from; with unsaved changes the leave guard asks first. */
function DoneLink({ onBack, to }: { onBack: () => void; to: string }) {
  const leave = (e: React.MouseEvent) => {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; // a new tab: the plain address
    e.preventDefault();
    onBack();
  };
  return <a className="back-link" href={to} onClick={leave}><Icon name="chev-left" />Done editing</a>;
}

/* What Check with STACK found, in plain words; each part named as the form names it ("Node 1"). */
function CheckBanner({ check, tests }: { check: { result?: CheckResult; error?: ApiError }; tests: number }) {
  if (check.error) {
    return <div className="banner banner--error" role="alert"><Icon name="alert" /><div className="banner__text">
      The check couldn't run: {formWords(check.error.detail)}</div></div>;
  }
  const r = check.result!;
  if (r.unreachable) {
    return <div className="banner banner--warning" role="status"><Icon name="alert" /><div className="banner__text">
      STACK isn't answering right now, so the question couldn't be checked. Nothing was changed; try again in a moment.</div></div>;
  }
  if (!r.passed) {
    return <div className="banner banner--error" role="alert"><Icon name="alert" /><div className="banner__text">
      <b>STACK's check didn't pass.</b> STACK says:<ul>{r.messages.map((m, i) => <li key={i}>{formWords(m)}</li>)}</ul>
      <TestsTried tried={r.tried} /></div></div>;
  }
  return (
    <div className="banner banner--success" role="status"><Icon name="check" /><div className="banner__text">
      Checked with STACK just now: it builds{tests ? `, and its ${tests === 1 ? "question test runs" : `${tests} question tests run`} as expected` : ""}.
      {r.observations.length ? <>
        {" "}{r.observations.length === 1 ? "One test that expects less than full marks got a different mark" : `${r.observations.length} tests that expect less than full marks got a different mark`} (it doesn't fail the check):
        <ul>{r.observations.map((o, i) => <li key={i}>{formWords(o)}</li>)}</ul></> : null}
      {r.alike.map((same) => <p key={same.join()}><b>Seeds {same.slice(0, -1).join(", ")} and {same[same.length - 1]} come out the same.</b> Change one of them, or say what tells them apart in the question note.</p>)}
      <TestsTried tried={r.tried} />
      {r.variants.length ? <details><summary>{r.variants.length === 1 ? "Its variant" : `Its ${r.variants.length} variants`}</summary>
        <ul>{r.variants.map((v) => <li key={v.seed}>seed {v.seed}: {v.note ? inline(v.note) : "no question note"}</li>)}</ul></details> : null}
    </div></div>
  );
}

/* The name of a question that has none, asked as it goes in. Left empty, it goes in as it is. */
function NameNow({ name, onName }: { name: string; onName: (name: string) => void }) {
  return (
    <div className="stack-s">
      <label className="label" htmlFor="name-now">What is it called?</label>
      <input id="name-now" className="input" defaultValue={name} placeholder="New question" onBlur={(e) => { const said = e.target.value.trim(); if (said) onName(said); }}
        onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} />
    </div>
  );
}

/* A save or an add with more than one place to go, or a different version where it would go. */
function ChoiceDialog({ options, action, onChoose, onClose, from, current }: {
  options: SaveOption[]; action: "save" | "add"; onChoose: (c: SaveChoice) => void; onClose: () => void;
  /* The version the edit started from and the bank's current one, to name them both. */
  from?: number; current?: number;
}) {
  const [picked, setPicked] = useState(0);
  const [replace, setReplace] = useState(false);
  const option = options[picked];
  const what = action === "save" ? "Save draft" : verbLabel("add_to_bank");
  const title = options.length > 1 ? `This question has ${options.length} drafts. ${action === "save" ? "Save into" : "Add from"} which?`
    : "There's a different version where this would go";
  return (
    <Dialog title={title} onClose={onClose}
      foot={<>
        <Button onClick={onClose}>Cancel</Button>
        <Button kind="primary" disabled={option.different_version && !replace}
          reason={option.different_version && !replace ? "Tick the box above first" : undefined}
          onClick={() => onChoose({ branch_name: option.branch_name, replace })}>{what}</Button>
      </>}>
      {options.length > 1 ? (
        <fieldset className="stack-s" style={{ border: 0, padding: 0, margin: 0 }}>
          <legend className="sr-only">Which draft</legend>
          {options.map((o, i) => (
            <label className="check" key={o.branch_name ?? "new"}>
              <input type="radio" name="into" checked={picked === i} onChange={() => { setPicked(i); setReplace(false); }} />
              <span><b>{o.branch_name ? `The draft ${o.branch_name}` : "A new draft"}</b>
                {o.different_version ? <><br /><span className="muted small">It holds a different version from the one you started from.</span></> : null}</span>
            </label>
          ))}
        </fieldset>
      ) : (
        <p>{option.branch_name ? "This question's draft was saved from somewhere else meanwhile: another window, or a colleague. It" : "Your bank"} holds a different version from the one you started editing
          {!option.branch_name && from && current && from !== current ? `: you started from version ${from}, and the current one is version ${current}.`
            : from ? ` (version ${from}).` : " (a newer one, or you opened an older version)."}</p>
      )}
      {option.different_version ? (
        <label className="check"><input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} />
          <span>{!option.branch_name && current ? `Replace version ${current} with mine. Version ${current} stays in the history.`
            : "Replace the version there with mine. The one there stays in the history."}</span></label>
      ) : null}
      <p className="muted small">Your edits are still here; nothing was lost.</p>
    </Dialog>
  );
}

/*
 * The edit as the student preview shows it: a moment after the last change, the edit is
 * built on the server (not saved) and prepared for STACK by its XML. An edit that doesn't
 * build leaves the last one that did on screen, with the reason. The sections a new tag
 * calls for (an [[input:ans2]] typed in the question text) come back with the build and
 * are added to the form, as Moodle does.
 */
function useEditPreview(sittingId: string | null, seq: number | null, sections: Section[], key: string,
  onNewSections: (s: Section[]) => void, handed: Prepared | null) {
  const [state, setState] = useState<{ prepared: Prepared | null; buildError: ApiError | null; prepareError: ApiError | null; for: string }>(
    { prepared: handed, buildError: null, prepareError: null, for: "" });
  const [round, setRound] = useState(0);
  const latest = useRef(sections);
  // A retry (the server forgot the question) must replace it even under the same id, so it renders again.
  const replace = useRef(false);
  latest.current = sections;
  useEffect(() => {
    if (!sittingId || seq === null) return;
    let live = true;
    const timer = window.setTimeout(() => {
      api.build(sittingId, seq, latest.current).then((built) => {
        if (live && built.new_sections.length) onNewSections(built.new_sections);
        return api.prepareXml(built.xml).then(
          // The same question as on screen (the edit unchanged): keep what is shown, nothing to redraw.
          (prepared) => {
            if (!live) return;
            const keep = !replace.current;
            replace.current = false;
            setState((s) => ({ prepared: keep && s.prepared?.preview_id === prepared.preview_id ? s.prepared : prepared,
              buildError: null, prepareError: null, for: key }));
          },
          (e: ApiError) => live && setState((s) => ({ ...s, buildError: null, prepareError: e, for: key })),
        );
      }, (e: ApiError) => live && setState((s) => ({ ...s, buildError: e, for: key })));
    }, state.for ? 500 : 0);
    return () => { live = false; window.clearTimeout(timer); };
    // `key` stands for the sections.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, seq, sittingId, round]);
  return { ...state, retry: () => { replace.current = true; setRound((r) => r + 1); } };
}
