/*
 * The quiz editor (issue #8's deferred editing screen; agents/quiz.py), under Moodle in the
 * top bar (docs/ui_restructure.md 2.4 P14, 8.9):
 *
 *   /banks/<bank>/new-quiz                     a new quiz
 *   /banks/<bank>/new-quiz?questions=a.xml,…&name=…   a new quiz starting with these questions (Questions'
 *                                              "Make a quiz from these", a finished batch)
 *   /banks/<bank>/quizzes/<quiz>/edit          a change to one (its open draft's version when there is one)
 *
 * It mirrors Moodle's own two pages for a quiz, so a teacher finds what they know
 * (Michele's rule for hand-editing screens): the Questions page (slots in order, marks,
 * page breaks, section headings, "requires previous", add questions from the bank, several
 * ticked at once, or random ones, the maximum grade), then the settings form, section by
 * section, in Moodle's words.
 *
 * Save is the asking: it makes or adds to the quiz's one draft, with the same checks as the
 * Concierge's save_quiz (POST/PUT /api/banks/<bank>/quizzes). Then the quiz's page opens with
 * a Next bar ("saved as a draft", Add to bank). Cancel goes back where you came from. What the
 * head says is in next/quiz_editor.json. Nothing is sent to Moodle.
 */
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useLocation, useNavigate, useParams } from "react-router";
import { api, ApiError, type QuestionItem, type QuizEdit, type QuizEditSlot, type QuizForm, type QuizReview } from "../api";
import { plural, useBankQuestions } from "../bankData";
import { NextSteps } from "../components/NextSteps";
import { BackLink, Button, ErrorCard, Icon, SkeletonRows, useToast } from "../components/ui";
import { useScreen } from "../chat/useChat";
import { stepsBackTo, useCameFrom } from "../shell/backTrail";
import { LeaveDialog } from "../shell/LeaveDialog";
import { useLeaveGuard } from "../shell/leaveGuard";
import { useKeptTexts } from "../shell/useTyped";
import { BroughtBackLine } from "../editor/BroughtBack";
import { hrefFor, pageById } from "../shell/pages";
import { markQuizSaved } from "../moodle/justSaved";
import { APP_NAME } from "../shell/appName";

/*
 * The questions a new quiz starts with, from ?questions= : their paths, given as one
 * comma-separated list or as the parameter repeated, each kept once, in the order given.
 * The server checks each one is in the bank when the quiz is saved.
 */
function tickedQuestions(search: string): string[] {
  const given = new URLSearchParams(search).getAll("questions");
  const paths = given.flatMap((value) => value.split(",")).map((path) => path.trim()).filter(Boolean);
  return [...new Set(paths)];
}

