/*
 * Bring in from Moodle (2026-12-28; agents/bring_in.py): the person's own questions, from a Moodle XML
 * file, into the bank. Choose the file, see what is in it, pick where they go, add; then they are
 * analyzed, on a page of their own that fills in at once (2026-12-29: a newcomer brings in the bank
 * they have, and the first thing the app does with it is say how it stands).
 *
 * A question the bank already has is said to be here (2026-12-30): the same one stays unticked; one corrected in
 * Moodle is ticked, and becomes the next version of the one here, not a second question.
 *
 * A few questions are tried with STACK here, before they come in: one that doesn't work can go to the
 * Guide, with the file, to be put right first. A whole course isn't: the analysis checks it a moment later.
 */
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { analysisApi, ApiError, bringInApi, type FileQuestion } from "../api";
import { forgetBankListing, plural, questionHref, rememberAdded, rememberName } from "../bankData";
import { useAiReady } from "../chat/aiParts";
import { hrefFor } from "../shell/pages";
import { useCompose } from "../chat/chatWindow";
import { useChat } from "../chat/useChat";
import { Badge, Button, Dialog, ErrorCard, useToast } from "../components/ui";
import { Different } from "./VersionChanges";
import { forgetBankWork } from "./workData";

const FROM_FILE = "\u0000file";
const NEW = "\u0000new";
const TRIED_HERE = 12;         // more than these: the analysis checks them instead
const AT_ONCE = 4;             // questions a check asks for: a long file shows its results as they come
const words = (e: unknown) => (e instanceof ApiError ? e.detail : String(e));

type Checked = { tried: boolean; works: boolean; words: string };

/* `kind` and `size` as NextSteps gives them: filled when it is a page's first step. */
export function BringInButton({ bank, categories, kind = "quiet", size }: { bank: string; categories: string[]; kind?: "primary" | "secondary" | "quiet"; size?: "sm" }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button size={size} kind={kind} icon="download" onClick={() => setOpen(true)}
        title="Your own questions, from a Moodle XML file">Bring in from Moodle</Button>
      {open ? <BringInDialog bank={bank} categories={categories} onClose={() => setOpen(false)} /> : null}
    </>
  );
}

