/*
 * Add to bank: the one button that puts work into the bank, wherever it appears (docs/
 * ui_restructure.md sections 2.6 and 6.1): the review card, the hand editor, a draft (a
 * question's or a quiz's), a batch row. It replaces "Merge into the bank", "Merge" and
 * "merged on GitHub", so one act has one name.
 *
 * It owns:
 *   - the words ("Add to bank", the confirm, the busy line);
 *   - the one confirm rule: it asks a second time ONLY when it has something to say (it
 *     closes an issue, someone else is working on it, there is a warning, or, given `share`,
 *     whether it is a Community or a Private question: asked each time, Private picked, until
 *     the bank has a default; Michele, 2026-11-29, work/sharing.tsx); otherwise one click adds
 *     (the review card, or the page around it, is already the decision);
 *   - that choice, made once the question is in the bank (PUT .../sharing, after the add: the
 *     add itself is unchanged, and a choice that fails or never arrives leaves it private);
 *   - the busy and error states (the server's words, beside the button; nothing is lost). While it is added the app is
 *     free to use: the dialog closes at once, and a line in the corner says it on every page (work/adding.ts);
 *   - Add anyway, when the server refused because the question's own tests fail (agents/own_tests.py,
 *     Michele 2026-11-02): the refusal lists them, and adding it anyway is the person's own act;
 *   - telling the page when it is done (onDone), so the page shows its Next bar.
 * The server decides: it checks with STACK first and refuses while an assistant works on it.
 *
 * What it adds, by kind:
 *   { kind: "draft", bank, branch }            a draft on GitHub (In progress, a question's draft, a quiz draft)
 *   { kind: "edit", sitting, seq, sections }   the hand editor's question (sections: the form as it is now)
 *   { kind: "review", sitting, review }        the AI review's question (the "decide: add" command)
 *   { kind: "batch", bank, n, position }       a batch row whose add stopped on an error
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  api, ApiError, batchApi, workApi,
  type BatchView, type Command, type DraftHolds, type SaveChoice, type Section,
} from "../api";
import { forgetBankListing, knownInBank } from "../bankData";
import { verbLabel } from "../components/nextActions";
import { Button, Dialog, Icon, useToast } from "../components/ui";
import { beginAdding, finishAdding, forgetAdding, refuseAdding, useAdded, useIsAdding } from "./adding";
import { forgetBankWork } from "./workData";
import { forgetCount } from "./waiting";
import { keepsPrivate, rememberPrivate, applySharing, rememberSharing, SharingChoice, sharingDoneWords, useSharing } from "./sharing";
import type { Sharing } from "../api";

export type AddTarget =
  /* `own`: gives the draft to add, made on the press (one question of a set, moved to a draft of its own). */
  | { kind: "draft"; bank: string; branch: string; own?: () => Promise<string> }
  | { kind: "edit"; sitting: string; seq: number; sections: () => Section[] | Promise<Section[]>; choice?: SaveChoice; bank?: string }
  /* `send`: the conversation's own way to send a command (chat/conversation.tsx), when the page has one. */
  | { kind: "review"; sitting: string; review: number; send?: (command: Command) => Promise<ApiError | null>; bank?: string }
  | { kind: "batch"; bank: string; n: number; position: number };

export type AddResult =
  | { kind: "draft"; merged: boolean; questions: string[]; holds?: DraftHolds[] }
  | { kind: "edit"; added: boolean; seq: number }
  | { kind: "review" }
  | { kind: "batch"; batch: BatchView };

export interface AddToBankProps {
  target: AddTarget;
  /* What goes in, named in the confirm when it asks. */
  titles?: string[];
  /* The issues it closes: said in the confirm. */
  closes?: number[];
  /* Whether `closes` and `others` are still being read: a press waits for them, so none is closed unsaid. */
  reading?: boolean;
  /* Other people working on it (their names as the page shows them): said in the confirm. */
  others?: string[];
  /* Anything else worth a second look before it goes in: said in the confirm. */
  warning?: ReactNode;
  /* Why it can't be added now, in words, shown beside it (the button is off). */
  disabled?: string;
  kind?: "primary" | "secondary";
  size?: "sm";
  /* Another name for it where the page needs one ("Add to bank again" on a batch row). */
  label?: string;
  /* A toast when done; off where the page's Next bar says it at once. */
  announce?: boolean;
  onDone?: (result: AddResult) => void;
  /* A refusal the page handles itself (the editor's "which draft?" choice, a 409): true when it did. */
  onRefused?: (error: ApiError) => boolean;
  /* While it is being added: a page left meanwhile doesn't ask about unsaved work. */
  onAdding?: (now: boolean) => void;
  /*
   * Ask whether it is a Community or a Private question (work/sharing.tsx): the bank, and the questions'
   * paths when the page knows them (a draft's come back from the add). Not given: not asked (a quiz, a batch).
   */
  share?: { bank: string; paths?: string[] };
}