/* Two addresses of the same page, however their parts are encoded ("Stand-in%20bank"), the query left out. */
function samePath(a: string, b: string): boolean {
  const plain = (address: string) => {
    const path = address.split(/[?#]/)[0];
    try { return decodeURIComponent(path); } catch { return path; }
  };
  return plain(a) === plain(b);
}

/* One line of the Questions list. Pages and sections are held per row, as Moodle shows them
   (a page break or a heading before a slot); slot and page numbers are worked out on save. */
interface Row {
  id: number;
  slot: QuizEditSlot;
  newPage: boolean;                                         // a page break before this row (always true for the first)
  section: { heading: string; shufflequestions: boolean } | null;  // a section starts here (always for the first)
}

const isRandom = (s: QuizEditSlot): s is Extract<QuizEditSlot, { category: string }> => "randomcount" in s;
const slotsTaken = (s: QuizEditSlot) => (isRandom(s) ? Math.max(1, s.randomcount) : 1);
let nextRowId = 0;

function rowsFrom(quiz: QuizEdit): Row[] {
  const rows: Row[] = [];
  let slotNumber = 1;
  let lastPage: number | undefined;
  for (const slot of quiz.slots) {
    const section = quiz.sections.find((s) => s.firstslot === slotNumber);
    rows.push({
      id: ++nextRowId, slot: { ...slot },
      newPage: rows.length === 0 || slot.page !== lastPage,
      section: section || rows.length === 0
        ? { heading: section?.heading ?? "", shufflequestions: section?.shufflequestions ?? false } : null,
    });
    lastPage = slot.page;
    slotNumber += slotsTaken(slot);
  }
  return rows;
}

function quizFrom(base: QuizEdit, rows: Row[]): QuizEdit {
  const slots: QuizEditSlot[] = [];
  const sections: QuizEdit["sections"] = [];
  let page = 0;
  let slotNumber = 1;
  rows.forEach((row, i) => {
    if (i === 0 || row.newPage) page += 1;
    const section = i === 0 ? row.section ?? { heading: "", shufflequestions: false } : row.section;
    if (section) sections.push({ firstslot: slotNumber, ...section });
    const { title: _title, ...slot } = row.slot as QuizEditSlot & { title?: string };
    slots.push({ ...slot, page });
    slotNumber += slotsTaken(row.slot);
  });
  return { ...base, slots, sections: sections.length ? sections : [{ firstslot: 1, heading: "", shufflequestions: false }] };
}

/* A Unix time <-> the browser's date-and-time box (local time); 0 = not set. */
const toLocalInput = (unix: number) => {
  if (!unix) return "";
  const d = new Date(unix * 1000);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
};
const fromLocalInput = (text: string) => (text ? Math.floor(new Date(text).getTime() / 1000) : 0);

const NEW_QUIZ: Omit<QuizEdit, "settings"> = {
  name: "", intro: "", grade: 10, navmethod: "free", questionsperpage: 1, slots: [],
  sections: [{ firstslot: 1, heading: "", shufflequestions: false }], feedback: [],
};

export function QuizEditorPage() {
  const params = useParams();
  const bank = params.bank ?? "";
  const stem = params.quiz ?? null;          // null: a new quiz
  const navigate = useNavigate();
  const { search } = useLocation();
  const from = useCameFrom();
  const toast = useToast();
  const { listing } = useBankQuestions(bank);
  // A new quiz made from ticked questions starts with them (a change to a quiz ignores the list).
  const ticked = useMemo(() => (stem ? [] : tickedQuestions(search)), [stem, search]);
  const tickedKey = ticked.join("\n");
  const quizHref = (quiz: string) => hrefFor("quiz", { bank, quiz });
  // Where Cancel and the back link go when no page came before this one inside the app.
  const home = stem ? quizHref(stem) : hrefFor("quizzes", { bank });

  const [form, setForm] = useState<QuizForm | null>(null);
  const [base, setBase] = useState<QuizEdit | null>(null);
  const [rows, setRows] = useState<Row[]>([]);
  /* The quiz already has a draft not in the bank yet: saving adds to it. */
  const [onDraft, setOnDraft] = useState(false);
  const [loadFailure, setLoadFailure] = useState<ApiError | null>(null);
  const [dirty, setDirty] = useState(false);
  /* What isn't saved yet, kept on this computer: a closed window doesn't lose it. `start`: the quiz it was made on. */
  const [kept, setKept] = useKeptTexts(`quiz|${bank}|${stem ?? `new ${tickedKey}`}`);
  const [start, setStart] = useState("");
  const [back, setBack] = useState<{ at: string; changed: boolean } | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveFailure, setSaveFailure] = useState<{ message: string; problems: string[] } | null>(null);

  useEffect(() => { document.title = `${stem ? "Edit quiz" : "New quiz"} · ${bank} · ${APP_NAME}`; }, [bank, stem]);
  useScreen(stem ? { page: "quiz", bank_name: bank, relative_path: stem, title: base?.name } : { page: "quizzes", bank_name: bank });

  // `current`: whether this read is still the page's. A read that lands after a newer one, or after
  // the person started editing on it, would put the quiz back as it was read: in the development
  // build every effect runs twice, and the second read undid the first move (browser test, 2026-10-30).
  const load = (current: () => boolean = () => true, bringBack = true) => {
    setLoadFailure(null);
    Promise.all([api.quizForm(bank), stem ? api.quiz(bank, stem) : Promise.resolve(null)]).then(([f, view]) => {
      if (!current()) return;
      setForm(f);
      const asked = new URLSearchParams(search), marks = (asked.get("marks") ?? "").split(",").map(Number);   // a set made for a quiz says both
      const start = view ? view.edit
        // One page each, as "New page: Every question" (questionsperpage 1) says, in the settings and the
        // steps file (the walk round of 2026-10-30: every slot was on page 1).
        : { ...NEW_QUIZ, name: asked.get("name") ?? "", grade: Number(asked.get("grade")) || NEW_QUIZ.grade, settings: { ...f.defaults },
          slots: ticked.map((question, i) => ({ question, maxmark: marks[i] || 1, page: i + 1 })) };
      const asRead = JSON.stringify(start);
      const mine = bringBack && kept.edit ? JSON.parse(kept.edit) as QuizEdit : null;
      setStart(asRead);
      setBase(mine ?? start);
      setRows(rowsFrom(mine ?? start));
      setDirty(!!mine);
      setBack(mine ? { at: kept.at, changed: kept.start !== asRead } : null);
      setOnDraft(!!view?.draft);
    }, (e: ApiError) => { if (current()) setLoadFailure(e); });
  };
  useEffect(() => {
    let live = true;
    load(() => live);
    return () => { live = false; };
  }, [bank, stem, tickedKey]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!base || !start) return;
    const edit = JSON.stringify(quizFrom(base, rows));
    setKept((was) => (!dirty ? (was.edit ? {} : was) : was.edit === edit ? was : { start: was.start ?? start, edit, at: new Date().toISOString() }));
  }, [dirty, base, rows, start, setKept]);

  // A tab closed with changes not saved: the browser's own "leave this page?".
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const change = (next: Partial<QuizEdit>) => { setBase((b) => (b ? { ...b, ...next } : b)); setDirty(true); };
  const setSetting = (key: string, value: QuizEdit["settings"][string]) =>
    setBase((b) => { setDirty(true); return b ? { ...b, settings: { ...b.settings, [key]: value } } : b; });
  const editRows = (next: Row[]) => { setRows(next); setDirty(true); };
  // Any way out with unsaved changes asks first (shell/leaveGuard.tsx); Cancel too.
  const guard = useLeaveGuard(dirty);

  // Cancel goes back where you came from (Questions, when the quiz started from ticked questions),
  // stepping back through the history as the back link does; with no page before, to `home`.
  const leave = () => {
    const steps = from ? stepsBackTo(from) : null;
    if (steps != null) navigate(steps);
    else navigate(from?.path ?? home);
  };

  const save = () => {
    if (!base) return;
    setSaving(true);
    setSaveFailure(null);
    api.saveQuiz(bank, stem, quizFrom(base, rows)).then((saved) => {
      setSaving(false);
      setDirty(false);
      // The quiz's page says it in its Next bar, with Add to bank; an unchanged save has nothing to add.
      if (saved.changed) markQuizSaved(bank, saved.stem);
      else toast("Nothing changed: the draft already has exactly this.", true);
      // The quiz's page: stepped back to when this editor was opened from it (Edit), else opened in
      // this editor's place in the history, so Back from it goes where the editor came from.
      const target = quizHref(saved.stem);
      const steps = from && samePath(from.path, target) ? stepsBackTo(from) : null;
      guard.letGo();
      if (steps != null) navigate(steps);
      else navigate(target, { replace: true });
    }, (e: ApiError) => {
      setSaving(false);
      const data = e.data as { message?: string; problems?: string[] } | undefined;
      setSaveFailure({ message: data?.message ?? e.detail, problems: data?.problems ?? [] });
    });
  };

  return (
    <div className="page page--narrow stack-l">
      <BackLink to={home} label={stem ? (base?.name || pageById("quiz").label) : pageById("quizzes").label} />
      {loadFailure ? <ErrorCard title={stem ? "We couldn't open this quiz to edit." : "We couldn't open the quiz form."}
        safe="Nothing was changed." actions={<Button size="sm" onClick={() => load()}>Try again</Button>} details={loadFailure.detail} /> : null}
      {!base && !loadFailure ? <SkeletonRows n={6} /> : null}
      {base && form ? (
        <>
          <div className="page-head">
            <div className="page-head__title">
              <h1 className="t-h1">{stem ? `Edit “${base.name}”` : pageById("new_quiz").label}</h1>
              <NextSteps page="quiz_editor" state={stem ? (onDraft ? "change_draft" : "change") : ticked.length ? "new_from_ticked" : "new"} />
            </div>
          </div>

          {back && dirty ? <BroughtBackLine at={back.at} what="quiz" clashes={back.changed ? ["all"] : []} names={{ all: "all of it" }}
            onThrowAway={() => { setKept({}); load(() => true, false); }} /> : null}

          <section className="card card--pad-l stack" aria-label="General">
            <h2 className="t-h3">General</h2>
            <div className="field">
              <label className="label" htmlFor="quiz-name">Name</label>
              <input id="quiz-name" className="input" value={base.name}
                onChange={(e) => change({ name: e.target.value })} aria-describedby={stem ? "quiz-name-hint" : undefined} />
              {stem ? <p className="hint" id="quiz-name-hint">Renaming changes the name students see; its files keep the name
                {" "}<span className="mono">{stem}</span>.</p> : null}
            </div>
            <div className="field">
              <label className="label" htmlFor="quiz-intro">Description <span className="muted small">(optional)</span></label>
              <textarea id="quiz-intro" className="textarea" rows={3} value={base.intro}
                onChange={(e) => change({ intro: e.target.value })} />
            </div>
          </section>

          <QuestionsEditor rows={rows} onRows={editRows} grade={base.grade}
            onGrade={(grade) => change({ grade })} questions={listing?.questions ?? null} />

          {/* A new quiz needs a name and questions; Moodle's whole form under them was "very long" to two testers (2026-12-29).
              Changing a quiz shows it all: that is what one comes for. */}
          <details className="an-folded" open={!!stem}>
            <summary><span className="t-h3">Dates, attempts and what students see</span> <span className="small muted">Moodle's usual ones, unless you change them</span></summary>
            <div className="stack">
              <SettingsEditor form={form} quiz={base} onSetting={setSetting} onChange={change} />
              <FeedbackEditor bands={base.feedback} onBands={(feedback) => change({ feedback })} />
            </div>
          </details>

          {saveFailure ? (
            <ErrorCard title={saveFailure.message} safe={saveFailure.problems.length
              ? <ul>{saveFailure.problems.map((p) => <li key={p}>{p}</li>)}</ul> : "Nothing was saved."} />
          ) : null}
          <div className="row-s">
            <Button kind="primary" icon="check" loading={saving} loadingLabel="Saving…"
              disabled={!base.name.trim()} reason={!base.name.trim() ? "Give the quiz a name first." : undefined}
              onClick={save}>{stem ? "Save the change" : "Make the quiz"}</Button>
            <Button kind="quiet" onClick={leave}>Cancel</Button>
          </div>
        </>
      ) : null}
      <LeaveDialog guard={guard} />
    </div>
  );
}

