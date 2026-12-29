/*
 * Bring in from Moodle (2026-12-28; agents/bring_in.py): the person's own questions, from a Moodle XML
 * file, into the bank. Choose the file, see what is in it while STACK tries each question, pick where
 * they go, add. One that doesn't work can still come in (it is theirs, and in use), or go to the
 * Guide, with the file, to be put right first.
 */
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { ApiError, bringInApi, type FileQuestion } from "../api";
import { forgetBankListing, plural, questionHref } from "../bankData";
import { useAiReady } from "../chat/aiParts";
import { useCompose } from "../chat/chatWindow";
import { useChat } from "../chat/useChat";
import { Badge, Button, Dialog, ErrorCard, useToast } from "../components/ui";
import { forgetBankWork } from "./workData";

const FROM_FILE = "\u0000file";
const NEW = "\u0000new";
const AT_ONCE = 4;             // questions a check asks for: a long file shows its results as they come
const words = (e: unknown) => (e instanceof ApiError ? e.detail : String(e));

type Checked = { tried: boolean; works: boolean; words: string };

export function BringInButton({ bank, categories, small = true }: { bank: string; categories: string[]; small?: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button size={small ? "sm" : undefined} kind="quiet" icon="plus" onClick={() => setOpen(true)}
        title="Your own questions, from a Moodle XML file">Bring in from Moodle</Button>
      {open ? <BringInDialog bank={bank} categories={categories} onClose={() => setOpen(false)} /> : null}
    </>
  );
}

/* `file`: one already chosen (the first run's start, pages/SetupPage.tsx), read at once; `onAdded`: where to go after, instead of the question. */
export function BringInDialog({ bank, categories, onClose, file: given, onAdded }:
  { bank: string; categories: string[]; onClose: () => void; file?: File; onAdded?: (paths: string[]) => void }) {
  const [file, setFile] = useState<{ name: string; xml: string } | null>(null);
  const [questions, setQuestions] = useState<FileQuestion[]>([]);
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [checked, setChecked] = useState<Record<number, Checked>>({});
  const [trying, setTrying] = useState(false);
  const [choice, setChoice] = useState(categories[0] ?? NEW);
  const [typed, setTyped] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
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
      const ours = found.filter((q) => !q.problem).map((q) => q.number);
      setPicked(new Set(ours));
      if (found.some((q) => q.category)) setChoice(FROM_FILE);
      await tryEach(xml, ours);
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
      const { paths } = await bringInApi.add(bank, file.xml, [...picked], category);
      forgetBankListing(bank);
      forgetBankWork(bank);
      const added = Object.values(paths);
      toast(`${plural(added.length, "question")} added to your bank.`, true);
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

  const untried = questions.filter((q) => !q.problem && !checked[q.number]?.tried).map((q) => q.number);
  const tryAgain = () => { if (file) { setProblem(""); tryEach(file.xml, untried).catch((e: unknown) => { if (live.current) setProblem(words(e)); }); } };
  const can = picked.size > 0 && (choice !== NEW || !!typed.trim());
  return (
    <Dialog title="Bring in from Moodle" onClose={onClose} blocking={busy} foot={
      <>
        <Button kind="quiet" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button kind="primary" onClick={() => { void add(); }} loading={busy} loadingLabel="Adding…" disabled={!can}>
          {picked.size ? `Add ${plural(picked.size, "question")}` : "Add"}</Button>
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
                      <input type="checkbox" checked={picked.has(q.number)} disabled={!!q.problem}
                        onChange={() => setPicked((all) => { const next = new Set(all); if (!next.delete(q.number)) next.add(q.number); return next; })} />
                      <span className="bring-in__name">{q.name}</span>
                      {q.problem ? <span className="muted small">{q.problem}</span>
                        : result?.tried ? <Badge tone={result.works ? "success" : "warning"}>{result.works ? "Works" : "Has a problem"}</Badge>
                          : trying ? null : <span className="muted small">Not tried</span>}
                    </label>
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
            <div className="field">
              <label className="label" htmlFor="bring-in-to">Where they go in your bank</label>
              <select id="bring-in-to" className="select" value={choice} onChange={(e) => setChoice(e.target.value)}>
                {questions.some((q) => q.category) ? <option value={FROM_FILE}>The file's own categories</option> : null}
                {categories.map((c) => <option key={c} value={c}>{c || "The top of the bank (no category)"}</option>)}
                <option value={NEW}>A new category…</option>
              </select>
            </div>
            {choice === NEW ? (
              <div className="field">
                <label className="label" htmlFor="bring-in-new">The new category</label>
                <input id="bring-in-new" className="input" value={typed} onChange={(e) => setTyped(e.target.value)}
                  placeholder="algebra / linear equations" autoComplete="off" spellCheck={false} />
              </div>
            ) : null}
          </>
        ) : null}
      </div>
    </Dialog>
  );
}
