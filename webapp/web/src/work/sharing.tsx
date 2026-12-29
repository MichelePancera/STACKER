/*
 * Community or private (Michele, 2026-11-29; agents/question_sharing.py). A Community question goes to the
 * open bank, its question and its description, so everyone's search can find it; a Private one stays in the
 * bank. Every question is private until someone says otherwise, and the choice is kept in the bank, so
 * colleagues see it.
 *
 * Here:
 *   - SharingChoice: the two choices, as Add to bank's dialog asks them (work/AddToBank.tsx);
 *   - SharingToggle: which it is, on the question's page and after Add to bank, with the button that changes it;
 *   - applySharing: the choice made once the question is in the bank (PUT /api/banks/{bank}/sharing);
 *   - for an AI review's Add to bank, which goes in while the Planner finishes: the choice is held here
 *     (rememberSharing) and made once the conversation says it is in the bank (useSharingAfterAdd, in the chat
 *     panel). A choice that never arrives (the tab closed in between) leaves the question private.
 * All the words are DRAFT wording for Michele.
 */
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { api, ApiError, type Sharing, type SharingView } from "../api";
import type { ConversationData } from "../chat/conversation";
import { Button, Dialog, Icon, useToast } from "../components/ui";
import { hrefFor } from "../shell/pages";

export const SHARING_LABEL: Record<Sharing, string> = { private: "Private question", community: "Community question" };
const SHARING_HINT: Record<Sharing, string> = {
  private: "It stays in your bank: only the people who work on the bank see it.",
  community: "It goes to the open bank too, with its description, so everyone's search can find it and start from it.",
};

/*
 * "Private" said once at Add to bank holds for the bank, on this computer: three testers met the question at every add and wondered
 * each time what it risked (T17, T27, 2026-12-29). Community is never assumed: that one is always said again, since it leaves the bank.
 */
const saidPrivate = (bank: string) => `stack-authoring.private-in.${bank}`;
export function keepsPrivate(bank: string): boolean { try { return localStorage.getItem(saidPrivate(bank)) === "1"; } catch { return false; } }
export function rememberPrivate(bank: string): void { try { localStorage.setItem(saidPrivate(bank), "1"); } catch { /* asked again, then */ } }

/* The two choices, Private first (the default). */
export function SharingChoice({ value, onChange, disabled, bank }:
  { value: Sharing; onChange: (value: Sharing) => void; disabled?: boolean; bank: string }) {
  return (
    <fieldset className="sharing-choice">
      <legend className="label">Who can find it</legend>
      {(["private", "community"] as Sharing[]).map((option) => (
        <label key={option} className="check">
          <input type="radio" name="sharing-choice" checked={value === option} disabled={disabled}
            onChange={() => onChange(option)} />
          <span>{SHARING_LABEL[option]}<br /><span className="small muted">{SHARING_HINT[option]}</span></span>
        </label>
      ))}
      <p className="small muted">You can change it later on the question's page. Private is remembered for this bank, and not asked again.
        A default for everyone is in its <Link to={hrefFor("overview", { bank })}>Overview</Link>, under Settings.</p>
    </fieldset>
  );
}

/* Whoever shows a question's choice reads it again when it changed elsewhere on the page (useSharing). */
const changeListeners = new Set<() => void>();

/* What the choice changes, once the question is in the bank: null when it worked, else why not, in words. */
export async function applySharing(bank: string, paths: string[], want: Sharing, before: Sharing): Promise<string | null> {
  // Private on a question that was never shared writes nothing: no mark is private.
  if (want === "private" && before !== "community") return null;
  let problem: string | null = null;
  for (const path of paths) {
    try {
      await api.setSharing(bank, path, want);
    } catch (e) {
      problem = problem ?? (e instanceof ApiError ? e.detail : String(e));
    }
  }
  changeListeners.forEach((listener) => listener());
  return problem;
}

/* What a toast says after the choice was made at Add to bank. */
export function sharingDoneWords(want: Sharing, problem: string | null): { text: string; ok: boolean } | null {
  if (problem) {
    return { text: want === "community"
      ? `In your bank now, but it couldn't be made a community question: ${problem} It stays private; change it on its page.`
      : `In your bank now, but it couldn't be made private: ${problem} Change it on its page.`, ok: false };
  }
  return want === "community" ? { text: "In your bank now, as a community question.", ok: true } : null;
}

// --- An AI review's Add to bank: the choice held until the question is in the bank ---------------------------

const pending = new Map<string, { want: Sharing; before: Sharing }>();

export function rememberSharing(sitting: string, want: Sharing, before: Sharing) {
  pending.set(sitting, { want, before });
}

/* In the chat panel: once its conversation says the question is in the bank, the choice held for it is made. */
export function useSharingAfterAdd(sitting: ConversationData | null) {
  const toast = useToast();
  const id = sitting?.id ?? "";
  const added = !!sitting?.state?.conversation.added;
  const bank = sitting?.state?.conversation.question.bank_name ?? "";
  const path = sitting?.state?.conversation.question.relative_path ?? "";
  useEffect(() => {
    const held = pending.get(id);
    if (!added || !held || !bank || !path) return;
    pending.delete(id);
    applySharing(bank, [path], held.want, held.before).then((problem) => {
      const said = sharingDoneWords(held.want, problem);
      if (said) toast(said.text, said.ok);
    });
  }, [id, added, bank, path, toast]);
}

// --- Which it is, and the button that changes it -------------------------------------------------------------