/* --- Questions: Moodle's Questions page ------------------------------------------------- */

function QuestionsEditor({ rows, onRows, grade, onGrade, questions }: {
  rows: Row[]; onRows: (rows: Row[]) => void; grade: number; onGrade: (grade: number) => void;
  questions: QuestionItem[] | null;
}) {
  const titles = useMemo(() => new Map((questions ?? []).map((q) => [q.path, q.title])), [questions]);
  // Each question's category, shown under its name (its file path stays out of sight, docs/ui_restructure.md 2.5).
  const categories = useMemo(() => new Map((questions ?? []).map((q) => [q.path, q.category])), [questions]);
  const total = rows.reduce((sum, r) => sum + (Number(r.slot.maxmark) || 0) * slotsTaken(r.slot), 0);
  const update = (id: number, next: Partial<Row>) => onRows(rows.map((r) => (r.id === id ? { ...r, ...next } : r)));
  const setSlot = (id: number, next: Partial<QuizEditSlot>) =>
    onRows(rows.map((r) => (r.id === id ? { ...r, slot: { ...r.slot, ...next } as QuizEditSlot } : r)));
  // Moving swaps two slots' questions; the page breaks and section headings stay where they
  // are in the list, as in Moodle, where they sit between slots rather than on a question.
  const move = (index: number, by: number) => {
    const next = [...rows];
    const [a, b] = [next[index], next[index + by]];
    next[index] = { ...a, slot: b.slot };
    next[index + by] = { ...b, slot: a.slot };
    onRows(next);
  };
  // Removing a slot keeps a break or heading that stood before it, on the slot that follows.
  const remove = (index: number) => {
    const gone = rows[index];
    const next = rows.filter((_, i) => i !== index);
    if (index < next.length) {
      const after = next[index];
      next[index] = { ...after, newPage: after.newPage || gone.newPage, section: after.section ?? gone.section };
    }
    onRows(next);
  };
  // Each row's first slot number and page, worked out before rendering.
  const places = rows.reduce<{ first: number; page: number }[]>((acc, row, i) => {
    const prev = acc[i - 1];
    acc.push({ first: prev ? prev.first + slotsTaken(rows[i - 1].slot) : 1,
               page: (prev?.page ?? 0) + (i === 0 || row.newPage ? 1 : 0) });
    return acc;
  }, []);

  return (
    <section className="card card--pad-l stack" aria-label="Questions">
      <div className="row-s">
        <h2 className="t-h3 grow">Questions</h2>
        <span className="muted small">{rows.length ? `Total of marks: ${total}` : null}</span>
        <label className="row-s" htmlFor="quiz-grade"><span className="label">Maximum grade</span>
          <input id="quiz-grade" className="input input--sm" type="number" min={0} step="any" style={{ width: "6em" }}
            value={grade} onChange={(e) => onGrade(Number(e.target.value))} /></label>
      </div>
      {!rows.length ? <p className="hint">No questions yet. Add a question from the bank, or random ones from a category, below.</p> : null}
      {rows.length ? (
        <ol className="quiz-slots">
          {rows.map((row, i) => {
            const { first, page } = places[i];
            const random = isRandom(row.slot) ? row.slot : null;
            const question = !isRandom(row.slot) ? row.slot : null;
            const label = question ? (question.title || titles.get(question.question) || question.question) : "";
            return (
              <li key={row.id} className="quiz-slot-group">
                {i > 0 ? (
                  <div className="quiz-gap row-s">
                    <button type="button" className="btn btn--sm btn--quiet" onClick={() => update(row.id, { newPage: !row.newPage })}
                      aria-pressed={row.newPage}>{row.newPage ? "Remove page break" : "Add page break"}</button>
                    {row.section ? null : (
                      <button type="button" className="btn btn--sm btn--quiet"
                        onClick={() => update(row.id, { section: { heading: "", shufflequestions: false } })}>Add a section heading here</button>
                    )}
                  </div>
                ) : null}
                {row.section ? (
                  <div className="quiz-section row-s">
                    <label className="sr-only" htmlFor={`sec-${row.id}`}>Section heading</label>
                    <input id={`sec-${row.id}`} className="input input--sm grow" placeholder={i === 0 ? "Section heading (optional)" : "Section heading"}
                      value={row.section.heading} onChange={(e) => update(row.id, { section: { ...row.section!, heading: e.target.value } })} />
                    <label className="check"><input type="checkbox" checked={row.section.shufflequestions}
                      onChange={(e) => update(row.id, { section: { ...row.section!, shufflequestions: e.target.checked } })} />
                      <span>Shuffle</span></label>
                    {i > 0 ? <button type="button" className="btn btn--sm btn--quiet" onClick={() => update(row.id, { section: null })}>
                      Remove heading</button> : null}
                  </div>
                ) : null}
                {row.newPage ? <p className="quiz-page muted small">Page {page}</p> : null}
                <div className="quiz-slot">
                  <span className="quiz-slot__n">{random && random.randomcount > 1 ? `${first}–${first + random.randomcount - 1}` : first}</span>
                  <div className="quiz-slot__main stack-s">
                    {question ? (
                      <>
                        <span>{label}</span>
                        {categories.get(question.question) ? <span className="muted small">{categories.get(question.question)}</span> : null}
                        {i > 0 ? (
                          <label className="check small"><input type="checkbox" checked={!!question.requireprevious}
                            onChange={(e) => setSlot(row.id, { requireprevious: e.target.checked })} />
                            <span>Requires the previous question to be answered first</span></label>
                        ) : null}
                      </>
                    ) : random ? (
                      <RandomSlotFields slot={random} questions={questions} idPrefix={`r${row.id}`}
                        onChange={(next) => setSlot(row.id, next)} />
                    ) : null}
                  </div>
                  <label className="quiz-slot__mark"><span className="sr-only">Mark</span>
                    <input className="input input--sm" type="number" min={0} step="any" aria-label={`Mark for slot ${first}`}
                      value={row.slot.maxmark} onChange={(e) => setSlot(row.id, { maxmark: Number(e.target.value) })} />
                    {random && random.randomcount > 1 ? <span className="muted small">each</span> : null}
                  </label>
                  <span className="btn-group">
                    <button type="button" className="btn btn--sm btn--quiet" aria-label={`Move slot ${first} up`} disabled={i === 0}
                      onClick={() => move(i, -1)}><Icon name="up" /></button>
                    <button type="button" className="btn btn--sm btn--quiet" aria-label={`Move slot ${first} down`} disabled={i === rows.length - 1}
                      onClick={() => move(i, 1)}><Icon name="down" /></button>
                    <button type="button" className="btn btn--sm btn--quiet" aria-label={`Remove slot ${first}`}
                      onClick={() => remove(i)}><Icon name="trash" /></button>
                  </span>
                </div>
              </li>
            );
          })}
        </ol>
      ) : null}
      <AddSlot questions={questions} used={new Set(rows.flatMap((r) => (isRandom(r.slot) ? [] : [r.slot.question])))}
        onAdd={(slots) => onRows([...rows, ...slots.map((slot, i) => {
          // The quiz's first slot opens its first page and its first section, as in Moodle.
          const first = rows.length === 0 && i === 0;
          return { id: ++nextRowId, slot, newPage: first, section: first ? { heading: "", shufflequestions: false } : null };
        })])} />
    </section>
  );
}