/* "issue #12", "issues #12 and #14". */
function issuesWords(numbers: number[]): string {
  const named = numbers.map((n) => `#${n}`);
  const list = named.length === 1 ? named[0] : `${named.slice(0, -1).join(", ")} and ${named[named.length - 1]}`;
  return `${numbers.length === 1 ? "issue" : "issues"} ${list}`;
}

function peopleWords(names: string[]): string {
  const list = names.length === 1 ? names[0] : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
  return `${list} ${names.length === 1 ? "is" : "are"} also working on it.`;
}

/* The server's refusal, saying "Nothing was changed." once: most of its refusals already say it. */
function refusalWords(detail: string): string {
  return /nothing was changed/i.test(detail) ? detail : `${detail} Nothing was changed.`;
}

/* The list a refusal carries beside its words (a quiz draft's check: {message, problems}), else []. */
function refusalProblems(error: ApiError): string[] {
  const data = error.data as { problems?: unknown } | null | undefined;
  return data && typeof data === "object" && Array.isArray(data.problems)
    ? data.problems.filter((p): p is string => typeof p === "string") : [];
}

/* Whether a refusal offers Add anyway: the question's own tests fail ({message, problems, anyway: true}). */
export function offersAnyway(error: ApiError): boolean {
  const data = error.data as { anyway?: unknown } | null | undefined;
  return !!data && typeof data === "object" && data.anyway === true;
}

async function perform(target: AddTarget, anyway: boolean): Promise<AddResult> {
  switch (target.kind) {
    case "draft": {
      const done = await workApi.mergeDraft(target.bank, target.own ? await target.own() : target.branch, anyway);
      forgetBankWork(target.bank);
      forgetBankListing(target.bank);
      return { kind: "draft", ...done };
    }
    case "edit": {
      const sections = await target.sections();
      const done = await api.add(target.sitting, target.seq, sections, target.choice, anyway);
      if (target.bank) forgetBankListing(target.bank);
      return { kind: "edit", ...done };
    }
    case "review": {
      const command: Command = { type: "decide", review: target.review, decision: "add", ...(anyway ? { anyway } : {}) };
      const refused = target.send ? await target.send(command) : await api.command(target.sitting, command).then(() => null);
      if (refused) throw refused;
      if (target.bank) forgetBankListing(target.bank);
      return { kind: "review" };
    }
    case "batch": {
      const batch = await batchApi.addAgain(target.bank, target.n, target.position);
      forgetBankWork(target.bank);
      forgetBankListing(target.bank);
      return { kind: "batch", batch };
    }
  }
}

/* What is being added, by a name of its own (work/adding.ts). */
function keyOf(target: AddTarget, paths: string[]): string {
  switch (target.kind) {
    case "draft": return `draft|${target.bank}|${target.own ? paths[0] : target.branch}`;
    case "edit": return `edit|${target.bank ?? ""}|${paths[0] ?? target.sitting}`;
    case "review": return `review|${target.sitting}|${target.review}`;
    case "batch": return `batch|${target.bank}|${target.n}|${target.position}`;
  }
}

