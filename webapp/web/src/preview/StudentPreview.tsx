/*
 * "Try it as a student": the question as STACK renders it, with real answer boxes,
 * live validation and Check (plan 3.3; mockup components.js, C.preview).
 *
 * WHY A SANDBOXED FRAME. The question's HTML is written by teachers, and a bank can
 * be shared: shown inside this page, it could run script as whoever previews it
 * (tech plan 8.2). So it runs in an iframe with sandbox="allow-scripts" and no
 * allow-same-origin: an opaque origin, with no access to this page, its cookies or
 * the API. The frame (public/preview/frame.html) makes no network call of its own
 * besides loading MathJax and plots: it asks this page by postMessage to validate or
 * grade, and this page calls the server with the preview id IT holds, never one the
 * frame names. The tech plan's separate preview origin with a short-lived token
 * comes with hosting (phase 2); on this machine the server only answers loopback.
 *
 * The frame stays light in both themes, as Moodle shows the question.
 *
 * In a window of its own (preview/previewPlace.tsx, shell/Keep.tsx) the frame's messages go to
 * that window, so this listens there too. Moving there loads the frame again: each "ready"
 * gets the question sent again.
 */
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { api, ApiError, type Prepared, type StackReply } from "../api";
import { verbLabel } from "../components/nextActions";
import { Badge, Button, ErrorCard } from "../components/ui";
import { useOwnWindow } from "../shell/Keep";
import { HowItIsMarked } from "./HowItIsMarked";
import { SeveralAnswers, typedBoxes, type TriedAnswer } from "./SeveralAnswers";
import { WhatWasChecked } from "./WhatWasChecked";
import { VariantsSideBySide } from "./VariantsSideBySide";
import { PreviewBarActions } from "./previewPlace";
import { isVersionOf, keepRender, keptRender, lastShown, preferredPreviewLanguage, takeFirstFailure, typedBefore } from "./previewMemory";
import { triedNow } from "./trying";

let nextPreparation = 0;

/* How the server asks STACK to name the answer fields (webapp/server/preview.py, RENDER_INPUTS_PREFIX). */
const RENDER_INPUTS_PREFIX = "stackapi_input_";

const LANGUAGE_NAMES: Record<string, string> = { en: "English", it: "Italiano", es: "Español", fr: "Français", de: "Deutsch", pt: "Português" };

interface Props {
  prepared: Prepared | null;
  error: ApiError | null;
  onRetry: () => void;
  /* The server forgot the prepared question (410): prepare it again. */
  onExpired: () => void;
  /* Changes when another version is shown: the variant and language start afresh. Empty
     while the page is still finding out which version it shows: nothing changes then. */
  versionKey: string;
  /* The question this page is about (questionPreviewKey), known before its version is: a version
     held from another question is never shown under this one's title (the walk round of
     2026-10-30: the previous question's preview showed for seconds while the versions loaded). */
  questionKey?: string;
  /* The question whatever its version and place on the page, to give back what was typed in it (previewMemory's typedBefore). */
  typedKey?: string;
  /* What is shown, always said (Michele, 2026-10-23): a draft, your edit, or the bank's version. */
  showing?: { text: string; draft: boolean };
  /* Shown inside a list, not as the page's own preview: no "Own window" and "Hide". */
  inPlace?: boolean;
  /* The page shows the trees itself (the whole form): no "How it is marked" here. */
  treesShown?: boolean;
  /* The page's head says what is shown, right above: not again here, unless it is in its own window. */
  saidAbove?: boolean;
  /* The variant to open on, when something was seen on that one (an analysis's finding). */
  startSeed?: number | null;
  /* Told what STACK answered for the question on screen: true, it drew it; false, it refused it; null, not known yet. */
  onDrawn?: (drawn: Drawn) => void;
  /* In the editor: answers tried several at once can become question tests. */
  onKeepAnswers?: (tried: TriedAnswer[]) => void;
  /* In the editor: students get the variants of `seeds` but this one. */
  onDropVariant?: (seed: number, seeds: number[]) => void;
  /* A draft just written or saved: what STACK tried stands above the question, said without a press. Else what the page shows decides. */
  proof?: boolean;
}
export type Drawn = boolean | "no answer" | null;

/* Nobody answered, STACK or the app's server: that says nothing about the question. */
export const notAnswering = (error: ApiError) => error.status === 0 || error.status === 503;