function categoriesOf(questions: QuestionItem[] | null): string[] {
  return [...new Set((questions ?? []).map((q) => q.category).filter(Boolean))].sort();
}

/* Whether `category` is `parent` or one of its subcategories, however the "/" is spaced
   ("calculus / derivatives" as the list names it, "calculus/derivatives" as a file path does). */
function isUnder(category: string, parent: string): boolean {
  const plain = (name: string) => name.split("/").map((part) => part.trim()).filter(Boolean).join("/");
  const [child, top] = [plain(category), plain(parent)];
  return child === top || child.startsWith(`${top}/`);
}

function RandomSlotFields({ slot, questions, idPrefix, onChange }: {
  slot: Extract<QuizEditSlot, { category: string }>; questions: QuestionItem[] | null; idPrefix: string;
  onChange: (next: Partial<QuizEditSlot>) => void;
}) {
  const categories = categoriesOf(questions);
  // Counted as Moodle draws: the category itself, its subcategories too when ticked (before, a
  // subcategory named "calculus / derivatives" was never counted under "calculus").
  const inCategory = (questions ?? []).filter((q) => (q.category || "") === slot.category
    || (slot.includesubcategories && (!slot.category || isUnder(q.category, slot.category)))).length;
  // The whole bank is every category. It said 6 questions to draw from, then the quiz was refused with none
  // in the bank's top (2026-12-29). An older quiz that draws from the top alone still shows its box.
  const whole = !slot.category && !!slot.includesubcategories;
  return (
    <div className="stack-s">
      <div className="row-s">
        <label htmlFor={`${idPrefix}-n`} className="sr-only">How many</label>
        <input id={`${idPrefix}-n`} className="input input--sm" type="number" min={1} style={{ width: "4.5em" }}
          value={slot.randomcount} onChange={(e) => onChange({ randomcount: Math.max(1, Number(e.target.value) || 1) })} />
        <label htmlFor={`${idPrefix}-c`}>random from</label>
        <select id={`${idPrefix}-c`} className="select input--sm" value={slot.category}
          onChange={(e) => onChange(e.target.value ? { category: e.target.value } : { category: "", includesubcategories: true })}>
          <option value="">the whole bank</option>
          {categories.includes(slot.category) || !slot.category ? null : <option value={slot.category}>{slot.category}</option>}
          {categories.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </div>
      {whole ? null : <label className="check small"><input type="checkbox" checked={!!slot.includesubcategories}
        onChange={(e) => onChange({ includesubcategories: e.target.checked })} /><span>Include subcategories</span></label>}
      {questions ? <span className="muted small">{inCategory} question{inCategory === 1 ? "" : "s"} to draw from.
        Moodle never gives a random pick a question already in the attempt.</span> : null}
    </div>
  );
}

/*
 * Adding to the quiz: questions from the bank, ticked several at once (from any categories:
 * a tick stays when the category changes), or random ones from a category. The ticked
 * questions go in the bank list's order. Its Add isn't filled: the form's save is the page's
 * one filled button.
 */
function AddSlot({ questions, used, onAdd }: {
  questions: QuestionItem[] | null; used: Set<string>; onAdd: (slots: QuizEditSlot[]) => void;
}) {
  const [kind, setKind] = useState<"question" | "random" | null>(null);
  const [category, setCategory] = useState("");
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [count, setCount] = useState(1);
  const categories = categoriesOf(questions);
  const choices = (questions ?? []).filter((q) => (!category || q.category === category) && !used.has(q.path));
  const allShownTicked = choices.length > 0 && choices.every((q) => picked.has(q.path));
  const close = () => { setKind(null); setPicked(new Set()); setCount(1); };
  const tick = (paths: string[], on: boolean) => setPicked((now) => {
    const next = new Set(now);
    paths.forEach((path) => (on ? next.add(path) : next.delete(path)));
    return next;
  });
  const add = () => {
    if (kind === "question") {
      // In the order they were ticked: a teacher ticks them in the order of the test (2026-12-29).
      const byPath = new Map((questions ?? []).map((q) => [q.path, q]));
      onAdd([...picked].flatMap((path) => byPath.get(path) ?? []).map((q) => ({ question: q.path, title: q.title, maxmark: 1 })));
    } else {
      onAdd([{ category, randomcount: count, includesubcategories: !category, maxmark: 1 }]);
    }
    close();
  };

  if (!kind) {
    return (
      <div className="btn-group">
        <Button size="sm" icon="plus" onClick={() => setKind("question")}>Questions from the bank</Button>
        <Button size="sm" icon="plus" onClick={() => setKind("random")}>Random questions</Button>
      </div>
    );
  }
  return (
    <div className="card stack-s" role="group" aria-label={kind === "question" ? "Add questions from the bank" : "Add random questions"}>
      <div className="field">
        <label className="label" htmlFor="add-category">Category</label>
        <select id="add-category" className="select" value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">{kind === "question" ? "All categories" : "The whole bank"}</option>
          {categories.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </div>
      {kind === "question" ? (
        <fieldset className="quiz-picker stack-s">
          <legend className="label">Questions</legend>
          {questions === null ? <p className="hint">Reading the bank's questions…</p> : null}
          {questions && !choices.length ? <p className="hint">Every question here is already in the quiz.</p> : null}
          {choices.length ? (
            <>
              <label className="check small"><input type="checkbox" checked={allShownTicked}
                onChange={(e) => tick(choices.map((q) => q.path), e.target.checked)} />
                <span>All {choices.length} shown</span></label>
              <ul className="quiz-picker__list" data-explain="Pick this question">
                {choices.map((q) => (
                  <li key={q.path}>
                    <label className="check"><input type="checkbox" checked={picked.has(q.path)}
                      onChange={(e) => tick([q.path], e.target.checked)} />
                      <span>{q.title || q.path}{category ? null : <span className="muted small"> · {q.category}</span>}</span></label>
                  </li>
                ))}
              </ul>
            </>
          ) : null}
        </fieldset>
      ) : (
        <div className="field">
          <label className="label" htmlFor="add-count">How many</label>
          <input id="add-count" className="input" type="number" min={1} style={{ width: "6em" }} value={count}
            onChange={(e) => setCount(Math.max(1, Number(e.target.value) || 1))} />
        </div>
      )}
      <div className="row-s">
        <Button size="sm" icon="plus" disabled={kind === "question" && !picked.size} onClick={add}>
          {kind === "question" && picked.size ? `Add ${plural(picked.size, "question")}` : "Add"}</Button>
        <Button kind="quiet" size="sm" onClick={close}>Cancel</Button>
      </div>
    </div>
  );
}

/* --- Settings: Moodle's quiz form, section by section ---------------------------------- */

function Group({ title, children }: { title: string; children: ReactNode }) {
  return <fieldset className="quiz-group stack-s"><legend className="t-h3">{title}</legend>{children}</fieldset>;
}

function Labelled({ id, label, hint, children }: { id: string; label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="field">
      <label className="label" htmlFor={id}>{label}</label>
      {children}
      {hint ? <p className="hint">{hint}</p> : null}
    </div>
  );
}

function SettingsEditor({ form, quiz, onSetting, onChange }: {
  form: QuizForm; quiz: QuizEdit; onSetting: (key: string, value: QuizEdit["settings"][string]) => void;
  onChange: (next: Partial<QuizEdit>) => void;
}) {
  const s = quiz.settings;
  const num = (key: string) => Number(s[key] ?? 0);
  const bool = (key: string) => Boolean(s[key]);
  const review = (key: string) => (s[key] ?? {}) as QuizReview;
  const attempts = num("attempts");
  return (
    <section className="card card--pad-l stack" aria-label="Settings">
      <h2 className="t-h3">Settings</h2>
      <p className="hint">In the order and words of Moodle's quiz form. A new quiz starts from Moodle's own defaults.</p>

      <Group title="Timing">
        <div className="quiz-form-grid">
          <Labelled id="qs-open" label="Open the quiz" hint="Empty: always open.">
            <input id="qs-open" className="input" type="datetime-local" value={toLocalInput(num("timeopen"))}
              onChange={(e) => onSetting("timeopen", fromLocalInput(e.target.value))} />
          </Labelled>
          <Labelled id="qs-close" label="Close the quiz" hint="Empty: never closes.">
            <input id="qs-close" className="input" type="datetime-local" value={toLocalInput(num("timeclose"))}
              onChange={(e) => onSetting("timeclose", fromLocalInput(e.target.value))} />
          </Labelled>
          <Labelled id="qs-limit" label="Time limit (minutes)" hint="0: no time limit.">
            <input id="qs-limit" className="input" type="number" min={0} value={Math.round(num("timelimit") / 60)}
              onChange={(e) => onSetting("timelimit", Math.max(0, Number(e.target.value) || 0) * 60)} />
          </Labelled>
          {num("timelimit") > 0 ? (
            <Labelled id="qs-overdue" label="When time expires">
              <select id="qs-overdue" className="select" value={String(s.overduehandling)}
                onChange={(e) => onSetting("overduehandling", e.target.value)}>
                {Object.entries(form.overdue_handling).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </Labelled>
          ) : null}
          {num("timelimit") > 0 && s.overduehandling === "graceperiod" ? (
            <Labelled id="qs-grace" label="Submission grace period (minutes)">
              <input id="qs-grace" className="input" type="number" min={0} value={Math.round(num("graceperiod") / 60)}
                onChange={(e) => onSetting("graceperiod", Math.max(0, Number(e.target.value) || 0) * 60)} />
            </Labelled>
          ) : null}
        </div>
      </Group>

      <Group title="Grade">
        <div className="quiz-form-grid">
          <Labelled id="qs-pass" label="Grade to pass" hint="0: not set.">
            <input id="qs-pass" className="input" type="number" min={0} step="any" value={num("gradepass")}
              onChange={(e) => onSetting("gradepass", Number(e.target.value) || 0)} />
          </Labelled>
          <Labelled id="qs-attempts" label="Attempts allowed">
            <select id="qs-attempts" className="select" value={attempts} onChange={(e) => onSetting("attempts", Number(e.target.value))}>
              <option value={0}>Unlimited</option>
              {Array.from({ length: 10 }, (_, i) => i + 1).map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </Labelled>
          {attempts !== 1 ? (
            <Labelled id="qs-method" label="Grading method">
              <select id="qs-method" className="select" value={String(num("grademethod"))}
                onChange={(e) => onSetting("grademethod", Number(e.target.value))}>
                {Object.entries(form.grade_methods).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </Labelled>
          ) : null}
        </div>
      </Group>

      <Group title="Layout">
        <Labelled id="qs-nav" label="Navigation method">
          <select id="qs-nav" className="select" value={quiz.navmethod} onChange={(e) => onChange({ navmethod: e.target.value })}>
            <option value="free">Free</option>
            <option value="sequential">Sequential</option>
          </select>
        </Labelled>
        <p className="hint">Pages are set with the page breaks in Questions above.</p>
      </Group>

      <Group title="Question behaviour">
        <label className="check"><input type="checkbox" checked={bool("shuffleanswers")}
          onChange={(e) => onSetting("shuffleanswers", e.target.checked)} /><span>Shuffle within questions</span></label>
        <Labelled id="qs-behaviour" label="How questions behave">
          <select id="qs-behaviour" className="select" value={String(s.preferredbehaviour)}
            onChange={(e) => onSetting("preferredbehaviour", e.target.value)}>
            {Object.entries(form.behaviours).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </Labelled>
        <label className="check"><input type="checkbox" checked={bool("canredoquestions")}
          onChange={(e) => onSetting("canredoquestions", e.target.checked)} /><span>Allow redo within an attempt</span></label>
        <label className="check"><input type="checkbox" checked={bool("attemptonlast")}
          onChange={(e) => onSetting("attemptonlast", e.target.checked)} /><span>Each attempt builds on the last</span></label>
      </Group>

      <Group title="Review options">
        <div className="table-wrap">
          <table className="dtable quiz-review">
            <thead><tr><th scope="col"><span className="sr-only">What the student sees</span></th>
              {Object.entries(form.review_times).map(([t, l]) => <th key={t} scope="col">{l}</th>)}</tr></thead>
            <tbody>
              {Object.entries(form.review_fields).map(([field, label]) => (
                <tr key={field}>
                  <th scope="row">{label}</th>
                  {Object.entries(form.review_times).map(([time, timeLabel]) => (
                    <td key={time}><input type="checkbox" aria-label={`${label}, ${timeLabel}`}
                      checked={!!review(field)[time]}
                      onChange={(e) => onSetting(field, { ...review(field), [time]: e.target.checked })} /></td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Group>

      <Group title="Appearance">
        <div className="quiz-form-grid">
          <Labelled id="qs-dp" label="Decimal places in grades">
            <select id="qs-dp" className="select" value={num("decimalpoints")} onChange={(e) => onSetting("decimalpoints", Number(e.target.value))}>
              {[0, 1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </Labelled>
          <Labelled id="qs-qdp" label="Decimal places in marks for questions">
            <select id="qs-qdp" className="select" value={num("questiondecimalpoints")}
              onChange={(e) => onSetting("questiondecimalpoints", Number(e.target.value))}>
              <option value={-1}>Same as for overall grades</option>
              {[0, 1, 2, 3, 4, 5, 6, 7].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </Labelled>
        </div>
      </Group>
    </section>
  );
}

/* --- Overall feedback: grade bands, each with a text ----------------------------------- */

function FeedbackEditor({ bands, onBands }: { bands: QuizEdit["feedback"]; onBands: (bands: QuizEdit["feedback"]) => void }) {
  const set = (i: number, next: Partial<QuizEdit["feedback"][number]>) => onBands(bands.map((b, j) => (j === i ? { ...b, ...next } : b)));
  return (
    <section className="card card--pad-l stack" aria-label="Overall feedback">
      <h2 className="t-h3">Overall feedback <span className="muted small">(optional)</span></h2>
      <p className="hint">Text shown at the end of an attempt, by the grade reached. Bands must not overlap.</p>
      {bands.map((b, i) => (
        <div key={i} className="row-s">
          <label className="row-s"><span>From</span><input className="input input--sm" type="number" step="any" style={{ width: "6em" }}
            value={b.mingrade} onChange={(e) => set(i, { mingrade: Number(e.target.value) })} /></label>
          <label className="row-s"><span>up to</span><input className="input input--sm" type="number" step="any" style={{ width: "6em" }}
            value={b.maxgrade} onChange={(e) => set(i, { maxgrade: Number(e.target.value) })} /></label>
          <input className="input input--sm grow" aria-label={`Feedback for band ${i + 1}`} placeholder="Feedback"
            value={b.feedbacktext} onChange={(e) => set(i, { feedbacktext: e.target.value })} />
          <button type="button" className="btn btn--sm btn--quiet" aria-label={`Remove band ${i + 1}`}
            onClick={() => onBands(bands.filter((_, j) => j !== i))}><Icon name="trash" /></button>
        </div>
      ))}
      <div><Button size="sm" icon="plus" onClick={() => onBands([...bands, { feedbacktext: "", mingrade: 0, maxgrade: 0 }])}>
        A feedback band</Button></div>
    </section>
  );
}