export function AddToBank({ target, titles = [], closes = [], others = [], reading = false, warning, disabled, kind = "primary", size, label,
  announce = true, onDone, onRefused, onAdding, share }: AddToBankProps) {
  const [asking, setAsking] = useState(false);
  const key = keyOf(target, share?.paths ?? []);
  const busy = useIsAdding(key);
  const here = useRef(true);
  useEffect(() => { here.current = true; return () => { here.current = false; }; }, []);
  // Added from this page, left and come back to meanwhile: the page as it is now hears of it. (Not a form: it holds another one's record.)
  const mine = useRef(false);
  useAdded(key, (result) => { if (!mine.current && target.kind !== "edit") onDone?.(result as AddResult); });
  const [pressed, setPressed] = useState(false);
  const [problem, setProblem] = useState("");
  /* What a quiz's check found, listed under the refusal's words (else the person sees no reason). */
  const [problems, setProblems] = useState<string[]>([]);
  /* The refusal offers Add anyway (its own tests fail): a second button beside its list. */
  const [canForce, setCanForce] = useState(false);
  // Refused, and the page left before it was read: the reason goes to the corner of the next page (a set of five "wasn't there", T08, 2026-12-30).
  const unread = useRef<(() => void) | null>(null);
  useEffect(() => () => { unread.current?.(); }, []);
  const toast = useToast();
  const name = label ?? verbLabel("add_to_bank");
  // The one confirm rule: a second question only when it has something to say.
  // Community or private: the bank's default, and what the question is now (a new version of a community one stays one).
  const sharing = useSharing(share?.bank ?? "", share?.paths?.[0] ?? "");
  const before: Sharing = sharing.view?.sharing ?? "private";
  const bankDefault = sharing.view?.default ?? "ask";   // unread yet, or unreadable: asked, Private picked
  const [picked, setPicked] = useState<Sharing | null>(null);
  const shareChoice: Sharing = picked ?? (before === "community" || bankDefault === "community" ? "community" : "private");
  // Asked once, when the question first goes in (2026-12-29: a tester changing one word was asked it again, and feared for the
  // question). A new version stays what the question is; its page changes that.
  const newVersion = !!share && knownInBank(share.bank, share.paths ?? []);
  const asksSharing = !!share && bankDefault === "ask" && !newVersion && !keepsPrivate(share.bank);
  const hasSomethingToSay = closes.length > 0 || others.length > 0 || !!warning || asksSharing;
  // Once it is in the bank: the choice made for its questions (a review's, when the conversation says it went in).
  const afterAdd = (result: AddResult) => {
    if (!share) return;
    const want = shareChoice;
    if (asksSharing && want === "private") rememberPrivate(share.bank);
    if (target.kind === "review") { rememberSharing(target.sitting, want, before); return; }
    const paths = share.paths ?? (result.kind === "draft" ? result.questions : []);
    applySharing(share.bank, paths, want, before).then((problem) => {
      const said = sharingDoneWords(want, problem);
      if (said) toast(said.text, said.ok);
    });
  };

  const add = (anyway = false) => {
    mine.current = true;
    const { pathname, search } = window.location;
    const what = titles.length === 1 ? titles[0]! : titles.length > 1 ? `${titles.length} questions` : "it";
    setAsking(false);
    unread.current = null;
    beginAdding({ key, what, href: pathname + search });
    onAdding?.(true);
    setProblem("");
    setProblems([]);
    setCanForce(false);
    perform(target, anyway).then(
      (result) => {
        if (!here.current) toast(titles.length === 1 ? `${what} is in your bank now.` : "In your bank now.", true);
        else if (announce) toast("In your bank now.", true);
        finishAdding(key, result);
        const bank = share?.bank ?? ("bank" in target ? target.bank : "");
        if (bank) { forgetBankWork(bank); forgetCount(bank); }   // In progress still counted it (T33, T08, 2026-12-31)
        afterAdd(result);
        onDone?.(result);
      },
      (e) => {
        const error = e instanceof ApiError ? e : new ApiError(0, String(e));
        const why = { problem: refusalWords(error.detail), problems: refusalProblems(error), anyway: offersAnyway(error) ? () => add(true) : undefined };
        if (!here.current) { refuseAdding(key, why); return; }
        forgetAdding(key);
        if (onRefused?.(error)) return;
        const refusedAt = Date.now();
        unread.current = () => { if (Date.now() - refusedAt < 10_000) { beginAdding({ key, what, href: pathname + search }); refuseAdding(key, why); } };
        setProblem(error.detail);
        setProblems(refusalProblems(error));
        setCanForce(offersAnyway(error));
      },
    ).finally(() => { mine.current = false; onAdding?.(false); });
  };
  const click = () => { setProblem(""); setProblems([]); setCanForce(false); if (hasSomethingToSay) setAsking(true); else if (reading) setPressed(true); else add(); };
  useEffect(() => { if (pressed && !reading) { setPressed(false); click(); } }); // the press that waited, with what was read
  const problemList = problems.length ? <ul className="small">{problems.map((p) => <li key={p}>{p}</li>)}</ul> : null;
  const anywayButton = canForce
    ? <Button kind="secondary" size="sm" onClick={() => add(true)} loading={busy} loadingLabel="Adding…">Add anyway</Button> : null;

  return (
    <span className="add-to-bank">
      <Button kind={kind} size={size} icon="check" onClick={click} disabled={!!disabled} reason={disabled}
        loading={pressed || busy} loadingLabel="Adding…">{name}</Button>
      {/* The bank's default says Community: said beside the button, since one click adds it so. */}
      {newVersion && before === "community" && !busy && !problem && !asking
        ? <span className="muted small">A community question: this version goes to the open bank too.</span> : null}
      {share && bankDefault === "community" && !(newVersion && before === "community") && !busy && !problem && !asking
        ? <span className="muted small">It goes in as a community question (this bank's setting).</span> : null}
      {problem && !asking && !busy ? <span className="field-error small" role="alert"><Icon name="alert" /><span>{refusalWords(problem)}{problemList}{anywayButton}</span></span> : null}
      {asking ? (
        <Dialog title="Add this to your bank?" onClose={() => setAsking(false)} alert
          foot={<>
            <Button kind="quiet" onClick={() => setAsking(false)}>Cancel</Button>
            {/* Not the page's button's name again: two "Add to bank" were on screen at once (T57, 2026-12-31). */}
            <Button kind="primary" onClick={() => add()}>Yes, add it</Button>
          </>}>
          <div className="stack">
            {titles.length ? <ul>{titles.map((t) => <li key={t}><b>{t}</b></li>)}</ul> : null}
            {closes.length ? <p>It closes {issuesWords(closes)}.</p> : null}
            {others.length ? <p>{peopleWords(others)}</p> : null}
            {warning ? <div>{warning}</div> : null}
            {share ? <SharingChoice value={shareChoice} onChange={setPicked} bank={share.bank} /> : null}
            <p className="muted small">If STACK's check doesn't pass, nothing changes. You can go on working meanwhile.</p>
          </div>
        </Dialog>
      ) : null}
    </span>
  );
}