/* The question's choice as the bank holds it, read again with `reread`. */
export function useSharing(bank: string, path: string) {
  const [state, setState] = useState<{ for: string; view: SharingView | null; error: string }>({ for: "", view: null, error: "" });
  const [round, setRound] = useState(0);
  const key = `${bank}|${path}`;
  useEffect(() => {
    const listener = () => setRound((r) => r + 1);
    changeListeners.add(listener);
    return () => { changeListeners.delete(listener); };
  }, []);
  useEffect(() => {
    if (!bank) return;
    let live = true;
    api.sharing(bank, path).then(
      (view) => { if (live) setState({ for: key, view, error: "" }); },
      (e) => { if (live) setState({ for: key, view: null, error: e instanceof ApiError ? e.detail : String(e) }); },
    );
    return () => { live = false; };
  }, [bank, path, key, round]);
  const current = state.for === key;
  return {
    view: current ? state.view : null,
    error: current ? state.error : "",
    reread: () => setRound((r) => r + 1),
    set: (view: SharingView) => setState({ for: key, view, error: "" }),
  };
}

/*
 * On the question's page (the bank's version) and after Add to bank: "Private question" or "Community
 * question", and the one button that changes it, with a confirm saying what changes. Its states: reading,
 * unreadable (Try again), private, community (with its contribution's state when it waits on this
 * computer), changing, and a refusal in the server's words.
 */
export function SharingToggle({ bank, path }: { bank: string; path: string }) {
  const { view, error, reread, set } = useSharing(bank, path);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const toast = useToast();
  // While it is being sent (or just queued to be), read it again every few seconds: Sending… becomes its result.
  const pending = view?.contribution?.state === "sending" || view?.contribution?.state === "waiting";
  useEffect(() => {
    if (!pending) return;
    const timer = setTimeout(reread, 3000);
    return () => clearTimeout(timer);
  }, [pending, view, reread]);
  if (error) {
    return (
      <p className="sharing-line small muted row-s" role="status"><Icon name="alert" />
        <span>Whether this question is shared couldn't be read.</span>
        <Button size="sm" kind="quiet" icon="refresh" onClick={reread}>Try again</Button></p>
    );
  }
  if (!view) return <p className="sharing-line small muted" role="status">Reading whether it is shared…</p>;
  const now = view.sharing;
  const next: Sharing = now === "community" ? "private" : "community";
  const change = () => {
    setBusy(true);
    setProblem("");
    api.setSharing(bank, path, next).then(
      (done) => {
        set(done);
        setAsking(false);
        toast(next === "community" ? "It is a community question now." : "It is a private question now.", true);
      },
      (e) => setProblem(e instanceof ApiError ? e.detail : String(e)),
    ).finally(() => setBusy(false));
  };
  const waiting = view.contribution;
  const again = () => {
    setProblem("");
    api.sendAgain(bank, path).then(set, (e) => setProblem(e instanceof ApiError ? e.detail : String(e)));
  };
  return (
    <div className="sharing-line small row-s">
      <span className={now === "community" ? "badge badge--accent" : "badge"} title={SHARING_HINT[now]}>{SHARING_LABEL[now]}</span>
      {now === "community" ? (
        <span className="muted">{waiting ? waiting.words
          : "It was sent to the open bank from the computer of whoever made it a community question."}
          {waiting && !waiting.has_description ? " It has no description in your bank, so it goes without one." : ""}
          {waiting?.state === "sent" && waiting.pull_request
            ? <> <a href={waiting.pull_request} target="_blank" rel="noreferrer">See it on GitHub ↗</a></> : null}</span>
      ) : <span className="muted">Only the people who work on this bank see it.</span>}
      {now === "community" && (waiting?.state === "not_sent" || waiting?.state === "waiting")
        ? <Button size="sm" kind="quiet" icon={waiting.state === "waiting" ? "upload" : "refresh"} onClick={again}>
            {waiting.state === "waiting" ? "Send now" : "Send again"}</Button> : null}
      {problem && !asking ? <span className="field-error" role="alert">{problem}</span> : null}
      <Button size="sm" kind="quiet" icon={next === "community" ? "upload" : "user"} onClick={() => { setProblem(""); setAsking(true); }}>
        {next === "community" ? "Make it a community question" : "Make it private"}</Button>
      {asking ? (
        <Dialog title={next === "community" ? "Make it a community question?" : "Make it private?"} onClose={() => setAsking(false)}
          blocking={busy}
          foot={<>
            <Button kind="quiet" onClick={() => setAsking(false)} disabled={busy}>Cancel</Button>
            <Button kind="primary" onClick={change} loading={busy} loadingLabel="Saving…">
              {next === "community" ? "Make it community" : "Make it private"}</Button>
          </>}>
          <div className="stack">
            {next === "community" ? (
              <>
                <p>Its question and its description go to the open bank, STACKER's shared bank of questions on GitHub,
                  where anyone can read it and everyone's search can find it and start from it, under the CC BY-SA 4.0
                  licence. Your bank keeps it as it is.</p>
                <p className="muted small">If it has no description in your bank, it goes without one.
                  The choice is saved in your bank, as you, so the people who work on it see it.
                  It is sent under your GitHub name, with its rough score, so a search puts better questions
                  first. It joins when a maintainer of the open bank accepts it (at once if your account can add to
                  it).</p>
              </>
            ) : (
              <>
                <p>It stays in your bank only. A copy not sent yet is taken out, and new versions won't go to the
                  open bank.</p>
                <p className="muted small">A copy already in the open bank stays there, for its keepers to remove.</p>
              </>
            )}
            {problem ? <div className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></div> : null}
          </div>
        </Dialog>
      ) : null}
    </div>
  );
}