/* `file`: one already chosen (the first run's start, pages/SetupPage.tsx), read at once; `onAdded`: where to go after, instead of the question; `analysis`: their analysis's page, when one began. */
export function BringInDialog({ bank, categories, onClose, file: given, onAdded }:
  { bank: string; categories: string[]; onClose: () => void; file?: File; onAdded?: (paths: string[], analysis?: string) => void }) {
  const [file, setFile] = useState<{ name: string; xml: string } | null>(null);
  const [questions, setQuestions] = useState<FileQuestion[]>([]);
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [checked, setChecked] = useState<Record<number, Checked>>({});
  const [trying, setTrying] = useState(false);
  const [choice, setChoice] = useState(categories[0] ?? NEW);
  const [typed, setTyped] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const [analyze, setAnalyze] = useState(true);
  const [copies, setCopies] = useState(false);   // those already here come in as second questions all the same
  const input = useRef<HTMLInputElement>(null);
  const live = useRef(true);
  useEffect(() => { live.current = true; return () => { live.current = false; }; }, []);
  const navigate = useNavigate();
  const toast = useToast();
  const chat = useChat();
  const compose = useCompose();
  const aiReady = useAiReady() === true;

  /* STACK's word on each, a few at a time. It stops when STACK answers for none of them: the rest would only wait too. */
  const tryEach = async (xml: string, numbers: number[]) => {
    setTrying(true);
    try {
      for (let at = 0; at < numbers.length && live.current; at += AT_ONCE) {
        const now = await bringInApi.check(bank, xml, numbers.slice(at, at + AT_ONCE));
        if (!live.current) return;
        setChecked((all) => ({ ...all, ...Object.fromEntries(now.checked.map((c) => [c.number, c])) }));
        if (now.checked.length && now.checked.every((c) => !c.tried)) return;
      }
    } finally {
      if (live.current) setTrying(false);
    }
  };

  const read = async (chosen: File) => {
    setProblem("");
    setQuestions([]);
    setChecked({});
    try {
      const xml = await chosen.text();
      const found = (await bringInApi.read(bank, xml)).questions;
      setFile({ name: chosen.name, xml });
      setQuestions(found);
      setCopies(false);
      const ours = found.filter((q) => !q.problem && !q.here?.same).map((q) => q.number);
      setPicked(new Set(ours));
      if (found.some((q) => q.category)) setChoice(FROM_FILE);
      if (ours.length <= TRIED_HERE) await tryEach(xml, ours);
    } catch (e) {
      if (live.current) setProblem(words(e));
    }
  };

  const begun = useRef(false);
  useEffect(() => { if (given && !begun.current) { begun.current = true; void read(given); } });

  const add = async () => {
    if (!file) return;
    setBusy(true);
    setProblem("");
    try {
      const category = choice === FROM_FILE ? null : choice === NEW ? typed.trim() : choice;
      const { paths, updated = 0 } = await bringInApi.add(bank, file.xml, [...picked], category, copies);
      forgetBankListing(bank);
      forgetBankWork(bank);
      const added = Object.values(paths);
      // Under its own name at once: "Half of 14" opened as "Half 14", its file's, and seemed changed on the way in (T06, 2026-12-30).
      for (const [number, path] of Object.entries(paths)) rememberName(path, questions.find((q) => q.number === Number(number))?.name ?? "");
      rememberAdded(bank, added);
      toast(updated ? `${added.length > updated ? `${plural(added.length - updated, "question")} added, ` : ""}${updated} at a new version.`
        : `${plural(added.length, "question")} added to your bank.`, true);
      if (analyze) {
        try {
          // The run names a question by its file without .xml, or by the folder of its own it sits in.
          const only = categories.length ? added.map((p) => { const parts = p.replace(/\.xml$/, "").split("/"); return (parts.at(-1) === parts.at(-2) ? parts.slice(0, -1) : parts).join("/"); }) : [];
          const { run } = await analysisApi.begin(bank, only, false, "");
          onClose();
          const page = hrefFor("analysis", { bank, run });
          if (onAdded) onAdded(added, page); else navigate(page);
          return;
        } catch { /* they are in the bank: Analyze is one press away on the Overview */ }
      }
      onClose();
      if (onAdded) onAdded(added);
      else if (added.length === 1) navigate(questionHref(bank, added[0]));
    } catch (e) {
      setProblem(words(e));
      setBusy(false);
    }
  };

  const putRight = async (q: FileQuestion) => {
    if (!file) return;
    if (chat.live && chat.sitting?.state?.talking_to !== "concierge") chat.startNew();
    const refused = await chat.send(`Put right question ${q.number}, “${q.name}”, of this file, and tell me what was wrong with it.`,
      [{ name: file.name, text: file.xml }]);
    if (refused) { setProblem(refused); return; }
    onClose();
    compose("its conversation");
  };

  const come = questions.filter((q) => !q.problem).length;
  const here = questions.filter((q) => q.here);
  const same = here.filter((q) => q.here!.same).length;
  const news = questions.filter((q) => picked.has(q.number) && (copies || !q.here)).length;   // they need a place; the others have theirs
  const over = picked.size - news;
  const untried = come > TRIED_HERE ? [] : questions.filter((q) => !q.problem && (copies || !q.here?.same) && !checked[q.number]?.tried).map((q) => q.number);
  const placeOf = (q: FileQuestion) => !picked.has(q.number) ? ""
    : q.here && !copies ? `Stays in ${q.here.category || "the top of the bank"}, where your bank has it`
      : choice === FROM_FILE ? `Goes in ${q.category || "the top of the bank"}, as in the file` : "";
  const apart = new Set(questions.map(placeOf).filter(Boolean)).size > 1;   // all in one place: the box below says it
  const tryAgain = () => { if (file) { setProblem(""); tryEach(file.xml, untried).catch((e: unknown) => { if (live.current) setProblem(words(e)); }); } };
  const can = picked.size > 0 && (!news || choice !== NEW || !!typed.trim());
  const copyAll = (on: boolean) => {
    setCopies(on);
    setPicked((all) => { const next = new Set(all); here.filter((q) => q.here!.same).forEach((q) => { if (on) next.add(q.number); else next.delete(q.number); }); return next; });
  };
  return (
    <Dialog title="Bring in from Moodle" onClose={onClose} blocking={busy} foot={
      <>
        <Button kind="quiet" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button kind="primary" onClick={() => { void add(); }} loading={busy} loadingLabel="Adding…" disabled={!can}>
          {!picked.size ? "Add" : !over ? `Add ${plural(news, "question")}` : news ? `Add ${news}, update ${over}` : `Update ${plural(over, "question")}`}</Button>
      </>
    }>
      <div className="stack">
        <input ref={input} type="file" accept=".xml" className="sr-only" tabIndex={-1} aria-label="The Moodle XML file"
          onChange={(e) => { const chosen = e.target.files?.[0]; if (chosen) void read(chosen); e.target.value = ""; }} />
        <div className="row-s">
          <Button kind={file ? "secondary" : "primary"} onClick={() => input.current?.click()}>{file ? "Choose another file" : "Choose a file"}</Button>
          {file ? <span className="small">{file.name}</span> : null}
        </div>
        {!file ? <p className="muted small">In Moodle: Question bank, Export, Moodle XML format. Or a file somebody gave you.</p> : null}
        {problem ? <ErrorCard title={file ? "That didn't work." : "This file can't be read."} safe={problem} /> : null}
        {questions.length ? (
          <>
            <p className="small"><b>{plural(come, "STACK question")}</b>{come < questions.length ? `, and ${questions.length - come} of other kinds, which stay out` : ""}.{
              same === come && come ? " Your bank has them all, the same: nothing to bring in." : same ? ` ${same} already in your bank, the same.` : ""}</p>
            {trying ? <p className="row-s small muted" role="status"><span className="spinner" aria-hidden="true" />Trying each one with STACK: {plural(untried.length, "question")} to go.</p>
              : untried.length ? (
                <div className="row-s small" role="status">
                  <span>STACK, the question engine, isn't answering: {plural(untried.length, "question")} not tried. You can add them all the same.</span>
                  <Button size="sm" onClick={tryAgain}>Try again</Button>
                </div>
              ) : null}
            <ul className="bring-in" aria-label="Questions in the file">
              {questions.map((q) => {
                const result = checked[q.number];
                return (
                  <li key={q.number}>
                    <label className="row-s">
                      <input type="checkbox" data-explain="To bring in" checked={picked.has(q.number)} disabled={!!q.problem || (!!q.here?.same && !copies)}
                        onChange={() => setPicked((all) => { const next = new Set(all); if (!next.delete(q.number)) next.add(q.number); return next; })} />
                      <span className="bring-in__name">{q.name}</span>
                      {q.here && !copies ? <Badge tone={q.here.same ? "" : "accent"}>{q.here.same ? "Already here" : "New version"}</Badge> : null}
                      {q.here && !q.here.same && !copies && q.here.what.length ? <span className="muted small">{q.here.what.slice(0, 3).join(", ")}</span> : null}
                      {/* A teacher with one question on a picture couldn't tell whether it had come (T28, twice, 2026-12-31). */}
                      {q.problem || (q.here?.same && !copies) || !q.pictures ? null
                        : q.pictures.missing.length ? <Badge tone="warning">{`The file doesn't have its picture ${q.pictures.missing[0]}`}</Badge>
                          : q.pictures.come ? <span className="muted small">{`with ${plural(q.pictures.come, "picture")}`}</span> : null}
                      {q.problem ? <span className="muted small">{q.problem}</span>
                        : q.here?.same && !copies ? null
                        : result?.tried ? <Badge tone={result.works ? "success" : "warning"}>{result.works ? "Works" : "Has a problem"}</Badge>
                          : trying || come > TRIED_HERE ? null : <span className="muted small">Not tried</span>}
                    </label>
                    {/* Three questions of one file ended in three places, and nothing said why. */}
                    {apart && placeOf(q) ? <p className="bring-in__problem muted small">{placeOf(q)}</p> : null}
                    {q.here && !q.here.same && !copies && q.here.parts.length ? (
                      <details className="bring-in__problem small"><summary>What changes in your bank’s one</summary>
                        <Different parts={q.here.parts} />
                        <p className="muted">The one in your bank now stays in its History.</p></details>
                    ) : null}
                    {result?.tried && !result.works ? (
                      <div className="bring-in__problem small">
                        <details><summary>What STACK says</summary><p className="bring-in__words">{result.words}</p></details>
                        {aiReady ? <Button size="sm" kind="quiet" onClick={() => { void putRight(q); }}>Put it right with the AI</Button> : null}
                      </div>
                    ) : null}
                  </li>
                );
              })}
            </ul>
            {here.length ? (
              <label className="row-s"><input type="checkbox" checked={copies} onChange={(e) => copyAll(e.target.checked)} />
                <span>Make copies of those already here</span></label>
            ) : null}
            {news ? <div className="field">
              <label className="label" htmlFor="bring-in-to">Where they go in your bank</label>
              <select id="bring-in-to" className="select" value={choice} onChange={(e) => setChoice(e.target.value)}>
                {questions.some((q) => q.category) ? <option value={FROM_FILE}>The file's own categories</option> : null}
                {categories.map((c) => <option key={c} value={c}>{c || "The top of the bank (no category)"}</option>)}
                <option value={NEW}>A new category…</option>
              </select>
            </div> : null}
            {news && choice === NEW ? (
              <div className="field">
                <label className="label" htmlFor="bring-in-new">The new category</label>
                <input id="bring-in-new" className="input" value={typed} onChange={(e) => setTyped(e.target.value)}
                  placeholder="algebra / linear equations" autoComplete="off" spellCheck={false} />
              </div>
            ) : null}
            {picked.size ? <label className="row-s"><input type="checkbox" checked={analyze} onChange={(e) => setAnalyze(e.target.checked)} />
              <span>Then analyze them<span className="small muted">{": STACK tries each one, for free, and you see what to fix"}</span></span></label> : null}
          </>
        ) : null}
      </div>
    </Dialog>
  );
}
