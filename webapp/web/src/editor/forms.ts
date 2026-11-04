/*
 * The PRT and INPUT/QTEST forms, asked of the server (webapp/server/editor.py), which reads
 * a section's text with the agents' own parser: the page never parses a section itself.
 *
 * A form is fetched for each text it is shown for, and kept: an answer to a change already
 * carries the form for the new text, so drawing it again asks nothing. Changes are sent one
 * at a time, each on the text the previous one produced, so two quick changes can't each
 * start from the same old text and lose one.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, type KeyedChange, type KeyedForm, type PrtChange, type PrtForm } from "../api";

const KEPT = 300;
const prtForms = new Map<string, PrtForm>();
const keyedForms = new Map<string, KeyedForm>();

function keep<T>(store: Map<string, T>, key: string, value: T) {
  store.set(key, value);
  if (store.size > KEPT) store.delete(store.keys().next().value!);
}

/* Every form change still on its way to the server, so a save can wait for them first: a
   box left by clicking Save sends its change just before the save starts. */
const inFlight = new Set<Promise<unknown>>();
function track(step: Promise<unknown>) {
  inFlight.add(step);
  step.finally(() => inFlight.delete(step));
}
export async function formChangesSettled(): Promise<void> {
  while (inFlight.size) await Promise.allSettled([...inFlight]);
}

interface FormState<F> {
  form: F | null;
  /* The text doesn't read as this kind of section: the plain box is shown, with the reason. */
  error: string | null;
  /* A change the server refused (the form stays as it was). */
  changeError: string | null;
  apply: (change: unknown) => void;
}

function useForm<F extends { body: string }, C>(
  key: string,
  body: string,
  store: Map<string, F>,
  ask: (body: string, change?: C) => Promise<F>,
  onChange: (newBody: string) => void,
): FormState<F> {
  const [state, setState] = useState<{ key: string; form: F | null; error: string | null }>(() => ({ key, form: store.get(key) ?? null, error: null }));
  const [changeError, setChangeError] = useState<string | null>(null);
  useEffect(() => {
    const kept = store.get(key);
    if (kept) { setState({ key, form: kept, error: null }); return; }
    if (!body.trim()) { setState({ key, form: null, error: null }); return; } // a deleted section: nothing to read
    let live = true;
    ask(body).then(
      (form) => { keep(store, key, form); if (live) setState({ key, form, error: null }); },
      (e: ApiError) => { if (live) setState({ key, form: null, error: e.detail }); },
    );
    return () => { live = false; };
    // `key` names the text the form is for.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  // Changes go one at a time, each on the newest text.
  const latest = useRef(body);
  latest.current = body;
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const apply = useCallback((change: unknown) => {
    const step = queue.current.then(() => {
      const base = latest.current;
      return ask(base, change as C).then(
        (form) => {
          setChangeError(null);
          // The section changed while the answer was on its way (an Undo, a restore): the
          // answer was worked out on the old text, so it is dropped, not laid on top.
          if (latest.current !== base || form.body === base) return;
          latest.current = form.body;
          onChange(form.body);
        },
        (e: ApiError) => setChangeError(e.detail),
      );
    });
    queue.current = step;
    track(step);
  }, [ask, onChange]);

  const current = state.key === key;
  return { form: current ? state.form : store.get(key) ?? null, error: current ? state.error : null, changeError, apply };
}

export function usePrtForm(name: string, body: string, onChange: (newBody: string) => void) {
  const ask = useCallback(async (text: string, change?: PrtChange) => {
    const form = await api.prtForm(name, text, change);
    keep(prtForms, `${name}\n${form.body}`, form);
    return form;
  }, [name]);
  const state = useForm<PrtForm, PrtChange>(`${name}\n${body}`, body, prtForms, ask, onChange);
  return { ...state, apply: state.apply as (change: PrtChange) => void };
}

export function useKeyedForm(kind: "INPUT" | "QTEST", body: string, onChange: (newBody: string) => void,
  inputNames: string[] = [], prtNames: string[] = []) {
  const names = `${inputNames.join(",")}|${prtNames.join(",")}`;
  const ask = useCallback(async (text: string, change?: KeyedChange) => {
    const form = await api.keyedForm(kind, text, change, inputNames, prtNames);
    keep(keyedForms, `${kind}\n${names}\n${form.body}`, form);
    return form;
    // `names` stands for both lists.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind, names]);
  const state = useForm<KeyedForm, KeyedChange>(`${kind}\n${names}\n${body}`, body, keyedForms, ask, onChange);
  return { ...state, apply: state.apply as (change: KeyedChange) => void };
}