export function StudentPreview({ prepared: given, error, onRetry, onExpired, versionKey, questionKey, typedKey, showing, inPlace, treesShown, saidAbove, startSeed, onDrawn, onKeepAnswers, onDropVariant, proof }: Props) {
  // The version on screen, kept while the page finds out what it shows (Back from the editor
  // asks for the versions again): no blank bar, no skeleton, until another version is shown.
  // Only for the same question: another question's version is dropped at once (a skeleton).
  const [version, setVersion] = useState(versionKey);
  const [held, setHeld] = useState<Prepared | null>(given);
  const [seed, setSeed] = useState<number | null>(startSeed ?? null);
  const [language, setLanguage] = useState<string | null>(null);
  // Whether the frame has shown this version once: until then, a skeleton; after, a new
  // variant or language swaps in place behind the old one (no flash).
  const [shownOnce, setShownOnce] = useState(false);
  // A new version starts where it was last shown, else at its first variant, in the language
  // chosen in Settings, else English when it has English. Reset in the same render as the
  // version changes, so the old one never shows for a frame under the new one.
  const startAfresh = (next: string) => { setVersion(next); setSeed(null); setLanguage(null); setShownOnce(false); };
  const otherQuestion = !versionKey && !!questionKey && !!version && !isVersionOf(version, questionKey);
  if (versionKey && versionKey !== version) {
    startAfresh(versionKey);
    setHeld(given);
  } else if (otherQuestion) {
    startAfresh("");
    setHeld(given);
  } else if (given && given !== held) {
    setHeld(given);
  }
  const prepared = given ?? held;
  const seeds = prepared?.seeds ?? [];
  const languages = prepared?.languages ?? [];
  const [render, setRender] = useState<{ reply: StackReply | null; error: ApiError | null; key: string }>({ reply: null, error: null, key: "" });
  const [round, setRound] = useState(0);
  const previewId = prepared?.preview_id ?? null;
  const last = previewId ? lastShown.get(previewId) : undefined;
  const seedShown = seed !== null && seeds.includes(seed) ? seed
    : last && seeds.includes(last.seed) ? last.seed : seeds[0] ?? null;
  const preferred = preferredPreviewLanguage();
  const languageShown = language && languages.includes(language) ? language
    : last?.language && languages.includes(last.language) ? last.language
      : preferred && languages.includes(preferred) ? preferred : languages.includes("en") ? "en" : languages[0] ?? null;
  useEffect(() => {
    if (previewId && seedShown !== null) lastShown.set(previewId, { seed: seedShown, language: languageShown });
  }, [previewId, seedShown, languageShown]);

  // A question prepared again (after a 410) has the same id, the XML's hash: it must still
  // render again, so each preparation gets its own number.
  const preparations = useRef(new WeakMap<Prepared, number>());
  if (prepared && !preparations.current.has(prepared)) preparations.current.set(prepared, ++nextPreparation);
  const preparation = prepared ? preparations.current.get(prepared) : 0;
  const key = previewId && seedShown !== null ? `${previewId}|${preparation}|${seedShown}|${languageShown}|${round}` : "";
  useEffect(() => {
    if (!previewId || seedShown === null) return;
    // Rendered before in this run (or it came with the question, api.openVersion): shown with no
    // request of its own (previewMemory.ts says why it is never out of date). A render that failed
    // is never kept, so Try again always asks.
    const kept = keptRender(previewId, seedShown, languageShown);
    if (kept) { setRender({ reply: kept, error: null, key }); return; }
    const failed = takeFirstFailure(previewId, seedShown, languageShown);
    if (failed) { setRender({ reply: null, error: new ApiError(failed.status, failed.detail), key }); return; }
    let live = true;
    const [id, seedAsked, languageAsked] = [previewId, seedShown, languageShown];
    api.render(id, seedAsked, languageAsked).then(
      (reply) => { keepRender(id, seedAsked, languageAsked, reply); if (live) setRender({ reply, error: null, key }); },
      (e: ApiError) => {
        if (!live) return;
        if (e.status === 410) onExpired();
        else setRender({ reply: null, error: e, key });
      },
    );
    return () => { live = false; };
    // `key` names everything this depends on.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  const current = render.key === key;
  const reply = current ? render.reply : null;
  const lastReply = useRef<StackReply | null>(null);   // kept while another variant is drawn: what was typed below stays
  if (reply) lastReply.current = reply;
  const renderError = error ?? (current ? render.error : null);
  const drawn: Drawn = renderError ? (notAnswering(renderError) ? "no answer" : false) : reply ? true : null;
  useEffect(() => { onDrawn?.(drawn); }, [drawn, onDrawn]);

  // The frame asks; this page answers, for the preview it holds.
  const frame = useRef<HTMLIFrameElement>(null);
  const own = useOwnWindow();
  // How many times the frame has loaded: once, and again each time it moves to another window.
  const [frameLoads, setFrameLoads] = useState(0);
  const [height, setHeight] = useState(160);
  // In its own window, another question starts at its top (Michele, 2026-11-25: it opened as far
  // down as the last one had been scrolled). On a page, the page's own move does it (shell/scrollReset.ts).
  const shownQuestion = questionKey || version;
  // The question, whatever its version: a version's key ends with "|its number" (previewKey).
  const severalKey = typedKey || questionKey || (version ?? "").replace(/\|[^|]*$/, "");
  useEffect(() => {
    if (own && own !== window && shownQuestion) own.scrollTo(0, 0);
  }, [own, shownQuestion]);
  // In its own window, sent through that window's relay (public/preview/window.js): the frame
  // takes messages only from the window holding it.
  const post = useCallback((message: unknown) => {
    const target = frame.current?.contentWindow;
    if (!target) return;
    const relay = (own as (Window & { keptRelay?: (to: Window, m: unknown) => void }) | null)?.keptRelay;
    if (relay) relay(target, message);
    else target.postMessage(message, "*");
  }, [own]);
  // Each render sent to the frame gets a number; the frame names it in every request, and the
  // page answers for THAT render's variant and language, not whatever the pickers say now (a
  // Check pressed while a new variant is still being typeset grades the variant on screen).
  const shows = useRef(new Map<number, { previewId: string; seed: number; language: string | null; version: string }>());
  const nextShow = useRef(0);

  // A layout effect: moving to its own window, the part listens there before the frame loads there.
  useLayoutEffect(() => {
    const onMessage = (event: MessageEvent) => {
      // Only the frame this page made, and only the requests it may make.
      if (!frame.current || event.source !== frame.current.contentWindow) return;
      const m = event.data as { type?: string; [k: string]: unknown };
      if (!m || typeof m.type !== "string") return;
      if (m.type === "ready") setFrameLoads((n) => n + 1);
      else if (m.type === "shown") setShownOnce(true);
      else if (m.type === "cleared" && typedKey) typedBefore.delete(typedKey);
      else if (m.type === "typing") triedNow();
      else if (m.type === "height" && typeof m.px === "number") setHeight(Math.max(120, Math.min(m.px, 20000)));
      else if (m.type === "validate" || m.type === "grade") {
        triedNow();
        const shown = typeof m.showId === "number" ? shows.current.get(m.showId) : undefined;
        if (!shown) return;
        const answers = sanitizeAnswers(m.answers);
        if (typedKey) typedBefore.set(typedKey, { seed: shown.seed, version: shown.version, answers });
        const asked = m.type === "validate"
          ? api.validate(shown.previewId, shown.seed, shown.language, answers, String(m.inputName ?? ""))
          : api.grade(shown.previewId, shown.seed, shown.language, answers);
        asked.then(
          (r) => post({ type: m.type === "validate" ? "validated" : "graded", showId: m.showId, inputName: m.inputName, reply: r }),
          (e: ApiError) => {
            if (e.status === 410) onExpired();
            post({ type: "failed", message: e.status === 503 ? "STACK isn't answering right now, so the answer couldn't be checked." : e.detail });
          },
        );
      }
    };
    const hosts = own && own !== window ? [window, own] : [window];
    hosts.forEach((h) => h.addEventListener("message", onMessage));
    return () => hosts.forEach((h) => h.removeEventListener("message", onMessage));
  }, [post, onExpired, own, typedKey]);

  // Each new render goes to the frame, which swaps it in once MathJax has typeset it; and again
  // to a frame loaded again.
  useEffect(() => {
    if (!frameLoads || !reply || !previewId || seedShown === null) return;
    const showId = ++nextShow.current;
    const typed = typedKey ? typedBefore.get(typedKey) : undefined;
    shows.current.set(showId, { previewId, seed: seedShown, language: languageShown, version });
    shows.current.delete(showId - 20); // only the last few renders can still be on screen
    post({ type: "show", reply, seed: seedShown, showId, prefix: RENDER_INPUTS_PREFIX, about: version,
      // Another version may have other variants: what was typed stays all the same. Another variant of the same version is a fresh start.
      typed: typed && (typed.seed === seedShown || typed.version !== version) ? typed.answers : null });
    // `reply` is new for each render; its variant and language came with it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [frameLoads, reply, post]);

  const nextVariant = () => {
    if (seeds.length < 2 || seedShown === null) return;
    setSeed(seeds[(seeds.indexOf(seedShown) + 1) % seeds.length]);
  };

  let body;
  if (renderError && notAnswering(renderError)) {
    body = <ErrorCard
      title={renderError.status === 0 ? "The app's server isn't answering, so we can't show the question." : "STACK, the question engine, isn't answering right now, so we can't show the question."}
      safe="Your questions are safe."
      actions={<Button onClick={() => { onRetry(); setRound((r) => r + 1); }}>{verbLabel("try_again")}</Button>}
      details={renderError.detail} />;
  } else if (renderError) {
    body = <ErrorCard
      title="This version can't be shown."
      safe={<>STACK says: <code>{renderError.detail}</code> Nothing is lost: the bank's version is unchanged.</>}
      actions={<Button onClick={() => { onRetry(); setRound((r) => r + 1); }}>Try again</Button>} />;
  }

  const loading = !body && !shownOnce;
  const atOnce = proof ?? (!treesShown && !onDropVariant && !!showing?.draft);
  return (
    <section className="preview-frame light-island" aria-label="Try it as a student">
      <div className="preview-frame__bar">
        <span className="row-s"><span className="eyebrow">Try it as a student</span>
          {showing && !(saidAbove && !own) ? <Badge tone={showing.draft ? "draft" : "success"}>{showing.text}</Badge> : null}</span>
        <div className="row">
        {seeds.length ? (
          <div className="row">
            <label className="row-s small">Variant
              <select className="select input--sm" aria-label="Variant" value={seedShown ?? ""}
                onChange={(e) => setSeed(Number(e.target.value))}>
                {/* Its place, 1 to n: seeds with one left out read as a variant gone missing (8, then 10: three testers, 2026-12-30). */}
                {seeds.map((s, i) => <option key={s} value={s}>{i + 1}</option>)}
              </select>
            </label>
            <Button kind="quiet" size="sm" icon="refresh" onClick={nextVariant} disabled={seeds.length < 2}
              reason={seeds.length < 2 ? "This question has one variant" : undefined}>New variant</Button>
            {languages.length > 1 ? (
              <label className="row-s small">Language
                <select className="select input--sm" aria-label="Language of the question" value={languageShown ?? ""}
                  onChange={(e) => setLanguage(e.target.value)}>
                  {languages.map((l) => <option key={l} value={l} lang={l}>{LANGUAGE_NAMES[l] ?? l}</option>)}
                </select>
              </label>
            ) : null}
          </div>
        ) : null}
        {inPlace ? null : <PreviewBarActions />}
        </div>
      </div>
      {body ? <div className="preview-frame__body">{body}</div> : null}
      {previewId && atOnce && shownOnce && !body ? <div className="preview-frame__body preview-frame__proof">
        <WhatWasChecked previewId={previewId} variants={seeds.length} atOnce seed={seedShown} /></div> : null}
      {/* The frame is kept so a new variant swaps in place, without a flash. While it loads, the
          skeleton covers it, and the frame stays laid out and VISIBLE under it: a frame hidden
          (visibility:hidden, display:none, transparent) gets its timers slowed by Chromium to one a
          second, and MathJax typesets in a chain of timers, so a question took 10-15 s in the desktop
          app (2026-11-11, measured; Playwright's Chrome turns that slowing off, which hid it). Not
          display:none either: MathJax measures the page to size the maths. */}
      <div className={loading ? "preview-frame__body preview-frame__body--frame is-waiting" : "preview-frame__body preview-frame__body--frame"}
        hidden={!!body}>
        <iframe ref={frame} className="preview-iframe" title="The question, as a student sees it"
          src="/preview/frame.html" sandbox="allow-scripts" style={{ height }} aria-hidden={loading || undefined} />
        {loading ? (
          <div className="preview-loading preview-loading--over stack-s" aria-busy="true" role="status">
            <p className="muted small">Preparing the question…</p>
            <span className="skel" style={{ width: "80%" }} /><span className="skel" style={{ width: "60%" }} /><span className="skel" style={{ width: "70%" }} />
          </div>
        ) : null}
      </div>
      {previewId && !atOnce && !treesShown && !onDropVariant && shownOnce && !body ? <div className="preview-frame__body preview-frame__after">
        <WhatWasChecked previewId={previewId} variants={seeds.length} atOnce={false} /></div> : null}
      {previewId && !treesShown && (shownOnce || body) ? <div className="preview-frame__body preview-frame__after"><HowItIsMarked previewId={previewId} draft={atOnce} /></div> : null}
      {previewId && seedShown !== null && shownOnce && !body && typedBoxes(lastReply.current).length ? <div className="preview-frame__body preview-frame__after">
        <SeveralAnswers key={severalKey} memory={severalKey} previewId={previewId} seed={seedShown} language={languageShown} boxes={typedBoxes(lastReply.current)} onKeep={onKeepAnswers} /></div> : null}
      {previewId && seeds.length > 1 && shownOnce && !body && (!own || own === window) ? <div className="preview-frame__body preview-frame__after">
        <VariantsSideBySide previewId={previewId} seeds={seeds} language={languageShown} onPick={setSeed} onDrop={onDropVariant ? (s) => onDropVariant(s, seeds) : undefined} /></div> : null}
    </section>
  );
}

/* Answers from the frame: only text, keyed by plain field names. */
function sanitizeAnswers(raw: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  if (raw && typeof raw === "object") {
    for (const [k, v] of Object.entries(raw as Record<string, unknown>)) {
      if (/^[\w-]{1,80}$/.test(k) && (typeof v === "string" || typeof v === "number")) out[k] = String(v).slice(0, 5000);
    }
  }
  return out;
}
